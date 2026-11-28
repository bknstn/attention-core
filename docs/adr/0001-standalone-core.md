# ADR 0001 — Keep Attention Core a standalone CLI

Status: Accepted for the synthetic slice

Keep orchestration in the calling client and expose Core as a local CLI. Use Python 3.11+ and SQLite for durable state. Accept versioned JSON Lines over stdin so any client can supply records. Python's standard library is sufficient at runtime.

Core owns normalized item identity, decision revisions, commitment state, feedback and deterministic briefing inputs. A decision carries the client's policy version, a private context version reference and priority references needed to explain its ranking. The client owns the private profile, judgment about message evidence, source retrieval, sync cursors, approval, scheduling, calendar availability and delivery. General agreements stay in the system that recorded them. An Attention commitment tracks an evidence-linked obligation selected for triage.

Source adapters can report the exact window they covered to Core. Keep recurring sync and its cursor in the calling client. The first slice accepts synthetic or offline exports.
