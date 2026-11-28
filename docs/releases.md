# Releases

Attention Core uses Semantic Versioning. During the initial `0.x` series, use a patch release for compatible fixes and a minor release for features or breaking changes. Explain breaking changes and any required upgrade steps in the release notes.

The package version is defined in [`attention_core/__init__.py`](../attention_core/__init__.py) and is available through `attention --version`. Git release tags use the form `v0.1.0`. The JSON Lines contract and SQLite migrations are versioned independently. A package release can retain existing contract and database versions.

To prepare a release, update the package version and the release notes, then run the test suite and verify the installed CLI:

```sh
python3 -B -m unittest discover -s tests -v
attention --version
```

Commit the reviewed changes and create an annotated tag on that commit. For example, to publish `0.1.1` from `main`:

```sh
git tag -a v0.1.1 -m "Attention Core 0.1.1"
git push --atomic origin main refs/tags/v0.1.1
```

## 0.5.0 — 2026-11-28

- Adds a Gmail metadata review format for screening grouped inbox and follow-up results before model triage.
- Retains provider coverage records and reports withheld counts separately. The JSON Lines and SQLite versions stay at v1.

## 0.4.0 — 2026-11-28

- Adds a ContextGate intake command for the optional Hermes workspace. Only admitted external text reaches triage, tagged as untrusted. Quarantined and blocked items are counted and omitted.
- On upgrade, install the new workspace launcher and keep a separate ContextGate checkout for source intake. The JSON Lines and SQLite versions stay at v1. [Hermes setup](hermes.md)

## 0.3.0 — 2026-11-28

- Adds a named Hermes workspace layout with a CLI launcher and persistent, workspace-local SQLite state.
- Routes the Attention skill to the live workspace queue. The synthetic fixture remains available through the standalone CLI.

## 0.2.0 — 2026-11-28

- Adds an optional Hermes skill for running and presenting the synthetic briefing. The skill runs on demand and uses the offline CLI.

## 0.1.0 — 2026-11-28

- Establishes the offline CLI for importing items, managing commitments and feedback, and generating budgeted reading queues.
- Introduces JSON Lines contract v1, SQLite migration 1, and an in-memory dry run with a synthetic fixture.
