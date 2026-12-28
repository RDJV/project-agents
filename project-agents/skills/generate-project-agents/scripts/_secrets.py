"""Leads on secrets in the files git tracks, for scan_project.py.

A lead is a file, a line and a kind. The value never leaves this module: not in the result, not in an error.
This is a check on common patterns, not a secret scan: it reads the current files only, not the history, and an
empty result proves nothing. Standard library only; reads only.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

MAX_FILES = 5000
MAX_BYTES = 512_000
MAX_LEADS = 20
SKIPPED = re.compile(r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|[\w.-]+\.lock|go\.sum)$"
                     r"|\.(min\.js|min\.css|map|svg|png|jpe?g|gif|ico|webp|pdf|zip|gz|jar|woff2?|ttf|mp4)$", re.I)
# files in which a value without quotes is still a value; in code it is a variable or a call
CONFIG_FILE = re.compile(r"(^|/)\.env[\w.-]*$|\.(env|ya?ml|properties|ini|conf|cfg|toml|tfvars)$", re.I)
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|fixtures?|testdata|mocks?)/|[._-](test|spec)\.\w+$|(^|/)test_", re.I)

TOKENS = (
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ ){0,3}PRIVATE KEY")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_[A-Za-z0-9_]{60}")),
    ("GitLab token", re.compile(r"\bglpat-[\w-]{20}")),
    ("Slack token", re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10}|hooks\.slack\.com/services/T\w+/B\w+/\w{10}")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{16}")),
    ("Google API key", re.compile(r"\bAIza[\w-]{35}")),
    ("AI provider key", re.compile(r"\bsk-(?:ant|proj)-[\w-]{20}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
)
URL = re.compile(r"\b[a-z][a-z0-9+.-]{1,20}://([^\s/:@'\"]{1,100}):([^\s/@'\"]{3,200})@([\w.-]+)", re.I)
ASSIGNED = re.compile(r"(?:password|passwd|passphrase|(?<![a-z])pass|secret|token|api[_-]?key|(?:access|private|secret)[_-]?key)"
                      r"['\"]?\s*(?::|=>?)\s*(?:(['\"])([^'\"\s]{8,200})\1|([^\s'\"#,;]{8,200})\s*(?:#.*)?$)", re.I)
PLACEHOLDER = re.compile(r"[$<>{}()%\[\]]|\*\*|x{4}|\.\.\.|change.?me|example|placeholder|your|dummy|sample|fake"
                         r"|^(?:/|\./|\.\./|file:|https?:)", re.I)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal"}


def is_value(value: str) -> bool:
    """A literal that could be a real credential: letters and digits mixed, and no placeholder or reference."""
    return bool(re.search(r"[A-Za-z]", value) and re.search(r"\d", value)) and not PLACEHOLDER.search(value)


def kind_of(line: str, config: bool) -> str | None:
    """What kind of secret this line seems to hold, or None."""
    for kind, pattern in TOKENS:
        if pattern.search(line):
            return kind
    for m in URL.finditer(line):
        user, password, host = m.groups()
        if user != password and host.lower() not in LOCAL_HOSTS and not PLACEHOLDER.search(password):
            return "credentials in a URL"
    for m in ASSIGNED.finditer(line):
        if (m.group(2) or config) and is_value(m.group(2) or m.group(3)):
            return "password, token or key in an assignment"
    return None


WHOLE_TOKENS = [(kind, re.compile(pattern.pattern + r"[\w+/=-]*")) for kind, pattern in TOKENS]
# inside a command a value ends at the next space, not at the end of the line
IN_COMMAND = re.compile(ASSIGNED.pattern.split("(?:(['", 1)[0] + r"['\"]?([^\s'\"#,;]{8,200})", re.I)


def masked(value):
    """The same strings, lists and dicts with every value that looks like a secret replaced by its kind. The scan
    quotes lines of the project (CI commands, package scripts), and one of those can hold a token."""
    if isinstance(value, dict):
        return {k: masked(v) for k, v in value.items()}
    if isinstance(value, list):
        return [masked(v) for v in value]
    if not isinstance(value, str):
        return value
    for kind, pattern in WHOLE_TOKENS:
        value = pattern.sub(f"[{kind}]", value)
    value = URL.sub(lambda m: m.group(0) if PLACEHOLDER.search(m.group(2))
                    else m.group(0).replace(f":{m.group(2)}@", ":[password]@"), value)
    return IN_COMMAND.sub(lambda m: m.group(0).replace(m.group(1), "[value]") if is_value(m.group(1))
                          else m.group(0), value)


def tracked(proj: Path) -> list[str] | None:
    try:
        done = subprocess.run(["git", "-C", str(proj), "ls-files", "-z"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return [f for f in done.stdout.decode("utf-8", errors="replace").split("\0") if f] if done.returncode == 0 else None


def secret_leads(proj: Path, skip: set[Path] = frozenset()) -> dict:
    """The leads in the tracked files of proj, without the folders in `skip` (projects with an entry of their own).
    `checked` is False without git or outside a repository; `complete` is False when files were left out."""
    files = tracked(proj)
    out = {"checked": files is not None, "complete": files is not None, "total": 0, "leads": []}
    leads, read = [], 0
    for rel in files or []:
        path = proj / rel
        if SKIPPED.search(rel) or (skip and any(p in skip for p in path.resolve().parents)):
            continue
        try:
            if path.is_symlink() or not path.is_file():   # a link can lead out of the repository
                continue
            if read >= MAX_FILES or path.stat().st_size > MAX_BYTES:
                out["complete"] = False
                continue
            raw = path.read_bytes()
        except OSError:
            out["complete"] = False
            continue
        read += 1
        if b"\0" in raw[:4096]:
            continue
        config = bool(CONFIG_FILE.search(rel))
        for number, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            kind = kind_of(line[:5000], config)
            if kind:
                leads.append({"file": rel, "line": number, "kind": kind, "in_test": bool(TEST_FILE.search(rel))})
    leads.sort(key=lambda lead: lead["in_test"])   # stable: a value in a test is more often made up
    out["total"], out["leads"] = len(leads), leads[:MAX_LEADS]
    return out
