#!/usr/bin/env python3
"""Show and change the model and effort of a project's agents. The choose-models skill runs it.

Usage:
    python agent_models.py show [ROOT] [--role NAME=ROLE ...] [--facts FILE] [--claude-version X.Y.Z] [--json]
                                            # per agent: what is set, which model that is today, the advice with
                                            #   a cheaper and a stronger step, and what stands in the way
    python agent_models.py facts [--refresh]
                                            # a working copy of the model facts in the temp folder. Facts of at most
                                            #   3 days old are used as they are. Older ones, or any with --refresh,
                                            #   lose their date: the skill updates them from the live documentation,
                                            #   and the copy is refused until it has a date again
    python agent_models.py set [ROOT] NAME=MODEL/EFFORT [...] [--profile advice|cheaper|stronger]
                               [--role NAME=ROLE ...] [--remember] [--facts FILE] [--dry-run]
                                            # NAME=MODEL or NAME=/EFFORT changes one of the two. --profile fills in
                                            #   every agent with a known role; a NAME=... next to it wins, and
                                            #   NAME=keep leaves that agent alone. --remember stores the choice
                                            #   in a project without a manifest: it creates one with decisions only

A role comes from the agent's name: a full role name counts, a common word such as `architect` is a guess, and a word
that fits two roles (`tester`, `reviewer`) gives no advice. --role settles it. --profile skips a guess.

`set` changes everything that has to agree in one go: the frontmatter of the agent, its version (a model is a
major step, effort alone a minor one), the model column in the managed block of CLAUDE.md and in the workflow
skill, and the manifest (the choice under decisions.overrides, or no override when it equals the advice). A file
the user edited by hand keeps that state. A hand-built agent gets only its two frontmatter lines changed, and its
choice is always stored as an override: this plugin has no default of its own for it. Nothing
is written unless every choice is valid; --dry-run prints the diff.

MODEL is an alias (haiku, sonnet, opus, fable), which follows new releases, or a full id such as claude-opus-5-6,
which stays on that version. The facts come from choose-models/references/models.json, or from the file given with
--facts. `show` reads model and effort settings by name from the environment and the Claude Code settings files;
it prints no other setting. Uses no network. Standard library only.
"""
from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_mod  # noqa: E402
from _paths import claude_code_version, norm_path, temp_file, utf8_stdio  # noqa: E402
from claude_md_block import BEGIN, END, problems as block_problems  # noqa: E402

KNOWLEDGE = Path(__file__).resolve().parents[2] / "choose-models" / "references" / "models.json"
ALIASES = ("haiku", "sonnet", "opus", "fable")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PROFILES = ("advice", "cheaper", "stronger")
RECENT_DAYS = 3     # facts this young are used as they are; a refresh reads three long pages
ID_RE = re.compile(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?!\d)")
FULL_ID_RE = re.compile(r"^claude-[a-z0-9][a-z0-9.@-]*(\[1m\])?$")
ROW_RE = re.compile(r"^(\|\s*`([a-z0-9][a-z0-9-]*)`\s*\|.*\|)([^|\n]*)(\|[ \t]*)$", re.M)
PROVIDERS = {"CLAUDE_CODE_USE_BEDROCK": "Amazon Bedrock", "CLAUDE_CODE_USE_VERTEX": "Google Cloud",
             "CLAUDE_CODE_USE_FOUNDRY": "Microsoft Foundry"}
SETTINGS_READ = ("CLAUDE_CODE_EFFORT_LEVEL", "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
                 *(f"ANTHROPIC_DEFAULT_{a.upper()}_MODEL" for a in ALIASES), *PROVIDERS)


class Problem(Exception):
    pass


# ---------------------------------------------------------------- knowledge

