---
name: generate-project-agents
description: >-
  Sets up a team of Claude Code subagents tailored to this project in .claude/agents/, wires it into CLAUDE.md
  and generates a workflow skill. Use when the user wants to create, set up, refresh or tune agents or an agent
  team for a project, or to audit, adopt or remove a team it already has.
---

# Generate project agents

Set up a small, well-scoped team of Claude Code subagents for the project in the current working directory, wire them into CLAUDE.md so they get used without anyone typing a slash command, and generate an orchestrator skill that drives the plan phase and hands work to the right agent.

The output lives in the project and is meant to be committed, so the whole team benefits.

**When this skill applies.** The user wants to create, generate, set up, refresh or tune subagents or an "agent team" for a project, asks which agents a repo should have, wants CLAUDE.md to know about its agents, or wants an automatic plan-then-implement workflow with agents, even when they never say "subagent". It also applies to a team the project already has: to audit, review or adopt it. On a hand-built team the skill asks first and can run a read-only audit that writes only a report. Bringing a generated team up to a newer plugin version is the `improve-agents` skill's job. When the user wants the generated team gone, follow "Removing the team" in `references/re-running.md`; nothing else on this page applies then.

**Language.** Reports and the project-specific text of agents are written in the project's language, which the scan detects from CLAUDE.md and the existing agents (`claude.conventions.language`). On `confidence: high` use it; otherwise ask the user once, together with the other questions: in the approval screen of step 5 for a new team, with the standard question of step 2 for an existing one. A project that writes its agents in one language and CLAUDE.md in another is reported as such (`language.split`), and each text follows the file it lands in. The lines that scripts and the workflow read (return lines such as `Status:`, the fixed blocks, section headings of generated agents, ids, commands) stay in English in every language; `references/existing-team.md` has the rule and a translation table for report headings.

**A project that already has a team** is not a greenfield run. When agents exist that this skill did not write, step 2 stops and asks what the user wants before anything is proposed; see `references/existing-team.md`.

## Why it works this way

- **Agents are picked by evidence, not by habit.** A repo with no tests does not need a test-writer that assumes JUnit; a repo with three package managers needs a dependency checker more than most. Every proposed agent should point to something the scan found.
- **Cheap models for narrow, read-only work; strong models for reasoning.** Review and exploration run often, so they get a fast model. Planning decides what everything else does, so it gets the most capable model. See `references/agent-catalog.md` for defaults.
- **Nothing is overwritten without consent, and decisions stick.** People hand-tune agents and CLAUDE.md. Show a proposal and a diff, write only after the user approves, and record what they rejected or changed so the next run doesn't ask again.
- **The project's conventions outrank this skill's defaults.** A hand-built team has its own report paths, finding ids, version scheme and language, often guarded by a test. The contract below describes agents this skill writes; it is not a standard to hold someone else's agents to.
- **Short answer to the session, report on disk when there is something to record.** Each agent returns about ten fixed lines to the main session. Its report level decides when it also writes `docs/agents/<agent>/v<version>-<subject>-<date>.md`: always (planner), only with findings (the default), or never. The main context stays small, and the reasoning stays available to people.
- **A team is paid for on every run.** Descriptions and CLAUDE.md load into every session, an agent without a model inherits the session's, and a reviewer that runs on every edit costs more than one that runs after a finished step. So every agent states its model and effort, descriptions stay near 300 characters, read-only agents have a turn limit, and triggers are narrow.
- **The fixed parts are fixed.** Every generated agent has the same sections, boundaries and return lines, and a version it states in each report. The workflow reads those report lines, so they are copied from `references/agent-contracts.md`, not rewritten per run, and the validator rejects an agent that deviates.
- **The orchestrator is a skill in the main session, not an agent.** The plan has to be shown to the user and approved before implementation starts, and only the main session can talk to the user. So the orchestrator skill runs in the main conversation and delegates to the agents.

## Scripts

The scripts are in `${CLAUDE_SKILL_DIR}/scripts/` (Python 3.8+, standard library only). If that variable shows up unexpanded, use the folder this SKILL.md was loaded from. Use `python` on Windows and `python3` elsewhere.

