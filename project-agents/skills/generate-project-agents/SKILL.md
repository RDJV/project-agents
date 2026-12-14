---
name: generate-project-agents
description: Analyzes a repository, folder or multi-repo workspace and sets up a tailored team of Claude Code subagents in .claude/agents/ (planner, reviewer, test writer, security/dependency checker and whatever else the codebase calls for), each with its own tools and model, then updates CLAUDE.md so Claude knows when to delegate to them, and generates a project-specific orchestrator skill that runs the plan phase and coordinates the agents. Use this whenever the user wants to create, generate, set up, refresh or tune subagents or an "agent team" for a project, asks which agents a repo should have, wants CLAUDE.md to know about its agents, or wants an automatic plan-then-implement workflow with agents, even if they don't say "subagent".
---

# Generate project agents

Set up a small, well-scoped team of Claude Code subagents for the project in the current working directory, wire them into CLAUDE.md so they get used without anyone typing a slash command, and generate an orchestrator skill that drives the plan phase and hands work to the right agent.

The output lives in the project and is meant to be committed, so the whole team benefits. Everything this skill writes is in English.

## Why it works this way

- **Agents are picked by evidence, not by habit.** A repo with no tests does not need a test-writer that assumes JUnit; a repo with three package managers needs a dependency checker more than most. Every proposed agent should point to something the scan found.
- **Cheap models for narrow, read-only work; strong models for reasoning.** Review and exploration run often, so they get a fast model. Planning decides what everything else does, so it gets the most capable model. See `references/agent-catalog.md` for defaults.
- **Nothing is overwritten without consent, and decisions stick.** People hand-tune agents and CLAUDE.md. Show a proposal and a diff, write only after the user approves, and record what they rejected or changed so the next run doesn't ask again.
- **Short answer to the session, full report on disk.** Each agent returns a few fixed lines to the main session and writes its detailed findings to `docs/agents/<agent>/v<version>-<subject>-<date>.md`. The main context stays small, and the reasoning stays available to people.
- **The fixed parts are fixed.** Every generated agent has the same sections, boundaries and return lines, and a version it states in each report. The workflow reads those report lines, so they are copied from `references/agent-contracts.md`, not rewritten per run, and the validator rejects an agent that deviates.
- **The orchestrator is a skill in the main session, not an agent.** The plan has to be shown to the user and approved before implementation starts, and only the main session can talk to the user. So the orchestrator skill runs in the main conversation and delegates to the agents.

## Scripts

The scripts are in `${CLAUDE_SKILL_DIR}/scripts/` (Python 3.8+, standard library only). If that variable shows up unexpanded, use the folder this SKILL.md was loaded from. Use `python` on Windows and `python3` elsewhere.

| Script | Purpose |
|---|---|
| `scan_project.py` | Detect mode, stacks, commands and existing Claude files |
| `manifest.py` | Track generated files and the user's decisions between runs |
| `claude_md_block.py` | Insert, replace or check the managed block in a CLAUDE.md |
| `validate_agents.py` | Validate the agent files and the generated workflow skill |

## The helper agent

This plugin ships a helper, `project-agents:agent-team-builder` (`agents/agent-team-builder.md` in the plugin), pinned to `claude-opus-5-5` at medium effort. It does the analysis and the writing, so the quality of the generated team doesn't depend on which model the session happens to run, and the reading stays out of the main context. You, the main session, keep everything that involves the user: questions, the proposal, approval, recording decisions.

The helper is available whenever the plugin is enabled; there is nothing to install. Delegate to it by its scoped name, `project-agents:agent-team-builder`. If it can't be started (the skill is used without the plugin, or outside Claude Code), do all the work yourself; everything below still applies.

Delegations name the task, the project root, the skill directory, the report directory, and a `Subject:` (project or repo name plus task) and `Date:` for the helper's own report:

| Task | When | Helper returns |
|---|---|---|
| `analyze` | Step 1, one delegation per repo or sub-project (in parallel in a workspace); pass that project's scan entry | A fact sheet: stack, layout, conventions, confirmed and unverified commands, specialists that pass the two-signal rule |
| `build` | Steps 5 to 8, after approval; pass the approved proposal and the user's changes | The files written, each with its version, and the validation output |
| `audit` | A later run, in place of `analyze` | Per agent: keep, update (with the bump level) or retire, with evidence |

Read the helper's `Status:` line first. On `blocked` or `needs decision`, resolve the open point (ask the user if it is theirs to decide) and delegate again; don't fill the gap yourself. The helper is not part of the project's team: leave it out of the proposal table, the CLAUDE.md block, the workflow skill and the team size.

## Workflow

Copy this checklist into your task list and work through it in order.

1. Scan the project and read earlier decisions
2. Decide the mode, and in a workspace where the team lives
3. Build the proposal
4. Show the proposal and diff, get approval, record decisions
5. Write agents
6. Update CLAUDE.md (managed blocks)
7. Generate the orchestrator skill
8. Validate and record the manifest
9. Report back

### 1. Scan and read earlier decisions

