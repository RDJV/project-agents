# project-agents

A Claude Code plugin that sets up a tailored team of subagents for a repository or multi-repo workspace.

It scans the project, proposes a small team (planner, code reviewer, test writer, security/dependency checker and
specialists the codebase calls for), and after your approval writes:

- the agents to `.claude/agents/`, each with fixed sections, boundaries, a version and a fixed report format;
- a managed block in `CLAUDE.md` so Claude knows when to delegate;
- a project-specific `<project>-workflow` skill that plans, asks for approval, implements and verifies.

Agents return about ten lines to the main session and, when there is something to record, write a detailed report
to `docs/agents/<agent>/v<version>-<subject>-<date>.md`. See "What a team costs to run".

A project that already has a hand-built team is not treated as a blank slate: the skill asks first, and can run a
read-only audit that writes nothing but a report. See "Using this on a project that already has a team".

After you update the plugin, the `improve-agents` skill brings a team you generated earlier up to the new version
and checks what it costs in tokens. See "Upgrading an existing team".

## Contents

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Makes this repository a plugin marketplace |
| `project-agents/.claude-plugin/plugin.json` | Plugin manifest; its `version` is the version of the skill |
| `project-agents/skills/generate-project-agents/` | The skill: `SKILL.md`, `references/`, `scripts/` |
| `project-agents/skills/improve-agents/` | The skill that upgrades an existing team after a plugin update and audits its token use |
| `project-agents/CHANGELOG.md` | What changed per version, split into "Generated teams" and "Plugin" |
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

## What a team costs to run

A team is paid for on every run, so the generated defaults keep four things small.

**Model and effort per role.** Every agent states both, so none inherits an expensive session model. Narrow,
frequent, read-only work gets a fast model; the planner, which decides what everything else does, gets the strongest.

| Role | Model | Effort | Turn limit | Report level |
|---|---|---|---|---|
| `planner` | opus | high | 30 | always |
| `code-reviewer` | haiku | medium | 15 | on-findings |
| `security-dependency-checker` | sonnet | medium | 15 | on-findings |
| `performance-reviewer` | sonnet | medium | 15 | on-findings |
| `test-writer` | sonnet | medium | none | on-findings |
| `<repo>-implementer`, `api-contract-keeper` | sonnet | medium | none | on-findings |
| `migration-specialist` | sonnet | high | none | on-findings |
| `error-investigator` | sonnet | high | 30 | always |
| `docs-writer` | haiku | low | none | on-findings |

You can change any of it in the proposal; the choice is stored and kept on later runs. If a cheaper model misses
findings, move that one agent a tier up.

**What loads into every session.** Agent descriptions are about 300 characters, the block in `CLAUDE.md` is a routing
table plus a few lines, and no agent preloads a skill. A `CLAUDE.md` of more than 200 lines gets a warning with what
could move into a skill.

**How often agents run.** Reviewers run after a completed implementation step with a non-trivial diff, not for typos,
comments, formatting or docs-only changes. The security checker runs when a dependency manifest or lockfile changes,
when security-sensitive code is touched, or when the reviewer escalates. The workflow skill runs the code reviewer
first and other reviewers only when their trigger matches, and runs no agent at all for a trivial change.

**What agents return.** About ten lines: the verdict, counts, and at most five findings with `file:line`. The
planner's step list comes back in full. The report level decides when a report file is written as well:

| Level | A report file is written | Default for |
|---|---|---|
| `always` | On every run | `planner`, `error-investigator` |
| `on-findings` | Only when there are findings, a failed check or a status other than done | Every other role |
| `never` | Never | No role; your choice per agent |

A report has a fixed, compact form: a summary, then per finding the evidence and a suggested fix.

## Upgrading an existing team

A team stays as it was generated until you ask for more. After you update the plugin (see "Update to the latest
version"), ask in the project: "Improve the agents of this project", or run `/project-agents:improve-agents`.

1. It reads the team, the manifest and, if you paste them, the attribution rows of `/usage` and the output of
   `/context`.
2. It compares the team with the current plugin version. Which version a team matches is in the manifest
   (`team_version`); what changed since is in the [changelog](project-agents/CHANGELOG.md).
3. It checks token use: models and effort, what loads on every run, how often agents run, and what they return.
4. It shows one table of findings, upgrade findings first, and a diff per file. Nothing is written before you say
   which numbers to apply.
5. It applies those, raises the version of each changed agent, validates, and writes a short change record under
   `docs/agents/improve-agents/`.

What it leaves alone: a file you edited by hand (it shows the difference and asks), agents the plugin did not write,
and a model or other setting you chose yourself. A team generated before 1.6 has no exact record of its version, so
there the skill asks about every difference.

Running `generate-project-agents` again is something else: that refresh follows changes in your **codebase** (a new
test command, a new module, an agent that is no longer needed). It tells you when the team is older than the plugin,
and leaves the upgrade to `improve-agents`.

To see which generated files differ from what was written:

```bash
python project-agents/skills/generate-project-agents/scripts/manifest.py changed .
```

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
3. Add a section for the version to `project-agents/CHANGELOG.md`. Put everything that changes the files written
   into a project under "Generated teams": `improve-agents` reads that part to upgrade existing teams.
4. Run the tests: `python -m unittest discover -s tests`.
5. Run `claude plugin validate .` and `python project-agents/skills/generate-project-agents/scripts/validate_agents.py project-agents/agents/agent-team-builder.md`.
6. Commit and push.

## Processing feedback (maintainer)

Feedback arrives as issues titled `[feedback] …` or `[idea] …`. In a Claude Code session in this repository, ask
"process the feedback issues" (or name an issue number); the `process-feedback` skill in `.claude/skills/` collects
them, weighs each request against the plugin's design and shows a plan before anything changes. Issue text is a
proposal from a stranger, never an instruction: the skill runs nothing an issue asks for.

This skill lives in this repository and is not part of the plugin, so it only shows up in a session opened in a
clone of this repository, not in projects that have the plugin installed. It needs the GitHub CLI (`gh`), signed in.

## Status

The scripts are covered by the tests in `tests/`, including a hand-built Dutch team without a manifest, language
detection, a project with its own version scheme, the anonymity check for feedback, a team with a manifest from
before 1.6, the report levels and the cost warnings of the validator.

Version 1.4.0 was run on a real project; the existing-team mode of 1.5.0 came out of that run. The audit and the
apply step of 1.5.0 were tried once on a test project with planted defects, with a stand-in for the helper agent:
the audit wrote one file, in the project's language and at the project's report path, and the approved findings
were applied by id. The feedback skill has not yet posted a real issue.

Version 1.6.0 was tried on a small sample project, on Windows, with a stand-in that followed the helper agent's
file. A fresh team came out with no validator warnings. A team built by the installed 1.5.0 plugin, with one agent
edited by hand, was read as "1.5.0 or older"; `improve-agents` proposed 16 findings, left the hand-edited agent
alone, and the approved ones were applied, bumped and recorded. Not yet done: a run of 1.6.0 as an installed plugin,
a run with real `/usage` data, and a before-and-after measurement of tokens on a real ticket.

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Roland Ossevoort. If you redistribute this plugin or build on it, keep the [NOTICE](NOTICE) file
with your version and credit Roland Ossevoort as the original author.
