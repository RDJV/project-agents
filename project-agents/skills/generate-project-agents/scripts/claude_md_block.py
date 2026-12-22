#!/usr/bin/env python3
"""Insert, replace or check the managed block in a CLAUDE.md, without touching anything else in the file.

Usage:
    python claude_md_block.py apply CLAUDE_MD BLOCK_FILE    # BLOCK_FILE "-" reads the block from stdin
    python claude_md_block.py diff  CLAUDE_MD BLOCK_FILE    # unified diff of what apply would change; writes nothing
    python claude_md_block.py show  CLAUDE_MD               # print the current block
    python claude_md_block.py remove CLAUDE_MD [--dry-run]  # take the block out; the rest of the file stays
    python claude_md_block.py check CLAUDE_MD [CLAUDE_MD ...]

apply: replaces the text between the markers; appends the block when there are no markers; creates the
file when it doesn't exist. The block may be given with or without the marker lines. Line endings of an
existing file are kept. Refuses to act when the file has more than one block or unbalanced markers.
remove: deletes the block and nothing else. A file that held only the block is deleted, because apply
created it.
Standard library only.
"""
from __future__ import annotations

import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import norm_path, utf8_stdio  # noqa: E402

BEGIN = "<!-- BEGIN generate-project-agents -->"
END = "<!-- END generate-project-agents -->"


def read(path: Path) -> tuple[str, str]:
    raw = path.read_bytes().decode("utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), newline


def problems(text: str) -> list[str]:
    begins, ends = text.count(BEGIN), text.count(END)
    issues = []
    if begins != ends:
        issues.append(f"unbalanced markers ({begins} BEGIN, {ends} END)")
    elif begins > 1:
        issues.append(f"{begins} managed blocks; there must be exactly one")
    elif begins == 1 and text.index(BEGIN) > text.index(END):
        issues.append("END marker comes before BEGIN marker")
    return issues


def normalize_block(block: str) -> str:
    block = block.replace("\r\n", "\n").strip("\n")
    if BEGIN in block or END in block:
        if block.count(BEGIN) != 1 or block.count(END) != 1:
            raise ValueError("the block must contain each marker at most once")
        block = block[block.index(BEGIN) + len(BEGIN):block.index(END)].strip("\n")
    return f"{BEGIN}\n{block}\n{END}"


def plan(target: Path, block_src: str):
    """Returns (old_text, new_text, newline, action) or raises ValueError."""
    block_text = sys.stdin.read() if block_src == "-" else norm_path(block_src).read_text(encoding="utf-8")
    block = normalize_block(block_text)
    if not target.exists():
        return "", block + "\n", "\n", "created"
    text, newline = read(target)
    issues = problems(text)
    if issues:
        raise ValueError(f"{target}: {'; '.join(issues)}. Fix by hand or ask the user which block to keep.")
    if BEGIN in text:
        start, end = text.index(BEGIN), text.index(END) + len(END)
        new = text[:start] + block + text[end:]
        return text, new, newline, "unchanged" if new == text else "replaced"
    return text, text.rstrip("\n") + "\n\n" + block + "\n", newline, "appended"


def apply(target: Path, block_src: str, dry_run: bool = False) -> int:
    try:
        old, new, newline, action = plan(target, block_src)
    except ValueError as exc:
        print(f"ERROR {exc}")
        return 1
    if dry_run:
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), f"{target} (current)",
                                    f"{target} ({action})", lineterm="")
        print("\n".join(diff) or f"unchanged: {target}")
        return 0
    if action != "unchanged":
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new.replace("\n", newline).encode("utf-8"))
    print(f"{action}: {target}")
    return 0


def without_block(text: str):
    """The text with the managed block taken out, or None when there is no block. The user's text on both
    sides stays as it is; one blank line separates the two parts."""
    if BEGIN not in text or END not in text:
        return None
    before = text[:text.index(BEGIN)].rstrip("\n")
    after = text[text.index(END) + len(END):].strip("\n")
    parts = [part for part in (before, after) if part.strip()]
    return "\n\n".join(parts) + "\n" if parts else ""


def remove(target: Path, dry_run: bool = False) -> int:
    if not target.exists():
        print(f"not found: {target}")
        return 0
    text, newline = read(target)
    issues = problems(text)
    if issues:
        print(f"ERROR {target}: {'; '.join(issues)}. Fix by hand or ask the user which block to keep.")
        return 1
    new = without_block(text)
    if new is None:
        print(f"no managed block: {target}")
        return 0
    if dry_run:
        diff = difflib.unified_diff(text.splitlines(), new.splitlines(), f"{target} (current)",
                                    f"{target} (block removed)", lineterm="")
        print("\n".join(diff))
        return 0
    if new:
        target.write_bytes(new.replace("\n", newline).encode("utf-8"))
        print(f"block removed: {target}")
    else:
        target.unlink()
        print(f"deleted: {target} (it held only the managed block)")
    return 0


def show(target: Path) -> int:
    if not target.exists():
        print(f"{target}: file not found", file=sys.stderr)
        return 0
    text, _ = read(target)
    if BEGIN in text and END in text and not problems(text):
        print(text[text.index(BEGIN):text.index(END) + len(END)])
    else:
        print(f"{target}: no managed block", file=sys.stderr)
    return 0


def check(targets: list[str]) -> int:
    bad = 0
    for t in targets:
        p = norm_path(t)
        if not p.exists():
            print(f"FAIL {t}: not found")
            bad += 1
            continue
        text, _ = read(p)
        issues = problems(text)
        if not issues and BEGIN not in text:
            issues.append("no managed block")
        if not issues and "{{" in text[text.index(BEGIN):text.index(END)]:
            issues.append("unfilled {{placeholder}} inside the block")
        print(f"{'FAIL' if issues else 'OK  '} {t}" + (f": {'; '.join(issues)}" if issues else ""))
        bad += bool(issues)
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "apply":
        return apply(norm_path(argv[1]), argv[2])
    if len(argv) >= 3 and argv[0] == "diff":
        return apply(norm_path(argv[1]), argv[2], dry_run=True)
    if len(argv) == 2 and argv[0] == "show":
        return show(norm_path(argv[1]))
    if len(argv) >= 2 and argv[0] == "remove":
        return remove(norm_path(argv[1]), dry_run="--dry-run" in argv[2:])
    if len(argv) >= 2 and argv[0] == "check":
        return check(argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
