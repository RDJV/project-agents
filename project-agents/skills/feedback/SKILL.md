---
name: feedback
description: >-
  Drafts feedback for the maintainer of the project-agents plugin and, only after the user approved the exact text,
  helps post it as a public GitHub issue. Two kinds: an improvement (a run of generate-project-agents fell short and
  the session had to improvise) and an idea (this project has a structure, agent, convention or workflow the plugin
  could learn from). Use when the user wants to share feedback, report a problem or gap, or propose an idea for the
  project-agents plugin, and when generate-project-agents offers it at the end of a run and the user says yes.
---

# Feedback for the plugin's maintainer

A run on a real project shows what the plugin gets wrong, and real projects contain ideas the plugin doesn't have
yet. This skill turns either into an issue the maintainer can act on. The issue is public, so the work here is
mostly about what must *not* go into it.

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

## Steps

1. **Pick the kind.** `improvement`: the skill, the helper or a script fell short. `idea`: something in this project
   is worth proposing. When a run produced both, write two drafts; one subject per issue keeps them workable.
2. **Create the draft.**

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" new improvement     # or: new idea
   ```

   It prints the path of a template in the temp directory. Fill every section and remove the `<...>` hints.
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
   yourself for anything that would let a stranger recognise the project.
5. **Show the user the full text** and say where it would go (the repository from step 6) and that it will be public
   under their own GitHub account. Ask for approval of this text, or for changes. Apply changes and check again.
6. **Hand over the posting.** Only after the yes:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/feedback.py" link <draft>
   ```

   It prints the repository, the title, a prefilled issue link and a `gh issue create` command. Offer the three ways
   and let the user choose: open the link and submit it themselves (nothing is posted until they click); let you run
   the `gh` command, which posts it at once under their account (needs the GitHub CLI, signed in); or take the text
   and decide later. Run the `gh` command only when the user picked that. Afterwards give them the issue's link.

## When there is nothing to send

Say so and stop. Feedback that only restates what the plugin already does, or a complaint without a concrete
request, costs the maintainer time and helps nobody.