```bash
python "${CLAUDE_SKILL_DIR}/scripts/scan_project.py" .
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" check .
```

Read the scan from the command output; don't save it in the project. (If the output is too large to read comfortably, use `--out` with a path in the system temp directory.)

The scan reports the mode (`single`, `monorepo` or `workspace`) and, per project:

- `name`, `slug`: the name the project gives itself in its manifest (workspace root: the `.code-workspace` file name), falling back to the folder name. Use `slug` of the root entry as `<project-slug>`.
- `languages`, `modules`, `manifests`, `signals` (framework, test, lint, migrations, data, api, security, errors), `package_manager` (JavaScript only) and `python_tool`.
- `ci_commands`: the commands the CI files run. `package_scripts`: the scripts in package.json. `commands_guess`: a guess from the tooling.
- `ci`, `containers`, `api_specs`, `migration_dirs`, `docs`, `readme`, `issue_tracker_hints` (lines from README/CLAUDE.md that mention a tracker).
- `claude`: existing `CLAUDE.md`, `AGENTS.md`, agents, skills, managed block, manifest.

**Which command to trust.** A command in `ci_commands` or `package_scripts` is confirmed: the project itself runs it. A command that appears only in `commands_guess` is a guess; when you use one, mark it `(unverified)`. Don't run builds or test suites to confirm commands; that can be slow, need services, or have side effects. Prefer the CI form when the two differ (CI runs `./mvnw verify`, the guess says `./mvnw test`: use the CI one for the full check and mention the quicker one as such).

