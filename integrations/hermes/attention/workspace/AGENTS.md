# Attention workspace

Use `./bin/attention` for this workspace. It selects the persistent database at `state/attention.sqlite3`. Keep this workspace private. The published Core checkout and its release files live separately.

For an on-demand briefing, run `./bin/attention queue` with an explicit `--as-of` timestamp in the user's timezone. Use the requested reading budget or the CLI default of 15 minutes and three items. Present commitments, items for review, and optional reading separately. If coverage is empty or partial, describe what is known about source coverage.

When the user explicitly asks to track an obligation, record it as a normalized user item and an evidence-backed decision. Use the published v1 schema at `${HERMES_HOME:-$HOME/.hermes}/attention/core/schema/record-v1.json`. Reuse the commitment ID and check its latest revision on updates. Preserve confirmed deadlines and leave unknown dates unset. Record feedback against the decision the user saw. Use stdin for JSON Lines.

Get explicit approval before reading real Gmail or Calendar data for Attention. Any Gmail intake uses the existing read-only integration. Event and task writes, mail mutations, and scheduled delivery require separate authorization. Keep credentials, raw messages and personal profile data out of this workspace's database and out of source control.
