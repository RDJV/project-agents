#!/usr/bin/env bash
# A small TypeScript project with tests, lint and CI: enough evidence for a planner, a reviewer and a test writer.
set -euo pipefail
mkdir -p src tests .github/workflows
cat > package.json <<'JSON'
{
  "name": "parcel-tracker",
  "version": "0.3.0",
  "private": true,
  "scripts": {
    "build": "tsc -p .",
    "test": "vitest run",
    "lint": "eslint src tests"
  },
  "devDependencies": { "typescript": "^5.6.0", "vitest": "^2.1.0", "eslint": "^9.12.0" }
}
JSON
cat > tsconfig.json <<'JSON'
{ "compilerOptions": { "target": "ES2022", "module": "NodeNext", "strict": true, "outDir": "dist" }, "include": ["src"] }
JSON
cat > src/status.ts <<'TS'
export type Status = "registered" | "in-transit" | "delivered";

export function next(status: Status): Status {
  if (status === "registered") return "in-transit";
  return "delivered";
}
TS
cat > tests/status.test.ts <<'TS'
import { expect, test } from "vitest";
import { next } from "../src/status";

test("a registered parcel goes in transit", () => {
  expect(next("registered")).toBe("in-transit");
});
TS
cat > .github/workflows/ci.yml <<'YAML'
name: ci
on: [push]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run lint
      - run: npm run test
YAML
cat > README.md <<'MD'
# parcel-tracker

Tracks the status of parcels. `npm run test` runs the tests, `npm run lint` the linter.
MD
git init -q .
git add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "initial"