Signals come from dependency manifests, so treat them as leads: a detected tool is not yet a reason for an agent (see the catalog's rule for specialists).

The scanner can't see conventions (layering, naming, error handling, test style), and the agents' prompts need them. Delegate an `analyze` task per project to the helper, which reads the README, the existing CLAUDE.md, the CI config and one or two representative source and test files. Without the helper, read those yourself. Keep it quick; the goal is accurate agent prompts, not an audit.

The manifest check tells you what a previous run generated and what the user decided: files they edited or deleted, agents they rejected, and settings they overrode. Section "Re-running" explains how to honor each.

### 2. Decide the mode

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

To spare the user a second interruption, you may ask the location question together with the approval in step 4, as long as nothing is written before both are answered.

### 3. Build the proposal

Read `references/agent-catalog.md`. It lists the roles, when each earns its place, and the default tools, model and effort.

Always include the **planner**. Include the other core roles only when the scan supports them, and specialists only when they pass the catalog's two-signal rule.

Keep the team small; the catalog's "Sizing the team" gives the limits. Each extra agent adds a description that competes for Claude's attention when it decides whom to delegate to, so a small team with sharp descriptions delegates more reliably than a large one.

Apply the earlier decisions from the manifest: leave out agents listed under `rejected`, and use the values under `overrides` instead of the catalog defaults.

For each agent decide:

- `name`: lowercase-with-hyphens, unique, no `:`. Specialists are named by role (`migration-specialist`); in workspace mode, prefix the repo when the role is tied to one repo (`shop-api-migration-specialist`).
- `description`: the delegation trigger, written as "Use proactively when …" plus concrete situations. This is what makes automatic delegation work. See `references/agent-file-format.md`.
- `tools`: the smallest set that lets it do its job. Report-only roles get no `Edit`; they get `Write` for their report file only (see the catalog).
- `model` and `effort`: from the catalog unless the user or the manifest says otherwise.
- The project-specific parts of the prompt: the role statement, the Context section and the working steps. The rest (sections, first step, self-check, boundaries, report format, version marker) is fixed by `references/agent-contracts.md`.

### 4. Show the proposal, get approval, record decisions

Present a compact table (name, purpose, model, tools, the evidence it was chosen on), then a short list of roles you considered and left out with the reason, then what will be written where. Include the report directory: agents will write their reports to `docs/agents/<agent>/` (in a workspace: relative to where sessions start). Ask whether that location suits and whether reports should be committed or ignored by git; if the user picks another place, store it with `manifest.py setting . report_dir=<path>`, and if they want them ignored, add the directory to `.gitignore` after approval. For existing agent files show a unified diff. For CLAUDE.md, `claude_md_block.py diff <file> <block-file-or->` prints exactly what would change without writing anything.

Ask for approval with `AskUserQuestion` when available. The user can approve all, drop agents, change a model, or rename. Don't write anything before this is answered.

Record what the user changed, so the next run starts from their choices. Record a rejection even when the role wasn't in your proposal (the user is telling you not to bring it up later). An override must land in three places that have to agree: the agent file, the model column of the CLAUDE.md block, and the Team table of the workflow skill; the validator fails when they differ.

```bash
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" decide . reject docs-writer "docs live in Confluence"
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" decide . override code-reviewer model=sonnet
```

### 5. Write agents

Steps 5 to 8 are one `build` delegation to the helper; without it, do them yourself.

Write one file per agent to `.claude/agents/<name>.md`: the format from `references/agent-file-format.md`, the fixed blocks and the report format from `references/agent-contracts.md`. Fill the report path in each agent with the report directory from `manifest.py setting .` and give each agent its `### Report file` subsection. New agents start at version 1.0.0. An existing generated agent that changes is bumped with `manifest.py bump . <file> patch|minor|major` (the contracts file says which level). Claude Code picks up agent files within a few seconds; no restart needed.

### 6. Update CLAUDE.md

Compose the block from `references/claude-md-block.md` and apply it with the script, which replaces only the text between the markers (or appends the block, or creates the file) and keeps the file's line endings. Pass the block on stdin or from a temp file:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/claude_md_block.py" apply CLAUDE.md <block-file-or->
```

Everything outside the markers belongs to the user. If the script reports more than one block or unbalanced markers, stop and ask the user which to keep. When creating a new CLAUDE.md, write a 3 to 6 line project summary first, then apply the block.

### 7. Generate the orchestrator skill

Create `.claude/skills/<project-slug>-workflow/SKILL.md` from `references/orchestrator-skill-template.md`. Fill in the real agent names, the repo map (workspace mode), the build/test commands and the issue tracker (see `issue_tracker_hints`; leave the tracker wording generic when there is none). Give every specialist and implementer a place in a phase, using the template's "Specialist hooks"; an agent that is only listed in the Team table never gets used. Keep it model-invocable (don't set `disable-model-invocation`), so it starts automatically when someone asks to plan or implement a ticket, feature or bug fix.

### 8. Validate and record

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_agents.py" .claude/agents --skill .claude/skills/<project-slug>-workflow/SKILL.md --claude-md CLAUDE.md
python "${CLAUDE_SKILL_DIR}/scripts/claude_md_block.py" check CLAUDE.md <each repo CLAUDE.md you touched>
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" record . ".claude/agents/*.md" .claude/skills/<project-slug>-workflow/SKILL.md
```

The validator checks frontmatter (including values that a strict YAML parser would reject, such as an unquoted description containing `: `), names, models, tools, leftover `{{placeholders}}`, the contract (version marker, the four sections, first step, self-check, report-file step and path, boundaries, the role's return lines), that the workflow skill and the CLAUDE.md table name existing agents with the right model, that every agent is used in a phase, and that the agents match the user's recorded decisions. Fix every error and re-run until it passes; warnings are judgment calls.

Record the agent files and the workflow skill you wrote in this run. `record` stores each agent's version and refuses an agent whose content changed while its version didn't; bump it and record again. CLAUDE.md is deliberately not recorded: it is the user's file, and the markers already identify the part this skill owns. In option C, run the three commands inside each repo.

### 9. Report back

Give a short summary: the agents with their versions and models, which files changed (for a refresh: old → new version per agent), where the team lives and what that means for how sessions must be started (workspace mode), and how the flow now works ("ask Claude to plan ABC-123 and the workflow skill starts the planner"). Suggest committing `.claude/` and the CLAUDE.md changes. Mention that `/agents` in Claude Code shows the team, and that running this skill again refreshes it.

## Re-running

Treat a later run as a refresh: scan again, compare with the manifest and the existing agents, and propose only the differences. Honor the manifest check:

| Report key | Meaning | What to do |
|---|---|---|
| `unchanged` | Generated, not touched since | Update freely when the scan shows something changed (for example a new test command), and bump the version |
| `settings.report_dir` | Where agents write their reports | Keep using it; never move or delete existing reports |
| `agent_versions` | Current version per generated agent | Show old → new in the proposal for every agent you change |
| `generated_with_skill` vs `skill_version` | The team was generated by an older version of this skill | Check every agent against the current contracts; agents that predate them (no version marker, missing sections) are rebuilt to the contract as a `major` bump, after approval |
| `edited_by_user` | Generated, then hand-edited | Show a diff and ask per file: keep theirs, overwrite, or merge |
| `deleted_by_user` | Generated, then removed | Don't recreate it. Ask once whether it should stay gone; if so, `decide . reject <name>` and `forget` the file |
| `user_owned` | Not created by this skill | Leave alone. Include it in the routing table if relevant |
| `decisions.rejected` | The user said no earlier | Don't propose it again unless the codebase changed in a way that makes it clearly relevant; then mention it once |
| `decisions.overrides` | The user changed a setting | Keep using their value |

When an agent is retired, delete its file only with the user's approval, then `manifest.py forget . <path>`.

## Reference files

- `references/agent-catalog.md`: roles, when to include them, default tools/model/effort. Read in step 3.
- `references/agent-file-format.md`: agent file format, how to write descriptions and prompts, a full example. Read in steps 3 and 5.
- `references/agent-contracts.md`: the fixed parts of every agent: version marker, sections, boundaries, the report file (location, name, template) and the return format per role. Read in step 5.
- `../../agents/agent-team-builder.md` (plugin root): the helper agent.
- `references/claude-md-block.md`: managed block templates for root and repo CLAUDE.md. Read in step 6.
- `references/orchestrator-skill-template.md`: template for the generated workflow skill. Read in step 7.
