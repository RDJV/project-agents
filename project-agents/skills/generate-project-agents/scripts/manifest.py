#!/usr/bin/env python3
"""Remember what generate-project-agents wrote and what the user decided, so a later run respects both.

Usage:
    python manifest.py record ROOT PATH [PATH ...]        # PATH: file, directory or glob; for a CLAUDE.md
                                                          #   the hash of its managed block is recorded
    python manifest.py check ROOT                         # JSON report for the next run; writes nothing
    python manifest.py changed ROOT                       # which generated files differ from their recorded
                                                          #   hash, and the team's plugin version; writes nothing
    python manifest.py upgraded ROOT [VERSION]            # the team now matches this plugin version
                                                          #   (default: the current one)
    python manifest.py adopt ROOT [PATH ...]              # register a hand-built team as user-owned (default:
                                                          #   .claude/agents and .claude/skills/*/SKILL.md)
    python manifest.py forget ROOT PATH [PATH ...]        # stop tracking files (e.g. a retired agent)
    python manifest.py decide ROOT reject NAME [REASON]   # user doesn't want this agent; don't propose it again
    python manifest.py decide ROOT override NAME KEY=VALUE [KEY=VALUE ...]   # e.g. model=sonnet effort=high
    python manifest.py decide ROOT clear NAME             # drop the decisions for NAME
    python manifest.py bump ROOT PATH [patch|minor|major] # raise the version of a generated agent or of the
                                                          #   generated workflow skill (default: patch)
    python manifest.py setting ROOT [KEY=VALUE ...]       # show or store project settings; KEY= removes one
    python manifest.py remove ROOT [--dry-run] [--include-edited]   # take the generated team out of the
                                                          #   project: the files this skill wrote and its
                                                          #   CLAUDE.md blocks. Hand-edited files stay unless
                                                          #   --include-edited; adopted files, hand-built
                                                          #   agents and report files always stay
    python manifest.py version                            # print the skill version

Settings: report_dir (default docs/agents), report_pattern (a full path pattern with <agent>, <subject>,
<date> and optionally <version>, for a project with its own report convention), language (en, nl, ...),
versioning (semver | project), team_mode (generated | adopted | alongside | audit-only: the user keeps a
hand-built team as it is, so a later run offers an audit and does not ask again), changelog (the project's own),
feedback (ask | never: whether a run may offer to send feedback to the plugin's maintainer),
helper_model (opus | sonnet | haiku | fable: the model the skill passes when it delegates an audit, edits
or improve task to the helper; without it the helper runs on its own model),
update_notice (on | never: whether a session start may say that the team is older than the plugin).

The manifest lives at ROOT/.claude/generate-project-agents.json and is meant to be committed. In a project
with a hand-built team it can hold settings and decisions alone: no file is registered then, and team_state
stays `unmanaged`. It keeps
team_version: the plugin version the team was generated with or last upgraded to. The first record of a
team sets it and `upgraded` moves it; no other command touches it.
Hashes ignore line-ending differences (CRLF vs LF). Paths may be given in any shell style.
Standard library only.
"""
from __future__ import annotations

import datetime as _dt
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import norm_path, norm_text, utf8_stdio  # noqa: E402
from claude_md_block import BEGIN, END, problems as block_problems, read as read_md, without_block  # noqa: E402

MANIFEST = Path(".claude") / "generate-project-agents.json"
VERSION = 5
SKILL_VERSION = "1.15.6"   # fallback; the plugin manifest is the source of truth
CHANGELOG = Path(__file__).resolve().parents[3] / "CHANGELOG.md"


def _plugin_version() -> str:
    """Version from the plugin's .claude-plugin/plugin.json (scripts/ -> skill -> skills/ -> plugin root)."""
    try:
        manifest = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, IndexError):
        return SKILL_VERSION


