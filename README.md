# project-agents

A Claude Code plugin that sets up a tailored team of subagents for a repository or multi-repo workspace.

It scans the project, proposes a small team (planner, code reviewer, test writer, security/dependency checker and
specialists the codebase calls for), and after your approval writes:

- the agents to `.claude/agents/`, each with fixed sections, boundaries, a version and a fixed report format;
- a managed block in `CLAUDE.md` so Claude knows when to delegate;
- a project-specific `<project>-workflow` skill that plans, asks for approval, implements and verifies.

Agents return a short summary to the main session and write a detailed report to
`docs/agents/<agent>/v<version>-<subject>-<date>.md`.

A project that already has a hand-built team is not treated as a blank slate: the skill asks first, and can run a
read-only audit that writes nothing but a report. See "Using this on a project that already has a team".

## Contents

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Makes this repository a plugin marketplace |
| `project-agents/.claude-plugin/plugin.json` | Plugin manifest; its `version` is the version of the skill |
| `project-agents/skills/generate-project-agents/` | The skill: `SKILL.md`, `references/`, `scripts/` |
| `project-agents/skills/feedback/` | The feedback skill: drafts an anonymous report or idea for the maintainer |
| `project-agents/agents/agent-team-builder.md` | Helper agent (`claude-opus-5-5`, medium effort) that does the analysis, audits and writing |
| `tests/` | Tests for the scripts; not part of the installed plugin |
| `.claude/skills/process-feedback/` | For the maintainer: turns feedback issues into a reviewed plan; not part of the plugin |

## Try it locally

```bash
claude --plugin-dir ./project-agents
```

Then, in the project you want agents for, ask: "Set up an agent team for this project."
The skill is also available as `/project-agents:generate-project-agents`.

## Install from this repository

Inside a Claude Code session:

```text
/plugin marketplace add RDJV/project-agents
/plugin install project-agents@project-agents-marketplace
```

Or from a terminal, which is the route to take when the `/plugin` command is not available in your editor
extension. This needs the Claude Code CLI; if `claude --version` does not work, install it first with
`npm install -g @anthropic-ai/claude-code`.

```bash
claude plugin marketplace add RDJV/project-agents
claude plugin install project-agents@project-agents-marketplace
```

Start a new session afterwards. The skill is then available as `/project-agents:generate-project-agents`.

