"""Buyer credentials, paid monthly periods, and private dialogue storage."""

import argparse
import calendar
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


def _digest(key: str):
    return hashlib.sha256(key.encode()).hexdigest()


class Subscriptions:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "subscribers.sqlite3"
        with self.connection() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS buyers (
                    buyer TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grants (
                    receipt TEXT PRIMARY KEY, buyer TEXT NOT NULL REFERENCES buyers(buyer)
                );
                CREATE TABLE IF NOT EXISTS dialogues (
                    id INTEGER PRIMARY KEY, buyer TEXT NOT NULL REFERENCES buyers(buyer),
                    mode TEXT NOT NULL, character TEXT NOT NULL, request_id TEXT NOT NULL,
                    question TEXT NOT NULL, answer TEXT NOT NULL, style TEXT NOT NULL,
                    UNIQUE(buyer, mode, character, request_id)
                );
                CREATE INDEX IF NOT EXISTS dialogue_history ON dialogues(buyer, mode, character, id);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("PRAGMA foreign_keys=ON")
                yield db
        finally:
            db.close()

    def grant(self, buyer: str, receipt: str, *, now: datetime | None = None):
        buyer, receipt = buyer.strip(), receipt.strip()
        if not 1 <= len(buyer) <= 120 or not 1 <= len(receipt) <= 160:
            raise ValueError("A buyer reference and a unique payment reference are required")
        now = now or datetime.now(UTC)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT buyer FROM grants WHERE receipt=?", (receipt,)).fetchone()
            row = db.execute("SELECT expires FROM buyers WHERE buyer=?", (buyer,)).fetchone()
            if prior:
                if prior["buyer"] != buyer:
                    raise ValueError("This payment reference already belongs to another buyer")
                return None, datetime.fromtimestamp(row["expires"], UTC)
            start = max(now, datetime.fromtimestamp(row["expires"], UTC)) if row else now
            month = start.month % 12 + 1
            year = start.year + (month == 1)
            end = start.replace(
                year=year,
                month=month,
                day=min(start.day, calendar.monthrange(year, month)[1]),
                microsecond=0,
            )
            key = None
            if row:
                db.execute(
                    "UPDATE buyers SET expires=? WHERE buyer=?", (int(end.timestamp()), buyer)
                )
            else:
                key = secrets.token_urlsafe(32)
                db.execute(
                    "INSERT INTO buyers VALUES(?,?,?)", (buyer, _digest(key), int(end.timestamp()))
                )
            db.execute("INSERT INTO grants VALUES(?,?)", (receipt, buyer))
            return key, end

    def rotate(self, buyer: str):
        buyer = buyer.strip()
        key = secrets.token_urlsafe(32)
        with self.connection() as db:
            if not db.execute(
                "UPDATE buyers SET digest=? WHERE buyer=?", (_digest(key), buyer)
            ).rowcount:
                raise ValueError("Unknown buyer")
        return key

    def authenticate(self, key: str):
        if len(key) != 43 or not key.isascii():
            return None
        with self.connection() as db:
            row = db.execute(
                "SELECT buyer,expires FROM buyers WHERE digest=?", (_digest(key),)
            ).fetchone()
            return dict(row) if row else None

    def history(self, scope: tuple, count: int):
        with self.connection() as db:
            rows = db.execute(
                """SELECT id,request_id,question,answer,style FROM dialogues
                WHERE buyer=? AND mode=? AND character=? ORDER BY id DESC LIMIT ?""",
                (*scope, count),
            )
            return [dict(row) for row in reversed(rows.fetchall())]

    def exchange(self, scope: tuple, request_id: str):
        with self.connection() as db:
            row = db.execute(
                """SELECT id,request_id,question,answer,style FROM dialogues
                WHERE buyer=? AND mode=? AND character=? AND request_id=?""",
                (*scope, request_id),
            ).fetchone()
            return dict(row) if row else None

    def save(self, scope, exchange, previous_id):
        # A second simultaneous turn cannot append an answer based on stale history.
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute(
                """SELECT max(id) FROM dialogues WHERE buyer=? AND mode=? AND character=?""", scope
            ).fetchone()[0]
            if latest != previous_id:
                return False
            inserted = db.execute(
                """INSERT INTO dialogues(buyer, mode, character, request_id, question, answer, style)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(buyer,mode,character,request_id) DO NOTHING""",
                (*scope, *exchange),
            )
            return inserted.rowcount == 1


def main():
    parser = argparse.ArgumentParser(
        description="Manage one calendar month of buyer access per confirmed payment"
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path(os.getenv("ASSISTANT_DATA_DIR", ".local-data"))
    )
    commands = parser.add_subparsers(dest="command", required=True)
    grant = commands.add_parser("grant")
    grant.add_argument("buyer")
    grant.add_argument("receipt")
    commands.add_parser("rotate").add_argument("buyer")
    args = parser.parse_args()
    db = Subscriptions(args.data_dir)
    try:
        if args.command == "grant":
            key, expiry = db.grant(args.buyer, args.receipt)
            print("Access valid until", expiry.isoformat())
        else:
            key = db.rotate(args.buyer)
        if key:
            print("Private subscriber key (shown once):", key)
    except ValueError as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
