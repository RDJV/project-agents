---
name: streamline-agents
description: >-
  Guides the user step by step through making a project's agents start lighter: the rules agents need move from
  CLAUDE.md into skills per role, and each agent preloads only its own. Use when CLAUDE.md is large, or the user
  wants agents that load less or cost less per start.
---

# Streamline agents

Every agent starts with the whole CLAUDE.md, the rule files without `paths` and what they import, next to its own prompt. In a project with a large CLAUDE.md that is paid once per agent a task starts. This skill guides the user through the conversion that takes it away without the main session losing a rule:

- the rules agents need move, word for word, into one to three **rule skills**, split by role;
- CLAUDE.md imports those skills with `@` lines, so the main session loads the same text as before, and every rule lives in one place;
- each agent sets `omitClaudeMd: true` and preloads only the rule skills of its role with `skills:`.

It works on a team this plugin generated and on a hand-built one. It is a guided conversion with a stop after every step, not an audit: `improve-agents` finds what a team costs, the audit of `generate-project-agents` checks a team against its codebase, and both point here when the instruction load is the problem.

## Rules

- Nothing is written before the user approved that step. There are three approvals: the plan (step 2), the first agent (step 4) and the rest (step 5).
- Text moves word for word. Don't rewrite, shorten or translate a rule while moving it; an improvement is a separate change.
- One agent first. The other agents are converted only after a check showed what the first one sees.
- The text outside the plugin's managed block in CLAUDE.md is the user's. Here it changes because the user asked for exactly that, and only as the approved plan says.
- Changes go through an edits file and `apply_edits.py`, with a dry run shown first. Never read each file and patch it by hand.
- A hand-built team keeps its own conventions: its language, its version scheme and changelog, and the tests that guard its files (`references/existing-team.md` of `generate-project-agents`).
- State what is measured and what is not. The sizes come from the scan; what Claude Code does with `omitClaudeMd` beyond its documentation is checked in step 4, not assumed.

## What is known about the mechanism

| Fact | Source |
|---|---|
| `omitClaudeMd: true` starts an agent without the user, project and local CLAUDE.md files. Needs Claude Code 2.1.271 or newer | Documented |
| A subdirectory's CLAUDE.md and matching rules with `paths` still load when the agent works with files there | Documented |
| `skills:` injects the full text of each listed skill at the agent's start. A skill with `disable-model-invocation: true` can't be preloaded | Documented |
| A preloaded skill with `paths` in its frontmatter may not arrive: the agent started without it, and the skill left the main session's skill list | Observed in one project; the validator warns |
| Agent files in `.claude/agents/` are picked up within seconds. A folder loaded with `--add-dir` is not watched: there a new session is needed | Documented |
| `omitClaudeMd` also drops the rule files without `paths` and the auto-memory index | Observed in one project; step 4 checks it |
| An `@` import of a `SKILL.md` brings its body into the main session, without the frontmatter | Observed in one project |
| `Skill` in `disallowedTools` does not block a `skills:` preload | Observed in one project |

## Scripts and the helper

This skill has no scripts of its own. It uses those of `generate-project-agents`: `${CLAUDE_PLUGIN_ROOT}/skills/generate-project-agents/scripts/` (Python 3.8+, standard library only; `python` on Windows, `python3` elsewhere). If that variable shows up unexpanded, use the folder `generate-project-agents/scripts` next to the folder this SKILL.md was loaded from. Below, `<scripts>` stands for that folder. If Python does not start, follow "When Python is missing" in the `generate-project-agents` skill and stop there.

The reading and sorting of step 2 and the edits files of steps 3 to 5 are work for the plugin's helper, `project-agents:agent-team-builder`: a `streamline` task for the plan and an `edits` task per approved step. Give it the project root, the skill directory of `generate-project-agents`, the report directory or `Report path:`, the `Language:`, the `Repository:` line (`public`, `private` or `unknown`; "Public or not" in the `generate-project-agents` skill), a `Subject:` and `Date:`, the `Team state:` and the path of the scan file. You, the main session, keep everything that involves the user. If the helper can't be started, do the work yourself. A cheaper model for the helper follows "The helper's model" in the `generate-project-agents` skill.