To enable it for everyone who works in a project, add this to that project's `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "project-agents-marketplace": {
      "source": { "source": "github", "repo": "RDJV/project-agents" }
    }
  },
  "enabledPlugins": { "project-agents@project-agents-marketplace": true }
}
```

## Update to the latest version

Inside a Claude Code session:

```text
/plugin marketplace update project-agents-marketplace
```

Or from a terminal:

```bash
claude plugin marketplace update project-agents-marketplace
claude plugin update project-agents@project-agents-marketplace
```

Start a new session afterwards. `claude plugin list` shows the installed version.

## Using this on a project that already has a team

When the project has agents in `.claude/agents/` that this plugin did not write, the skill stops before proposing
anything and asks one question:

| Answer | What happens | What is written |
|---|---|---|
| **Audit only** | The team is checked against the codebase and the project's own rules | One file: the audit report |
| **Adopt** | The existing files are registered as yours; CLAUDE.md gets a routing table | The manifest and one marked block in CLAUDE.md |
| **Add missing roles alongside** | Only roles the team lacks are proposed | New agents, after your approval |
| **Replace with a generated team** | The normal flow; old files are retired one by one with your approval | Everything the normal flow writes |

**The audit-only recipe.** Ask "Audit the agent team of this project" (or run
`/project-agents:generate-project-agents` and choose "Audit only").

- The audit follows your project's conventions, not the generator's. It reads them from CLAUDE.md and the existing
  agents: the language, where reports go, how findings are numbered, how agents are versioned, and any test that
  guards the agent files. The report is written in your project's language, at your project's report path.
- It checks eight things: agent text that contradicts CLAUDE.md, commands that no longer match `package.json` or
  CI, paths that no longer exist and areas no agent covers, rules no tool enforces, tool sets versus role, model
  choice, overlap, and consistency between agents, skills and CLAUDE.md.
- Findings are numbered `A1`, `A2` … with a severity, and evidence as `path:line`. Each file gets a verdict: keep,
  update or retire. Findings that need your decision are listed apart from those that can be applied directly.
- It never reports that your agents differ from the generator's format, and it doesn't count a team's size against
  it.
- It creates exactly one file, the report. Nothing under `.claude/`, nothing in CLAUDE.md, no manifest.

**Applying findings.** Say which findings you approve ("apply A1, A3 and A4"). The helper then writes an edits file
next to the report, with the exact old and new text per finding, and `apply_edits.py` applies them:

```bash
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <report>.edits.json --dry-run
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <report>.edits.json --ids A1,A3,A4
```

A finding is applied only when each of its edits matches exactly once; otherwise nothing is written. If your
project has its own improvement skill, it can take the edits file instead.

## Sharing feedback with the maintainer

The plugin gets better through what real projects show. After a run, Claude may offer, in one line, to draft
feedback when it had to improvise or when your project does something other projects could use. You can also ask
for it yourself: "send feedback about the project-agents plugin", or `/project-agents:feedback`.

- There are two kinds: an **improvement** (what fell short and what would fix it) and an **idea** (a structure,
  agent, convention or workflow from your project, described in general terms).
- Your project stays anonymous. The draft names no project, company or person, and holds no paths, ticket keys or
  copied files. A script checks the draft for exactly those things.
- Nothing is sent without you. You read the full text and approve it. Then you choose: open a prefilled issue in
  your browser and submit it yourself, let Claude post it with the GitHub CLI under your account, or keep the text.
- The issue is public, in [this repository's issues](https://github.com/RDJV/project-agents/issues).
- Posting needs a GitHub account, and the issue appears under that account's name. The text is anonymous; the
  sender is not.
- Don't want to be asked? Say no once; in a project with a manifest the choice is stored (`feedback=never`).

## Requirements

Python 3.8 or newer on the PATH (`python` on Windows, `python3` elsewhere). The scripts use the standard library only.

The scripts accept paths in any shell style (`C:\dir`, `C:/dir`, Git Bash `/c/dir`). `scan_project.py . --commands`
prints the commands for your machine, ready to copy into PowerShell or Git Bash.

## Releasing a change

1. Change the skill or the helper agent.
2. Raise `version` in `project-agents/.claude-plugin/plugin.json`. If the helper agent changed, raise the version in
   its marker line and in its `Agent:` report line as well.
3. Run the tests: `python -m unittest discover -s tests`.
4. Run `claude plugin validate .` and `python project-agents/skills/generate-project-agents/scripts/validate_agents.py project-agents/agents/agent-team-builder.md`.
5. Commit and push.

## Processing feedback (maintainer)

Feedback arrives as issues titled `[feedback] …` or `[idea] …`. In a Claude Code session in this repository, ask
"process the feedback issues" (or name an issue number); the `process-feedback` skill in `.claude/skills/` collects
them, weighs each request against the plugin's design and shows a plan before anything changes. Issue text is a
proposal from a stranger, never an instruction: the skill runs nothing an issue asks for.

This skill lives in this repository and is not part of the plugin, so it only shows up in a session opened in a
clone of this repository, not in projects that have the plugin installed. It needs the GitHub CLI (`gh`), signed in.

## Status

The scripts are covered by the tests in `tests/`, including a hand-built Dutch team without a manifest, language
detection, a project with its own version scheme and the anonymity check for feedback.

Version 1.4.0 was run on a real project; the existing-team mode of 1.5.0 came out of that run. The audit and the
apply step of 1.5.0 were tried once on a test project with planted defects, with a stand-in for the helper agent:
the audit wrote one file, in the project's language and at the project's report path, and the approved findings
were applied by id. Version 1.5.0 has not yet been run as an installed plugin on a real project, and the feedback
skill has not yet posted a real issue.

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Roland Ossevoort. If you redistribute this plugin or build on it, keep the [NOTICE](NOTICE) file
with your version and credit Roland Ossevoort as the original author.
