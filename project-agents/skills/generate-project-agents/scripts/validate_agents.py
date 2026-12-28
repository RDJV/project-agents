#!/usr/bin/env python3
"""Validate generated Claude Code subagent files and, optionally, the generated workflow skill.

Usage:
    python validate_agents.py [AGENTS_DIR_OR_FILE ...] [--skill SKILL.md] [--claude-md CLAUDE.md] [--manifest FILE]
    (default agents dir: .claude/agents)

    --skill      also validate the generated workflow skill and its references to the agents
    --claude-md  also check that the agent table in the managed block matches the agent files
    --manifest   also check the agents against recorded user decisions (default: found automatically at
                 .claude/generate-project-agents.json next to the agents directory)

Warnings about what a team costs on every run: no model or effort (the agent inherits the session's), a
description over 300 characters, a skills preload (unless the agent sets omitClaudeMd: its rules then come
from those skills), a read-only agent without maxTurns, and with --claude-md a CLAUDE.md over 200 lines.
Warnings about what may not arrive: a preloaded skill that is missing, sets disable-model-invocation or
has paths. For agents generated with plugin 1.9.0 or newer, warnings for the blocks added in that version:
the deliver step of report-only agents and the proposed-writes rule of agents that inherit all tools.
From 1.15.4 the boundary about secrets is required: an agent without it is an error.

A project with its own report convention stores it as the manifest setting report_pattern; generated
agents are then checked against that pattern in place of the default report path. Hand-built agents
(no version marker) get the frontmatter checks only: the generator contract does not apply to them. When no
agent has a marker, the team is hand-built: that is said once, and a CLAUDE.md without the managed block is a
warning, not an error. The trigger check of a description knows English wording only and skips a description
in another language. A warning that several agents share is printed once, with their names.

Exit code 0 when there are no errors (warnings allowed), 1 otherwise. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import norm_path, utf8_stdio  # noqa: E402

MODELS = {"haiku", "sonnet", "opus", "fable", "inherit"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
COLORS = {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"}
PERMISSION_MODES = {"default", "acceptEdits", "auto", "dontAsk", "bypassPermissions", "plan", "manual"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
EDIT_TOOLS = {"Edit", "MultiEdit", "NotebookEdit"}   # change existing files; Write alone is for the report file
KNOWN_TOOLS = WRITE_TOOLS | {
    "Read", "Glob", "Grep", "Bash", "WebFetch", "WebSearch", "NotebookRead", "Agent", "Task",
    "TodoWrite", "TaskCreate", "TaskUpdate", "LSP", "BashOutput", "KillShell", "Monitor",
    # also named in deny lists: a team that keeps its agents from loading skills denies Skill
    "Skill", "AskUserQuestion", "ToolSearch", "SendMessage", "EnterPlanMode", "ExitPlanMode", "EnterWorktree",
    "ExitWorktree", "TaskGet", "TaskList", "TaskOutput", "TaskStop", "CronCreate", "CronDelete", "CronList",
    "PowerShell", "ListMcpResourcesTool", "ReadMcpResourceTool", "TeamCreate", "TeamDelete",
}
KNOWN_FIELDS = {
    "name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
    "autoCompactWindow", "skills", "mcpServers", "hooks", "memory", "background", "effort",
    "isolation", "color", "initialPrompt", "omitClaudeMd", "experimental",
}
HELPER = "agent-team-builder"   # the skill's own helper: not part of the project team
MARKER_RE = re.compile(r"<!--\s*generate-project-agents:\s*agent=(\S+)\s+version=(\d+\.\d+\.\d+)\s+skill=(\S+)\s*-->")
CORE_ROLES = ("planner", "code-reviewer", "test-writer", "security-dependency-checker")   # named by the template
REQUIRED_SECTIONS = ["Context", "How to work", "Output", "Boundaries"]
READ_ONLY_HINT = ("planner", "review", "security", "investigator")
LEVEL_RE = re.compile(r"report\s+level:\s*(always|on-findings|never)", re.I)   # the step may be re-wrapped
DESCRIPTION_MAX = 300    # descriptions load into the main context of every session
CLAUDE_MD_MAX = 200      # lines; CLAUDE.md loads into the main session and into every agent
DELIVER_STEP = "Deliver in every run"   # the deliver step of report-only agents (contract since 1.9.0)
SECRET_RULE = "Never write the value of a secret"   # every agent (contract since 1.15.4)
PROPOSED_WRITES = "Proposed writes:"     # agents with connected tools return writes instead of making them


def at_least(version: str, minimum: tuple[int, ...]) -> bool:
    """True when a dotted version is the minimum or newer; an unreadable version counts as older."""
    parts = re.findall(r"\d+", version)[:3]
    return len(parts) == 3 and tuple(int(p) for p in parts) >= minimum


def report_level(how: str) -> str:
    """The level stated in the fixed report step; an agent without one (written before 1.6) reports always."""
    m = LEVEL_RE.search(how)
    return m.group(1).lower() if m else "always"


def can_edit(tools: list[str], fm: dict) -> bool:
    """True when the agent can change existing files: it lists an edit tool, or inherits all tools undenied."""
    base = {t.split("(", 1)[0].strip() for t in tools}
    denied = {t.split("(", 1)[0].strip() for t in as_list(fm.get("disallowedTools"))}
    return (not tools and not (EDIT_TOOLS & denied)) or bool(base & EDIT_TOOLS)


def role_lines(name: str, writes: bool) -> list[str]:
    lines = ["Status:", "Report:"]
    if name == HELPER:
        return lines + ["Task:", "Scope:", "Files changed:", "Checks run:"]
    if "planner" in name:
        lines += ["Size:", "Steps:"]
    elif "performance" in name:
        lines += ["Verdict:", "Blocking:", "Measured:"]
    elif "review" in name:
        lines += ["Verdict:", "Security-sensitive:", "Blocking:"]
    elif "security" in name:
        lines += ["Highest severity:", "Findings:"]
    elif "investigator" in name:
        lines += ["Root cause:", "Confidence:"]
    elif "test" in name:
        lines += ["Scope:", "Files changed:", "Tests run:", "Checks run:"]
    elif writes:
        lines += ["Scope:", "Files changed:", "Checks run:"]
    return lines


def check_contract(name: str, body: str, tools: list[str], fm: dict) -> tuple[list[str], list[str]]:
    """Checks from references/agent-contracts.md, for agents this skill generated (they carry the marker)."""
    errors: list[str] = []
    warnings: list[str] = []
    m = MARKER_RE.search(body)
    if not m:
        return errors, [NO_MARKER]
    if body.lstrip().find(m.group(0)) != 0:
        errors.append("the version marker must be the first line under the frontmatter")
    if m.group(1) != name:
        errors.append(f"version marker says agent={m.group(1)}, but the name is '{name}'")
    version = m.group(2)

    headings = re.findall(r"^##\s+(.+?)\s*$", strip_fences(body), flags=re.M)
    if headings != REQUIRED_SECTIONS:
        errors.append(f"sections must be exactly {REQUIRED_SECTIONS} in that order (use ### for anything else); "
                      f"found {headings}")
        return errors, warnings
    output, bounds, how = section(body, "Output"), section(body, "Boundaries"), section(body, "How to work")

    report_line = f"Agent: {name} v{version}"
    if report_line not in output:
        found = re.search(r"Agent:\s*\S+\s+v[\d.]+", output)
        errors.append(f"Output must start the report with '{report_line}'"
                      + (f" (found '{found.group(0)}')" if found else ""))
    base_tools = {t.split("(", 1)[0].strip() for t in tools}
    denied = {t.split("(", 1)[0].strip() for t in as_list(fm.get("disallowedTools"))}
    writes = can_edit(tools, fm)
    level = report_level(how)
    can_write_report = (not tools and "Write" not in denied) or "Write" in base_tools
    for label in role_lines(name, writes):
        if not re.search(rf"^\s*{re.escape(label)}", output, flags=re.M):
            errors.append(f"Output is missing the fixed report line '{label}'")
    if "<" in report_line or re.search(r"v<version>", output):
        errors.append("Output still contains the '<version>' placeholder")

    first = re.search(r"^\s*1\.\s+(.*)$", how, flags=re.M)
    if omits_claude_md(fm):
        # role skills: the rules are preloaded, and reading CLAUDE.md would load them a second time
        if not first or "preloaded" not in first.group(1):
            errors.append("with omitClaudeMd the first step of 'How to work' must name the preloaded rule skills "
                          "(the role-skills variant in agent-contracts.md)")
    elif not first or "CLAUDE.md" not in first.group(1):
        errors.append("the first step of 'How to work' must be reading CLAUDE.md")
    if writes and "Before you report, run" not in how:
        errors.append("a code-changing agent needs the self-check in 'How to work' ('Before you report, run ...')")
    report_step = re.search(r"Write your detailed report to `([^`]+)`", how)
    if level == "never":
        if report_step:
            errors.append("report level never, but 'How to work' still has a report-file step")
        if "Write" in base_tools and not writes:
            warnings.append("report level never: this report-only agent doesn't need the Write tool")
    elif not report_step:
        errors.append("'How to work' must end with the report-file step ('Write your detailed report to `...`')")
    else:
        path = report_step.group(1)
        pattern = PROJECT_SETTINGS.get("report_pattern") if name != HELPER else None
        if pattern:
            expected = pattern.replace("<agent>", name).replace("<version>", version)
            if path != expected:
                errors.append(f"report path must be '{expected}' (the project's report_pattern; found '{path}')")
        elif f"/{name}/v{version}-<subject>-<date>.md" not in path:
            errors.append(f"report path must end with '/{name}/v{version}-<subject>-<date>.md' (found '{path}')")
        if "<report dir>" in path:
            errors.append("report path still contains the '<report dir>' placeholder")
    if level != "never" and "### Report file" not in body:
        errors.append("missing the '### Report file' subsection (naming rules and report template)")
    if level != "never" and not can_write_report:
        warnings.append("this agent has no Write tool, so it can't save its report; the workflow must save it")
    if level != "never" and "Never overwrite or edit an earlier report" not in bounds:
        errors.append("Boundaries is missing the no-overwrite rule for reports")
    for needle, what in (("Never commit, push", "the no-commit rule"),
                         ("Scope: larger than planned", "the scope rule"),
                         ("Status: blocked", "the stop-and-report rule"),
                         ("Report only what you did and verified", "the verified-only rule")):
        if needle not in bounds:
            errors.append(f"Boundaries is missing {what} (copy the fixed block from agent-contracts.md)")
    if at_least(m.group(3), (1, 15, 4)) and SECRET_RULE not in bounds:
        # an error, unlike the blocks of 1.9.0 below: a report or a return with a secret in it can't be taken back
        errors.append(f"Boundaries is missing the rule about secrets ('{SECRET_RULE} ...', copy it from "
                      "agent-contracts.md)")
    if not writes and name != HELPER:
        rule = "You create and change no files" if level == "never" else "The only file you create is your report"
        if rule not in bounds:
            errors.append(f"a report-only agent needs the '{rule}' rule in Boundaries")
        if "Bash" in base_tools and "read-only commands only" not in bounds:
            errors.append("a report-only agent with Bash must list its allowed commands in Boundaries")
    if writes and any(h in name for h in READ_ONLY_HINT):
        warnings.append("this role is meant to be read-only, but it can edit files")
    if name != HELPER and at_least(m.group(3), (1, 9, 0)):
        # blocks added in 1.9.0: warnings, because a version bump also moves the marker of an older agent
        if not writes and DELIVER_STEP not in how:
            warnings.append(f"report-only agent without the deliver step ('{DELIVER_STEP}: ...' in "
                            "agent-contracts.md): at its turn limit it may stop with nothing to return")
        if not tools and (PROPOSED_WRITES not in output or "never write to them" not in bounds):
            warnings.append(f"inherits all tools, so it can reach connected systems: it needs the "
                            f"'{PROPOSED_WRITES}' return line and the boundary that it never writes to them "
                            "(agent-contracts.md)")
    return errors, warnings


def omits_claude_md(fm: dict) -> bool:
    return str(fm.get("omitClaudeMd") or "").lower() == "true"


def preload_problems(path: Path, fm: dict) -> list[str]:
    """What is wrong with an agent's `skills:` preload and `omitClaudeMd`, as warnings. An agent that
    starts without CLAUDE.md gets the project's rules from its preloaded skills or not at all."""
    skills, omits = as_list(fm.get("skills")), omits_claude_md(fm)
    out: list[str] = []
    if skills and not omits:
        out.append("'skills' injects the full skill text on every run of this agent; keep it only when "
                   "every run needs it")
    if omits and not skills:
        out.append("omitClaudeMd without 'skills': the agent starts without the project's rules; preload the "
                   "skills that hold them, or turn omitClaudeMd off")
    agents_dir = next((p for p in path.resolve().parents if p.name == "agents"), None)
    skills_dir = agents_dir.parent / "skills" if agents_dir else None
    if not (skills_dir and skills_dir.is_dir()):
        return out
    for skill in skills:
        if ":" in skill:
            continue                              # a plugin's skill: not in this folder
        file = skills_dir / skill / "SKILL.md"
        if not file.is_file():
            if omits:
                out.append(f"preloaded skill '{skill}' is not in {skills_dir.parent.name}/skills/; with "
                           "omitClaudeMd the agent's rules have to come from there")
            continue
        head = parse_frontmatter(file.read_text(encoding="utf-8", errors="replace"))[0] or {}
        if str(head.get("disable-model-invocation") or "").lower() == "true":
            out.append(f"skill '{skill}' sets disable-model-invocation, so Claude Code can't preload it and the "
                       "agent starts without it")
        if head.get("paths"):
            out.append(f"skill '{skill}' sets 'paths'; a preloaded skill with paths may not arrive (observed: the "
                       "agent started without it). Remove 'paths', and check what the agent sees")
    return out