## Step 1: Measure, and decide whether it pays

```bash
python "<scripts>/scan_project.py" . --out auto
python "<scripts>/manifest.py" check .
```

The Claude Code version is `claude_code` in the scan: that of the session you are in. Only when it is `null`, run `claude --version`, and say that this can be another installation than the one the user works in: an editor extension brings its own.

Read from the root entry of the scan:

- `claude.always_loaded`: the characters every agent start loads, the files that make them up, `agents_loading`, and `times_median_agent_prompt` over those agents (`null` when every agent already sets `omitClaudeMd`: the conversion is done: do the short check below and stop);
- `claude.agent_details`: per agent `prompt_chars`, `start_chars` (what it loads besides its own prompt), `omit_claude_md` and `skills`;
- `claude.descriptions`: what every main session pays for descriptions; each rule skill adds one;
- `claude.claude_md_references`: lines in agents, skills and rule files that send the reader to CLAUDE.md. Those with `read_by: agents` (agents, rule files, preloaded skills) come first; `probably_fine` marks a line that only names another folder's file, such as `<repo>/CLAUDE.md`. `to_check` counts what is left for agents, and `by_file` counts every line per file, also those the list of 30 leaves out;
- `claude.guard_tests` with kind `reads`: tests the changed files must keep passing;
- `team_state` from the manifest check: `generated` and `mixed` follow the generator's contract, `unmanaged` and `adopted` the project's own conventions.

Count how many agents a typical task starts, over every skill and reference file that starts agents.

Then tell the user the numbers and give an honest verdict:

| Situation | Say |
|---|---|
| No team (`team_state: none`) | There is nothing to streamline; point to `generate-project-agents` |
| `times_median_agent_prompt` at 2 or below, or a task starts one or two agents | It does not pay: the conversion adds skills to maintain and saves little. Stop here unless the user wants it anyway |
| One rule file without `paths` makes up most of the load and concerns part of the codebase | Give it `paths` first. That is one edit, and it may be enough |
| A section only one agent needs makes up most of the load | Move that section to that agent first |
| Claude Code older than 2.1.271, or the version can't be read | `omitClaudeMd` is not available. Stop, or ask the user to update |
| The team's files load through `--add-dir` | The conversion works, but every check in steps 4 and 5 needs a new session |
| Otherwise | Go on: say what an agent start loads now, and that step 2 will show what each role would load afterwards |

**A team that is already converted.** When every agent sets `omitClaudeMd`, there is nothing to convert, and this run writes nothing. Give the user a short check in place of the steps below:

1. What an agent start loads now, per role: `start_chars` of each agent, grouped by the skills they preload.
2. The lines an agent can follow back to the root CLAUDE.md: read the `to_check` ones and name those that really send it there. A line about a repository's own CLAUDE.md is right as it is.
3. Offer one load test: the check of step 4 on one agent, the cheapest read-only one. It costs one start of that agent, so ask first. It is the only proof that the agents still get their rules, and worth it after an update of Claude Code. When the user declines, say that this run did not test it.

Report what you found and stop. A leftover line is fixed only when the user asks for it.

## Step 2: Sort the rules and agree on a plan

Delegate `streamline` to the helper. It reads CLAUDE.md, the rule files without `paths` and every agent, and returns a plan. Nothing is written but the helper's report.

**Sort every section** of CLAUDE.md and of each unscoped rule file into one of these:

| Who needs it | Where it goes |
|---|---|
| Every agent: scope and ownership, operating rules, traps of this environment, how to use connected tools | The base rule skill |
| Agents that change code: code quality, rules for touched code, test conventions | A code rule skill |
| Agents that commit or open merge requests: branches, commit messages, review rules | A git rule skill |
| One agent only | That agent's own prompt, not a skill |
| Part of the codebase | A rule file with `paths`; it loads when an agent reads a matching file, also with `omitClaudeMd`. Never give a rule skill `paths`: see the table of facts |
| The main session only: how to delegate, the routing table, the workflow, how to talk to the user, the plugin's managed block | It stays in CLAUDE.md |

