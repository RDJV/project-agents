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

**What the plugin costs when you don't use it.** The names and descriptions of its three skills and its helper agent
load into every session of every project where the plugin is enabled: together about 1,100 characters. The skills
themselves load only when one runs. After a normal install that is every project on your machine. To have it in one
project only, install it there with a narrower scope, from a terminal in that project:

```bash
claude plugin install project-agents@project-agents-marketplace --scope local     # only you, only this project
claude plugin install project-agents@project-agents-marketplace --scope project   # everyone who works in this project
```

If it is already installed for your user, set `"project-agents@project-agents-marketplace": false` under
`enabledPlugins` in `~/.claude/settings.json` and `true` in the project's `.claude/settings.local.json`: the local
setting wins over the project's, and the project's over the user's.

## Commands

Everything works by asking in plain words; the slash commands do the same and are there when you want to be explicit.
Nothing is written to your project before you approved a proposal.

**Skills of the plugin**

| Command | Or ask | What it does |
|---|---|---|
| `/project-agents:generate-project-agents` | "Set up an agent team for this project" | Scans the project, proposes a team, and after your approval writes the agents, the block in `CLAUDE.md` and the `<project>-workflow` skill |
| `/project-agents:generate-project-agents` (again) | "Refresh the agent team" | Follows changes in your codebase: new roles, stale commands, agents that are no longer needed. Shows only the differences |
| `/project-agents:generate-project-agents` on a hand-built team | "Audit the agent team of this project" | Asks first: audit only, adopt, add missing roles, or replace. Audit only writes one report and nothing else |
| `/project-agents:improve-agents` | "Improve the agents of this project" | After a plugin update: brings your team to the new version and checks what it costs in tokens. Shows findings `I1`, `I2` … with a diff |
| `/project-agents:feedback` | "Send feedback about the project-agents plugin" | Drafts an anonymous improvement or idea for the maintainer. Posts nothing until you approved the exact text |

**Follow-ups inside a run**

| Ask | What it does |
|---|---|
| "Apply A1, A3 and A4" | Applies the audit findings you name; the others stay as they are. When one of them needs another finding, you are told which |
| "Run the audit on sonnet" | Runs the helper's audit, edits or improve task on a cheaper model, for this run. See "What the helper costs" |
| "Apply I2 and I5", "apply all", "none" | Applies the `improve-agents` findings you name and raises the version of each changed agent |
| "Use sonnet for the code-reviewer", "drop the docs-writer" | Changes the proposal. The choice is stored, so later runs keep it and don't ask again |
| "Let the code-reviewer always write a report" | Sets that agent's report level (`always`, `on-findings` or `never`) |

**In a project that has a team**

| Command | Or ask | What it does |
|---|---|---|
| `/<project>-workflow` | "Plan ABC-123", "implement this feature", "fix this bug" | The generated workflow: sizes the task, plans with the planner, asks your approval, implements, and verifies with the reviewers that apply |
| `/agents` | | Claude Code's own list of the agents in this project, with their model and tools |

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

