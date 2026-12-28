<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo/svg/logo-wordmark-dark.svg">
  <img src="docs/logo/svg/logo-wordmark.svg" alt="project-agents logo" width="440">
</picture>

# project-agents

A Claude Code plugin that sets up a team of subagents fitted to your repository or multi-repo workspace, and keeps
that team current and cheap to run.

It scans the project and proposes a small team: a planner, a code reviewer, a test writer, a security and dependency
checker, and the specialists your codebase gives evidence for. After you approve, it writes:

- the agents to `.claude/agents/`, each with a stated model, fixed boundaries, a version and a fixed report format;
- a marked block in `CLAUDE.md`, so Claude knows when to delegate;
- a `<project>-workflow` skill that plans, asks for your approval, implements and verifies.

Nothing is written before you approve a proposal, and everything it writes can be taken out again with one command.

## Quick start

Inside a Claude Code session:

```text
/plugin marketplace add RDJV/project-agents
/plugin install project-agents@project-agents-marketplace
```

Start a new session in the project you want agents for and ask:

```text
Set up an agent team for this project
```

Claude scans the project, shows a proposal and asks its questions on one screen. Approve, and the team is written.
From then on, ask "plan ABC-123" or "implement this feature" and the workflow starts on its own. Type
`/project-agents:status` at any time to see where the team stands and what to do next.

You need Python 3.8 or newer on your PATH; see "Requirements". No `/plugin` command in your editor? See "Install:
other routes".

## What a proposal looks like

An example for a small TypeScript project. Yours follows what the scan finds in your project.

```text
Proposed team (4 agents)

| Agent                       | Purpose                     | Model / effort  | Report      | Chosen on                              |
|-----------------------------|-----------------------------|-----------------|-------------|----------------------------------------|
| planner                     | Implementation plans        | opus / high     | always      | Always included                        |
| code-reviewer               | Reviews a finished step     | haiku / medium  | on-findings | eslint in package.json, CI runs lint   |
| test-writer                 | Tests for changed behaviour | sonnet / medium | on-findings | vitest, tests/ with 14 files           |
| security-dependency-checker | Dependencies, sensitive code| sonnet / medium | on-findings | package-lock.json, auth code in src/   |

Left out: migration-specialist (no migrations found), docs-writer (docs are one README).

Will write:
  .claude/agents/<4 files>
  .claude/skills/parcel-tracker-workflow/SKILL.md
  CLAUDE.md (one marked block; the rest of the file stays yours)
Reports go to docs/agents/<agent>/, committed.

1. The team:   Approve as proposed / Change something / Stop
2. Reports:    docs/agents, committed / docs/agents, ignored by git / Another folder
```

In a public repository "ignored by git" comes first: a committed report describes weaknesses to everyone who reads the
code. The scan also names lines in tracked files that look like a secret, without the value; it is a check on common
patterns, not a complete secret scan.

Say "use sonnet for the code-reviewer" or "drop the test-writer" and the proposal changes; the choice is stored, so
later runs keep it.

## How it fits together

The left part is your project: you set up a team once, use it every day, and tune it after a task. The right part is
the feedback loop: what a run in your project shows reaches the maintainer on GitHub, comes back as a new plugin
version, and reaches your team once you update and run `improve-agents`. Dashed arrows are optional.

```mermaid
flowchart TD
    subgraph project["Your project"]
        install["Install the plugin once<br/>/plugin install project-agents@project-agents-marketplace"]
        generate["/project-agents:generate-project-agents<br/>scan, proposal, your approval"]
        team["The team: agents, a block in CLAUDE.md<br/>and the /#lt;project#gt;-workflow skill"]
        work["Daily work<br/>/#lt;project#gt;-workflow: plan, approve, build, review"]
        improve["/project-agents:improve-agents<br/>retro on a session, or a token audit"]
        streamline["/project-agents:streamline-agents<br/>each agent loads only the rules of its role"]
        models["/project-agents:choose-models<br/>model and effort per agent, with advice"]
        status["/project-agents:status<br/>where the team stands, and the next step"]
        install --> generate --> team --> work
        work -->|"after a task"| improve
        improve -->|"changes you approved"| team
        team -.->|"agents start heavy"| streamline
        streamline -.-> team
        team -.->|"a new model, or another balance"| models
        models -.-> team
        team -.->|"any time"| status
    end

    subgraph feedbackLoop["Feedback loop"]
        feedback["/project-agents:feedback<br/>anonymous draft, posted only after your yes"]
        issue["GitHub issue: [feedback] or [idea]<br/>or a [result] as a comment"]
        maintainer["Maintainer weighs it<br/>plan, change, tests"]
        release["New plugin version<br/>CHANGELOG.md says what changed"]
        feedback --> issue --> maintainer --> release
    end

    generate -.->|"a run fell short, or proved a change"| feedback
    improve -.->|"a run fell short, or proved a change"| feedback
    release --> update["You update the plugin<br/>claude plugin update project-agents@project-agents-marketplace<br/>then start a new session"]
    update -->|"a session start says when the team is behind<br/>/project-agents:improve-agents brings it to the new version"| team
```

