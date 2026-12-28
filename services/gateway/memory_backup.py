"""Interactive, outbound-only backups of selected private assistant memories."""

import argparse
import base64
import binascii
import getpass
import json
import os
import re
import sqlite3
import sys
import unicodedata
import warnings
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import httpx

_TABLE_PATH = "/rest/v1/assistant_memory_backups"
_MAX_JSON_BYTES = 512 * 1024


class BackupError(Exception):
    """A safe operator-facing failure without credentials or remote response bodies."""


class PrivateArguments(argparse.ArgumentParser):
    def error(self, message):
        # argparse can echo unknown arguments. A pasted token must stay out of logs.
        super().error("Invalid arguments. Run the command with --help for usage.")


@dataclass(frozen=True)
class Memory:
    memory_id: str
    text: str = field(repr=False)


@dataclass(frozen=True)
class SupabaseProject:
    origin: str
    publishable_key: str = field(repr=False)

    @classmethod
    def from_env(cls):
        ref = os.getenv("ASSISTANT_SUPABASE_PROJECT_REF", "")
        key = os.getenv("ASSISTANT_SUPABASE_PUBLISHABLE_KEY", "")
        if not re.fullmatch(r"[a-z0-9]{20}", ref):
            raise BackupError("Set ASSISTANT_SUPABASE_PROJECT_REF to the 20-character project ref.")
        if not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]{1,200}", key):
            raise BackupError("Set ASSISTANT_SUPABASE_PUBLISHABLE_KEY to a publishable key.")
        return cls(f"https://{ref}.supabase.co", key)


def _uuid(value: object) -> str:
    if not isinstance(value, str):
        raise BackupError("Expected a canonical UUID.")
    try:
        parsed = str(UUID(value))
    except ValueError:
        raise BackupError("Expected a canonical UUID.") from None
    if parsed != value:
        raise BackupError("Expected a canonical UUID.")
    return parsed


def _memory_text(text: object) -> str:
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise BackupError("Memory text must contain 1 to 500 characters.")
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for char in text):
        raise BackupError("Memory contains control, formatting or line separator characters.")
    return text


def _memory(memory_id: object, text: object) -> Memory:
    return Memory(_uuid(memory_id), _memory_text(text))


def _read_local(data_dir: Path, memory_id: str | None = None) -> tuple[list[Memory], int]:
    try:
        root = data_dir.resolve(strict=True)
        expected = root / "local_private" / "state.sqlite3"
        path = expected.resolve(strict=True)
    except (OSError, RuntimeError):
        raise BackupError("Cannot resolve the private local database path.") from None
    try:
        if path != expected or not path.is_file():
            raise BackupError("Expected an ordinary local_private/state.sqlite3 file.")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if memory_id is None:
                rows = db.execute(
                    "SELECT id, text FROM memories WHERE scope = ? ORDER BY rowid LIMIT 50",
                    ("assistant",),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT id, text FROM memories WHERE scope = ? AND id = ?",
                    ("assistant", memory_id),
                ).fetchall()
    except (OSError, sqlite3.Error):
        raise BackupError(
            "Cannot read assistant memories from the private local database."
        ) from None
    if memory_id is not None:
        if not rows:
            raise BackupError("Selected local assistant memory does not exist.")
        return [_memory(*rows[0])], 0
    memories = []
    skipped = 0
    for row in rows:
        try:
            memories.append(_memory(*row))
        except BackupError:
            skipped += 1
    return memories, skipped


def _expected_subject(token: str, project: SupabaseProject) -> str:
    # Local claims are only fail-closed input checks. Supabase Auth verifies the token,
    # and Postgres RLS independently derives ownership from the verified JWT.
    if len(token) > 4096 or not re.fullmatch(
        r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token
    ):
        raise BackupError("Provide a Supabase user access token for the selected project.")
    encoded = token.split(".")[1]
    try:
        raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        claims = json.loads(raw)
    except (ValueError, binascii.Error, RecursionError):
        raise BackupError("Supabase user access token has invalid claims.") from None
    if (
        not isinstance(claims, dict)
        or claims.get("role") != "authenticated"
        or claims.get("iss") != project.origin + "/auth/v1"
        or claims.get("is_anonymous") is not False
    ):
        raise BackupError("Use a non-anonymous authenticated token from the selected project.")
    return _uuid(claims.get("sub"))


