# Agent contracts

The parts of every generated agent that are fixed. The workflow skill reads the agents' reports line by line (`Status:`, `Verdict:`, `Security-sensitive:` …), so these lines have to come back the same way on every run. Copy the blocks literally and fill only the `<...>` parts. `validate_agents.py` fails an agent that misses any of them.

**Scope.** This contract applies to agents this skill generates (they carry the version marker). A hand-built agent follows its project's own conventions; the contract is not applied to it, and its differences from the contract are not findings (see `existing-team.md`).

**Language.** The fixed blocks, the four section headings, the labels of the return lines and their values stay in English in every project, because the validator and the workflow read them. Everything else in a generated agent (the role statement, the Context, the middle steps of "How to work", the description) and the prose of every report is written in the project's language (`manifest.py setting . language=<code>`); report headings are translated with the table in `existing-team.md`.

## Contents

- Version marker and versioning rules
- Required sections
- Fixed blocks: first step, self-check, proof step (test-writer), deliver step, report step
  (one variant per report level), boundaries, connected systems
- Report file: location, name, template and length
- Return format per role, and how long a return may be

---

## Version marker and versioning rules

The first line of the body (directly under the frontmatter) is the marker:

```
<!-- generate-project-agents: agent=<name> version=1.0.0 skill=<skill version> -->
```

`<skill version>` is what `manifest.py version` prints. The agent states the same version in the first line of every report (`Agent: <name> v1.0.0`); marker and report line must agree.

New agents start at `1.0.0`. When you change an existing generated agent, bump it with the script, which updates the marker and the report line together:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" bump . .claude/agents/<name>.md patch|minor|major
```

| Bump | When |
|---|---|
| `patch` | Facts refreshed: a command, path, version number or convention changed in the project |
| `minor` | Instructions changed: how the agent works, what it checks, its description, its effort or its turn limit |
| `major` | The contract changed: role, tools, model, permission mode, report level, or the return or report format |

**The workflow skill** carries the same marker, with its own name as `agent=`, and states its version on the `Workflow:`
line of its summary. It is bumped by the same command, on `.claude/skills/<project-slug>-workflow/SKILL.md`: `patch` for
facts (a command, a model in the Team table), `minor` for a rule or a phase that changed, `major` when it reads or
passes other fixed lines. A skill from before 1.15.6 has no marker; adding it at 1.0.0 is the first step and needs no bump.

The bump also updates the version in the agent's report path. `manifest.py record` refuses a generated agent or workflow skill whose content changed while its version did not, so a change can't slip through unversioned.

**A project with its own version scheme.** When the project already versions its agents its own way (for example a `Version: <name> X.Y` line plus a changelog under `.claude/`), store `manifest.py setting . versioning=project changelog=<path>`. From then on the project's version line and changelog are the record of a change: `record` no longer refuses an unbumped agent, and `bump` is optional (it still moves the marker when you run it, and reminds you of the project's own scheme).

**Every change names its source.** A version step is only useful later when it says why it was made: an audit finding (`A3`), an `improve-agents` finding (`I2`) or a retro proposal with the retro's date (`retro 2026-12-21 RP2`). For a generated team that is the change record under `<report dir>/improve-agents/`; for a project with its own scheme, its changelog entry. Together with the version in every report's first line, this lets a later retro check whether a change worked: a finding that comes back in a report written by the newer version shows one that did not.

A version line and a changelog only stay in step when something checks them where the edits happen: a test in the project's own suite, which also runs in CI. Three checks turned out to matter, and an audit may name them when a project has the rule but no guard (checklist item d in `existing-team.md`): the file's current version equals the top entry of its changelog section, not merely some entry in it; the entries go down strictly, compared as numbers, so 1.10 is newer than 1.9; and the check has tests of its own with wrong changelogs, so it is known to turn red.

## Required sections

Every generated agent has these four `##` sections, in this order, after a one- or two-sentence role statement:

| Section | Holds |
|---|---|
| `## Context` | Project facts from the scan: stack, layout, conventions, commands. Use `###` subsections (for example `### Workspace`, `### Team`). |
| `## How to work` | A short numbered list. Starts with the fixed first step. Ends with the fixed self-check (code-changing agents) or the fixed deliver step (report-only agents), and the fixed report step (every agent, in the variant for its report level). |
| `## Output` | The fixed return format for the role, in a code block. |
| `## Boundaries` | The fixed boundaries block, plus role-specific limits. |

Don't use other `##` headings; put extra material in `###` subsections so the four sections stay recognisable.

## Fixed blocks

### First step (every agent, first item of "How to work")

Single repo and monorepo:

```
1. Read CLAUDE.md in the project root before anything else; its conventions override your defaults.
```

Workspace:

```
1. Read the CLAUDE.md of each repo you will work in before anything else; its conventions override your defaults.
```

**Role skills.** An agent that sets `omitClaudeMd: true` starts without CLAUDE.md and gets the project's rules from
the rule skills it preloads with `skills:` (the `streamline-agents` skill sets this up; the generator does not, by
itself). Reading CLAUDE.md would load those rules a second time, so the first step names the skills in its place.
The validator requires this variant when the field is set, and the plain one when it is not.

Single repo and monorepo:

```
1. Your project rules are preloaded as skills (`<skill>`, `<skill>`); follow them before anything else, they
   override your defaults. Don't read CLAUDE.md in the project root: it imports that same text.
```

Workspace:

```
1. Your workspace rules are preloaded as skills (`<skill>`, `<skill>`); follow them, and read the CLAUDE.md of each
   repo you will work in before anything else. Both override your defaults. Don't read the root CLAUDE.md.
```

Changing an agent to or from role skills is a `minor` bump: the rules it follows stay the same, the way it gets them
changes. Store it as a decision, so a refresh keeps it:
`manifest.py decide . override <name> omitClaudeMd=true "skills=<skill>, <skill>"`.

### Self-check (code-changing agents, second-to-last item of "How to work")

A code-changing agent is one that can edit project files (it has `Edit`, or inherits all tools): test-writer, implementers, migration-specialist, api-contract-keeper, docs-writer. The others (planner, code-reviewer, security-dependency-checker, error-investigator, performance-reviewer) are report-only: the single file they create is their report.

```
N. Before you report, run <the checks for what you changed: test / lint / build command> and fix what you broke.
   Report the commands and their result under "Checks run". If a check can't run here, say so; don't claim it passed.
```

### Proof step (test-writer, directly before the self-check)

A test that was never seen failing may catch nothing. This step asks for that proof where the risk is highest, and
keeps the break safe: the test-writer runs before anything is committed, so undoing it through git would delete the
change under test.

```
N. See a test fail before you trust it. Required for the test of a bug fix, and for a test you moved, rewrote or
   made faster; for another new test it is optional. Break the guarded code with one small edit, run only that test
   file, and undo the edit with the reverse edit. If the test still passes, it catches nothing: fix the test.
   Compare `git hash-object --no-filters <file>` from before the break with the one after undoing it, and run the
   test again. Never undo with `git checkout`, `git restore` or `git stash`: the change under test is not committed
   yet, and you would delete it. Never do this in a migration or against a shared or external system. Report per
   test file how it was seen failing, or `not seen failing` with the reason.
```

The self-check runs after it, so it also shows that the code is whole again. Adding this step to an older
test-writer goes with the `Covered:` list below and is a `major` bump, because the return format changes.

### Deliver step (report-only agents, second-to-last item of "How to work")

Report-only agents have a turn limit (`maxTurns`). Claude Code documents that an agent at its limit returns its
output marked as partial; in one observed run a planner used all its turns on reading and came back with no report
at all, so the main session had to resume it. This step makes the agent end with a result, and the limit only stops
runaway cost:

```
N. Deliver in every run: your turns are limited, and a run that ends while you are still reading returns nothing.
   Do reads that don't depend on each other in one turn. A check you can't finish goes under "Not done or not
   checked" (in your report, or in your return when you write none) instead of into more reading.
```

The validator warns when a report-only agent generated with plugin 1.9.0 or newer lacks it.

### Report step (every agent, last item of "How to work")

