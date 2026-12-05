"""Engine logs (console.log of the game, a dedicated server or Workbench).

One read-only operation: summarize a console.log. Lines look like
"HH:MM:SS.mmm  CATEGORY  (E): message", indented by the call depth; a script
exception spans several lines ("Virtual Machine Exception", "Reason: ...",
"Function: ...", "Stack trace:"...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from gdc_enfusion_mcp.tools.game import READ_ONLY

_LINE = re.compile(r"^(\d\d:\d\d:\d\d\.\d{3})\s+(\w+)\s*(\((?:E|W)\))?\s*:\s?(.*)$")
_NUMBERS = re.compile(r"0x[0-9A-Fa-f]+|\b\d+(?:\.\d+)?\b")

# (label, regex on the message[, prefix]) of the lines worth a place in the timeline.
EVENTS = [
    ("mission", re.compile(r"Starting new playthrough .* for mission '([^']*)'")),
    ("server", re.compile(r"Server Name:\s*'(.*)'")),
    ("player", re.compile(r"Authenticated player: .*name=(.*)"), "Authenticated player: "),
    ("player", re.compile(r"(Player (?:connected|disconnected): .*)")),
    ("network", re.compile(r"(Server L2 recv Disconnect .*)")),
    ("network", re.compile(r"(Client L2 connection destroyed.*)")),
    ("network", re.compile(r"(Total number of players: .*)")),
    ("replication", re.compile(r"(RplCreationError: .*)")),
    ("game", re.compile(r"(Game destroyed\.)")),
]


@dataclass
class Group:
    count: int
    first: str  # timestamp
    example: str


@dataclass
class Summary:
    header: list[str] = field(default_factory=list)
    timeline: list[str] = field(default_factory=list)
    errors: dict[tuple[str, str], Group] = field(default_factory=dict)
    warnings: int = 0
    lines: int = 0
    leaks: int = 0  # lines of the shutdown "Resource leaks" report, not counted as errors


# Every Workbench or game run ends with this block of (E) lines, one "<resource path>   <count>" each:
# a shutdown report of resources still referenced, not errors of the run.
LEAKS_HEADER = "==== Resource leaks ===="
_LEAK_ENTRY = re.compile(r"^\S.*\s\d+$")


def is_leak_entry(msg: str) -> bool:
    return bool(_LEAK_ENTRY.match(msg))


def _resolve(path: str) -> tuple[Path, list[str]]:
    p = Path(path.strip().strip('"')).expanduser()
    if p.is_dir():
        others = sorted(f.name for f in p.iterdir() if f.is_file() and f.name != "console.log")
        p = p / "console.log"
        if not p.is_file():
            raise ToolError(f"No console.log in {p.parent}.")
        return p, others
    if not p.is_file():
        raise ToolError(f"Log file not found: {path}")
    return p, []


def summarize_text(lines: list[str], max_events: int = 80) -> Summary:
    s = Summary(lines=len(lines))
    i = 0
    in_leaks = False
    while i < len(lines):
        raw = lines[i].rstrip("\r\n")
        i += 1
        if raw.startswith("Log ") and " started at " in raw:
            s.header.append(raw)
            continue
        m = _LINE.match(raw)
        if not m:
            continue
        time, category, level, msg = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        if msg == LEAKS_HEADER:
            in_leaks = True
            continue
        if in_leaks:
            if level == "(E)" and is_leak_entry(msg):
                s.leaks += 1
                continue
            in_leaks = False
        if msg.startswith(("Initializing engine, version", "CLI Params:")) or msg.startswith("Creating game instance"):
            if not any(h.endswith(msg) for h in s.header):
                s.header.append(msg)
        if msg == "Virtual Machine Exception":
            # The details follow on unprefixed lines until the next timestamped line.
            details = []
            while i < len(lines) and not _LINE.match(lines[i]):
                d = " ".join(lines[i].split())
                i += 1
                if d.startswith(("Reason:", "Class:", "Function:")) or (d.startswith("scripts/") and not any(x.startswith("at ") for x in details)):
                    details.append(d if not d.startswith("scripts/") else "at " + d)
            msg = "Virtual Machine Exception — " + "; ".join(details)
            if len(s.timeline) < max_events:
                s.timeline.append(f"{time}  [script] {msg}")
        else:
            for label, rx, *prefix in EVENTS:
                e = rx.search(msg)
                if e and len(s.timeline) < max_events:
                    s.timeline.append(f"{time}  [{label}] {''.join(prefix)}{e.group(1)}")
                    break
        if level == "(W)":
            s.warnings += 1
        elif level == "(E)":
            key = (category, _NUMBERS.sub("#", msg)[:200])
            g = s.errors.get(key)
            if g:
                g.count += 1
            else:
                s.errors[key] = Group(1, time, msg[:300])
    return s


def summary(path: str, top: int = 25) -> str:
    p, others = _resolve(path)
    s = summarize_text(p.read_text(encoding="utf-8", errors="replace").splitlines())
    total_errors = sum(g.count for g in s.errors.values())
    out = [f"File: {p} ({s.lines} lines)"]
    if others:
        out.append(f"Other files in the folder: {', '.join(others)} (crash.log holds the script exceptions)")
    out += s.header + ["", f"Timeline ({len(s.timeline)} events):"]
    out += [f"  {t}" for t in s.timeline] or ["  (none)"]
    groups = sorted(s.errors.items(), key=lambda kv: (-kv[1].count, kv[1].first))
    out += ["", f"Errors: {total_errors} in {len(groups)} kinds; warnings: {s.warnings}. Most frequent:"]
    if s.leaks:
        out.insert(-1, f"Not counted as errors: {s.leaks} lines of the 'Resource leaks' report written at exit.")
    for (category, _), g in groups[:top]:
        out.append(f"  {g.count:>6} × {category}  (first {g.first})  {g.example}")
    if len(groups) > top:
        out.append(f"  ... and {len(groups) - top} more kinds")
    return "\n".join(out)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def log_summary(
        path: Annotated[str, Field(description="A console.log file, or a log folder (logs_YYYY-MM-DD_HH-MM-SS) holding one.")],
        top: Annotated[int, Field(ge=1, le=200, description="How many kinds of errors to list.")] = 25,
    ) -> str:
        """Summarize one engine console.log (game client, dedicated server or Workbench).

        Gives the versions and command line, a timeline of the key events (mission
        loaded, server joined, players connecting and leaving, disconnect reasons,
        replication errors, script exceptions with their reason and function) and
        the errors grouped by message, numbers ignored, most frequent first.
        Read the log itself around a timestamp to see the details.
        """
        return summary(path, top)
