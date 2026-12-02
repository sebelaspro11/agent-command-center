"""Capture browser console errors from the dashboard via Chrome DevTools Protocol."""

import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
PORT = 9333

CHROME = [
    "chromium",
    "--headless=new",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--enable-unsafe-swiftshader",
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--window-size=1600,900",
    f"--remote-debugging-port={PORT}",
    "--user-data-dir=/tmp/cdp-profile",
    "about:blank",
]


async def main() -> int:
    proc = subprocess.Popen(CHROME, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(50):
            try:
                data = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                for target in data:
                    if target.get("type") == "page":
                        ws_url = target["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.3)

        if not ws_url:
            print("could not reach CDP")
            return 1

        messages = []
        async with websockets.connect(ws_url, max_size=20_000_000) as ws:
            await ws.send(json.dumps({"id": 1, "method": "Runtime.enable"}))
            await ws.send(json.dumps({"id": 2, "method": "Log.enable"}))
            await ws.send(json.dumps({"id": 3, "method": "Page.enable"}))
            await ws.send(
                json.dumps({"id": 4, "method": "Page.navigate", "params": {"url": URL}})
            )

            deadline = time.time() + 18
            while time.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                method = msg.get("method")
                if method == "Runtime.exceptionThrown":
                    d = msg["params"]["exceptionDetails"]
                    desc = d.get("exception", {}).get("description") or d.get("text")
                    messages.append(("EXCEPTION", desc))
                elif method == "Runtime.consoleAPICalled":
                    p = msg["params"]
                    if p.get("type") in ("error", "warning"):
                        text = " ".join(
                            str(a.get("value", a.get("description", "")))
                            for a in p.get("args", [])
                        )
                        messages.append((p["type"].upper(), text))
                elif method == "Log.entryAdded":
                    e = msg["params"]["entry"]
                    if e.get("level") in ("error", "warning"):
                        messages.append((e["level"].upper(), e.get("text", "")))

        if not messages:
            print("no console errors")
        for level, text in messages[:25]:
            print(f"[{level}] {text[:600]}")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
