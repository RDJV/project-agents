#!/usr/bin/env python3
"""Prepare feedback for the maintainer of this plugin, and check it before anyone shares it.

Usage:
    python feedback.py list                           # every draft in the temp directory: title, kind, date, state
    python feedback.py new improvement|idea           # write a draft template to the system temp directory
    python feedback.py checks [--run RUN] [--root PROJECT]   # changes of the plugin that wait for a real run
    python feedback.py new result CHECK [--root PROJECT]     # a draft with the outcome of one of those checks
    python feedback.py check DRAFT [--root PROJECT] [--name NAME ...]
    python feedback.py link DRAFT [DRAFT ...]         # per approved draft: title, a prefilled issue link, the gh command
    python feedback.py posted DRAFT ISSUE_URL         # record that the draft was posted as that issue (or comment)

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

A result answers one of the open checks in ../references/open-checks.json, pass or fail, and goes to the issue
of that check as a comment. `checks --run RUN` names only the checks that kind of run can answer, for a team like
the one in --root, that were not yet reported from this machine. RUN: generate, audit, improve, retro, streamline,
models or feedback. `check` refuses a result without an outcome or evidence, and one from a version that does not
have the change yet.

The draft is a Markdown file: the first line is `# <title>`, and a line `Kind: improvement`, `Kind: idea` or
`Kind: result` decides the title prefix. Drafts live in the system temp directory, never in the project.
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

SHARED = Path(__file__).resolve().parents[2] / "generate-project-agents" / "scripts"
sys.path.insert(0, str(SHARED))
import manifest as team_manifest  # noqa: E402
from _paths import claude_code_version, utf8_stdio  # noqa: E402

CHECKS_FILE = Path(__file__).resolve().parents[1] / "references" / "open-checks.json"
RUNS = ("generate", "audit", "improve", "retro", "streamline", "models", "feedback")
OUTCOMES = ("pass", "partly", "fail")
FALLBACK_REPO = "RDJV/project-agents"
GENERIC = {"app", "apps", "api", "web", "src", "main", "master", "test", "tests", "docs", "core", "server", "client",
           "frontend", "backend", "project", "workspace", "repo", "code", "user", "admin", "root", "home"}
PENDING = "Pending: the user has not approved this text yet."
APPROVED = "The user read this text and approved posting it. Quotes from project files: none."
APPROVED_RE = re.compile(r"^The user read this text and approved posting it\.", re.M)
UNFILLED_RE = re.compile(r"^#\s*<|<(?:one line|the project|what |how |generate \||pass \|)", re.M)
KIND_RE = re.compile(r"^Kind:\s*(improvement|idea|result)\s*$", re.M)
PREFIXES = {"improvement": "[feedback]", "idea": "[idea]", "result": "[result]"}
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
    "result": """# {title}

Kind: result
Check: {check} (#{issue})
Outcome: <pass | partly | fail>
Plugin version: {version}
Team: {team}
Claude Code: {claude_code}

## Passes when

{passes}

## Context

<the project in general terms only: stack, size of the team of agents, language. No names.>

## Measured

<what a script or a file showed, with the name of the script: numbers, versions, states. Or: nothing>

## Seen in the session

<what the session saw happen but no script counted. Or: nothing>

## What fell short

<what did not hold, and what would fix it. Or: nothing>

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


def version_tuple(text: str) -> tuple:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g or 0) for g in m.groups()) if m else ()


def open_checks() -> list[dict]:
    try:
        return json.loads(CHECKS_FILE.read_text(encoding="utf-8"))["checks"]
    except (OSError, ValueError, KeyError):
        return []


def find_check(name: str) -> dict | None:
    return next((c for c in open_checks() if c["id"] == name), None)


def team_info(root: Path | None) -> dict:
    """kind: generated | hand-built | none | unknown; version: the plugin version a generated team matches."""
    if root is None:
        return {"kind": "unknown", "version": "", "feedback": ""}
    try:
        data = team_manifest.load(root)
        state = team_manifest.team_state(root, data)
    except (OSError, ValueError, AttributeError, TypeError):
        return {"kind": "unknown", "version": "", "feedback": ""}
    kind = {"generated": "generated", "mixed": "generated", "none": "none"}.get(state, "hand-built")
    return {"kind": kind, "version": (team_manifest.team_version(data)[0] or "") if kind == "generated" else "",
            "feedback": data["settings"].get("feedback") or ""}


