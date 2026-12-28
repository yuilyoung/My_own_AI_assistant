import base64
import builtins
import json
from uuid import uuid4

import httpx
import pytest
from gateway import memory_backup as cli
from gateway.contracts import SessionCreate
from gateway.store import Store

PROJECT = "abcdefghijklmnopqrst"
ORIGIN = f"https://{PROJECT}.supabase.co"
OWNER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OTHER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
KEY = "sb_publishable_test_fixture"
GATEWAY_TOKEN = "fixture-local-pairing-token-do-not-send"
REMOTE_MESSAGE = "provider-response-was-not-sanitized"
BACKUPS = "/rest/v1/assistant_memory_backups"


def user_token(**overrides):
    claims = {
        "role": "authenticated",
        "sub": OWNER,
        "iss": ORIGIN + "/auth/v1",
        "is_anonymous": False,
    }
    claims.update(overrides)
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return "mock_header." + payload + ".mock_signature"


class Terminal:
    def __init__(self, tty=True, output=None):
        self.tty = tty
        self.output = output
        self.written = []

    def isatty(self):
        return self.tty

    def write(self, data):
        self.written.append(data)
        if self.output is not None:
            self.output.write(data)


@pytest.fixture(autouse=True)
def project_settings(monkeypatch):
    monkeypatch.setenv("ASSISTANT_SUPABASE_PROJECT_REF", PROJECT)
    monkeypatch.setenv("ASSISTANT_SUPABASE_PUBLISHABLE_KEY", KEY)
    monkeypatch.setenv("ASSISTANT_TOKEN", GATEWAY_TOKEN)


@pytest.fixture
def local_memories(tmp_path):
    data = tmp_path / "with # space"
    ids = {}
    for name in ("local_private", "demo", "cloud_private", "claude_subscription"):
        store = Store(data / name / "state.sqlite3")
        try:
            session = store.create_session(SessionCreate(mode="assistant"))
            ids[name] = store.add_memory(session["id"], f"{name} 기억")["id"]
            if name == "local_private":
                other = store.create_session(SessionCreate(mode="companion"))
                ids["companion"] = store.add_memory(other["id"], "companion 기억")["id"]
                ids["note"] = store.add_note(session["id"], "비서 메모")["id"]
        finally:
            store.close()
    return data, ids


def run(monkeypatch, args, *, answers=(), token=None, respond=None, terminal=True, tty_stdout=True):
    replies = iter(answers)
    prompts = []
    requests = []
    tty = Terminal(terminal)

    def ask(prompt):
        prompts.append((prompt, len(requests)))
        return next(replies)

    def hidden(prompt):
        prompts.append((prompt, len(requests)))
        if token is None:
            pytest.fail("Unexpected credential prompt")
        return token

    def handle(request):
        requests.append(request)
        if respond is None:
            pytest.fail("Unexpected provider request")
        return respond(request)

    with monkeypatch.context() as isolated:
        isolated.setattr(cli.sys, "stdin", tty)
        isolated.setattr(cli.sys, "stderr", tty)
        isolated.setattr(cli.sys, "stdout", Terminal(tty=tty_stdout, output=cli.sys.stdout))
        isolated.setattr(builtins, "input", ask)
        isolated.setattr(cli.getpass, "getpass", hidden)
        result = cli.main([*map(str, args)], transport=httpx.MockTransport(handle))
    return result, requests, prompts, "".join(tty.written)


def identify(request):
    assert request.url.path == "/auth/v1/user"
    return httpx.Response(200, json={"id": OWNER, "is_anonymous": False})


def test_local_list_uses_only_the_private_assistant_scope(local_memories, monkeypatch, capsys):
    data, ids = local_memories
    result, requests, prompts, _ = run(monkeypatch, ["list-local", "--data-dir", data])
    assert result == 0
    assert not requests and not prompts
    assert capsys.readouterr().out == f"{ids['local_private']} local_private 기억\n"


@pytest.mark.parametrize(
    "name", ["demo", "cloud_private", "claude_subscription", "companion", "note"]
)
def test_backup_never_selects_other_partitions_notes_or_companion(
    name, local_memories, monkeypatch, capsys
):
    data, ids = local_memories
    result, requests, prompts, error = run(monkeypatch, ["backup", "--data-dir", data, ids[name]])
    assert result == 2
    assert not requests and not prompts
    assert "Selected local assistant memory does not exist" in error
    assert capsys.readouterr().out == ""


