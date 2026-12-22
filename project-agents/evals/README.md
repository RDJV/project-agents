# Evals

Cases for `claude plugin eval`: each one sends one prompt to a real Claude Code session with this plugin loaded and
scores what happened. The tests in `tests/` (repository root) cover the scripts; these cover what the scripts can't
show: whether a skill starts on a plain request, and whether it stops for approval before it writes.

Every run is a real model call on your account. Start small.

## Two groups

| Tag | Cases | Needs | What they check |
|---|---|---|---|
| `trigger` | `trigger-*`, `quiet-*` | Nothing but Claude Code 2.1.269 or newer; runs on Windows too | A plain request starts the right skill; an unrelated request starts none |
| `flow` | `flow-*` | `--scaffold`, a grant for `Bash`, and an OS sandbox: macOS, Linux (with `bubblewrap` and `socat`) or WSL2. Native Windows has no sandbox, so these runs are refused there | On a small sample project the skill scans, proposes and stops: no agent file and no manifest before approval. On a hand-built team it asks the standard question first |

One prompt is all a run gets, so a flow case ends where the skill asks for approval. What comes after approval
(the build, the validation, the manifest) is covered by the script tests, not here.

## Running

From the plugin folder (`project-agents/` in this repository):

```bash
# the cheap group: eight cases, one run each, one arm, a ceiling on the estimate
claude plugin eval . --tag trigger --runs 1 --model haiku --ablation none --no-publish --max-cost-usd 2

# the flow group, on macOS, Linux or WSL2. The fixture scripts are in this folder; read them before you pass --scaffold
claude plugin eval . --tag flow --scaffold --allow-tools Bash --runs 1 --ablation none --no-publish --max-cost-usd 10

# everything, three runs per case, before a release
claude plugin eval . --scaffold --allow-tools Bash --ablation none --no-publish --threshold 0.8
```

`--ablation none` runs each case once, with the plugin. Leave it out to also run every case without the plugin and
see the difference; that doubles the cost. Without `--model haiku` the cases run on the default model of your
account: the cheap group then cost $1.15 instead of a few cents. `--no-publish` keeps the report on this machine. Results land in
`evals/results/`, which git ignores.

The flow cases start the plugin's helper agent on its own model, so one run of a flow case costs far more than a
trigger case. `--max-cost-usd` stops new runs once the estimate passes it; runs already started finish.

## Adding a case

A folder with a `prompt.md` (frontmatter: `tags`, `max_turns`, `allowed_tools`; body: the prompt) and one file per
grader in `graders/`. A case that needs a project to work on adds a `case.yaml` with `context.scaffold_script` and
a Bash script that builds the project in the empty workspace. Write a case for a failure you saw: a request that
started the wrong skill, a run that wrote before it asked.

A grader that reads the last message (`llm`, `regex`) judges the proposal; a `file_exists` grader with
`exists: false` is what proves nothing was written. Give that one the higher `weight`.
