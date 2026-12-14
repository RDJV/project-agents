#!/usr/bin/env python3
"""Remember what generate-project-agents wrote and what the user decided, so a later run respects both.

Usage:
    python manifest.py record ROOT PATH [PATH ...]        # PATH: file, directory or glob
    python manifest.py check ROOT                         # JSON report for the next run
    python manifest.py forget ROOT PATH [PATH ...]        # stop tracking files (e.g. a retired agent)
    python manifest.py decide ROOT reject NAME [REASON]   # user doesn't want this agent; don't propose it again
    python manifest.py decide ROOT override NAME KEY=VALUE [KEY=VALUE ...]   # e.g. model=sonnet effort=high
    python manifest.py decide ROOT clear NAME             # drop the decisions for NAME
    python manifest.py bump ROOT PATH [patch|minor|major] # raise a generated agent's version (default: patch)
    python manifest.py setting ROOT [KEY=VALUE ...]       # show or store project settings, e.g. report_dir=docs/agents
    python manifest.py version                            # print the skill version

The manifest lives at ROOT/.claude/generate-project-agents.json and is meant to be committed.
Hashes ignore line-ending differences (CRLF vs LF). Standard library only.
"""
from __future__ import annotations

import datetime as _dt
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

MANIFEST = Path(".claude") / "generate-project-agents.json"
VERSION = 3
SKILL_VERSION = "1.4.0"   # fallback; the plugin manifest is the source of truth


def _plugin_version() -> str:
    """Version from the plugin's .claude-plugin/plugin.json (scripts/ -> skill -> skills/ -> plugin root)."""
    try:
        manifest = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, IndexError):
        return SKILL_VERSION


SKILL_VERSION = _plugin_version()
MARKER_RE = re.compile(r"(<!--\s*generate-project-agents:\s*agent=)(\S+)(\s+version=)(\d+)\.(\d+)\.(\d+)(\s+skill=)(\S+)(\s*-->)")


def agent_version(path: Path):
    """(name, version) from the marker of a generated agent file, or None."""
    m = MARKER_RE.search(path.read_text(encoding="utf-8", errors="replace"))
    return (m.group(2), f"{m.group(4)}.{m.group(5)}.{m.group(6)}") if m else None