| Script | Purpose |
|---|---|
| `scan_project.py` | Detect mode, stacks, commands, existing Claude files, the team state and the project's conventions |
| `manifest.py` | Track generated files, adopted files, settings, the user's decisions and the plugin version the team matches |
| `claude_md_block.py` | Insert, replace or check the managed block in a CLAUDE.md |
| `validate_agents.py` | Validate the agent files and the generated workflow skill |
| `apply_edits.py` | Apply the edits of an audit, an `improve-agents` run or a `streamline-agents` step, all or by finding id |
| `team_status.py` | The state of the team on one screen with the next step; with `--hook`, the notice at session start. The `status` skill shows it |
| `agent_models.py` | Show and change the model and effort per agent, in every file that has to agree. The `choose-models` skill runs it |
| `usage_report.py` | Tokens per agent from this project's recent session logs: starts, the size of a start, totals; per run and per kind of tool call with `--runs` and `--tools`. Numbers and names only |

The scripts accept paths in any shell style (`C:\dir`, `C:/dir`, Git Bash `/c/dir`), so a path never has to be rewritten for the shell at hand. `scan_project.py . --commands` prints the commands for this machine with absolute, quoted paths that work in PowerShell and in Git Bash, plus the chained form for each shell (`;` in PowerShell, `&&` in bash); the scan output carries the same under `commands`.

**When Python is missing.** Every script needs Python 3.8 or newer, and nothing in this plugin works well without them: the manifest, the validation and the edits all go through scripts. So check before step 1, with the first command you run. Signs that Python did not start: "command not found", exit code 127 or 9009, or on Windows the line "Python was not found; run without arguments to install from the Microsoft Store" (that is a placeholder, not Python). Try the other names once: `python3`, `python`, and on Windows `py -3`. If one works, use it for the rest of the run. If none does, stop and tell the user in two lines what is missing and how to get it (`winget install Python.Python.3.13` on Windows, `brew install python` on macOS, the package manager on Linux, or python.org), and that a new terminal or session is needed afterwards. Don't do by hand what the scripts do: a team written without the manifest and the validator can't be refreshed, upgraded or removed later.

## The helper agent

This plugin ships a helper, `project-agents:agent-team-builder` (`agents/agent-team-builder.md` in the plugin), on the `opus` alias at medium effort. It does the analysis and the writing, so the quality of the generated team doesn't depend on which model the session happens to run, and the reading stays out of the main context. You, the main session, keep everything that involves the user: questions, the proposal, approval, recording decisions.

**The helper's model.** `analyze` and `build` always run on the helper's own model: they decide and write the team. For the read-and-report tasks (`audit`, `edits`, `improve`, `streamline`, `retro`) the user can choose a cheaper one, and you pass it as the `model` of the delegation, which takes precedence over the helper's file. Take it from, in this order: what the user asked for in this session ("run the audit on sonnet"), then `settings.helper_model` in the manifest check. Without either, pass no model. The setting is stored with `manifest.py setting . helper_model=sonnet` (`opus`, `sonnet`, `haiku` or `fable`: a delegation takes an alias, not a full model id), lives in the project's manifest and so survives a plugin update. An audit-only run stores it only when the user agreed to the settings file (`references/existing-team.md`); without that, the choice comes from the user's words. When you pass a cheaper model, say once what it trades: a lower cost per run, and an audit that may miss findings or weigh them less well; `edits` is the more mechanical task and loses least. The alias gives the newest Opus this Claude Code version knows; a user who needs another version, for example because the newest one asks for data retention (`note` in `../choose-models/references/models.json`), sets `ANTHROPIC_DEFAULT_OPUS_MODEL`, which moves every use of the alias. Never edit the helper's file in the plugin cache: an update overwrites it. When `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` is set, Claude Code ignores both the helper's model and the one you pass; tell the user when they ask for a model.

The helper is available whenever the plugin is enabled; there is nothing to install. Delegate to it by its scoped name, `project-agents:agent-team-builder`. If it can't be started (the skill is used without the plugin, or outside Claude Code), do all the work yourself; everything below still applies.

Delegations name the task, the project root, the skill directory, the report directory (or a full `Report path:` when the project has its own report convention), the `Language:`, a `Repository:` line (`public`, `private` or `unknown`; see "Public or not" in step 1), and a `Subject:` (project or repo name plus task) and `Date:` for the helper's own report. An `analyze` task gets a `Report path:` in the temp folder (`commands.edits_dir` in the scan): the user has not agreed to anything yet, so a run that stops leaves no file in the project:

| Task | When | Helper returns |
|---|---|---|
| `analyze` | Step 1, one delegation per repo or sub-project (in parallel in a workspace); pass that project's scan entry | A fact sheet: stack, layout, conventions, confirmed and unverified commands, specialists that pass the two-signal rule |
| `build` | Steps 6 to 9, after approval; pass the approved proposal and the user's changes | The files written, each with its version, and the validation output |
| `audit` | An existing team: the user chose "audit only", or a later run in place of `analyze` | Findings `A1` … `An` with severity and evidence, a verdict per file (keep, update with the version step, retire), and the open decisions. Writes only its report |
| `edits` | After the user approved findings of an audit, or a step of `streamline-agents` | An edits file for `apply_edits.py`, in the temp folder you pass as `Edits path:`. Changes no project file and writes no report file |
| `improve` | The `improve-agents` skill, its steps 1 to 3 | Findings `I1` … `In` (upgrade and token use) with severity, and an edits file for `apply_edits.py` in the temp folder. Writes only its report in the project |
| `retro` | The retro mode of the `improve-agents` skill | A retro report: what went well and wrong in a finished session, whether earlier changes worked, and at most five proposals `RP1` … `RP5`. Writes only that report |
| `streamline` | The `streamline-agents` skill, its step 2 | The plan for role skills: where each section of CLAUDE.md goes, which rule skills each agent preloads, and the sizes before and after. Writes only its report |

Read the helper's `Status:` line first. On `blocked` or `needs decision`, resolve the open point (ask the user if it is theirs to decide) and delegate again; don't fill the gap yourself. The helper is not part of the project's team: leave it out of the proposal table, the CLAUDE.md block, the workflow skill and the team size.

**The hand-back is the report.** The helper's final message is its complete return, whether it reaches you as the result of the delegation or as a message from the helper. A task notification about the same helper that arrives besides it carries nothing more: don't wait for it, don't read it as a second result, and don't repeat or re-delegate the work because of it.

**Open points are the user's.** What the helper lists under `Open points:` (and under "Open decisions for the user" in an audit) are questions for the user. Put them to the user; don't answer them yourself and don't act on any of them before the user has answered.

## Workflow

Copy this checklist into your task list and work through it in order.

1. Scan the project and read earlier decisions
2. Existing team that this skill did not write: ask the standard question
3. Decide the mode, and in a workspace where the team lives
4. Build the proposal
5. Show the proposal and diff, get approval, record decisions
6. Write agents
7. Update CLAUDE.md (managed blocks)
8. Generate the orchestrator skill
9. Validate and record the manifest
10. Report back

### 1. Scan and read earlier decisions

```bash
python "${CLAUDE_SKILL_DIR}/scripts/scan_project.py" .
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" check .
```

Read the scan from the command output; don't save it in the project. If the output is too large to read comfortably, add `--out auto`: the scan then goes to a file in the system temp directory, and the command prints that file's absolute path, the team state and the detected language. Both commands only read; neither creates a manifest or any other file in the project.