def test_missing_local_db_does_not_create_any_file(tmp_path, monkeypatch):
    result, requests, prompts, _ = run(monkeypatch, ["list-local", "--data-dir", tmp_path])
    assert result == 2
    assert not requests and not prompts
    assert not list(tmp_path.iterdir())


def test_rejects_a_symlink_into_another_partition(tmp_path, monkeypatch):
    store = Store(tmp_path / "cloud_private" / "state.sqlite3")
    store.close()
    try:
        (tmp_path / "local_private").symlink_to(
            tmp_path / "cloud_private", target_is_directory=True
        )
    except OSError:
        pytest.skip("Creating directory symlinks requires Windows privileges on some hosts")
    result, requests, prompts, error = run(monkeypatch, ["list-local", "--data-dir", tmp_path])
    assert result == 2
    assert not requests and not prompts
    assert "ordinary local_private/state.sqlite3" in error


@pytest.mark.parametrize("control", ["\x1b[2J", "\t", "\n", "\u202e", "\u2028"])
def test_untrusted_terminal_data_is_refused_before_display_or_outbound_auth(
    control, monkeypatch, capsys, tmp_path
):
    store = Store(tmp_path / "local_private" / "state.sqlite3")
    session = store.create_session(SessionCreate(mode="assistant"))
    memory = store.add_memory(session["id"], "unsafe" + control + "text")
    store.close()
    result, requests, prompts, error = run(
        monkeypatch, ["backup", "--data-dir", tmp_path, memory["id"]]
    )
    assert result == 2
    assert not requests and not prompts
    assert "control" in error
    assert capsys.readouterr().out == ""


def test_cloud_backup_verifies_identity_then_requires_second_consent(
    local_memories, monkeypatch, capsys
):
    data, ids = local_memories
    local_id = ids["local_private"]
    token = user_token()
    database = data / "local_private" / "state.sqlite3"
    before = database.read_bytes()

    def provider(request):
        assert request.url.scheme == "https"
        assert request.url.host == f"{PROJECT}.supabase.co"
        assert request.headers["apikey"] == KEY
        assert request.headers["authorization"] == "Bearer " + token
        assert GATEWAY_TOKEN not in str(request.headers)
        if request.url.path == "/auth/v1/user":
            assert request.method == "GET"
            assert request.content == b""
            return identify(request)
        assert request.method == "POST"
        assert request.url.path == BACKUPS
        assert dict(request.url.params) == {"on_conflict": "owner_id,memory_id"}
        assert request.headers["Prefer"] == (
            "resolution=ignore-duplicates,missing=default,return=minimal"
        )
        assert json.loads(request.content) == {"memory_id": local_id, "text": "local_private 기억"}
        return httpx.Response(201)

    result, requests, prompts, error = run(
        monkeypatch,
        ["backup", "--data-dir", data, local_id],
        answers=["CONNECT", "BACKUP"],
        token=token,
        respond=provider,
    )
    assert result == 0 and not error
    assert len(requests) == 2
    assert [at for _, at in prompts] == [0, 0, 1]
    out = capsys.readouterr().out
    assert ORIGIN in out and "local_private 기억" in out and OWNER in out
    assert token not in out and KEY not in out and GATEWAY_TOKEN not in out
    assert database.read_bytes() == before


@pytest.mark.parametrize("answers, count", [(["no"], 0), (["CONNECT", "no"], 1)])
def test_operator_can_cancel_before_either_network_boundary(
    answers, count, monkeypatch, local_memories
):
    data, ids = local_memories
    result, requests, _, _ = run(
        monkeypatch,
        ["backup", "--data-dir", data, ids["local_private"]],
        answers=answers,
        token=user_token() if count else None,
        respond=identify,
    )
    assert result == 1 and len(requests) == count


@pytest.mark.parametrize(
    "overrides",
    [
        {"role": "service_role"},
        {"role": "anon"},
        {"is_anonymous": True},
        {"is_anonymous": None},
        {"iss": "https://different-project.supabase.co/auth/v1"},
        {"sub": "../../not-a-uuid"},
    ],
)
def test_rejects_non_user_or_wrong_project_tokens_before_requests(overrides, monkeypatch):
    result, requests, _, error = run(
        monkeypatch, ["list-cloud"], answers=["CONNECT"], token=user_token(**overrides)
    )
    assert result == 2 and not requests
    assert "authenticated token" in error or "UUID" in error


