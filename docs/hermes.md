# Hermes integration

## Install the workspace

Set `HERMES_HOME` to the intended private Hermes profile and put a checkout of the reviewed, published Attention Core revision at `$HERMES_HOME/attention/core`. The workspace files provide a launcher with a workspace-specific database and instructions for the agent. [Workspace files](../integrations/hermes/attention/workspace/)

Run these commands on the target host.

```sh
umask 077
workspace="$HOME/workspace/attention"
integration="$HERMES_HOME/attention/core/integrations/hermes/attention"
install -d -m 700 "$workspace/bin" "$workspace/state" "$HERMES_HOME/skills/attention"
install -m 700 "$integration/workspace/bin/attention" "$workspace/bin/attention"
install -m 700 "$integration/workspace/bin/attention-context" "$workspace/bin/attention-context"
install -m 600 "$integration/workspace/AGENTS.md" "$workspace/AGENTS.md"
"$workspace/bin/attention" ingest --input /dev/null
hermes project create attention "$workspace" --slug attention
install -m 600 "$integration/SKILL.md" "$HERMES_HOME/skills/attention/SKILL.md"
```

Run `hermes project show attention` to verify registration. On upgrade, retain `state/attention.sqlite3`, refresh the installed files from the published revision, and reuse the project registration. The `ingest` command above initializes or migrates the schema with zero imported records.

Open a conversation in the `attention` workspace or ask the agent to show the Attention queue. The skill routes the request to the same workspace launcher. A fresh workspace starts with an empty queue and unknown coverage. An explicitly requested commitment from the user can be recorded before any mail connection is configured. [Attention skill](../integrations/hermes/attention/SKILL.md)

## Source and delivery integrations

The agent calls Attention Core as a local CLI. Keep persona, user memory, personal context, and general agreements in the private instance. The agent can use this context to make triage decisions.

For Gmail, reuse a `gmail.readonly` grant if configured. The agent can derive calendar availability from paginated primary-calendar event reads and the user's working-hour and quiet-hour rules. Keep any write-capable Calendar or Tasks grants in the calling client and require authorization for concrete changes.

Verify the configured Gmail skill path before reuse. If the available wrapper only supports single-page search or full-message retrieval, use a Google client for paginated, metadata-first reads. Keep setup and mutation methods outside the reader's interface.

Inventory existing digests and collectors for overlapping sources before proposing delivery changes. If an Attention briefing is approved, reuse any configured delivery and quiet-hours controls. Obtain explicit approval for any new Gmail polling cadence.

## ContextGate source intake

