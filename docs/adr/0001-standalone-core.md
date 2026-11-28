# ADR 0001 — Keep Attention Core a standalone CLI

Status: Accepted for the synthetic slice

AI Buddy already separates orchestration from domain engines. Use Python 3.11+ to match its local CLI conventions and SQLite for durable state. Exchange versioned JSON Lines over stdin. Python's standard library is sufficient at runtime.

Core owns normalized item identity, decision revisions, commitment state, feedback and deterministic briefing inputs. A decision carries the Buddy policy version, a private context version reference and priority references needed to explain its ranking. Buddy owns the private profile, judgment about message evidence, source retrieval, sync cursors, approval, scheduling, Calendar availability and delivery. The existing Buddy conversation ledger continues to own general agreements. An Attention commitment tracks an evidence-linked obligation selected for triage.

Reuse the deployed Google Python client and shared credential in Buddy through a small Gmail reader limited to read methods. The existing one-page search is suitable for lookup, and the installed Gmail skill path needs verification before reuse. The reader can report the exact window covered to Core. Keep rolling sync and its cursor in Buddy once volume warrants them. The first slice accepts synthetic or offline exports and needs no Google client, credentials, scheduler or LLM.
