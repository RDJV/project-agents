"""Project fixtures for the script tests, built in a temporary directory.

They are built by code instead of being checked in as folders, so this repository never contains a nested
`.claude/` directory or a second package.json that tools could mistake for part of the plugin.
"""
from __future__ import annotations

import json
from pathlib import Path


def write(root: Path, rel: str, text: str, newline: str = "\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


DUTCH_AGENTS = {
    "planner": ("opus", "Read, Grep, Glob, Bash, Write", "P",
                "Gebruik deze agent voordat een ticket of feature wordt gebouwd die meer is dan een kleine wijziging."),
    "reviewer": ("haiku", "Read, Grep, Glob, Bash, Write", "R",
                 "Gebruik deze agent nadat code is gewijzigd en voordat er wordt gecommit."),
    "tester": ("sonnet", "Read, Grep, Glob, Edit, Write, Bash", "T",
               "Gebruik deze agent wanneer gedrag verandert en er tests bij moeten of aangepast moeten worden."),
    "security": ("sonnet", "Read, Grep, Glob, Bash, Write", "S",
                 "Gebruik deze agent wanneer afhankelijkheden wijzigen of de reviewer gevoelige code meldt."),
    "explorer": ("haiku", "Read, Grep, Glob", "E",
                 "Gebruik deze agent om breed in de codebase te zoeken voordat er een plan wordt gemaakt."),
    "prijs-specialist": ("sonnet", "Read, Grep, Glob, Edit, Write, Bash", "K",
                         "Gebruik deze agent bij elke wijziging aan de prijsberekening of de btw-regels."),
}

DUTCH_SKILLS = {
    "bouw": "Werkwijze van dit project: maakt een plan, vraagt akkoord, bouwt en controleert met de agents.",
    "retro": "Verbetert de agents en skills van dit project op basis van wat er in de laatste taak misging.",
    "release": "Maakt een release: versie ophogen, changelog bijwerken en de build controleren.",
    "db": "Helpt bij het maken en nalopen van een databasemigratie met drizzle.",
}


def dutch_agent(name: str, model: str, tools: str, prefix: str, description: str) -> str:
    return f"""---
name: {name}
description: >-
  {description}
tools: {tools}
model: {model}
---

Versie: {name} 1.2

Je bent de {name} van dit project. Je doet alleen het werk dat bij deze rol hoort en je wijzigt geen bestanden
die niet van jou zijn. Lees altijd eerst CLAUDE.md, want de afspraken daarin gaan voor.

## Werkwijze

1. Lees CLAUDE.md en de bestanden die bij de taak horen.
2. Controleer met `npm run lint` en `npm run test` of het werk nog klopt.
3. Schrijf je rapport naar `docs/{name}/YYYY-MM-DD-<onderwerp>.md` en geef een korte samenvatting terug.

## Bevindingen

Nummer elke bevinding als {prefix}1, {prefix}2 enzovoort, met de ernst erbij: blokkerend, belangrijk of suggestie.
Een bevinding zonder bestand en regelnummer telt niet mee. Meld ook wat je niet hebt kunnen nakijken.

## Grenzen

- Je commit en pusht nooit; dat doet de hoofdsessie.
- Je wijzigt alleen wat bij deze taak hoort, en je raadt niet als er informatie ontbreekt.
"""


def dutch_team(root: Path) -> Path:
    """A TypeScript/React app with a hand-built Dutch team of six agents and four skills, and no manifest."""
    write(root, "package.json", json.dumps({
        "name": "kassa-app", "version": "0.3.0",
        "scripts": {
            "dev": "vite", "build": "tsc -b && vite build", "test": "vitest run", "lint": "eslint .",
            "typecheck": "tsc --noEmit", "db:generate": "drizzle-kit generate", "db:migrate": "drizzle-kit migrate",
            "check:agents": "vitest run tests/agents.test.ts",
        },
        "dependencies": {"react": "^19.0.0", "react-dom": "^19.0.0", "drizzle-orm": "^0.36.0"},
        "devDependencies": {"typescript": "^5.6.0", "vite": "^6.0.0", "vitest": "^2.1.0", "eslint": "^9.0.0",
                            "drizzle-kit": "^0.28.0"},
    }, indent=2) + "\n")
    write(root, "package-lock.json", "{}\n")
    write(root, "drizzle.config.ts",
          'import { defineConfig } from "drizzle-kit";\n\nexport default defineConfig({\n'
          '  schema: "./src/db/schema.ts",\n  out: "./drizzle",\n  dialect: "postgresql",\n});\n')
    for i in range(7):
        write(root, f"drizzle/{i:04d}_stap_{i}.sql", f"ALTER TABLE bon ADD COLUMN kolom_{i} text;\n")
    write(root, "drizzle/meta/_journal.json", '{"entries": []}\n')
    write(root, "src/App.tsx", "export function App() {\n  return <main>Kassa</main>;\n}\n")
    write(root, "src/db/schema.ts", "export const bon = {};\n")
    write(root, "tests/agents.test.ts",
          'import { readdirSync, readFileSync } from "node:fs";\nimport { expect, test } from "vitest";\n\n'
          'test("elke agent heeft een versieregel", () => {\n'
          '  for (const file of readdirSync(".claude/agents")) {\n'
          '    expect(readFileSync(`.claude/agents/${file}`, "utf8")).toMatch(/^Versie: \\S+ \\d+\\.\\d+$/m);\n'
          "  }\n});\n")
    write(root, "tests/prijs.test.ts", 'import { test } from "vitest";\n\ntest("btw", () => {});\n')
    write(root, "CLAUDE.md", """# Kassa-app

Dit is de kassa-app van de winkel. De app is gebouwd met React en TypeScript en gebruikt drizzle voor de database.

## Afspraken voor agents

- Elke agent schrijft zijn rapport naar `docs/<agent-name>/YYYY-MM-DD-<onderwerp>.md` en geeft alleen een korte
  samenvatting terug aan de hoofdsessie.
- Bevindingen krijgen een vast nummer per agent: R1 voor de reviewer, T1 voor de tester, S1 voor security en E1
  voor de explorer. De ernst is blokkerend, belangrijk of suggestie.
- Elke agent heeft een regel `Versie: <naam> X.Y`. Bij elke wijziging gaat het nummer omhoog en komt er een regel
  bij in `.claude/CHANGELOG.md`. De test in `tests/agents.test.ts` bewaakt dit.
- Voor het bouwen van een ticket gebruik je altijd de skill /bouw, en na afloop /retro als er iets niet goed ging.

## Commando's

Gebruik `npm run test` voor de tests, `npm run lint` voor de linter en `npm run build` voor de build.
""")
    for name, (model, tools, prefix, description) in DUTCH_AGENTS.items():
        write(root, f".claude/agents/{name}.md", dutch_agent(name, model, tools, prefix, description))
    for name, description in DUTCH_SKILLS.items():
        write(root, f".claude/skills/{name}/SKILL.md",
              f"---\nname: {name}\ndescription: >-\n  {description}\n---\n\n# {name}\n\n"
              "Volg de stappen hieronder en vraag altijd eerst akkoord aan de gebruiker voordat je iets wijzigt.\n")
    write(root, ".claude/CHANGELOG.md", "# Changelog agents en skills\n\n- reviewer 1.2: checklist aangescherpt\n")
    return root


def generated_agent(name: str = "code-reviewer", version: str = "1.0.0",
                    report_path: str | None = None, skill: str = "1.5.0") -> str:
    """A report-only agent that satisfies the generator contract."""
    report_path = report_path or f"docs/agents/{name}/v{version}-<subject>-<date>.md"
    return f"""---
name: {name}
description: >-
  Use proactively after code in this project has been written or changed, before committing. Reviews the diff
  against the plan and the CLAUDE.md conventions and returns only the findings that matter.
tools: Read, Grep, Glob, Bash, Write
model: haiku
effort: medium
color: blue
---
<!-- generate-project-agents: agent={name} version={version} skill={skill} -->

You review changes in this project. You do not change code; the only file you create is your report.

## Context

### Project

TypeScript and React, built with Vite. Tests: `npm run test`. Lint: `npm run lint`.

## How to work

1. Read CLAUDE.md in the project root before anything else; its conventions override your defaults.
2. Read the diff with `git diff` and compare it with the plan.
3. Write your detailed report to `{report_path}` (see "Report file" for the
   name and the template), then return the short summary from "Output" with the path on the `Report:` line.

### Report file

`<subject>` is the ticket key or a short topic; `<date>` is `YYYY-MM-DD`. Never overwrite an earlier report.

## Output

```
Agent: {name} v{version}
Status: done | blocked | needs decision
Report: <path of the report file>
Verdict: approve | changes required
Security-sensitive: yes | no
Blocking:
- <file:line> <problem>
```

## Boundaries

- Do only the task you were given. If it needs more than that, stop and report `Scope: larger than planned`.
- Never commit, push, merge, tag or open a merge request. Leave version control to the main session.
- Don't guess. If information is missing, stop and report `Status: blocked` with the exact question.
- Report only what you did and verified. Mark anything you did not check as not checked.
- Never overwrite or edit an earlier report. Each task gets a new report file.
- The only file you create is your report. You change nothing else. Bash is for these read-only commands only:
  `git diff`, `git log`, `git status`.
"""
