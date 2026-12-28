# Existing teams

What to do when the project already has agents that this skill did not write. Read this in step 2 of the skill, and
(the helper) before an `audit` or `edits` task.

A hand-built team is someone's tuned work. It has its own report paths, finding ids, version scheme and language, and
often a test that guards them. The generator contract in `agent-contracts.md` describes agents *this skill* writes; it
is not a standard a hand-built team falls short of.

## Contents

- Team state: when the standard question is asked
- The standard question and what each answer writes
- The project's conventions come first
- Language
- Audit: the audit-only recipe, constraints, checklist, report format, return
- Re-audit: a second round on the same team
- Applying audit findings
- Adopt, add alongside, replace

---

## Team state

`manifest.py check` and the scan (`claude.team_state`) report one of:

| `team_state` | Meaning | What the skill does |
|---|---|---|
| `none` | No agents | The normal flow. Existing skills (`user_owned_skills`) are left alone and checked for overlap with the workflow skill before it is proposed. |
| `unmanaged` | Agents exist; none was written or registered by this skill | **Stop before building a proposal and ask the standard question.** With `settings.team_mode: audit-only` in the check, the user answered it earlier: don't ask again, offer an audit. |
| `adopted` | A hand-built team registered with `manifest.py adopt` | Don't ask again. Offer an audit; write only the routing block and what the user asks for. |
| `generated` | Only agents this skill wrote | The refresh flow (`re-running.md`). |
| `mixed` | Generated agents next to hand-built ones | The refresh flow for the generated agents; hand-built ones are `user_owned` and stay as they are. |

## The standard question

Ask it once, with `AskUserQuestion` when available, before any proposal. Say first what was found: how many agents
and skills, the language, and the conventions the scan gave leads for. Recommend "Audit only" for a team that is in
use.

| Option | What it does | What it writes |
|---|---|---|
| **Audit only** (recommended for a team in use) | Checks the existing team against the codebase and the project's own rules | One file: the audit report. Nothing under `.claude/`, nothing in CLAUDE.md. Afterwards one question: may the choice be remembered? Only on yes, a small settings file. |
| **Adopt** | Registers the existing files as user-owned, so later runs know them and leave them alone, and adds the routing block to CLAUDE.md | The manifest, and the managed block in CLAUDE.md. No agent or skill file changes. |
| **Add missing roles alongside** | Keeps the team as it is and proposes only roles it lacks | New agent files after approval, the manifest, the managed block. Existing files are not changed. |
| **Replace with a generated team** | The normal flow, with the old team retired | Everything the normal flow writes. Old files are deleted only one by one, with approval. |

Nothing is written before the answer. The answer to this question is not an approval of a proposal: "alongside" and
"replace" still go through the proposal and approval of steps 4 and 5.

## The project's conventions come first

Before anything is written, and before a report directory is chosen, find out how the project already does it. The
scan gives leads under `claude.conventions`, `claude.guard_tests` and `claude.skill_details`; each lead names its
source line. A lead becomes a fact when someone has read that line. Order of authority: a rule stated in CLAUDE.md,
then what all existing agents do, then this skill's defaults.

**Guard leads have a kind.** Each entry in `claude.guard_tests` is a test or a check script, with the strongest line
of that file and a `kind` judged from that line: `reads` (it reads the team files: a guard), `writes` (it writes or
removes them, or works in a temporary or fixture folder: a fixture for testing something else) or `mention` (a
comment, or a sentence that names the file). The list is sorted in that order. Read the `reads` lines first; a
`writes` or `mention` lead is a constraint only when reading it shows the scan judged it too low. The `reads` leads
are all in the list (up to 40); when `guard_tests_dropped` is above 0, other leads were left out, so say under "Not
done or not checked" that the list was incomplete.