def not_for(check: dict, team: dict, version: str) -> str:
    """Why this team or plugin version can't answer the check; empty when it can, or when that is unknown."""
    if team["kind"] == "none":
        return "there is no team here"
    if team["kind"] != "unknown" and check["team"] not in ("any", team["kind"]):
        return f"needs a {check['team']} team"
    on_team = check["team"] == "generated"
    have = team["version"] if on_team else version
    if version_tuple(have) and version_tuple(have) < version_tuple(check["since"]):
        return f"needs {'a team at' if on_team else 'plugin version'} {check['since']} or newer, this is {have}"
    return ""


def reported() -> dict[str, list[tuple[str, str]]]:
    """Results posted from this machine: check id -> [(outcome, plugin version)]."""
    found: dict[str, list[tuple[str, str]]] = {}
    folder = drafts_dir()
    for draft in sorted(folder.glob("feedback-result-*.md")) if folder.is_dir() else []:
        if draft.name.endswith(".body.md") or not read_state(draft).get("posted"):
            continue
        fields = result_fields(draft.read_text(encoding="utf-8", errors="replace"))
        found.setdefault(fields["check"], []).append((fields["outcome"], fields["version"]))
    return found


def list_checks(run: str | None, root: Path | None) -> int:
    version, repo = plugin_info()
    team, done = team_info(root), reported()
    if run and team["feedback"] == "never":
        print("Feedback offers are off in this project (feedback=never): offer nothing.")
        return 0
    shown, skipped = [], []
    for check in open_checks():
        if run and check["run"] != run:
            continue
        why = not_for(check, team, version)
        mine = done.get(check["id"], [])
        if run and (why or any(outcome == "pass" or v == version for outcome, v in mine)):
            continue
        (skipped if why else shown).append((check, why, mine))
    if not shown and not skipped:
        print(f"No open check for {'this run' if run else 'this plugin version'}: nothing to report as a result.")
        return 0
    if shown:
        print("Open checks" + (f" a run of kind '{run}' can answer" if run else "")
              + f" (https://github.com/{repo}/issues). A run that did not meet `when` gives no result:")
    for check, _, mine in shown:
        print(f"- {check['id']} (#{check['issue']}): {check['title']}")
        if not run:
            print(f"    run:         {check['run']}")
        print(f"    when:        {check['when']}\n    passes when: {check['pass']}\n    evidence:    {check['evidence']}")
        for outcome, v in mine:
            print(f"    reported from this machine: {outcome}, with {v}")
    if skipped:
        print("Not for this project:")
        for check, why, _ in skipped:
            print(f"- {check['id']} (#{check['issue']}): {why}")
    return 0


def section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    return m.group(1).strip() if m else ""


def result_fields(text: str) -> dict:
    def line(name: str) -> str:
        m = re.search(rf"^{name}:[ \t]*(.*?)[ \t]*$", text, flags=re.M)
        return m.group(1) if m else ""
    m = re.match(r"([\w-]+) \(#(\d+)\)$", line("Check"))
    return {"check": m.group(1) if m else "", "issue": m.group(2) if m else "", "outcome": line("Outcome").lower(),
            "version": line("Plugin version"), "team": line("Team")}


def is_result(text: str) -> bool:
    kind = KIND_RE.search(text)
    return bool(kind) and kind.group(1) == "result"


def result_problems(text: str) -> list[str]:
    """What keeps a result from being usable: no known check, no outcome, no evidence, or a version too old."""
    must, fields = [], result_fields(text)
    check = find_check(fields["check"])
    if not check or str(check["issue"]) != fields["issue"]:
        return ["the line 'Check: <id> (#<issue>)' names no open check; `feedback.py checks` lists them"]
    if fields["outcome"] not in OUTCOMES:
        must.append("the line 'Outcome:' must be pass, partly or fail")

    def empty(heading: str) -> bool:
        return section(text, heading).lower().rstrip(".") in ("", "nothing", "none")
    if empty("Measured") and empty("Seen in the session"):
        must.append("a result needs evidence under 'Measured' or 'Seen in the session'")
    if fields["outcome"] in ("partly", "fail") and empty("What fell short"):
        must.append(f"the outcome is '{fields['outcome']}', so say under 'What fell short' what did not hold")
    team = {"kind": next((k for k in ("generated", "hand-built") if fields["team"].startswith(k)), "unknown"),
            "version": ".".join(map(str, version_tuple(fields["team"])))}
    if check["team"] == "generated" and not team["version"]:
        must.append("the line 'Team:' must name the version of the generated team; `new result <check> --root .` "
                    "fills it in")
    why = not_for(check, team, fields["version"])
    if why:
        must.append(f"this run can't answer the check: {why}")
    return must


