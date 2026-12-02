"""Listen on the dashboard WebSocket and print state changes for N seconds.

Usage: venv/bin/python ws_listen.py wss://<host>/ws [seconds]
"""

import asyncio
import json
import ssl
import sys
import time

import websockets


async def main(url: str, seconds: float) -> int:
    ctx = ssl.create_default_context()
    deadline = time.monotonic() + seconds
    async with websockets.connect(url, ssl=ctx, open_timeout=20) as ws:
        print("listening:", url, flush=True)
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(1.0, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            msg = json.loads(raw)
            kind = msg.get("type")
            if kind == "snapshot":
                print("snapshot (initial state)", flush=True)
                continue
            event = msg.get("event") or msg.get("type")
            agent = msg.get("agent_id")
            status = msg.get("status")
            if event or agent:
                print(f"  {time.strftime('%H:%M:%S')} {agent} {status} <- {event}", flush=True)
    return 0


if __name__ == "__main__":
    url = sys.argv[1]
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 45.0
    try:
        sys.exit(asyncio.run(main(url, secs)))
    except Exception as exc:
        print(f"WS FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