**Keep the number of skills small.** One skill when every agent needs the same rules or the team has four agents or fewer; at most three. Each rule skill puts a description into every main session, because a skill that is preloaded must stay model-invocable: no `disable-model-invocation`. Keep that description to one line that keeps Claude from starting it: "Rules for this project's agents, preloaded when they start. Not for the main session." Name the skills `<project-slug>-rules-base`, `-rules-code` and `-rules-git`, or by the project's own naming.

**Give each agent its skills by role.** Agents that write code and commit get all of them; reviewers the base and code skills; testers, explorers, planners and checkers the base skill, plus what their work shows they need. An agent that needs nothing from CLAUDE.md at all still gets the base skill.

**Find what would undo the saving.** Every line in `claude.claude_md_references` with `read_by: agents` can send an agent to CLAUDE.md; an agent that follows one reads the whole file. Each that means the root file gets a new target in the plan: the rule skill's section, or a rule with `paths`. In a generated agent the fixed first step is such a line; step 4 replaces it with the role-skills variant.

**Rules with `paths` that an agent may not trigger.** A rule file with `paths` loads only when the agent reads a matching file. An agent that works from a plan, a diff or a brief may never open one. For each such agent the plan names the scoped rule files its work depends on, and step 4 adds a line to its prompt to read them; the workflow names any further one in the brief.

**Memory.** With `omitClaudeMd` an agent no longer gets the auto-memory index either (observed). What an agent needs from memory, the main session passes in the delegation. The plan adds two lines for the main session to CLAUDE.md, in the language of that file: a rule every agent needs goes into a rule skill, not into CLAUDE.md; and what an agent needs from memory goes into its brief.

**The plan the user sees:**

1. A table of sections: the section, its size in characters, where it goes.
2. A table of agents: the agent, the skills it preloads, what it loads at start now and after (`start_chars` now; after: the sum of its skills), and its version step.
3. The size of CLAUDE.md now and after, and that the main session's load stays the same: the imports bring the text back.
4. The cost: one description per rule skill in every main session, in characters.
5. The references that get a new target.
6. Which agent is converted first: the cheapest read-only one, so a wrong step costs little.
7. Open decisions, each as a question with its options and a recommendation.

Sizes are counts, not impressions; where a text is not written yet, write `estimate:` and its basis. Ask for approval of the plan with `AskUserQuestion` when available. The user can move a section, drop a skill or leave an agent out.

## Step 3: Write the rule skills and the imports

Delegate `edits` for this step only, with `Edits path:` in the temp folder that `scan_project.py . --commands` prints. Findings are numbered `S1` … `Sn`, one per rule skill and one for CLAUDE.md, with `requires` between them:

- each rule skill is created with its frontmatter and the moved sections, word for word, in the language they were written in. The text is an instruction file in a skill's folder: it does not follow the language of the agents;
- in CLAUDE.md each moved section is replaced by an import line, `@.claude/skills/<name>/SKILL.md`, written relative to the CLAUDE.md that holds it and with forward slashes. Sections that went to one agent or to a rule with `paths` move in the same step;
- the two maintenance lines for the main session are added.

Show the dry run, then apply:

```bash
python "<scripts>/apply_edits.py" . <edits file> --dry-run
python "<scripts>/apply_edits.py" . <edits file>
```

