---
name: attention
description: Open the Attention workspace's persistent queue for a briefing, track a user-approved commitment, or record feedback.
---

# Attention

Use the named `attention` Hermes project at `$HOME/workspace/attention`. Read its `AGENTS.md` before applying decisions or changing commitments.

The operational command uses the real workspace database:

```sh
"$HOME/workspace/attention/bin/attention" queue
```

Pass an explicit `--as-of` timestamp with the user's UTC offset when presenting a briefing. Use the requested optional reading budget or the CLI default. Reply in the user's language. Show commitments, items for review and optional reading separately, and report unknown or incomplete source coverage. If the workspace command fails, report the workspace error rather than substituting a demo.

For a user-approved commitment or feedback, follow the workspace instructions. Do not populate the workspace with example records. For real Gmail or Calendar reads, first obtain explicit approval for the proposed scope. For source triage, use the approved reader that pipes its results through the workspace's `bin/attention-context` before showing any text to the model. If that path is unavailable, report the intake as unavailable. The CLI has no provider credentials or provider-write commands.
