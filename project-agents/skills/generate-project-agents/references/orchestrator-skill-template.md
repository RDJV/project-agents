# Orchestrator skill template

Write this to `.claude/skills/<project-slug>-workflow/SKILL.md` (`<project-slug>` is the `slug` of the root entry in the scan).

How to fill it in:

- Replace every `{{placeholder}}`. Leave no `{{` in the result; the validator fails on it.
- Lines and sections tagged `[workspace]` are for workspace mode only; lines tagged `[single]` for single repo and monorepo. Keep the ones for your mode, delete the others, and remove the tags.
- Keep one "Specialist hooks" line per specialist or implementer you created and delete the rest. Every agent in the Team table must be used in a phase or a hook; the validator warns about agents that are only listed.
- The Team table must stay under a `## Team` heading with the agent name in backticks in the first column and the model in the last; the validator compares it with the agent files. Don't put repo names in backticks in the first column of other tables.
- Write `description` as a `>-` block, and keep the frontmatter model-invocable (no `disable-model-invocation`), so the skill starts on its own when someone asks to plan or build something.
- `{{skill version}}` is what `manifest.py version` prints. A new skill starts at version 1.0.0, in the marker and in the
  `Workflow:` line of Phase 7; `manifest.py bump` moves both. "Version marker and versioning rules" in
  `agent-contracts.md` says which step a change takes.
- The generated skill must stand on its own; it can't rely on this generator being installed.
- Write the skill in the project's language (`settings.language`). Keep the labels it reads from the agents' returns
  (`Status:`, `Verdict:`, `Security-sensitive:`, `Size:` … and their values) and the `## Team` heading in English.
- When the project has a `report_pattern`, use it wherever the template shows
  `{{report dir}}/<agent>/v<version>-<subject>-<date>.md`.
- Keep the rules that hold the cost down as they are: the "Trivial" route, one reviewer at a time, and "open the
  report only when the return leaves something out". Don't add "run all reviewers" shortcuts. The one exception is
  the next point.
- **Configuration is the product** (`config_only` in the scan, or the analysis found that configuration is the main
  content). One wrong setting can take a service down there, so a changed setting is Small and gets the
  `code-reviewer` pass. Leave out the three parts marked `{{not when configuration is the product: …}}` and keep the
  part marked `{{when configuration is the product: …}}`. In every other project it is the other way round. Only the
  text after the colon goes into the skill.
- **A core role that was not generated.** Remove its row and its steps, and never send work to it; the validator warns
  about that. Without `security-dependency-checker`, the `Security-sensitive: yes` line becomes: "show the user what
  the reviewer named and what could go wrong, and go on only after they confirmed it; this team has no agent for it",
  and step 3 of Phase 6 becomes that same confirmation, for a diff that touches security-sensitive code or a
  reviewer that reports it.
- The retro line at the end of Phase 7 stays as it is. When the project has a retro or improvement skill of its own
  (`claude.skill_details`), name that skill in the placeholder; otherwise drop the placeholder: the retro is then
  the `improve-agents` skill of the project-agents plugin, which the line does not need to name.
- Don't generate this skill when the project already has its own workflow skill (see `claude.skill_details` in the
  scan) unless the user asks for it; two skills that claim the same requests make it unpredictable which one starts.

---

````markdown
---
name: {{project-slug}}-workflow
description: >-
  Plan-then-implement workflow for {{project name}} using the project's agent team. Use this whenever the user asks to
  plan, pick up, implement, build, fix or refactor a ticket, issue, user story, feature or bug in this project, gives a
  ticket key or issue link{{ such as "ABC-123", when the tracker key is known }}, or asks for an implementation plan,
  even if they don't mention agents. Not for questions about the code{{not when configuration is the product:  or one-line changes}}.
---
<!-- generate-project-agents: agent={{project-slug}}-workflow version=1.0.0 skill={{skill version}} -->

# {{project name}} workflow

Coordinates the agents in `.claude/agents/` through a plan phase, an approval point, implementation and verification.
You (the main session) run this workflow, because only you can talk to the user; the agents do the focused work and
report back to you.

## Delegating and reading reports

Give every delegation two extra lines, so all reports of one task share a name and can be found together:

- `Subject:` the ticket or issue key (`{{ABC-123}}`); without one, a topic of two to five lowercase words with
  hyphens that you choose once and reuse for the whole task.
- `Date:` today's date as `YYYY-MM-DD`.

Each agent returns a short summary that starts with fixed lines, and writes a detailed report to
`{{report dir}}/<agent>/v<version>-<subject>-<date>.md` when its report level asks for one. Act on the return; open
the report file only when you need what the return leaves out: the full plan to show the user, or findings beyond
the ones listed (the number after `Blocking:`, `Should fix:` or `Findings:` says how many there are).

