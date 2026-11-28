"""Screen Gmail metadata review exports before a scheduled agent run."""

import json
import re

from attention_core.records import ITEM_ID, SCHEMA_VERSION, InputError, coverage as validate_coverage
from attention_core.records import identifier, instant, object_fields

GROUPS = ("inbox", "followup_candidates")
TEXT_FIELDS = ("from", "to", "subject", "snippet")


def review_batch(value, screen):
    """Keep the collector's grouping and admit text through the shared intake."""
    object_fields(value, ("as_of", "attention_coverage", *GROUPS))
    instant(value["as_of"], "as_of")
    coverage = value["attention_coverage"]
    if not isinstance(coverage, list):
        raise InputError("invalid mail coverage")
    for record in coverage:
        if (not isinstance(record, dict) or type(record.get("schema_version")) is not int
                or record["schema_version"] != SCHEMA_VERSION or record.get("type") != "coverage"):
            raise InputError("invalid mail coverage record")
        validate_coverage(record)

    entries = []
    metadata = {}
    for group in GROUPS:
        if not isinstance(value[group], list):
            raise InputError("invalid mail review group")
        for row in value[group]:
            object_fields(row, ("item", "link", "labels", "automated", *TEXT_FIELDS), ("reply_status_verified",))
            item = row["item"]
            if not isinstance(item, dict):
                raise InputError("invalid mail review item")
            object_fields(item, ("schema_version", "type", "id", "received_at", "thread_id"))
            identifier(item["id"], "mail item id", ITEM_ID)
            if item["id"] in metadata:
                raise InputError("duplicate mail review item")

            if any(not isinstance(row[key], str) for key in TEXT_FIELDS):
                raise InputError("invalid mail evidence")
            if not isinstance(row["labels"], list):
                raise InputError("invalid mail labels")
            for label in row["labels"]:
                identifier(label, "mail label")
            extra = {"labels": row["labels"]}
            for key in ("automated", "reply_status_verified"):
                if key in row:
                    if type(row[key]) is not bool:
                        raise InputError("invalid mail review flag")
                    extra[key] = row[key]
            link = row["link"]
            if link is not None:
                if (not isinstance(link, str)
                        or re.fullmatch(r"https://mail\.google\.com/mail/u/[0-9]+/#all/[0-9A-Fa-f]+", link) is None
                        or link.rsplit("/", 1)[-1] != item["thread_id"]):
                    raise InputError("invalid Gmail thread link")
            extra["link"] = link
            metadata[item["id"]] = (group, extra)
            entries.append(json.dumps({
                "item": item,
                "text": "\n".join(f"{key.title()}: {row[key]}" for key in TEXT_FIELDS),
            }))

    result = screen(entries)
    output = {
        "schema_version": result["schema_version"],
        "source": result["source"],
        "as_of": value["as_of"],
        "attention_coverage": coverage,
        "context_gate_counts": result["counts"],
        **{group: [] for group in GROUPS},
    }
    for entry in result["admitted"]:
        group, extra = metadata[entry["item"]["id"]]
        output[group].append({**entry, **extra})
    return output
