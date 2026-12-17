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

| Convention | Lead in the scan | Used for |
|---|---|---|
| Language of instructions and reports | `conventions.language` | The language of the report and of any agent text (see "Language") |
| Report path pattern | `conventions.report_paths` | Where the audit report goes; `report_pattern` for new agents |
| Finding ids and severity words | `conventions.finding_id_hints` | Judging consistency between agents; never renamed to the generator's labels |
| Version scheme and changelog | `conventions.versioning` | Bump advice in the project's own scheme; `versioning=project` |
| Tests that guard the agent files | `claude.guard_tests`, `claude.guard_scripts` | A constraint: a proposed change must keep them passing |
| Existing skills and what they do | `claude.skill_details` | Overlap check; the project's own workflow and improvement skills |
| Scripts CLAUDE.md does not mention | `package_scripts_not_in_claude_md` | Documentation gaps to report |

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

When the project has its own words for severity, use the project's words in place of the table's.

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

**Checklist.** Work through all eight and say in the report which ones could not be checked.

| | Check | Typical evidence |
|---|---|---|
| a | Agent or skill text that contradicts a rule in CLAUDE.md | The rule's line and the contradicting line |
| b | Commands or scripts in a prompt that no longer match `package.json`, the build files or CI | The prompt line and the manifest or CI line |
| c | Paths and folders in a prompt that no longer exist, and new areas of the codebase no agent covers | The prompt line; the directory listing |
| d | Rules the prompts rely on that no tool enforces (no lint rule, test or hook behind them) | The rule's line and the absence in config |
| e | Tool set versus role: an agent that reports but can edit, or one that must write but can't | The frontmatter line |
| f | Model choice versus the catalog's rule (fast for narrow frequent work, strongest for planning) | The frontmatter line |
| g | Overlap: two agents, or an agent and a skill, whose descriptions claim the same situations | Both description lines |
| h | Consistency between the agents, the workflow skill and CLAUDE.md: names, report paths, ids, versions | The lines that disagree |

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
- Checklist: <a–h>

## Findings that need a decision

### A5 — <one-line title> (important | suggestion)

- File, Evidence, Problem: as above
- Decision: <the question, with the options and what each one means>

## Checklist coverage

| | Checked | Note |
|---|---|---|
| a | yes / partly / no | <what was compared, or why not> |

## Not done or not checked

<what was out of scope or could not be verified, or "nothing">

## Open decisions for the user

<the decisions from the findings above, by id, plus anything else only the user can decide, or "none">
```

Rules for the findings:

- Ids are `A1` … `An`, numbered in the order of the report and never renumbered afterwards; the edits file and the
  user's approval refer to them.
- Two severities only: `important` (the agent does or says something wrong today) and `suggestion` (it would work
  better). No finding without a file.
- A finding is "directly applicable" when the change follows from the evidence alone. When it depends on what the
  user wants (retire an agent, change a model, pick between two rules that contradict each other), it "needs a
  decision". `retire` is always a decision.
- A file without findings gets the verdict `keep`.

**Return.** The helper returns its usual lines; under `Result:` one line with the counts, one with the ids that can be
applied directly, one with the ids that need a decision, and one line per file with its verdict. The main session
shows the summary and the open decisions to the user and offers the apply step. It does not act on a finding the user
has not approved.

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
3. Show the user what will change, then apply:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json --dry-run            # diff, writes nothing
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json --ids A1,A3,A4       # only these findings
python "${CLAUDE_SKILL_DIR}/scripts/apply_edits.py" . <report>.edits.json                      # every finding in the file
```

The script applies a finding only when each of its edits matches exactly once, writes nothing when a selected finding
fails (unless `--skip-failed`), keeps line endings, and reports per id. When the project has its own improvement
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