def version_tuple(text: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", str(text))[:3])


def parse_id(model) -> tuple | None:
    """("opus", (5, 6)) for claude-opus-5-6, also inside a provider's id; None when it is no such id."""
    m = ID_RE.search(str(model or ""))
    return (m.group(1), (int(m.group(2)), int(m.group(3) or 0))) if m else None


def load_knowledge(facts_file: Path | None = None) -> dict:
    data = json.loads(KNOWLEDGE.read_text(encoding="utf-8"))
    data["live"], data["bundled"] = False, facts_file is None
    if facts_file is not None:
        try:
            facts = json.loads(facts_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise Problem(f"can't read the facts file {facts_file}: {exc}")
        wrong = facts_problems(facts)
        if wrong:
            raise Problem("the facts file is not usable:\n  " + "\n  ".join(wrong))
        data["facts"], data["live"] = facts, facts["checked"] == _dt.date.today().isoformat()
    return data


def facts_problems(facts) -> list[str]:
    """The facts file is filled in from web pages, so nothing in it is taken on trust."""
    if not isinstance(facts, dict):
        return ["it is not a JSON object"]
    out = []
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(facts.get("checked"))):
        out.append("'checked' is not a date (YYYY-MM-DD)")
    models = facts.get("models")
    if not isinstance(models, dict) or not models:
        return out + ["'models' is missing"]
    for family, m in models.items():
        parsed = parse_id(m.get("id")) if isinstance(m, dict) else None
        if not parsed or parsed[0] != family or not FULL_ID_RE.match(m["id"]):
            out.append(f"models.{family}: 'id' is not a claude-{family}-... id")
            continue
        for key in ("input", "output"):
            if not isinstance(m.get(key), (int, float)) or isinstance(m.get(key), bool) or m[key] <= 0:
                out.append(f"models.{family}: '{key}' is not a price in dollars per million tokens")
    for a in ALIASES:
        if a not in models:
            out.append(f"models.{a} is missing; keep the bundled entry when the page does not name it")
    history = facts.get("alias_history")
    if not isinstance(history, list) or not all(
            isinstance(h, dict) and re.match(r"^\d+\.\d+\.\d+$", str(h.get("since")))
            and (parse_id(h.get("id")) or ("",))[0] == h.get("alias") for h in history):
        out.append("'alias_history' needs entries with alias, since (a Claude Code version) and a matching id")
    levels = facts.get("effort_levels")
    if not isinstance(levels, dict) or not all(
            isinstance(rows, list) and all(isinstance(r, dict) and version_tuple(r.get("from", ""))
                                           and isinstance(r.get("levels"), list) and set(r["levels"]) <= set(EFFORTS)
                                           for r in rows) for rows in levels.values()):
        out.append("'effort_levels' needs, per family, entries with from (a version) and levels")
    if not isinstance(facts.get("other_providers"), dict):
        out.append("'other_providers' is missing")
    for key in ("retired", "deprecated"):
        if not isinstance(facts.get(key), list):
            out.append(f"'{key}' is not a list of ids")
    return out


def supported_efforts(facts: dict, model_id) -> list | None:
    """The effort levels of a model; [] when it has none, None when the facts don't say."""
    parsed = parse_id(model_id)
    rows = facts["effort_levels"].get(parsed[0]) if parsed else None
    if not rows:
        return None
    for row in sorted(rows, key=lambda r: version_tuple(r["from"]), reverse=True):
        if parsed[1] >= (version_tuple(row["from"]) + (0,))[:2]:
            return row["levels"]
    return []


def listed(ids: list, model_id) -> bool:
    return parse_id(model_id) in [parse_id(i) for i in ids]


def recent(checked, today: _dt.date | None = None) -> bool:
    """Facts of at most RECENT_DAYS old. A date of tomorrow is a time zone; one further ahead is a mistake."""
    try:
        age = ((today or _dt.date.today()) - _dt.date.fromisoformat(str(checked))).days
    except ValueError:
        return False
    return -1 <= age <= RECENT_DAYS


def match_role(name: str, roles: dict, passed: dict | None = None) -> dict:
    """The role behind an agent's name, and how sure that is. `basis`: passed (the session said so), name (the
    full role name, alone or with a repo or stack in front), guess (a common word that fits one role) or None.
    `candidates`: the roles a word fits when it fits several; no role is picked then."""
    if passed and name in passed:
        return {"role": passed[name], "basis": "passed", "candidates": []}
    fits = lambda word: name == word or name.endswith("-" + word)     # noqa: E731
    for role in sorted(roles, key=len, reverse=True):
        if fits(role):
            return {"role": role, "basis": "name", "candidates": []}
    words = sorted({w for r in roles.values() for w in r.get("words", []) if fits(w)}, key=len, reverse=True)
    found = [role for role, r in roles.items() if words and words[0] in r.get("words", [])]
    if len(found) == 1:
        return {"role": found[0], "basis": "guess", "candidates": []}
    return {"role": None, "basis": None, "candidates": found}


def parse_roles(args: list[str], names, roles: dict) -> dict:
    passed, wrong = {}, []
    for arg in args:
        name, _, role = arg.partition("=")
        if name not in names:
            wrong.append(f"--role: there is no agent '{name}' here (known: {', '.join(sorted(names)) or 'none'})")
        elif role not in roles:
            wrong.append(f"--role: '{role}' is no role (known: {', '.join(roles)})")
        else:
            passed[name] = role
    if wrong:
        raise Problem("\n".join(wrong))
    return passed


def split_choice(choice: str) -> tuple:
    model, _, effort = choice.partition("/")
    return model.strip() or None, effort.strip() or None


# ---------------------------------------------------------------- this machine

def surroundings(root: Path) -> dict:
    """The settings that decide which model an agent really runs on, by name. Nothing else is read out."""
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    user = norm_path(base) if base else Path.home() / ".claude"
    found: dict = {k: (os.environ[k], "environment") for k in SETTINGS_READ if os.environ.get(k)}
    allowed, unreadable = None, []
    for path, label in ((root / ".claude" / "settings.local.json", ".claude/settings.local.json"),
                        (root / ".claude" / "settings.json", ".claude/settings.json"),
                        (user / "settings.json", "user settings")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            unreadable.append(label)
            continue
        if not isinstance(data, dict):
            continue
        env = data.get("env") if isinstance(data.get("env"), dict) else {}
        for key in SETTINGS_READ:
            if env.get(key) not in (None, "") and key not in found:
                found[key] = (str(env[key]), label)
        if isinstance(data.get("availableModels"), list):
            allowed = (allowed or []) + [str(m) for m in data["availableModels"]]
    on = {k: v for k, v in found.items() if v[0].lower() not in ("0", "false")}
    provider = next((label for key, label in PROVIDERS.items() if key in on), None)
    return {"settings": on, "available_models": allowed, "provider": provider, "unreadable": unreadable}


def alias_target(alias: str, facts: dict, version: str | None, around: dict) -> tuple:
    """(model id or None, why) for an alias in this session."""
    pinned = around["settings"].get(f"ANTHROPIC_DEFAULT_{alias.upper()}_MODEL")
    if pinned:
        return pinned[0], f"pinned by ANTHROPIC_DEFAULT_{alias.upper()}_MODEL ({pinned[1]})"
    newest = facts["models"][alias]["id"]
    if around["provider"]:
        return facts["other_providers"].get(alias, newest), f"default on {around['provider']}; can lag behind"
    if version is None:
        return newest, "newest; the Claude Code version is unknown"
    rows = sorted((h for h in facts["alias_history"] if h["alias"] == alias),
                  key=lambda h: version_tuple(h["since"]), reverse=True)
    for h in rows:
        if version_tuple(version) >= version_tuple(h["since"]):
            return h["id"], f"Claude Code {version}"
    return None, f"an older version, on Claude Code {version}"


def needed_version(alias: str, facts: dict) -> str | None:
    """The first Claude Code version whose alias gives the newest model."""
    newest = parse_id(facts["models"][alias]["id"])
    since = [h["since"] for h in facts["alias_history"] if h["alias"] == alias and parse_id(h["id"]) == newest]
    return min(since, key=version_tuple) if since else None


def is_allowed(model: str, allowed: list | None) -> bool:
    if allowed is None:
        return True
    if model in ALIASES:
        return any(a == model or (parse_id(a) or ("",))[0] == model for a in allowed)
    return any(model.startswith(a) if a.startswith("claude-") else a == (parse_id(model) or ("",))[0] for a in allowed)


# ---------------------------------------------------------------- show

def outdated(model, facts: dict) -> str | None:
    """What is wrong with a fixed model id: retired, deprecated or an older version. None for an alias."""
    parsed = parse_id(model)
    if not parsed:
        return None
    if listed(facts["retired"], model):
        return "retired"
    if listed(facts["deprecated"], model):
        return "deprecated"
    newest = facts["models"].get(parsed[0])
    return "older" if newest and parsed[1] < parse_id(newest["id"])[1] else None


def notes_for(agent: dict, runs_as, facts: dict, version, around: dict) -> list[str]:
    model, effort, notes = agent["model"], agent["effort"], []
    if not model or model == "inherit":
        notes.append("no model of its own: it runs on the session's model, often the most expensive one")
    elif model in ALIASES:
        newest = facts["models"][model]["id"]
        if parse_id(runs_as) != parse_id(newest) and not around["provider"] and (
                f"ANTHROPIC_DEFAULT_{model.upper()}_MODEL" not in around["settings"]):
            need = needed_version(model, facts)
            notes.append(f"{newest} is out, and this Claude Code does not use it for '{model}' yet: update Claude "
                         f"Code{' to ' + need + ' or newer' if need else ''}; the agent file can stay as it is")
    else:
        state, family = outdated(model, facts), (parse_id(model) or (None,))[0]
        if state:
            what = {"retired": "is retired: requests to it can fail", "deprecated": "is deprecated and will be retired",
                    "older": "is fixed to an older version"}[state]
            newest = facts["models"].get(family, {}).get("id")
            notes.append(f"{model} {what}" + (f"; the newest is {newest}, or '{family}' to follow new releases"
                                              if newest and family in ALIASES else ""))
        elif not parse_id(model) or family not in facts["models"]:
            notes.append(f"{model} is not in the model facts; check the name")
    if not effort:
        notes.append("no effort of its own: it follows the session or the model's default")
    elif runs_as:
        levels = supported_efforts(facts, runs_as)
        if levels == []:
            notes.append(f"{runs_as} has no effort levels: '{effort}' does nothing")
        elif levels and effort not in levels:
            notes.append(f"{runs_as} has no '{effort}': Claude Code uses the highest level below it")
    if model and model != "inherit" and not is_allowed(model, around["available_models"]):
        notes.append("availableModels in your settings does not list this model: Claude Code uses another one")
    return notes


def agent_details(root: Path) -> list[dict]:
    """The agents on disk, with model and effort as plain values (a YAML comment behind one is not part of it)."""
    import scan_project     # here, not at the top: team_status imports this module for one small check

    details = scan_project.claude_details(root, root / ".claude" / "agents", root / ".claude" / "skills")[0]
    for a in details:
        for key in ("model", "effort"):
            a[key] = re.sub(r"\s+#.*$", "", str(a[key])).strip("'\"") if a[key] else None
    return details


def collect(root: Path, knowledge: dict, version: str | None, role_args: list[str] = ()) -> dict:
    facts, roles = knowledge["facts"], knowledge["roles"]
    around = surroundings(root)
    data = manifest_mod.load(root)
    agents, details = [], agent_details(root)
    passed = parse_roles(role_args, {a["name"] for a in details}, roles)
    for a in details:
        match, model = match_role(a["name"], roles, passed), a["model"]
        role = match["role"]
        runs_as, why = (model, "fixed version")
        if model in ALIASES:
            runs_as, why = alias_target(model, facts, version, around)
        elif not model or model == "inherit":
            runs_as, why = None, "the session's model"
        entry = {"name": a["name"], "file": a["file"], "generated": a["generated"], "version": a["version"],
                 "description": a["description"], "model": model, "effort": a["effort"], "runs_as": runs_as,
                 "runs_as_reason": why, "role": role, "role_basis": match["basis"],
                 "role_candidates": match["candidates"], "advice": roles[role] if role else None,
                 "own_choice": {k: v for k, v in data["decisions"]["overrides"].get(a["name"], {}).items()
                                if k in ("model", "effort")}}
        entry["follows_advice"] = bool(role) and (model, a["effort"]) == split_choice(roles[role]["advice"])
        entry["notes"] = notes_for(entry, runs_as, facts, version, around)
        agents.append(entry)
    models = {}
    for family, m in facts["models"].items():
        target, why = alias_target(family, facts, version, around) if family in ALIASES else (None, "no alias")
        models[family] = dict(m, alias_gives=target, alias_reason=why)
    general = []
    env = around["settings"]
    if "CLAUDE_CODE_SUBAGENT_MODEL_FORCE" in env:
        general.append("CLAUDE_CODE_SUBAGENT_MODEL_FORCE is set: Claude Code ignores the model in every agent file, "
                       f"so a model chosen here has no effect until it is removed "
                       f"({env['CLAUDE_CODE_SUBAGENT_MODEL_FORCE'][1]})")
    if "CLAUDE_CODE_EFFORT_LEVEL" in env:
        general.append(f"CLAUDE_CODE_EFFORT_LEVEL={env['CLAUDE_CODE_EFFORT_LEVEL'][0]} is set: it wins over the effort "
                       f"in every agent file ({env['CLAUDE_CODE_EFFORT_LEVEL'][1]})")
    general += [f"{label} could not be read, so a setting in it may be missed here" for label in around["unreadable"]]
    return {"root": root.resolve().as_posix(), "team_state": manifest_mod.team_state(root, data),
            "facts_checked": facts["checked"], "facts_live": knowledge["live"], "facts_bundled": knowledge["bundled"],
            "roles": list(roles), "claude_code": version,
            "provider": around["provider"] or "Anthropic API (or a gateway)", "models": models, "agents": agents,
            "notes": general}


def money(value) -> str:
    return f"${value:g}" if value >= 1 else f"${value:.2f}"


def table(rows: list[tuple]) -> list[str]:
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    return ["  " + "  ".join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]


def render(d: dict) -> str:
    source = ("checked today" if d["facts_live"] else "from the plugin, not refreshed in this run" if d["facts_bundled"]
              else "checked earlier, recent enough to use")
    out = [f"Model facts of {d['facts_checked']} ({source}). Claude Code: {d['claude_code'] or 'version unknown'}. "
           f"Provider: {d['provider']}.", "", "Models (price in dollars per million tokens, input / output)"]
    out += table([("Alias", "Newest", "The alias gives you", "Price", "Good for")] + [
        (family, m["id"], m["alias_gives"] or m["alias_reason"], f"{money(m['input'])} / {money(m['output'])}",
         m.get("good_for", "")) for family, m in d["models"].items()])
    out += ["", f"Agents in {d['root']}"]
    if not d["agents"]:
        return "\n".join(out + ["  none: there is no team here yet"])
    rows = [("Agent", "Now", "Runs on", "Advice", "Cheaper", "Stronger")]
    for a in d["agents"]:
        r, unsure = a["advice"] or {}, " ?" if a["role_basis"] == "guess" else ""
        rows.append((a["name"], f"{a['model'] or '-'}/{a['effort'] or '-'}", a["runs_as"] or a["runs_as_reason"],
                     ("= now" if a["follows_advice"] else r["advice"]) + unsure if r
                     else "which role?" if a["role_candidates"] else "no known role",
                     r.get("cheaper") or "-", r.get("stronger") or "-"))
    out += table(rows)
    if any(a["role_basis"] == "guess" for a in d["agents"]):
        out.append("  ?: the role is a guess from one word of the name. Compare it with the description first.")
    if any(not a["role"] or a["role_basis"] == "guess" for a in d["agents"]):
        out.append(f"  Settle a role with --role <agent>=<role>. Roles: {', '.join(d['roles'])}")
    for a in d["agents"]:
        r = a["advice"]
        lines = [f"note:     {n}" for n in a["notes"]]
        if a["role_basis"] == "guess":
            lines.append(f"role:     {a['role']}? (a guess; --profile skips this agent until --role confirms it)")
        elif a["role_basis"] == "name" and not a["generated"]:
            lines.append(f"role:     {a['role']}, by its name only: the agent is hand-built and its job may be wider")
        elif a["role_candidates"]:
            lines.append(f"role:     {' or '.join(a['role_candidates'])}? The name fits each; the description decides")
        if not a["generated"]:
            lines.append(f"about:    {a['description'][:200]}")
        if a["own_choice"]:
            lines.append("chosen:   " + " ".join(f"{k}={v}" for k, v in sorted(a["own_choice"].items()))
                         + " (an earlier choice of the user)")
        if r:
            lines += [f"advice:   {r['advice']}. {r['why']}",
                      f"cheaper:  {r['cheaper'] or 'none'}. {r['cheaper_why']}",
                      f"stronger: {r['stronger'] or 'none'}. {r['stronger_why']}"]
        out += ["", a["name"]] + ["  " + line for line in lines]
    if d["notes"]:
        out += ["", "Settings that overrule a choice"] + [f"  - {n}" for n in d["notes"]]
    return "\n".join(out)


# ---------------------------------------------------------------- set

def read_file(path: Path) -> tuple:
    raw = path.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


def with_field(text: str, key: str, value: str) -> str:
    """The agent file with one frontmatter field set; every other line stays as it was."""
    m = re.match(r"(\ufeff?---[ \t]*\n)(.*?)(^---[ \t]*$)", text, flags=re.S | re.M)
    if not m:
        raise Problem("the file has no frontmatter")
    head, line = m.group(2), f"{key}: {value}"
    found = re.findall(rf"^{key}:.*$", head, flags=re.M)
    if len(found) > 1:
        raise Problem(f"'{key}' appears {len(found)} times in the frontmatter")
    if found:       # a comment behind the old value was about that value, so it goes with it
        head = re.sub(rf"^{key}:.*$", lambda _: line, head, flags=re.M)
    elif key == "effort" and re.search(r"^model:.*$", head, flags=re.M):
        head = re.sub(r"^model:.*$", lambda g: g.group(0) + "\n" + line, head, count=1, flags=re.M)
    else:
        head += line + "\n"
    return m.group(1) + head + m.group(3) + text[m.end():]


def with_table(text: str, new_models: dict) -> str:
    """Rows such as | `name` | ... | opus |, with the last cell set to the agent's new model."""
    def cell(m: re.Match) -> str:
        shown = m.group(3).strip().strip("`")
        if m.group(2) not in new_models or not (shown in ALIASES + ("inherit",) or shown.startswith("claude-")):
            return m.group(0)
        return f"{m.group(1)} {new_models[m.group(2)]} {m.group(4)}"
    return ROW_RE.sub(cell, text)


def parse_choices(args: list[str], profile: str | None, agents: dict, knowledge: dict, passed: dict) -> dict:
    """name -> (model or None, effort or None); None leaves that field as it is."""
    facts, roles, choices, keep, wrong = knowledge["facts"], knowledge["roles"], {}, set(), []
    if profile:
        for name in agents:
            match = match_role(name, roles, passed)
            role = match["role"] if match["basis"] != "guess" else None
            choice = roles[role]["advice" if profile == "advice" else profile] if role else None
            if choice or role:
                choices[name] = split_choice(choice or roles[role]["advice"])
    for arg in args:
        name, sep, choice = arg.partition("=")
        if not sep or not choice:
            wrong.append(f"'{arg}' is not NAME=MODEL/EFFORT")
            continue
        if name not in agents:
            wrong.append(f"there is no agent '{name}' here (known: {', '.join(sorted(agents)) or 'none'})")
            continue
        if choice == "keep":
            keep.add(name)
            continue
        model, effort = split_choice(choice)
        if model and model not in ALIASES + ("inherit",) and not FULL_ID_RE.match(model):
            wrong.append(f"{name}: '{model}' is no model (use {', '.join(ALIASES)} or a full id such as "
                         f"{facts['models']['opus']['id']})")
        if effort and effort not in EFFORTS:
            wrong.append(f"{name}: '{effort}' is no effort level (use {', '.join(EFFORTS)})")
        if model and listed(facts["retired"], model):
            wrong.append(f"{name}: {model} is retired")
        choices[name] = (model, effort)
    if wrong:
        raise Problem("\n".join(wrong))
    return {n: c for n, c in choices.items() if n not in keep}


def apply(root: Path, args: list[str], profile: str | None, knowledge: dict, version: str | None, dry: bool,
          role_args: list[str] = (), remember: bool = False) -> int:
    facts, roles = knowledge["facts"], knowledge["roles"]
    agents: dict = {}
    for a in agent_details(root):
        if a["name"] in agents:
            raise Problem(f"two agent files carry the name '{a['name']}': {agents[a['name']]['file']} and {a['file']}")
        agents[a["name"]] = a
    passed = parse_roles(role_args, agents, roles)
    choices = parse_choices(args, profile, agents, knowledge, passed)
    if not choices:
        raise Problem("nothing to set: name at least one agent, or pass --profile (it skips an agent whose role is "
                      "unknown or a guess; --role settles that)")
    created = remember and not (root / manifest_mod.MANIFEST).is_file()
    has_manifest = created or (root / manifest_mod.MANIFEST).is_file()
    data, around = manifest_mod.load(root), surroundings(root)
    recorded, blocks = data["files"], data["blocks"]
    changes: dict = {}      # path -> (old text, new text, newline)
    summary, notes, new_models, hand_built = [], [], {}, []
    overrides = data["decisions"]["overrides"]
    decided = False
    for name, (model, effort) in sorted(choices.items()):
        a = agents[name]
        old = (a["model"], a["effort"])
        new = (model or old[0], effort or old[1])
        label = f"{old[0] or '-'}/{old[1] or '-'} -> {new[0] or '-'}/{new[1] or '-'}"
        # the choice is stored even when the file has it already: the user confirmed it just now
        if has_manifest:
            role = match_role(name, roles, passed)["role"]
            before = dict(overrides.get(name, {}))
            mine = {k: v for k, v in before.items() if k not in ("model", "effort")}
            if not a["generated"] or not role or new != split_choice(roles[role]["advice"]):
                mine.update({k: v for k, v in zip(("model", "effort"), new) if v})
            if mine != before:
                decided = True
                overrides[name] = mine
                if not mine:
                    del overrides[name]
        if new == old:
            summary.append(f"{name}: stays {old[0] or '-'}/{old[1] or '-'}")
            continue
        path = root / a["file"]
        text, newline = read_file(path)
        try:
            out = text
            if new[0] != old[0]:
                out = with_field(out, "model", new[0])
                new_models[name] = new[0]
            if new[1] != old[1]:
                out = with_field(out, "effort", new[1])
        except Problem as exc:
            raise Problem(f"{a['file']}: {exc}")
        marker = manifest_mod.MARKER_RE.search(out)
        if marker:      # its templates stay those of the plugin version in the marker: only its settings change
            out, _, v_old, v_new = manifest_mod.bumped(out, "major" if new[0] != old[0] else "minor", marker.group(8))
            label += f"  (v{v_old} -> v{v_new})"
        else:
            hand_built.append(name)
        changes[a["file"]] = (text, out, newline)
        summary.append(f"{name}: {label}")
        runs_as = alias_target(new[0], facts, version, around)[0] if new[0] in ALIASES else new[0]
        notes += [f"{name}: {n}" for n in notes_for({"model": new[0], "effort": new[1]}, runs_as, facts, version, around)]
    if new_models:
        for md in sorted(set(blocks) | {"CLAUDE.md"}):
            if not (root / md).is_file():
                continue
            text, newline = read_file(root / md)
            if BEGIN not in text:
                continue
            if block_problems(text):
                notes.append(f"{md}: the managed block is damaged, so its model column was not updated")
                continue
            start, end = text.index(BEGIN), text.index(END)
            out = text[:start] + with_table(text[start:end], new_models) + text[end:]
            if out != text:
                changes[md] = (text, out, newline)
        for skill in sorted((root / ".claude" / "skills").glob("*/SKILL.md")):
            r = skill.relative_to(root).as_posix()
            text, newline = read_file(skill)
            out = with_table(text, new_models)
            if out == text:
                continue
            if r in recorded:
                marker = manifest_mod.MARKER_RE.search(out)
                if marker:      # a fact in its Team table changed, no rule
                    out = manifest_mod.bumped(out, "patch", marker.group(8))[0]
                changes[r] = (text, out, newline)
            else:
                notes.append(f"{r} is yours and names the old model in a table; it was not changed")

    if dry:
        for r, (text, out, _) in changes.items():
            sys.stdout.write("".join(difflib.unified_diff(text.splitlines(True), out.splitlines(True), r, r, n=1)))
        print()
    else:
        clean = {r for r in changes if recorded.get(r) == manifest_mod.file_hash(root / r)}
        clean_blocks = {r for r in changes if r in blocks and blocks[r] == manifest_mod.block_hash(root / r)}
        for r, (_, out, newline) in changes.items():
            (root / r).write_bytes(out.replace("\n", newline).encode("utf-8"))
        for r in clean:         # a file the user edited keeps its old hash, so later runs still see it as theirs
            recorded[r] = manifest_mod.file_hash(root / r)
            marker = manifest_mod.agent_version(root / r)
            if marker:
                data["versions"][r] = marker[1]
        for r in clean_blocks:
            blocks[r] = manifest_mod.block_hash(root / r)
        if has_manifest and (changes or decided):
            manifest_mod.save(root, data)
    print("Would change:" if dry else "Changed:")
    for line in summary:
        print(f"  {line}")
    print("Files: " + (", ".join(changes) or "none"))
    if hand_built:
        where = data["settings"].get("changelog")
        print(f"Hand-built, no version step taken: {', '.join(hand_built)}. If this project versions its agents, raise "
              f"the version by its own scheme{' and in ' + where if where else ''}.")
    if created:
        print(f"{'Would create' if dry else 'Created'} {manifest_mod.MANIFEST.as_posix()}: it holds these choices, and "
              f"registers no file.")
    elif not has_manifest:
        print("Not stored as your choice: this project has no manifest, so a later run can advise against it again. "
              "--remember stores it.")
    named = {arg.partition("=")[0] for arg in args}
    skipped = [n for n in agents if n not in choices and n not in named and match_role(n, roles, passed)["basis"]
               in (None, "guess")]
    if profile and skipped:
        print(f"Skipped, role unknown or a guess: {', '.join(sorted(skipped))}. Pass --role <agent>=<role>.")
    for n in notes:
        print(f"note: {n}")
    if dry:
        print("Dry run: nothing was changed.")
    return 0


# ---------------------------------------------------------------- command line

def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("show", "facts", "set") or "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0 if "-h" in argv or "--help" in argv else 2
    command, rest, options, role_args = argv[0], argv[1:], {}, []
    while "--role" in rest:
        i = rest.index("--role")
        if i + 1 >= len(rest) or "=" not in rest[i + 1] or command == "facts":
            print("--role needs <agent>=<role>, with show or set")
            return 2
        role_args.append(rest[i + 1])
        rest = rest[:i] + rest[i + 2:]
    for flag in ("--facts", "--claude-version", "--profile"):
        if flag in rest:
            i = rest.index(flag)
            if i + 1 >= len(rest):
                print(f"{flag} needs a value")
                return 2
            options[flag] = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
    flags = {a for a in rest if a.startswith("--")}
    rest = [a for a in rest if a not in flags]
    if flags - ({"--json"} if command == "show" else {"--dry-run", "--remember"} if command == "set" else {"--refresh"}):
        print(__doc__)
        return 2
    profile, given = options.get("--profile"), options.get("--claude-version")
    if (profile and (command != "set" or profile not in PROFILES)) or (given and len(version_tuple(given)) != 3):
        print(f"error: --profile is one of {', '.join(PROFILES)}, with set; --claude-version looks like 2.1.354")
        return 2
    if command == "facts":
        target = temp_file("model-facts.json")
        facts = load_knowledge()["facts"]
        try:        # an earlier copy counts when it is not older than what the plugin ships with
            earlier = load_knowledge(target)["facts"]
            if facts["checked"] <= earlier["checked"] and (recent(earlier["checked"]) or not recent(facts["checked"])):
                facts = earlier
        except Problem:
            pass
        checked = facts["checked"]
        usable = recent(checked) and "--refresh" not in flags
        text = json.dumps(dict(facts, checked=checked if usable else None), indent=2, ensure_ascii=False) + "\n"
        target.write_text(text, encoding="utf-8")
        print(target.resolve().as_posix())
        print(f"recent: checked on {checked}, use it as it is. `facts --refresh` starts a refresh" if usable else
              f"not refreshed yet: the values are those of {checked}. Update them from 'sources', then set 'checked'")
        return 0
    root = norm_path(rest.pop(0)) if rest and "=" not in rest[0] else Path(".")
    if not root.is_dir():
        print(f"error: {root} is not a folder")
        return 1
    if command == "show" and rest:
        print(__doc__)
        return 2
    try:
        knowledge = load_knowledge(norm_path(options["--facts"]) if "--facts" in options else None)
        version = claude_code_version(given)
        if command == "set":
            return apply(root, rest, profile, knowledge, version, "--dry-run" in flags, role_args,
                         "--remember" in flags)
        facts = collect(root, knowledge, version, role_args)
        print(json.dumps(facts, indent=2, ensure_ascii=False) if "--json" in flags else render(facts))
        return 0
    except Problem as exc:
        print(f"error: {exc}")
        return 1


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