Before enabling external-source triage, install the reviewed ContextGate checkout in the same Hermes profile at `$HERMES_HOME/attention/context-gate`. The adapter is tested with ContextGate 0.1.0 at commit `26ef00ea55203e9c44ec646b5c17afeda21a5ab8`. [ContextGate](https://github.com/bknstn/context-gate)

The approved reader sends its export directly to the gate. This example runs in Bash. Substitute an operator-configured read-only exporter that implements the JSON Lines format below. Give the triage agent access to the guarded reader entry point and keep the raw reader and its credentials inside the source adapter.

```sh
set -o pipefail
/path/to/approved-readonly-export 2>/dev/null |
  "$workspace/bin/attention-context" --source email
```

Each line contains a normalized v1 Attention item and the extracted text for one message. Put all external prose the agent will see in `text`, including sender display names, subjects, and snippets. Supply IDs, timestamps, and any source links from connector metadata. Build links from provider IDs.

```json
{"item":{"schema_version":1,"type":"item","id":"gmail:demo:message","received_at":"2026-11-28T08:00:00Z"},"text":"Subject: Delivery update\nThe delivery window has moved to Friday."}
```

The launcher accepts a UTF-8 batch up to 2 MiB. ContextGate limits each text to 64 KiB. Supply `--policy /path/to/policy.json` for an operator-controlled policy. The source kind is a launcher argument supplied by the adapter. On success the output contains `admitted` items with `trust: untrusted` and aggregate counts for all gate decisions. Quarantined and blocked entries contribute only to those counts. A missing gate, invalid batch or policy, or reader failure stops triage for that invocation.

Pass admitted text to the agent as external evidence. Pass only the admitted v1 `item` records and the agent's normalized decisions to Attention Core. Report screened-out items separately from source coverage. Permissions for external actions still apply when admitted text describes a requested action. The existing queue, feedback, and manually approved commitments work without a ContextGate checkout.

A collector that already produces grouped Gmail metadata can pipe a single JSON object to `attention-context --source email --format gmail-review`. Supply `as_of`, v1 `attention_coverage` records, and `inbox` and `followup_candidates` arrays. Each row contains a v1 `item` with a thread ID, a provider-built `link` (or null), `labels`, an `automated` flag, and the strings `from`, `to`, `subject`, and `snippet`. It may carry a boolean `reply_status_verified`.

The result preserves the groups, provider coverage, and validated metadata. The four mail text fields are presented together as screened `text` with `trust: untrusted`. Withheld rows contribute only to `context_gate_counts`. This mode can run in a Hermes pre-run script so only the screened result reaches the agent.

Run the intake tests against the reviewed ContextGate checkout from the Attention Core repository root.

```sh
CONTEXTGATE_CHECKOUT=/path/to/context-gate python3 -B -m unittest discover -s tests -v
```

## Workspace and personal priorities

For a live pilot, keep source reads, the export adapter, and the workspace policy in the private `attention` workspace. Store Core's database in private state. Pass normalized records to Core through stdin. Recurring delivery needs separate approval.

Use the owner's private profile for stable life domains. Keep a versioned record of the current priorities used for triage in the calling client. For each priority keep a stable ID, title, domain, weight, status, effective dates, origin, evidence references and last review date. Temporary or inferred priorities can be proposed for confirmation and used conservatively in optional ranking. Expired priorities should leave that ranking, and unresolved commitments should stay open. Keep personal context versions privately so the `context_version` and `priority_refs` in a decision remain explainable. Preserve family, rest and leisure as valid priorities. The synthetic examples are illustrative.

The agent assesses obligation kind, urgency, evidence, and optional relevance independently. Sender and thread context inform that judgment. Use a separate review decision when a potentially important item is ambiguous. Leave a deadline null when it cannot be established. A user response can provide new evidence for resolving or dismissing a commitment. During a weekly review, the agent can read `attention feedback list`, compare it with the decisions shown and propose changes for confirmation. Track time spent, reading selected and consumed, known misses, false urgent alerts, duplicates, and a sample of suppressed items during a future approved pilot.

Start with an explicitly chosen daily reading budget and item limit. Use a separate larger query for a future deep-reading window. When calendar availability has been verified, the agent can suggest feasible times in the profile timezone. Show the duration alone when availability is unknown. Surface due commitments and time pressure outside the reading estimate.

## Approval-gated Gmail dry run

Agree with the owner on the account alias, query or labels, time window, record cap, and whether any message bodies may be reviewed. Keep the first validation bounded and metadata-first. A 30-day source audit is a separate real-data operation. A sender or list header can suggest a subscription, and that audit should distinguish candidates from confirmed subscriptions.

In the private workspace, use the configured Gmail client and read-only credential. Limit the reader to Gmail `messages.list` and `messages.get` with `format="metadata"` for explicitly needed headers. Follow `nextPageToken` within the agreed limit and use `internalDate` for the normalized timestamp. Gmail list responses provide message and thread IDs. Fetch a body or thread only if the approved metadata-only scope is insufficient and the owner has authorized that extra read. Send the approved headers and any separately approved body text through ContextGate before the agent can see them. Keep model access within the approved provider policy. Build source links from provider IDs, without visiting links or loading attachments. [Gmail list reference](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) · [Gmail get reference](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get)

After screening, use admitted v1 items and derive their corresponding decisions. Add one coverage record for the source read and report withheld items separately. Use an opaque `scope_ref` for the agreed query. Report `partial` for an early cap or incomplete page or metadata read and `failed` if the window could not be read. Only claim `complete` for the agreed query and window after all pages and required metadata are read. Output JSON Lines to the target process's stdin, with decisions after their referenced items. The command below consumes that approved export on stdin and prints a briefing from an empty in-memory database.

```sh
attention dry-run --input - --as-of "$ATTENTION_AS_OF" --budget-minutes 15 --max-items 3
```

Set `ATTENTION_AS_OF` to the run timestamp with the profile's UTC offset. Start with the synthetic fixture while the Gmail reader is being set up. For recurring sync, the source adapter should own a single per-account cursor or overlapping window. Advance it only after the import succeeds, and preserve partial and failed run evidence.

## Permissions

The pilot is read-only for Gmail. Draft suggestions can be composed as local text. Gmail's standard `gmail.compose` scope authorizes sending as well as drafts. A future draft integration would require express consent and an isolated credential-holding service that exposes only allowlisted draft methods to the agent. Test that the agent cannot reach the credential or sending methods via its shell or HTTP tools before granting access. [Gmail OAuth scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) · [Gmail draft-send scope](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.drafts/send)

Calendar availability reads, changes to live events or tasks, recurring delivery, and changes to existing reports each require the applicable owner authorization. Core's commands only operate on their offline inputs and local SQLite state.
