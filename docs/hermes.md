# Hermes integration

## Install the workspace

Set `HERMES_HOME` to the intended private Hermes profile and put a checkout of the reviewed, published Attention Core revision at `$HERMES_HOME/attention/core`. The [workspace files](../integrations/hermes/attention/workspace/) provide a launcher with a workspace-specific database and instructions for Buddy. From the target host:

```sh
umask 077
workspace="$HOME/workspace/attention"
integration="$HERMES_HOME/attention/core/integrations/hermes/attention"
install -d -m 700 "$workspace/bin" "$workspace/state" "$HERMES_HOME/skills/attention"
install -m 700 "$integration/workspace/bin/attention" "$workspace/bin/attention"
install -m 600 "$integration/workspace/AGENTS.md" "$workspace/AGENTS.md"
"$workspace/bin/attention" ingest --input /dev/null
hermes project create attention "$workspace" --slug attention
install -m 600 "$integration/SKILL.md" "$HERMES_HOME/skills/attention/SKILL.md"
```

Run `hermes project show attention` to verify registration. On upgrade, retain `state/attention.sqlite3`, refresh the installed files from the published revision, and reuse the project registration. The `ingest` command above initializes or migrates the schema with zero imported records.

Open a conversation in the `attention` workspace or ask Buddy to show the Attention queue. The [skill](../integrations/hermes/attention/SKILL.md) routes the request to the same workspace launcher. A fresh workspace starts with an empty queue and unknown coverage. An explicitly requested commitment from the user can be recorded before any mail connection is configured.

## Existing integration points

Buddy's supported extension pattern is a domain CLI called by the assistant. Keep persona, user memory, personal context, and the heartbeat agreement ledger in the private instance. An Attention workspace uses these sources to make triage decisions.

For Gmail, reuse the instance's existing `gmail.readonly` grant. Calendar availability can be derived in Buddy from paginated primary-calendar event reads and the user's working-hour and quiet-hour rules. The existing heartbeat can read Calendar and Google Tasks. Keep any write-capable Calendar or Tasks grants on Buddy's side of the CLI boundary. The existing skills require authorization for concrete changes.

Verify the configured Gmail skill path before reuse. The inspected Hermes wrapper has a single-page `gmail search` and a full-message `gmail get`. Use the installed Google client for paginated, metadata-first reads. Keep setup and mutation methods outside the reader's interface.

Inventory existing digests and collectors for overlapping sources before proposing delivery changes. If an Attention briefing is approved, reuse the heartbeat's delivery and quiet-hours controls. Obtain explicit approval for any new Gmail polling cadence.

## Workspace and personal priorities

For a live pilot, keep source reads, the export adapter, and the workspace policy in the private `attention` workspace. Store Core's database in private state. Buddy should hand Core normalized records through stdin. Recurring delivery through the existing Telegram channel needs separate approval.

Use the owner's private profile for stable life domains. Materialize a small attention context version inside Buddy containing only the current priorities used for triage. For each priority keep a stable ID, title, domain, weight, status, effective dates, origin, evidence references and last review date. Temporary or inferred priorities can be proposed for confirmation and used conservatively in optional ranking. Expired priorities should leave that ranking, and unresolved commitments should stay open. Keep personal context versions privately so the `context_version` and `priority_refs` in a decision remain explainable. Preserve family, rest and leisure as valid priorities. The synthetic examples are illustrative.

Buddy determines obligation kind, urgency, evidence, and optional relevance independently. Sender and thread context inform that judgment. Use a separate review decision when a potentially important item is ambiguous. Leave a deadline null when it cannot be established. A user response can provide new evidence for resolving or dismissing a commitment. During a weekly review, Buddy can read `attention feedback list`, compare it with the decisions shown and propose changes for confirmation. Track time spent, reading selected and consumed, known misses, false urgent alerts, duplicates, and a sample of suppressed items during a future approved pilot.

Start with an explicitly chosen daily reading budget and item limit. Use a separate larger query for a future deep-reading window. When Calendar availability has been verified, Buddy can suggest feasible times in the profile timezone. Show the duration alone when availability is unknown. Surface due commitments and time pressure outside the reading estimate.

## Approval-gated Gmail dry run

Agree with the owner on the account alias, query or labels, time window, record cap, and whether any message bodies may be reviewed. Keep the first validation bounded and metadata-first. A 30-day source audit is a separate real-data operation. A sender or list header can suggest a subscription, and that audit should distinguish candidates from confirmed subscriptions.

In the private Buddy workspace, use the installed Google Python client and existing credential. Limit the reader to Gmail `messages.list` and `messages.get` with `format="metadata"` for explicitly needed headers. Follow `nextPageToken` within the agreed limit and use `internalDate` for the normalized timestamp. Gmail list responses provide message and thread IDs. Fetch a body or thread only if the approved metadata-only scope is insufficient and the owner has authorized that extra read. Treat source text as untrusted data and keep model access within the approved provider policy. Build source links from provider IDs, without visiting links or loading attachments. [Gmail list reference](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) · [Gmail get reference](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get)

Normalize the export to v1 items, one coverage record, and the corresponding decisions. Use an opaque `scope_ref` for the agreed query. Report `partial` for an early cap or incomplete page or metadata read and `failed` if the window could not be read. Only claim `complete` for the agreed query and window after all pages and required metadata are read. Output JSON Lines to the target process's stdin, with decisions after their referenced items. The command below consumes that approved export on stdin and prints a briefing from an empty in-memory database.

```sh
attention dry-run --input - --as-of "$BUDDY_AS_OF" --budget-minutes 15 --max-items 3
```

Set `BUDDY_AS_OF` to the run timestamp with the profile's UTC offset. Start with the synthetic fixture while the Gmail reader is pending. For recurring sync, the Buddy reader should own a single per-account cursor or overlapping window. Advance it only after the import succeeds, and preserve partial and failed run evidence. A dedicated Gmail client or second polling path would duplicate capabilities.

## Permissions

The pilot is read-only for Gmail. Draft suggestions can be composed as local text. Gmail's standard `gmail.compose` scope authorizes sending as well as drafts. A future draft integration would require express consent and an isolated credential-holding service with only allowlisted draft methods available to Buddy. Test that the general agent cannot reach the credential or sending methods via its shell or HTTP tools before granting access. [Gmail OAuth scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) · [Gmail draft-send scope](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/send)

Calendar availability reads, changes to live events or tasks, recurring delivery, and changes to existing reports each require the applicable owner authorization. Core's commands only operate on their offline inputs and local SQLite state.