Updating is up to you: an installed plugin does not change by itself. After an update, `improve-agents` reads the
"Generated teams" part of the changelog and proposes only what applies to your team; a release that changes
nothing there needs no step in your project, and gives no notice at session start.

## Commands

Everything works by asking in plain words; the slash commands do the same and are there when you want to be explicit.
Nothing is written to your project before you approved a proposal. The two "typed only" commands start only when
you type them.

**Skills of the plugin**

| Command | Or ask | What it does |
|---|---|---|
| `/project-agents:generate-project-agents` | "Set up an agent team for this project" | Scans the project, proposes a team, and after your approval writes the agents, the block in `CLAUDE.md` and the `<project>-workflow` skill |
| `/project-agents:generate-project-agents` (again) | "Refresh the agent team" | Follows changes in your codebase: new roles, stale commands, agents that are no longer needed. Shows only the differences |
| `/project-agents:generate-project-agents` on a hand-built team | "Audit the agent team of this project" | Asks first: audit only, adopt, add missing roles, or replace. Audit only writes one report, and asks whether to remember that choice |
| `/project-agents:improve-agents` | "Improve the agents of this project" | After a plugin update: brings your team to the new version and checks what it costs in tokens. Shows findings `I1`, `I2` … with a diff |
| `/project-agents:improve-agents` (retro) | "Run a retro on this session" | After a finished task: what went well and wrong, whether earlier changes worked, and at most five proposed changes to the agents. Works on a hand-built team too |
| `/project-agents:streamline-agents` | "Make the agents of this project start lighter" | Measures what every agent start loads, and guides you step by step through moving the rules agents need into skills per role. One agent is converted and checked first |
| `/project-agents:choose-models` | "Choose the models of my agents", "there is a new model, update my agents" | Looks up the current models, shows what each agent runs on, gives advice per agent with the reason, and lets you click your choice. See "Choosing models and effort yourself" |
| `/project-agents:status` | Typed only | One screen: the team's version against the plugin, which files you changed, what an agent start loads, your stored choices, and the next step. Reads only. It costs nothing in sessions where you don't type it |
| `/project-agents:generate-project-agents` (remove) | "Remove the agent team of this project" | Shows what would be deleted and what stays, then removes what the plugin wrote after your yes. See "Removing the team" |
| `/project-agents:feedback` | Typed only | Drafts an anonymous improvement, idea or test result for the maintainer. Posts nothing until you approved the exact text. It costs nothing in sessions where you don't type it |

**Follow-ups inside a run**

| Ask | What it does |
|---|---|
| "Apply A1, A3 and A4" | Applies the audit findings you name; the others stay as they are. When one of them needs another finding, you are told which |
| "Run the audit on sonnet" | Runs the helper's audit, edits or improve task on a cheaper model, for this run. See "What the helper costs" |
| "Apply I2 and I5", "apply all", "none" | Applies the `improve-agents` findings you name and raises the version of each changed agent |
| "Apply RP1 and RP3" | Applies the retro proposals you name, with one version step per changed file and a record of which proposal caused it |
| "Use sonnet for the code-reviewer", "drop the docs-writer" | Changes the proposal. The choice is stored, so later runs keep it and don't ask again |
| "Let the code-reviewer always write a report" | Sets that agent's report level (`always`, `on-findings` or `never`) |

**In a project that has a team**

