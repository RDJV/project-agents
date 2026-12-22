#!/usr/bin/env python3
"""Count what a project's recent Claude Code sessions used in tokens, per agent.

Usage:
    python usage_report.py [ROOT]                  # the last 5 sessions started in ROOT
    python usage_report.py [ROOT] --sessions 10    # the last 10
    python usage_report.py [ROOT] --session ID     # one session, by id or the start of it; may be repeated
    python usage_report.py [ROOT] --since 2026-12-01
    python usage_report.py [ROOT] --json
    python usage_report.py [ROOT] --logs DIR       # read this folder of session logs in place of the default

It reads the session logs Claude Code keeps on this machine (~/.claude/projects/<folder>/, or under
CLAUDE_CONFIG_DIR) and takes from them only numbers and names: token counts, the model, the agent type and
the time. It reads no prompt and no answer, prints none, sends nothing anywhere and writes nothing.

Per agent it gives the number of starts, the tokens of all its requests, and the size of its first request:
that is what one start of the agent loads before it has done anything (system prompt, tools, instruction
files, the delegation). It also gives the largest prompt of a single request, and the share of requests with
a prompt above 100K tokens: some models cost more per token there. A token count is not a price: the same count costs more on a larger model, so compare
an agent with itself before and after a change.

The log format is internal to Claude Code and can change with any release. When this script cannot read
it, it says so and counts nothing; `/usage` in Claude Code is then the source. Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import norm_path, utf8_stdio  # noqa: E402

KINDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
# The usual price of each kind against plain input. It makes a share that follows cost more closely than a
# bare token count, in which cheap cache reads drown everything else. It does not know what a model costs.
WEIGHTS = {"input_tokens": 1.0, "cache_creation_input_tokens": 1.25, "cache_read_input_tokens": 0.1,
           "output_tokens": 5.0}
MAIN = "main session"
LONG_PROMPT = 100_000     # above this many tokens some models cost more per token (Haiku; see models.json)


def logs_home() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (norm_path(base) if base else Path.home() / ".claude") / "projects"


def folder_name(root: Path) -> str:
    """Claude Code names a project's log folder after its path, every other character replaced by a dash."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(root.resolve()))


def find_logs(root: Path, home: Path | None = None) -> Path | None:
    home = home or logs_home()
    if not home.is_dir():
        return None
    wanted = folder_name(root).lower()
    for d in home.iterdir():
        # the drive letter's case differs between sessions on Windows; a long path is cut off and hashed
        if d.is_dir() and (d.name.lower() == wanted or (len(wanted) > 190 and d.name.lower().startswith(wanted[:190]))):
            return d
    return None


def read_usage(path: Path) -> dict:
    """The requests of one log file: each counted once, in order. A request is written on several lines
    (one per block of the answer) that repeat the same numbers, so lines are joined on the message id."""
    requests: dict = {}
    order: list = []
    lines = recognised = 0
    first = last = None
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return {"requests": [], "lines": 0, "recognised": False, "first": None, "last": None}
    with handle:
        for line in handle:
            lines += 1
            if '"usage"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") if isinstance(entry, dict) else None
            usage = message.get("usage") if isinstance(message, dict) else None
            if not isinstance(usage, dict) or not any(isinstance(usage.get(k), int) for k in KINDS):
                continue
            recognised += 1
            key = message.get("id") or entry.get("requestId") or entry.get("uuid") or f"line-{lines}"
            if key not in requests:
                order.append(key)
            requests[key] = {"model": message.get("model"),
                             **{k: usage.get(k) if isinstance(usage.get(k), int) else 0 for k in KINDS}}
            stamp = entry.get("timestamp")
            if isinstance(stamp, str):
                first = first or stamp
                last = stamp
    return {"requests": [requests[k] for k in order], "lines": lines, "recognised": recognised > 0,
            "first": first, "last": last}


def agent_name(transcript: Path) -> str:
    """The agent type of a subagent log, from the small file Claude Code writes next to it."""
    meta = transcript.with_name(transcript.name[:-len(".jsonl")] + ".meta.json")
    try:
        value = json.loads(meta.read_text(encoding="utf-8")).get("agentType")
    except (OSError, ValueError, AttributeError):
        value = None
    return str(value) if value else "unnamed agent"


def session_files(logs: Path) -> list[Path]:
    return sorted(logs.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)


def pick(sessions: list[Path], ids: list[str], count: int, since: str | None) -> list[Path]:
    if ids:
        picked = [s for s in sessions if any(s.stem.startswith(i) for i in ids)]
    else:
        picked = sessions
    if since:
        floor = _dt.datetime.strptime(since, "%Y-%m-%d").timestamp()
        picked = [s for s in picked if s.stat().st_mtime >= floor]
    return picked if ids or since else picked[:count]


def empty_row() -> dict:
    return {"starts": 0, "requests": 0, "models": {}, "first_requests": [], "largest_prompt": 0,
            "requests_over_100k": 0, **{k: 0 for k in KINDS}}


def prompt_size(request: dict) -> int:
    """Everything the model read for one request: what came from the cache counts as well."""
    return request["input_tokens"] + request["cache_creation_input_tokens"] + request["cache_read_input_tokens"]


def add(row: dict, usage: dict) -> None:
    requests = usage["requests"]
    row["starts"] += 1
    row["requests"] += len(requests)
    for r in requests:
        for k in KINDS:
            row[k] += r[k]
        size = prompt_size(r)
        row["largest_prompt"] = max(row["largest_prompt"], size)
        row["requests_over_100k"] += size > LONG_PROMPT
        if r["model"]:
            row["models"][r["model"]] = row["models"].get(r["model"], 0) + 1
    if requests:
        row["first_requests"].append(prompt_size(requests[0]))


