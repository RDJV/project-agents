---
name: status
description: >-
  Shows the state of this project's agent team on one screen: version against the plugin, what you changed, what
  an agent start loads, and the next step.
disable-model-invocation: true
---

# Status of the agent team

One screen that answers "where does my team stand, and what should I do next?". It reads; it writes nothing and
starts no agent. It runs only when the user types `/project-agents:status`, so it costs nothing in other sessions.

## Steps

1. Run the status script of the `generate-project-agents` skill on the folder the session started in
   (`python` on Windows, `python3` elsewhere):

   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/skills/generate-project-agents/scripts/team_status.py" .
   ```

   If that variable shows up unexpanded, use the folder `generate-project-agents/scripts` next to the folder this
   SKILL.md was loaded from. If Python can't be started, follow "When Python is missing" in the
   `generate-project-agents` skill: say what is missing and stop; don't rebuild the summary by hand.
2. Show the output as it is, in a code block. Don't summarise it and don't add findings of your own: the script
   states what it measured, and an opinion about the team is what an audit is for.
3. Under it, say in one or two sentences what the first line under `Next:` means for this project, in the user's
   language. When it names a command, say that the user can type it or ask in plain words.
4. Stop. Don't start the next step yourself: the user chooses.

## What the lines mean

| Line | Meaning |
|---|---|
| `State` | `generated`: the plugin wrote the team. `mixed`: generated agents next to hand-built ones. `adopted`: a hand-built team registered as the user's. `unmanaged`: a hand-built team the plugin has never looked at. `none`: no agents |
| `Version` | The plugin version the team was generated with or last upgraded to, next to the installed one. "Changed for teams since" lists the releases whose changelog changes the files of a team; only those give `improve-agents` work |
| `Agents` | Per agent its version, model and effort, and whose it is: `unchanged` (as the plugin wrote it), `edited by you` (a later run asks before touching it), `yours` or `adopted` (never touched) |
| `Start` | The characters of CLAUDE.md and unscoped rule files every agent start loads, and how that compares with the median agent prompt. Above 2 times, `streamline-agents` is worth a look |
| `Next` | The most useful step first. A `choose-models` line means an agent is fixed to a model version that has a successor, by the facts this plugin version ships with |
| `Choices` | What the user stored: settings, rejected roles and overrides. Later runs keep them |

## Related requests

- **"Why did I get a notice at session start?"** The plugin's `SessionStart` hook runs the same script with
  `--hook`. It speaks only when a release since the team's version changed what a team gets. To turn it off in
  this project:

  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/generate-project-agents/scripts/manifest.py" setting . update_notice=never
  ```

- **"Remove the team."** That is the `generate-project-agents` skill's job ("Remove the agent team of this
  project"): it shows what would go and what stays before anything is deleted.
- **"What does it cost in tokens?"** `python "${CLAUDE_PLUGIN_ROOT}/skills/generate-project-agents/scripts/usage_report.py" .`
  counts the tokens of the project's recent sessions per agent. `improve-agents` uses the same numbers.
