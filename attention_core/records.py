"""Validate the JSON Lines contract before writing any records."""

import json
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit


class InputError(ValueError):
    pass


class StateError(Exception):
    pass


SCHEMA_VERSION = 1
OPEN_STATUSES = {"open", "waiting_on_user", "waiting_on_other"}
COMMITMENT_STATUSES = OPEN_STATUSES | {"resolved", "dismissed"}
READING_CONTROLS = {"snoozed", "dismissed", "restored"}
FEEDBACK_RATINGS = READING_CONTROLS | {
    "useful", "not_useful", "wrong_priority", "already_handled", "more_like_this", "less_like_this"
}
TOKEN = r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}"
SOURCE = rf"{TOKEN}:{TOKEN}"
ITEM_ID = rf"{SOURCE}:{TOKEN}"
TIMESTAMP = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])"


def object_fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise InputError("expected an object")
    missing = set(required) - value.keys()
    if missing:
        raise InputError(f"missing field: {min(missing)}")
    if value.keys() - set(required) - set(optional):
        raise InputError("unexpected field")


def text(value, field, limit=240):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InputError(f"{field} must be a nonempty string of up to {limit} characters")
    if any(ord(char) < 32 or 127 <= ord(char) <= 159 or 0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise InputError(f"{field} contains an unsupported character")


def identifier(value, field, pattern=TOKEN):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise InputError(f"invalid {field}")


def integer(value, field, minimum, maximum=2_147_483_647):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"{field} must be an integer in [{minimum}, {maximum}]")


def choice(value, field, choices):
    if not isinstance(value, str) or value not in choices:
        raise InputError(f"invalid {field}")


