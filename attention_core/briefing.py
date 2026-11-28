"""Build a briefing from recorded facts at an explicit instant."""

from datetime import date, datetime, time

from .records import OPEN_STATUSES, READING_CONTROLS, utc
from .store import rows


def date_key(value, as_of):
    if value is None:
        return (date.max.toordinal() + 2, time.max)
    if len(value) == 10:
        return (date.fromisoformat(value).toordinal(), time.max)
    timestamp = datetime.fromisoformat(value)
    try:
        local = timestamp.astimezone(as_of.tzinfo)
    except OverflowError:
        return (0 if timestamp.year == 1 else date.max.toordinal() + 1, time.min)
    return (local.toordinal(), local.time())


def due(value, as_of, include_today):
    if value is None:
        return False
    if len(value) == 10:
        today = as_of.date().isoformat()
        return value < today or (include_today and value == today)
    return datetime.fromisoformat(value) <= as_of


def commitments(decisions, items, as_of, include_closed=False):
    latest = {}
    links = {}
    for decision in decisions:
        if "commitment" not in decision:
            continue
        record = decision["commitment"]
        key = record["id"]
        links.setdefault(key, set()).update(decision["evidence_refs"])
        if key not in latest or record["revision"] > latest[key]["commitment"]["revision"]:
            latest[key] = decision
    entries = []
    for key, decision in latest.items():
        record = decision["commitment"]
        active = record["status"] in OPEN_STATUSES
        if not active and not include_closed:
            continue
        entries.append({
            **record,
            "priority": decision["priority"],
            "title": decision["title"],
            "reason": decision["reason"],
            "item_id": decision["item_id"],
            "decision_revision": decision["revision"],
            "evidence_refs": decision["evidence_refs"],
            "linked_items": [items[ref] for ref in sorted(links[key])],
            "estimated_minutes": decision.get("estimated_minutes"),
            "overdue": active and due(record["deadline"], as_of, include_today=False),
            "deadline_today": active and date_key(record["deadline"], as_of)[0] == as_of.toordinal(),
            "follow_up_due": active and due(record["follow_up_on"], as_of, include_today=True),
        })
    return sorted(entries, key=lambda entry: (
        entry["status"] not in OPEN_STATUSES, entry["priority"], not entry["overdue"],
        not entry["deadline_today"], not entry["follow_up_due"], date_key(entry["deadline"], as_of),
        date_key(entry["follow_up_on"], as_of), entry["id"],
    ))


def snapshot(db, as_of):
    at = utc(as_of)
    decisions = rows(db, "SELECT data FROM decisions WHERE decided_at <= ? ORDER BY decided_at, item_id, revision", (at,))
    items = rows(db, "SELECT data FROM items WHERE received_at <= ? ORDER BY received_at, id", (at,))
    return decisions, {item["id"]: item for item in items}


def coverage_summary(db, at, items):
    runs = rows(db, "SELECT data FROM coverage WHERE attempted_at <= ? ORDER BY attempted_at, id", (at,))
    sources = {key.rsplit(":", 1)[0]: {"latest_attempt": None, "last_complete_window": None} for key in items}
    complete = {}
    for run in runs:
        key = (run["source"], run["scope_ref"])
        if run["status"] == "complete":
            complete[key] = run
        sources[run["source"]] = {"latest_attempt": run, "last_complete_window": complete.get(key)}
    return sources


def reading_queue(decisions, controls, at, budget, limit):
    ranked = sorted(
        (decision for decision in decisions if decision["priority"] == "P2" and decision["reading_expires_at"] > at),
        key=lambda decision: (-decision["reading_score"], decision["estimated_minutes"], decision["item_id"]),
    )
    chosen = []
    used = 0
    seen = set()
    for decision in ranked:
        if len(chosen) >= limit or used >= budget:
            break
        control = controls.get(decision["item_id"], {})
        if control.get("rating") == "dismissed" or (control.get("rating") == "snoozed" and control["until"] > at):
            continue
        key = decision.get("content_key")
        minutes = decision["estimated_minutes"]
        if minutes > budget - used or (key and key in seen):
            continue
        chosen.append(decision)
        used += minutes
        if key:
            seen.add(key)
    return chosen, used


def briefing(db, as_of, budget, limit):
    at = utc(as_of)
    decisions, items = snapshot(db, as_of)
    latest = {decision["item_id"]: decision for decision in decisions}
    feedback = rows(db, "SELECT data FROM feedback WHERE recorded_at <= ? ORDER BY recorded_at, id", (at,))
    controls = {record["item_id"]: record for record in feedback if record["rating"] in READING_CONTROLS}
    selected, used = reading_queue(latest.values(), controls, at, budget, limit)
    active = commitments(decisions, items, as_of)
    actions = [entry for entry in active if entry["status"] != "waiting_on_other"
               or entry["follow_up_due"] or entry["overdue"] or entry["deadline_today"]]
    review = sorted(
        (decision for decision in latest.values() if decision["priority"] == "review"
         or (decision["priority"] in ("P0", "P1") and decision["confidence"] == "low")),
        key=lambda decision: (decision["priority"], decision["decided_at"], decision["item_id"]),
    )

    def with_sources(decision):
        return {"decision": decision, "item": items[decision["item_id"]],
                "evidence": [items[ref] for ref in decision["evidence_refs"]]}

    return {
        "as_of": as_of.isoformat(),
        "coverage": coverage_summary(db, at, items),
        "unprocessed_count": len(items.keys() - latest.keys()),
        "commitments": active,
        "required_action_minutes": sum(entry["estimated_minutes"] or 0 for entry in actions),
        "required_actions_without_estimate": sum(entry["estimated_minutes"] is None for entry in actions),
        "review": [with_sources(decision) for decision in review],
        "reading": {"budget_minutes": budget, "max_items": limit, "selected_minutes": used,
                    "items": [with_sources(decision) for decision in selected]},
    }