def issue_state(number: str, repo: str) -> str:
    """OPEN, CLOSED or empty; only an issue number is sent."""
    gh = shutil.which("gh")
    if not gh:
        return ""
    try:
        out = subprocess.run([gh, "issue", "view", number, "--repo", repo, "--json", "state"],
                             capture_output=True, text=True, timeout=20)
        return str(json.loads(out.stdout or "{}").get("state") or "") if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return ""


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
    words = re.findall(r"[A-Za-z][\w-]+", re.sub(r"^\[(feedback|idea|result)\]\s*", "", title))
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


def is_draft(path: Path) -> bool:
    """The other skills keep their working files in the same folder; a report there is no draft."""
    if path.name.endswith(".body.md"):
        return False
    return path.name.startswith("feedback-") or bool(KIND_RE.search(path.read_text(encoding="utf-8", errors="replace")))


def words_only(title: str) -> str:
    """A title without case and punctuation: a posted title can have other quotes than its draft."""
    return " ".join(re.findall(r"\w+", title.lower()))


def issues_by_title(repo: str) -> dict[str, str]:
    """title -> address of every issue in the repository; empty without a signed-in GitHub CLI. The titles come
    here and are compared on this machine, so nothing of a draft is sent."""
    gh = shutil.which("gh")
    if not gh:
        return {}
    try:
        out = subprocess.run([gh, "issue", "list", "--repo", repo, "--state", "all", "--limit", "1000",
                              "--json", "title,url"], capture_output=True, text=True, encoding="utf-8", timeout=20)
        issues = json.loads(out.stdout or "[]") if out.returncode == 0 else []
        return {words_only(i["title"]): i["url"] for i in issues}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return {}