def references(value, field, pattern, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= 100:
        raise InputError(f"invalid {field} list length")
    for ref in value:
        identifier(ref, field, pattern)
    if len(set(value)) != len(value):
        raise InputError(f"{field} contains duplicate references")


def instant(value, field):
    if not isinstance(value, str) or not re.fullmatch(TIMESTAMP, value) or value.endswith("-00:00"):
        raise InputError(f"{field} must be a timestamp with a known UTC offset")
    try:
        parsed = datetime.fromisoformat(value)
        parsed.astimezone(timezone.utc)
        return parsed
    except (ValueError, OverflowError):
        raise InputError(f"invalid {field} timestamp") from None


def utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def date_value(value, field):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise InputError(f"invalid {field} date") from None
    return utc(instant(value, field))


def item(record):
    object_fields(record, ("schema_version", "type", "id", "received_at"), ("source_url", "thread_id"))
    identifier(record["id"], "id", ITEM_ID)
    record["received_at"] = utc(instant(record["received_at"], "received_at"))
    if "thread_id" in record:
        identifier(record["thread_id"], "thread_id")
    if "source_url" in record:
        value = record["source_url"]
        text(value, "source_url", 2048)
        try:
            url = urlsplit(value)
            valid = url.scheme == "https" and url.hostname and url.username is None and url.password is None
        except ValueError:
            valid = False
        if not valid or re.search(r"\s|\\", value):
            raise InputError("source_url must be an HTTPS URL without credentials")


def commitment(value):
    object_fields(value, ("id", "revision", "status", "deadline", "follow_up_on", "next_step"))
    identifier(value["id"], "commitment id")
    integer(value["revision"], "commitment revision", 1)
    choice(value["status"], "commitment status", COMMITMENT_STATUSES)
    text(value["next_step"], "next_step")
    for field in ("deadline", "follow_up_on"):
        if value[field] is not None:
            value[field] = date_value(value[field], field)


def decision(record):
    object_fields(
        record,
        ("schema_version", "type", "item_id", "revision", "decided_at", "priority", "kind", "title", "reason",
         "confidence", "evidence_refs", "priority_refs", "context_version", "policy_version"),
        ("estimated_minutes", "reading_score", "reading_expires_at", "content_key", "commitment"),
    )
    identifier(record["item_id"], "item_id", ITEM_ID)
    integer(record["revision"], "revision", 1)
    decided_at = instant(record["decided_at"], "decided_at")
    record["decided_at"] = utc(decided_at)
    choice(record["priority"], "priority", {"P0", "P1", "P2", "P3", "review"})
    choice(record["kind"], "kind", {"action", "decision", "waiting_for", "reading", "routine", "unknown"})
    choice(record["confidence"], "confidence", {"high", "medium", "low"})
    for field in ("context_version", "policy_version"):
        identifier(record[field], field)
    references(record["evidence_refs"], "evidence_refs", ITEM_ID, minimum=1)
    references(record["priority_refs"], "priority_refs", TOKEN)
    text(record["title"], "title")
    text(record["reason"], "reason", 500)
    if "estimated_minutes" in record:
        integer(record["estimated_minutes"], "estimated_minutes", 1, 1440)
    priority = record["priority"]
    actionable = priority in {"P0", "P1"}
    if actionable and record["kind"] not in {"action", "decision", "waiting_for"}:
        raise InputError("P0/P1 requires an obligation kind")
    if actionable and record["confidence"] != "low":
        if "commitment" not in record or record["item_id"] not in record["evidence_refs"]:
            raise InputError("an actionable decision requires a commitment and evidence from its item")
        commitment(record["commitment"])
    elif "commitment" in record:
        raise InputError("a commitment requires a P0/P1 decision with medium or high confidence")
    if priority == "P2":
        if record["kind"] != "reading" or "estimated_minutes" not in record:
            raise InputError("P2 requires a reading kind and estimated_minutes")
        integer(record.get("reading_score"), "reading_score", 0, 100)
        expires = instant(record.get("reading_expires_at"), "reading_expires_at")
        if expires <= decided_at:
            raise InputError("reading expiry must follow the decision")
        record["reading_expires_at"] = utc(expires)
        if "content_key" in record:
            identifier(record["content_key"], "content_key")
    elif {"reading_score", "reading_expires_at", "content_key"} & record.keys():
        raise InputError("reading rank, expiry and content key require P2")


def feedback(record):
    object_fields(record, ("schema_version", "type", "id", "item_id", "decision_revision", "recorded_at", "rating"),
                  ("until",))
    identifier(record["id"], "id")
    identifier(record["item_id"], "item_id", ITEM_ID)
    integer(record["decision_revision"], "decision_revision", 1)
    recorded_at = instant(record["recorded_at"], "recorded_at")
    record["recorded_at"] = utc(recorded_at)
    choice(record["rating"], "rating", FEEDBACK_RATINGS)
    if record["rating"] == "snoozed":
        until = instant(record.get("until"), "until")
        if until <= recorded_at:
            raise InputError("snooze must end after feedback is recorded")
        record["until"] = utc(until)
    elif "until" in record:
        raise InputError("until requires a snoozed rating")


def coverage(record):
    object_fields(record, ("schema_version", "type", "id", "source", "scope_ref", "window_start", "window_end",
                           "attempted_at", "status"))
    identifier(record["id"], "id")
    identifier(record["source"], "source", SOURCE)
    identifier(record["scope_ref"], "scope_ref")
    choice(record["status"], "status", {"complete", "partial", "failed"})
    for field in ("window_start", "window_end", "attempted_at"):
        record[field] = utc(instant(record[field], field))
    if not record["window_start"] < record["window_end"] <= record["attempted_at"]:
        raise InputError("coverage requires an ordered, elapsed window")


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InputError("duplicate JSON field")
    return result


def read_records(lines, types):
    validators = {"item": item, "decision": decision, "feedback": feedback, "coverage": coverage}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line, object_pairs_hook=unique_keys)
            if not isinstance(record, dict) or type(record.get("schema_version")) is not int:
                raise InputError("record requires an integer schema_version")
            if record["schema_version"] != SCHEMA_VERSION:
                raise InputError("unsupported schema_version")
            choice(record.get("type"), "record type", types)
            validators[record["type"]](record)
        except (json.JSONDecodeError, RecursionError):
            raise InputError(f"line {number}: invalid JSON object") from None
        except InputError as error:
            raise InputError(f"line {number}: {error}") from None
        except ValueError:  # Includes JSON integer conversion limits.
            raise InputError(f"line {number}: invalid JSON value") from None
        yield number, record