| Convention | Lead in the scan | Used for |
|---|---|---|
| Language of instructions and reports | `conventions.language`, `conventions.language_rules` | The language of the report and of any agent text (see "Language") |
| Report path pattern | `conventions.report_paths` | Where the audit report goes; `report_pattern` for new agents |
| Finding ids and severity words | `conventions.finding_id_hints` | Judging consistency between agents; never renamed to the generator's labels |
| Version scheme and changelog | `conventions.versioning` | Bump advice in the project's own scheme; `versioning=project` |
| Tests that guard the agent files | `claude.guard_tests`, `claude.guard_scripts` | A constraint: a proposed change must keep them passing |
| Existing skills and what they do | `claude.skill_details` | Overlap check; the project's own workflow and improvement skills |
| Scripts CLAUDE.md does not mention | `package_scripts_not_in_claude_md` | Documentation gaps to report |
| What loads into every subagent start | `claude.always_loaded`, and per agent `start_chars` | Checklist item i |
| Descriptions that load into every main session | `claude.descriptions`, `description_chars` per agent and skill | Checklist items g and i |
| Lines that send an agent to CLAUDE.md | `claude.claude_md_references` | Item i: each with `read_by: agents` needs a new target when a section moves or an agent stops loading CLAUDE.md, except a line about another folder's file (`probably_fine`) |
| Home-directory paths in shared files | `claude.personal_paths` | Checklist item c |
| Instruction and team files git does not track | `claude.untracked_files`, per repository | Checklist item c |
| Submodules no workspace file lists, or never initialised | `workspace.submodules_not_in_code_workspace`, `workspace.submodules_not_initialised` | Which repositories the team covers |

**Versions.** `agent_details[].version` holds the generator's marker, or the version a hand-built agent states next
to its own name on its first lines ("begin your output with `reviewer 1.2.0`"); that line is then listed under
`versioning.version_lines` as well. `language_rules` come from CLAUDE.md and the rule files, and from the team's own
files only when the languages differ and the instruction files state nothing. `guards` on a guard lead is a list:
every kind of file (`agents`, `skills`, `CLAUDE.md`) the script or test reads.

A pattern under `.claude/` is never a report path: that is where a skill edits the team's own files. Finding-id
hints leave out ids in code spans and code blocks, and scales such as `P1–P4`; a hint with `label: true` comes from a
heading, a table or a line that counts on (`R1, R2`), and is the stronger lead.

**Report location.** When CLAUDE.md or the agents state a report path pattern, the audit report follows it: fill the
agent segment with `team-audit`, the date with today's and the subject with `team-audit` or what the user gave. Pass
the result to the helper as `Report path:`. Without a stated pattern, use `<report dir>/agent-team-builder/` as usual.

