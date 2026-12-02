"""Check the dashboard WebSocket through the public tunnel.

Usage: venv/bin/python ws_check.py wss://<host>/ws
"""

import asyncio
import json
import ssl
import sys

import websockets


async def main(url: str) -> int:
    ctx = ssl.create_default_context()
    async with websockets.connect(url, ssl=ctx, open_timeout=20) as ws:
        raw = await asyncio.wait_for(ws.recv(), timeout=20)
        msg = json.loads(raw)
        print("connected:", url)
        print("first message type:", msg.get("type"))
        agents = msg.get("agents", {})
        print("agents in snapshot:", len(agents))
        for agent_id in sorted(agents):
            print(f"  {agent_id:16s} {agents[agent_id]['status']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main(sys.argv[1])))
    except Exception as exc:
        print(f"WS FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)
