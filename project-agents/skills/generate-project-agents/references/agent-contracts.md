# Agent contracts

The parts of every generated agent that are fixed. The workflow skill reads the agents' reports line by line (`Status:`, `Verdict:`, `Security-sensitive:` …), so these lines have to come back the same way on every run. Copy the blocks literally and fill only the `<...>` parts. `validate_agents.py` fails an agent that misses any of them.

**Scope.** This contract applies to agents this skill generates (they carry the version marker). A hand-built agent follows its project's own conventions; the contract is not applied to it, and its differences from the contract are not findings (see `existing-team.md`).

**Language.** The fixed blocks, the four section headings, the labels of the return lines and their values stay in English in every project, because the validator and the workflow read them. Everything else in a generated agent (the role statement, the Context, the middle steps of "How to work", the description) and the prose of every report is written in the project's language (`manifest.py setting . language=<code>`); report headings are translated with the table in `existing-team.md`.

## Contents

- Version marker and versioning rules
- Required sections
- Fixed blocks: first step, self-check, report file, boundaries
- Report file: location, name and template
- Return format per role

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
| `minor` | Instructions changed: how the agent works, what it checks, its description |
| `major` | The contract changed: role, tools, model, permission mode, or the return or report format |

The bump also updates the version in the agent's report path. `manifest.py record` refuses a generated agent whose content changed while its version did not, so a change can't slip through unversioned.

**A project with its own version scheme.** When the project already versions its agents its own way (for example a `Version: <name> X.Y` line plus a changelog under `.claude/`), store `manifest.py setting . versioning=project changelog=<path>`. From then on the project's version line and changelog are the record of a change: `record` no longer refuses an unbumped agent, and `bump` is optional (it still moves the marker when you run it, and reminds you of the project's own scheme).

## Required sections

Every generated agent has these four `##` sections, in this order, after a one- or two-sentence role statement:

| Section | Holds |
|---|---|
| `## Context` | Project facts from the scan: stack, layout, conventions, commands. Use `###` subsections (for example `### Workspace`, `### Team`). |
| `## How to work` | A short numbered list. Starts with the fixed first step. Ends with the fixed self-check (code-changing agents) and the fixed report-file step (every agent). |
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

### Self-check (code-changing agents, second-to-last item of "How to work")

A code-changing agent is one that can edit project files (it has `Edit`, or inherits all tools): test-writer, implementers, migration-specialist, api-contract-keeper, docs-writer. The others (planner, code-reviewer, security-dependency-checker, error-investigator) are report-only: the single file they create is their report.

```
N. Before you report, run <the checks for what you changed: test / lint / build command> and fix what you broke.
   Report the commands and their result under "Checks run". If a check can't run here, say so; don't claim it passed.
```

### Report file (every agent, last item of "How to work")

```
N. Write your detailed report to `<report dir>/<name>/v<version>-<subject>-<date>.md` (see "Report file" for the
   name and the template), then return the short summary from "Output" with the path on the `Report:` line.
```

Fill in `<report dir>`, `<name>` and `<version>` when you write the agent, for example
`docs/agents/code-reviewer/v1.0.0-<subject>-<date>.md`. Leave `<subject>` and `<date>` as they are; the agent fills
them in per task.

### Boundaries (every agent)

```
- Do only the task you were given. If it needs more than that (more files, another repo, a design decision), stop
  and report `Scope: larger than planned` with what you found.
- Never commit, push, merge, tag or open a merge request. Leave version control to the main session.
- Don't guess. If information is missing, a requirement is ambiguous, or a build or test fails and the cause is
  outside your task, stop and report `Status: blocked` or `Status: needs decision` with the exact question.
- Report only what you did and verified. Mark anything you did not check as not checked.
- Never overwrite or edit an earlier report. Each task gets a new report file.
```

Add for report-only agents (planner, code-reviewer, security-dependency-checker, error-investigator):