SKILL_VERSION = _plugin_version()
MARKER_RE = re.compile(r"(<!--\s*generate-project-agents:\s*agent=)(\S+)(\s+version=)(\d+)\.(\d+)\.(\d+)(\s+skill=)(\S+)(\s*-->)")
OVERRIDE_VALUES = {
    "model": {"haiku", "sonnet", "opus", "fable", "inherit"},
    "effort": {"low", "medium", "high", "xhigh", "max"},
    "permissionMode": {"default", "acceptEdits", "auto", "dontAsk", "plan"},
    "color": {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"},
    "tools": None, "disallowedTools": None, "maxTurns": None,
    # role skills: the agent starts without CLAUDE.md and preloads the skills that hold its rules
    "skills": None, "omitClaudeMd": {"true", "false"},
    "report": {"always", "on-findings", "never"},   # report level; lives in the prompt, not in the frontmatter
}
SETTING_VALUES = {
    "report_dir": None,
    "report_pattern": None,
    "language": None,
    "versioning": {"semver", "project"},
    # audit-only: counts only while the team is `unmanaged`; adopting it or adding agents replaces the choice
    "team_mode": {"generated", "adopted", "alongside", "audit-only"},
    "changelog": None,
    "feedback": {"ask", "never"},   # never: don't offer to send feedback to the plugin's maintainer
    # a model alias for the helper's read-and-report tasks; a delegation takes an alias, not a full model id
    "helper_model": {"opus", "sonnet", "haiku", "fable"},
    "update_notice": {"on", "never"},   # never: no line at session start when the team is older than the plugin
}
DEFAULT_REPORT_DIR = "docs/agents"


def agent_version(path: Path):
    """(name, version) from the marker of a generated agent file, or None."""
    try:
        m = MARKER_RE.search(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    return (m.group(2), f"{m.group(4)}.{m.group(5)}.{m.group(6)}") if m else None


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def block_hash(path: Path):
    """Hash of the managed block of a CLAUDE.md (markers included, LF endings); None without exactly one block."""
    if not path.is_file():
        return None
    text, _ = read_md(path)
    if BEGIN not in text or block_problems(text):
        return None
    return hashlib.sha256(text[text.index(BEGIN):text.index(END) + len(END)].encode("utf-8")).hexdigest()


def team_version(data: dict) -> tuple:
    """(version, source). recorded: set at generation or by `upgraded`. legacy: taken from a manifest written
    before 1.6, where every command refreshed the version, so read it as "this version or older"."""
    version = data.get("team_version")
    return version, (data.get("team_version_source") or "recorded") if version else "unknown"


def expand(root: Path, specs: list[str], must_exist: bool = True) -> list[Path]:
    out: list[Path] = []
    for spec in specs:
        spec = norm_text(spec)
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
    data.setdefault("files", {})        # generated by this skill: path -> hash
    data.setdefault("adopted", {})      # hand-built, registered as user-owned: path -> hash at adoption
    data.setdefault("blocks", {})       # managed CLAUDE.md blocks: path -> hash of the block
    if "team_version" not in data and data["files"] and data.get("skill_version"):
        data["team_version"], data["team_version_source"] = data["skill_version"], "legacy"
    data.setdefault("versions", {})
    data.setdefault("settings", {}).setdefault("report_dir", DEFAULT_REPORT_DIR)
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


def agents_on_disk(root: Path) -> list[str]:
    agents_dir = root / ".claude" / "agents"
    if not agents_dir.is_dir():
        return []
    return sorted(p.relative_to(root).as_posix() for p in agents_dir.rglob("*.md"))


def team_state(root: Path, data: dict | None = None) -> str:
    """none: no agents. unmanaged: a hand-built team this skill has never registered.
    adopted: a hand-built team registered as user-owned. generated: only agents this skill wrote.
    mixed: generated agents next to hand-built ones."""
    data = data if data is not None else load(root)
    on_disk = agents_on_disk(root)
    generated = {p for p in data["files"] if p.startswith(".claude/agents/")}
    generated |= {r for r in on_disk if agent_version(root / r)}
    hand_built = [r for r in on_disk if r not in generated]
    if not on_disk and not generated:
        return "none"
    if not generated:
        return "adopted" if any(r in data["adopted"] for r in hand_built) else "unmanaged"
    return "mixed" if hand_built else "generated"


def record(root: Path, specs: list[str]) -> int:
    data = load(root)
    files = expand(root, specs)
    if not files:
        print("Nothing to record.")
        return 1
    enforce_bump = data["settings"].get("versioning", "semver") != "project"
    first_team = not data["files"] and "team_version" not in data
    recorded = refused = 0
    for f in files:
        r = rel(root, f)
        if f.name == "CLAUDE.md":
            # CLAUDE.md is the user's file; only its marked block is ours, so only that block is hashed.
            digest = block_hash(f)
            if digest:
                data["blocks"][r] = digest
                recorded += 1
            else:
                print(f"skipped {r}: no managed block to record", file=sys.stderr)
            continue
        if not r.startswith(".claude/"):
            print(f"skipped {r}: only generated files under .claude/ are tracked", file=sys.stderr)
            continue
        if r in data["adopted"]:
            print(f"error: {r} is adopted (user-owned), so it can't be recorded as generated. If the user agreed "
                  f"to replace it, run: manifest.py forget {root.as_posix()} {r}")
            refused += 1
            continue
        digest, marker = file_hash(f), agent_version(f)
        if marker:
            old_version = data["versions"].get(r)
            if enforce_bump and old_version == marker[1] and data["files"].get(r) not in (None, digest):
                print(f"error: {r} changed but is still v{old_version}. Bump it first:\n"
                      f"       manifest.py bump {root.as_posix()} {r} patch|minor|major")
                refused += 1
                continue
            data["versions"][r] = marker[1]
        data["files"][r] = digest
        recorded += 1
    if first_team and data["files"]:
        data["team_version"], data["team_version_source"] = SKILL_VERSION, "recorded"
    save(root, data)
    print(f"Recorded {recorded} file(s) in {MANIFEST.as_posix()}")
    return 1 if refused else 0


def adopt(root: Path, specs: list[str]) -> int:
    """Register hand-built agents and skills as user-owned. Changes no file but the manifest."""
    data = load(root)
    files = expand(root, specs or [".claude/agents", ".claude/skills/*/SKILL.md"], must_exist=bool(specs))
    adopted = 0
    for f in files:
        r = rel(root, f)
        if not r.startswith(".claude/"):
            print(f"skipped {r}: only files under .claude/ can be adopted", file=sys.stderr)
        elif r in data["files"] or agent_version(f):
            print(f"skipped {r}: generated by this skill, so it is tracked already", file=sys.stderr)
        else:
            data["adopted"][r] = file_hash(f)
            adopted += 1
    if not adopted:
        print("Nothing to adopt.")
        return 1
    if data["settings"].get("team_mode") in (None, "audit-only"):
        has_generated = any(p.startswith(".claude/agents/") for p in data["files"])
        data["settings"]["team_mode"] = "alongside" if has_generated else "adopted"
    save(root, data)
    print(f"Adopted {adopted} file(s) as user-owned in {MANIFEST.as_posix()}; no other file was changed")
    return 0


def bumped(raw: str, level: str, skill: str | None = None) -> tuple:
    """The text of a generated agent or workflow skill with its version raised, as (text, name, old version, new
    version). The version stands in the marker and, in an agent, in the `Agent:` report line and the report path;
    in a workflow skill in its `Workflow:` line. All of them move together. `skill`
    is the plugin version whose templates the agent follows (default: the current one)."""
    m = MARKER_RE.search(raw)
    name = m.group(2)
    major, minor, patch_ = int(m.group(4)), int(m.group(5)), int(m.group(6))
    old = f"{major}.{minor}.{patch_}"
    new = {"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0", "patch": f"{major}.{minor}.{patch_ + 1}"}[level]
    raw = MARKER_RE.sub(lambda g: f"{g.group(1)}{name}{g.group(3)}{new}{g.group(7)}{skill or SKILL_VERSION}{g.group(9)}",
                        raw, count=1)
    raw = raw.replace(f"Agent: {name} v{old}", f"Agent: {name} v{new}")
    raw = raw.replace(f"Workflow: {name} v{old}", f"Workflow: {name} v{new}")
    return raw.replace(f"/{name}/v{old}-", f"/{name}/v{new}-"), name, old, new


def bump(root: Path, args: list[str]) -> int:
    if not args:
        print(__doc__)
        return 2
    level = args[1] if len(args) > 1 else "patch"
    if level not in ("patch", "minor", "major"):
        print("error: level must be patch, minor or major")
        return 2
    path = norm_path(args[0])
    path = path if path.is_absolute() else root / path
    if not path.is_file():
        print(f"error: {path} not found")
        return 1
    raw = path.read_bytes().decode("utf-8")
    m = MARKER_RE.search(raw)
    if not m:
        print(f"error: {path} has no version marker, so it wasn't generated by this skill, or it is a workflow skill "
              f"from before 1.15.6. A hand-built agent is versioned by the project's own scheme, not by this command.")
        return 1
    raw, name, old, new = bumped(raw, level)
    path.write_bytes(raw.encode("utf-8"))
    print(f"{name}: v{old} -> v{new}")
    settings = load(root)["settings"]
    if settings.get("versioning") == "project":
        where = f" and {settings['changelog']}" if settings.get("changelog") else ""
        print(f"note: this project keeps its own version scheme; update its version line{where} as well")
    return 0


def forget(root: Path, specs: list[str]) -> int:
    data = load(root)
    removed = 0
    for f in expand(root, specs, must_exist=False):
        r = rel(root, f)
        removed += (data["files"].pop(r, None) is not None) + (data["adopted"].pop(r, None) is not None)
        removed += data["blocks"].pop(r, None) is not None
        data["versions"].pop(r, None)
    save(root, data)
    print(f"Forgot {removed} file(s)")
    return 0


def changed(root: Path) -> int:
    """Generated files against the hash recorded when they were written. Writes nothing."""
    data = load(root)
    rows = []
    for path, digest in sorted(data["files"].items()):
        p = root / path
        state = "missing" if not p.exists() else ("unchanged" if file_hash(p) == digest else "changed")
        row = {"path": path, "kind": "agent" if path.startswith(".claude/agents/") else "skill", "state": state}
        if p.exists() and agent_version(p):
            row["version"] = agent_version(p)[1]
        rows.append(row)
    for r in agents_on_disk(root):
        if r not in data["files"] and agent_version(root / r):
            rows.append({"path": r, "kind": "agent", "state": "not-recorded", "version": agent_version(root / r)[1]})
    blocks = dict(data["blocks"])
    blocks.setdefault("CLAUDE.md", None)
    for path, digest in sorted(blocks.items()):
        now = block_hash(root / path)
        if digest is None and now is None:
            continue
        state = ("missing" if now is None else "not-recorded" if digest is None
                 else "unchanged" if now == digest else "changed")
        rows.append({"path": path, "kind": "claude-md-block", "state": state})
    version, source = team_version(data)
    print(json.dumps({
        "has_manifest": (root / MANIFEST).exists(),
        "plugin_version": SKILL_VERSION,
        "team_version": version,
        "team_version_source": source,   # recorded | legacy (this version or older) | unknown
        "up_to_date": source == "recorded" and version == SKILL_VERSION,
        "changelog": CHANGELOG.as_posix() if CHANGELOG.is_file() else None,
        "files": rows,
    }, indent=2))
    return 0


def upgraded(root: Path, args: list[str]) -> int:
    """Store the plugin version the team now matches. Only the improve-agents skill calls this."""
    data = load(root)
    version = args[0] if args else SKILL_VERSION
    if not data["files"]:
        print("error: no generated files are recorded here, so there is no team version to set")
        return 1
    if not re.match(r"^\d+\.\d+\.\d+$", version):
        print("error: VERSION is a plugin version such as 1.6.0")
        return 2
    old = data.get("team_version") or "unknown"
    data["team_version"], data["team_version_source"] = version, "recorded"
    save(root, data)
    print(f"team version: {old} -> {version}")
    return 0


def check(root: Path) -> int:
    data = load(root)
    version, source = team_version(data)
    report = {
        "has_manifest": (root / MANIFEST).exists(),
        "team_state": team_state(root, data),   # none | unmanaged | adopted | generated | mixed
        "unchanged": [],            # generated and untouched: safe to update
        "edited_by_user": [],       # generated, then hand-edited: ask before touching
        "deleted_by_user": [],      # generated, then removed: don't recreate without asking
        "user_owned": [],           # agents never generated by this skill: leave alone
        "user_owned_skills": [],    # skills never generated by this skill: leave alone, check for overlap
        "adopted": [],              # user-owned files registered with `adopt`
        "adopted_changed": [],      # adopted files the user changed since (expected; they own them)
        "decisions": data["decisions"],
        "settings": data["settings"],
        "agent_versions": {},      # current version per generated agent, and of the workflow skill
        "generated_with_skill": version or data.get("skill_version"),
        "skill_version": SKILL_VERSION,
        "team_version": version,            # plugin version the team was generated with or last upgraded to
        "team_version_source": source,      # recorded | legacy (this version or older) | unknown
        "blocks": {},                       # managed CLAUDE.md blocks: unchanged | edited | missing
    }
    for path, digest in sorted(data["blocks"].items()):
        now = block_hash(root / path)
        report["blocks"][path] = "missing" if now is None else ("unchanged" if now == digest else "edited")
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
    report["user_owned"] = [r for r in agents_on_disk(root) if r not in data["files"]]
    skills_dir = root / ".claude" / "skills"
    if skills_dir.is_dir():
        for p in sorted(skills_dir.glob("*/SKILL.md")):
            r = p.relative_to(root).as_posix()
            if r not in data["files"]:
                report["user_owned_skills"].append(r)
    for path, digest in sorted(data["adopted"].items()):
        p = root / path
        if p.exists():
            report["adopted"].append(path)
            if file_hash(p) != digest:
                report["adopted_changed"].append(path)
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
    settings = data["settings"]
    known = ", ".join(sorted(SETTING_VALUES))
    for a in args:
        if "=" not in a:
            print(f"settings are KEY=VALUE, e.g. report_dir=docs/agents (known: {known})")
            return 2
        key, value = a.split("=", 1)
        value = value.strip()
        if key not in SETTING_VALUES:
            print(f"error: unknown setting '{key}' (known: {known})")
            return 2
        if not value:
            settings.pop(key, None)
            continue
        allowed = SETTING_VALUES[key]
        if allowed and value not in allowed:
            print(f"error: '{value}' is not a valid {key} (expected one of {', '.join(sorted(allowed))})")
            return 2
        if key in ("report_dir", "report_pattern", "changelog"):
            value = value.replace("\\", "/").strip("/")
        if key == "report_pattern":
            missing = [t for t in ("<agent>", "<subject>", "<date>") if t not in value]
            if missing or not value.endswith(".md"):
                print("error: report_pattern must end in .md and contain <agent>, <subject> and <date> "
                      "(<version> is optional), e.g. docs/<agent>/<date>-<subject>.md")
                return 2
        if key == "language" and not re.match(r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$", value):
            print("error: language is a language code such as en, nl or pt-BR")
            return 2
        settings[key] = value
    settings.setdefault("report_dir", DEFAULT_REPORT_DIR)
    if args:
        created = not (root / MANIFEST).exists()
        save(root, data)
        if created:
            print(f"note: created {MANIFEST.as_posix()}; it holds your settings only and registers no file",
                  file=sys.stderr)
    print(json.dumps(settings, indent=2))
    return 0


def _prune(root: Path, folder: Path) -> list[str]:
    """Delete folder and its parents up to .claude when they are empty; returns what was deleted."""
    gone = []
    stop = (root / ".claude").resolve().parent
    folder = folder.resolve()
    while folder != stop and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        gone.append(folder.relative_to(root.resolve()).as_posix() + "/")
        folder = folder.parent
    return gone


def remove(root: Path, args: list[str]) -> int:
    """Take the generated team out of the project. Deletes only what this skill wrote and the user did not
    change since; everything else is named and left where it is."""
    unknown = [a for a in args if a not in ("--dry-run", "--include-edited")]
    if unknown:
        print(f"error: unknown option {unknown[0]} (known: --dry-run, --include-edited)")
        return 2
    dry, include_edited = "--dry-run" in args, "--include-edited" in args
    if not (root / MANIFEST).exists():
        marked = [r for r in agents_on_disk(root) if agent_version(root / r)]
        print(f"Nothing to remove: there is no {MANIFEST.as_posix()} here, so nothing is recorded as generated.")
        if marked:
            print("These agents carry the generator's marker but are not recorded; delete them by hand if you "
                  "want them gone:\n  " + "\n  ".join(marked))
        return 1
    data = load(root)
    delete, keep, gone = [], [], []
    for path, digest in sorted(data["files"].items()):
        p = root / path
        if not p.exists():
            gone.append(path)
        elif file_hash(p) == digest or include_edited:
            delete.append(path)
        else:
            keep.append(path)
    blocks, block_errors = [], []
    for path in sorted(set(data["blocks"]) | {"CLAUDE.md"}):
        p = root / path
        if not p.is_file():
            continue
        text, _ = read_md(p)
        if BEGIN not in text:
            continue
        if block_problems(text):
            block_errors.append(f"{path}: {'; '.join(block_problems(text))}")
        else:
            blocks.append(path)
    unrecorded = [r for r in agents_on_disk(root) if r not in data["files"] and agent_version(root / r)]
    hand_built = [r for r in agents_on_disk(root) if r not in data["files"] and not agent_version(root / r)]
    keep_manifest = bool(keep or data["adopted"])
    report_dir = data["settings"].get("report_dir", DEFAULT_REPORT_DIR)

    verb = "Would delete" if dry else "Deleted"
    pruned: list[str] = []
    if not dry:
        for path in delete:
            (root / path).unlink()
            pruned += _prune(root, (root / path).parent)
        for path in blocks:
            p = root / path
            text, newline = read_md(p)
            new = without_block(text)
            if new:
                p.write_bytes(new.replace("\n", newline).encode("utf-8"))
            else:
                p.unlink()
        for path in delete + gone:
            data["files"].pop(path, None)
            data["versions"].pop(path, None)
        for path in blocks:
            data["blocks"].pop(path, None)
        if keep_manifest:
            if not data["files"]:
                data.pop("team_version", None)
                data.pop("team_version_source", None)
            save(root, data)
        else:
            (root / MANIFEST).unlink()
            pruned += _prune(root, (root / MANIFEST).parent)

    for path in delete:
        print(f"{verb}: {path}")
    for path in blocks:
        print(f"{'Would remove' if dry else 'Removed'} the managed block: {path}")
    for path in pruned:
        print(f"Deleted the empty folder: {path}")
    for path in keep:
        print(f"Kept, edited by hand since it was generated: {path}   (--include-edited deletes it too)")
    for path in unrecorded:
        print(f"Kept, generated but not recorded: {path}   (delete it by hand)")
    for path in sorted(set(hand_built) | {a for a in data["adopted"] if (root / a).exists()}):
        print(f"Kept, yours: {path}")
    for line in block_errors:
        print(f"Kept, the block can't be removed safely: {line}")
    if (root / report_dir).is_dir():
        print(f"Kept, the reports the agents wrote: {report_dir}/")
    if keep_manifest:
        why = "it still tracks the files that were kept" if keep else "it still registers your own team"
        print(f"{'Would keep' if dry else 'Kept'} {MANIFEST.as_posix()}: {why}")
    else:
        print(f"{verb}: {MANIFEST.as_posix()} (your stored choices go with it)")
    if dry:
        print("Dry run: nothing was changed.")
    return 1 if block_errors else 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["version"]:
        print(SKILL_VERSION)
        return 0
    commands = ("record", "check", "changed", "upgraded", "adopt", "forget", "decide", "bump", "setting", "remove")
    if len(argv) < 2 or argv[0] not in commands:
        print(__doc__)
        return 2
    cmd, root = argv[0], norm_path(argv[1])
    if cmd == "record":
        return record(root, argv[2:])
    if cmd == "changed":
        return changed(root)
    if cmd == "upgraded":
        return upgraded(root, argv[2:])
    if cmd == "adopt":
        return adopt(root, argv[2:])
    if cmd == "forget":
        return forget(root, argv[2:])
    if cmd == "decide":
        return decide(root, argv[2:])
    if cmd == "bump":
        return bump(root, argv[2:])
    if cmd == "setting":
        return setting(root, argv[2:])
    if cmd == "remove":
        return remove(root, argv[2:])
    return check(root)


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
