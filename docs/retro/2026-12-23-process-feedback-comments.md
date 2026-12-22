# Retro: process-feedback and new comments

Date: 2026-12-23 | Skill: fullstack-skills:retro 2.0 | Task: process the feedback issues, releases 1.15.0 to 1.15.3 | Reports: none

Versions looked at: `process-feedback` has no version of its own; its history is in git (last changed in 4084792).

## What went well

- The three results that existed at the start (#17, #20, #21) were found and weighed against their checks in the first plan.
- Claims from issues were tested before building: the broken `description` of #27 was reproduced, and the resumes of #26
  were counted in real session logs.
- Working per issue, each with its own version and commit, kept every step small enough to steer.

## What went wrong

1. **New comments and a new issue were not seen.** Comments were read once, at the start. At 23:19 UTC, between the
   releases of 1.15.1 (23:18) and 1.15.2 (23:22), two results (#3 partly, #11 pass) and a new issue (#31) arrived. The
   commits of 1.15.2 and 1.15.3 and the closing overview passed them by, and the overview did not name them. The
   maintainer had to ask. #31 asks for changes to the workflow template, the file that both releases changed.
   Evidence: the time stamps of the comments and commits. A query with `since=` returns all three; tested for this retro.
2. **Results stayed unsettled.** The first plan called the pass on #21 convincing and proposed to close the issue. The
   proposal was one line in a plan of twenty requests, was never put as a question of its own, and is still open after
   four releases. Of the three results in that plan, one (#17) is settled.
3. **The way of releasing had to be corrected twice.** The plan bundled everything in one release. The maintainer asked
   for one issue at a time, and then for patch versions.

## Proposals

### V1 — `.claude/skills/process-feedback/SKILL.md` — look again while working

- Change, step 1: add at the end:

  > Note the time of this look, in UTC. **Look again** before you start on an issue, before every commit and before the
  > final report, because results and issues keep coming in while you work:
  > `gh api "repos/RDJV/project-agents/issues/comments?since=<time>&per_page=100"` and
  > `gh api "repos/RDJV/project-agents/issues?state=all&since=<time>&per_page=100"`, with the time of the last look.
  > Tell the maintainer what is new and weigh it as in steps 2 to 4; it does not change what was already approved.

- Change, step 6: add after the first sentence:

  > List every issue and result that is still open, also those that came in during the work.

- Reason: point 1. Three items missed, at two commits and in the closing overview; each of those looks would have shown them.
- Expected effect: no result or issue that is older than the final report is missing from it.

### V2 — `.claude/skills/process-feedback/SKILL.md` — settle results first

- Change, step 4: replace "Wait for the maintainer's choice." with:

  > Ask about the results first, as a question of their own: closing an issue needs no building. Then wait for the
  > maintainer's choice on the requests.

- Reason: point 2. Two of three results from the first plan are still open.
- Expected effect: every result in a plan is settled, or has a stated reason to stay open, before the first release.

### V3 — `.claude/skills/process-feedback/SKILL.md` — one issue, one patch version

- Change, step 5: put in front of "following":

  > **One issue at a time**, each with its own patch version and commit, unless the maintainer asks otherwise,

- Reason: point 3. Two corrections; the last three releases were made this way.
- Expected effect: no correction about bundling or the version step in the next run.

## Outside the instructions

- **Work that was missed:** settle #3 (partly) and #11 (pass on `agent-report-file`; the check `re-audit` of #11 stays
  open), and weigh #31. #20 and #21 are still waiting as well.
- **Ordinary comments:** the skill reads them, but the plan has a table for `[result]` comments only. All comments so far
  are results or answers, so this changed nothing yet and is no proposal.
- **CI:** a push cancels the run of the one before it. The runs of 1.15.1 and 1.15.2 were cancelled that way, and the run
  of 1.15.3 was still queued when this was written.
- **A guard:** `tests/test_scripts.py` checks two phrases of this skill. A check that it says to look again could be added.

## Decision

2026-12-23: V1, V2 and V3 applied to `.claude/skills/process-feedback/SKILL.md`, which has no version. None declined.

The maintainer also chose to close #21. Its check `version-route` leaves `open-checks.json` with the next release.

Left for later: the missed work (#3, #11, #31, and #20), and a test that holds the skill to looking again.
