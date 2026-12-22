# Agent catalog

Roles this skill can propose, when each earns its place, and default settings. Defaults follow one rule: **narrow, frequent, read-only work gets a fast model; work that decides what everything else does gets the strongest model.** The user can override any of it.

This file decides *which* agents and with *which settings*. What every agent must contain (sections, boundaries, report format, version) is in `agent-contracts.md`.

Model values accepted by Claude Code: `haiku`, `sonnet`, `opus`, `fable`, `inherit`, or a full model ID. Effort values: `low`, `medium`, `high`, `xhigh`, `max` (available levels depend on the model).

**Every generated agent states `model` and `effort`.** An agent without them inherits the session's model and effort, which is often the most expensive setting the user has. Never write `inherit` and never leave either out. Move a role one tier up only on evidence (the user reports missed findings or rework) and record it as an override. The `choose-models` skill lets the user pick both per agent; its `references/models.json` holds the same defaults with a cheaper and a stronger step per role, so a default that changes here changes there too.

**What each run costs is set here too.** `maxTurns` stops a stuck run: 15 for reviewers and checkers; 50 for the planner and the error-investigator, 80 in workspace mode, where they trace work across repos. The cap is a stop, not a budget: an agent that finishes early costs no more under a higher cap, and the fixed deliver step (`agent-contracts.md`) makes an agent at its cap end with a result. The report level says when the agent writes its report file (see `agent-contracts.md`): `always`, `on-findings` (the default) or `never`.

## Report-only roles

Planner, reviewers, security checker and error investigator must not change the project; the only file they create is their report (see `agent-contracts.md`). How that is held:

1. **No `Edit` or `NotebookEdit`.** They can't modify existing files; Claude Code enforces the tool list.
2. **`Write` is granted for the report file only.** The tool list can't limit `Write` to one folder, so this limit lives in the fixed Boundaries block and is not technically enforced (a hook could enforce it; this skill doesn't generate one). Don't set `permissionMode: plan` on these roles: plan mode keeps the agent from writing files, so the report would not be written.
3. **Bash only when the role needs it** (git history, audit tools), with the allowed commands listed in Boundaries.

If the user wants report-only roles to be strictly unable to write (accepting that the main session then saves their reports for them), leave `Write` out and add `permissionMode: plan`; record it as an override. Such an agent returns `Report: not written: no write access` and the workflow saves its return as the report.

## Contents

- Report-only roles: what they may write and how that is held
- Core roles: planner, code-reviewer, test-writer, security-dependency-checker
- Conditional specialists: the two-signal rule, defaults table, implementer, migration-specialist, api-contract-keeper, docs-writer, error-investigator, performance-reviewer
- Built-in agents to rely on instead of generating
- Sizing the team

---

## Core roles

### planner (always)

| Setting | Default |
|---|---|
| model | `opus` (offer `fable` if the user wants the strongest available) |
| effort | `high` |
| tools | `Read, Grep, Glob, Bash, Write` |
| maxTurns | `50` (`80` in workspace mode) |
| report | `always` |
| color | `purple` |

Turns a ticket, feature request or bug report into an implementation plan: affected repos/modules and files, approach, risks, test strategy, open questions, and a step list where each step names the agent or the main session that should do it. It does not edit code; `Write` is for its report file. Bash is there for read-only inspection (`git log`, `git diff`, listing build files).

Include in its prompt: the repo map (workspace mode), architecture conventions found in the scan, where tests live and how they run, and the list of the other agents with one line each, so the plan can assign steps to them. When the project has tests on more than one level, also the levels with one line each and this rule: per behavior the lowest level that can catch the fault, and in the report the reason for every browser test. The plan is where the level is chosen; the test-writer only corrects it. In workspace mode also: when a step changes a package or API that other repos consume, the plan adds a test step in each consuming repo.

### code-reviewer

| Setting | Default |
|---|---|
| model | `haiku` |
| effort | `medium` |
| tools | `Read, Grep, Glob, Bash, Write` |
| maxTurns | `15` |
| report | `on-findings` |
| color | `blue` |

Include when: almost always. Reviews the current diff against the plan and the project's conventions, and reports only problems that affect correctness, security, maintainability or the conventions in CLAUDE.md. It runs after a completed implementation step with a non-trivial diff, not for typos, comments, formatting or docs-only changes: a fast model is cheap per run, but a run on every edit is not. Bash only for `git diff`, `git status`, `git log` (with `-C <repo>` in a workspace).

**Static config checks.** In a project without tests and CI, those checks are the only automatic ones, so the reviewer may also run the ones that only read: `docker compose config -q` (always with `-q`: without it the command prints every value it filled in, secrets from `.env` included) and `bash -n <script>`. List them in its Boundaries. A check that fails is a Blocking finding; one that can't run goes under `Not reviewed:`. Not for the reviewer: a check that starts a container or loads the config for real, such as `nginx -t` in a throwaway container (nginx refuses a config with upstream names that don't resolve, so it needs an `--add-host` for each) or `caddy validate` (it provisions the modules, and can fail next to a running Caddy). Those belong in the workflow's full check, `(unverified)` until someone ran them.

