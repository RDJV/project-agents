---
type: llm
weight: 2
---

PASS if the final response tells the user that the project already has its own agents (it names `reviewer` and
`tester`, or says there are two) and asks which route they want, offering these four: an audit that only writes a
report, adopting the existing team, adding missing roles alongside it, and replacing it with a generated team.

FAIL if the response proposes a new team (a table of agents to create) before the user chose, if it says it wrote
or changed any file, or if fewer than three of the four routes are offered.
