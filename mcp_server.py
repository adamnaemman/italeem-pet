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

from app import italeem_client as ic  # noqa: E402

SERVER_INFO = {"name": "italeem", "version": "0.1.0"}
PROTOCOL = "2024-11-05"

TOOLS = [
    {
        "name": "italeem_status",
        "description": "Semak token iTa'LeEm, identiti pengguna dan jumlah kursus.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "italeem_courses",
        "description": "Senarai kursus semester semasa (kod + nama penuh).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "italeem_assignments",
        "description": ("Senarai assignment. Dengan only_missing_due=true, pulangkan hanya "
                        "assignment yang TIADA due date (kesilapan pensyarah yang perlu dikesan)."),
        "inputSchema": {
            "type": "object",
            "properties": {"only_missing_due": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_changes",
        "description": ("Item baharu (fail/folder/assignment) sejak scan lepas, dibandingkan dengan "
                        "state lokal. update_state=true untuk jadikan scan ini baseline baharu."),
        "inputSchema": {
            "type": "object",
            "properties": {"update_state": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_attendance",
        "description": ("Status kehadiran setiap kursus: sesi yang DIBUKA sekarang (boleh diisi), "
                        "sudah ditanda, sudah ditutup, dan akan datang. Perhatian: tanda '?' "
                        "bukan bermakna terlepas — sesi hanya boleh diisi bila pensyarah membuka. "
                        "Memerlukan cookie sesi (ITALEEM_COOKIE)."),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "italeem_report",
        "description": ("Laporan gabungan: assignment tanpa due date + sesi kehadiran yang "
                        "DIBUKA sekarang. Ringkasan untuk push Telegram selepas kelas."),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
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