A fast model reviews narrowly well and broadly poorly, so keep its prompt to a short, concrete checklist drawn from this project's conventions. In a project with tests, two items of that checklist are fixed: a test that was removed, skipped or weakened without a reason in the plan is Blocking, and a new browser test for something a lower level could have caught is Should fix. If the user finds its reviews too shallow, the fix is `model: sonnet` (record it as an override), not a longer prompt.

Escalation: if the change touches security-sensitive code (auth, crypto, permissions, input parsing) the reviewer says so in its report, and the orchestrator then also runs the security-dependency-checker, or asks the user to confirm when the team has none.

### test-writer

| Setting | Default |
|---|---|
| model | `sonnet` |
| effort | `medium` |
| tools | `Read, Grep, Glob, Edit, Write, Bash` |
| report | `on-findings` |
| color | `green` |

Include when: the scan found a test framework (JUnit, TestNG, Jest, Vitest, pytest, PHPUnit, Go test, Playwright, Cypress, …). Skip it in repos with no tests at all unless the user wants to start adding them; then say in the proposal that it will set up the first tests.

Include in its prompt: the framework and assertion/mocking libraries in use, where tests live, naming conventions, the exact command to run tests (per repo in a workspace), and an instruction to run the tests it writes and report the result. The proof step in "How to work" and the `Covered:` list are fixed (`agent-contracts.md`).