**Check before going on.** Scan again. `always_loaded.chars` must be about what it was in step 1 (the skills' frontmatter is the difference), and the rule skills must appear under `always_loaded.files` with `imported_by`. If the number dropped, an import does not resolve: fix it before any agent changes. Up to here no agent behaves differently: each still loads CLAUDE.md, now with its imports. This is a good point to commit.

## Step 4: Convert one agent and check what it sees

Convert the agent the plan named. One `edits` task, one finding:

- frontmatter: `omitClaudeMd: true`, and `skills:` with its rule skills;
- a generated agent (it carries the plugin's marker): the fixed first step becomes the role-skills variant from `references/agent-contracts.md`, with the skill names filled in;
- a hand-built agent: every line that tells it to read CLAUDE.md gets the target the plan gave it;
- the version step. Generated: `manifest.py bump . <file> minor` after applying. Hand-built: the project's own version line and changelog entry as `follow_up`.

Apply it, then **check with one delegation to that agent**. Tell the user it costs one short run. Give the agent this task, with the three sentences filled in from the files:

> Don't read any file and don't use any tool. Answer from what is in your context now. 1. List the headings of the project rules you can see. 2. Can you see this sentence: "<a sentence from a rule skill it preloads>"? 3. And this one: "<a sentence that stayed in CLAUDE.md>"? 4. And this one: "<a sentence from a rule file without `paths`, if the project has one>"? Answer each with yes or no and nothing else.

| Answer | Meaning | What to do |
|---|---|---|
| 2 yes, 3 no | The conversion works for this agent | Go on to step 5 |
| 2 no | The preload failed | Check the skill's name and that it does not set `disable-model-invocation`; in a session that loaded the folder with `--add-dir`, start a new session and ask again |
| 3 yes | The agent still loads CLAUDE.md | `omitClaudeMd` is not in effect: check the Claude Code version and the field's spelling. Don't convert the others; offer to take this agent back |
| 4 yes | Unscoped rule files still load here | Not a failure, and different from what was observed elsewhere. Say so: the saving is smaller than planned by the size of those files, or they get `paths` |

Report the result to the user as it came back, and ask whether to convert the rest.

## Step 5: Convert the other agents

One `edits` task with one finding per agent, so the user can still leave one out. The same changes as in step 4, each with its version step. Then:

```bash
python "<scripts>/apply_edits.py" . <edits file> --dry-run
python "<scripts>/apply_edits.py" . <edits file> --ids S4,S5,S6
python "<scripts>/validate_agents.py" .claude/agents --claude-md CLAUDE.md
```

The validator accepts `skills:` without a warning when the agent sets `omitClaudeMd`, and warns when a preloaded skill is missing or can't be preloaded, or when an agent omits CLAUDE.md and preloads nothing.

For a team with a manifest, store the choice so a later refresh or upgrade keeps it, bump, and record:

```bash
python "<scripts>/manifest.py" decide . override <agent> omitClaudeMd=true "skills=<skill>, <skill>"
python "<scripts>/manifest.py" bump . .claude/agents/<agent>.md minor
python "<scripts>/manifest.py" record . .claude/agents/<each changed agent>.md ".claude/skills/<each rule skill>/SKILL.md" CLAUDE.md
```

A hand-built team has no manifest: there the agent files and the project's changelog are the record. Run the project's guarding tests if the user wants that; say so if you did not.

## Step 6: Report, and say how to keep it working

Scan once more and give the numbers next to those of step 1: per role what an agent start loads now (`start_chars`), the size of CLAUDE.md, and the descriptions total. Then:

- how the rules are kept from now on: a rule every agent needs goes into a rule skill; a rule for one role into that role's skill; CLAUDE.md keeps what only the main session needs;
- a new agent gets `omitClaudeMd: true` and its rule skills from the start;
- how to undo it: remove the two frontmatter fields (and restore the first step of a generated agent). The rule skills and the imports can stay; they change nothing for an agent that loads CLAUDE.md;
- suggest committing, and starting a new session before the next task;
- to see the effect in tokens: run one comparable task before and after, then `python "<scripts>/usage_report.py" . --session <id>` for each of the two sessions. `Start size` per agent is what one start loads, measured; `/usage` gives the subagent share of the whole.

Offer once, in one line, to draft feedback for the plugin's maintainer when a step did not go by the book, most of all when step 4 showed something this skill's table of facts does not say. A run that settled an open check of the plugin, pass or fail, is a reason too: `python "<scripts>/../../feedback/scripts/feedback.py" checks --run streamline --root .` names the ones it can answer, often none, and sends nothing. On yes, ask the user to type `/project-agents:feedback` in this session (the skill starts only when typed); don't offer when `settings.feedback` is `never`. On no, store that as "Storing a no" in the `generate-project-agents` skill says.