**Storing conventions.** Audit only stores nothing but the choice itself, and that only after a yes (step 6 of the
recipe). In the other modes, record what was confirmed, so later runs and
the validator use it:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" setting . language=nl "report_pattern=docs/<agent>/<date>-<subject>.md"
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" setting . versioning=project changelog=.claude/CHANGELOG.md
```

`report_pattern` uses `<agent>`, `<subject>`, `<date>` and optionally `<version>`; translate the project's own
placeholders (`<agent-name>`, `YYYY-MM-DD`) to these. With `versioning=project`, `manifest.py record` no longer
insists on a bump: the project's version line and changelog are the record, and `manifest.py bump` is optional.

**Never a finding.** These are differences from the generator contract, not problems, in a team that is `unmanaged`
or `adopted`: no version marker, other section names or order, another report path or file name, other return lines,
finding ids or severity words, a version scheme that is not semver, no manifest, no managed block in CLAUDE.md, and
the language. Don't list them, not even as suggestions. The team's size is not a finding either when each agent has a
distinct job (see "Sizing the team" in the catalog).

## Language

Write for the people who maintain the team: the report, and any agent text or edit that is proposed, are in the
project's language. `conventions.language` gives it with a confidence. On `high`, use it. On `low` or `none`, ask the
user once and, outside audit-only, store the answer with `manifest.py setting . language=<code>`.

**One language per kind of file.** A project may write its agents and skills in one language and CLAUDE.md and the
rule files in another, on purpose. The scan therefore counts them apart (`language.by_kind.agents_and_skills` and
`language.by_kind.instructions`); `language.detected` is the language of the agents and skills, because that is what
reports and agent text follow, and `language.split` is true when the two differ. `conventions.language_rules` lists
the lines in CLAUDE.md and the rule files that name a language: read them first, because a stated rule beats a count.
With a split, every text follows the language of the file it lands in: an edit to CLAUDE.md is written in the
instruction files' language, an edit to an agent in the agents' language. Pass both to the helper on the `Language:`
line (`nl; CLAUDE.md and rule files: en`).

What stays in English in every language, because scripts and the workflow read it:

- the return lines of an agent (`Agent:`, `Status:`, `Report:`, `Verdict:` …) and their values (`done`, `blocked`,
  `needs decision`, `approve`, `changes required` …);
- in generated agents: the four section headings, the fixed blocks from `agent-contracts.md` and the marker;
- finding ids (`A1`), file paths, commands and code.

Headings and labels of a report are translated. Use this table, and translate the same way for a language it lacks:

| English | Nederlands | Deutsch | Français | Español |
|---|---|---|---|---|
| Summary | Samenvatting | Zusammenfassung | Résumé | Resumen |
| Details | Details | Details | Détails | Detalles |
| Findings | Bevindingen | Befunde | Constats | Hallazgos |
| Suggested fix | Voorgestelde oplossing | Lösungsvorschlag | Correction proposée | Solución propuesta |
| Evidence | Bewijs | Belege | Preuves | Evidencia |
| Not done or not checked | Niet gedaan of niet gecontroleerd | Nicht erledigt oder nicht geprüft | Non fait ou non vérifié | No hecho o no comprobado |
| Open points | Open punten | Offene Punkte | Points ouverts | Puntos abiertos |
| Open decisions for the user | Open beslissingen voor de gebruiker | Offene Entscheidungen für den Nutzer | Décisions à prendre par l'utilisateur | Decisiones pendientes del usuario |
| Verdict per file | Oordeel per bestand | Bewertung pro Datei | Verdict par fichier | Veredicto por archivo |
| Findings that can be applied directly | Bevindingen die direct toe te passen zijn | Direkt umsetzbare Befunde | Constats applicables directement | Hallazgos aplicables directamente |
| Findings that need a decision | Bevindingen die een beslissing vragen | Befunde, die eine Entscheidung brauchen | Constats nécessitant une décision | Hallazgos que requieren una decisión |
| Checklist coverage | Dekking van de checklist | Abdeckung der Checkliste | Couverture de la checklist | Cobertura de la lista |
| Earlier findings | Eerdere bevindingen | Frühere Befunde | Constats antérieurs | Hallazgos anteriores |
| applied | toegepast | umgesetzt | appliqué | aplicado |
| partly applied | deels toegepast | teilweise umgesetzt | partiellement appliqué | aplicado en parte |
| open | open | offen | ouvert | abierto |
| declined | afgewezen | abgelehnt | refusé | rechazado |
| important | belangrijk | wichtig | important | importante |
| suggestion | suggestie | Vorschlag | suggestion | sugerencia |
| keep | behouden | behalten | conserver | mantener |
| update | bijwerken | aktualisieren | mettre à jour | actualizar |
| retire | uitfaseren | stilllegen | retirer | retirar |

When the project has its own words for these two levels, use the project's words in place of the table's. The
audit's scale itself stays at two levels (see "Rules for the findings").

## Audit

A read-only check of the existing team against the codebase and the project's own rules. It is a documented mode of
the skill: the main session delegates it to the helper and shows the result; without the helper it does the same work
itself.

**The audit-only recipe (main session).**

1. Confirm the conventions. Read the lines the scan's leads name (`claude.conventions`, `claude.guard_tests`): the language, the report path pattern, the finding ids, the version scheme and changelog, and any test that guards the agent files. Ask the user only about what the files leave open.
2. Choose the report path by the project's pattern when it has one (agent segment `team-audit`), else `docs/agents/agent-team-builder/`. Tell the user where the report will go.
3. Look in the folder the report goes to for an earlier audit report of this team. When there is one, this is a re-audit: pass the newest as `Previous audit:` and ask the user which of its open findings were declined on purpose (`Declined:`); "Re-audit" below has the rules. Then delegate `audit` to the helper with `Team state:`, `Language:`, `Report path:` (or the report directory), `Conventions:`, `Subject:` and `Date:`. The helper works by the fixed constraints: it writes its report and nothing else (nothing under `.claude/`, nothing in CLAUDE.md, no manifest), it runs no builds or tests, and differences from the generator contract are not findings.
4. Show the user the summary and the verdict per file, then ask the open decisions ("Applying audit findings" when the user wants some applied). Findings carry ids `A1` … `An`, a severity, and evidence as `path:line`; findings that can be applied directly are listed apart from findings that need a decision. The helper returns each decision as a question with two to four options, what each changes, and a recommended one: put those to the user as they stand (with `AskUserQuestion` when available), without rewriting them from the finding bodies.
5. Stop there unless the user wants findings applied. Don't run `manifest.py record` or `adopt` in this mode, and no `setting` but the one of step 6: the acceptance test for "audit only" is that the audit created exactly one file.
6. Ask once whether to remember the choice, unless the check already has `settings.team_mode: audit-only`: "Shall I remember that you keep this team as it is? That adds one small file, `.claude/generate-project-agents.json`, with this setting only. It registers no agent and adds nothing to CLAUDE.md." On yes:

   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" setting . team_mode=audit-only
   ```

   The file is meant to be committed, so teammates don't get the question either. On no, write nothing, and say that the next run asks the standard question again. The same file can hold `feedback=never` and the model choices of the `choose-models` skill.