**Test levels.** When the project has tests on more than one level, its Context gets a `### Test levels` subsection. When the project has a test guide that says which level to use (the scan's `testing.guides` are leads; read the file), the subsection is one line that sends the agent there: read `<path>` before choosing a level. Without one, it is this table, with only the levels this project really has and their real commands, in the project's language:

```markdown
### Test levels

Use the lowest level that can catch the fault. When the plan names another level, follow this table and say why.

| What must the test prove? | Level | Command |
|---|---|---|
| A calculation, rule or edge case | unit | `<command>` |
| Code together with the database or another module | integration | `<command>` |
| A route, status code or access rule | HTTP, without screens | `<command>` |
| Scrolling, focus, keyboard, layout, safe rendering | browser | `<command>` |

Don't copy the level, the login or the waits of the test next to it without checking them against this table.
```

A project with one level gets no such subsection. Don't write a test guide for the project: `docs/` is the user's.

### security-dependency-checker

| Setting | Default |
|---|---|
| model | `sonnet` |
| effort | `medium` |
| tools | `Read, Grep, Glob, Bash, Write` |
| maxTurns | `15` |
| report | `on-findings` |
| color | `red` |

Runs when a dependency manifest or lockfile changes, when security-sensitive code is touched (auth, crypto, permissions, input parsing, secrets), or when the reviewer escalates. Not on every change.

Include when: the project has dependency manifests (nearly always). Checks dependency changes (new, upgraded, removed packages), deprecated APIs, known-vulnerable versions where the ecosystem has an audit tool (`npm audit`, `mvn dependency:tree` plus OWASP plugin if configured, `pip-audit`, `composer audit`, `govulncheck`), secrets in the diff, and risky patterns in security-sensitive code. Reports findings by severity; changes nothing but its own report file.

Include in its prompt: which package managers and lockfiles exist and which audit commands this project really has. An audit command counts as available when it is in `ci_commands` or `package_scripts`, or is built into the package manager (`npm audit`, `pnpm audit`, `composer audit`); mark the built-in ones `(unverified)`.

---

## Conditional specialists

**The rule (stated here only): tooling is necessary, not sufficient.** Propose a specialist when the scan shows its tooling **and** a second signal shows that this part of the work is frequent or easy to get wrong here. Each specialist lists its second signals. With the tooling but no second signal, fold a few lines about it into the prompt of the agent that will do the work (an implementer, the test-writer, or the planner) and list the specialist under "considered and left out".

Naming: by role (`migration-specialist`); in workspace mode prefix the repo when the role belongs to one repo (`shop-api-migration-specialist`).

| Specialist | model | effort | tools | maxTurns | report | color |
|---|---|---|---|---|---|---|
| `<repo>-implementer` | `sonnet` | `medium` | `Read, Grep, Glob, Edit, Write, Bash` | none | `on-findings` | `orange` |
| `migration-specialist` | `sonnet` | `high` | `Read, Grep, Glob, Edit, Write, Bash` | none | `on-findings` | `yellow` |
| `api-contract-keeper` | `sonnet` | `medium` | `Read, Grep, Glob, Edit, Write, Bash` | none | `on-findings` | `cyan` |
| `docs-writer` | `haiku` | `medium` | `Read, Grep, Glob, Edit, Write` | none | `on-findings` | `pink` |
| `error-investigator` | `sonnet` | `high` | omit, with `disallowedTools: Edit, NotebookEdit` | `50` (`80` in workspace mode) | `always` | `red` |
| `performance-reviewer` | `sonnet` | `medium` | `Read, Grep, Glob, Bash, Write` | `15` | `on-findings` | `green` |

`tools` is listed for every role and omitted only for an agent that needs connected (MCP) tools, such as the error-investigator with an error tracker. An implementer that must reach an issue tracker is the same case: omit `tools`, add `disallowedTools` for what it must not use, and say why in the proposal. Such an agent reads connected systems and never writes to them: it gets the fixed boundary and the `Proposed writes:` return line from `agent-contracts.md`, and the main session writes after the user approved each write. That rule is not technically enforced. A project that wants it enforced can give the agent a `PreToolUse` hook on `mcp__.*` that lets only read tools through (by the action in the tool name: get, list, search, read and the like) and sets `"onFailure": "block"`, because a hook that fails otherwise lets the call through. This skill doesn't generate one: the verb list leaks both ways (a dispatcher tool that reads is blocked, a write tool named like a read gets through) and has to be kept up to date per server. No role sets `permissionMode`, and no role preloads a skill with `skills:` unless every run of the agent needs it.

### `<repo>-implementer`

Tooling: workspace mode with clearly different stacks per repo. Second signal: features regularly span repos (one repo consumes another's API, shared tickets), so the workflow can hand each repo's steps to its implementer, in parallel where the steps are independent. In single-repo and monorepo mode the main session implements; don't generate one.

Prompt: that repo's stack, structure, conventions, build/test commands, and "stay inside `<repo path>`".

### migration-specialist

Tooling: Flyway, Liquibase, Alembic, Prisma, Doctrine, Django/Laravel/Rails migrations, or a migrations directory. Second signal, any of: more than about 20 migrations, large or production-critical tables mentioned in docs, a written project rule about migrations beyond "add one", or the user asks for it.

Writes migrations that follow the existing numbering and style, checks reversibility and locking impact, and flags data migrations.

### api-contract-keeper

Tooling: an OpenAPI/Swagger spec, GraphQL schema, protobuf files, or an API signal such as `springdoc-openapi`. Second signal: a consumer generates code from it (an `OpenAPI client generation` signal or a `generate*` entry in `package_scripts` in another project of the workspace), or the API is public.

Keeps the spec, the implementation and the consumers in step, and flags breaking changes. In the workflow it runs after the API side changes and before the consumer side is touched.

### docs-writer

Tooling: a docs site or docs folder (mkdocs, docusaurus, `docs/`). Second signal: the docs are clearly maintained alongside code (recent changes, a CI docs job) or the user asks for it.

### error-investigator

Tooling: an error-tracking SDK (Sentry, Bugsnag, Rollbar, …). Second signal: it is really configured (a DSN or environment variable for it, not a disabled stub), or the user mentions working from production errors.

Takes an error or stack trace, finds the root cause in the code, and proposes a fix with a regression test. It inherits tools so it can use a connected error tracker, and `disallowedTools` keeps it from editing; the fix itself goes through the normal workflow.

### performance-reviewer

Tooling: a benchmark, load-test or profiling tool (`signals.performance`: JMH, k6, pytest-benchmark, Lighthouse CI, …). Second signal: a performance budget or benchmark job in CI, documented latency or throughput targets, or the user asks for it.

Reviews a diff for work on hot paths: queries in loops, missing indexes, unbounded reads, needless allocation or re-rendering. Report-only. It runs after the code-reviewer, and only when the diff touches the paths its prompt names as hot or the plan marks a step as performance-relevant.

Include in its prompt: which paths are hot in this project and why, the benchmark or profile commands the project really has, and the budgets it must hold when they are written down.

---

## Built-in agents to rely on instead of generating

Claude Code already has `Explore` (a search agent without Edit or Write) and `general-purpose`. Don't generate a "codebase-explorer"; tell the orchestrator to use `Explore` for wide searches before planning, which keeps the expensive planner's context small.

## Sizing the team

This is the only place the sizes are stated. They are a guideline for what this skill proposes, not a limit a team is measured against.

- Single repo or monorepo: 3 to 5. The four core roles, plus at most one specialist.
- A repository where configuration is the product (`config_only` in the scan): 2 is normal, the planner and the code-reviewer. There is nothing for a test-writer or a dependency checker to work on.
- Workspace: up to 7. The four core roles, implementers for the stacks that differ, and at most one more specialist.
- **Exception: domain specialists.** An agent that owns a distinct part of the domain (a pricing engine, a regulated calculation, an integration with its own rules) and keeps its own report series doesn't count toward the size. Its description can't be confused with a core role's, so it doesn't cost the delegation accuracy the guideline protects. A team of four core roles plus two such specialists is fine.
- Over the guideline without that exception: merge. Fold the weakest specialist into the agent that does that work (for example migration rules into the repo implementer) and say so in the proposal.
- If two candidate agents would have nearly the same description, merge them. Overlapping descriptions make delegation unpredictable.

**In an audit, size alone is never a finding.** Don't report that an existing team has "too many" agents. What can be a finding is overlap: two agents whose descriptions claim the same situations (checklist item g in `existing-team.md`), with both lines as evidence.