def strip_fences(text: str) -> str:
    return re.sub(r"^```.*?^```\s*$", "", text, flags=re.M | re.S)


SETTINGS: dict = {}   # agent name -> frontmatter, filled while validating
PROJECT_SETTINGS: dict = {}   # the manifest's settings (report_pattern, language, versioning ...)
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TRIGGER_RE = re.compile(r"\b(use|used|invoke|delegate)\b.*\b(when|after|before|whenever|for)\b|proactively"
                        r"|\b(started|invoked|called|run)\s+(only\s+)?by\b|\bonly\s+by\b|\b(do\s+not|don't|never)\s+start",
                        re.I | re.S)
# Common English words: a description with few of them is in another language, and the trigger check,
# which knows English wording only, leaves it to the audit.
ENGLISH_WORDS = {"the", "a", "an", "and", "or", "to", "of", "for", "when", "use", "on", "with", "this", "which",
                 "that", "it", "by", "after", "before", "not", "only", "from", "any", "are", "its"}
NO_MARKER = ("no version marker: contract checks skipped (a hand-built agent, which follows the project's own "
             "conventions, or one generated before skill 1.2 that needs a rebuild)")


def reads_as_english(text: str) -> bool:
    words = re.findall(r"[a-z']+", text.lower())
    return not words or sum(w in ENGLISH_WORDS for w in words) / len(words) >= 0.1