7. Close with the offer under "Feedback to the plugin's maintainer" in SKILL.md, when there is a reason for it; its check command takes `--run audit`.

**Delegation.** Besides the usual lines (task `audit`, project root, skill directory, `Subject:`, `Date:`), give:

- `Team state:` from the manifest check, and the scan entry (or the path of the scan file);
- `Language:` the confirmed language code;
- `Repository:` public, private or unknown ("Public or not" in SKILL.md); in a public one, say before the audit that a
  committed report is published, and ask whether git should ignore it;
- `Report path:` when the project has its own pattern, else the report directory;
- `Conventions:` what was confirmed so far, and which leads are still unconfirmed;
- `Previous audit:` the path of the newest earlier audit report of this team, or `none` (see "Re-audit"), and
  `Declined:` the ids of that report the user decided not to apply, when the user said so.

**Constraints (fixed).**

- The audit creates exactly one file: its report. It writes nothing under `.claude/`, nothing in CLAUDE.md, no
  manifest, no settings, no edits file. The report is a deliverable the task asks for: a general instruction not to
  create report or documentation files does not apply to it. It doesn't run `manifest.py record`, `adopt`, `setting` or `bump`.
- It doesn't run the project's builds or test suites. It may read a guarding test to learn what the test demands.
- Differences from the generator contract are not findings (see "Never a finding").
- Every finding has evidence as `path:line`. A suspicion without evidence goes under "Not done or not checked".
- Bump advice is given in the project's own version scheme.

**Checklist.** Work through all nine and say in the report which ones could not be checked.

| | Check | Typical evidence |
|---|---|---|
| a | Agent or skill text that contradicts a rule in CLAUDE.md | The rule's line and the contradicting line |
| b | Commands or scripts in a prompt that no longer match `package.json`, the build files or CI. Also a permission rule or a hook in the shared settings that names a script, command, tool or MCP server the project's own files no longer have. "Deprecated" is a finding only when a file in the project says so; otherwise it goes under "Not done or not checked" | The prompt or settings line and the manifest, CI or configuration line |
| c | Paths and folders in a prompt that no longer exist, new areas of the codebase no agent covers, and files that exist on one machine only: a home-directory path in a shared file (`claude.personal_paths`), and an instruction or team file git does not track (`claude.untracked_files`, per repository; `ignored` says whether that is on purpose). An agent that relies on such a file finds nothing for everyone else | The prompt line; the directory listing; the scan's entry |
| d | Rules the prompts rely on that no tool enforces (no lint rule, test or hook behind them). This includes a version line per agent with a changelog (`conventions.versioning`) while no `reads` guard checks them: report it as a suggestion | The rule's line and the absence in config |
| e | Tool set versus role: an agent that reports but can edit, or one that must write but can't | The frontmatter line |
| f | Model choice versus the catalog's rule (fast for narrow frequent work, strongest for planning). Judge the work, not the agent's name: one deep review per change is a wider job than the catalog's reviewer, which works through a short checklist after every step, and a stronger model there is no finding | The frontmatter line, and the line that says what the agent does and when |
| g | Overlap: two agents, or an agent and a skill, whose descriptions claim the same situations | Both description lines |
| h | Consistency between the agents, the workflow skill and CLAUDE.md: names, report paths, ids, versions. In the role-skills setup (agents with `omitClaudeMd` and `skills:`), every rule skill an agent preloads is imported by CLAUDE.md (`always_loaded.files[].imported_by` in the scan), so the main session and the agents read the same rules | The lines that disagree; the skill missing from `always_loaded.files` |
| i | Instruction load per subagent start: the size of what loads into every agent (`claude.always_loaded`: CLAUDE.md, rule files without `paths`, and their imports) against the agents' own prompts, times the number of agents a typical run starts. Next to it, what every main session pays: the descriptions of the agents and of the model-invocable skills (`claude.descriptions`) | The scan's numbers; the largest files; every step that starts an agent |

