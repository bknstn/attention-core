"""SQLite persistence. Each batch and each briefing uses one transaction."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .records import InputError, OPEN_STATUSES, READING_CONTROLS, StateError


MIGRATIONS = {
    1: (
        "CREATE TABLE items (id TEXT PRIMARY KEY, received_at TEXT NOT NULL, data TEXT NOT NULL)",
        """CREATE TABLE decisions (
            item_id TEXT NOT NULL REFERENCES items(id), revision INTEGER NOT NULL, decided_at TEXT NOT NULL,
            commitment_id TEXT, commitment_revision INTEGER, data TEXT NOT NULL,
            PRIMARY KEY (item_id, revision), UNIQUE (commitment_id, commitment_revision)
        )""",
        """CREATE TABLE feedback (
            id TEXT PRIMARY KEY, item_id TEXT NOT NULL, decision_revision INTEGER NOT NULL,
            recorded_at TEXT NOT NULL, data TEXT NOT NULL,
            FOREIGN KEY (item_id, decision_revision) REFERENCES decisions(item_id, revision)
        )""",
        """CREATE TABLE coverage (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, attempted_at TEXT NOT NULL, data TEXT NOT NULL
        )""",
    ),
}


@contextmanager
def database(path, writable):
    if path == ":memory:":
        if not writable:
            raise StateError("in-memory state requires a writable connection")
        target = path
    else:
        location = Path(path).expanduser().absolute()
        if writable:
            location.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        mode = "rwc" if writable else "ro"
        target = f"{location.as_uri()}?mode={mode}"
    with closing(sqlite3.connect(target, uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        if path == ":memory:":
            db.execute("PRAGMA temp_store = MEMORY")
        with db:
            db.execute("BEGIN IMMEDIATE" if writable else "BEGIN")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > max(MIGRATIONS) or (version == 0 and not writable):
                raise StateError("unsupported or uninitialized database schema")
            if version == 0 and db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                raise StateError("unrecognized database")
            for next_version in range(version + 1, max(MIGRATIONS) + 1):
                if not writable:
                    raise StateError("database migration requires a write command")
                for statement in MIGRATIONS[next_version]:
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {next_version}")
            yield db


def existing(db, query, params):
    row = db.execute(query, params).fetchone()
    return json.loads(row[0]) if row else None


def rows(db, query, params=()):
    return [json.loads(row[0]) for row in db.execute(query, params)]


def immutable(db, query, params, record):
    stored = existing(db, query, params)
    if stored is None:
        return False
    if stored != record:
        raise InputError("record already exists with different data")
    return True


def add_item(db, record, data):
    params = (record["id"],)
    if immutable(db, "SELECT data FROM items WHERE id = ?", params, record):
        return False
    db.execute("INSERT INTO items VALUES (?, ?, ?)", (*params, record["received_at"], data))
    return True


def add_coverage(db, record, data):
    params = (record["id"],)
    if immutable(db, "SELECT data FROM coverage WHERE id = ?", params, record):
        return False
    db.execute("INSERT INTO coverage VALUES (?, ?, ?, ?)", (*params, record["source"], record["attempted_at"], data))
    return True


def validate_commitment_revision(db, record, commitment):
    history = rows(db, """SELECT data FROM decisions WHERE commitment_id = ?
                          ORDER BY commitment_revision DESC""", (commitment["id"],))
    previous = history[0] if history else None
    revision = previous["commitment"]["revision"] if previous else 0
    if commitment["revision"] != revision + 1 or (previous and previous["decided_at"] > record["decided_at"]):
        raise InputError("commitment revision must follow the latest revision and timestamp")
    was_open = previous is None or previous["commitment"]["status"] in OPEN_STATUSES
    is_open = commitment["status"] in OPEN_STATUSES
    if previous is None and not is_open:
        raise InputError("a new commitment requires an open or waiting status")
    if was_open != is_open:
        known = {ref for decision in history for ref in decision["evidence_refs"]}
        if not set(record["evidence_refs"]) - known:
            raise InputError("closing or reopening a commitment requires a new evidence reference")


def add_decision(db, record, data):
    item_id = record["item_id"]
    if immutable(db, "SELECT data FROM decisions WHERE item_id = ? AND revision = ?",
                 (item_id, record["revision"]), record):
        return False
    for ref in {item_id, *record["evidence_refs"]}:
        row = db.execute("SELECT received_at FROM items WHERE id = ?", (ref,)).fetchone()
        if not row or row[0] > record["decided_at"]:
            raise InputError("decision item and evidence must be imported and available at decided_at")
    previous = existing(db, "SELECT data FROM decisions WHERE item_id = ? ORDER BY revision DESC LIMIT 1", (item_id,))
    if record["revision"] != (previous["revision"] if previous else 0) + 1:
        raise InputError("decision revision must follow the latest revision")
    if previous and previous["decided_at"] > record["decided_at"]:
        raise InputError("decision timestamp precedes the latest revision")
    commitment = record.get("commitment")
    if commitment:
        validate_commitment_revision(db, record, commitment)
    db.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
               (item_id, record["revision"], record["decided_at"], commitment["id"] if commitment else None,
                commitment["revision"] if commitment else None, data))
    return True


def add_feedback(db, record, data):
    if immutable(db, "SELECT data FROM feedback WHERE id = ?", (record["id"],), record):
        return False
    decision = existing(db, "SELECT data FROM decisions WHERE item_id = ? AND revision = ?",
                        (record["item_id"], record["decision_revision"]))
    if decision is None or decision["decided_at"] > record["recorded_at"]:
        raise InputError("feedback must reference an existing decision at recorded_at")
    if record["rating"] in READING_CONTROLS and decision["priority"] != "P2":
        raise InputError("reading controls require a P2 decision")
    db.execute("INSERT INTO feedback VALUES (?, ?, ?, ?, ?)",
               (record["id"], record["item_id"], record["decision_revision"], record["recorded_at"], data))
    return True


def apply(db, records):
    writers = {"item": add_item, "decision": add_decision, "feedback": add_feedback, "coverage": add_coverage}
    counts = {"applied": 0, "replayed": 0}
    for number, record in records:
        try:
            inserted = writers[record["type"]](db, record, json.dumps(record, ensure_ascii=False))
        except InputError as error:
            raise InputError(f"line {number}: {error}") from None
        counts["applied" if inserted else "replayed"] += 1
    return counts


def inbox(db):
    return rows(db, """SELECT data FROM items WHERE NOT EXISTS
                       (SELECT 1 FROM decisions WHERE decisions.item_id = items.id)
                       ORDER BY received_at, id""")


def get_item(db, item_id):
    item = existing(db, "SELECT data FROM items WHERE id = ?", (item_id,))
    if item is None:
        raise InputError("item was not found")
    return {"item": item, "decisions": rows(db, "SELECT data FROM decisions WHERE item_id = ? ORDER BY revision", (item_id,))}


def list_feedback(db):
    return rows(db, "SELECT data FROM feedback ORDER BY recorded_at, id")
