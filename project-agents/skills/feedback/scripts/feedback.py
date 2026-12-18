#!/usr/bin/env python3
"""Prepare feedback for the maintainer of this plugin, and check it before anyone shares it.

Usage:
    python feedback.py new improvement|idea           # write a draft template to the system temp directory
    python feedback.py check DRAFT [--root PROJECT] [--name NAME ...]
    python feedback.py link DRAFT [DRAFT ...]         # per draft: title, a prefilled issue link, the gh command

Nothing here sends anything. `check` looks for text that identifies the project or a person, because the
issue will be public: names (from --name, and with --root the project's folder, package and git names),
e-mail addresses, absolute paths, secrets, links, ticket keys and long quotes. Exit code 1 when something
must be fixed first. `link` only prints (and saves the body without its title line next to the draft, for
the gh command): the person posts, or says yes to the command. It prints the gh command only when the
GitHub CLI is installed and signed in on this machine; otherwise it says why not and gives the link alone.

The draft is a Markdown file: the first line is `# <title>`, and a line `Kind: improvement` or `Kind: idea`
decides the title prefix. Drafts live in the system temp directory, never in the project.
Standard library only.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

FALLBACK_REPO = "RDJV/project-agents"
GENERIC = {"app", "apps", "api", "web", "src", "main", "master", "test", "tests", "docs", "core", "server", "client",
           "frontend", "backend", "project", "workspace", "repo", "code", "user", "admin", "root", "home"}
KNOWN_KEYS = {"UTF-8", "UTF-16", "ISO-8601", "SHA-1", "SHA-256", "SHA-512", "PROJ-123", "ABC-123", "RFC-2119"}

TEMPLATES = {
    "improvement": """# <one line: what should work better>

Kind: improvement
Plugin version: {version}
Run: <generate | audit | adopt | alongside | replace | refresh>

## Context

<the project in general terms only: stack, size of the team of agents, language. No names.>

## What happened

<what the skill or a script did, and where it fell short>

## What had to be improvised

<what the session or the user had to work out by hand>

## Requested improvements

1. **<short name>.** <what should change, and why>

## Acceptance

- <how to tell that it works>

## Consent

The user read this text and approved posting it. Quotes from project files: none.
""",
    "idea": """# <one line: the idea>

Kind: idea
Plugin version: {version}

## Context

<the project in general terms only: stack, size of the team of agents, language. No names.>

## What this project does

<the structure, agent, convention or workflow, described in your own words>

## Why it works

<what it prevents or makes easier, with what was observed>

## How the plugin could use it

1. **<short name>.** <where it would fit: catalog, contracts, scanner, workflow template>

## Consent

