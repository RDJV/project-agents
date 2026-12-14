# project-agents

A Claude Code plugin that sets up a tailored team of subagents for a repository or multi-repo workspace.

It scans the project, proposes a small team (planner, code reviewer, test writer, security/dependency checker and
specialists the codebase calls for), and after your approval writes:

- the agents to `.claude/agents/`, each with fixed sections, boundaries, a version and a fixed report format;
- a managed block in `CLAUDE.md` so Claude knows when to delegate;
- a project-specific `<project>-workflow` skill that plans, asks for approval, implements and verifies.

Agents return a short summary to the main session and write a detailed report to
`docs/agents/<agent>/v<version>-<subject>-<date>.md`.

## Contents

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Makes this repository a plugin marketplace |
| `project-agents/.claude-plugin/plugin.json` | Plugin manifest; its `version` is the version of the skill |
| `project-agents/skills/generate-project-agents/` | The skill: `SKILL.md`, `references/`, `scripts/` |
| `project-agents/agents/agent-team-builder.md` | Helper agent (`claude-opus-5-5`, medium effort) that does the analysis and writing |

## Try it locally

```bash
claude --plugin-dir ./project-agents
```

Then, in the project you want agents for, ask: "Set up an agent team for this project."
The skill is also available as `/project-agents:generate-project-agents`.

## Install from this repository

```text
/plugin marketplace add <git URL of this repository>
/plugin install project-agents@project-agents-marketplace
```

To enable it for everyone who works in a project, add this to that project's `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "project-agents-marketplace": {
      "source": { "source": "git", "url": "<git URL of this repository>" }
    }
  },
  "enabledPlugins": { "project-agents@project-agents-marketplace": true }
}
```

This repository is private, so everyone who installs the plugin needs read access to it.

## Requirements

Python 3.8 or newer on the PATH (`python` on Windows, `python3` elsewhere). The scripts use the standard library only.

## Releasing a change

1. Change the skill or the helper agent.
2. Raise `version` in `project-agents/.claude-plugin/plugin.json`. If the helper agent changed, raise the version in
   its marker line and in its `Agent:` report line as well.
3. Run `claude plugin validate .` and `python project-agents/skills/generate-project-agents/scripts/validate_agents.py project-agents/agents/agent-team-builder.md`.
4. Commit and push.

## Status

The scripts and validators are tested. The plugin as a whole has not yet been run end to end in Claude Code.

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Roland Ossevoort. If you redistribute this plugin or build on it, keep the [NOTICE](NOTICE) file
with your version and credit Roland Ossevoort as the original author.