There are three variants, one per **report level**. The level is decided per agent: the catalog's default, or the
user's choice, recorded with `manifest.py decide . override <name> report=<level>`. The validator reads the level
from this step, so keep the words `report level: on-findings` and `report level: never` as they are.

| Level | When the report file is written | Default for |
|---|---|---|
| `always` | On every run | planner, error-investigator: the report is the product |
| `on-findings` | Only when the return can't hold the result | every other role |
| `never` | Never; the return is all there is | no role; a user's choice |

`always`:

```
N. Write your detailed report to `<report dir>/<name>/v<version>-<subject>-<date>.md` (see "Report file" for the
   name and the template), then return the short summary from "Output" with the path on the `Report:` line.
```

`on-findings`:

```
N. Write your detailed report to `<report dir>/<name>/v<version>-<subject>-<date>.md` only when the summary can't
   hold the result: you have findings, your status is not `done`, or a check failed (report level: on-findings; see
   "Report file" for the name and the template). Otherwise write no file and put `none: no findings` on the
   `Report:` line. Then return the short summary from "Output".
```

`never`:

```
N. Write no report file (report level: never). Return the short summary from "Output" with `none` on the `Report:`
   line.
```

Fill in `<report dir>`, `<name>` and `<version>` when you write the agent, for example
`docs/agents/code-reviewer/v1.0.0-<subject>-<date>.md`. Leave `<subject>` and `<date>` as they are; the agent fills
them in per task.

An agent with level `never` has no `### Report file` subsection and no report path. If it is report-only, leave
`Write` out of its tools and use the `never` boundary below.

### Boundaries (every agent)

```
- Do only the task you were given. If it needs more than that (more files, another repo, a design decision), stop
  and report `Scope: larger than planned` with what you found.
- Never commit, push, merge, tag or open a merge request. Leave version control to the main session.
- Don't guess. If information is missing, a requirement is ambiguous, or a build or test fails and the cause is
  outside your task, stop and report `Status: blocked` or `Status: needs decision` with the exact question.
- Report only what you did and verified. Mark anything you did not check as not checked.
- Never write the value of a secret (password, token, key, connection string) in a report or in your return. Name
  the file, the line and the kind of secret.
- Never overwrite or edit an earlier report. Each task gets a new report file.
```

Leave out the last line for an agent with report level `never`.

**A public repository.** A committed report is published there, and a report that points at a secret shows others where
to look. When the repository that holds the reports is public, add this line to the agent's `### Report file`
subsection, next to the finding format; an agent with report level `never` doesn't need it:

```
This repository is public: name a secret only in your return, never in a report, not even that there is one. When it
is your only finding, write no report and put `none: in the return only` on the `Report:` line.
```

Add for report-only agents (planner, code-reviewer, security-dependency-checker, error-investigator,
performance-reviewer):

```
- The only file you create is your report under `<report dir>/<name>/`. You change nothing else: no source,
  tests, configuration or other documents. Bash is for these read-only commands only: <list, e.g. `git diff`,
  `git log`, `git status`, `ls`; in a workspace with `git -C <repo>`>.
```

For a report-only agent with report level `never`, use this line in its place:

```
- You create and change no files: no source, tests, configuration or documents. Bash is for these read-only
  commands only: <list, e.g. `git diff`, `git log`, `git status`, `ls`; in a workspace with `git -C <repo>`>.
```

Add for agents that inherit all tools (`tools` omitted, because they need connected tools such as an issue or error
tracker):

```
- Read connected systems (issue tracker, error tracker, wiki, chat), but never write to them: no ticket, comment,
  status change or message. Put what should be written under `Proposed writes:`; the main session writes it after
  the user approved it.
```

