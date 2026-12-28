# Retro

A retro turns one finished session into a few versioned changes to the team. The token audit of this skill compares
the team with the plugin and with its own files; the audit of `generate-project-agents` compares it with the
codebase. A retro compares it with **how a session went**: what the user had to correct, what an agent found too
late, what came back. None of the three finds what the others find.

Read this when the user asks for a retro, or asks what the agents should learn from the task that was just done. It
works on every team: generated, mixed, adopted or hand-built. Without a team (`team_state: none`) there is nothing
to improve; say so.

## Rules

- At most **five proposals**, most important first. A retro that changes everything teaches nothing, and every
  added rule is loaded on every run from then on.
- **Sharpen or replace before you add.** A proposal first looks for the existing rule that should have worked and
  makes it exact. It adds a rule only when there is none, and it proposes to delete a rule that is no longer needed.
- **Every point has evidence**: a report file, a finding id in it, or a moment in the conversation. A hunch goes
  under "Not done or not checked".
- **A correction goes to the place it belongs**, once: one agent, a skill, CLAUDE.md or the project's own plan. The
  same rule is never copied into every agent.
- Nothing is written before the user said which proposals to apply. The retro report is the one file a retro
  creates before that.
- A hand-built team keeps its own conventions: its language, its version scheme and changelog, and the tests that
  guard its files (`references/existing-team.md` of `generate-project-agents`). Files the user owns in a generated
  team (hand-edited, not in the manifest, an override) get proposals too: a retro is the user asking for them.
- When the project has a retro or improvement skill of its own (`claude.skill_details`), say so and ask which one
  the user wants. Don't run both on one session.

## Step 1: Collect (the main session)

Only the main session saw the conversation, so this step is yours. Write down, briefly and in general terms:

- corrections by the user, and instructions the user had to repeat;
- misunderstandings: what an agent or you understood differently from what was meant;
- places where the work got stuck, waited, or went through a repair round;
- what went well and should stay as it is.

Give each a moment ("after the first review", "when the plan was shown"). Leave out names of people, secrets and
anything the user said in confidence: the retro report is a file in the project. If the conversation was compacted,
say which part you only know from a summary.

Then the facts from disk, none of which writes anything:

```bash
python "<scripts>/scan_project.py" . --out auto
python "<scripts>/manifest.py" check .
```

- the report files the agents wrote in this session (their `Report:` lines name them);
- the folder with earlier retro reports, to spot repeats: the project's report pattern with `retro` as the agent, or
  `<report dir>/retro/`;
- the record of earlier changes: for a generated team the change records under `<report dir>/improve-agents/`, for a
  hand-built team its changelog (`claude.conventions.versioning.changelogs`).

Choose the report path by the project's pattern when it has one (agent segment `retro`), else
`<report dir>/retro/<date>-<subject>.md`, and tell the user where it goes.

## Step 2: Analyse (the helper)

Delegate a `retro` task to `project-agents:agent-team-builder` with the usual lines (project root, skill directory,
`Language:`, `Repository:`, `Subject:`, `Date:`, `Team state:`), the `Report path:`, your observations from step 1 under
`Observations:`, the paths of this session's reports under `Session reports:`, and the folder of earlier retros.
Without the helper, do it yourself. It answers these questions, each from the evidence:

1. Which findings could an earlier agent have prevented (the reviewer found what the plan should have named), and
   which instruction would have done that?
2. Which findings come back across the reports of this session, or across earlier retros?
3. Did an earlier change work? Every report names the version of the agent that wrote it, the summary of the session
   names the version of the workflow skill (`Workflow:`), and every change record or
   changelog entry names the retro proposal or audit finding behind it. A finding that still occurs in a report
   written by a version that was meant to prevent it shows a change that did not work: say so, and propose to
   replace that rule, not to add a second one next to it.