- `Agent: <name> v<version>`: note it; the summary lists which agent versions did the work.
- `Report: <path>`: note it for the summary. `Report: none` means the agent had nothing to record, which is a
  normal result. `none: in the return only` means the return names a secret and this repository is public: tell the
  user, and write it in no file, commit message or issue. `Report: not written: <why>` means you save the agent's return to that path yourself.
- `Status: blocked` or `needs decision`: stop that step. Resolve the question, asking the user when it is theirs to
  decide, then delegate again. Don't work around it.
- `Scope: larger than planned`: pause and go back to the user with what the agent found before continuing.
- `Verdict: changes required` (code-reviewer): fix the Blocking items and review again, with a new reviewer
  that gets those items and the diff.
- `Security-sensitive: yes` (code-reviewer): run `security-dependency-checker`.
- `Covered:` (test-writer): `not seen failing` on the test of a bug fix, or on a test that was moved, rewritten or made
  faster, means the proof is missing. Ask for it once; when it can't be given, name that test in the summary.
- `Size:` (planner): use it to correct your own size estimate.
- `Proposed writes:` (agents that read connected systems): show the user each write with its exact text and the
  system it goes to, and perform it only after the user approved that write. One approval covers one write.

A return without its `Agent:`, `Status:` and `Report:` lines is incomplete: ask the agent to report in its fixed
format. An agent that reached its turn limit comes back marked as partial, or with no report at all: resume it once
with "Deliver now: return your result in the fixed format and mark what you did not verify as not checked." If it
stops again, narrow the task (fewer files, one question) or tell the user; don't start the same task from scratch.

**A new agent or the same one.** Start a new agent for every new group of steps, every fix round and every re-check.
Give it the path of the earlier report, the findings it has to deal with and the files or diff concerned. An agent that
goes on carries everything it read before and pays for it on every request. Resume an agent only to finish what it was
doing: it stopped at its turn limit, it left out a line or a proof, or it waits for the answer to its own question.

## Team

| Agent | Role | Model |
|---|---|---|
| `planner` | Implementation plan | {{model}} |
| `code-reviewer` | Reviews the diff | {{model}} |
| `test-writer` | Tests for changed behavior | {{model}} |
| `security-dependency-checker` | Dependencies and security-sensitive code | {{model}} |
| `{{specialist or implementer}}` | {{role}} | {{model}} |

[workspace]
## Repositories

| Repo | Path | Stack | Full check |
|---|---|---|---|
| {{repo}} | `{{path}}/` | {{stack}} | `cd {{path}} && {{command}}` |

Sessions start in the workspace root, which is not inside a repo. Use `git -C <repo> ...` for git and
`cd <repo> && ...` for builds and tests, and pass commands to agents in that form.

## Size the work first

The full workflow costs time and tokens, so match it to the task. Estimate after intake and correct the estimate when
the planner reports its own `Size:` line.

| Size | Typical signs | Route |
|---|---|---|
| **Trivial** | A typo, a comment, formatting, docs only{{not when configuration is the product: , a config value}} | No agents at all. Make the change. |
| **Small** | One or two files, clear fix, no design choice{{when configuration is the product: , or one changed setting}} | No Explore, no `planner`. State a three-line plan and implement it yourself (even when implementers exist). Then one `code-reviewer` pass when the diff changes behavior; `test-writer` only if behavior changed. |
| **Medium** | Several files or one module, some design choices | Full workflow. Verify once, after all steps. |
| **Large** | Several modules{{ or repos}}, a data migration, a breaking or security-relevant change | Full workflow. Verify after each logical group of steps. |

When in doubt between two sizes, take the larger. If the user asks for a plan, always use `planner`. To take a shorter
route than the table gives, name the size and the phase you skip when you ask for approval, so the user chooses it
knowingly.

## Phase 1: Intake

1. If the user gave a ticket key or link, fetch the ticket with the connected issue-tracker tool{{ (tracker name)}} if
   there is one. If there isn't, ask the user to paste the description and acceptance criteria.
2. Restate the goal and acceptance criteria in a few lines. If acceptance criteria are missing, say so; the planner
   will list what it assumed.

## Phase 2: Explore (medium and large)

Use the built-in `Explore` agent to find the code the request touches, and pass the result to the planner so the
planning model doesn't spend its context on searching.
[workspace] Run one `Explore` per affected repo, in parallel.

## Phase 3: Plan (medium and large)

Delegate to `planner` with the ticket text, the acceptance criteria, the exploration results and any constraints the
user gave. The planner returns a plan whose steps each name an owner (an agent or `main`).

