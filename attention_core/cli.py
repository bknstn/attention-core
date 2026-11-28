"""Command line entry point. Successful commands print a single JSON object."""

import argparse
import json
import os
import sqlite3
import sys
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, briefing, store
from .records import ITEM_ID, SCHEMA_VERSION, InputError, StateError, identifier, instant, integer, read_records


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError("invalid command arguments; run attention --help")


def input_option(parser):
    parser.add_argument("--input", default="-", metavar="PATH", help="JSON Lines file or - for stdin")


def as_of_option(parser):
    parser.add_argument("--as-of", metavar="TIMESTAMP", help="explicit offset timestamp (default: now in UTC)")


def queue_options(parser):
    as_of_option(parser)
    parser.add_argument("--budget-minutes", default=15, type=int)
    parser.add_argument("--max-items", default=3, type=int)


def arguments(argv):
    parser = Parser(prog="attention", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--db", default=os.environ.get("ATTENTION_DB", "~/.local/state/attention/attention.sqlite3"),
                        metavar="PATH", help="SQLite database; may also use ATTENTION_DB")
    commands = parser.add_subparsers(dest="command", required=True)
    input_option(commands.add_parser("ingest", help="import normalized items or coverage"))
    commands.add_parser("inbox", help="list items awaiting a decision")
    views = commands.add_parser("item", help="inspect an item and its decisions").add_subparsers(required=True)
    views.add_parser("get").add_argument("item_id")
    views = commands.add_parser("decision", help="append decision revisions").add_subparsers(required=True)
    input_option(views.add_parser("apply"))
    views = commands.add_parser("feedback", help="record or list user feedback").add_subparsers(dest="operation", required=True)
    input_option(views.add_parser("apply"))
    views.add_parser("list")
    views = commands.add_parser("commitments", help="list commitment state").add_subparsers(required=True)
    listing = views.add_parser("list")
    as_of_option(listing)
    listing.add_argument("--all", action="store_true", help="include resolved and dismissed commitments")
    queue_options(commands.add_parser("queue", help="build briefing inputs"))
    dry_run = commands.add_parser("dry-run", help="replay a mixed export with no database or network access")
    input_option(dry_run)
    queue_options(dry_run)
    return parser.parse_args(argv)


def apply_input(db, path, types):
    stream = nullcontext(sys.stdin) if path == "-" else Path(path).expanduser().open(encoding="utf-8")
    with stream as lines:
        return store.apply(db, read_records(lines, types))


def run(args):
    command = args.command
    if command in {"dry-run", "queue", "commitments"}:
        as_of = instant(args.as_of, "as_of") if args.as_of is not None else datetime.now(timezone.utc)
    if command in {"dry-run", "queue"}:
        integer(args.budget_minutes, "budget_minutes", 0, 1440)
        integer(args.max_items, "max_items", 0, 100)
    if command == "dry-run":
        with store.database(":memory:", writable=True) as db:
            counts = apply_input(db, args.input, {"item", "coverage", "decision", "feedback"})
            return {"import": counts, **briefing.briefing(db, as_of, args.budget_minutes, args.max_items)}
    if command == "item":
        identifier(args.item_id, "item_id", ITEM_ID)
    writable = hasattr(args, "input")
    with store.database(args.db, writable) as db:
        if writable:
            types = {"item", "coverage"} if command == "ingest" else {command}
            return apply_input(db, args.input, types)
        if command == "inbox":
            return {"items": store.inbox(db)}
        if command == "item":
            return store.get_item(db, args.item_id)
        if command == "feedback":
            return {"feedback": store.list_feedback(db)}
        if command == "commitments":
            decisions, items = briefing.snapshot(db, as_of)
            return {"as_of": as_of.isoformat(), "commitments": briefing.commitments(decisions, items, as_of, args.all)}
        return briefing.briefing(db, as_of, args.budget_minutes, args.max_items)


def main(argv=None):
    previous_umask = os.umask(0o077)
    try:
        try:
            payload = run(arguments(argv))
        except (InputError, UnicodeError) as error:
            message = str(error) if isinstance(error, InputError) else "input must be valid UTF-8"
            print(json.dumps({"schema_version": SCHEMA_VERSION, "error": message}), file=sys.stderr)
            return 2
        except (OSError, sqlite3.Error, StateError) as error:
            message = str(error) if isinstance(error, StateError) else "unable to read input or use the database"
            print(json.dumps({"schema_version": SCHEMA_VERSION, "error": message}), file=sys.stderr)
            return 3
        print(json.dumps({"schema_version": SCHEMA_VERSION, **payload}, ensure_ascii=True))
        return 0
    finally:
        os.umask(previous_umask)