class SupabaseBackup:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.owner_id: str | None = None

    def _request(
        self,
        method: str,
        path: str,
        *,
        expected: tuple[int, ...],
        read_json: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs,
    ):
        request_headers = httpx.Headers(headers)
        request_headers["Accept-Encoding"] = "identity"
        try:
            with self.client.stream(method, path, headers=request_headers, **kwargs) as response:
                if response.status_code not in expected:
                    raise BackupError(
                        f"Supabase did not accept this request (HTTP {response.status_code}). "
                        "The local memory was not changed."
                    )
                if (
                    response.headers.get("content-encoding", "identity").strip().lower()
                    != "identity"
                ):
                    raise BackupError("Supabase returned an unsupported content encoding.")
                if read_json:
                    return self._bounded_json(response)
        except httpx.HTTPError:
            raise BackupError("Cannot reach Supabase. The local memory was not changed.") from None

    @staticmethod
    def _bounded_json(response: httpx.Response):
        content_length = response.headers.get("content-length")
        if content_length is not None:
            try:
                size = int(content_length)
            except ValueError:
                raise BackupError("Supabase returned an invalid content length.") from None
            if size > _MAX_JSON_BYTES:
                raise BackupError("Supabase returned a JSON response that is too large.")
            if size < 0:
                raise BackupError("Supabase returned an invalid content length.")
        body = bytearray()
        # Only identity encoding reaches here. iter_bytes also works for responses
        # that the injected transport has already loaded.
        for chunk in response.iter_bytes():
            if len(body) + len(chunk) > _MAX_JSON_BYTES:
                raise BackupError("Supabase returned a JSON response that is too large.")
            body.extend(chunk)
        try:
            return json.loads(body)
        except (ValueError, RecursionError):
            raise BackupError("Supabase returned an unexpected response.") from None

    def confirm_identity(self, subject: str) -> str:
        user = self._request("GET", "/auth/v1/user", expected=(200,), read_json=True)
        if (
            not isinstance(user, dict)
            or user.get("id") != subject
            or user.get("is_anonymous") is True
        ):
            raise BackupError("Supabase could not confirm the requested account.")
        self.owner_id = subject
        return subject

    def _owner_filter(self) -> dict[str, str]:
        if self.owner_id is None:
            raise BackupError("Verify the Supabase account before accessing backups.")
        return {"owner_id": "eq." + self.owner_id}

    def backup(self, memory: Memory):
        self._owner_filter()
        self._request(
            "POST",
            _TABLE_PATH,
            expected=(201, 204),
            params={"on_conflict": "owner_id,memory_id"},
            headers={"Prefer": "resolution=ignore-duplicates,missing=default,return=minimal"},
            json={"memory_id": memory.memory_id, "text": memory.text},
        )

    def list(self, offset: int) -> list[Memory]:
        result = self._request(
            "GET",
            _TABLE_PATH,
            expected=(200,),
            read_json=True,
            params={
                **self._owner_filter(),
                "select": "memory_id,text",
                "order": "created_at.desc,memory_id.asc",
                "limit": "50",
                "offset": str(offset),
            },
        )
        if not isinstance(result, list) or len(result) > 50:
            raise BackupError("Supabase returned an unexpected backup list.")
        if any(not isinstance(row, dict) or row.keys() != {"memory_id", "text"} for row in result):
            raise BackupError("Supabase returned an unexpected backup record.")
        memories = []
        for row in result:
            memory_id = _uuid(row["memory_id"])
            try:
                text = _memory_text(row["text"])
            except BackupError:
                text = "[text withheld]"
            memories.append(Memory(memory_id, text))
        return memories

    def delete(self, memory_id: str) -> bool:
        result = self._request(
            "DELETE",
            _TABLE_PATH,
            expected=(200,),
            read_json=True,
            params={
                **self._owner_filter(),
                "memory_id": "eq." + memory_id,
                "select": "memory_id",
            },
            headers={"Prefer": "return=representation"},
        )
        if result not in ([], [{"memory_id": memory_id}]):
            raise BackupError("Supabase could not confirm the deletion result.")
        return bool(result)


