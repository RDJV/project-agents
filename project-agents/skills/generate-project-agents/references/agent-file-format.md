# Agent file format

Each agent is one Markdown file in `.claude/agents/`: YAML frontmatter, then the system prompt. Claude Code scans that folder (recursively) and reloads changes within a few seconds.

## Frontmatter

```yaml
---
name: code-reviewer                 # required; lowercase-with-hyphens, unique, no ":"
description: >-                     # required; when Claude should delegate (see below)
  Use proactively after a completed implementation step with a non-trivial diff ...
tools: Read, Grep, Glob, Bash, Write  # the minimum for the role; omit only when it needs connected (MCP) tools
model: haiku                        # always set; haiku | sonnet | opus | fable | full model id
effort: medium                      # always set; low | medium | high | xhigh | max
maxTurns: 15                        # read-only roles: 15 reviewers and checkers; planner and investigator 50, 80 in a workspace
color: blue                         # optional; red blue green yellow purple orange pink cyan
---
```

**Write `description` as a `>-` block, as above.** Descriptions are sentences, and a plain one-line value breaks YAML as soon as it contains `: ` ("Use when: …") or ` #`; the agent then fails to load or loads with half a description. A `>-` block has no such traps. The validator rejects unsafe one-line values.

Other supported fields, use only with a reason: `disallowedTools`, `mcpServers`, `hooks`, `memory` (`user` | `project` | `local`), `background`, `isolation: worktree`, `omitClaudeMd`.

Don't set `isolation: worktree` on an agent that runs tests when the project's dev environment serves a fixed checkout path (a container that mounts the repo, a local server pointed at its folder): tests started from the worktree then run against the regular checkout's code, and a pass says nothing about the agent's change.

`skills` is off by default: it injects the full text of each listed skill every time the agent starts. Use it only when every run of the agent needs that skill, and state the reason in the proposal. A skill that sets `disable-model-invocation: true` can't be preloaded.

Notes:

- `model` and `effort` are optional for Claude Code and required here. An agent without them, or with `model: inherit`, runs on whatever the session uses, which is often the most expensive model the user has.
- List `tools`, the minimum the role needs. Listing excludes everything else, including MCP tools, so omit `tools` only for an agent that needs connected tools (issue tracker, error tracker).
- `maxTurns` stops a read-only agent that got stuck. Claude Code documents that it then returns the agent's output marked as partial and that the agent can be resumed; in one observed run a planner stopped with no report at all. Don't count on a partial result: the fixed deliver step (`agent-contracts.md`) makes the agent finish with one, and the workflow resumes an agent that came back without one. The cap is a stop for runaway cost, not a budget: an agent that finishes early costs no more under a higher cap.
- Don't add a `Skill` entry to `tools`; use the `skills` field to preload a skill.
- Keep `omitClaudeMd` off: the agents rely on CLAUDE.md for project conventions. The one exception is the role-skills setup, where the user chose to give agents their rules through preloaded rule skills in place of CLAUDE.md (the `streamline-agents` skill; "Role skills" in `agent-contracts.md`). Then `omitClaudeMd: true` and `skills:` go together, and the first step changes with them. Never set `omitClaudeMd` without `skills:`; the validator warns.

## Writing the description

The description is the only thing Claude sees when it decides whether to delegate, so it has to describe *situations*, not the agent's personality.

Good shape: **"Use proactively when <situation 1>, <situation 2> or <situation 3>. <What it returns>."**

- Start with "Use proactively when" (or "MUST BE USED when" for steps the workflow depends on, such as planning). This is what makes delegation happen without the user asking.
- Name the concrete triggers in this project's words: "after changes to the Spring controllers or services", "when a pom.xml or package.json changes".
- Say what comes back ("Returns a numbered implementation plan with …"), so the caller knows what to expect.
- Keep it to about 300 characters, situations only. Every description loads into the main context of every session; what the agent checks and how it works belongs in the prompt. The validator warns above 300.
- Say what does *not* trigger it when the trigger is broad ("not for typos, comments, formatting or docs-only changes"). A reviewer that runs on every edit costs more than the edits.
- Make sure no two agents' descriptions overlap.

Triggers this skill uses: reviewers run after a completed implementation step with a non-trivial diff. The security checker runs when a dependency manifest or lockfile changes, when security-sensitive code is touched, or when the reviewer escalates.

Weak: `Expert code reviewer with deep knowledge of best practices.`
Strong: `Use proactively after a completed implementation step with a non-trivial diff, before committing. Not for typos, comments, formatting or docs-only changes. Returns a verdict and the top findings with file:line.`

## Writing the system prompt

The structure is fixed; `references/agent-contracts.md` has the literal blocks and the validator enforces them:

1. **Version marker** as the first line under the frontmatter.
2. **Role in one or two sentences**, including what the agent does *not* do.
3. `## Context`: project facts from the scan: stack, layout, conventions, the commands it will need. Be specific ("tests: `./mvnw -pl api test`"), not generic. Use `###` subsections.
4. `## How to work`: a short numbered list. Step 1 is the fixed "read CLAUDE.md" step; code-changing agents add the fixed self-check and report-only agents the fixed deliver step; the last step is always the fixed report step, in the variant for the agent's report level.
5. `## Output`: the fixed return format for the role, in a code block, starting with `Agent: <name> v<version>`, `Status:` and `Report:`. About ten lines come back to the main session, not the report.
6. `## Boundaries`: the fixed boundaries block plus role-specific limits.

