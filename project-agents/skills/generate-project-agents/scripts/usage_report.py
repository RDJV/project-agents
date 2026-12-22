#!/usr/bin/env python3
"""Count what a project's recent Claude Code sessions used in tokens, per agent.

Usage:
    python usage_report.py [ROOT]                  # the last 5 sessions started in ROOT
    python usage_report.py [ROOT] --sessions 10    # the last 10
    python usage_report.py [ROOT] --session ID     # one session, by id or the start of it; may be repeated
    python usage_report.py [ROOT] --since 2026-12-01
    python usage_report.py [ROOT] --runs           # also each run of an agent, and where it was resumed
    python usage_report.py [ROOT] --tools          # also how much text each kind of tool call returned
    python usage_report.py [ROOT] --json
    python usage_report.py [ROOT] --logs DIR       # read this folder of session logs in place of the default

It reads the session logs Claude Code keeps on this machine (~/.claude/projects/<folder>/, or under
CLAUDE_CONFIG_DIR) and takes from them only numbers and names: token counts, the model, the agent type and
the time. It prints no prompt and no answer, sends nothing anywhere and writes nothing. --tools also takes the
length of what a tool returned and, for a shell command, the name of the program (`npm test`, `git diff`); the
rest of a command and the output itself are never kept or printed.

Per agent it gives the number of starts, the tokens of all its requests, and the size of its first request:
that is what one start of the agent loads before it has done anything (system prompt, tools, instruction
files, the delegation). It also gives the largest prompt of a single request, and the share of requests with
a prompt above 100K tokens: some models cost more per token there. A token count is not a price: the same count costs more on a larger model, so compare
an agent with itself before and after a change.

--runs says why an agent is expensive where the totals only say that it is: per run its requests, its largest
prompt, its cache reads, the size of its prompt each time the main session sent it a new message (a resume),
how many requests followed, and the size at which it was compacted. An agent that goes on carries everything it
read before and pays for it on every request.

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
# Runners whose next word is a fixed subcommand or a script name, and so safe and useful to show.
RUNNERS = {"npm", "pnpm", "yarn", "bun", "npx", "git", "docker", "cargo", "go", "dotnet", "mvn", "mvnw", "gradle",
           "gradlew", "composer", "make", "uv", "poetry", "gh"}
SUBCOMMAND_RE = re.compile(r"[a-z][a-z0-9:_-]{0,30}")
SHOWN_RUNS = 20
SHOWN_TOOLS = 12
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


def command_kind(command: str) -> str:
    """The program a shell command runs, without its arguments: they can hold anything. A leading `cd` and
    variable assignments are skipped; of a chain or a pipe the first program counts."""
    for part in re.split(r"&&|\|\|?|;|\n", command):
        words = part.strip(" \t\r(){}").split()
        while words and re.match(r"^\w+=", words[0]):
            words.pop(0)
        if not words or words[0] in ("cd", "export", "set"):
            continue
        if words[0] in ("for", "while", "until", "if", "case"):
            return "shell script"
        program = re.sub(r"\.(exe|cmd|bat)$", "", re.split(r"[\\/]", words[0].strip("'\""))[-1])
        if not re.fullmatch(r"[A-Za-z][\w.-]{0,30}", program):
            return "other"
        rest = words[1:]
        if program in RUNNERS and rest:
            if rest[0] == "run" and len(rest) > 1:
                rest = rest[1:]
            if SUBCOMMAND_RE.fullmatch(rest[0]):
                return f"{program} {rest[0]}"
        return program
    return "other"


def text_length(content) -> int:
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(b.get("text") or "") for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return 0


def read_run(path: Path) -> dict:
    """What happened in one log file: where the main session sent the agent a new message, where it was
    compacted, and how long each tool result was. Keeps sizes and names, no text."""
    resumed: list[dict] = []
    compacted: list[int] = []
    outputs: list[tuple] = []
    calls: dict = {}
    seen: set = set()
    size = 0
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return {"resumed": [], "compacted": [], "outputs": []}
    with handle:
        for number, line in enumerate(handle):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") if isinstance(entry, dict) else None
            if not isinstance(message, dict):
                continue
            content = message.get("content")
            blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            for b in blocks:
                if b.get("type") == "tool_use":
                    name, given = str(b.get("name") or "?"), b.get("input")
                    if name in ("Bash", "PowerShell") and isinstance(given, dict):
                        name = f"{name}: {command_kind(str(given.get('command') or ''))}"
                    calls[b.get("id")] = name
                elif b.get("type") == "tool_result":
                    outputs.append((calls.get(b.get("tool_use_id"), "?"), text_length(b.get("content"))))
            usage = message.get("usage")
            if isinstance(usage, dict):
                size = sum(usage.get(k) for k in KINDS[:3] if isinstance(usage.get(k), int)) or size
                key = message.get("id") or number
                if key not in seen and resumed:
                    resumed[-1]["requests_after"] += 1
                seen.add(key)
            elif entry.get("type") == "user" and seen:
                origin = entry.get("origin")
                if entry.get("isCompactSummary"):
                    compacted.append(size)
                elif isinstance(origin, dict) and origin.get("kind") == "coordinator":
                    resumed.append({"prompt": size, "requests_after": 0})
    return {"resumed": resumed, "compacted": compacted, "outputs": outputs}


def tool_rows(outputs: dict) -> list[dict]:
    """Per agent and kind of call the number of results and their length in characters, the largest sum first."""
    rows = []
    for (agent, kind), sizes in outputs.items():
        sizes.sort()
        rows.append({"agent": agent, "call": kind, "calls": len(sizes), "chars": sum(sizes),
                     "median": sizes[len(sizes) // 2], "largest": sizes[-1]})
    return sorted(rows, key=lambda r: -r["chars"])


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


def report(root: Path, logs: Path, sessions: list[Path], with_runs: bool = False, with_tools: bool = False) -> dict:
    runs: list[dict] = []
    outputs: dict = {}

    def details(path: Path, name: str, usage: dict, session: str) -> None:
        if not (with_runs or with_tools):
            return
        run = read_run(path)
        for kind, length in run["outputs"]:
            outputs.setdefault((name, kind), []).append(length)
        if name != MAIN and usage["requests"]:
            sizes = [prompt_size(r) for r in usage["requests"]]
            runs.append({"agent": name, "session": session, "run": path.stem.replace("agent-", "", 1),
                         "requests": len(sizes), "start_tokens": sizes[0], "largest_prompt": max(sizes),
                         "cache_read_input_tokens": sum(r["cache_read_input_tokens"] for r in usage["requests"]),
                         "resumed": run["resumed"], "compacted_at": run["compacted"]})

    rows: dict = {}
    unread: list[str] = []
    first = last = None
    for session in sessions:
        usage = read_usage(session)
        if usage["lines"] and not usage["recognised"]:
            unread.append(session.name)
        add(rows.setdefault(MAIN, empty_row()), usage)
        details(session, MAIN, usage, session.stem)
        for stamp in (usage["first"], usage["last"]):
            if stamp:
                first = min(first, stamp) if first else stamp
                last = max(last, stamp) if last else stamp
        sub = logs / session.stem
        for transcript in (sorted(sub.rglob("agent-*.jsonl")) if sub.is_dir() else []):
            name, usage_of_run = agent_name(transcript), read_usage(transcript)
            add(rows.setdefault(name, empty_row()), usage_of_run)
            details(transcript, name, usage_of_run, session.stem)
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
        **({"runs": sorted(runs, key=lambda r: -r["cache_read_input_tokens"])} if with_runs else {}),
        **({"tool_output": tool_rows(outputs)} if with_tools else {}),
        "weights": WEIGHTS,
        "note": "Token counts as the session logs record them, not a price. The log format is internal to "
                "Claude Code and can change; /usage is the reference.",
    }


def aligned(table: list[tuple], left: tuple = (0,)) -> list[str]:
    widths = [max(len(row[i]) for row in table) for i in range(len(table[0]))]
    return ["  " + "  ".join(c.ljust(w) if i in left else c.rjust(w)
                             for i, (c, w) in enumerate(zip(row, widths))).rstrip() for row in table]


def render_runs(runs: list[dict]) -> list[str]:
    table = [("Agent", "Run", "Requests", "Start size", "Largest", "Cache read", "Resumed at (requests after)", "Compacted at")]
    for r in runs[:SHOWN_RUNS]:
        table.append((r["agent"], r["run"][:8], str(r["requests"]), f"{r['start_tokens']:,}", f"{r['largest_prompt']:,}",
                      f"{r['cache_read_input_tokens']:,}",
                      ", ".join(f"{m['prompt'] / 1000:.0f}K ({m['requests_after']})" for m in r["resumed"]) or "-",
                      ", ".join(f"{size / 1000:.0f}K" for size in r["compacted_at"]) or "-"))
    more = f", the {SHOWN_RUNS} with the most cache reads (--json gives all)" if len(runs) > SHOWN_RUNS else ""
    out = ["", f"{len(runs)} runs of agents{more}"] + aligned(table, left=(0, 1, 6, 7))
    late = [m for r in runs for m in r["resumed"] if m["prompt"] > LONG_PROMPT]
    if late:
        out.append(f"{len(late)} time(s) an agent got a new message while its prompt was above 100,000 tokens; every "
                   f"request after it ({sum(m['requests_after'] for m in late)} in all) read that prompt again.")
    return out


def render_tools(rows: list[dict]) -> list[str]:
    table = [("Agent", "Call", "Calls", "Characters", "Median", "Largest")]
    table += [(r["agent"], r["call"], str(r["calls"]), f"{r['chars']:,}", f"{r['median']:,}", f"{r['largest']:,}")
              for r in rows[:SHOWN_TOOLS]]
    return ["", "What tool calls returned, in characters, the largest sums first"] + aligned(table, left=(0, 1))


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
    if "runs" in data:
        out += render_runs(data["runs"])
    if "tool_output" in data:
        out += render_tools(data["tool_output"])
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
    ap.add_argument("--runs", action="store_true", help="also list each run of an agent and where it was resumed")
    ap.add_argument("--tools", action="store_true", help="also give the length of what each kind of tool call returned")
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
    data = report(root, logs, sessions, args.runs, args.tools)
    print(json.dumps(data, indent=2) if args.json else render(data))
    if data["total_tokens"] == 0:
        return 1
    return 0


if __name__ == "__main__":
    utf8_stdio()
    sys.exit(main(sys.argv[1:]))
