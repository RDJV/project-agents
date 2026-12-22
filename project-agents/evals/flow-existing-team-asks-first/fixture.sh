#!/usr/bin/env bash
# A project with a hand-built team of two agents: no marker of the generator, no manifest.
set -euo pipefail
mkdir -p src .claude/agents
cat > package.json <<'JSON'
{ "name": "parcel-tracker", "version": "0.3.0", "private": true, "scripts": { "test": "vitest run" } }
JSON
cat > src/status.ts <<'TS'
export const statuses = ["registered", "in-transit", "delivered"] as const;
TS
cat > CLAUDE.md <<'MD'
# parcel-tracker

Tracks the status of parcels. Run `npm run test` before every commit.

## Agents

- `reviewer` checks every change before it is committed.
- `tester` writes the tests.
MD
cat > .claude/agents/reviewer.md <<'MD'
---
name: reviewer
description: Reviews a finished change against the rules in CLAUDE.md before it is committed.
tools: Read, Grep, Glob, Bash
model: sonnet
---

You review changes in parcel-tracker. Version: 1.2

Read the diff with `git diff`, compare it with CLAUDE.md, and report findings as R1, R2 and so on.
MD
cat > .claude/agents/tester.md <<'MD'
---
name: tester
description: Writes and runs tests for changed behaviour.
tools: Read, Grep, Glob, Edit, Write, Bash
model: sonnet
---

You write tests for parcel-tracker with vitest. Version: 1.0

Run `npm run test` and report what failed.
MD
git init -q .
git add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "initial"