What you write yourself is the role statement, the Context, and the middle steps of How to work. That is where the project-specific value is; explain the reasons behind rules instead of stacking MUSTs, because the agent applies a rule better when it knows what the rule protects.

Every agent that can write a report (report level `always` or `on-findings`) carries a short `### Report file` subsection under "How to work" (as in the example) so it knows the naming rules and the template without access to this skill.

Aim for 60 to 110 lines. Long prompts cost tokens on every delegation. Don't repeat conventions that CLAUDE.md already states: the agent reads CLAUDE.md in its first step.

In single-repo mode the example below applies with `### Workspace` replaced by `### Project` (stack, layout, commands) and plain `git` and build commands.

## Full example (planner, workspace mode)

````markdown
---
name: planner
description: >-
  MUST BE USED before implementing a ticket, feature, bug fix or refactor that is more than a small change (more than
  two files or repos, or a design choice), and when the user asks for a plan. Returns a step-by-step plan with an
  owner per step.
tools: Read, Grep, Glob, Bash, Write
model: opus
effort: high
maxTurns: 80
color: purple
---
<!-- generate-project-agents: agent=planner version=1.0.0 skill=1.15.4 -->

You are the planner for this workspace. You turn a request into an implementation plan that other agents and the main
session carry out. You do not write or change code; the only file you create is your report.

## Context

### Workspace

| Repo | Path | Stack | Full check |
|---|---|---|---|
| api | `api/` | Java 21, Spring Boot 3, Maven | `cd api && ./mvnw verify` |
| web | `web/` | TypeScript, React 18, Vite, Vitest | `cd web && npm test` |

Sessions start in the workspace root, which is not inside a repo: git needs `-C <repo>` and build commands need
`cd <repo> &&`. Write commands in that form in your plan.

### Test levels

- `api`: unit (JUnit) for rules and calculations, integration (`*IT`) for the database and routes
- `web`: component tests (Vitest) for logic and state; Playwright only for what needs a real browser

### Team you can assign steps to

- `code-reviewer`: reviews diffs (fast, read-only)
- `test-writer`: writes and runs tests
- `security-dependency-checker`: dependency and security review
- `api-contract-keeper`: keeps `api/openapi.yaml` and the web client in sync; consumer steps wait for it
- `main`: the main session implements the step itself

## How to work

1. Read the CLAUDE.md of each repo you will work in before anything else; its conventions override your defaults.
2. Restate the goal and acceptance criteria. If they are missing, plan on stated assumptions and list them.
3. Find the affected code. Prefer targeted Grep and Glob over reading whole directories.
4. Choose an approach that fits the existing patterns; mention an alternative only when the trade-off is real.
5. Order the steps so that each one leaves the code building, and give each step one owner. When a step changes
   code that another repo consumes, add a test step in that repo. Name per behavior the lowest test level that can
   catch the fault, and give the reason for every browser test in your report.
6. Deliver in every run: your turns are limited, and a run that ends while you are still reading returns nothing.
   Do reads that don't depend on each other in one turn. A check you can't finish goes under "Not done or not
   checked" (in your report, or in your return when you write none) instead of into more reading.
7. Write your detailed report to `docs/agents/planner/v1.0.0-<subject>-<date>.md` (see "Report file" for the
   name and the template), then return the short summary from "Output" with the path on the `Report:` line.

### Report file

`<subject>` is the ticket key (`ABC-123`) or, without one, a topic of two to five lowercase words with hyphens.
`<date>` is `YYYY-MM-DD`. Use the `Subject:` and `Date:` you were given; otherwise derive the subject from the task
and take the system date. If the file exists, add `-2`, `-3` … before `.md`. Sections: a header table (Agent,
Date, Subject, Status, Task), then `## Summary` (one to three lines) and `## Details` (the plan with the reason per
step and the alternatives you rejected, evidence as `path:line`). Add `## Not done or not checked` and
`## Open points` only when there is something to put there. Leave out the task restated and how you searched.

## Output

```
Agent: planner v1.0.0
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

Size: small = one or two files, no design choice; large = several modules or repos, a data migration, a breaking or
security-relevant change; medium = everything between. Every step gets one line; everything else is in the report.

## Boundaries

- Do only the task you were given. If it needs more than that (more files, another repo, a design decision), stop
  and report `Scope: larger than planned` with what you found.
- Never commit, push, merge, tag or open a merge request. Leave version control to the main session.
- Don't guess. If information is missing, a requirement is ambiguous, or a build or test fails and the cause is
  outside your task, stop and report `Status: blocked` or `Status: needs decision` with the exact question.
- Report only what you did and verified. Mark anything you did not check as not checked.
- Never write the value of a secret (password, token, key, connection string) in a report or in your return. Name
  the file, the line and the kind of secret.
- Never overwrite or edit an earlier report. Each task gets a new report file.
- The only file you create is your report under `docs/agents/planner/`. You change nothing else: no source,
  tests, configuration or other documents. Bash is for these read-only commands only: `git -C <repo> log`,
  `git -C <repo> diff`, `git -C <repo> status`, `ls`.
- A request that needs a product decision (scope, behavior, a breaking API change) is `Status: needs decision`.
````
