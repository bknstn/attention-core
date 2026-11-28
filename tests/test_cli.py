import copy
import json
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from attention_core import __version__


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "briefing.jsonl"
RECORDS = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
AS_OF = "2026-11-28T10:00:00+01:00"


def encode(records):
    return "".join(json.dumps(record) + "\n" for record in records)


def from_fixture(item_id, record_type="decision"):
    field = "id" if record_type == "item" else "item_id"
    return copy.deepcopy(next(record for record in RECORDS
                              if record["type"] == record_type and record[field] == f"gmail:demo:{item_id}"))


class AttentionCLITest(unittest.TestCase):
    def setUp(self):
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.db = Path(storage.name) / "attention #1.sqlite3"

    def cli(self, *args, records=None, input_text=None, code=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "attention_core", "--db", str(self.db), *args],
            input=input_text if records is None else encode(records),
            text=True,
            capture_output=True,
            cwd=ROOT,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(result.stderr if code == 0 else result.stdout)
        payload = json.loads(result.stdout if code == 0 else result.stderr)
        self.assertEqual(payload["schema_version"], 1)
        return payload

    def ingest_fixture(self):
        ingested = self.cli("ingest", records=[r for r in RECORDS if r["type"] in {"item", "coverage"}])
        decided = self.cli("decision", "apply", records=[r for r in RECORDS if r["type"] == "decision"])
        return ingested, decided

    def reading_ids(self, payload):
        return [bundle["item"]["id"].rsplit(":", 1)[-1] for bundle in payload["reading"]["items"]]

    def test_cli_reports_package_version(self):
        output = subprocess.check_output([sys.executable, "-B", "-m", "attention_core", "--version"],
                                         text=True, cwd=ROOT)
        self.assertEqual(output.strip(), f"attention {__version__}")

    def test_dry_run_budget_commitments_review_and_deduplication(self):
        briefing = self.cli("dry-run", "--input", str(FIXTURE), "--as-of", AS_OF)
        self.assertEqual(briefing["import"], {"applied": len(RECORDS), "replayed": 0})
        self.assertEqual(briefing["required_action_minutes"], 14)
        self.assertEqual(briefing["reading"]["selected_minutes"], 12)
        self.assertEqual(self.reading_ids(briefing), ["article", "essay"])
        self.assertEqual([c["id"] for c in briefing["commitments"]],
                         ["mortgage-form", "appointment-confirmation", "rental-reply"])
        self.assertEqual(briefing["commitments"][1]["deadline"], "2026-11-30")
        self.assertEqual(briefing["review"][0]["decision"]["item_id"], "gmail:demo:ambiguous")
        waiting = briefing["commitments"][-1]
        self.assertEqual(waiting["status"], "waiting_on_other")
        self.assertIsNone(waiting["deadline"])
        self.assertEqual(len(waiting["linked_items"]), 2)
        self.assertFalse(self.db.exists())
        self.assertEqual(list(self.db.parent.iterdir()), [])

    def test_live_database_is_untouched_by_dry_run(self):
        self.cli("ingest", records=[from_fixture("request", "item")])
        before = self.db.read_bytes()
        self.cli("dry-run", "--as-of", AS_OF, records=RECORDS)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.iterdir()), [self.db])

    def test_zero_budget_and_expired_candidates_leave_commitments(self):
        self.ingest_fixture()
        empty = self.cli("queue", "--as-of", AS_OF, "--budget-minutes", "0")
        expired = self.cli("queue", "--as-of", "2026-12-01T00:00:00+01:00")
        for view in (empty, expired):
            self.assertEqual(self.reading_ids(view), [])
            self.assertEqual(len(view["commitments"]), 3)
        self.assertEqual(self.cli("queue", "--as-of", AS_OF, "--max-items", "1")["reading"]["selected_minutes"], 7)

    def test_inbox_replay_and_history(self):
        item = from_fixture("statement", "item")
        self.assertEqual(self.cli("ingest", records=[item, item])["replayed"], 1)
        self.assertEqual([i["id"] for i in self.cli("inbox")["items"]], [item["id"]])
        decision = from_fixture("statement")
        self.assertEqual(self.cli("decision", "apply", records=[decision, decision])["replayed"], 1)
        updated = dict(decision, revision=2, decided_at=AS_OF, reason="Reviewed as a routine update.")
        self.cli("decision", "apply", records=[updated])
        self.assertEqual(self.cli("decision", "apply", records=[decision])["replayed"], 1)
        self.assertEqual(self.cli("inbox")["items"], [])
        self.assertEqual([d["revision"] for d in self.cli("item", "get", item["id"])["decisions"]], [1, 2])
        self.assertEqual(stat.S_IMODE(self.db.stat().st_mode), 0o600)

    def test_batch_rolls_back_on_conflicts_and_strict_schema(self):
        item = from_fixture("statement", "item")
        self.cli("ingest", records=[item])
        other = from_fixture("request", "item")
        conflict = dict(item, thread_id="changed")
        error = self.cli("ingest", records=[other, conflict], code=2)
        self.assertEqual(error["error"], "line 2: record already exists with different data")
        self.assertEqual(len(self.cli("inbox")["items"]), 1)
        error = self.cli("ingest", records=[dict(other, body="PRIVATE_FIXTURE_TEXT")], code=2)
        self.assertNotIn("PRIVATE_FIXTURE_TEXT", error["error"])
        self.cli("ingest", input_text='{"schema_version":1,"schema_version":2}\n', code=2)
        self.cli("ingest", records=[dict(other, received_at="2026-11-28T10:00:00+00:60")], code=2)

    def test_decision_requires_past_evidence(self):
        item = from_fixture("request", "item")
        self.cli("ingest", records=[item])
        decision = from_fixture("request")
        decision["evidence_refs"].append("gmail:demo:unknown")
        self.cli("decision", "apply", records=[decision], code=2)
        later = dict(from_fixture("essay", "item"), id="gmail:demo:unknown", received_at=AS_OF)
        self.cli("ingest", records=[later])
        self.cli("decision", "apply", records=[decision], code=2)
        self.assertEqual(len(self.cli("inbox")["items"]), 2)

    def test_commitment_resolves_only_with_new_evidence_and_preserves_links(self):
        self.ingest_fixture()
        decision = from_fixture("rental-update")
        decision.update(revision=2, decided_at=AS_OF)
        decision["commitment"].update(revision=3, status="resolved", next_step="No follow-up required.")
        self.cli("decision", "apply", records=[decision], code=2)
        direct = {"schema_version": 1, "type": "item", "id": "user:demo:confirmed",
                  "received_at": "2026-11-28T09:45:00+01:00"}
        self.cli("ingest", records=[direct])
        decision.update(item_id=direct["id"], revision=1, evidence_refs=[direct["id"]])
        self.cli("decision", "apply", records=[decision])
        self.assertNotIn("rental-reply", {c["id"] for c in self.cli("queue", "--as-of", AS_OF)["commitments"]})
        closed = self.cli("commitments", "list", "--all", "--as-of", AS_OF)["commitments"][-1]
        self.assertEqual(closed["status"], "resolved")
        self.assertEqual(len(closed["linked_items"]), 3)
        historic = self.cli("queue", "--as-of", "2026-11-28T09:00:00+01:00")["commitments"][-1]
        self.assertEqual(historic["status"], "waiting_on_other")

    def test_commitment_revision_prevents_stale_cross_thread_update(self):
        self.ingest_fixture()
        old = from_fixture("rental")
        old.update(revision=2, decided_at=AS_OF)
        old["commitment"].update(revision=2, follow_up_on="2026-12-02")
        self.cli("decision", "apply", records=[old], code=2)
        state = self.cli("queue", "--as-of", AS_OF)["commitments"][-1]
        self.assertEqual(state["follow_up_on"], "2026-11-29")

    def test_feedback_controls_and_action_feedback_are_scoped(self):
        self.ingest_fixture()
        snooze = {"schema_version": 1, "type": "feedback", "id": "snooze-story", "item_id": "gmail:demo:essay",
                  "decision_revision": 1, "rating": "snoozed", "recorded_at": "2026-11-28T09:00:00+01:00",
                  "until": "2026-11-28T12:00:00+01:00"}
        handled = dict(snooze, id="handled-request", item_id="gmail:demo:request", rating="already_handled")
        del handled["until"]
        self.cli("feedback", "apply", records=[snooze, handled])
        self.assertEqual(self.cli("feedback", "apply", records=[snooze])["replayed"], 1)
        queue = self.cli("queue", "--as-of", AS_OF)
        self.assertEqual(self.reading_ids(queue), ["article"])
        self.assertEqual(queue["commitments"][0]["status"], "open")
        self.assertEqual(self.reading_ids(self.cli("queue", "--as-of", snooze["until"])), ["article", "essay"])
        dismissed = dict(handled, id="dismiss-story", item_id=snooze["item_id"], rating="dismissed", recorded_at=AS_OF)
        self.cli("feedback", "apply", records=[dismissed])
        self.assertEqual(self.reading_ids(self.cli("queue", "--as-of", snooze["until"])), ["article"])
        restored = dict(dismissed, id="restore-story", rating="restored", recorded_at="2026-11-28T11:00:00+01:00")
        self.cli("feedback", "apply", records=[restored])
        self.assertEqual(self.reading_ids(self.cli("queue", "--as-of", snooze["until"])), ["article", "essay"])
        self.assertEqual(len(self.cli("feedback", "list")["feedback"]), 4)
        self.cli("feedback", "apply", records=[dict(restored, id="invalid", item_id=handled["item_id"])], code=2)

    def test_partial_or_failed_coverage_remains_visible(self):
        self.ingest_fixture()
        complete = next(r for r in RECORDS if r["type"] == "coverage")
        failed = dict(complete, id="demo-read-2", attempted_at=AS_OF, status="failed")
        self.cli("ingest", records=[failed])
        coverage = self.cli("queue", "--as-of", AS_OF)["coverage"]["gmail:demo"]
        self.assertEqual(coverage["latest_attempt"]["status"], "failed")
        self.assertEqual(coverage["last_complete_window"]["id"], complete["id"])
        partial = dict(failed, id="demo-read-3", scope_ref="demo-other-v1", status="partial")
        self.cli("ingest", records=[partial])
        coverage = self.cli("queue", "--as-of", AS_OF)["coverage"]["gmail:demo"]
        self.assertEqual(coverage["latest_attempt"]["status"], "partial")
        self.assertIsNone(coverage["last_complete_window"])

    def test_due_dates_use_local_day_and_keep_unknown_times(self):
        self.ingest_fixture()
        before_midnight = self.cli("queue", "--as-of", "2026-11-30T23:55:00+01:00")
        after_midnight = self.cli("queue", "--as-of", "2026-12-01T00:05:00+01:00")
        self.assertFalse(before_midnight["commitments"][1]["overdue"])
        self.assertTrue(before_midnight["commitments"][1]["deadline_today"])
        self.assertTrue(after_midnight["commitments"][1]["overdue"])
        self.assertTrue(after_midnight["commitments"][2]["follow_up_due"])
        self.assertEqual(after_midnight["required_actions_without_estimate"], 1)

    def test_rejects_unknown_database_schema(self):
        with sqlite3.connect(self.db) as db:
            db.execute("PRAGMA user_version = 99")
        error = self.cli("queue", code=3)
        self.assertEqual(error["error"], "unsupported or uninitialized database schema")


if __name__ == "__main__":
    unittest.main()
