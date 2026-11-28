"""Check source exports before a Hermes agent can use them for triage."""

import argparse
import json
import sys
from pathlib import Path

from attention_core.records import InputError, SCHEMA_VERSION, item as validate_item, object_fields, unique_keys
from contextgate import Policy, inspect_content
from contextgate.gate import SOURCES

from integrations.hermes.attention.mail_review import review_batch

MAX_BATCH_BYTES = 2 * 1024 * 1024
MAX_POLICY_BYTES = 65_536
ADMITTED = frozenset({"allow", "sanitize"})


def read_utf8(stream, limit):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise InputError("input exceeds the size limit")
    return data.decode("utf-8")


def load_policy(path):
    if path is None:
        return Policy()
    with path.open("rb") as stream:
        value = json.loads(read_utf8(stream, MAX_POLICY_BYTES), object_pairs_hook=unique_keys)
    return Policy.from_mapping(value)


def inspect_batch(lines, source, policy):
    counts = dict.fromkeys(("allow", "sanitize", "quarantine", "block"), 0)
    admitted = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line, object_pairs_hook=unique_keys)
            object_fields(entry, ("item", "text"))
            item = entry["item"]
            if (not isinstance(item, dict) or type(item.get("schema_version")) is not int
                    or item["schema_version"] != SCHEMA_VERSION or item.get("type") != "item"):
                raise InputError("expected a v1 Attention item")
            validate_item(item)
            result = inspect_content(entry["text"], source=source, policy=policy)
        except (ValueError, RecursionError):
            raise InputError(f"cannot process source batch line {number}") from None

        if (result.schema_version != 1 or result.source != source or result.trust != "untrusted"
                or result.decision not in counts):
            raise InputError("unsupported ContextGate result")
        counts[result.decision] += 1
        if result.decision in ADMITTED:
            if not isinstance(result.content, str):
                raise InputError("ContextGate returned no admissible text")
            admitted.append({
                "item": item,
                "text": result.content,
                "trust": result.trust,
                "decision": result.decision,
            })
    return {"schema_version": 1, "source": source, "counts": counts, "admitted": admitted}


def main():
    parser = argparse.ArgumentParser(
        prog="attention-context",
        description="Admit external evidence for Attention triage using ContextGate.",
    )
    parser.add_argument("--source", choices=sorted(SOURCES), required=True)
    parser.add_argument("--format", choices=("jsonl", "gmail-review"), default="jsonl")
    parser.add_argument("--policy", type=Path, help="operator-controlled ContextGate JSON policy")
    args = parser.parse_args()
    if args.format == "gmail-review" and args.source != "email":
        parser.error("gmail-review requires --source email")

    try:
        policy = load_policy(args.policy)
    except (OSError, ValueError, RecursionError):
        print("attention-context: cannot load the ContextGate policy", file=sys.stderr)
        return 2
    try:
        data = read_utf8(sys.stdin.buffer, MAX_BATCH_BYTES)
        if args.format == "gmail-review":
            try:
                result = review_batch(
                    json.loads(data, object_pairs_hook=unique_keys),
                    lambda entries: inspect_batch(entries, args.source, policy),
                )
            except (ValueError, RecursionError):
                raise InputError("invalid Gmail review export") from None
        else:
            result = inspect_batch(data.split("\n"), args.source, policy)
    except InputError as error:
        print(f"attention-context: {error}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("attention-context: cannot read the UTF-8 source batch", file=sys.stderr)
        return 2

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