BLOCK_INDICATORS = (">", ">-", "|", "|-", ">+", "|+")


def yaml_scalar_problem(val: str) -> str | None:
    """Why a single-line, unquoted value would break or change meaning in a real YAML parser."""
    if not val or val[0] in "'\"[{" or val in BLOCK_INDICATORS:
        return None
    if re.search(r":(\s|$)", val):
        return "contains ': ' (YAML reads that as a nested key)"
    if re.search(r"\s#", val):
        return "contains ' #' (YAML drops the rest as a comment)"
    if val[0] in "*&!|>%@`#" or val.startswith(("- ", "? ")):
        return f"starts with '{val[0]}', which has a special meaning in YAML"
    return None


def parse_frontmatter(text: str):
    """Minimal YAML subset: scalars, quoted scalars, folded/literal blocks, simple lists.
    Returns (data, body, problems); data is None when there is no frontmatter."""
    text = text.lstrip("﻿").replace("\r\n", "\n")
    if not text.startswith("---"):
        return None, text, []
    end = re.search(r"^---\s*$", text[3:], flags=re.M)
    if not end:
        return None, text, []
    raw = text[3:3 + end.start()]
    body = text[3 + end.end():]
    data: dict = {}
    problems: list[str] = []
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        if not m:
            if lines[i].strip() and not lines[i].lstrip().startswith("#"):
                problems.append(f"can't parse frontmatter line: {lines[i].strip()[:60]!r}")
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if key in data:
            problems.append(f"field '{key}' appears twice")
        if val in BLOCK_INDICATORS:
            block = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            data[key] = (" " if val.startswith(">") else "\n").join(b for b in block if b).strip()
            continue
        if val == "":
            items = []
            i += 1
            while i < len(lines) and (re.match(r"^\s+-\s+", lines[i]) or re.match(r"^\s+\S", lines[i])):
                if re.match(r"^\s+-\s+", lines[i]):
                    items.append(re.sub(r"^\s+-\s+", "", lines[i]).strip().strip("'\""))
                i += 1  # nested mappings (hooks, mcpServers) are skipped
            data[key] = items if items else ""
            continue
        issue = yaml_scalar_problem(val)
        if issue:
            problems.append(f"'{key}' {issue}; wrap the value in quotes or use a '>-' block")
        if val.startswith("[") and val.endswith("]"):
            data[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
        else:
            data[key] = val.strip("'\"")
        i += 1
    return data, body, problems


def as_list(v) -> list[str]:
    if isinstance(v, list):
        return v
    return [t.strip() for t in str(v).split(",") if t.strip()] if v else []


def validate_agent(path: Path, names: dict, text: str | None = None) -> tuple[list[str], list[str]]:
    """Errors and warnings of one agent file; with `text`, of the file as it would become."""
    errors: list[str] = []
    warnings: list[str] = []
    if text is None:
        text = path.read_text(encoding="utf-8", errors="replace")
    fm, body, problems = parse_frontmatter(text)
    if fm is None:
        return ["missing or unterminated YAML frontmatter (--- ... ---)"], warnings
    errors.extend(problems)

    for key in fm:
        if key not in KNOWN_FIELDS:
            warnings.append(f"unknown frontmatter field '{key}'")

    name = fm.get("name", "")
    if name:
        SETTINGS[name] = fm
    if not name:
        errors.append("missing required field 'name'")
    else:
        if ":" in name:
            errors.append(f"name '{name}' contains ':' (reserved for plugin-scoped names)")
        elif not NAME_RE.match(name):
            warnings.append(f"name '{name}' is not lowercase-with-hyphens")
        if name in names:
            errors.append(f"name '{name}' is also used by {names[name]}")
        else:
            names[name] = path.name

    desc = fm.get("description", "")
    if not desc:
        errors.append("missing required field 'description'")
    else:
        if len(desc) < 60:
            warnings.append("description is very short; say concretely when to delegate")
        if len(desc) > DESCRIPTION_MAX:
            warnings.append(f"description is {len(desc)} characters; it loads into every session, so keep it to "
                            f"about {DESCRIPTION_MAX} and move detail into the prompt")
        if not TRIGGER_RE.search(desc) and reads_as_english(desc):
            warnings.append("description doesn't say when to use the agent (e.g. 'Use proactively when ...')")

    model = fm.get("model")
    if model and model not in MODELS and not str(model).startswith("claude-"):
        errors.append(f"unknown model '{model}' (expected one of {sorted(MODELS)} or a full model id)")
    effort = fm.get("effort")
    if effort and effort not in EFFORTS:
        errors.append(f"unknown effort '{effort}' (expected one of {sorted(EFFORTS)})")
    if not model:
        warnings.append("no 'model': the agent inherits the session's model, often the most expensive one; set it")
    if not effort:
        warnings.append("no 'effort': the agent inherits the session's effort; set it")
    warnings += preload_problems(path, fm)
    mode = fm.get("permissionMode")
    if mode and mode not in PERMISSION_MODES:
        errors.append(f"unknown permissionMode '{mode}'")
    if mode == "bypassPermissions":
        warnings.append("permissionMode bypassPermissions is never applied to subagents; remove it")
    color = fm.get("color")
    if color and color not in COLORS:
        warnings.append(f"unknown color '{color}'")

    tools = as_list(fm.get("tools"))
    for field in ("tools", "disallowedTools"):
        for tool in as_list(fm.get(field)):
            base = tool.split("(", 1)[0].strip()
            if base == "Skill" and field == "tools":
                warnings.append("use the 'skills' field to preload skills instead of listing 'Skill' in tools")
            elif not (base in KNOWN_TOOLS or base.startswith("mcp__")):
                warnings.append(f"{field}: '{tool}' is not a known built-in tool; check the spelling")
    if "tools" in fm and not tools:
        errors.append("'tools' is present but empty; omit it to inherit all tools")
    if mode == "plan" and WRITE_TOOLS & {t.split("(", 1)[0].strip() for t in tools}:
        warnings.append("permissionMode 'plan' keeps the agent from writing files, including its report")

    turns = str(fm.get("maxTurns") or "")
    if turns and not (turns.isdigit() and int(turns) > 0):
        errors.append(f"maxTurns must be a positive number (found '{turns}')")
    if not turns and name != HELPER and not can_edit(tools, fm):
        warnings.append("read-only agent without 'maxTurns'; a cap (reviewers 15, planner 50, or 80 in a workspace) stops a stuck run")

    if len(body.strip()) < 80:
        errors.append("system prompt (body) is missing or nearly empty")
    if "{{" in text:
        errors.append("unfilled {{placeholder}} left in the file")
    if name and not errors:
        e, w = check_contract(name, body, tools, fm)
        errors += e
        warnings += w
        if MARKER_RE.search(body):   # the report level is a recorded decision, like model and tools
            SETTINGS[name] = dict(fm, report=report_level(section(body, "How to work")))
    return errors, warnings


def validate_skill(path: Path, agent_names: list[str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    fm, body, problems = parse_frontmatter(text)
    if fm is None:
        return ["missing or unterminated YAML frontmatter (--- ... ---)"], warnings
    errors.extend(problems)
    desc = fm.get("description", "")
    if not desc:
        errors.append("missing 'description' (Claude uses it to decide when to start the workflow)")
    elif len(desc) + len(str(fm.get("when_to_use", ""))) > 1536:
        errors.append("description + when_to_use exceed 1536 characters and will be truncated")
    name = fm.get("name")
    if name and name != path.parent.name:
        warnings.append(f"name '{name}' differs from the folder name '{path.parent.name}'")
    if str(fm.get("disable-model-invocation", "")).lower() == "true":
        warnings.append("disable-model-invocation is true, so the workflow won't start automatically")
    if "{{" in text:
        errors.append("unfilled {{placeholder}} left in the file")
    marker = MARKER_RE.search(body)
    if not marker:
        warnings.append("no version marker (workflow skills have one since 1.15.6): a retro can't tell which version "
                        "of these rules a session used; improve-agents adds it")
    else:
        if name and marker.group(1) != name:
            errors.append(f"version marker says agent={marker.group(1)}, but the name is '{name}'")
        if f"Workflow: {marker.group(1)} v{marker.group(2)}" not in body:
            errors.append(f"the summary phase must name 'Workflow: {marker.group(1)} v{marker.group(2)}', the version "
                          "in the marker")
    if re.search(r"^\[(workspace|single)\]", body, flags=re.M):
        errors.append("template tag [workspace] or [single] left in the file")
    team = section(body, "Team")
    if not team:
        warnings.append("no '## Team' section listing the agents")
    agent_names = [a for a in agent_names if a != HELPER]
    for label in ("Status:", "Report:", "Verdict:", "Security-sensitive:", "Size:", "Subject:", "Date:"):
        if label not in body:
            warnings.append(f"the workflow never mentions '{label}'")
    for agent in agent_names:
        uses = body.count(f"`{agent}`")
        if uses == 0:
            warnings.append(f"agent '{agent}' is not mentioned in the workflow")
        elif uses == body_count(team, agent):
            warnings.append(f"agent '{agent}' is listed in the Team table but no phase says when to use it")
    for role in CORE_ROLES:
        if role not in agent_names and f"`{role}`" in body:
            warnings.append(f"the workflow sends work to '{role}', but the team has no such agent; say what "
                            "happens instead (orchestrator-skill-template.md)")
    e, w = check_agent_table(team, agent_names, "workflow Team table")
    return errors + e, warnings + w


def section(body: str, heading: str) -> str:
    m = re.search(rf"^##+\s+{re.escape(heading)}\b.*?$(.*?)(?=^##\s|\Z)", body, flags=re.M | re.S)
    return m.group(1) if m else ""


def body_count(text: str, agent: str) -> int:
    return text.count(f"`{agent}`")


def check_agent_table(text: str, agent_names: list[str], where: str) -> tuple[list[str], list[str]]:
    """Rows like | `name` | ... | model | must name existing agents and show the model the agent file has."""
    errors: list[str] = []
    warnings: list[str] = []
    for row in re.findall(r"^\|\s*`([a-z0-9][a-z0-9-]*)`\s*\|(.*)\|\s*$", text, flags=re.M):
        ref, rest = row
        if ref in ("main", "Explore"):
            continue
        if ref not in agent_names:
            errors.append(f"{where} lists agent '{ref}', which doesn't exist in the agents directory")
            continue
        shown = rest.split("|")[-1].strip().strip("`").lower()
        actual = str(SETTINGS.get(ref, {}).get("model", "")).lower()
        if shown in MODELS and actual and shown != actual:
            errors.append(f"{where} says '{ref}' runs on {shown}, but its agent file says {actual}")
    return errors, warnings


def validate_claude_md(path: Path, agent_names: list[str], hand_built: bool = False) -> tuple[list[str], list[str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    begin, end = "<!-- BEGIN generate-project-agents -->", "<!-- END generate-project-agents -->"
    size = []
    lines = len(text.splitlines())
    if lines > CLAUDE_MD_MAX:
        size.append(f"{lines} lines; CLAUDE.md loads into every session and every agent, so aim for under "
                    f"{CLAUDE_MD_MAX} and move workflow detail into a skill")
    if begin not in text or end not in text:
        if hand_built:   # a hand-built team has no managed block of this plugin, and needs none
            return [], size + ["no managed block (expected for a hand-built team)"]
        return ["no managed block"], size
    block = text[text.index(begin):text.index(end)]
    agent_names = [a for a in agent_names if a != HELPER]
    errors, warnings = check_agent_table(section(block, "Agent team"), agent_names, "CLAUDE.md agent table")
    for agent in agent_names:
        if f"`{agent}`" not in block:
            warnings.append(f"agent '{agent}' is not mentioned in the managed block")
    return errors, size + warnings


def validate_decisions(manifest: Path, agent_names: list[str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    try:
        dec = json.loads(manifest.read_text(encoding="utf-8")).get("decisions", {})
    except (OSError, ValueError) as exc:
        return [f"can't read manifest: {exc}"], []
    for name in dec.get("rejected", {}):
        if name in agent_names:
            errors.append(f"agent '{name}' exists, but the user rejected it ({dec['rejected'][name]})")
    for name, pairs in dec.get("overrides", {}).items():
        if name not in SETTINGS:
            continue
        for key, value in pairs.items():
            actual = SETTINGS[name].get(key)
            actual = ", ".join(actual) if isinstance(actual, list) else str(actual or "")
            if actual.replace(" ", "") != str(value).replace(" ", ""):
                errors.append(f"agent '{name}': user set {key}={value}, but the file has {key}={actual or '(unset)'}")
    return errors, []


def load_settings(manifest: Path | None) -> None:
    """Fill PROJECT_SETTINGS from the manifest; validate_decisions reports an unreadable one."""
    SETTINGS.clear()
    PROJECT_SETTINGS.clear()
    if manifest is not None and manifest.is_file():
        try:
            PROJECT_SETTINGS.update(json.loads(manifest.read_text(encoding="utf-8")).get("settings") or {})
        except (OSError, ValueError, AttributeError):
            pass


def errors_with(changed: dict) -> list[tuple[Path, str]]:
    """The errors in the agents and skills these changes touch, with the changes in place. `changed` maps a
    path to its new text, or None when the file goes. Every agent next to a changed one is read too: a new
    name can clash with an agent that did not change. Writes nothing; apply_edits.py uses it."""
    found: list[tuple[Path, str]] = []
    folders = set()
    for path in changed:
        parts = path.parts
        for i in range(len(parts) - 2):
            if parts[i:i + 2] == (".claude", "agents") and path.suffix == ".md":
                folders.add(Path(*parts[:i + 2]))
    for folder in sorted(folders):
        load_settings(folder.parent / "generate-project-agents.json")
        files = {f: None for f in folder.rglob("*.md")} if folder.is_dir() else {}
        files.update({p: text for p, text in changed.items() if folder in p.parents and p.suffix == ".md"})
        names: dict = {}
        for path in sorted(files):
            if path in changed and changed[path] is None:
                continue
            found += [(path, e) for e in validate_agent(path, names, files[path])[0]]
    for path, text in sorted(changed.items()):
        if path.name == "SKILL.md" and ".claude" in path.parts and text is not None:
            fm, _, problems = parse_frontmatter(text)
            found += [(path, e) for e in (["missing or unterminated YAML frontmatter (--- ... ---)"]
                                          if fm is None else problems)]
    return found


def shared_warnings(per_file: dict) -> dict:
    """The warnings that more than one agent has, with the names of those agents."""
    who: dict = {}
    for path, warnings in per_file.items():
        for w in dict.fromkeys(warnings):
            who.setdefault(w, []).append(path.stem)
    return {w: names for w, names in who.items() if len(names) > 1}


def report(path: Path, errors: list[str], warnings: list[str]) -> int:
    status = "FAIL" if errors else ("WARN" if warnings else "OK  ")
    print(f"{status} {path}")
    for e in errors:
        print(f"     error:   {e}")
    for w in warnings:
        print(f"     warning: {w}")
    return len(errors)


def main(argv: list[str]) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    opts: dict = {}
    for flag in ("--skill", "--claude-md", "--manifest"):
        while flag in argv:
            i = argv.index(flag)
            if i + 1 >= len(argv):
                print(f"{flag} needs a path")
                return 2
            opts.setdefault(flag, []).append(norm_path(argv[i + 1]))
            argv = argv[:i] + argv[i + 2:]
    skill = opts.get("--skill", [None])[0]
    dirs = [norm_path(a) for a in argv] or [Path(".claude/agents")]
    files: list[Path] = []
    for d in dirs:
        if d.is_file():
            files.append(d)
        elif d.is_dir():
            files.extend(sorted(d.rglob("*.md")))
        else:
            print(f"ERROR {d}: not found")
            return 1
    if not files:
        print("No agent files found.")
        return 1

    manifest = opts.get("--manifest", [None])[0]
    if manifest is None:
        for d in dirs:
            candidate = (d if d.is_dir() else d.parent).parent / "generate-project-agents.json"
            if candidate.is_file():
                manifest = candidate
                break
    load_settings(manifest)
    names: dict = {}
    total = 0
    hand_built = not any(MARKER_RE.search(f.read_text(encoding="utf-8", errors="replace")) for f in files)
    if hand_built:
        print("Hand-built team: no agent has a version marker, so the contract checks are skipped for all of them.")
    results = {}
    for f in files:
        errors, warnings = validate_agent(f, names)
        results[f] = errors, [w for w in warnings if not (hand_built and w == NO_MARKER)]
    # said once: a project can refuse a field on purpose, and a line per agent then hides the other warnings
    shared = shared_warnings({f: warnings for f, (_, warnings) in results.items()})
    for f, (errors, warnings) in results.items():
        total += report(f, errors, [w for w in warnings if w not in shared])
    for w, who in shared.items():
        print(f"WARN {'all ' if len(who) == len(files) else ''}{len(who)} agents ({', '.join(who)})\n     warning: {w}")
    if skill is not None:
        if not skill.is_file():
            print(f"ERROR {skill}: not found")
            return 1
        total += report(skill, *validate_skill(skill, sorted(names)))
    for md in opts.get("--claude-md", []):
        if not md.is_file():
            print(f"ERROR {md}: not found")
            return 1
        total += report(md, *validate_claude_md(md, sorted(names), hand_built))
    if manifest is not None and manifest.is_file():
        total += report(manifest, *validate_decisions(manifest, sorted(names)))
    print(f"\n{len(files)} agent file(s){' + 1 skill' if skill else ''}, {total} error(s).")
    return 1 if total else 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
