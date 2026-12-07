#!/usr/bin/env python3
"""MCP server stdio untuk iTa'LeEm (baca sahaja).

Daftar dalam Hermes:
    hermes config set mcp_servers.italeem.command "<path python>"
    hermes config set mcp_servers.italeem.args '["D:/20_DEV/academic-monitor-poc/mcp_server.py"]'

Protokol: JSON-RPC 2.0, satu objek JSON setiap baris (stdio).
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import italeem_auth as ia  # noqa: E402
from app import italeem_extras as ix  # noqa: E402
from app import italeem_client as ic  # noqa: E402
from app.italeem_tools import ready_specs  # noqa: E402

SERVER_INFO = {"name": "italeem", "version": "0.1.0"}
PROTOCOL = "2024-11-05"

TOOLS = [
    {"name": s["name"], "description": s["description"], "inputSchema": s["parameters"]}
    for s in ready_specs()
]


def call_tool(name: str, args: dict) -> dict:
    if name == "italeem_status":
        info = ic.site_info()
        return {"user": info.get("fullname"), "userid": info.get("userid"),
                "site": info.get("sitename"), "release": info.get("release"),
                "courses": len(ic.courses())}

    if name == "italeem_courses":
        return {"courses": ic.courses()}

    if name == "italeem_assignments":
        cs = ic.courses()
        rows = ic.assignments([c["id"] for c in cs])
        if args.get("only_missing_due"):
            rows = [r for r in rows if not r["duedate"]]
        return {"count": len(rows), "assignments": rows}

    if name == "italeem_changes":
        return ic.snapshot(update_state=bool(args.get("update_state")))

    if name == "italeem_attendance":
        return ic.attendance_all()

    if name == "italeem_submissions":
        return ix.submissions(course_code=args.get("course_code"),
                              only_pending=bool(args.get("only_pending")),
                              refresh=bool(args.get("refresh")))

    if name == "italeem_deadlines":
        return ix.deadlines(days=int(args.get("days", 30)),
                            include_past=bool(args.get("include_past")),
                            include_submitted=bool(args.get("include_submitted")),
                            refresh=bool(args.get("refresh")))

    if name == "italeem_announcements":
        return ix.announcements(course_code=args.get("course_code"),
                                since_days=int(args.get("since_days", 14)),
                                refresh=bool(args.get("refresh")))

    if name == "italeem_files":
        return ix.files(course_code=args.get("course_code"),
                        section=args.get("section"),
                        since_days=args.get("since_days"),
                        kind=args.get("kind"),
                        limit=int(args.get("limit", 200)),
                        refresh=bool(args.get("refresh")))

    if name == "italeem_auth":
        state = ia.check(refresh=bool(args.get("refresh")))
        return state.as_dict()

    if name == "italeem_report":
        cs = ic.courses()
        ids = [c["id"] for c in cs]
        asg = ic.assignments(ids)
        att = ic.attendance_all()
        open_now = []
        closed = 0
        for co in att.get("courses", []):
            for r in co.get("open", []):
                open_now.append({"course": co["course"], "date": r["date"], "time": r["time"],
                                 "url": co.get("url")})
            closed += len(co.get("closed", []))
        return {
            "courses": len(cs),
            "assignments_without_due": [{"course": a["course"], "name": a["name"], "url": a["url"]}
                                        for a in asg if not a["duedate"]],
            "attendance_open_now": open_now,
            "attendance_closed_sessions": closed,
            "attendance_error": att.get("error", ""),
            "note": ("Sesi bertanda '?' yang tiada butang submit bermakna tetingkap belum "
                     "dibuka pensyarah — bukan terlepas."),
        }

    raise ValueError(f"tool tidak dikenali: {name}")


def reply(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg: dict) -> dict | None:
    method = msg.get("method")
    mid = msg.get("id")

    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            data = call_tool(name, args)
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                "isError": False,
            }}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                "isError": True,
            }}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": f"method tidak dikenali: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            out = handle(msg)
        except Exception:
            out = {"jsonrpc": "2.0", "id": msg.get("id"),
                   "error": {"code": -32603, "message": traceback.format_exc(limit=2)}}
        if out is not None:
            reply(out)


if __name__ == "__main__":
    main()