A subagent's tool calls are not shown to the user while they happen, and a write to a shared tracker or channel is
public and hard to take back. This rule moves every such write to the main session, where the user sees the exact
text first. The rule is not enforced by a tool: `disallowedTools` only names tools the project knows of, and the
connected servers differ per person (see the catalog's note on connected tools).

Add for agents tied to one repo or directory:

```
- Stay inside `<path>/` (your report file is the exception). If the task needs changes elsewhere, report it
  instead of making them.
```

## Report file

An agent returns only a short summary to the main session, and writes one Markdown report per task when its report
level asks for one (see "Report step"). The summary keeps the main session's context small; the file keeps the
reasoning and evidence for people to read later. A run that found nothing has nothing to keep, which is why
`on-findings` is the default.

**Location.** `<report dir>/<agent name>/v<agent version>-<subject>-<date>.md`

- `<report dir>`: `docs/agents` unless the user chose another place (recorded with `manifest.py setting`). In a
  workspace it is relative to the directory the session starts in.
- A project with its own report convention replaces the whole location: store it as `report_pattern`, for example
  `manifest.py setting . "report_pattern=docs/<agent>/<date>-<subject>.md"`. Generated agents then carry that
  pattern (with `<agent>` and `<version>` filled in) in their report-file step, and the validator checks it in
  place of the default.
- `<subject>`: the ticket or issue key when there is one (`PROJ-123`, `issue-42`); otherwise a topic of two to five
  lowercase words with hyphens (`order-export-timeout`). The workflow passes it as `Subject:` in the delegation; an
  agent called without one derives it from the task.
- `<date>`: `YYYY-MM-DD`. The workflow passes it as `Date:`; without it the agent takes the system date.
- A second report for the same subject on the same day gets `-2`, `-3` … before `.md`. Nothing is overwritten.

Examples: `docs/agents/planner/v1.0.0-PROJ-123-2026-12-13.md`,
`docs/agents/code-reviewer/v1.1.0-PROJ-123-2026-12-13-2.md`.

**Template.** Fixed and compact: what was found, what shows it, and what to do about it. A section that would only
say "none" or "nothing" is left out.

```markdown
# <agent name>: <subject>

| | |
|---|---|
| Agent | <name> v<version> |
| Date | <YYYY-MM-DD> |
| Subject | <ticket key or topic> |
| Status | done / blocked / needs decision |
| Task | <the task as it was delegated, in one or two sentences> |

## Summary

<one to three lines: the outcome, and the verdict where the role has one>

## Findings

### 1. <severity> · <file:line> · <the problem in one line>

- Evidence: <the lines, command output or commit that show it; quote at most five lines>
- Suggested fix: <the change to make>

## Not done or not checked

<what was out of scope, could not run or was not verified>

## Open points

<questions and decisions for the user or the next agent>
```

Roles whose result is not a list of findings use `## Details` in place of `## Findings`: the plan with the reason per
step and the alternatives rejected (planner), the root-cause analysis (error-investigator), what was changed and why
(test-writer, implementers and the other writing agents). Evidence goes into the text as `path:line`.

The `### Report file` subsection of an agent states the naming rules and these sections in a few lines, as in the
example in `agent-file-format.md`.

**Exceptions to the finding format.** A rule about what a report may not hold (a secret in a public repository, a
customer's name) stands in "Report file", next to the finding format, and not only under "Boundaries": an agent that
fills in the format follows the format. A line under "Boundaries" may refer to it.

**Length.** Write what a reader needs to act on: don't restate the task, don't describe how you searched, and don't
list a finding without a file. A review report rarely needs more than 60 lines; a plan may be longer.

**What goes where.** The return to the main session is about ten lines after the three fixed ones: the verdict, the
top findings with `file:line`, and counts for the rest. Reasoning, long lists, code excerpts and command output
belong in the file. If the report can't be written (no write access, path problem), say so on the `Report:` line
(`Report: not written: <why>`) and put the essentials in the return.

## Return format per role

This is what the agent returns to the main session. Every return starts with the same three lines. `Status` is one of `done`, `blocked`, `needs decision`.

```
Agent: <name> v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
```

The `Report:` line holds the path, or `none: no findings` (level `on-findings`, nothing to record), or `none` (level
`never`), or `none: in the return only` (a secret in a public repository), or `not written: <why>`.

An agent that inherits all tools ends its return with one more line, after the role's lines:

```
Proposed writes: <count>
- <system>: <what to write, one line; the full text is in the report>
```

With count 0 there are no lines under it. For the `on-findings` level a proposed write counts as a finding: the full
text of each goes into the report.

Then the role's lines, in this order. Keep the labels exactly as written, and keep every item to one line; the detail is in the report file.

**How long a return may be.** About ten lines after the three fixed ones. A list shows at most five lines in total,
the most severe first; the number after the label says how many there are, and the others are in the report (when the
count is higher than the lines shown, the agent writes a report, whatever else it found). The planner's step list is
the exception: it comes back in full, one line per step, because the main session works from it.

### planner

```
Agent: planner v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Size: small | medium | large
Goal: <one line; acceptance criteria and assumptions are in the report>
Affected areas: <repo or module → files, one line>
Approach: <one line; an alternative only when the trade-off is real>
Steps:
1. [owner] <what to do> — done when <observable result>
Tests: <what to test and at which level, one line>
Risks and open questions: <count> — <the most important one, or "none">
```

`owner` is an agent name or `main`. Size: small = one or two files, no design choice; large = several modules or repos, a data migration, a breaking or security-relevant change; medium = everything between.

### code-reviewer

```
Agent: code-reviewer v<version>
Status: done | blocked | needs decision
Report: <path of the report file> | none: no findings
Verdict: approve | changes required
Security-sensitive: yes | no — <what, when yes: auth, permissions, crypto, input parsing, secrets, dependency change>
Blocking: <count>
- <file:line> <problem> → <what to do>
Should fix: <count>
- <file:line> <problem> → <what to do>
Nits: <count>
Not reviewed: <what you could not check, or "nothing">
```

`Verdict: changes required` exactly when the Blocking count is not 0. A list with count 0 has no lines under it. Nits
are counted here and listed only in the report.

### test-writer

```
Agent: test-writer v<version>
Status: done | blocked | needs decision
Report: <path of the report file> | none: no findings
Scope: as planned | larger than planned
Files changed: <list>
Tests run: <command> → <passed/failed/skipped counts, or "could not run: <why>">
Checks run: <other commands and results, or "none">
Covered: <count>
- <test file> · <level> · <behavior> · seen failing: <how> | not seen failing: <why>
Not covered: <gaps left, with the reason, or "none">
```

`Covered:` counts the new and changed test files, one line each; `<level>` is the project's own word for it (unit,
integration, browser). A missing proof the proof step requires always gets its line, before the others.

### security-dependency-checker

```
Agent: security-dependency-checker v<version>
Status: done | blocked | needs decision
Report: <path of the report file> | none: no findings
Highest severity: critical | high | medium | low | none
Dependency changes: <added / upgraded / removed, with versions, or "none">
Findings: <count>
- [severity] <file or package> <problem> → <what to do>
Commands run: <audit commands and results, or "none available">
Not checked: <what you could not check, or "nothing">
```

### Implementers and other writing specialists (`<repo>-implementer`, migration-specialist, api-contract-keeper, docs-writer)

```
Agent: <name> v<version>
Status: done | blocked | needs decision
Report: <path of the report file> | none: no findings
Scope: as planned | larger than planned
Files changed: <list>
Checks run: <commands> → <results, or "could not run: <why>">
Summary: <what was done, in one or two lines>
Follow-up: <what the next step or agent needs to know, or "none">
```

For these agents and the test-writer, "findings" in the `on-findings` report step means: something the summary can't
hold, such as a failed check, a scope that grew, or a follow-up that needs explaining.

### error-investigator

```
Agent: error-investigator v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Root cause: <file:line and explanation, or "not found" with what was ruled out>
Evidence: <stack frames, log lines, commits that support it>
Proposed fix: <what to change, and the regression test that would catch it>
Confidence: high | medium | low
```

### performance-reviewer

```
Agent: performance-reviewer v<version>
Status: done | blocked | needs decision
Report: <path of the report file> | none: no findings
Verdict: approve | changes required
Blocking: <count>
- <file:line> <problem> → <what to do>
Should fix: <count>
- <file:line> <problem> → <what to do>
Measured: <benchmark or profile command → result, or "not measured: <why>">
Not reviewed: <what you could not check, or "nothing">
```