OVERRIDE_VALUES = {
    "model": {"haiku", "sonnet", "opus", "fable", "inherit"},
    "effort": {"low", "medium", "high", "xhigh", "max"},
    "permissionMode": {"default", "acceptEdits", "auto", "dontAsk", "plan"},
    "color": {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"},
    "tools": None, "disallowedTools": None, "maxTurns": None,
}


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def expand(root: Path, specs: list[str], must_exist: bool = True) -> list[Path]:
    out: list[Path] = []
    for spec in specs:
        p = Path(spec)
        if not p.is_absolute():
            p = root / p
        if any(ch in spec for ch in "*?["):
            out.extend(Path(m) for m in sorted(glob.glob(str(p), recursive=True)))
        elif p.is_dir():
            out.extend(sorted(p.rglob("*.md")))
        elif p.is_file() or not must_exist:
            out.append(p)
        else:
            print(f"warning: {spec} not found, skipped", file=sys.stderr)
    seen, unique = set(), []
    for f in out:
        r = f.resolve()
        if r not in seen:
            seen.add(r)
            unique.append(f)
    return unique


def rel(root: Path, f: Path) -> str:
    try:
        return f.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        raise SystemExit(f"error: {f} is outside {root}. Each root keeps its own manifest; run this from that root.")


def load(root: Path) -> dict:
    path = root / MANIFEST
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault("files", {})
    data.setdefault("versions", {})
    data.setdefault("settings", {}).setdefault("report_dir", "docs/agents")
    decisions = data.setdefault("decisions", {})
    decisions.setdefault("rejected", {})
    decisions.setdefault("overrides", {})
    return data


def save(root: Path, data: dict) -> Path:
    data["version"] = VERSION
    data["skill_version"] = SKILL_VERSION
    data["updated_at"] = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    out = root / MANIFEST
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return out


def record(root: Path, specs: list[str]) -> int:
    data = load(root)
    files = expand(root, specs)
    if not files:
        print("Nothing to record.")
        return 1
    recorded = unversioned = 0
    for f in files:
        r = rel(root, f)
        if f.name == "CLAUDE.md" or not r.startswith(".claude/"):
            # CLAUDE.md is the user's file; only its marked block is ours, and the markers track that.
            print(f"skipped {r}: only generated files under .claude/ are tracked", file=sys.stderr)
            continue
        digest, marker = file_hash(f), agent_version(f)
        if marker:
            old_version = data["versions"].get(r)
            if old_version == marker[1] and data["files"].get(r) not in (None, digest):
                print(f"error: {r} changed but is still v{old_version}. Bump it first:\n"
                      f"       manifest.py bump {root} {r} patch|minor|major")
                unversioned += 1
                continue
            data["versions"][r] = marker[1]
        data["files"][r] = digest
        recorded += 1
    save(root, data)
    print(f"Recorded {recorded} file(s) in {MANIFEST.as_posix()}")
    return 1 if unversioned else 0


def bump(root: Path, args: list[str]) -> int:
    if not args:
        print(__doc__)
        return 2
    level = args[1] if len(args) > 1 else "patch"
    if level not in ("patch", "minor", "major"):
        print("error: level must be patch, minor or major")
        return 2
    path = Path(args[0]) if Path(args[0]).is_absolute() else root / args[0]
    if not path.is_file():
        print(f"error: {path} not found")
        return 1
    raw = path.read_bytes().decode("utf-8")
    m = MARKER_RE.search(raw)
    if not m:
        print(f"error: {path} has no version marker, so it wasn't generated by this skill")
        return 1
    name = m.group(2)
    major, minor, patch_ = int(m.group(4)), int(m.group(5)), int(m.group(6))
    old = f"{major}.{minor}.{patch_}"
    new = {"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0", "patch": f"{major}.{minor}.{patch_ + 1}"}[level]
    raw = MARKER_RE.sub(lambda g: f"{g.group(1)}{name}{g.group(3)}{new}{g.group(7)}{SKILL_VERSION}{g.group(9)}", raw, count=1)
    raw = raw.replace(f"Agent: {name} v{old}", f"Agent: {name} v{new}")
    raw = raw.replace(f"/{name}/v{old}-", f"/{name}/v{new}-")
    path.write_bytes(raw.encode("utf-8"))
    print(f"{name}: v{old} -> v{new}")
    return 0


def forget(root: Path, specs: list[str]) -> int:
    data = load(root)
    removed = 0
    for f in expand(root, specs, must_exist=False):
        removed += data["files"].pop(rel(root, f), None) is not None
        data["versions"].pop(rel(root, f), None)
    save(root, data)
    print(f"Forgot {removed} file(s)")
    return 0


def check(root: Path) -> int:
    data = load(root)
    report = {
        "has_manifest": (root / MANIFEST).exists(),
        "unchanged": [],            # generated and untouched: safe to update
        "edited_by_user": [],       # generated, then hand-edited: ask before touching
        "deleted_by_user": [],      # generated, then removed: don't recreate without asking
        "user_owned": [],           # never generated by this skill: leave alone
        "decisions": data["decisions"],
        "settings": data["settings"],
        "agent_versions": {},      # current version per generated agent
        "generated_with_skill": data.get("skill_version"),
        "skill_version": SKILL_VERSION,
    }
    for path, digest in sorted(data["files"].items()):
        p = root / path
        if not p.exists():
            report["deleted_by_user"].append(path)
        elif file_hash(p) != digest:
            report["edited_by_user"].append(path)
        else:
            report["unchanged"].append(path)
        if p.exists() and agent_version(p):
            report["agent_versions"][agent_version(p)[0]] = agent_version(p)[1]
    agents_dir = root / ".claude" / "agents"
    if agents_dir.is_dir():
        for p in sorted(agents_dir.rglob("*.md")):
            r = p.relative_to(root).as_posix()
            if r not in data["files"]:
                report["user_owned"].append(r)
    print(json.dumps(report, indent=2))
    return 0


def decide(root: Path, args: list[str]) -> int:
    if len(args) < 2 or args[0] not in ("reject", "override", "clear"):
        print(__doc__)
        return 2
    action, name, rest = args[0], args[1], args[2:]
    data = load(root)
    dec = data["decisions"]
    if action == "reject":
        dec["rejected"][name] = " ".join(rest) or "rejected by user"
        dec["overrides"].pop(name, None)
    elif action == "override":
        pairs = dict(a.split("=", 1) for a in rest if "=" in a)
        if not pairs:
            print("override needs KEY=VALUE pairs, e.g. model=sonnet")
            return 2
        for key, value in pairs.items():
            if key not in OVERRIDE_VALUES:
                print(f"error: unknown setting '{key}' (known: {', '.join(sorted(OVERRIDE_VALUES))})")
                return 2
            allowed = OVERRIDE_VALUES[key]
            if allowed and value not in allowed and not (key == "model" and value.startswith("claude-")):
                print(f"error: '{value}' is not a valid {key} (expected one of {', '.join(sorted(allowed))})")
                return 2
        if not (root / ".claude" / "agents" / f"{name}.md").exists():
            print(f"note: no agent file for '{name}' yet; the override applies when it is created", file=sys.stderr)
        dec["overrides"].setdefault(name, {}).update(pairs)
        dec["rejected"].pop(name, None)
    else:
        dec["rejected"].pop(name, None)
        dec["overrides"].pop(name, None)
    save(root, data)
    print(f"{action}: {name}")
    return 0


def setting(root: Path, args: list[str]) -> int:
    data = load(root)
    for a in args:
        if "=" not in a:
            print("settings are KEY=VALUE, e.g. report_dir=docs/agents")
            return 2
        key, value = a.split("=", 1)
        if key != "report_dir":
            print(f"error: unknown setting '{key}' (known: report_dir)")
            return 2
        data["settings"][key] = value.replace("\\", "/").strip("/") or "docs/agents"
    if args:
        save(root, data)
    print(json.dumps(data["settings"], indent=2))
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["version"]:
        print(SKILL_VERSION)
        return 0
    if len(argv) < 2 or argv[0] not in ("record", "check", "forget", "decide", "bump", "setting"):
        print(__doc__)
        return 2
    cmd, root = argv[0], Path(argv[1])
    if cmd == "record":
        return record(root, argv[2:])
    if cmd == "forget":
        return forget(root, argv[2:])
    if cmd == "decide":
        return decide(root, argv[2:])
    if cmd == "bump":
        return bump(root, argv[2:])
    if cmd == "setting":
        return setting(root, argv[2:])
    return check(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