**Item i, the numbers.** Every subagent starts with the whole CLAUDE.md hierarchy and the unscoped rule files in its
context, next to its own prompt. Report it as a finding when `always_loaded.chars` is more than twice the median
prompt of the agents that load it (`times_median_agent_prompt` above 2; `always_loaded.agents_loading` says how
many do). When no agent loads it (the factor is `null`: every agent sets `omitClaudeMd`), there is no finding and
no recommendation of `streamline-agents`: the team already has that setup. Otherwise state the numbers as the scan gives them: the characters per
start, the factor, the files that make up most of it, and the count of agents a typical run starts. Count those
starts over every place that starts agents: a team may spread them over several skills and their reference files,
not one workflow skill; name the files you added up. An agent with `omitClaudeMd` does not load these files:
`agent_details[].start_chars` gives per agent what it does load besides its own prompt. State the descriptions
(`claude.descriptions.chars`) as a second number, for the main session. The text outside the managed block is the
user's, so this finding always needs a decision. Not counted, and to be said so: files above the project and in the
user's home directory, and imports that leave the project (`always_loaded.not_counted`).

The options of that decision, cheapest first; recommend the first that removes most of the load:

1. **Scope a rule file.** A rule file that concerns part of the codebase gets `paths`, and loads only when an agent
   reads a matching file. This holds for rule files, not for a skill an agent preloads: a preloaded skill with
   `paths` was seen not to arrive (the validator warns).
2. **Move a section to its one reader.** A section only one agent needs goes into that agent's prompt or a skill.
   Every line in `claude.claude_md_references` that points at the section needs a new target.
3. **Role skills.** When the main session must keep every rule and only the agents should load less: the rules
   agents need move, word for word, into one to three skills by role; CLAUDE.md imports them with `@` lines, so the
   main session loads the same text; each agent sets `omitClaudeMd: true` and preloads only its own skills. The
   `streamline-agents` skill of this plugin guides the user through it, one agent first, with a check of what that
   agent sees. Name it as the way to carry this option out; the audit itself does not write the conversion. It needs
   Claude Code 2.1.271 or newer, and it pays from a factor well above 2 with several agents per run.
4. Leave as it is.

A guarding test (`claude.guard_tests`) is a constraint on every proposed change: say per finding when applying it
would require changing that test too.

**Report format.** Headings in the project's language (table above); this is the English form.

```markdown
# Team audit: <project>

| | |
|---|---|
| Agent | agent-team-builder v<version> |
| Date | <YYYY-MM-DD> |
| Subject | <subject> |
| Status | done / blocked / needs decision |
| Task | audit of <n> agents and <n> skills, team state <state> |
| Conventions used | <language; report path pattern; version scheme and changelog; guarding tests — each with its source> |
| Earlier audit | <path of the previous report and its ids, e.g. "A1–A20; this round starts at A21", or "none"> |

## Summary

<three to six lines: the state of the team, the number of findings by severity, the most important one>

## Verdict per file

| File | Verdict | Version step | Findings |
|---|---|---|---|
| `.claude/agents/<name>.md` | keep / update / retire | <in the project's scheme, e.g. 1.3 → 1.4, or "none"> | A1, A4 |

## Findings that can be applied directly

### A1 — <one-line title> (important | suggestion)

- File: `<path>`
- Evidence: `<path:line>` <what it shows>; `<path:line>` <what it contradicts>
- Problem: <what is wrong and what it causes>
- Change: <the concrete change, small enough to apply as an edit>
- Size: <only when the change is about size: characters before → after of the text concerned, or "estimate: <basis>">
- Requires: <ids this finding can't be applied without, or leave the line out>
- Checklist: <a–i>

## Findings that need a decision

### A5 — <one-line title> (important | suggestion)

- File, Evidence, Problem: as above; Size and Requires when they apply
- Decision: <the question, one line>
  - Option 1 (recommended): <what is done> — changes <files>; version step <step or "none">
  - Option 2: <what is done> — changes <files>; version step <step or "none">
  - Option 3: leave as it is — <what stays wrong or open>

## Earlier findings

<only in a re-audit; leave the section out otherwise>

| Id | Finding | State | Evidence |
|---|---|---|---|
| A3 | <its title> | applied / partly applied / open / declined | <`path:line` or the commit that shows it; for "partly applied" the new id that covers the rest> |

## Checklist coverage

| | Checked | Note |
|---|---|---|
| a | yes / partly / no | <what was compared, or why not> |

## Not done or not checked

<what was out of scope or could not be verified, or "nothing">

## Open decisions for the user

<per decision the id, the question, its options with what each changes, and the recommended option, repeated from
the finding so this section can be read on its own; plus anything else only the user can decide, or "none">
```