def test_rejects_url_project_input_and_privileged_key_before_request(monkeypatch):
    monkeypatch.setenv("ASSISTANT_SUPABASE_PUBLISHABLE_KEY", "sb_secret_fixture")
    result, requests, prompts, error = run(monkeypatch, ["list-cloud"])
    assert result == 2 and not requests and not prompts
    assert "publishable key" in error and "sb_secret" not in error
    monkeypatch.setenv("ASSISTANT_SUPABASE_PROJECT_REF", "https://evil.supabase.co/../../")
    result, requests, prompts, error = run(monkeypatch, ["list-cloud"])
    assert result == 2 and not requests and not prompts
    assert "project ref" in error and "evil" not in error


def test_cloud_operations_require_interactive_stdin_and_stderr(monkeypatch):
    result, requests, prompts, error = run(monkeypatch, ["list-cloud"], terminal=False)
    assert result == 2 and not requests and not prompts and "interactive terminal" in error


@pytest.mark.parametrize(
    ("unset", "tty_stdout", "diagnostic"),
    [
        ("ASSISTANT_SUPABASE_PROJECT_REF", True, "ASSISTANT_SUPABASE_PROJECT_REF"),
        ("ASSISTANT_SUPABASE_PUBLISHABLE_KEY", True, "ASSISTANT_SUPABASE_PUBLISHABLE_KEY"),
        (None, False, "interactive terminal"),
    ],
)
def test_backup_checks_setup_before_reading_private_memory(
    monkeypatch, tmp_path, unset, tty_stdout, diagnostic
):
    if unset is not None:
        monkeypatch.delenv(unset)

    def read_local(*_):
        pytest.fail("A failed backup prerequisite must not open private SQLite.")

    monkeypatch.setattr(cli, "_read_local", read_local)
    result, requests, prompts, error = run(
        monkeypatch, ["backup", "--data-dir", tmp_path, OWNER], tty_stdout=tty_stdout
    )
    assert result == 2 and not requests and not prompts
    assert diagnostic in error


@pytest.mark.parametrize(
    "status,identity",
    [
        (401, {"detail": REMOTE_MESSAGE}),
        (200, {"id": OTHER}),
        (200, {"id": OWNER, "is_anonymous": True}),
        (307, {"detail": REMOTE_MESSAGE}),
    ],
)
def test_failed_auth_mismatch_or_redirect_stops_before_data_api(
    status, identity, monkeypatch, local_memories, capsys
):
    data, ids = local_memories
    token = user_token()
    result, requests, _, error = run(
        monkeypatch,
        ["backup", "--data-dir", data, ids["local_private"]],
        answers=["CONNECT"],
        token=token,
        respond=lambda _: httpx.Response(
            status, json=identity, headers={"Location": "https://evil.example/"}
        ),
    )
    assert result == 2
    assert [r.url.path for r in requests] == ["/auth/v1/user"]
    assert REMOTE_MESSAGE not in error and token not in error
    assert KEY not in capsys.readouterr().out


def test_failed_backup_does_not_alter_sqlite_and_hides_provider_response(
    monkeypatch, local_memories
):
    data, ids = local_memories
    database = data / "local_private" / "state.sqlite3"

    def provider(request):
        if request.url.path == "/auth/v1/user":
            return identify(request)
        return httpx.Response(503, json={"detail": REMOTE_MESSAGE})

    original = database.read_bytes()
    result, requests, _, error = run(
        monkeypatch,
        ["backup", "--data-dir", data, ids["local_private"]],
        answers=["CONNECT", "BACKUP"],
        token=user_token(),
        respond=provider,
    )
    assert result == 2
    assert requests[-1].url.path == BACKUPS
    assert "HTTP 503" in error and REMOTE_MESSAGE not in error
    assert database.read_bytes() == original


