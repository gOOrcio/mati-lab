#!/usr/bin/env python3
"""Pull / push the 'Dashboard' (url_path dashboard-info, the system default panel) via the HA websocket API.

    python3 dashboards/dashboard.py pull   # HA -> dashboards/dashboard-info.json
    python3 dashboards/dashboard.py push   # dashboards/dashboard-info.json -> HA
    HA_DASHBOARD=dashboard-dreame python3 dashboards/dashboard.py pull   # the Dreame dashboard

HA is the source of truth (edit in the UI, then pull). The token is read from $HA_TOKEN_FILE
(default ~/.config/ha/claude-token) - a long-lived HA access token, never committed.
"""
import asyncio
import json
import os
import pathlib
import sys

import websockets

URL = os.environ.get("HA_WS", "wss://ha.mati-lab.online/api/websocket")  # via Caddy TLS; never send the token over plain ws://
URL_PATH = os.environ.get("HA_DASHBOARD", "dashboard-info")   # also: dashboard-dreame
FILE = pathlib.Path(__file__).with_name(f"{URL_PATH}.json")


async def call(msg):
    token = pathlib.Path(os.path.expanduser(os.environ.get("HA_TOKEN_FILE", "~/.config/ha/claude-token"))).read_text().strip()
    async with websockets.connect(URL, max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await ws.recv()).get("type") != "auth_ok":
            sys.exit("auth failed")
        await ws.send(json.dumps({"id": 1, **msg}))
        while True:
            r = json.loads(await ws.recv())
            if r.get("id") == 1 and r.get("type") == "result":
                if not r.get("success"):
                    sys.exit(f"HA error: {r.get('error')}")
                return r.get("result")


def main(cmd):
    if cmd == "pull":
        cfg = asyncio.run(call({"type": "lovelace/config", "url_path": URL_PATH}))
        FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        print(f"pulled {FILE.name}: " + ", ".join(f"{v['title']} ({sum(len(s.get('cards', [])) for s in v.get('sections', []))})" for v in cfg["views"]))
    elif cmd == "push":
        asyncio.run(call({"type": "lovelace/config/save", "url_path": URL_PATH, "config": json.loads(FILE.read_text())}))
        print(f"pushed {FILE.name}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