Rules for the findings:

- Ids are `A1` … `An`, numbered in the order of the report and never renumbered afterwards; the edits file and the
  user's approval refer to them. A later round on the same team continues after the highest id of the earlier
  reports (`A21` after `A1`–`A20`), so an id names one finding for good; the header row "Earlier audit" says so.
- The report stands on its own. It never refers to an edits file: that file is written later, outside the project,
  and does not last. The exact new wording of a change belongs under `Change:`.
- Two severities only: `important` (the agent does or says something wrong today) and `suggestion` (it would work
  better). No finding without a file. This holds on a project with its own severity scale too. That scale rates
  defects in the project's code (blocking, a priority from one to four); an audit finding is about a team file, and
  what the user needs to know is whether it misleads an agent today or would merely work better. "The project's
  conventions come first" covers the words, not the number of levels: use the project's own words for these two
  levels when it has them, and never write an audit finding under one of the project's finding ids.
- **A decision is ready to be asked.** Each has one question, two to four options, per option what it changes (the
  files and the version step, in the project's scheme) and one option marked as recommended. "Leave as it is" is an
  option whenever doing nothing is defensible. The user must be able to choose without reading the finding's body.
- **A size effect is measured.** When a finding promises a saving, count the characters of the text that would go or
  move and state before and after (`11.6k → 10.7k characters`). When the new text isn't written yet, write
  `estimate:` and what it is based on. Never give a share ("about a third") without the count behind it.
- **Dependencies are stated.** When a finding only makes sense together with another (it moves a section and leaves
  a table row that another finding removes), name that id under `Requires:`.
- A finding is "directly applicable" when the change follows from the evidence alone. When it depends on what the
  user wants (retire an agent, change a model, pick between two rules that contradict each other), it "needs a
  decision". `retire` is always a decision.
- A file without findings gets the verdict `keep`.

**Return.** The helper returns its usual lines; under `Result:` one line with the counts, one with the ids that can be
applied directly, one with the ids that need a decision, one line per file with its verdict, and then one block per
decision in this fixed form, so the main session can put it to the user as it stands:

```
Decision A5: <the question>
- 1 (recommended): <option> — changes <files>; version step <step or "none">
- 2: <option> — changes <files>; version step <step or "none">
Requires: <ids, or leave the line out>
```

The main session shows the summary and asks the open decisions with `AskUserQuestion` when available, one question
per decision with these options, the recommended one first. It offers the apply step, and it does not act on a
finding the user has not approved.

## Re-audit

A second round on a team that was audited before: to check what the first round changed, or some time later.

**Finding the previous report.** An audit-only run stores no findings, so the report folder is the record. Before the
delegation, the main session looks in the folder the audit report goes to for earlier audit reports of this team (a
file whose title line starts with "Team audit", or its translation) and passes the newest as `Previous audit:`. It
asks the user which of its open findings were declined on purpose and passes those ids as `Declined:`; when the user
does not say, the helper treats every finding that was not applied as open.

**What the helper does with it.**

1. Read the previous report, and with `git log` and `git diff` (read-only) the commits that applied it, when the
   project is a git repository.
2. Give every earlier finding a state in "Earlier findings": `applied` (the change is there and does what the finding
   meant), `partly applied` (some of it is missing, or other files still describe the old situation: a README, a
   skill's reference file, a changelog), `open` (not applied) or `declined` (the delegation says so). Evidence per
   row.
3. Number new findings after the highest earlier id. What is left of a `partly applied` finding is a new finding
   with a new id that names the old one; the old id is not reused.
4. Don't repeat a `declined` or `open` finding as a new one, and don't count it in the summary's totals. They are
   listed once, in "Earlier findings". A declined finding comes back only when the files changed so that it is now
   wrong in a new way; say what changed.
5. Run the whole checklist again: a first round's edits can cause new contradictions (item h).

Without a previous report this section does not apply, and "Earlier audit" in the header table says "none".

## Applying audit findings

Optional, and only after the user has said which findings to apply (all directly applicable ones, or a list of ids).

**The edits file is working material.** It is written to the plugin's folder in the system temp directory, not to
the project: `scan_project.py . --commands` prints that folder, and the scan has it under `commands.edits_dir`. Its
name is `<project slug>-<name of the audit report>.edits.json`. It is never committed and no report refers to it;
once the findings are applied it has no value, and when it is gone the helper can write it again from the report.
`apply_edits.py` prints a note when an edits file lies inside the project. So an audit-only run that ends with
applied findings leaves one new file in the project: the audit report.

1. Delegate an `edits` task to the helper with the path of the audit report, the approved ids and `Edits path:` (the
   full path of the edits file in that temp folder). For a finding that needed a decision, pass the user's decision.
   The helper writes the edits file there and no report file: its return is the report of this task. It changes no
   file in the project.
2. Each finding becomes one or more edits with the exact old and new text. The project's own bookkeeping (a version
   line, a changelog entry, by the project's scheme) goes under `follow_up`. Write **one follow-up per finding**, with
   that one id in `for`, so a subset chosen with `--ids` takes along exactly its own bookkeeping and no changelog
   text mentions a finding that was left out. Share a follow-up between ids only when the project's scheme forces it:
   two findings in one file get one version step, so that version line lists both ids. Add a line to a changelog that
   grows at the bottom with `"append": true`; several appends land in the order they are listed. The helper reads the
   guarding tests and keeps the edits within what they demand.
   - **Dependencies.** Copy every `Requires:` line of the audit into the edits file's `requires` object
     (`"requires": {"A4": ["A7"]}`), and add the ones that show up while writing the edits. The script then refuses
     a finding whose requirement was left out of `--ids`, and names the missing id.
   - **Moved or new text follows the language of the file it lands in.** A section that moves from an English
     CLAUDE.md into a Dutch skill arrives in Dutch: the translation is part of the edit's `new` text, not an open
     point for the main session. Commands, paths, ids and fixed lines stay as they are.
   - **Validity.** The dry run checks the agents and skills as they would become, and refuses a finding that `would
     break <file>`. Correct that edit before the user sees the proposal.
   - **Sizes.** The dry run lists every changed file with its characters before and after. When the audit promised a
     saving, the helper puts the measured number next to it in its report, and says so when they differ.
3. Show the user what will change, then apply:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <edits file> --dry-run            # diff, writes nothing
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <edits file> --ids A1,A3,A4       # only these findings
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <edits file>                      # every finding in the file
```

The script applies a finding only when each of its edits matches exactly once and every finding it requires is
applied too, writes nothing when a selected finding fails (unless `--skip-failed`), keeps line endings, and reports
per id, followed by the size of each changed file before and after. Show the user those sizes when a finding was
approved for its saving. When the project has its own improvement
skill, hand it the edits file instead: it holds everything that skill needs. After applying, run the project's
guarding tests if the user wants that; say so if you did not. When every approved finding is applied, the edits file
may be deleted; nothing in the project points at it.

Never read each target file and patch it by hand; that is what the edits file and the script are for. Never commit
an edits file.

The format of the edits file is in the docstring of `scripts/apply_edits.py`.

## Adopt, add alongside, replace

**Adopt.** After the user chose it and approved the routing block:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" adopt .
python "${CLAUDE_SKILL_DIR}/scripts/manifest.py" setting . language=<code> versioning=project
python "${CLAUDE_SKILL_DIR}/scripts/claude_md_block.py" apply CLAUDE.md <block-file-or->
```

`adopt` registers every agent and skill under `.claude/` as user-owned and changes no other file. The routing block
is the "Agent team" table from `claude-md-block.md`, built from the existing agents' own descriptions and models, in
the project's language, naming the project's own workflow skill where the template names the generated one, and
stating the project's own report path. When CLAUDE.md already routes to every agent, propose to leave the block out
and let the user decide. No workflow skill is generated in this mode.

**Add alongside.** Run the normal flow from step 3, with these limits: propose only roles the existing team lacks;
give every new agent a description that doesn't overlap an existing one; follow the project's language and, once
stored, its `report_pattern`; leave every existing file as it is. Run `manifest.py adopt .` first, so the existing
files are registered before new ones are recorded. A workflow skill is proposed only when the project has none of its
own; otherwise list the new agents for the user to wire into their own skill.

**Replace.** The normal flow. Show per existing file whether it would be replaced or retired, delete only with
approval per file, and suggest committing the current team first so it can be restored.