## Phase 4: Approval

Show the plan (read it from the planner's report file when the return is too brief) and ask for approval before
changing any project file. The user may adjust scope, reorder steps or reassign
owners. Small tasks: show your three-line plan and continue unless the user objects. If the user only asked for a
plan, stop here and offer to save it (for example to `docs/plans/<ticket>.md`).

## Phase 5: Implement

Work through the approved steps in order.

- Steps owned by `main`: implement them yourself.
- Steps owned by an agent: delegate with the step text, the relevant part of the plan and the files involved.
- If a step turns out larger than planned or needs a decision, pause and ask the user instead of improvising.
- At most one agent at a time, you included, runs tests in the same repo or checkout: test runs there share test
  databases, fixtures, snapshots and build output, and a second run makes the first fail as if the code were wrong.
  Read-only agents may run alongside, but no reviewer while `test-writer` works: it may break the code for a moment
  to see a test fail.
- A test that serves as evidence elsewhere (a compliance register, a release gate) is not moved, renamed or removed
  without updating that reference in the same change.
[workspace] - Steps in different repos may run in parallel only when neither depends on the other's result.
[workspace] - When a step changes a package or API that other repos consume, run the tests in each consuming repo
  too, each in its own repo.

### Specialist hooks

- `{{repo}}-implementer`: owns the plan steps inside `{{path}}/` for medium and large tasks.
- `api-contract-keeper`: runs right after the API side changes and before the consuming side is touched; consumer
  steps wait for it. {{how the contract is regenerated, e.g. `cd web && pnpm generate:api`}}
- `migration-specialist`: owns every step that adds or changes a database migration; runs before the code that needs
  the new schema.
- `error-investigator`: when the request starts from an error report or stack trace, run it in Phase 1 and give its
  findings to the planner (or use them directly for a small fix).
- `docs-writer`: runs in Phase 6, after the code is verified, when user-facing behavior or setup changed.
- `performance-reviewer`: runs in Phase 6, after `code-reviewer`, only when the diff touches
  {{the hot paths its prompt names}} or the plan marks a step as performance-relevant.

## Phase 6: Verify

When: small, once at the end (reviewer only, tests if behavior changed); medium, once after all steps; large, after
each logical group of steps. A step is ready for review when it is complete and its diff is more than a typo, a
comment, formatting or docs.

Reviewers run one after another, not all at once: `code-reviewer` first, the others only when their trigger matches.
A reviewer whose trigger does not match is not run "to be sure".

1. `test-writer`: when behavior changed, add or update tests, run them, report results. Pass the plan's `Tests:` line,
   and say when the change is a bug fix.
2. `code-reviewer`: review the diff against the plan and the CLAUDE.md conventions. Give it the command and the result of
   each check you already ran that it can't run itself, so no finding rests on "not verified" for something you know.
3. `security-dependency-checker`: only when a dependency manifest or lockfile changed, the diff touches
   security-sensitive code (auth, crypto, permissions, input parsing, secrets), or the reviewer reports
   `Security-sensitive: yes`. `Highest severity: critical` or `high` is blocking.
4. Fix blocking findings and verify again, each round with new agents (see "A new agent or the same one"). After two rounds with blocking findings left, stop and show the user what
   is still open.

Before the summary, run the full check{{when part of it starts a container or loads the config for real: ; ask the user
before the part that starts something}}:
[single] `{{full check command}}`
[workspace] the "Full check" command of each affected repo.

## Phase 7: Summary

Start with the line `Workflow: {{project-slug}}-workflow v1.0.0`, so a later retro knows which version of these rules
was used. Then report what changed{{ per repo}}, test results, review findings that remain (non-blocking), the agents that did the
work with their versions and the report files they wrote (for example "planner v1.0.0 — {{report dir}}/planner/v1.0.0-ABC-123-2026-01-15.md"),
and a suggested commit message{{ in the project's convention, e.g. "ABC-123: <summary>"}}. Don't commit, push or open a merge request unless
the user asks.

End with one line that offers a retro, and only when the task gave a reason: the user corrected the plan or an
agent, a review needed a second round, an agent was resumed or returned `Scope: larger than planned`, or a reviewer
found what the plan should have named. Say which of these happened and that asking "run a retro on this session"
turns it into a few proposed changes to the agents{{, or name the project's own retro skill}}. A task that went by
the plan gets no such line, and one session gets it at most once.

## Skip the workflow when

- The user asks a question about the code.
- The change is trivial: a typo, a comment, formatting, docs only, a rename in one
  file{{not when configuration is the product: , a config value}}. Make it and run no agent.
- The user explicitly says to skip planning. Offer a `code-reviewer` pass at the end when the diff changes behavior.
````
