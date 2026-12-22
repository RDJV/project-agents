#!/usr/bin/env python3
"""Path helpers shared by the scripts, so a path typed in any shell style works.

Accepted on Windows: `C:\\dir\\file`, `C:/dir/file`, Git Bash `/c/dir/file`, Cygwin `/cygdrive/c/dir`,
WSL `/mnt/c/dir`, and `/tmp/...` (mapped to the system temp directory). Accepted elsewhere: POSIX paths,
`~`, and relative paths written with backslashes. Standard library only.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

_DRIVE_STYLES = (
    re.compile(r"^/cygdrive/([A-Za-z])(?:/(.*))?$"),
    re.compile(r"^/mnt/([A-Za-z])(?:/(.*))?$"),
    re.compile(r"^/([A-Za-z])(?:/(.*))?$"),
)


def utf8_stdio() -> None:
    """Read and write UTF-8 on stdin, stdout and stderr. On Windows a redirected stream uses the ANSI code
    page otherwise, which turns "·" into mojibake on the way in and fails on "→" on the way out."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass   # a replaced or closed stream: leave it as it is


def norm_text(value, windows: bool | None = None) -> str:
    """The path as a string this platform's Python can open."""
    if windows is None:
        windows = os.name == "nt"
    s = str(value).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    if s.startswith("~"):
        s = os.path.expanduser(s)
    if windows:
        for pattern in _DRIVE_STYLES:
            m = pattern.match(s)
            if m:
                return f"{m.group(1).upper()}:/{m.group(2) or ''}"
        if s == "/tmp" or s.startswith("/tmp/"):
            return tempfile.gettempdir().replace("\\", "/") + s[4:]
        return s
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", s)
    if m and os.path.isdir("/mnt/" + m.group(1).lower()):   # a Windows path used inside WSL
        return f"/mnt/{m.group(1).lower()}/" + m.group(2).replace("\\", "/")
    if "\\" in s and not os.path.exists(s):
        return s.replace("\\", "/")
    return s


def norm_path(value, windows: bool | None = None) -> Path:
    return Path(norm_text(value, windows))


def claude_code_version(given: str | None = None) -> str | None:
    """The version of the session that runs this script, or None. `claude --version` can be another
    installation: an editor extension brings its own."""
    if given:
        return given
    m = re.search(r"claude-code_(\d+)-(\d+)-(\d+)", os.environ.get("AI_AGENT", ""))
    m = m or re.search(r"claude-code-(\d+)\.(\d+)\.(\d+)", os.environ.get("CLAUDE_CODE_EXECPATH", ""))
    return ".".join(m.groups()) if m else None


def python_name() -> str:
    return "python" if os.name == "nt" else "python3"


def temp_dir() -> Path:
    """Our own folder under the system temp directory: scan files, feedback drafts and edits files. What
    is written there is working material, never part of a project."""
    return Path(tempfile.gettempdir()) / "project-agents"


def temp_file(name: str) -> Path:
    """A file in a folder of our own under the system temp directory (created when missing)."""
    folder = temp_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def quoted(path) -> str:
    """Absolute path with forward slashes in double quotes: PowerShell, cmd and Git Bash all accept it."""
    return '"' + Path(path).resolve().as_posix() + '"'


def command_lines(root: Path, scripts: Path | None = None) -> dict:
    """Ready-to-copy commands for this machine. The single commands are the same in every shell;
    only chaining differs, so the chained form is given for PowerShell and for bash."""
    scripts = scripts or Path(__file__).resolve().parent
    exe = python_name()
    scan = f"{exe} {quoted(scripts / 'scan_project.py')} {quoted(root)} --out auto"
    check = f"{exe} {quoted(scripts / 'manifest.py')} check {quoted(root)}"
    return {
        "note": "Quoted paths with forward slashes work in PowerShell, cmd and Git Bash alike. "
                "Chain with ';' in PowerShell and with '&&' in bash.",
        "scan": scan,
        "manifest_check": check,
        "manifest_changed": f"{exe} {quoted(scripts / 'manifest.py')} changed {quoted(root)}",
        "validate": f"{exe} {quoted(scripts / 'validate_agents.py')} {quoted(root / '.claude' / 'agents')}",
        "apply_edits_dry_run": f"{exe} {quoted(scripts / 'apply_edits.py')} {quoted(root)} <edits.json> --dry-run",
        # an edits file is working material: it is written here, outside the project
        "edits_dir": temp_dir().resolve().as_posix(),
        "powershell_chain": f"{scan}; {check}",
        "bash_chain": f"{scan} && {check}",
    }


def print_commands(root: Path) -> None:
    cmds = command_lines(root)
    print("Commands for this machine:")
    for key in ("scan", "manifest_check", "manifest_changed", "validate", "apply_edits_dry_run"):
        print(f"  {cmds[key]}")
    print(f"Edits files go in (temporary, outside the project):\n  {cmds['edits_dir']}")
    print(f"PowerShell, both at once:\n  {cmds['powershell_chain']}")
    print(f"Git Bash / bash, both at once:\n  {cmds['bash_chain']}")