def _display(memories: list[Memory]):
    for memory in memories:
        print(f"{memory.memory_id} {memory.text}")
    if not memories:
        print("No assistant memories found.")


def _read_user_token() -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass("Supabase user access token (hidden): ")
        except getpass.GetPassWarning:
            raise BackupError("Cannot read an access token without terminal echo.") from None


def _cloud(args, project: SupabaseProject, memory: Memory | None, *, transport=None) -> int:
    print(f"Supabase destination: {project.origin}")
    if memory is not None:
        print(f"Selected private assistant memory: {memory.memory_id}")
        print(memory.text)
    if input("Type CONNECT to verify the account without sending memory text: ") != "CONNECT":
        print("Cancelled before connecting to Supabase.")
        return 1
    token = _read_user_token()
    subject = _expected_subject(token, project)
    with httpx.Client(
        base_url=project.origin,
        headers={"apikey": project.publishable_key, "Authorization": "Bearer " + token},
        follow_redirects=False,
        trust_env=False,
        timeout=10.0,
        transport=transport,
    ) as client:
        backup = SupabaseBackup(client)
        owner = backup.confirm_identity(subject)
        print(f"Verified account: {owner}")
        if args.command == "list-cloud":
            _display(backup.list(args.offset))
        elif memory is not None:
            if input("Type BACKUP to send this exact memory to this account: ") != "BACKUP":
                print("Cancelled without sending memory text.")
                return 1
            backup.backup(memory)
            print("Backup request accepted. Any existing copy for this ID was kept.")
        else:
            memory_id = args.memory_id
            if (
                input(f"Type DELETE {memory_id} to remove this cloud copy: ")
                != "DELETE " + memory_id
            ):
                print("Cancelled without deleting the cloud copy.")
                return 1
            print(
                "Cloud copy removed."
                if backup.delete(memory_id)
                else "No cloud copy found for this account."
            )
    return 0


def main(argv: list[str] | None = None, *, transport=None) -> int:
    parser = PrivateArguments(
        description="Explicitly back up a selected private local assistant memory to Supabase.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("list-local", help="List local private assistant memories.")
    local.add_argument("--data-dir", required=True, type=Path)
    upload = commands.add_parser("backup", help="Back up one local memory after confirmation.")
    upload.add_argument("--data-dir", required=True, type=Path)
    upload.add_argument("memory_id")
    cloud = commands.add_parser("list-cloud", help="List the verified account's cloud backups.")
    cloud.add_argument("--offset", type=int, default=0)
    commands.add_parser(
        "delete-cloud", help="Remove one cloud copy after confirmation."
    ).add_argument("memory_id")
    args = parser.parse_args(argv)
    try:
        if args.command == "list-local":
            memories, skipped = _read_local(args.data_dir)
            _display(memories)
            if skipped:
                print(f"Skipped {skipped} local memory record(s) with unsupported text or ID.")
            return 0
        if args.command == "list-cloud" and not 0 <= args.offset <= 10_000:
            raise BackupError("Offset must be between 0 and 10000.")
        if hasattr(args, "memory_id"):
            args.memory_id = _uuid(args.memory_id)
        project = SupabaseProject.from_env()
        if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
            raise BackupError("Cloud backup commands require an interactive terminal.")
        memory = None
        if args.command == "backup":
            selected, _ = _read_local(args.data_dir, args.memory_id)
            (memory,) = selected
        return _cloud(args, project, memory, transport=transport)
    except (EOFError, KeyboardInterrupt):
        print("Interrupted. A request already sent may have completed.", file=sys.stderr)
        return 1
    except BackupError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