def test_list_filters_to_verified_account_and_exposes_only_selected_columns(monkeypatch, capsys):
    memory_id = str(uuid4())

    def provider(request):
        if request.url.path == "/auth/v1/user":
            return identify(request)
        assert request.method == "GET" and request.url.path == BACKUPS
        assert dict(request.url.params) == {
            "owner_id": "eq." + OWNER,
            "select": "memory_id,text",
            "order": "created_at.desc,memory_id.asc",
            "limit": "50",
            "offset": "50",
        }
        return httpx.Response(200, json=[{"memory_id": memory_id, "text": "백업 기억"}])

    result, requests, _, error = run(
        monkeypatch,
        ["list-cloud", "--offset", "50"],
        answers=["CONNECT"],
        token=user_token(),
        respond=provider,
    )
    assert result == 0 and len(requests) == 2 and not error
    assert f"{memory_id} 백업 기억" in capsys.readouterr().out


@pytest.mark.parametrize("confirmed", [False, True])
def test_delete_confirmation_and_two_filters_prevent_broad_deletion(confirmed, monkeypatch):
    memory_id = str(uuid4())

    def provider(request):
        if request.url.path == "/auth/v1/user":
            return identify(request)
        assert request.method == "DELETE" and request.url.path == BACKUPS
        assert dict(request.url.params) == {
            "owner_id": "eq." + OWNER,
            "memory_id": "eq." + memory_id,
            "select": "memory_id",
        }
        return httpx.Response(200, json=[{"memory_id": memory_id}])

    result, requests, _, error = run(
        monkeypatch,
        ["delete-cloud", memory_id],
        answers=["CONNECT", "DELETE " + memory_id if confirmed else "DELETE another-id"],
        token=user_token(),
        respond=provider,
    )
    assert not error
    assert result == (0 if confirmed else 1)
    assert [r.method for r in requests] == (["GET", "DELETE"] if confirmed else ["GET"])


def test_select_reads_last_committed_record_from_live_sqlite_wal(tmp_path, monkeypatch, capsys):
    db_path = tmp_path / "local_private" / "state.sqlite3"
    store = Store(db_path)
    try:
        assert store.db.execute("pragma journal_mode").fetchone()[0].lower() == "wal"
        session = store.create_session(SessionCreate(mode="assistant"))
        memory = store.add_memory(session["id"], "새 WAL 기억")
        assert db_path.with_name(db_path.name + "-wal").is_file()
        result, requests, prompts, error = run(monkeypatch, ["list-local", "--data-dir", tmp_path])
        assert result == 0 and not requests and not prompts and not error
        assert capsys.readouterr().out == f"{memory['id']} 새 WAL 기억\n"
    finally:
        store.close()


def test_argument_errors_do_not_echo_an_accidentally_pasted_token(capsys):
    token = user_token()
    with pytest.raises(SystemExit) as error:
        cli.main(["list-cloud", "--token=" + token])
    assert error.value.code == 2
    diagnostic = capsys.readouterr().err
    assert "Invalid arguments" in diagnostic
    assert token not in diagnostic


def test_cloud_commands_reject_redirected_disclosure_stdout(monkeypatch, capsys):
    result, requests, prompts, error = run(monkeypatch, ["list-cloud"], tty_stdout=False)
    assert result == 2 and not requests and not prompts and "interactive terminal" in error
    assert capsys.readouterr().out == ""


def test_local_listing_preserves_other_memories_when_a_row_cannot_be_displayed(
    tmp_path,
    monkeypatch,
    capsys,
):
    store = Store(tmp_path / "local_private" / "state.sqlite3")
    try:
        session = store.create_session(SessionCreate(mode="assistant"))
        hidden = store.add_memory(session["id"], "unsafe\x1b[2Jtext")
        visible = store.add_memory(session["id"], "다음 기억")
    finally:
        store.close()
    result, requests, prompts, error = run(monkeypatch, ["list-local", "--data-dir", tmp_path])
    assert result == 0 and not requests and not prompts and not error
    out = capsys.readouterr().out
    assert visible["id"] in out and visible["text"] in out
    assert hidden["id"] not in out and "unsafe" not in out
    assert "Skipped 1 local memory" in out


