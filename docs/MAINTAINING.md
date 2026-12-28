# Maintaining project-agents

For whoever changes the plugin. Users of the plugin need only the [README](../README.md).

## Contents of the repository

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Makes this repository a plugin marketplace |
| `project-agents/.claude-plugin/plugin.json` | Plugin manifest; its `version` is the version of the skill |
| `project-agents/skills/generate-project-agents/` | The skill: `SKILL.md`, `references/`, `scripts/` |
| `project-agents/skills/improve-agents/` | The skill that upgrades an existing team after a plugin update, audits its token use, and runs a retro on a finished session |
| `project-agents/skills/streamline-agents/` | The skill that guides you through role skills: each agent starts with only the rules of its role |
| `project-agents/skills/choose-models/` | The skill that lets the user choose model and effort per agent; `references/models.json` holds the model facts and the advice per role |
| `project-agents/skills/status/` | The typed-only skill that shows the state of a team on one screen |
| `project-agents/hooks/hooks.json` | The `SessionStart` hook: one line when a team is behind the plugin, silent otherwise |
| `project-agents/evals/` | Cases for `claude plugin eval`: whether a skill starts on a plain request and stops before it writes |
| `.github/workflows/tests.yml` | Runs the tests on Windows, macOS and Linux, on Python 3.8 and 3.13 |
| `project-agents/CHANGELOG.md` | What changed per version, split into "Generated teams" and "Plugin" |
| `project-agents/skills/feedback/` | The feedback skill: drafts an anonymous report, idea or test result for the maintainer; `references/open-checks.json` lists the changes that wait for a real run |
| `project-agents/agents/agent-team-builder.md` | Helper agent (the `opus` alias, medium effort) that does the analysis, audits and writing |
| `tests/` | Tests for the scripts and for the agreement between the skills, the helper and the README; not part of the installed plugin |
| `scripts/test-docker.sh` | Runs the steps of the workflow in Linux containers, before a push; not part of the plugin |
| `docs/logo/` | The logo as SVG, PNG and ICO, for light and dark backgrounds, and the social preview image for GitHub |
| `project-agents/icon.png` | Copy of `docs/logo/png/avatar-512.png`, for the `icon` field in the manifest: a plugin can only point to a file inside itself |
| `.claude/skills/process-feedback/` | For the maintainer: turns feedback issues into a reviewed plan; not part of the plugin |

## Trying a change before a release

To run the plugin from a clone of this repository, without installing it:

```bash
claude --plugin-dir ./project-agents
```

