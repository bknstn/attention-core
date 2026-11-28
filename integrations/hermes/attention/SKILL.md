---
name: attention
description: Run the synthetic Attention Core briefing to see how AI Buddy presents commitments, items for review, and a time-budgeted reading queue.
---

# Attention

Use this skill when the user asks to try Attention Core or see a sample attention briefing. This installation supports the synthetic demo. The owner must approve live Gmail or Calendar reads and a corresponding integration must be configured before using real data.

Run from the installed Core checkout:

```sh
(
  cd "${HERMES_HOME:-$HOME/.hermes}/attention/core" || exit 1
  python3 -B -m attention_core dry-run --input examples/briefing.jsonl \
    --as-of 2026-11-28T10:00:00+01:00 --budget-minutes 15 --max-items 3
)
```

The fixture is synthetic. Its date is fixed so the result stays reproducible. If the user asks to try a different budget, pass that number in `--budget-minutes`.

Render the JSON in the user's language as a short briefing. Label it as a simulation. Show commitments and items for review separately from optional reading. Include selected reading minutes out of the budget. Keep follow-up and deadline information from the result, and use its source links only when they help explain the demo. Fixture links are examples. Calendar availability, user profile, and mailbox coverage cannot be inferred from this result.

If the command errors, report that the demo could not run and surface the relevant error. For a real briefing, explain that the next step is approval of a bounded Gmail pilot covering a query, a time window, and a record cap. Keep this demo on demand.
