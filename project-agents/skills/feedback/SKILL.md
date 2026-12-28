---
name: feedback
description: >-
  Drafts anonymous feedback, an idea or a test result for the project-agents maintainer; posts it on GitHub only
  after you approved the text.
disable-model-invocation: true
---

# Feedback for the plugin's maintainer

A run on a real project shows what the plugin gets wrong, and real projects contain ideas the plugin doesn't have
yet. It also shows what works, which the maintainer can't see from their own tests. This skill turns each into
something the maintainer can act on. The text is public, so the work here is mostly about what must *not* go into it.

There are three kinds. An **improvement**: a run of the plugin fell short and the session had to improvise. An
**idea**: this project has a structure, agent, convention or workflow the plugin could learn from. A **result**: a
run answered one of the plugin's open checks, a change that still waits for proof on a real project; pass or fail,
it goes as a comment on the issue of that check. The skill starts only when the user types `/project-agents:feedback`: on their own, or after a run of the plugin offered it and they
said yes. The commands below use `python`; on macOS and Linux that is often `python3`.

## The rules that don't bend

- **Nothing is sent without a yes to the exact text.** Show the whole draft. A general "sure, share it" given before
  the user saw the text is not approval of the text.
- **The project stays anonymous.** No project, product, company or person names, no repository or ticket links, no
  ticket keys, no absolute paths, no e-mail addresses. Describe the project in general terms: "a TypeScript and React
  app with a hand-built team of six agents, written in Dutch".
- **Describe, don't copy.** The project's agents, skills, CLAUDE.md and code are the user's work. Say what a
  convention does in your own words. Quote a line only when the idea can't be understood without it and the user
  agreed to that quote; then change the draft's last line to say which quotes were approved.
- **The draft never lands in the project.** It lives in the system temp directory. A run that promised to write
  nothing (an audit) still writes nothing.
- **Offering is not pushing.** When the user declines, drop it. If the project has a manifest, store the choice
  with `manifest.py setting . feedback=never` (the generate-project-agents skill's script) so later runs don't ask.
  Without a manifest, the same command creates a small file in the project with that setting only: run it only after
  the user agreed to that file.

## Steps

1. **Find the subject and pick the kind.** The subject comes from a run of the plugin in this session. When there
   is none, ask the user in one question what went wrong or what the idea is; don't search the project for it.
   `improvement`: the skill, the helper or a script fell short. `idea`: something in this project is worth
   proposing. `result`: the run settled an open check; "A result" below has its steps. When a run produced more than
   one, write a draft for each; one subject per issue keeps them workable.
2. **Look for an earlier draft, then create one.** Other sessions may have drafted the same subject:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" list
   ```

   It shows every draft with its title and state. For a draft that may have been posted without a record of it, it
   compares the title with the issues in the plugin's repository, on this machine: with a signed-in GitHub CLI it reads
   their titles, and it sends nothing of the draft. When an issue has the title, that subject is covered: name the
   issue to the user, and record it with the command it prints once they confirm it is theirs. When one covers this subject, tell the user and work on that one,
   or add to it, instead of writing a second. Otherwise:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" new improvement     # or: new idea
   ```

   It prints the path of a template in the temp directory. Fill every section and remove the `<...>` hints. Leave
   the consent line as `Pending: ...`.
3. **Write it for the person who will change the plugin.** They have never seen this project.
   - *Improvement:* what the skill did, where it fell short, what you or the user had to work out by hand, then
     numbered requests that each name one change and the reason for it, then how to tell that it works. If you know
     where in the plugin it belongs (scanner, a reference file, the helper agent, the workflow template), say so.
   - *Idea:* what the project does, why it works (what it prevents, what you saw it achieve), and where the plugin
     could use it. An idea is worth sending when it would help other projects too, not when it is merely different.
   - Leave out what the maintainer can't use: the task the user was working on, their domain, how the session went.
4. **Check the draft.** Pass the project root so the script knows which names to look for:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" check <draft> --root .
   ```

   Fix every `must fix` line and look at every `check` line. Add `--name <word>` for names the script can't know: the
   company, a client, a product, a colleague. The script is a safety net, not the judge: read the draft once more
   yourself for anything that would let a stranger recognise the project. The check also prints a search link for
   issues on the same subject: give it to the user with the draft.
5. **Show the user the full text** and say where it would go (the repository from step 6) and that it will be public
   under their own GitHub account. Ask for approval of this text, or for changes. Apply changes and check again.
   Only after their yes to the exact text, replace the `Pending: ...` line with `The user read this text and approved
   posting it. Quotes from project files: none.` (or the quotes they approved).
6. **Hand over the posting.** Only after the yes:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" link <draft> [<draft> ...]
   ```

   Pass every approved draft in one call: it refuses a draft whose consent is still pending. It prints the
   repository and, per draft, the title, issues with the same main words when the GitHub CLI is signed in (compare
   them with the user before posting), and a prefilled issue link, so the user can submit them one after the other. It also checks whether the GitHub CLI is installed and
   signed in, and prints a `gh issue create` command per draft only when it is.

   Offer only what will work. With a `gh` command in the output there are three ways, and the user chooses: open
   the link and submit it themselves (nothing is posted until they click); let you run the `gh` command, which posts
   it at once under their account; or take the text and decide later. Without one, the script says why (not
   installed, or not signed in): offer the link and the text, mention in one line how to get the CLI working if they
   want that way next time, and never offer to run `gh`. Run a `gh` command only when the user picked that, one
   draft at a time. Afterwards give them the issue's link, and record it, so `list` shows the draft as posted:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" posted <draft> <issue url>
   ```

## A result

```bash
python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" checks --root .                     # what is open, and what fits this project
python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" new result <check id> --root .      # after `list`, as in step 2
```

Each check says which run can answer it (`when`), when it passes, and which evidence counts. The draft comes with the
check, the issue and the versions filled in. Steps 2 to 6 hold, with these differences:

- **No result without the situation.** When the run did not meet `when`, there is nothing to report: that is neither
  a pass nor a fail. Don't start a run only to answer a check, unless the user asks for it.
- **The outcome follows from the evidence, not from how the run felt.** `pass`: everything under "Passes when" held.
  `partly`: some of it did. `fail`: it did not. When you can't tell, say so to the user and draft nothing.
- **Keep apart what was counted and what was seen.** "Measured" holds what a script or a file showed, with the name of
  the script. "Seen in the session" holds what you saw happen. Leave out what you only assume; if the conversation
  was compacted, say which part you know from a summary. Give roles and numbers, not the project's own agent names.
- **On `partly` or `fail`**, "What fell short" says what did not hold and what would fix it. That is enough: don't
  write an improvement on the same point as well.
- **Posting.** `link` gives the issue and a file with the text, because GitHub can't prefill a comment, and a
  `gh issue comment` command when the GitHub CLI is signed in. It says when the issue was closed in the meantime.
  Record it with `posted <draft> <address of the comment>`, so later runs don't offer the same check again.

A run of this skill can answer one check itself, `earlier-draft-found`: when `list` showed a draft of another session,
mention that once, after the user's own subject is done.

## When there is nothing to send

A run that went well can still be worth a result: look at `checks --root .` first. When none fits, say so and stop. Feedback that only restates what the plugin already does, or a complaint without a concrete
request, costs the maintainer time and helps nobody.