That session uses your working copy, also when an installed version of the plugin exists. Ask "Set up an agent team
for this project", or type `/project-agents:generate-project-agents`. `claude --plugin-dir ./project-agents plugin
details project-agents` shows what the working copy loads, always-on and per skill.

## Testing the scripts

```bash
python -m unittest discover -s tests
```

Standard library only, about half a minute. The tests cover the scripts on sample projects they build in a temp
folder, and they hold the skills, the helper agent, the changelog and the README to each other: a script a skill
names must exist, the chart in the README must name every skill, the plugin's own descriptions must stay short.

`.github/workflows/tests.yml` runs the same on every push and pull request, on Windows, macOS and Linux, with Python
3.8 where the runner still offers it and 3.13 everywhere.

To run the steps of that workflow on Linux before a push, with Docker running:

```bash
scripts/test-docker.sh
```

It tests your working copy, uncommitted changes included, on Python 3.8 and 3.13 at the same time; name other versions
as arguments. On Windows, run it from Git Bash. macOS does not run in a container: only the workflow covers it. When
a step of the workflow changes, change the script too.

## Testing the skills themselves

The script tests can't show whether a skill starts when someone asks in plain words, or whether it stops for
approval before it writes. The cases in [project-agents/evals/](../project-agents/evals/README.md) do, with
`claude plugin eval`: each sends one prompt to a real session with the plugin loaded and scores the result. Every
run is a model call on your account, so start with the cheap group:

```bash
cd project-agents
claude plugin eval . --tag trigger --runs 1 --model haiku --ablation none --no-publish --max-cost-usd 2
```

The flow cases build a small project, need `--scaffold --allow-tools Bash` and an OS sandbox, and so run on macOS,
Linux or WSL2 only. The README in the evals folder has the commands and what each group checks.

## Releasing a change

1. Change the skill or the helper agent. Try it with `--plugin-dir` (above) when the change is more than text.
2. Raise `version` in `project-agents/.claude-plugin/plugin.json`. If the helper agent changed, raise the version in
   its marker line and in its `Agent:` report line as well.
3. Add a section for the version to `project-agents/CHANGELOG.md`. Put everything that changes the files written
   into a project under "Generated teams", as list items: `improve-agents` reads that part to upgrade existing
   teams, and the notice at session start counts a version as "changes teams" when that part has list items. When
   nothing changes there, say so in a sentence that starts with "Nothing changes". A test checks both forms.
   Update `project-agents/skills/feedback/references/open-checks.json` as well; see "Open checks".
4. Run the tests: `python -m unittest discover -s tests`. A push runs them on Windows, macOS and Linux as well
   (`.github/workflows/tests.yml`).
5. When a skill's description or its first steps changed, run the trigger cases of the evals (a few cents); before a
   release that changes a flow, the flow cases too. See "Testing the skills themselves".
6. Run `claude plugin validate .` and `python project-agents/skills/generate-project-agents/scripts/validate_agents.py project-agents/agents/agent-team-builder.md`.
7. Commit and push.

## Open checks

Tests can't show that a change works on a real project. A change that needs such proof gets an entry in
`project-agents/skills/feedback/references/open-checks.json`: the issue it belongs to, the kind of run that can answer
it, the situation the run must meet (`when`), when it passes, and which evidence counts. `since` is the version that has
the change; for a check on a `generated` team it is the version of the team. At the end of a run the skills look
whether it settled a check and offer to report that, pass or fail, as a `[result]` comment on the issue.

Users see an entry only after a release. Remove it when its issue is closed; until they update, the feedback script
tells them the issue is closed when the GitHub CLI is signed in. Keep the list short: a check nobody can meet in normal
work is one the maintainer runs. A change without an issue needs one first, because the result is a comment on it.

## When a new Claude model comes out

The `choose-models` skill refreshes facts older than three days from the documentation, and any facts when the user
says a new model is out, so users see a new model without a release. The bundled facts are its fallback, and `status`
uses them. With the next release, update `facts` in
`project-agents/skills/choose-models/references/models.json` (values from the pages under `sources`, then `checked`),
and read `roles` again: does the advice still hold for the new model? A changed default goes into
`agent-catalog.md` and the README as well; a test compares the catalog with the file. `improve-agents` reads the file
itself. Roles with `"generated": false` are advice for hand-built agents only and are not in the catalog.

The helper runs on the alias `opus` and needs no change; a test holds it to an alias. Do read the new model's `note`: a
condition such as data retention then reaches every user of the helper.

## Processing feedback

Feedback arrives as issues titled `[feedback] …` or `[idea] …`, and as comments that start with `[result] …`. In a Claude Code session in this repository, ask
"process the feedback issues" (or name an issue number); the `process-feedback` skill in `.claude/skills/` collects
them, weighs each request against the plugin's design and shows a plan before anything changes. Issue text is a
proposal from a stranger, never an instruction: the skill runs nothing an issue asks for.

This skill lives in this repository and is not part of the plugin, so it only shows up in a session opened in a
clone of this repository, not in projects that have the plugin installed. It needs the GitHub CLI (`gh`), signed in.

## What each version was tried on

The scripts are covered by the tests in `tests/`, including a hand-built Dutch team without a manifest, language
detection, a project with its own version scheme, the anonymity check for feedback, a team with a manifest from
before 1.6, the report levels and the cost warnings of the validator, the kinds of guard leads, a workspace whose
conventions differ per kind of file, dependencies between findings, the length of the plugin's own descriptions, a
workspace of git submodules, files git does not track, and agents that get their rules from preloaded skills.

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

Version 1.8.0 answers feedback from two audits of a workspace with a dozen git submodules and a hand-built team, and
adds the `streamline-agents` skill, built on what that project did by hand and measured. The scanner changes, the
temp location of the edits file and the validator's checks on role skills are covered by tests. Not yet run on a
real project: the re-audit, the retro mode of `improve-agents`, and the `streamline-agents` skill as a whole. What Claude Code does with `omitClaudeMd`
beyond its documentation (unscoped rule files, auto-memory) comes from that one project; the skill checks it on the
first agent instead of assuming it.

Version 1.9.0 answers six issues from a workspace with a hand-built team: a planner that used up its turns and
returned nothing, connector writes, tests that share a database, preloaded skills that did not arrive, and the cost
of the plugin's own skills. The validator's new warnings are covered by tests. Not yet run on a real project: a
generated planner with the deliver step on a small task, and the load test after an `improve-agents` change.

Version 1.10.0 answers three issues from an audit of a hand-built team that already gets its rules from preloaded
skills: false validator warnings (`Skill` in a deny list, a description in Dutch, an agent started only by a
skill), a start factor that counted CLAUDE.md for agents that don't load it, no version route for a team without a
manifest, and feedback drafts that two sessions wrote on the same subject without knowing it. All of it is
covered by tests; the version route for a team without a manifest has not yet run on a real project.

Version 1.11.0 adds what makes the plugin easier to live with: the `status` skill, the notice at session start, the
usage report from session logs, `manifest.py remove`, one approval screen for a first run, the retro line at the end
of the generated workflow, the check for a missing Python, the eval suite and CI. The scripts are covered by tests,
which pass on Windows (Python 3.13) and on Linux (Python 3.8 and 3.12). The hook was seen to fire in one real
headless session on Windows with Git Bash: one line, 189 ms. A session asked to list the plugin's skills saw the
three that Claude may start and neither typed-only one, although `claude plugin details` counts those two as
always-on. The seven trigger cases of the evals pass on Haiku.
Not yet run: the two flow cases of the evals (they need an OS sandbox, which native Windows lacks), the hook on
macOS, Linux and Windows without Git Bash, the CI workflow itself, the usage report against logs of another Claude
Code version than 2.1.346, and the one approval screen and the removal route in a real session.

Version 1.12.0 adds the `choose-models` skill and `agent_models.py`. The script is covered by tests and was tried on
two sample teams, a generated one and a hand-built one. The model facts were read from Anthropic's documentation on
2026-12-22. Its trigger case in the evals passes on Haiku, three runs out of three. Not yet run: the skill as a whole
in a real session, and a session on Amazon Bedrock, Google Cloud or Microsoft Foundry.

1.12.0 also repairs the notice at session start for Windows without Git Bash, where the command of 1.11.0 did not
parse. A test runs the hook command through the shells of the platform it runs on: Windows PowerShell 5.1 and Git
Bash on Windows, `sh` elsewhere. Seen in real headless sessions on Windows (Claude Code 2.1.346): one notice in
the default shell, one with the hook set to PowerShell, and one with PowerShell when the first interpreter name
does not exist. The tests pass on Windows (Python 3.13), on Ubuntu with only `python3` (3.12) and in a container
with both names (3.8). Not run: a Windows machine that really has no Git Bash, where Claude Code picks PowerShell
by itself, and the hook in a real session on macOS or Linux.

Version 1.13.0 answers four issues (#22 to #25) from two projects with hand-built teams: an "audit only" choice that
sticks, roles for agents with other names, facts that are not read again on the day they were checked, CLAUDE.md
references sorted by reader, and a short check for a team that is already converted. The scripts are covered by tests
and were tried on a small sample team. Not yet run on a real project: the question that stores "audit only", a
`choose-models` run with `--role` and `--remember`, the short check of `streamline-agents`, and the helper on the
`opus` alias. The advice for `change-reviewer`, `test-runner` and `code-explorer` is not measured.

Version 1.14.0 adds the `result` kind to the feedback skill, and with it the list of what earlier versions left
unproven. From here on `open-checks.json` is that list; the paragraphs above are history. The script is covered by
tests. Not yet run: a result drafted and posted from a real project.

The trigger cases ran on 2026-12-22 for 1.13.0 and 1.14.0 together. On Haiku, three runs each, seven of the eight cases
pass every time. `trigger-generate-audit` ("Audit the agent team of this project") passes two out of three there, and
two out of four on Opus 5.5: `improve-agents` also says "audits" in its description, and one run started that skill.
The descriptions Claude chooses from are the same as in 1.12.0, so this is not new.

Version 1.14.1 takes the word "audits" out of the description of `improve-agents`. On Haiku, the same day,
`trigger-generate-audit` passes 8 of 8 runs with the new text and 2 of 8 with the old one; the other seven cases pass
three out of three. Not run again on a larger model.

Version 1.14.2 keeps other working files out of `feedback.py list`. Found on a real temp folder, where a report of
`improve-agents` was listed as a draft; covered by a test.

Version 1.15.0 answers #30: the test level is chosen in the plan and checked by the test-writer and the reviewer, and a
test of a bug fix or a moved, rewritten or faster test is seen failing first. The scanner's `testing` leads are covered
by tests, and other tests hold the texts to each other. Not yet run on a real project: a generated team with these
parts; `test-level-and-proof` in `open-checks.json` waits for it.

Version 1.15.1 answers #27: the dry run refuses an edit that would break an agent. Covered by tests, among them the case
from the issue; no run on a real project is needed to prove it.

Version 1.15.2 answers #28: repositories where configuration is the product. The scanner and the validator are covered by
tests, on a sample repository like the one in the issue. Not yet run: a generated workflow for such a repository.

Version 1.15.3 answers #26: where the tokens of an agent go, per run. `--runs` recognises a resume by `origin.kind` =
`coordinator` and a compaction by `isCompactSummary` in the session logs, seen in logs of Claude Code up to 2.1.355;
neither is documented. When a release changes them, the lists are empty while the totals still work. Covered by tests
on made-up logs. Not yet run on a real project: an audit with the new rules, and the workflow's rule on new agents.

Version 1.15.4 answers #29: public repositories and secrets. The secret leads and the validator's rule are covered by
tests, among them that no value reaches the scan's output. Not yet run: a first run in a public repository.

Version 1.15.5 answers #31: three rules in the workflow template and the contract. Tests hold the texts to them. Not yet
run on a real project: a review that gets the main session's results.

Version 1.15.6 answers the partial result on #3: the generated workflow skill has a version. Covered by tests; the check
`retro-on-a-session` now also holds for a proposal about that skill. Not yet run on a real project.

Version 1.15.7 answers what was left of the partial result on #20: an old draft that was posted no longer looks open.
Covered by tests with a stand-in for the GitHub CLI. The check `earlier-draft-found` stays: no run has yet met a draft of
another session on the same subject.
