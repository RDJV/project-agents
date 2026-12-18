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
- Audit: constraints, checklist, report format, return
- Applying audit findings
- Adopt, add alongside, replace

---

## Team state

`manifest.py check` and the scan (`claude.team_state`) report one of:

| `team_state` | Meaning | What the skill does |
|---|---|---|
| `none` | No agents | The normal flow. Existing skills (`user_owned_skills`) are left alone and checked for overlap with the workflow skill before it is proposed. |
| `unmanaged` | Agents exist; none was written or registered by this skill | **Stop before building a proposal and ask the standard question.** |
| `adopted` | A hand-built team registered with `manifest.py adopt` | Don't ask again. Offer an audit; write only the routing block and what the user asks for. |
| `generated` | Only agents this skill wrote | The refresh flow ("Re-running" in the skill). |
| `mixed` | Generated agents next to hand-built ones | The refresh flow for the generated agents; hand-built ones are `user_owned` and stay as they are. |

## The standard question

Ask it once, with `AskUserQuestion` when available, before any proposal. Say first what was found: how many agents
and skills, the language, and the conventions the scan gave leads for. Recommend "Audit only" for a team that is in
use.

| Option | What it does | What it writes |
|---|---|---|
| **Audit only** (recommended for a team in use) | Checks the existing team against the codebase and the project's own rules | One file: the audit report. Nothing under `.claude/`, nothing in CLAUDE.md, no manifest. |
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
| What loads into every subagent start | `claude.always_loaded` | Checklist item i |
| Home-directory paths in shared files | `claude.personal_paths` | Checklist item c |

A pattern under `.claude/` is never a report path: that is where a skill edits the team's own files. Finding-id
hints leave out ids in code spans and code blocks, and scales such as `P1–P4`; a hint with `label: true` comes from a
heading, a table or a line that counts on (`R1, R2`), and is the stronger lead.

**Report location.** When CLAUDE.md or the agents state a report path pattern, the audit report follows it: fill the
agent segment with `team-audit`, the date with today's and the subject with `team-audit` or what the user gave. Pass
the result to the helper as `Report path:`. Without a stated pattern, use `<report dir>/agent-team-builder/` as usual.

**Storing conventions.** Audit only stores nothing. In the other modes, record what was confirmed, so later runs and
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

**Delegation.** Besides the usual lines (task `audit`, project root, skill directory, `Subject:`, `Date:`), give:

- `Team state:` from the manifest check, and the scan entry (or the path of the scan file);
- `Language:` the confirmed language code;
- `Report path:` when the project has its own pattern, else the report directory;
- `Conventions:` what was confirmed so far, and which leads are still unconfirmed.

**Constraints (fixed).**

- The audit creates exactly one file: its report. It writes nothing under `.claude/`, nothing in CLAUDE.md, no
  manifest, no settings, no edits file. It doesn't run `manifest.py record`, `adopt`, `setting` or `bump`.
- It doesn't run the project's builds or test suites. It may read a guarding test to learn what the test demands.
- Differences from the generator contract are not findings (see "Never a finding").
- Every finding has evidence as `path:line`. A suspicion without evidence goes under "Not done or not checked".
- Bump advice is given in the project's own version scheme.

**Checklist.** Work through all nine and say in the report which ones could not be checked.

| | Check | Typical evidence |
|---|---|---|
| a | Agent or skill text that contradicts a rule in CLAUDE.md | The rule's line and the contradicting line |
| b | Commands or scripts in a prompt that no longer match `package.json`, the build files or CI | The prompt line and the manifest or CI line |
| c | Paths and folders in a prompt that no longer exist, new areas of the codebase no agent covers, and a home-directory path in a shared file (`claude.personal_paths`): it works on one person's machine and finds nothing for everyone else | The prompt line; the directory listing |
| d | Rules the prompts rely on that no tool enforces (no lint rule, test or hook behind them). This includes a version line per agent with a changelog (`conventions.versioning`) while no `reads` guard checks them: report it as a suggestion | The rule's line and the absence in config |
| e | Tool set versus role: an agent that reports but can edit, or one that must write but can't | The frontmatter line |
| f | Model choice versus the catalog's rule (fast for narrow frequent work, strongest for planning) | The frontmatter line |
| g | Overlap: two agents, or an agent and a skill, whose descriptions claim the same situations | Both description lines |
| h | Consistency between the agents, the workflow skill and CLAUDE.md: names, report paths, ids, versions | The lines that disagree |
| i | Instruction load per subagent start: the size of what loads into every agent (`claude.always_loaded`: CLAUDE.md, rule files without `paths`, and their imports) against the agents' own prompts, times the number of agents a typical run of the workflow starts | The scan's numbers; the largest files; the workflow step that starts the agents |

**Item i, the numbers.** Every subagent starts with the whole CLAUDE.md hierarchy and the unscoped rule files in its
context, next to its own prompt. Report it as a finding when `always_loaded.chars` is more than twice the median
agent prompt (`times_median_agent_prompt` above 2), and state the numbers as the scan gives them: the characters per
start, the factor, the files that make up most of it, and the count of agents a typical run starts, read from the
workflow skill. Name what could move: a section only one agent needs goes into that agent's prompt or a skill; a rule
file that concerns part of the codebase gets `paths`. The text outside the managed block is the user's, so this
finding always needs a decision. Not counted, and to be said so: files above the project and in the user's home
directory, and imports that leave the project (`always_loaded.not_counted`).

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
  user's approval refer to them.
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

## Applying audit findings

Optional, and only after the user has said which findings to apply (all directly applicable ones, or a list of ids).

1. Delegate an `edits` task to the helper with the path of the audit report and the approved ids. For a finding that
   needed a decision, pass the user's decision. The helper writes the edits file next to the audit report, with the
   same name and the extension `.edits.json`, and its own short report next to it as well, with `-edits` before
   `.md` (`2026-12-14-team-audit.md` → `2026-12-14-team-audit.edits.json` and `2026-12-14-team-audit-edits.md`). It
   changes no other file.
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
   - **Sizes.** The dry run lists every changed file with its characters before and after. When the audit promised a
     saving, the helper puts the measured number next to it in its report, and says so when they differ.
3. Show the user what will change, then apply:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json --dry-run            # diff, writes nothing
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json --ids A1,A3,A4       # only these findings
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json                      # every finding in the file
```

The script applies a finding only when each of its edits matches exactly once and every finding it requires is
applied too, writes nothing when a selected finding fails (unless `--skip-failed`), keeps line endings, and reports
per id, followed by the size of each changed file before and after. Show the user those sizes when a finding was
approved for its saving. When the project has its own improvement
skill, hand it the edits file instead: it holds everything that skill needs. After applying, run the project's
guarding tests if the user wants that; say so if you did not.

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