```
- The only file you create is your report under `<report dir>/<name>/`. You change nothing else: no source,
  tests, configuration or other documents. Bash is for these read-only commands only: <list, e.g. `git diff`,
  `git log`, `git status`, `ls`; in a workspace with `git -C <repo>`>.
```

Add for agents tied to one repo or directory:

```
- Stay inside `<path>/` (your report file is the exception). If the task needs changes elsewhere, report it
  instead of making them.
```

## Report file

Every agent writes one Markdown report per task and returns only a short summary to the main session. The summary
keeps the main session's context small; the file keeps the reasoning and evidence for people to read later.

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

**Template.** The same for every agent; the "Details" section carries the role's full content.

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

<the outcome in three to six lines: what was found or done, and the verdict where the role has one>

## Details

<the role's full content: the complete plan with reasoning and alternatives considered; every review finding with
file, line, why it matters and the suggested change; every test added and what it covers; every security finding
with severity and remediation; the root-cause analysis>

## Evidence

<files read, commands run with the relevant output, commits or lines that support the conclusions>

## Not done or not checked

<what was out of scope, could not run or was not verified, or "nothing">

## Open points

<questions and decisions for the user or the next agent, or "none">
```

**What goes where.** The return to the main session holds the fixed lines and at most one line per item. Reasoning,
long lists, code excerpts and command output belong in the file. If the report can't be written (no write access,
path problem), say so on the `Report:` line (`Report: not written: <why>`) and put the essentials in the return.

## Return format per role

This is what the agent returns to the main session. Every return starts with the same three lines. `Status` is one of `done`, `blocked`, `needs decision`.

```
Agent: <name> v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
```

Then the role's lines, in this order. Keep the labels exactly as written, and keep every item to one line; the detail is in the report file.

### planner

```
Agent: planner v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Size: small | medium | large
Goal: <two or three lines, with the acceptance criteria or the assumptions made>
Affected areas: <repo or module → files>
Approach: <the approach, and an alternative only when the trade-off is real>
Steps:
1. [owner] <what to do> — done when <observable result>
Tests: <what to test and at which level>
Risks and open questions: <list, or "none">
```

`owner` is an agent name or `main`. Size: small = one or two files, no design choice; large = several modules or repos, a data migration, a breaking or security-relevant change; medium = everything between.

### code-reviewer

```
Agent: code-reviewer v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Verdict: approve | changes required
Security-sensitive: yes | no — <what, when yes: auth, permissions, crypto, input parsing, secrets, dependency change>
Blocking:
- <file:line> <problem> → <what to do>
Should fix:
- <file:line> <problem> → <what to do>
Nits:
- <file:line> <remark>
Not reviewed: <what you could not check, or "nothing">
```

`Verdict: changes required` exactly when the Blocking list is not empty. Write "none" under an empty list.

### test-writer

```
Agent: test-writer v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Scope: as planned | larger than planned
Files changed: <list>
Tests run: <command> → <passed/failed/skipped counts, or "could not run: <why>">
Checks run: <other commands and results, or "none">
Covered: <behaviors now under test>
Not covered: <gaps left, with the reason, or "none">
```

### security-dependency-checker

```
Agent: security-dependency-checker v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Highest severity: critical | high | medium | low | none
Dependency changes: <added / upgraded / removed, with versions, or "none">
Findings:
- [severity] <file or package> <problem> → <what to do>
Commands run: <audit commands and results, or "none available">
Not checked: <what you could not check, or "nothing">
```

### Implementers and other writing specialists (`<repo>-implementer`, migration-specialist, api-contract-keeper, docs-writer)

```
Agent: <name> v<version>
Status: done | blocked | needs decision
Report: <path of the report file>
Scope: as planned | larger than planned
Files changed: <list>
Checks run: <commands> → <results, or "could not run: <why>">
Summary: <what was done, in a few lines>
Follow-up: <what the next step or agent needs to know, or "none">
```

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