class RecordedBody(httpx.SyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks
        self.reads = 0
        self.closed = False

    def __iter__(self):
        for chunk in self.chunks:
            self.reads += 1
            yield chunk

    def close(self):
        self.closed = True


def test_cloud_list_withholds_unsafe_text_but_keeps_both_memory_ids(monkeypatch, capsys):
    unsafe_id, safe_id = str(uuid4()), str(uuid4())

    def provider(request):
        if request.url.path == "/auth/v1/user":
            return identify(request)
        return httpx.Response(
            200,
            json=[
                {"memory_id": unsafe_id, "text": "unsafe\n\x1b[2J content"},
                {"memory_id": safe_id, "text": "삭제 가능한 백업"},
            ],
        )

    result, requests, _, error = run(
        monkeypatch, ["list-cloud"], answers=["CONNECT"], token=user_token(), respond=provider
    )
    assert result == 0 and not error
    assert len(requests) == 2
    output = capsys.readouterr().out
    assert f"{unsafe_id} [text withheld]" in output
    assert f"{safe_id} 삭제 가능한 백업" in output
    assert "unsafe" not in output and "\x1b" not in output


def test_provider_error_status_is_checked_without_reading_body(monkeypatch):
    body = RecordedBody(b"must not be read")
    result, requests, _, error = run(
        monkeypatch,
        ["list-cloud"],
        answers=["CONNECT"],
        token=user_token(),
        respond=lambda _: httpx.Response(401, stream=body),
    )
    assert result == 2 and len(requests) == 1 and "HTTP 401" in error
    assert body.closed and body.reads == 0


def test_successful_post_does_not_read_unused_body(monkeypatch, local_memories):
    data, ids = local_memories
    body = RecordedBody(b"not part of the backup API contract")

    def provider(request):
        assert request.headers["Accept-Encoding"] == "identity"
        if request.url.path == "/auth/v1/user":
            return identify(request)
        return httpx.Response(201, stream=body)

    result, requests, _, error = run(
        monkeypatch,
        ["backup", "--data-dir", data, ids["local_private"]],
        answers=["CONNECT", "BACKUP"],
        token=user_token(),
        respond=provider,
    )
    assert result == 0 and len(requests) == 2 and not error
    assert body.closed and body.reads == 0


@pytest.mark.parametrize(
    "headers",
    [{"Content-Encoding": "gzip"}, {"Content-Encoding": "br"}, {"Content-Length": "524289"}],
)
def test_rejects_unexpected_encoding_or_oversize_header_without_reading_body(headers, monkeypatch):
    body = RecordedBody(b"must not be decoded or read")
    result, requests, _, error = run(
        monkeypatch,
        ["list-cloud"],
        answers=["CONNECT"],
        token=user_token(),
        respond=lambda _: httpx.Response(200, stream=body, headers=headers),
    )
    assert result == 2 and len(requests) == 1 and "Supabase" in error
    assert body.closed and body.reads == 0


def test_rejects_json_beyond_limit_even_without_content_length(monkeypatch):
    body = RecordedBody(b"x" * 524288, b"y", b"must not read after hitting the limit")
    result, requests, _, error = run(
        monkeypatch,
        ["list-cloud"],
        answers=["CONNECT"],
        token=user_token(),
        respond=lambda _: httpx.Response(200, stream=body),
    )
    assert result == 2 and len(requests) == 1 and "too large" in error
    assert body.closed and body.reads == 2


def test_accepts_identity_json_at_exact_limit(monkeypatch):
    user = json.dumps({"id": OWNER, "is_anonymous": False}).encode()
    body = RecordedBody(user, b" " * (524288 - len(user)))

    def provider(request):
        if request.url.path == "/auth/v1/user":
            return httpx.Response(
                200,
                stream=body,
                headers={"Content-Encoding": "identity", "Content-Length": "524288"},
            )
        return httpx.Response(200, json=[])

    result, requests, _, error = run(
        monkeypatch, ["list-cloud"], answers=["CONNECT"], token=user_token(), respond=provider
    )
    assert result == 0 and len(requests) == 2 and not error
    assert body.closed and body.reads == 2


def test_cyclic_sqlite_symlink_fails_with_safe_diagnostic(tmp_path, monkeypatch, capsys):
    file = tmp_path / "local_private" / "state.sqlite3"
    file.parent.mkdir()
    try:
        file.symlink_to(file.name)
    except OSError:
        pytest.skip("Creating file symlinks requires Windows privileges on some hosts")
    result, requests, prompts, error = run(monkeypatch, ["list-local", "--data-dir", tmp_path])
    assert result == 2 and not requests and not prompts
    assert "resolve the private local database path" in error
    assert str(tmp_path) not in error and not capsys.readouterr().out