def report(root: Path, logs: Path, sessions: list[Path]) -> dict:
    rows: dict = {}
    unread: list[str] = []
    first = last = None
    for session in sessions:
        usage = read_usage(session)
        if usage["lines"] and not usage["recognised"]:
            unread.append(session.name)
        add(rows.setdefault(MAIN, empty_row()), usage)
        for stamp in (usage["first"], usage["last"]):
            if stamp:
                first = min(first, stamp) if first else stamp
                last = max(last, stamp) if last else stamp
        sub = logs / session.stem
        for transcript in (sorted(sub.rglob("agent-*.jsonl")) if sub.is_dir() else []):
            add(rows.setdefault(agent_name(transcript), empty_row()), read_usage(transcript))
    agents = []
    for name, row in rows.items():
        sizes = sorted(row.pop("first_requests"))
        total = sum(row[k] for k in KINDS)
        agents.append({"agent": name, **row, "total_tokens": total,
                       "weighted": round(sum(row[k] * WEIGHTS[k] for k in KINDS)),
                       "model": max(row["models"], key=row["models"].get) if row["models"] else None,
                       "start_tokens_median": sizes[len(sizes) // 2] if sizes else None})
    agents.sort(key=lambda a: (a["agent"] != MAIN, -a["total_tokens"]))
    grand = sum(a["total_tokens"] for a in agents)
    weighted = sum(a["weighted"] for a in agents)
    for a in agents:
        a["share"] = round(a["weighted"] / weighted, 3) if weighted else 0.0
    return {
        "root": root.resolve().as_posix(), "logs": logs.as_posix(),
        "sessions": [s.stem for s in sessions], "from": (first or "")[:10] or None, "to": (last or "")[:10] or None,
        "agents": agents, "total_tokens": grand,
        # log files with lines but no request this script could read: the format has probably changed
        "not_recognised": unread,
        "weights": WEIGHTS,
        "note": "Token counts as the session logs record them, not a price. The log format is internal to "
                "Claude Code and can change; /usage is the reference.",
    }


def render(data: dict) -> str:
    out = []
    count = len(data["sessions"])
    span = "" if not data["from"] else (f", {data['from']}" if data["from"] == data["to"]
                                        else f", {data['from']} to {data['to']}")
    out.append(f"Token use of {count} session{'s' if count != 1 else ''} in {data['root']}{span}")
    head = ("Agent", "Starts", "Start size", "Largest", ">100K", "Input", "Cache write", "Cache read", "Output", "Share", "Model")
    table = [head]
    for a in data["agents"]:
        table.append((a["agent"], str(a["starts"]),
                      f"{a['start_tokens_median']:,}" if a["start_tokens_median"] is not None else "-",
                      f"{a['largest_prompt']:,}" if a["requests"] else "-",
                      f"{100 * a['requests_over_100k'] / a['requests']:.0f}%" if a["requests"] else "-",
                      f"{a['input_tokens']:,}", f"{a['cache_creation_input_tokens']:,}",
                      f"{a['cache_read_input_tokens']:,}", f"{a['output_tokens']:,}",
                      f"{a['share'] * 100:.0f}%", a["model"] or "-"))
    widths = [max(len(row[i]) for row in table) for i in range(len(head))]
    for row in table:
        cells = [row[0].ljust(widths[0])] + [row[i].rjust(widths[i]) for i in range(1, len(head) - 1)] + [row[-1]]
        out.append("  " + "  ".join(cells).rstrip())
    out.append("Starts: the number of times the agent ran. Start size: the tokens of its first request (median), "
               "which is what one start loads. Largest: the longest prompt of one request; >100K: the share of its "
               "requests with a prompt above 100,000 tokens, where some models cost more per token. Share: of the tokens counted here, weighted by the usual price "
               "ratios (cache read 0.1, input 1, cache write 1.25, output 5); it ignores that models differ "
               "in price.")
    out.append(data["note"])
    if data["not_recognised"]:
        out.append(f"Could not read {len(data['not_recognised'])} log file(s); the format may have changed: "
                   + ", ".join(data["not_recognised"][:3]))
    return "\n".join(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--sessions", type=int, default=5, help="how many of the latest sessions to count (default 5)")
    ap.add_argument("--session", action="append", default=[], help="a session id or the start of one; repeatable")
    ap.add_argument("--since", help="only sessions changed on or after this date (YYYY-MM-DD)")
    ap.add_argument("--logs", help="the folder with this project's session logs, when it is not the default")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = norm_path(args.root)
    if args.since and not re.match(r"^\d{4}-\d{2}-\d{2}$", args.since):
        print("error: --since takes a date such as 2026-12-01")
        return 2
    logs = norm_path(args.logs) if args.logs else find_logs(root)
    if logs is None or not logs.is_dir():
        print(f"No session logs found for {root.resolve().as_posix()} under {logs_home().as_posix()}. Sessions are "
              f"logged under the folder they started in; run this from that folder, or pass --logs. "
              f"/usage in Claude Code shows the same kind of numbers.")
        return 1
    sessions = pick(session_files(logs), args.session, max(args.sessions, 1), args.since)
    if not sessions:
        print(f"No sessions match in {logs.as_posix()}.")
        return 1
    data = report(root, logs, sessions)
    print(json.dumps(data, indent=2) if args.json else render(data))
    if data["total_tokens"] == 0:
        return 1
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
