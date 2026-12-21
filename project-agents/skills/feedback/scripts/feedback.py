#!/usr/bin/env python3
"""Prepare feedback for the maintainer of this plugin, and check it before anyone shares it.

Usage:
    python feedback.py list                           # every draft in the temp directory: title, kind, date, state
    python feedback.py new improvement|idea           # write a draft template to the system temp directory
    python feedback.py check DRAFT [--root PROJECT] [--name NAME ...]
    python feedback.py link DRAFT [DRAFT ...]         # per approved draft: title, a prefilled issue link, the gh command
    python feedback.py posted DRAFT ISSUE_URL         # record that the draft was posted as that issue

Nothing here sends anything. `check` looks for text that identifies the project or a person, because the
issue will be public: names (from --name, and with --root the project's folder, package and git names),
e-mail addresses, absolute paths, secrets, links, ticket keys and long quotes. Exit code 1 when something
must be fixed first. `link` only prints (and saves the body without its title line next to the draft, for
the gh command): the person posts, or says yes to the command. It prints the gh command only when the
GitHub CLI is installed and signed in on this machine; otherwise it says why not and gives the link alone.

A draft starts with its consent pending. The session changes that line only after the user's yes to the exact
text, and `link` refuses a draft whose consent is still pending. `link` and `posted` keep the state of a draft
in a file next to it (<draft>.state.json), so `list` can tell a template, a draft, an approved, a linked and a
posted one apart. `check` prints a search link for issues on the same subject (it sends nothing); `link`, which
runs after the yes, also searches with the GitHub CLI when it is signed in. `new` removes templates that were
never filled and are more than a day old.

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
PENDING = "Pending: the user has not approved this text yet."
APPROVED = "The user read this text and approved posting it. Quotes from project files: none."
APPROVED_RE = re.compile(r"^The user read this text and approved posting it\.", re.M)
UNFILLED_RE = re.compile(r"^#\s*<|<(?:one line|the project|what |how |generate \|)", re.M)
STOPWORDS = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "with", "when", "no", "not", "is", "it",
             "by", "from", "that", "this", "its", "per", "should", "be", "as", "at", "one", "two", "three"}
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

{pending}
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

{pending}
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


def drafts_dir() -> Path:
    return Path(tempfile.gettempdir()) / "project-agents"


def state_file(draft: Path) -> Path:
    return draft.with_name(draft.stem + ".state.json")


def read_state(draft: Path) -> dict:
    try:
        return json.loads(state_file(draft).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(draft: Path, **values: str) -> None:
    data = read_state(draft)
    data.update(values)
    state_file(draft).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def draft_state(draft: Path, text: str) -> str:
    """template | draft, consent pending | approved | linked <date> | posted <url> | old format"""
    record = read_state(draft)
    if record.get("posted"):
        return f"posted {record['posted']}"
    if record.get("linked"):
        return f"linked {record['linked'][:10]}, not recorded as posted"
    if UNFILLED_RE.search(text):
        return "template, not filled"
    if PENDING in text:
        return "draft, consent pending"
    if APPROVED_RE.search(text):
        m = re.search(r"^Plugin version:\s*(\d+)\.(\d+)", text, flags=re.M)
        old = bool(m) and (int(m.group(1)), int(m.group(2))) < (1, 10)
        return "old format: approval unknown" if old else "approved, not linked"
    return "draft, no consent line"


def title_words(title: str) -> list[str]:
    """The main words of a title, for a search on the same subject."""
    words = re.findall(r"[A-Za-z][\w-]+", re.sub(r"^\[(feedback|idea)\]\s*", "", title))
    return [w for w in words if w.lower() not in STOPWORDS][:6]


def search_link(title: str, repo: str) -> str:
    query = " ".join(["is:issue"] + title_words(title))
    return f"https://github.com/{repo}/issues?{urllib.parse.urlencode({'q': query})}"


def similar_issues(title: str, repo: str) -> list[str]:
    """Issues in the repository whose title shares the main words; with a signed-in GitHub CLI only."""
    gh = shutil.which("gh")
    words = title_words(title)
    if not gh or not words:
        return []
    found: dict[int, str] = {}
    for word in words[:4]:     # one word at a time: a search on all of them finds only near-copies
        try:
            out = subprocess.run([gh, "issue", "list", "--repo", repo, "--state", "all", "--limit", "5",
                                  "--search", f"{word} in:title", "--json", "number,title,state"],
                                 capture_output=True, text=True, timeout=20)
            for issue in json.loads(out.stdout or "[]") if out.returncode == 0 else []:
                found[issue["number"]] = f"#{issue['number']} ({issue['state'].lower()}) {issue['title']}"
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            return []
    return [found[n] for n in sorted(found, reverse=True)][:8]


def list_drafts() -> int:
    folder = drafts_dir()
    drafts = [p for p in folder.glob("*.md") if not p.name.endswith(".body.md")] if folder.is_dir() else []
    if not drafts:
        print(f"No drafts in {folder.as_posix()}.")
        return 0
    print(f"Drafts in {folder.as_posix()}, newest first:")
    for draft in sorted(drafts, key=lambda p: p.stat().st_mtime, reverse=True):
        text = draft.read_text(encoding="utf-8", errors="replace")
        title, _ = title_and_body(text)
        stamp = _dt.datetime.fromtimestamp(draft.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        print(f"- {stamp}  {draft.name}\n    {title}\n    state: {draft_state(draft, text)}")
    return 0


def remove_stale_templates(folder: Path) -> int:
    """Templates that were never filled and are more than a day old: nobody will finish them."""
    removed = 0
    limit = _dt.datetime.now().timestamp() - 24 * 3600
    for draft in folder.glob("feedback-*.md"):
        try:
            if (not draft.name.endswith(".body.md") and draft.stat().st_mtime < limit
                    and UNFILLED_RE.search(draft.read_text(encoding="utf-8", errors="replace"))):
                draft.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def link(drafts: list[str], repo: str) -> int:
    texts = []
    for name in drafts:
        draft = Path(os.path.expanduser(name.strip("'\"")))
        try:
            texts.append((draft, draft.read_text(encoding="utf-8")))
        except OSError as exc:
            print(f"error: can't read the draft: {exc}")
            return 1
    pending = [d.name for d, text in texts if not APPROVED_RE.search(text) or PENDING in text]
    if pending:
        print(f"error: consent is still pending in {', '.join(pending)}. Show the user the whole text; after their "
              f"yes, replace the line '{PENDING}' with '{APPROVED}' (name approved quotes), then run link again.")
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
        similar = similar_issues(title, repo) if state == "ready" else []
        if similar:
            print("Issues with words of this title (open and closed); compare before posting:")
            print("".join(f"  {line}\n" for line in similar), end="")
        elif state == "ready":
            print("No issue in the repository shares the main words of this title.")
        else:
            print(f"Issues on the same subject, to compare before posting:\n  {search_link(title, repo)}")
        write_state(draft, linked=_dt.datetime.now().isoformat(timespec="seconds"))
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
    if "<" in text and UNFILLED_RE.search(text):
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
    if argv == ["list"]:
        return list_drafts()
    if len(argv) == 3 and argv[0] == "posted":
        draft = Path(os.path.expanduser(argv[1].strip("'\"")))
        if not draft.is_file():
            print(f"error: no draft at {draft}")
            return 1
        if not re.match(rf"https://github\.com/{re.escape(repo)}/issues/\d+$", argv[2], flags=re.I):
            print(f"error: expected the issue's address, https://github.com/{repo}/issues/<number>")
            return 2
        write_state(draft, posted=argv[2])
        print(f"Recorded: {draft.name} was posted as {argv[2]}")
        return 0
    if len(argv) == 2 and argv[0] == "new" and argv[1] in TEMPLATES:
        folder = drafts_dir()
        folder.mkdir(parents=True, exist_ok=True)
        removed = remove_stale_templates(folder)
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        draft = folder / f"feedback-{argv[1]}-{stamp}.md"
        number = 1
        while draft.exists():      # two sessions, or two drafts, in the same second
            number += 1
            draft = folder / f"feedback-{argv[1]}-{stamp}-{number}.md"
        draft.write_text(TEMPLATES[argv[1]].format(version=version, pending=PENDING), encoding="utf-8")
        if removed:
            print(f"Removed {removed} unfilled template(s) older than a day.")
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
        if PENDING in text:
            print("consent:  pending. Change that line only after the user said yes to this exact text.")
        if not must:
            print(f"same subject? Issues with words of this title (a link; nothing is sent):\n"
                  f"          {search_link(title_and_body(text)[0], repo)}")
        print(f"\n{len(must)} to fix, {len(warn)} to look at. "
              + ("Fix these before showing the draft to the user." if must else
                 "Nothing blocks the draft; the user still reads and approves the exact text."))
        return 1 if must else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
