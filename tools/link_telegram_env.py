import os
from pathlib import Path

PROFILE_ENV = Path(os.path.expanduser(
    r"~\AppData\Local\hermes\profiles\adamnaeman\.env"))
PROJECT_ENV = Path(r"D:\20_DEV\academic-monitor-poc\.env")

want = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_HOME_CHANNEL")
found = {}
for line in PROFILE_ENV.read_text(encoding="utf-8", errors="replace").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        k = k.strip()
        if k in want and v.strip():
            found[k] = v.strip()

if "TELEGRAM_BOT_TOKEN" not in found:
    raise SystemExit("token bot tidak dijumpai dalam profile .env")

chat = found.get("TELEGRAM_HOME_CHANNEL") or "947680779"

existing = {}
if PROJECT_ENV.exists():
    for line in PROJECT_ENV.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            existing[k.strip()] = v.strip()

existing["TELEGRAM_BOT_TOKEN"] = found["TELEGRAM_BOT_TOKEN"]
existing["TELEGRAM_CHAT_ID"] = chat

lines = [f"{k}={v}" for k, v in existing.items()]
PROJECT_ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")

print("token disalin:", found["TELEGRAM_BOT_TOKEN"][:6] + "…" + found["TELEGRAM_BOT_TOKEN"][-4:])
print("chat id:", chat)
print("kunci dalam .env projek:", sorted(existing))