4. Where does each correction by the user belong: an agent, a skill, CLAUDE.md or the project's plan?
5. Which findings were noise, and which instruction caused them?
6. Which steps, repair rounds or waits can go?
7. Did this session add browser or end-to-end tests? Could a lower level have caught the same fault, and how long does
   the suite take now compared with before, when the session shows it? `testing` in the scan has leads (one worker,
   fixed waits, a test guide). Skip this question when no such test was added.

## Step 3: The retro report

Written by the helper, in the project's language, at the `Report path:`. This is the English form; translate the
headings as the table in `references/existing-team.md` does for its own.

```markdown
# Retro: <subject>

| | |
|---|---|
| Agent | agent-team-builder v<version> |
| Date | <YYYY-MM-DD> |
| Subject | <the task the session was about> |
| Status | done / blocked / needs decision |
| Sources | <n> session reports, <n> earlier retros, the main session's observations |

## What went well

<one line per point, with its evidence; these are reasons to leave a rule alone>

## What went wrong

<one line per point: what happened, what it cost, the evidence (`path:line`, a finding id, or the moment)>

## Earlier changes

| Change | Meant to prevent | Seen again? | Evidence |
|---|---|---|---|
| <agent> <old → new version>, retro <date> RP2 | <the finding> | no / yes | <report by a newer version, or "no report by the new version yet"> |

## Proposals

### RP1 — <one-line title>

- File: `<path>` (or "the project's plan: no file of the team", then there is no edit)
- Kind: sharpen / replace / remove / add
- Change: <the exact text to add, replace or remove; small enough to apply as an edit>
- Reason: <the point under "What went wrong" it answers>
- Expected effect: <what a later session should show, so a later retro can check it>
- Version step: <minor, or major when the role, the boundaries or the report format change; in the project's scheme>
- Requires: <ids, or leave the line out>

## Not done or not checked

<what could not be judged from the evidence, or "nothing">
```

Proposals are numbered `RP1` … `RP5` per retro; a later reference names the retro's date with the id. Fewer than
five is fine. A point that needs a decision of the user comes as a question with its options and a recommendation,
as an audit's decisions do.

**The helper's return.** Under `Result:` one line with the counts (went well, went wrong, proposals), one line per
proposal (id, file, kind, version step), the earlier changes that did not work, and the decisions in the audit's
fixed form.

## Step 4: Propose and apply (the main session)

Show the user the two lists in short, then the proposals as a table (id, file, kind, change, reason, version step),
and ask which to apply: all, a selection, or none. A proposal the user declines is settled; note it in the change
record.

For the approved ids, delegate an `edits` task with the retro report's path and an `Edits path:` in the plugin's temp
folder (`commands.edits_dir`; the file is working material and never lands in the project). Then:

```bash
python "<scripts>/apply_edits.py" . <edits file> --dry-run
python "<scripts>/apply_edits.py" . <edits file> --ids RP1,RP3
```

**One version step per touched file per retro**, at the highest level its proposals need, and one record of why:

- A generated agent, or the generated workflow skill: `python "<scripts>/manifest.py" bump . .claude/agents/<name>.md minor`
  (or `major`; for the workflow skill its `SKILL.md`, which first gets a marker at 1.0.0 when it has none), then
  validate and record as step 5 of this skill does. Write a change record to
  `<report dir>/improve-agents/v<plugin version>-retro-<date>.md`: per file the old and new version and the proposal
  ids behind it (`retro <date> RP2`), and the proposals the user declined. That record is what a later retro reads
  to answer question 3.
- A hand-built agent or skill: the project's own version line and one changelog entry per file, written by the
  helper as `follow_up` edits, naming the retro and its proposal ids. The edits stay within what the project's
  guarding tests demand.
- CLAUDE.md outside the managed block is the user's text; a proposal there is applied only because the user
  approved that proposal.

Tell the user that a changed agent is used from its next delegation on, and that a changed skill or CLAUDE.md is
read by a new session. Suggest committing the changes together with the retro report.

Then the closing offer under "Feedback to the plugin's maintainer" in SKILL.md, with `checks --run retro`, when there is a
reason for it. The retro report never mentions it.
