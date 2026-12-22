#!/usr/bin/env python3
"""Apply the edits an audit proposed, all of them or only the findings the user approved.

Usage:
    python apply_edits.py ROOT EDITS_JSON [--ids A1,A3,...] [--dry-run] [--skip-failed]

EDITS_JSON is the edits file the helper's `edits` task writes. It is working material: it belongs in
the system temp directory (`scan_project.py ROOT --commands` prints the folder), not in the project, and
the audit report never refers to it. A note follows when the file is inside ROOT.

    {
      "audit_report": "docs/team-audit/2026-12-14-team-audit.md",
      "edits": [
        {"id": "A1", "file": ".claude/agents/reviewer.md", "old": "npm run lint", "new": "pnpm lint"},
        {"id": "A4", "file": ".claude/agents/new-role.md", "create": true, "new": "<whole file>"},
        {"id": "A7", "file": ".claude/agents/old-role.md", "delete": true}
      ],
      "follow_up": [
        {"for": ["A1"], "file": ".claude/agents/reviewer.md", "old": "Version: reviewer 1.2", "new": "Version: reviewer 1.3"},
        {"for": ["A1"], "file": ".claude/CHANGELOG.md", "append": true, "new": "- reviewer 1.3: lint command corrected"}
      ],
      "requires": {"A4": ["A7"]}
    }

- `old` must occur exactly once in the file as it is when the edit is applied (edits to one file run in
  order). To insert text in the middle, put an existing line in `old` and repeat it in `new`.
- `"append": true` adds `new` as new lines at the end of an existing file; no `old` is needed. Several
  appends to one file land in the order they are listed. Use it for a changelog that grows at the bottom.
- `follow_up` holds the edits that belong to the project's own bookkeeping (version line, changelog). One
  is applied when at least one of its `for` ids is applied; a warning follows when not all of them were,
  because its text may then mention a finding that was left out. Write one follow-up per finding (one id
  in `for`) wherever the bookkeeping allows it, so a subset chosen with --ids takes along exactly its own.
- `requires` names, per finding, the findings it can't be applied without (A4 moves text that only A7
  cleans up after). A finding whose requirement is not selected, or failed, is not applied, and the
  message names the missing id. Leave it out when every finding stands on its own.
- The agents and skills are checked as they would become, with the checks of validate_agents.py. A finding that
  puts a new error in one fails, with --dry-run too, and the message names the file and the error. Errors that
  were there before don't count.
- Every changed file is listed with its size in characters before and after, so a promised saving can
  be compared with the real one.
- Nothing is written unless every selected edit can be applied; --skip-failed applies the findings that
  can be applied in full and leaves out the rest. --dry-run writes nothing and prints a diff.
- Line endings of existing files are kept. Files outside ROOT are refused.

Exit code 0 when everything selected was applied (or would be, with --dry-run), 1 otherwise.
Standard library only.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import norm_path, utf8_stdio  # noqa: E402
from validate_agents import errors_with  # noqa: E402


class EditError(Exception):
    pass


def target_path(root: Path, name) -> Path:
    if not isinstance(name, str) or not name.strip():
        raise EditError("the edit has no 'file'")
    path = norm_path(name)
    path = (path if path.is_absolute() else root / path).resolve()
    if path != root and root not in path.parents:
        raise EditError(f"{name} is outside the project root")
    return path


def read(path: Path) -> tuple[str, str]:
    raw = path.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


def apply_one(edit: dict, root: Path, state: dict) -> None:
    """Apply one edit to the in-memory state: path -> [text or None when deleted, newline, existed before]."""
    path = target_path(root, edit.get("file"))
    if path not in state:
        if path.is_file():
            text, newline = read(path)
            state[path] = [text, newline, True]
        else:
            state[path] = [None, "\n", False]
    entry = state[path]
    new = edit.get("new")
    if edit.get("delete"):
        if entry[0] is None:
            raise EditError(f"{edit['file']}: can't delete a file that doesn't exist")
        entry[0] = None
        return
    if not isinstance(new, str):
        raise EditError(f"{edit.get('file')}: the edit has no 'new' text")
    new = new.replace("\r\n", "\n")
    if edit.get("create"):
        if entry[0] is not None:
            raise EditError(f"{edit['file']}: already exists, so it can't be created")
        entry[0] = new
        return
    if edit.get("append"):
        if entry[0] is None:
            raise EditError(f"{edit['file']}: file not found, so nothing can be appended (use \"create\": true)")
        entry[0] = entry[0].rstrip("\n") + "\n" + new.strip("\n") + "\n"
        return
    old = edit.get("old")
    if not isinstance(old, str) or not old:
        raise EditError(f"{edit.get('file')}: the edit needs a non-empty 'old' (or \"create\": true)")
    old = old.replace("\r\n", "\n")
    if entry[0] is None:
        raise EditError(f"{edit['file']}: file not found")
    count = entry[0].count(old)
    if count != 1:
        raise EditError(f"{edit['file']}: 'old' text occurs {count} times, it must occur exactly once "
                        f"({old.strip().splitlines()[0][:60]!r})")
    entry[0] = entry[0].replace(old, new)


def error_key(error: tuple) -> tuple:
    """An error without the text it quotes, so an old error is not taken for a new one when that text changes."""
    return error[0], re.sub(r"\(found .*", "", error[1], flags=re.S)


def first_break(steps: list, state: dict, root: Path) -> tuple | None:
    """The findings that put a new error in an agent or skill, and that error; None when nothing breaks.
    Only an error that is still there at the end counts: a later edit may complete an earlier one."""
    if not steps:
        return None
    original = {path: read(path)[0] if existed else None for path, (_, _, existed) in state.items()}
    after = [errors_with({**original, **texts}) for _, texts in steps]
    old = Counter(map(error_key, errors_with(original)))
    keys = [Counter(map(error_key, errors)) for errors in after]
    new = [e for e in after[-1] if keys[-1][error_key(e)] > old[error_key(e)]]
    if not new:
        return None
    key, i = error_key(new[0]), len(steps) - 1
    while i and keys[i - 1][key] > old[key]:
        i -= 1
    path, message = new[0]
    return steps[i][0], f"would break {path.relative_to(root).as_posix()}: {message}"


def edit_ids(edit: dict) -> list[str]:
    ids = edit.get("for") if "for" in edit else edit.get("id")
    return [str(i) for i in (ids if isinstance(ids, list) else [ids]) if i]


def main(argv: list[str]) -> int:
    flags = {a for a in argv if a in ("--dry-run", "--skip-failed", "-h", "--help")}
    argv = [a for a in argv if a not in flags]
    wanted = None
    if "--ids" in argv:
        i = argv.index("--ids")
        if i + 1 >= len(argv):
            print("--ids needs a list such as A1,A3")
            return 2
        wanted = {x.strip() for x in argv[i + 1].replace(";", ",").split(",") if x.strip()}
        argv = argv[:i] + argv[i + 2:]
    if flags & {"-h", "--help"} or len(argv) != 2:
        print(__doc__)
        return 0 if flags & {"-h", "--help"} else 2
    root = norm_path(argv[0]).resolve()
    edits_file = norm_path(argv[1])
    if not root.is_dir():
        print(f"error: {root} is not a directory")
        return 1
    try:
        data = json.loads(edits_file.read_text(encoding="utf-8"))
        edits, follow_up = data.get("edits") or [], data.get("follow_up") or []
        if not isinstance(edits, list) or not isinstance(follow_up, list):
            raise ValueError("'edits' and 'follow_up' must be lists")
        requires = data.get("requires") or {}
        if not isinstance(requires, dict):
            raise ValueError("'requires' must be an object such as {\"A4\": [\"A7\"]}")
        requires = {str(k): [str(i) for i in (v if isinstance(v, list) else [v]) if i] for k, v in requires.items()}
    except (OSError, ValueError, AttributeError) as exc:
        print(f"error: can't read the edits file: {exc}")
        return 1

    known = {i for e in edits for i in edit_ids(e)}
    unknown = sorted((wanted or set()) - known)
    selected = [i for i in sorted(known, key=lambda x: (len(x), x)) if wanted is None or i in wanted]
    results: dict[str, str] = {i: "not in the edits file" for i in unknown}

    # A finding goes after the findings it requires, so it can be refused when one of them was.
    ordered: list[str] = []

    def place(fid: str, trail: tuple = ()):
        if fid in ordered or fid in trail:
            return
        for need in requires.get(fid, []):
            if need in selected:
                place(need, trail + (fid,))
        ordered.append(fid)

    for fid in selected:
        place(fid)

    def build(broken: dict) -> tuple:
        """Apply the selected findings in memory, without the ones that were found to break a file."""
        state: dict = {}
        outcome: dict[str, str] = dict(results)
        applied: list[str] = []
        warnings: list[str] = []
        steps: list[tuple] = []      # after each step: the findings behind it, and every file's text
        for fid in ordered:
            if fid in broken:
                outcome[fid] = f"failed: {broken[fid]}"
                continue
            missing = [n for n in requires.get(fid, []) if n not in applied and n != fid]
            if missing:
                need = missing[0]
                why = ("is not in the edits file" if need not in known else
                       "was not selected (add it to --ids)" if need not in selected else "was not applied")
                outcome[fid] = f"failed: requires {need}, which {why}"
                continue
            trial = {k: list(v) for k, v in state.items()}
            try:
                for e in edits:
                    if fid in edit_ids(e):
                        apply_one(e, root, trial)
            except EditError as exc:
                outcome[fid] = f"failed: {exc}"
                continue
            state = trial
            applied.append(fid)
            outcome[fid] = "applied"
            steps.append(([fid], {k: v[0] for k, v in state.items()}))
        for e in follow_up:
            ids = edit_ids(e)
            hit = [i for i in ids if i in applied]
            if not hit:
                continue
            trial = {k: list(v) for k, v in state.items()}
            try:
                apply_one(e, root, trial)
            except EditError as exc:
                warnings.append(f"follow-up edit not applied: {exc}")
                continue
            state = trial
            steps.append((hit, {k: v[0] for k, v in state.items()}))
            if len(hit) < len(ids):
                left = ", ".join(i for i in ids if i not in applied)
                warnings.append(f"{e.get('file')}: this follow-up text was written for {', '.join(ids)}, but {left} "
                                f"was not applied; check the entry")
        return state, outcome, applied, warnings, steps

    broken: dict[str, str] = {}
    while True:
        state, outcome, applied, warnings, steps = build(broken)
        culprit = first_break(steps, state, root)
        if culprit is None:
            break
        broken.update({fid: culprit[1] for fid in culprit[0]})
    results = outcome

    failed = [i for i, r in results.items() if r != "applied"]
    dry = "--dry-run" in flags
    write = not dry and (not failed or "--skip-failed" in flags)
    changed = 0
    sizes: list[str] = []
    for path, (text, newline, existed) in sorted(state.items()):
        before = read(path)[0] if existed else ""
        if (text if text is not None else "") == before and (text is not None) == existed:
            continue
        changed += 1
        shown = path.relative_to(root).as_posix()
        if not existed:
            sizes.append(f"{shown}: new, {len(text or '')} characters")
        elif text is None:
            sizes.append(f"{shown}: deleted, was {len(before)} characters")
        else:
            share = f" ({(len(text) - len(before)) / len(before):+.0%})" if before else ""
            sizes.append(f"{shown}: {len(before)} → {len(text)} characters{share}")
        if dry:
            diff = difflib.unified_diff(before.splitlines(), (text or "").splitlines(), f"{shown} (current)",
                                        f"{shown} ({'deleted' if text is None else 'after'})", lineterm="")
            print("\n".join(diff))
        if write:
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text.replace("\n", newline).encode("utf-8"))

    for fid in sorted(results, key=lambda x: (len(x), x)):
        outcome = results[fid]
        if outcome == "applied" and not write:
            outcome = "would apply" if dry else "not applied (another finding failed; use --skip-failed)"
        print(f"{fid}: {outcome}")
    for w in warnings:
        print(f"warning: {w}")
    if sizes and (dry or write):
        print("\nSize per file:")
        for line in sizes:
            print(f"  {line}")
    verb = "would change" if dry else ("changed" if write else "left unchanged")
    print(f"\n{len(applied)} of {len(results)} finding(s) can be applied; {changed} file(s) {verb}.")
    if edits_file.resolve() != root and root in edits_file.resolve().parents:
        print(f"note: the edits file is inside the project ({edits_file.resolve().relative_to(root).as_posix()}). "
              "It is working material: delete it once the findings are applied, and don't commit it.")
    return 1 if failed else 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