The user read this text and approved posting it. Quotes from project files: none.
""",
}


def plugin_info() -> tuple[str, str]:
    """(version, owner/repo) from the plugin manifest; scripts/ -> feedback/ -> skills/ -> plugin root."""
    version, repo = "unknown", FALLBACK_REPO
    try:
        data = json.loads((Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json")
                          .read_text(encoding="utf-8"))
        version = str(data.get("version") or version)
        m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", str(data.get("repository") or ""))
        if m:
            repo = m.group(1)
    except (OSError, ValueError, IndexError):
        pass
    return version, repo


def git(root: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def gh_state() -> str:
    """`ready`, `not signed in` or `missing`: whether a `gh issue create` command would work here."""
    gh = shutil.which("gh")
    if not gh:
        return "missing"
    try:
        status = subprocess.run([gh, "auth", "status"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "not signed in"
    return "ready" if status.returncode == 0 else "not signed in"


def link(drafts: list[str], repo: str) -> int:
    texts = []
    for name in drafts:
        draft = Path(os.path.expanduser(name.strip("'\"")))
        try:
            texts.append((draft, draft.read_text(encoding="utf-8")))
        except OSError as exc:
            print(f"error: can't read the draft: {exc}")
            return 1
    state = gh_state()
    print(f"Repository: https://github.com/{repo}")
    print({"ready": "GitHub CLI: installed and signed in; the command below would work.",
           "not signed in": "GitHub CLI: installed but not signed in, so don't offer to run it. Use the link; "
                            "`gh auth login` signs in.",
           "missing": "GitHub CLI: not installed, so don't offer to run it. Use the link; "
                      "https://cli.github.com has the installer."}[state])
    for number, (draft, text) in enumerate(texts, 1):
        title, body = title_and_body(text)
        query = urllib.parse.urlencode({"title": title, "body": body})
        if len(texts) > 1:
            print(f"\nDraft {number} of {len(texts)}: {draft.name}")
        print(f"Title: {title}")
        if len(query) < 7000:
            print(f"Prefilled issue (opens in the browser; nothing is posted until the person submits it):\n"
                  f"  https://github.com/{repo}/issues/new?{query}")
        else:
            print("The text is too long for a prefilled link; "
                  + ("use the command below, or " if state == "ready" else "")
                  + f"paste the text into\n  https://github.com/{repo}/issues/new")
        if state == "ready":
            body_file = draft.with_name(draft.stem + ".body.md")
            body_file.write_text(body, encoding="utf-8")
            safe_title = title.replace('"', "'")
            print(f"Command (posts publicly under the person's own GitHub account; run only after their yes):\n"
                  f'  gh issue create --repo {repo} --title "{safe_title}" --body-file "{body_file.resolve().as_posix()}"')
    return 0


def project_names(root: Path) -> set[str]:
    """Names that would identify the project or its people: folder, package, git remote, git user."""
    names = {root.name}
    for rel, pattern in (("package.json", r'"name"\s*:\s*"([^"]+)"'), ("pyproject.toml", r'^name\s*=\s*["\']([^"\']+)'),
                         ("pom.xml", r"<artifactId>\s*([^<\s]+)"), ("composer.json", r'"name"\s*:\s*"([^"]+)"')):
        try:
            m = re.search(pattern, (root / rel).read_text(encoding="utf-8", errors="replace"), flags=re.M)
        except OSError:
            continue
        if m:
            names.update(part for part in re.split(r"[/@]", m.group(1)) if part)
    remote = git(root, "remote", "get-url", "origin")
    m = re.search(r"[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?$", remote)
    if m:
        names.update(m.groups())
    user, mail = git(root, "config", "user.name"), git(root, "config", "user.email")
    names.update(part for part in user.split() if part)
    if user:
        names.add(user)
    if "@" in mail:
        names.add(mail)
        domain = mail.split("@", 1)[1].split(".")[0]
        if domain not in ("gmail", "outlook", "hotmail", "users", "icloud", "proton", "yahoo", "live"):
            names.add(domain)
    return {n for n in names if len(n) >= 3 and n.lower() not in GENERIC}


def check_text(text: str, names: set[str], repo: str) -> tuple[list[str], list[str]]:
    must, warn = [], []
    in_code, code_start, code_len = False, 0, 0
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            if in_code and code_len > 15:
                warn.append(f"line {code_start}: a code block of {code_len} lines. Is it a quote from the project? "
                            "Describe it in words unless the user approved the quote.")
            in_code, code_start, code_len = not in_code, no, 0
            continue
        code_len += in_code
        for name in sorted(names, key=len, reverse=True):
            if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", line, flags=re.I):
                must.append(f"line {no}: names '{name}', which identifies the project or a person")
        for m in re.finditer(r"[\w.+-]+@[\w-]+\.[\w.-]+", line):
            if m.group(0) not in names:
                must.append(f"line {no}: e-mail address {m.group(0)}")
        if re.search(r"(?<![\w/])(?:[A-Za-z]:[\\/][\w.-]|/(?:Users|home)/[\w.-])", line):
            must.append(f"line {no}: an absolute path, which shows a user name or machine layout")
        if re.search(r"ghp_\w{20,}|github_pat_\w{20,}|\bsk-[\w-]{20,}|\bAKIA[0-9A-Z]{16}\b|xox[abp]-[\w-]{10,}|-----BEGIN ",
                     line) or re.search(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*['\"]?[\w/+.-]{8,}", line):
            must.append(f"line {no}: looks like a secret or credential")
        for m in re.finditer(r"https?://[^\s)>\]]+", line):
            if f"github.com/{repo}".lower() not in m.group(0).lower():
                warn.append(f"line {no}: link {m.group(0)[:60]} — does it point at the project or its organisation?")
        for m in re.finditer(r"(?<![\w-])[A-Z][A-Z0-9]{1,9}-\d+(?![\w-])", line):
            if m.group(0) not in KNOWN_KEYS:
                warn.append(f"line {no}: {m.group(0)} looks like a ticket key; use a neutral one such as PROJ-123")
    if "<" in text and re.search(r"^#\s*<|<(?:one line|the project|what |how |generate \|)", text, flags=re.M):
        must.append("the draft still has unfilled <...> template text")
    if not re.search(r"^#\s+\S", text, flags=re.M):
        must.append("the first line must be the title: '# <title>'")
    if not re.search(r"^Kind:\s*(improvement|idea)\s*$", text, flags=re.M):
        must.append("missing the line 'Kind: improvement' or 'Kind: idea'")
    if len(text) > 8000:
        warn.append(f"the draft is {len(text)} characters; a focused issue is easier to act on (aim under 6000)")
    return must, warn


def title_and_body(text: str) -> tuple[str, str]:
    lines = text.replace("\r\n", "\n").strip().split("\n")
    title = lines[0].lstrip("#").strip() if lines and lines[0].startswith("#") else "feedback"
    kind = re.search(r"^Kind:\s*(improvement|idea)\s*$", text, flags=re.M)
    prefix = "[idea]" if kind and kind.group(1) == "idea" else "[feedback]"
    return f"{prefix} {title}", "\n".join(lines[1:]).strip() + "\n"


def main(argv: list[str]) -> int:
    version, repo = plugin_info()
    if len(argv) == 2 and argv[0] == "new" and argv[1] in TEMPLATES:
        folder = Path(tempfile.gettempdir()) / "project-agents"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        draft = folder / f"feedback-{argv[1]}-{stamp}.md"
        draft.write_text(TEMPLATES[argv[1]].format(version=version), encoding="utf-8")
        print(f"Draft: {draft.resolve().as_posix()}")
        print(f"It goes to https://github.com/{repo}/issues only after the user approved the exact text.")
        return 0
    if len(argv) >= 2 and argv[0] == "link":
        return link(argv[1:], repo)
    if len(argv) >= 2 and argv[0] == "check":
        draft = Path(os.path.expanduser(argv[1].strip("'\"")))
        try:
            text = draft.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: can't read the draft: {exc}")
            return 1
        names: set[str] = set()
        rest = argv[2:]
        while rest:
            flag = rest.pop(0)
            if flag == "--root" and rest:
                names |= project_names(Path(os.path.expanduser(rest.pop(0).strip("'\""))).resolve())
            elif flag == "--name" and rest:
                names.add(rest.pop(0))
            else:
                print(f"error: unknown argument {flag}")
                return 2
        must, warn = check_text(text, names, repo)
        for line in must:
            print(f"must fix: {line}")
        for line in warn:
            print(f"check:    {line}")
        print(f"\n{len(must)} to fix, {len(warn)} to look at. "
              + ("Fix these before showing the draft to the user." if must else
                 "Nothing blocks the draft; the user still reads and approves the exact text."))
        return 1 if must else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