| Command | Or ask | What it does |
|---|---|---|
| `/<project>-workflow` | "Plan ABC-123", "implement this feature", "fix this bug" | The generated workflow: sizes the task, plans with the planner, asks your approval, implements, and verifies with the reviewers that apply |
| `/agents` | | Claude Code's own list of the agents in this project, with their model and tools |

## Install: other routes

"Quick start" has the two commands for inside a session. When the `/plugin` command is not available in your editor
extension, install from a terminal. That needs the Claude Code CLI; if `claude --version` does not work, install it
first with `npm install -g @anthropic-ai/claude-code`.

```bash
claude plugin marketplace add RDJV/project-agents
claude plugin install project-agents@project-agents-marketplace
```

Start a new session afterwards.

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

**What the plugin costs when you don't use it.** The names and descriptions of four skills and the helper agent
load into every session of every project where the plugin is enabled: together about 1,300 characters. The `status`
and `feedback` skills are typed only and add nothing. The skills themselves load only when one runs. At session
start the plugin runs one short script (about a fifth of a second) that speaks only when your team is behind the
plugin; see "Upgrading an existing team". After a normal install that is every project on your machine. To have it in one
project only, install it there with a narrower scope, from a terminal in that project:

```bash
claude plugin install project-agents@project-agents-marketplace --scope local     # only you, only this project
claude plugin install project-agents@project-agents-marketplace --scope project   # everyone who works in this project
```

If it is already installed for your user, set `"project-agents@project-agents-marketplace": false` under
`enabledPlugins` in `~/.claude/settings.json` and `true` in the project's `.claude/settings.local.json`: the local
setting wins over the project's, and the project's over the user's.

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
| `planner` | opus | high | 50 (80 in a workspace) | always |
| `code-reviewer` | haiku | medium | 15 | on-findings |
| `security-dependency-checker` | sonnet | medium | 15 | on-findings |
| `performance-reviewer` | sonnet | medium | 15 | on-findings |
| `test-writer` | sonnet | medium | none | on-findings |
| `<repo>-implementer`, `api-contract-keeper` | sonnet | medium | none | on-findings |
| `migration-specialist` | sonnet | high | none | on-findings |
| `error-investigator` | sonnet | high | 50 (80 in a workspace) | always |
| `docs-writer` | haiku | medium | none | on-findings |

You can change any of it in the proposal, or later with `choose-models` (next section); the choice is stored and
kept on later runs. If a cheaper model misses findings, move that one agent a tier up.

**What loads into every session.** Agent descriptions are about 300 characters, the block in `CLAUDE.md` is a routing
table plus a few lines, and no agent preloads a skill. A `CLAUDE.md` of more than 200 lines gets a warning with what
could move into a skill. When what every agent start loads is more than twice an agent's own prompt, the run ends
with a recommendation to use `streamline-agents`.

**How often agents run.** Reviewers run after a completed implementation step with a non-trivial diff, not for typos,
comments, formatting or docs-only changes. The security checker runs when a dependency manifest or lockfile changes,
when security-sensitive code is touched, or when the reviewer escalates. The workflow skill runs the code reviewer
first and other reviewers only when their trigger matches, and runs no agent at all for a trivial change.

