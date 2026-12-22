#!/usr/bin/env python3
"""The state of a project's agent team on one screen, and the one line a session start may show.

Usage:
    python team_status.py [ROOT]            # readable summary: the team, its version, what it loads, the next step
    python team_status.py [ROOT] --json     # the same facts as JSON
    python team_status.py --hook            # for the plugin's SessionStart hook: reads the hook's JSON on stdin and
                                            #   prints a notice only when the team is older than the plugin in a
                                            #   way that changes its files; silent and exit 0 in every other case
    python team_status.py --hook --unless python3
                                            # the hook's second try, under the other name Python goes by: silent
                                            #   when `python3` runs, because the first try then gave the notice

Writes nothing. The summary reads the manifest, the agent files and the instruction files that load into every
agent start; it runs no other program. The hook form reads only the manifest and the plugin's changelog, so a
session start pays for a short Python start and nothing else; only the second try, and only when a notice is due,
asks the other interpreter for its version. A project turns the notice off with
`manifest.py setting . update_notice=never`. Standard library only.

The hook command tries `python3` and then `python`, as two statements and not with `||`, because Windows
PowerShell 5.1, which runs hooks where Git Bash is absent, does not know `||`. `--unless` keeps the second try from
repeating the notice on a machine that has both names.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_mod  # noqa: E402
from _paths import norm_path, utf8_stdio  # noqa: E402

SECTION_RE = re.compile(r"^## (\d+\.\d+\.\d+)[^\n]*\n(.*?)(?=^## \d|\Z)", re.M | re.S)
HEAVY_FACTOR = 2        # an agent start that loads more than this many times the median prompt
LONG_CLAUDE_MD = 200    # lines


def as_tuple(version: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def team_change_versions(changelog: Path | None = None) -> list[str]:
    """The plugin versions whose "Generated teams" part of the changelog lists changes, newest first. A
    version that says in a sentence that nothing changes has no list items and is left out."""
    try:
        text = (changelog or manifest_mod.CHANGELOG).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for m in SECTION_RE.finditer(text):
        part = m.group(2).split("### Generated teams", 1)
        body = part[1].split("\n### ", 1)[0] if len(part) > 1 else ""
        if re.search(r"^- ", body, flags=re.M):
            out.append(m.group(1))
    return sorted(out, key=as_tuple, reverse=True)


def version_facts(data: dict, changelog: Path | None = None) -> dict:
    """Where the team stands against the installed plugin. `behind` lists the versions since the team's own
    that change the files of a generated team: those are the ones `improve-agents` has work for."""
    version, source = manifest_mod.team_version(data)
    plugin = manifest_mod.SKILL_VERSION
    behind = []
    if version:
        behind = [v for v in reversed(team_change_versions(changelog))      # oldest first: the order to read them in
                  if as_tuple(version) < as_tuple(v) <= as_tuple(plugin)]
    return {"team_version": version, "team_version_source": source, "plugin_version": plugin,
            "behind": behind, "up_to_date": source == "recorded" and version == plugin}


def find_root(start: Path) -> Path | None:
    """The folder with the manifest: the start folder or a parent, no further up than the repository root,
    which is as far as Claude Code looks for `.claude/agents/`."""
    folder = start.resolve()
    for candidate in (folder, *folder.parents):
        if (candidate / manifest_mod.MANIFEST).is_file():
            return candidate
        if (candidate / ".git").exists():
            return None
    return None


def runs_this_script(name: str) -> bool:
    """Whether the interpreter called `name` exists and is new enough for this script.

    On Windows the name can be the Microsoft Store placeholder, which exists and runs nothing: so ask it."""
    found = shutil.which(name)
    if not found:
        return False
    try:
        done = subprocess.run([found, "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def hook(unless: str | None = None) -> int:
    """One notice at session start, and only when there is something to do. Never fails a session.

    `unless` names the interpreter the hook command tried before this one."""
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
        start = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        root = find_root(norm_path(start))
        if root is None:
            return 0
        data = manifest_mod.load(root)
        if data["settings"].get("update_notice") == "never" or not data["files"]:
            return 0
        facts = version_facts(data)
        if not facts["behind"]:
            return 0
        if unless and runs_this_script(unless):   # asked last: most session starts have no notice to repeat
            return 0
        older = " or older" if facts["team_version_source"] == "legacy" else ""
        count = len(facts["behind"])
        message = (f"project-agents: this project's agent team matches plugin {facts['team_version']}{older}; "
                   f"the installed plugin is {facts['plugin_version']}, and {count} release"
                   f"{'s' if count != 1 else ''} since changed what a team gets ({', '.join(facts['behind'])}). "
                   f"Run /project-agents:improve-agents to see the changes; nothing is written before you "
                   f"approve. Type /project-agents:status for the whole picture.")
        # systemMessage is shown to the user and adds nothing to the model's context
        print(json.dumps({"systemMessage": message}))
    except Exception:   # noqa: BLE001  a status line is never worth a broken session start
        pass
    return 0


def collect(root: Path) -> dict:
    """Every fact the summary shows. Reads files under root only."""
    import agent_models   # here, not at the top: the hook form must stay light
    import scan_project

    model_facts = agent_models.load_knowledge()["facts"]

    data = manifest_mod.load(root)
    has_manifest = (root / manifest_mod.MANIFEST).is_file()
    state = manifest_mod.team_state(root, data)
    agent_details, skill_details, _ = scan_project.claude_details(root, root / ".claude" / "agents",
                                                                  root / ".claude" / "skills")
    agents = []
    for a in agent_details:
        path = a["file"]
        recorded = data["files"].get(path)
        if recorded is not None:
            owner = "unchanged" if manifest_mod.file_hash(root / path) == recorded else "edited by you"
        elif a["generated"]:
            owner = "generated, not recorded"
        else:
            owner = "adopted" if path in data["adopted"] else "yours"
        agents.append({"name": a["name"], "file": path, "version": a["version"], "model": a["model"],
                       "effort": a["effort"], "state": owner, "omit_claude_md": a["omit_claude_md"]})
    missing = sorted(p for p in data["files"] if not (root / p).exists())
    skills = []
    for path, recorded in sorted(data["files"].items()):
        if path.startswith(".claude/skills/") and (root / path).exists():
            skills.append({"file": path, "state": "unchanged" if manifest_mod.file_hash(root / path) == recorded
                           else "edited by you"})
    blocks = {}
    for path in sorted(set(data["blocks"]) | {"CLAUDE.md"}):
        now = manifest_mod.block_hash(root / path)
        recorded = data["blocks"].get(path)
        if now is None and recorded is None:
            continue
        blocks[path] = ("missing" if now is None else "not recorded" if recorded is None
                        else "unchanged" if now == recorded else "edited")
    claude_md = root / "CLAUDE.md"
    lines = len(scan_project.read_text(claude_md).splitlines()) if claude_md.is_file() else 0
    loaded = scan_project.always_loaded(root, agent_details)
    reports = scan_project.report_stats(root, [a["name"] for a in agent_details])
    settings = {k: v for k, v in data["settings"].items()
                if not (k == "report_dir" and v == manifest_mod.DEFAULT_REPORT_DIR)}
    facts = {
        "root": root.resolve().as_posix(), "has_manifest": has_manifest, "team_state": state,
        "version": version_facts(data), "agents": agents, "missing": missing, "workflow_skills": skills,
        "blocks": blocks, "claude_md_lines": lines,
        "start_load": {"chars": loaded["chars"], "agents_loading": loaded["agents_loading"],
                       "times_median_agent_prompt": loaded["times_median_agent_prompt"],
                       "largest": [f["file"] for f in loaded["files"][:3]]},
        "reports": {"files": sum(r["count"] for r in reports.values()),
                    "dir": data["settings"].get("report_pattern") or data["settings"].get("report_dir")},
        "settings": settings, "decisions": data["decisions"],
        # by the model facts this plugin version ships with; an alias such as opus is never outdated
        "outdated_models": {a["name"]: a["model"] for a in agents if agent_models.outdated(a["model"], model_facts)},
    }
    facts["next_steps"] = next_steps(facts)
    return facts


def next_steps(facts: dict) -> list[str]:
    """What to do now, most useful first. Each line names the command and the reason."""
    state, version, steps = facts["team_state"], facts["version"], []
    if state == "none":
        return ["/project-agents:generate-project-agents: there is no agent team here yet. It scans the project "
                "and shows a proposal; nothing is written before you approve."]
    if state == "unmanaged" and facts["settings"].get("team_mode") == "audit-only":
        steps.append('Ask "Audit the agent team of this project" for another look: you chose to keep this team as it '
                     "is, so a run offers an audit and changes nothing else.")
    elif state == "unmanaged":
        steps.append('Ask "Audit the agent team of this project": the team is hand-built and the plugin has never '
                     "looked at it. An audit writes one report and nothing else.")
    if version["behind"]:
        older = " or older" if version["team_version_source"] == "legacy" else ""
        steps.append(f"/project-agents:improve-agents: the team matches plugin {version['team_version']}{older}, and "
                     f"plugin {', '.join(version['behind'])} changed what a team gets. It shows a diff first.")
    elif state in ("generated", "mixed") and version["team_version_source"] == "unknown":
        steps.append("/project-agents:improve-agents: the manifest does not say which plugin version the team "
                     "matches, so it compares every file with the current templates.")
    if facts["outdated_models"]:
        named = ", ".join(f"{name} ({model})" for name, model in facts["outdated_models"].items())
        steps.append(f"/project-agents:choose-models: {named} runs on a fixed older model. It shows what is new, gives "
                     "advice per agent and lets you choose.")
    if facts["missing"]:
        steps.append("/project-agents:generate-project-agents: " + ", ".join(facts["missing"]) + " was generated and "
                     "is gone. A refresh asks once whether it should stay gone.")
    not_recorded = [a["name"] for a in facts["agents"] if a["state"] == "generated, not recorded"]
    if not_recorded:
        steps.append("/project-agents:generate-project-agents: " + ", ".join(not_recorded) + " carries the "
                     "generator's marker but is not in the manifest. A refresh records it.")
    load = facts["start_load"]
    factor = load["times_median_agent_prompt"]
    if factor is not None and (factor > HEAVY_FACTOR or facts["claude_md_lines"] > LONG_CLAUDE_MD):
        steps.append(f"/project-agents:streamline-agents: every agent start loads {load['chars']:,} characters of "
                     f"instructions, {factor} times the median agent prompt. It measures first and says when a "
                     f"cheaper step is enough.")
    if not steps:
        steps.append('Nothing to do. After a task that needed corrections, ask "Run a retro on this session": it '
                     "turns what went wrong into at most five proposed changes to the agents.")
    return steps


def render(facts: dict) -> str:
    version, agents, out = facts["version"], facts["agents"], []
    out.append(f"Agent team in {facts['root']}")
    counts = {}
    for a in agents:
        counts[a["state"]] = counts.get(a["state"], 0) + 1
    detail = ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
    meaning = {"none": "no agents", "unmanaged": "hand-built, never registered with the plugin",
               "adopted": "hand-built, registered as yours", "generated": "generated by the plugin",
               "mixed": "generated agents next to hand-built ones"}[facts["team_state"]]
    if facts["team_state"] == "unmanaged" and facts["settings"].get("team_mode") == "audit-only":
        meaning = "hand-built; you chose audit only"
    out.append(f"  State:    {facts['team_state']} ({meaning})" + (f": {len(agents)} agents, {detail}" if agents else ""))
    if version["team_version"]:
        older = " or older" if version["team_version_source"] == "legacy" else ""
        line = f"  Version:  the team matches plugin {version['team_version']}{older}; installed is {version['plugin_version']}"
        if version["behind"]:
            line += f". Changed for teams since: {', '.join(version['behind'])}"
        elif not version["up_to_date"]:
            line += ". No release since changed what a team gets"
        out.append(line)
    else:
        out.append(f"  Version:  no team version recorded; installed plugin is {version['plugin_version']}")
    if agents:
        out.append("  Agents:")
        width = max(len(a["name"]) for a in agents)
        for a in agents:
            ver = f"v{a['version']}" if a["version"] else "-"
            model = "/".join(str(x) for x in (a["model"], a["effort"]) if x) or "model not set"
            out.append(f"    {a['name']:<{width}}  {ver:<8}  {model:<16}  {a['state']}")
    for skill in facts["workflow_skills"]:
        out.append(f"  Workflow: {skill['file']} ({skill['state']})")
    for path, state in facts["blocks"].items():
        out.append(f"  Block:    {path} ({state})")
    for path in facts["missing"]:
        out.append(f"  Missing:  {path} (generated, then deleted)")
    load = facts["start_load"]
    if agents and load["chars"]:
        factor = load["times_median_agent_prompt"]
        line = f"  Start:    {load['chars']:,} characters of instructions load into an agent start ({load['agents_loading']} agents)"
        if factor is not None:
            line += f", {factor} times the median agent prompt"
        out.append(line)
        if facts["claude_md_lines"] > LONG_CLAUDE_MD:
            out.append(f"            CLAUDE.md has {facts['claude_md_lines']} lines; it loads into the main session too")
    if facts["reports"]["files"]:
        count = facts["reports"]["files"]
        out.append(f"  Reports:  {count} file{'s' if count != 1 else ''} under {facts['reports']['dir']}")
    choices = [f"{k}={v}" for k, v in sorted(facts["settings"].items())]
    choices += [f"no {name} ({why})" for name, why in sorted(facts["decisions"]["rejected"].items())]
    choices += [f"{name}: " + " ".join(f"{k}={v}" for k, v in sorted(values.items()))
                for name, values in sorted(facts["decisions"]["overrides"].items())]
    if choices:
        out.append("  Choices:  " + "; ".join(choices))
    out.append("Next:")
    out += [f"  - {step}" for step in facts["next_steps"]]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if "--hook" in argv:
        rest = argv[argv.index("--unless") + 1:] if "--unless" in argv else []
        return hook(unless=rest[0] if rest else None)
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    paths = [a for a in argv if not a.startswith("--")]
    unknown = [a for a in argv if a.startswith("--") and a != "--json"]
    if unknown or len(paths) > 1:
        print(__doc__)
        return 2
    root = norm_path(paths[0] if paths else ".")
    if not root.is_dir():
        print(f"error: {root} is not a folder")
        return 1
    start = root
    root = find_root(root) or root
    facts = collect(root)
    if root.resolve() != start.resolve():
        facts["note"] = f"The team lives in {root.resolve().as_posix()}, above the folder you asked about."
    if "--json" in argv:
        print(json.dumps(facts, indent=2))
    else:
        print(render(facts))
        if "note" in facts:
            print(facts["note"])
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