def list_drafts(repo: str) -> int:
    folder = drafts_dir()
    drafts = [p for p in folder.glob("*.md") if is_draft(p)] if folder.is_dir() else []
    if not drafts:
        print(f"No drafts in {folder.as_posix()}.")
        return 0
    print(f"Drafts in {folder.as_posix()}, newest first:")
    issues = None       # looked up once, and only when a draft may have been posted without a record of it
    for draft in sorted(drafts, key=lambda p: p.stat().st_mtime, reverse=True):
        text = draft.read_text(encoding="utf-8", errors="replace")
        title, _ = title_and_body(text)
        stamp = _dt.datetime.fromtimestamp(draft.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        state = draft_state(draft, text)
        if state.startswith(("old format", "linked")):
            issues = issues_by_title(repo) if issues is None else issues
            url = issues.get(words_only(title))
            state += "; may have been posted" if not url else f"; an issue has this title: {url}"
            state += f"\n    if it was posted, record it: posted \"{draft.as_posix()}\" {url or '<issue url>'}"
        print(f"- {stamp}  {draft.name}\n    {title}\n    state: {state}")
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


def print_comment_route(draft: Path, title: str, body: str, issue: str, repo: str, state: str) -> None:
    """A result is a comment on the issue of its check. GitHub can't prefill a comment, so the text goes in a file."""
    body_file = draft.with_name(draft.stem + ".body.md")
    body_file.write_text(f"**{title}**\n\n{body}", encoding="utf-8")
    if state == "ready" and issue_state(issue, repo) == "CLOSED":
        print(f"Issue #{issue} is closed: this check was settled after your plugin version came out. A pass adds "
              "nothing; for a fail, write an improvement instead.")
    print(f"Goes to, as a comment (it can't be prefilled; paste the text and submit it yourself):\n"
          f"  https://github.com/{repo}/issues/{issue}\nText to paste:\n  {body_file.resolve().as_posix()}")
    if state == "ready":
        print(f"Command (posts publicly under the person's own GitHub account; run only after their yes):\n"
              f'  gh issue comment {issue} --repo {repo} --body-file "{body_file.resolve().as_posix()}"')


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
        write_state(draft, linked=_dt.datetime.now().isoformat(timespec="seconds"))
        if is_result(text):     # it goes to the issue of its check, so there is nothing to compare with
            print_comment_route(draft, title, body, result_fields(text)["issue"], repo, state)
            continue
        similar = similar_issues(title, repo) if state == "ready" else []
        if similar:
            print("Issues with words of this title (open and closed); compare before posting:")
            print("".join(f"  {line}\n" for line in similar), end="")
        elif state == "ready":
            print("No issue in the repository shares the main words of this title.")
        else:
            print(f"Issues on the same subject, to compare before posting:\n  {search_link(title, repo)}")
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
    if not KIND_RE.search(text):
        must.append("missing the line 'Kind: improvement', 'Kind: idea' or 'Kind: result'")
    if is_result(text):
        must.extend(result_problems(text))
    if len(text) > 8000:
        warn.append(f"the draft is {len(text)} characters; a focused issue is easier to act on (aim under 6000)")
    return must, warn


def title_and_body(text: str) -> tuple[str, str]:
    lines = text.replace("\r\n", "\n").strip().split("\n")
    title = lines[0].lstrip("#").strip() if lines and lines[0].startswith("#") else "feedback"
    kind = KIND_RE.search(text)
    prefix = PREFIXES[kind.group(1)] if kind else "[feedback]"
    if is_result(text) and result_fields(text)["outcome"] in OUTCOMES:
        prefix += f" {result_fields(text)['outcome']}:"
    return f"{prefix} {title}", "\n".join(lines[1:]).strip() + "\n"


def take_root(args: list[str]) -> tuple[list[str], Path | None]:
    """The arguments without `--root PROJECT`, and the project."""
    if "--root" not in args[:-1]:
        return args, None
    at = args.index("--root")
    return args[:at] + args[at + 2:], team_manifest.norm_path(args[at + 1]).resolve()


def new_draft(kind: str, repo: str, **values: str) -> int:
    folder = drafts_dir()
    folder.mkdir(parents=True, exist_ok=True)
    removed = remove_stale_templates(folder)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    draft = folder / f"feedback-{kind}-{stamp}.md"
    number = 1
    while draft.exists():      # two sessions, or two drafts, in the same second
        number += 1
        draft = folder / f"feedback-{kind}-{stamp}-{number}.md"
    draft.write_text(TEMPLATES[kind].format(pending=PENDING, **values), encoding="utf-8")
    if removed:
        print(f"Removed {removed} unfilled template(s) older than a day.")
    print(f"Draft: {draft.resolve().as_posix()}")
    where = f"issues/{values['issue']} as a comment" if kind == "result" else "issues"
    print(f"It goes to https://github.com/{repo}/{where} only after the user approved the exact text.")
    return 0


def new_result(name: str, root: Path | None, version: str, repo: str) -> int:
    check = find_check(name)
    if not check:
        print(f"error: no open check '{name}'. Open: {', '.join(c['id'] for c in open_checks()) or 'none'}")
        return 2
    team = team_info(root)
    why = not_for(check, team, version)
    if why:
        print(f"error: this project can't answer '{name}': {why}")
        return 1
    described = {"generated": f"generated, at {team['version'] or 'an unknown version'}", "hand-built": "hand-built"}
    return new_draft("result", repo, title=check["title"], check=check["id"], issue=str(check["issue"]),
                     version=version, passes=check["pass"], team=described.get(team["kind"], "unknown"),
                     claude_code=claude_code_version() or "unknown")


def main(argv: list[str]) -> int:
    utf8_stdio()
    version, repo = plugin_info()
    if argv == ["list"]:
        return list_drafts(repo)
    if len(argv) == 3 and argv[0] == "posted":
        draft = Path(os.path.expanduser(argv[1].strip("'\"")))
        if not draft.is_file():
            print(f"error: no draft at {draft}")
            return 1
        text = draft.read_text(encoding="utf-8", errors="replace")
        number, comment = (result_fields(text)["issue"], r"(?:#issuecomment-\d+)?") if is_result(text) else (r"\d+", "")
        if not re.match(rf"https://github\.com/{re.escape(repo)}/issues/{number}{comment}$", argv[2], flags=re.I):
            print(f"error: expected the issue's address, https://github.com/{repo}/issues/"
                  + (f"{number}, or that of the comment" if is_result(text) else "<number>"))
            return 2
        write_state(draft, posted=argv[2])
        print(f"Recorded: {draft.name} was posted as {argv[2]}")
        return 0
    if argv[:1] == ["checks"]:
        rest, root = take_root(argv[1:])
        if not rest or (len(rest) == 2 and rest[0] == "--run" and rest[1] in RUNS):
            return list_checks(rest[1] if rest else None, root)
        print(f"error: usage: feedback.py checks [--run {'|'.join(RUNS)}] [--root PROJECT]")
        return 2
    if argv[:2] == ["new", "result"]:
        rest, root = take_root(argv[2:])
        if len(rest) != 1:
            print("error: usage: feedback.py new result CHECK [--root PROJECT]; `feedback.py checks` lists the checks")
            return 2
        return new_result(rest[0], root, version, repo)
    if len(argv) == 2 and argv[0] == "new" and argv[1] in TEMPLATES:
        return new_draft(argv[1], repo, version=version)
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
        if not must and is_result(text):
            print(f"goes to:  https://github.com/{repo}/issues/{result_fields(text)['issue']}, as a comment")
        elif not must:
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