**What the helper costs.** The plugin's own helper agent does the reading and writing of a run, on `opus`
at medium effort. For generating a team that is where the quality comes from. An audit, the edits for approved findings and an
`improve-agents` run are read-and-report work, and you can run them cheaper: say so in the session ("run the audit on
sonnet"), or store it for the project:

```bash
python project-agents/skills/generate-project-agents/scripts/manifest.py setting . helper_model=sonnet
```

The setting lives in the project's manifest, so a plugin update leaves it alone. In a project without one, this command
creates it with that setting only, or you say it in the session. `opus` is the newest Opus your Claude Code version
knows. Need another version, for example because the newest one asks for data retention? Set
`ANTHROPIC_DEFAULT_OPUS_MODEL`; that moves every use of the alias, not only the helper's. A cheaper model costs less per run and may miss findings or weigh them
less well; the edits task loses least. Don't edit the helper's file in the plugin cache: an update overwrites it.

**What agents return.** About ten lines: the verdict, counts, and at most five findings with `file:line`. The
planner's step list comes back in full. The report level decides when a report file is written as well:

| Level | A report file is written | Default for |
|---|---|---|
| `always` | On every run | `planner`, `error-investigator` |
| `on-findings` | Only when there are findings, a failed check or a status other than done | Every other role |
| `never` | Never | No role; your choice per agent |

A report has a fixed, compact form: a summary, then per finding the evidence and a suggested fix.

**Measuring it.** The plugin can count what your sessions really used, per agent, from the session logs Claude Code
keeps on your machine:

```bash
python project-agents/skills/generate-project-agents/scripts/usage_report.py . --sessions 10
```

```text
Token use of 3 sessions in C:/work/parcel-tracker, 2026-12-18 to 2026-12-21
  Agent          Starts  Start size  Largest  >100K   Input  Cache write  Cache read   Output  Share  Model
  main session        3      41,200  128,400    22%   1,204      310,455   6,120,300   58,300    71%  claude-opus-5-5
  planner             3      18,900   46,700     0%     310       61,200     240,100   21,700    19%  claude-opus-5-5
  code-reviewer       7      12,400   31,500     0%     140       88,300     410,900    9,800     8%  claude-haiku-5-5
  test-writer         2      13,100   38,200     0%      96       27,000     150,200    6,100     2%  claude-sonnet-5-5
```

`Starts` is how often an agent ran; `Start size` is what one start loads before the agent does anything. `Largest` is
the longest prompt of a single request, and `>100K` the share of requests above 100,000 tokens, where some models
(Haiku) cost more per token. Run it before and after a change to see what the change did.

The totals say which agent is expensive, `--runs` says why: it lists each run with its largest prompt and the size of
its prompt each time the main session resumed it. An agent that goes on with 300,000 tokens in its context reads them
again on every request; a new one starts small. `--tools` gives the length of what each kind of tool call returned.

The script prints only numbers and names, such as an agent or `npm test`, never the text of a prompt, an answer or a
tool result, and sends nothing anywhere. The numbers are token counts, not a bill, and the log format is internal
to Claude Code: when a release changes it, the script says it could not read the logs, and `/usage` is the source.
`improve-agents` runs this for you.

## Choosing models and effort yourself

Ask "Choose the models of my agents", or run `/project-agents:choose-models`. It works on a generated team and on a
hand-built one.

1. **Look up.** It uses model facts (models, prices, effort advice) of at most three days old and names their date.
   Older facts, or any when you ask for it, are refreshed from Anthropic's documentation. If that fails, it uses the
   facts it has and tells you their date.
2. **Show.** One table: what each agent runs on today, the advice, and why. An alias such as `opus` moves along with
   new releases, but which version it gives depends on your Claude Code version; the skill says when an update is all
   you need. It also names settings that would overrule your choice.
3. **Choose.** Follow the advice, only move to the newest versions, make the whole team cheaper or stronger, or
   choose per agent. Each option says what you get and what it costs you.
4. **Write.** After your yes it changes the agent files, the model column in `CLAUDE.md` and the workflow skill
   together, and stores your choice so later runs keep it. In a project without a manifest it asks first whether it
   may add a small file for that.

On a hand-built team the role comes from an agent's name (`-architect`, `-developer`, `-security`), so it is a guess
that Claude checks against the description. A name that fits two roles, such as `-tester` or `-reviewer`, gets advice
only once the role is clear.

The model facts are Anthropic's; the advice per role is this plugin's own judgment. Your project is not part of any
request: only public documentation pages are read.

## Upgrading an existing team

A team stays as it was generated until you ask for more. After you update the plugin (see "Update to the latest
version"), ask in the project: "Improve the agents of this project", or run `/project-agents:improve-agents`.

**You are told when it matters.** At session start the plugin compares the version your team matches with the
installed plugin. When a release in between changed what a team gets, you see one line that names those releases and
the command. A release that changed only the plugin itself gives no line. To turn the line off in a project:

```bash
python project-agents/skills/generate-project-agents/scripts/manifest.py setting . update_notice=never
```

1. It reads the team and the manifest, and counts the tokens of your recent sessions per agent (see "Measuring
   it"). Without session logs it asks you to paste the attribution rows of `/usage` and the output of `/context`.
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

## Learning from a session: the retro

Agents are written once and then drift, unless something feeds back what happened in real work. After a finished
task, ask "Run a retro on this session". It is a mode of the `improve-agents` skill and works on any team, also a
hand-built one.

1. **Collect.** Claude notes what you had to correct or repeat and where the work got stuck, and gathers the
   reports the agents wrote in this session and earlier retro reports.
2. **Analyse.** Which findings could an earlier agent have prevented? Which come back? Where does a correction
   belong: one agent, a skill, `CLAUDE.md` or the project's plan? Which findings were noise? Did a new browser test
   need a browser?
3. **Report.** A dated retro report in your project: what went well, what went wrong, each with evidence, and at
   most five proposals `RP1` … `RP5`. A proposal sharpens or replaces a rule before it adds one, and may remove one.
4. **Apply.** Only what you approve. Each changed file gets one version step and a record of the proposal behind it.

Because every report names the version of the agent that wrote it and every change names its proposal, a later
retro can check whether a change worked: the same finding under a newer version shows one that did not.

## Making agents start lighter

Every agent starts with the whole `CLAUDE.md`, the rule files without `paths` and what they import. With a large
`CLAUDE.md` and a task that starts several agents, that is most of what a task costs. Ask "Make the agents of this
project start lighter", or run `/project-agents:streamline-agents`. It works on a generated team and on a hand-built
one.

1. **Measure.** It scans the project and tells you what an agent start loads, and whether a conversion pays. Often a
   cheaper step is enough: a rule file that gets `paths`, or a section that moves to its one reader. Then it stops.
2. **Plan.** Each section of `CLAUDE.md` is sorted by who needs it. The rules agents need go into one to three rule
   skills by role (base, code, git); what only the main session needs stays. You see per agent what it loads now and
   after, and approve the plan.
3. **Move.** The sections move word for word, and `CLAUDE.md` imports the rule skills with `@` lines, so the main
   session loads the same text as before. No agent behaves differently yet.
4. **One agent first.** One cheap agent gets `omitClaudeMd: true` and its rule skills. One short delegation checks
   what it really sees.
5. **The rest**, each with a version step, validated and recorded.

Three things to know. It needs Claude Code 2.1.271 or newer. Each rule skill adds one description line to every
main session. And an agent without `CLAUDE.md` no longer sees auto-memory either: what it needs from there goes into
its brief. In one real project this took an agent start from about 33,000 characters to between 7,000 and 16,000,
depending on the role; your numbers will differ, and the skill shows them before you decide.

## Using this on a project that already has a team

When the project has agents in `.claude/agents/` that this plugin did not write, the skill stops before proposing
anything and asks one question:

| Answer | What happens | What is written |
|---|---|---|
| **Audit only** | The team is checked against the codebase and the project's own rules | One file: the audit report. If you agree, also a small file that remembers this choice |
| **Adopt** | The existing files are registered as yours; CLAUDE.md gets a routing table | The manifest and one marked block in CLAUDE.md |
| **Add missing roles alongside** | Only roles the team lacks are proposed | New agents, after your approval |
| **Replace with a generated team** | The normal flow; old files are retired one by one with your approval | Everything the normal flow writes |

**The audit-only recipe.** Ask "Audit the agent team of this project" (or run
`/project-agents:generate-project-agents` and choose "Audit only").

- The audit follows your project's conventions, not the generator's. It reads them from CLAUDE.md and the existing
  agents: the language, where reports go, how findings are numbered, how agents are versioned, and any test that
  guards the agent files. The report is written in your project's language, at your project's report path.
- It checks nine things: agent text that contradicts CLAUDE.md, commands that no longer match `package.json` or
  CI (also in permission rules and hooks), paths that no longer exist, files that exist on one person's machine only
  (a home-directory path, an instruction file git does not track) and areas no agent covers, rules no tool
  enforces, tool sets versus role, model choice, overlap, consistency between agents, skills and CLAUDE.md, and how
  much instruction text loads into every agent start compared with the agents' own prompts.
- Findings are numbered `A1`, `A2` … with one of two severities (important, suggestion), and evidence as
  `path:line`. Each file gets a verdict: keep, update or retire. Findings that need your decision are listed apart
  from those that can be applied directly, and each decision comes as a question with its options, what each one
  changes, and a recommendation.
- A saving in size is stated as a count of characters before and after, or marked as an estimate.
- It never reports that your agents differ from the generator's format, and it doesn't count a team's size against
  it.
- It creates exactly one file, the report. Nothing under `.claude/`, nothing in CLAUDE.md.
- Afterwards it asks once whether to remember that you keep the team as it is. On yes it adds
  `.claude/generate-project-agents.json` with that setting only, and the next run skips the question. On no, the
  question comes back.
- A second audit of the same team reads the first report: it says per earlier finding whether it was applied, partly
  applied, still open or declined, and numbers its new findings after the last earlier id.

**Applying findings.** Say which findings you approve ("apply A1, A3 and A4"). The helper then writes an edits file
with the exact old and new text per finding, and `apply_edits.py` applies them. The edits file is working material:
it goes to a folder in your system temp directory, not into the project, and the audit report does not refer to it.

```bash
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <edits file> --dry-run
python project-agents/skills/generate-project-agents/scripts/apply_edits.py . <edits file> --ids A1,A3,A4
```

A finding is applied only when each of its edits matches exactly once; otherwise nothing is written. A finding that
depends on another one is refused when you leave that other one out, with its id in the message. The run lists every
changed file with its size before and after. If your project has its own improvement skill, it can take the edits
file instead.

## Removing the team

The manifest records what the plugin wrote, so it can take exactly that out again. Ask "Remove the agent team of
this project", or run it yourself:

```bash
python project-agents/skills/generate-project-agents/scripts/manifest.py remove . --dry-run   # shows, changes nothing
python project-agents/skills/generate-project-agents/scripts/manifest.py remove .
```

| Deleted | Kept |
|---|---|
| The generated agents and the workflow skill, as long as you did not edit them | Files you edited by hand since they were generated (add `--include-edited` to delete those too) |
| The marked block in each `CLAUDE.md`; the rest of the file stays as it is | Agents you wrote yourself, and a hand-built team you adopted |
| The manifest with your stored choices | The reports the agents wrote, under `docs/agents/` |
| Folders that became empty | Everything else in your project |

A `CLAUDE.md` that held nothing but the block is deleted, because the plugin created it. Nothing is committed for
you. Removing a team does not uninstall the plugin: that is
`claude plugin uninstall project-agents@project-agents-marketplace`.

## Sharing feedback with the maintainer

The plugin gets better through what real projects show. After a run, Claude may offer, in one line, to draft
feedback when it had to improvise, when your project does something other projects could use, or when the run showed
whether a recent change of the plugin works. The skill starts
only when you type `/project-agents:feedback`, after such an offer or whenever you like; that keeps it out of every
other session.

- There are three kinds: an **improvement** (what fell short and what would fix it), an **idea** (a structure,
  agent, convention or workflow from your project, described in general terms) and a **result**.
- A result answers an open check: a change of the plugin that still waits for proof on a real project, such as
  "does the planner deliver its plan within its turn limit?". A plain "it works" is as useful as a failure. The draft
  keeps what a script counted apart from what the session saw, and goes as a comment on the issue of that check.
  `feedback.py checks` lists them; you never have to run anything for it.
- Your project stays anonymous. The draft names no project, company or person, and holds no paths, ticket keys or
  copied files. A script checks the draft for exactly those things.
- Nothing is sent without you. You read the full text and approve it; until then the draft says its consent is
  pending, and no link is made for it. Then you choose: open a prefilled issue in your browser and submit it
  yourself, let Claude post it with the GitHub CLI under your account, or keep the text. A result can't be prefilled:
  you get the issue's link and a file with the text to paste. The GitHub CLI is offered
  only when it is installed and signed in; several drafts each get their own link.
- No double reports. Drafts stay in your temp folder, and `feedback.py list` shows each one with its state
  (unfinished, waiting for your approval, approved, linked, posted), so a second session sees what a first one
  already wrote. Before posting, Claude shows existing issues with the same main words.
- The issue is public, in [this repository's issues](https://github.com/RDJV/project-agents/issues).
- Posting needs a GitHub account, and the issue appears under that account's name. The text is anonymous; the
  sender is not.
- Don't want to be asked? Say no once; in a project with a manifest the choice is stored (`feedback=never`).

## Requirements

Python 3.8 or newer on the PATH (`python` on Windows, `python3` elsewhere). The scripts use the standard library only.

The scripts accept paths in any shell style (`C:\dir`, `C:/dir`, Git Bash `/c/dir`). `scan_project.py . --commands`
prints the commands for your machine, ready to copy into PowerShell or Git Bash.

**When Python is missing.** Claude checks with the first script it runs and stops with a clear message when Python
does not start; it does not write a team by hand, because such a team could not be refreshed, upgraded or removed
later. On Windows, `python` can be a placeholder that only prints "Python was not found; run without arguments to
install from the Microsoft Store". Install Python (`winget install Python.Python.3.13`, `brew install python`, your
package manager, or python.org) and start a new session.

## Scripts

Claude runs these for you; you can also run them yourself to look at a team. All of them only read, except where
noted. The scan asks git which instruction files it does not track (`git ls-files`); it runs no other program. From a clone of this repository (use `python3` on macOS and Linux):

| Command | What it does |
|---|---|
| `python project-agents/skills/generate-project-agents/scripts/scan_project.py . --out auto` | Scans the project: stack, commands, existing agents and what they cost. Writes the result to a temp file and prints its path |
| `python …/scripts/scan_project.py . --commands` | Prints the commands below with full paths for your machine, ready for PowerShell or Git Bash, and the temp folder edits files go to |
| `python …/scripts/team_status.py .` | The state of the team on one screen with the next step: what `/project-agents:status` shows. `--json` gives the same facts as JSON |
| `python …/scripts/agent_models.py show .` | What each agent runs on, the advice with a cheaper and a stronger step, and what stands in the way. Uses the facts the plugin came with |
| `python …/scripts/agent_models.py set . planner=opus/high --dry-run` | Shows what another model or effort would change. Without `--dry-run` it **writes** the agent files, the tables that name the model and the manifest |
| `python …/scripts/usage_report.py . --sessions 10` | Tokens per agent from this project's recent session logs. `--session <id>` picks one session, `--runs` lists each run and where it was resumed, `--tools` the length of tool output, `--json` gives JSON |
| `python …/scripts/manifest.py check .` | What the plugin generated here, what you edited or deleted since, your stored choices, and the plugin version the team matches |
| `python …/scripts/manifest.py changed .` | Which generated files differ from what the plugin wrote, and whether the team is up to date with the plugin |
| `python …/scripts/manifest.py setting . feedback=never` | Stores a project setting, here: don't offer to send feedback. **Writes** the manifest. Without `KEY=VALUE` it only shows the settings |
| `python …/scripts/manifest.py setting . helper_model=sonnet` | Runs the helper's audit, edits and improve tasks on a cheaper model in this project. **Writes** the manifest |
| `python …/scripts/validate_agents.py .claude/agents --claude-md CLAUDE.md` | Checks the agent files and the table in `CLAUDE.md`: errors, and warnings about cost |
| `python …/scripts/claude_md_block.py show CLAUDE.md` | Prints the block the plugin manages in `CLAUDE.md` |
| `python project-agents/skills/feedback/scripts/feedback.py list` | Lists your feedback drafts in the temp folder, newest first, with title and state |
| `python project-agents/skills/feedback/scripts/feedback.py checks --root .` | Lists the changes of the plugin that wait for a run on a real project, and which of them yours can answer. Sends nothing |
| `python …/scripts/manifest.py setting . update_notice=never` | No line at session start when the team is behind the plugin. **Writes** the manifest |
| `python …/scripts/manifest.py remove . --dry-run` | Shows what removing the team would delete and keep. Without `--dry-run` it **deletes** those files |
| `python …/scripts/apply_edits.py . <edits file> --dry-run` | Shows as a diff what approved findings would change. Without `--dry-run` it **writes** them |

## Maintaining the plugin

The tests, the eval cases for the skills, the release steps and the record of what each version was tried on are in
[docs/MAINTAINING.md](docs/MAINTAINING.md). The changes per version are in the
[changelog](project-agents/CHANGELOG.md).

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Roland Ossevoort. If you redistribute this plugin or build on it, keep the [NOTICE](NOTICE) file
with your version and credit Roland Ossevoort as the original author.
