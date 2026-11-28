# CLI reference

Use `attention --help` to list commands. Use `attention --version` to print the installed CLI version. `python3 -m attention_core` runs the same interface from the checkout.

## Use persistent state

State defaults to `~/.local/state/attention/attention.sqlite3`. Use `ATTENTION_DB` or a global `--db PATH` to select a different database. Use a private directory outside source control for real data.

These examples use `jq` to split the synthetic input by record type. Agents can stream the appropriate JSON Lines directly into each command.

```sh
jq -c 'select(.type == "item" or .type == "coverage")' examples/briefing.jsonl | attention ingest
attention inbox
jq -c 'select(.type == "decision")' examples/briefing.jsonl | attention decision apply
attention item get gmail:demo:rental-update
attention commitments list --as-of 2026-11-28T10:00:00+01:00
attention queue --as-of 2026-11-28T10:00:00+01:00 --budget-minutes 0
jq -c 'select(.type == "feedback")' examples/briefing.jsonl | attention feedback apply
attention feedback list
```

Data commands return one JSON object on stdout with `schema_version`. Input comes from stdin by default or `--input PATH`. Validation errors exit 2. File, database and schema errors exit 3. Both print a short JSON error on stderr. Write batches commit atomically. Replaying the same normalized records is safe, and an occupied ID or revision with different content is rejected.

## Contract

See the [v1 input schema](../schema/record-v1.json). In a mixed dry-run export, import each item before any decision that references it, then import feedback after the referenced decision. Use a stable `source:account-alias:native-id` item key and an opaque account alias. An optional HTTPS source link should use a trusted provider URL. Provide a canonical, verified `content_key` when two reading items describe the same content. Item metadata is immutable. Labels, message bodies and attachments belong in the source system.

A decision identifies the policy and private context versions used, cites imported evidence, and keeps its own revision. P0 and P1 with medium or high confidence require explicit commitment state. A low-confidence P0 or P1, or an explicit `review` decision, appears for review. P3 stays available via item lookup. A commitment has a stable ID and an independent revision across messages. Day-only deadlines retain their day. Uncertain deadlines can stay null. A change from open to resolved or dismissed, or a reopening, requires a new evidence reference. Import a fresh `user:account-alias:event-id` item for a direct user confirmation. Decisions and commitment revisions increase by one, in timestamp order. The same evidence can update an open commitment when the agent corrects its interpretation.

The queue ranks eligible P2 decisions by reading score, shorter estimated duration, then stable item ID. It skips candidates that do not fit, applies the item limit, and includes at most one selected item per content key. Each P2 has an expiry. Unused minutes expire with the briefing. Open and waiting commitments stay visible with a zero reading budget. A commitment waiting on someone else contributes to action estimates when follow-up is due or its deadline is today or overdue. Pass an explicit offset in `--as-of` so date-only due dates and follow-ups use the intended local day. The command defaults to UTC when omitted.

Feedback refers to the exact decision revision the user saw. `snoozed`, `dismissed`, and `restored` control future optional selection for that item. Other ratings are available for Buddy's review, including `already_handled`, which can prompt a separate, evidence-backed commitment revision. The latest reading control is determined by its recorded timestamp, then its ID. Feedback leaves priority preferences under the owner's control.

The queue reports the latest coverage attempt and the last complete bounded window for the same source and query scope. A source without a coverage record has unknown coverage. A partial or failed latest attempt stays visible. Use an opaque `scope_ref` and change it when the adapter's query scope changes.