**What the helper costs.** The plugin's own helper agent does the reading and writing of a run, on the most capable
model. For generating a team that is where the quality comes from. An audit, the edits for approved findings and an
`improve-agents` run are read-and-report work, and you can run them cheaper: say so in the session ("run the audit on
sonnet"), or store it for the project:

```bash
python project-agents/skills/generate-project-agents/scripts/manifest.py setting . helper_model=sonnet
```

The setting lives in the project's manifest, so a plugin update leaves it alone. An audit-only run writes no
manifest; there you say it in the session. A cheaper model costs less per run and may miss findings or weigh them
less well; the edits task loses least. Don't edit the helper's file in the plugin cache: an update overwrites it.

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
- It checks nine things: agent text that contradicts CLAUDE.md, commands that no longer match `package.json` or
  CI, paths that no longer exist (or exist on one person's machine only) and areas no agent covers, rules no tool
  enforces, tool sets versus role, model choice, overlap, consistency between agents, skills and CLAUDE.md, and how
  much instruction text loads into every agent start compared with the agents' own prompts.
- Findings are numbered `A1`, `A2` … with one of two severities (important, suggestion), and evidence as
  `path:line`. Each file gets a verdict: keep, update or retire. Findings that need your decision are listed apart
  from those that can be applied directly, and each decision comes as a question with its options, what each one
  changes, and a recommendation.
- A saving in size is stated as a count of characters before and after, or marked as an estimate.
- It never reports that your agents differ from the generator's format, and it doesn't count a team's size against
  it.
- It creates exactly one file, the report. Nothing under `.claude/`, nothing in CLAUDE.md, no manifest.

**Applying findings.** Say which findings you approve ("apply A1, A3 and A4"). The helper then writes an edits file
next to the report, with the exact old and new text per finding, and `apply_edits.py` applies them:

```bash
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <report>.edits.json --dry-run
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <report>.edits.json --ids A1,A3,A4
```

A finding is applied only when each of its edits matches exactly once; otherwise nothing is written. A finding that
depends on another one is refused when you leave that other one out, with its id in the message. The run lists every
changed file with its size before and after. If your project has its own improvement skill, it can take the edits
file instead.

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
  The GitHub CLI is offered only when it is installed and signed in; several drafts each get their own link.
- The issue is public, in [this repository's issues](https://github.com/RDJV/project-agents/issues).
- Posting needs a GitHub account, and the issue appears under that account's name. The text is anonymous; the
  sender is not.
- Don't want to be asked? Say no once; in a project with a manifest the choice is stored (`feedback=never`).

## Requirements

Python 3.8 or newer on the PATH (`python` on Windows, `python3` elsewhere). The scripts use the standard library only.

The scripts accept paths in any shell style (`C:\dir`, `C:/dir`, Git Bash `/c/dir`). `scan_project.py . --commands`
prints the commands for your machine, ready to copy into PowerShell or Git Bash.

## Scripts

Claude runs these for you; you can also run them yourself to look at a team. All of them only read, except where
noted. From a clone of this repository (use `python3` on macOS and Linux):

| Command | What it does |
|---|---|
| `python project-agents/skills/generate-project-agents/scripts/scan_project.py . --out auto` | Scans the project: stack, commands, existing agents and what they cost. Writes the result to a temp file and prints its path |
| `python …/scripts/scan_project.py . --commands` | Prints the commands below with full paths for your machine, ready for PowerShell or Git Bash |
| `python …/scripts/manifest.py check .` | What the plugin generated here, what you edited or deleted since, your stored choices, and the plugin version the team matches |
| `python …/scripts/manifest.py changed .` | Which generated files differ from what the plugin wrote, and whether the team is up to date with the plugin |
| `python …/scripts/manifest.py setting . feedback=never` | Stores a project setting, here: don't offer to send feedback. **Writes** the manifest. Without `KEY=VALUE` it only shows the settings |
| `python …/scripts/manifest.py setting . helper_model=sonnet` | Runs the helper's audit, edits and improve tasks on a cheaper model in this project. **Writes** the manifest |
| `python …/scripts/validate_agents.py .claude/agents --claude-md CLAUDE.md` | Checks the agent files and the table in `CLAUDE.md`: errors, and warnings about cost |
| `python …/scripts/claude_md_block.py show CLAUDE.md` | Prints the block the plugin manages in `CLAUDE.md` |
| `python …/scripts/apply_edits.py . <report>.edits.json --dry-run` | Shows as a diff what approved findings would change. Without `--dry-run` it **writes** them |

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
before 1.6, the report levels and the cost warnings of the validator, the kinds of guard leads, a workspace whose
conventions differ per kind of file, dependencies between findings, and the length of the plugin's own descriptions.

Version 1.4.0 was run on a real project; the existing-team mode of 1.5.0 came out of that run. The audit and the
apply step of 1.5.0 were tried once on a test project with planted defects, with a stand-in for the helper agent:
the audit wrote one file, in the project's language and at the project's report path, and the approved findings
were applied by id. The feedback skill has not yet posted a real issue.

Version 1.6.0 was tried on a small sample project, on Windows, with a stand-in that followed the helper agent's
file. A fresh team came out with no validator warnings. A team built by the installed 1.5.0 plugin, with one agent
edited by hand, was read as "1.5.0 or older"; `improve-agents` proposed 16 findings, left the hand-edited agent
alone, and the approved ones were applied, bumped and recorded. Not yet done: a run of 1.6.0 as an installed plugin,
a run with real `/usage` data, and a before-and-after measurement of tokens on a real ticket.

Version 1.7.0 answers feedback from audits of two real projects with hand-built teams. Its changes to the scripts
are covered by tests; the changed audit format and the helper's model choice have not yet been run on a real project.

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Roland Ossevoort. If you redistribute this plugin or build on it, keep the [NOTICE](NOTICE) file
with your version and credit Roland Ossevoort as the original author.