The scan reports the mode (`single`, `monorepo` or `workspace`) and, per project (in a workspace, the git submodules the root's `.gitmodules` declares are projects too, listed in a `.code-workspace` file or not; `workspace.submodules_not_in_code_workspace` and `workspace.submodules_not_initialised` name the ones to mention):

- `name`, `slug`: the name the project gives itself in its manifest (workspace root: the `.code-workspace` file that is not named after one of its folders), falling back to the folder name. The root never shares a slug with one of its projects. Use `slug` of the root entry as `<project-slug>`.
- `languages`, `modules`, `manifests`, `signals` (framework, test, lint, migrations, data, api, security, errors, performance, infra), `package_manager` (JavaScript only) and `python_tool`.
- `ci_commands`: the commands the CI files run. `package_scripts`: the scripts in package.json. `commands_guess`: a guess from the tooling.
- `ci`, `containers`, `api_specs`, `docs`, `readme`, `issue_tracker_hints` (lines from README/CLAUDE.md that mention a tracker).
- `migrations` (tool, directory, number of files, the config that points at it) and `migration_dirs`. Directories are found by name and through the tool's config (Drizzle, Prisma, Knex, Alembic, Flyway, Liquibase), so `drizzle/` is found even though nothing in its name says "migrations".
- `infra_files`: compose files and reverse proxy configs (nginx, Caddy, Traefik, HAProxy), each with its tool. `config_only`: `true` when configuration is the product: such files or Terraform, no dependency manifest and no application code. The team is then smaller and a changed setting is not trivial; the catalog and the workflow template say how.
- `testing`: leads on the tests. `one_worker`: Playwright set to one worker everywhere (one worker in CI only is its documented advice and is not listed); `fixed_waits`: the number of waits for a fixed time in the test files, and the files with the most; `guides`: files that may be the project's test guide.
- `secrets`: lines in tracked files that look like a secret: file, line and kind, never the value; `in_test` marks those in tests and fixtures, which are often made up. `checked: false` outside a git repository.
- `package_scripts_not_in_claude_md`: scripts CLAUDE.md never names as a command; documentation gaps worth mentioning.
- `claude`: existing `CLAUDE.md`, `AGENTS.md`, agents, skills, managed block, manifest, and:
  - `team_state`: `none`, `unmanaged`, `adopted`, `generated` or `mixed` (the manifest check reports the same value);
  - `agent_details` and `skill_details`: per existing agent and skill its description, its length, model, tools and whether this skill generated it; per agent also effort, turn limit, preloaded skills, `omit_claude_md`, version (the marker's, or the one a hand-built agent states next to its own name), prompt length and `start_chars` (what it loads at start besides its own prompt);
  - `claude_md_lines` and `managed_block_lines`: the size of CLAUDE.md and of this skill's block in it; `reports`: per agent the number of report files and their median length;
  - `guard_tests` and `guard_scripts`: tests and scripts that name the agent files, the skills or CLAUDE.md, each with a `kind`: `reads` (a guard), `writes` (a fixture) or `mention`, and under `guards` the kinds of file it covers. The `reads` leads come first and are constraints: a change to those files must keep them passing. `guard_tests_dropped` above 0 means the list of the others was cut;
  - `always_loaded`: the files that load into every subagent start (CLAUDE.md, rule files without `paths`, their imports), their size, and how that compares with the median agent prompt;
  - `descriptions`: what every main session loads for descriptions: those of the agents and of the skills Claude may start by itself;
  - `claude_md_references`: lines in agents, skills and rule files that send the reader to CLAUDE.md, those an agent can follow first;
  - `personal_paths`: home-directory paths in CLAUDE.md and the shared files under `.claude/`, which work on one machine only;
  - `untracked_files`: instruction and team files (CLAUDE.md, AGENTS.md, rules, agents, skills) that git does not track, with whether git ignores them; `checked: false` when the folder is no git repository or git is missing. The scan runs `git ls-files` for this, which only reads;
  - `conventions`: leads on the project's own rules, each with its source line: `language` (with `by_kind` and `split`), `language_rules`, `report_paths`, `finding_id_hints`, `versioning` (scheme, version lines, changelog files).

**Public or not.** Reports describe weaknesses with file and line, so it matters who can read them. When the repository that will hold the reports has a remote, ask the GitHub CLI, from that repository's folder: `gh repo view --json visibility --jq .visibility`. `PUBLIC` is public; `PRIVATE` and `INTERNAL` are private. When there is no `gh`, it is not signed in, the remote is not on GitHub or the command fails, the answer is `unknown`: say so in the proposal, and don't guess it from a license or a README.

**Possible secrets.** When `secrets.total` is above 0, tell the user before the proposal: file, line and kind per lead, those outside tests first. Say that these are leads from a simple pattern check, not a complete secret scan, and that a real one has to be replaced at its source, because git history keeps the old value. Never show or repeat a value, not in a delegation or a report either, and change nothing about it.

**Which command to trust.** A command in `ci_commands` or `package_scripts` is confirmed: the project itself runs it. A command that appears only in `commands_guess` is a guess; when you use one, mark it `(unverified)`. Don't run builds or test suites to confirm commands; that can be slow, need services, or have side effects. Prefer the CI form when the two differ (CI runs `./mvnw verify`, the guess says `./mvnw test`: use the CI one for the full check and mention the quicker one as such).

Signals come from dependency manifests, so treat them as leads: a detected tool is not yet a reason for an agent (see the catalog's rule for specialists).

The scanner can't see conventions (layering, naming, error handling, test style), and the agents' prompts need them. Delegate an `analyze` task per project to the helper, which reads the README, the existing CLAUDE.md, the CI config and one or two representative source and test files. Without the helper, read those yourself. Keep it quick; the goal is accurate agent prompts, not an audit.

The manifest check tells you what a previous run generated and what the user decided: files they edited or deleted, agents they rejected, and settings they overrode. `references/re-running.md` explains how to honor each: read it whenever the check found a manifest. It also reports the `team_state`, which decides step 2.

### 2. Existing team: ask before proposing

Look at `team_state` before anything else:

- `none`: go to step 3. If `user_owned_skills` is not empty, read their descriptions (`claude.skill_details`) so the proposal doesn't duplicate a workflow the project already has.
- `unmanaged` with `settings.team_mode: audit-only`: the user chose earlier to keep the team as it is. Don't ask the standard question again. Offer an audit, say in half a sentence that adopting or adding roles is still possible, and write nothing else.
- `unmanaged`, without that setting: the project has a hand-built team. **Stop here.** Read `references/existing-team.md`, tell the user what the scan found (number of agents and skills, language, the convention leads), and ask the standard question with its four options: audit only, adopt, add missing roles alongside, replace with a generated team. Do not build a proposal, choose a report directory or write anything before the answer.
- `adopted`: the user registered their own team earlier. Don't ask again; offer an audit, and write only what they ask for.
- `generated` or `mixed`: a later run; follow `references/re-running.md`. Hand-built agents in a `mixed` team stay as they are.

What each answer leads to, the audit-only recipe and how approved findings are applied are in `references/existing-team.md`.

### 3. Decide the mode

**Single** (`mode: single`): one project at the root, possibly with build modules (Maven modules, Gradle includes, npm/pnpm workspaces). Agents go in `<root>/.claude/agents/`, the orchestrator in `<root>/.claude/skills/`, and the single-repo block from `references/claude-md-block.md` in `<root>/CLAUDE.md`. Mention the modules in the block only when they differ in stack or conventions.

**Monorepo** (`mode: monorepo`): one git repo with independent sub-projects. Same locations as single, with one short section per sub-project in the CLAUDE.md block.

**Workspace** (`mode: workspace`): several repos under one root, or folders listed in a `.code-workspace` file. Here the location of the team needs a decision, because of how Claude Code loads configuration:

> Claude Code loads `.claude/agents/` and `.claude/skills/` from the directory the session starts in, upward to that directory's repository root, and no further. Agents in a workspace root are loaded only by sessions started *in* the workspace root. A session started inside one of the repos never sees them. And if the workspace root is not itself a git repo, files there are not version-controlled, so teammates don't get them.

Look at the `workspace` object in the scan (`root_is_git_repo`, `folders_outside_root`) and ask the user how they start Claude Code and how the team should receive the agents. Offer these options, recommending the first that fits:

| Option | Fits when | What to do |
|---|---|---|
| **A. Team in the workspace root** | Sessions start in the workspace root, and the root is a git repo (or the user will make it one, or the setup is personal) | Agents and workflow skill in `<root>/.claude/`. If the root is not a git repo, say plainly that these files stay on this machine until it becomes one. If the user wants to make it a repo, offer a `.gitignore` that excludes the child repos. |
| **B. Team in a dedicated config repo** | The root can't be a repo, or folders live outside the root (`folders_outside_root` is not empty) | Put `.claude/` in one small repo the whole team clones (existing or new) and load it into sessions with `claude --add-dir <that repo>` or `/add-dir`, which also loads that directory's agents and skills. Document the command in each repo's CLAUDE.md block. |
| **C. Copies per repo** | Sessions usually start inside a single repo | Write the agents that apply into each repo's `.claude/agents/`, with repo-specific prompts, and a workflow skill per repo. Each repo gets its own manifest. Costs: duplicates to keep in sync by re-running this skill, and no cross-repo planning from inside one repo. |

A and C can be combined when the user works both ways. A root session loads only the root team and a repo session only that repo's copies, so the two never clash; keep the names identical so CLAUDE.md and the workflow read the same everywhere.

Each repo's `CLAUDE.md` gets a managed block with that repo's facts (stack, commands, conventions, which agents apply). Claude loads it when it works in that repo, and the agents read it for repo-specific context. These blocks change files inside repos the team shares, so list them in the proposal as their own item. When the team itself is personal (option A in a non-git root), ask whether to write them at all: teammates would see a block that points at agents they don't have. If the user declines, put the repo facts in the root CLAUDE.md block instead.

**Paths in a workspace.** A session that starts in the workspace root is not inside any repo, so a bare `git diff` or `./mvnw test` fails there. Every agent prompt, the workflow skill and the root block must give commands in a form that works from the root: `git -C <repo> diff`, and `cd <repo> && <command>` for builds and tests. This applies to options A and B; in option C the session is already in the repo.

Ask the location question in the approval screen of step 5, not here: the user then answers everything in one go, and nothing is written before that.

### 4. Build the proposal

Read `references/agent-catalog.md`. It lists the roles, when each earns its place, and the default tools, model and effort.

Always include the **planner**. Include the other core roles only when the scan supports them, and specialists only when they pass the catalog's two-signal rule.

Keep the team small; the catalog's "Sizing the team" gives the guideline and its exception for domain specialists. Each extra agent adds a description that competes for Claude's attention when it decides whom to delegate to, so a small team with sharp descriptions delegates more reliably than a large one.

Apply the earlier decisions from the manifest: leave out agents listed under `rejected`, and use the values under `overrides` instead of the catalog defaults.

For each agent decide:

- `name`: lowercase-with-hyphens, unique, no `:`. Specialists are named by role (`migration-specialist`); in workspace mode, prefix the repo when the role is tied to one repo (`shop-api-migration-specialist`).
- `description`: the delegation trigger, written as "Use proactively when …" plus concrete situations, in about 300 characters. This is what makes automatic delegation work. Reviewers trigger after a completed implementation step with a non-trivial diff, not on typos, comments, formatting or docs-only changes; the security checker on dependency manifests, lockfiles, security-sensitive code or reviewer escalation. See `references/agent-file-format.md`.
- `tools`: the smallest set that lets it do its job, always listed; omitted only for an agent that needs connected (MCP) tools. Report-only roles get no `Edit`; they get `Write` for their report file only (see the catalog).
- `model` and `effort`: from the catalog unless the user or the manifest says otherwise. Always written in the file: never `inherit`, never left out.
- `maxTurns` (read-only roles) and the report level (`always`, `on-findings`, `never`): from the catalog. No `skills:` preload unless every run of the agent needs that skill; then give the reason in the proposal.
- The project-specific parts of the prompt: the role statement, the Context section and the working steps. The rest (sections, first step, self-check, proof step, deliver step, boundaries, the connected-systems rule, report format, version marker) is fixed by `references/agent-contracts.md`.

### 5. Show the proposal, get approval, record decisions

Present a compact table (name, purpose, model and effort, tools, report level, the evidence it was chosen on), then a short list of roles you considered and left out with the reason, then what will be written where. Include the report location, and whether the repository is public, private or unknown. First look for the project's own convention (`claude.conventions.report_paths`, confirmed by reading the line it names): when CLAUDE.md or existing agents state a report path pattern, propose that pattern and store it with `manifest.py setting . "report_pattern=<pattern>"`, using `<agent>`, `<subject>`, `<date>` and optionally `<version>`. Without one, agents write their reports to `docs/agents/<agent>/` (in a workspace: relative to where sessions start). The reports question of the approval screen below settles the location and whether reports are committed; if the user picks another directory, store it with `manifest.py setting . report_dir=<path>`, and if they want them ignored, add the directory to `.gitignore` after approval. In a public repository a committed report is published, so there "ignored by git" is the default, with that reason in one line; when the project's own convention commits its reports there, say what that means and let the user decide. For existing agent files show a unified diff. For CLAUDE.md, `claude_md_block.py diff <file> <block-file-or->` prints exactly what would change without writing anything.

When a CLAUDE.md has more than 200 lines (`claude.claude_md_lines` in the scan), say so in the proposal and name what could move into a skill: workflow steps, checklists, long command tables. It loads into the main session and into every agent. Change nothing outside the managed block unless the user asks. The generator does not restructure CLAUDE.md by itself; step 10 recommends the `streamline-agents` skill when the load per agent start is large.

**One screen, one round of questions.** Everything the user has to decide comes after the proposal in a single `AskUserQuestion` call (it takes up to four questions); without that tool, as one numbered list in one message. State the default of each question in the proposal text, so approving a normal run is one answer per question and the first option each time:

| Question | Options, the default first | Ask it when |
|---|---|---|
| The team | Approve as proposed · Change something (drop an agent, another model, a rename) · Stop, write nothing | Always |
| Reports | `docs/agents/`, committed · `docs/agents/`, ignored by git · Another folder. In a public repository: `docs/agents/`, ignored by git · `docs/agents/`, committed (published with the code) · Another folder | The project has no report convention of its own; with one, state it in the proposal and don't ask, unless the repository is public and that convention commits the reports |
| Where the team lives | The option of step 3 that fits, then the others | Workspace mode only |
| Language | The detected language · English | The scan's `confidence` is not `high` |

Ask nothing the scan, the manifest or the user's request already answers, and no question whose answer changes nothing. Don't follow an accepted default with a second question about it. When the user chooses "Change something", apply what they say, show only the rows that changed, and ask the team question once more; the other answers stand. Don't write anything before the team question is answered with an approval.

Record what the user changed, so the next run starts from their choices. Record a rejection even when the role wasn't in your proposal (the user is telling you not to bring it up later). An override must land in three places that have to agree: the agent file, the model column of the CLAUDE.md block, and the Team table of the workflow skill; the validator fails when they differ.

```bash
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" decide . reject docs-writer "docs live in Confluence"
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" decide . override code-reviewer model=sonnet
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" decide . override code-reviewer report=always
```

`report=<level>` is the one override that is not a frontmatter field: it selects the variant of the fixed report step (see `references/agent-contracts.md`).

### 6. Write agents

Steps 6 to 9 are one `build` delegation to the helper; without it, do them yourself.

Write one file per agent to `.claude/agents/<name>.md`: the format from `references/agent-file-format.md`, the fixed blocks and the report format from `references/agent-contracts.md`. Fill the report path in each agent with the report directory from `manifest.py setting .`, use the report step for the agent's report level, and give each agent that can write a report its `### Report file` subsection. New agents start at version 1.0.0. An existing generated agent that changes is bumped with `manifest.py bump . <file> patch|minor|major` (the contracts file says which level). In a project that keeps its own version scheme (`versioning=project`), follow that scheme and its changelog; the bump is then optional and `record` doesn't insist on it. Claude Code picks up agent files within a few seconds; no restart needed.

### 7. Update CLAUDE.md

Compose the block from `references/claude-md-block.md` and apply it with the script, which replaces only the text between the markers (or appends the block, or creates the file) and keeps the file's line endings. Pass the block on stdin or from a temp file:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/claude_md_block.py" apply CLAUDE.md <block-file-or->
```

Everything outside the markers belongs to the user. If the script reports more than one block or unbalanced markers, stop and ask the user which to keep. When creating a new CLAUDE.md, write a 3 to 6 line project summary first, then apply the block.

### 8. Generate the orchestrator skill

Create `.claude/skills/<project-slug>-workflow/SKILL.md` from `references/orchestrator-skill-template.md`. Fill in the real agent names, the repo map (workspace mode), the build/test commands and the issue tracker (see `issue_tracker_hints`; leave the tracker wording generic when there is none). Give every specialist and implementer a place in a phase, using the template's "Specialist hooks"; an agent that is only listed in the Team table never gets used. It carries a version marker like an agent and starts at 1.0.0; an existing one that changes is bumped with `manifest.py bump`. Keep it model-invocable (don't set `disable-model-invocation`), so it starts automatically when someone asks to plan or implement a ticket, feature or bug fix.

### 9. Validate and record

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_agents.py" .claude/agents --skill .claude/skills/<project-slug>-workflow/SKILL.md --claude-md CLAUDE.md
python "${CLAUDE_SKILL_DIR}/scripts/claude_md_block.py" check CLAUDE.md <each repo CLAUDE.md you touched>
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" record . ".claude/agents/*.md" .claude/skills/<project-slug>-workflow/SKILL.md CLAUDE.md
```

`validate_agents.py` reads the manifest's settings: with a `report_pattern`, generated agents are checked against the project's pattern in place of the default report path. Hand-built agents get the frontmatter checks only.

The validator checks frontmatter (including values that a strict YAML parser would reject, such as an unquoted description containing `: `), names, models, tools, leftover `{{placeholders}}`, the contract (version marker, the four sections, first step, self-check, report-file step and path, boundaries, the role's return lines), that the workflow skill and the CLAUDE.md table name existing agents with the right model, that every agent is used in a phase, and that the agents match the user's recorded decisions. Fix every error and re-run until it passes; warnings are judgment calls, except that a freshly generated agent never lacks the deliver step or, when it inherits all tools, the `Proposed writes:` line. Five of them are about what the team costs on every run, and a freshly generated team should have none: no `model` or `effort`, a description over 300 characters, a `skills:` preload (not when the agent sets `omitClaudeMd`: its rules then come from those skills), a read-only agent without `maxTurns`, and a CLAUDE.md over 200 lines (that last one is the user's to fix).

Record the agent files and the workflow skill you wrote in this run. `record` stores the version of each agent and of the workflow skill, and refuses one whose content changed while its version didn't; bump it and record again. For a CLAUDE.md only the hash of the managed block is recorded: the rest of the file is the user's and is not tracked. The first `record` of a team also stores the plugin version it was generated with (`team_version`); later records leave it alone. In option C, run the three commands inside each repo, and name each repo's CLAUDE.md that got a block.

### 10. Report back

Give a short summary: the agents with their versions and models, which files changed (for a refresh: old → new version per agent), where the team lives and what that means for how sessions must be started (workspace mode), and how the flow now works ("ask Claude to plan ABC-123 and the workflow skill starts the planner"). Suggest committing `.claude/` and the CLAUDE.md changes. Mention that `/agents` in Claude Code shows the team, that typing `/project-agents:status` shows where it stands and what to do next, that running this skill again refreshes it after the codebase changed, and that the `improve-agents` skill brings it up to date after the plugin was updated (a session start says so when a plugin update changed what a team gets).

**Recommend the next step when the numbers call for it (one line).** Every agent you just wrote starts with the whole CLAUDE.md and the unscoped rule files. Scan once more after the build; when `claude.always_loaded.times_median_agent_prompt` is above 2 (it is `null` when every agent sets `omitClaudeMd`: then don't), or CLAUDE.md has more than 200 lines, say what an agent start loads in characters and recommend the `streamline-agents` skill (`/project-agents:streamline-agents`): it guides the user through giving each agent only the rules of its role, without the main session losing any. Don't start it yourself and don't recommend it below those numbers: there it adds skills to maintain and saves little.

When `testing.one_worker` or `testing.fixed_waits` has something, name it in one line as a lead on a slow or flaky suite, with its numbers. One worker can be on purpose (a shared database), so call it a question, not a fault, and change nothing.

Mention in one line that the user can pick the model and effort of each agent later on, with advice, by asking for other models (the `choose-models` skill).

Mention once that the team can learn from its own sessions: after a task in which the user had to correct an agent, or a reviewer found what the plan should have named, asking for a retro ("run a retro on this session") turns that into a few proposed changes to the agents. That is the retro mode of the `improve-agents` skill.

**Feedback to the plugin's maintainer (optional, at most one line).** This plugin improves through what real runs show. Offer once, at the very end, to draft feedback when the run gave a concrete reason:

- you had to improvise: the skill or a reference didn't cover the situation, two rules contradicted each other, or a script missed or misread something (the helper lists these under `Plugin notes:`);
- the project has a structure, agent, convention or workflow that would help other projects too.

Say what you would report in one sentence and ask whether to draft it, for example: "The scanner missed this project's migration folder; shall I draft a short report for the plugin's maintainer? You read it before anything is sent." The feedback skill starts only when the user types it, so on yes ask them to type `/project-agents:feedback` in this session: it then drafts from what this run found, writes the draft outside the project, keeps the project anonymous, and sends nothing until the user approved the exact text. Don't offer when the run went by the book and settled no open check, when `settings.feedback` is `never`, or a second time in the same session. An audit that promised to write one file still writes one file: the draft never goes into the project.

**A result.** Some changes of this plugin still wait for proof on a real project. Before the offer, run

```bash
python "${CLAUDE_SKILL_DIR}/../feedback/scripts/feedback.py" checks --run generate --root .     # after an audit: --run audit
```

It names the open checks this kind of run can answer, often none, and sends nothing. When this run met a check's `when`, the offer may name the outcome, pass or fail: "This was a first run on a project without a team, and it went as intended; the maintainer still waits for that. Shall I draft a short result?" Judge by what the run showed, do no extra work for it, and keep it to one offer in total: something that fell short goes first.

**Storing a no.** When the user declines the offer, drop it. With a manifest, store it: `manifest.py setting . feedback=never`. Without one, ask once whether to remember it, and say that this adds one small file, `.claude/generate-project-agents.json`, with that setting only; on no, write nothing.

## Reference files

- `references/existing-team.md`: team states, the standard question, the project's conventions, language, the audit (the audit-only recipe, constraints, checklist, report format), the re-audit and applying findings. Read in step 2 whenever agents already exist.
- `references/re-running.md`: a later run on a team with a manifest: what each key of the manifest check means and how to honor it, and how to remove the team. Read in step 1 whenever the check found a manifest.
- `references/agent-catalog.md`: roles, when to include them, default tools/model/effort. Read in step 4.
- `references/agent-file-format.md`: agent file format, how to write descriptions and prompts, a full example. Read in steps 4 and 6.
- `references/agent-contracts.md`: the fixed parts of every generated agent: version marker, sections, boundaries, the report file (location, name, template) and the return format per role. Read in step 6.
- `../../agents/agent-team-builder.md` (plugin root): the helper agent.
- `../improve-agents/SKILL.md`: the skill that upgrades an existing team after a plugin update, audits its token use, and runs a retro on a finished session (`../improve-agents/references/retro.md`). `../../CHANGELOG.md` (plugin root): what changed per plugin version.
- `../streamline-agents/SKILL.md`: the skill that guides the user through role skills, so each agent starts with only the rules of its role.
- `../choose-models/SKILL.md`: the skill that lets the user choose model and effort per agent, with current model facts; its `references/models.json` holds the defaults per role.
- `references/claude-md-block.md`: managed block templates for root and repo CLAUDE.md. Read in step 7.
- `references/orchestrator-skill-template.md`: template for the generated workflow skill. Read in step 8.
