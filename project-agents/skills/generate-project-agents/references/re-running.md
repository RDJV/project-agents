# Re-running

A later run on a project with a manifest. Read this in step 1 of the skill whenever `manifest.py check` found one:
the manifest records what earlier runs wrote and what the user decided, and every run honors that.

Treat a later run as a refresh: scan again, compare with the manifest and the existing agents, and propose only the differences. A refresh is about what changed in the **codebase**: new agents needed, stale commands, agents that no longer earn their place. What changed in the **plugin** (templates, defaults, token settings) is the `improve-agents` skill's job; when the team is older than the plugin, say so and point there. Honor the manifest check:

| Report key | Meaning | What to do |
|---|---|---|
| `unchanged` | Generated, not touched since | Update freely when the scan shows something changed (for example a new test command), and bump the version |
| `settings.report_dir` | Where agents write their reports | Keep using it; never move or delete existing reports |
| `agent_versions` | Current version per generated agent | Show old → new in the proposal for every agent you change |
| `team_version` older than `skill_version` | The team was generated with, or last upgraded to, an older plugin version. `team_version_source: legacy` means the manifest predates 1.6: read it as "that version or older" | Say so in the proposal and point to the `improve-agents` skill, which brings templates and defaults to the current version. This refresh does not do that. One exception: an agent the validator rejects (no version marker, missing sections) can't be refreshed as it is; rebuild it to the contract as a `major` bump, after approval |
| `blocks` | The managed block of each recorded CLAUDE.md: `unchanged`, `edited` or `missing` | An edited block is overwritten by a refresh, as its last line says; show the diff first |
| `edited_by_user` | Generated, then hand-edited | Show a diff and ask per file: keep theirs, overwrite, or merge |
| `deleted_by_user` | Generated, then removed | Don't recreate it. Ask once whether it should stay gone; if so, `decide . reject <name>` and `forget` the file |
| `user_owned` | Not created by this skill | Leave alone. Include it in the routing table if relevant |
| `adopted`, `adopted_changed` | Hand-built files registered with `adopt`; some changed since | Leave alone; changes are expected, they are the user's files. An audit is the way to comment on them |
| `team_state` | `none`, `unmanaged`, `adopted`, `generated` or `mixed` | Decides step 2 |
| `settings.language`, `settings.report_pattern`, `settings.versioning`, `settings.changelog` | The project's confirmed conventions | Keep using them; don't fall back to this skill's defaults |
| `settings.feedback` | `never`: the user doesn't want to be asked about feedback for the maintainer | Don't offer it |
| `settings.helper_model` | The model the user chose for the helper's `audit`, `edits` and `improve` tasks | Pass it as the `model` of those delegations; see "The helper's model" |
| `decisions.rejected` | The user said no earlier | Don't propose it again unless the codebase changed in a way that makes it clearly relevant; then mention it once |
| `decisions.overrides` | The user changed a setting | Keep using their value |

When an agent is retired, delete its file only with the user's approval, then `manifest.py forget . <path>`.
