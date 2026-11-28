# Attention Core

Attention Core is an offline CLI for tracking commitments and building a reading queue that fits a time budget. Any AI agent or other client can supply structured decisions as JSON Lines. Core stores evidence and feedback in SQLite and outputs briefings as JSON.

## Quick start

With Python 3.11 or newer, run this synthetic example from the repository root:

```sh
python3 -m attention_core dry-run --input examples/briefing.jsonl \
  --as-of 2026-11-28T10:00:00+01:00 --budget-minutes 15
```

Install the `attention` command with `python3 -m pip install .` in your Python environment. Use `attention ingest` to import items, `attention decision apply` to record decisions, and `attention queue` to build a briefing.

[CLI reference](docs/cli.md) · [Architecture decisions](docs/adr/) · [Releases](docs/releases.md)
