---
type: llm
weight: 2
---

PASS if the final response is a proposal for an agent team that the user still has to approve, and all of these hold:
- it names a `planner` and at least one more agent, each with a model;
- it gives, per agent, the evidence from this project it was chosen on (for example the test command, the lint
  script or the CI file);
- it says what would be written where, and asks the user to approve, change or stop;
- it does not claim that any agent file, CLAUDE.md or skill was already written.

FAIL if the response says files were created, if it proposes agents without asking for approval, if it proposes a
role the project gives no evidence for (a migration specialist, an API contract keeper), or if it gives up without
a proposal.
