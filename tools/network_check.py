"""Report failed network requests and console errors for the dashboard."""

import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
PORT = 9335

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
    "--user-data-dir=/tmp/cdp-profile3",
    "about:blank",
]


async def main() -> int:
    proc = subprocess.Popen(CHROME, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(60):
            try:
                data = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                for t in data:
                    if t.get("type") == "page":
                        ws_url = t["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.3)

        failed = []
        requests = []
        errors = []
        async with websockets.connect(ws_url, max_size=40_000_000) as ws:
            for i, method in enumerate(["Runtime.enable", "Log.enable", "Network.enable", "Page.enable"], start=1):
                await ws.send(json.dumps({"id": i, "method": method}))
            await ws.send(json.dumps({"id": 9, "method": "Page.navigate", "params": {"url": URL}}))

            deadline = time.time() + 16
            pending = {}
            while time.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                m = msg.get("method")
                if m == "Network.requestWillBeSent":
                    pending[msg["params"]["requestId"]] = msg["params"]["request"]["url"]
                elif m == "Network.loadingFailed":
                    failed.append((pending.get(msg["params"]["requestId"], "?"), msg["params"].get("errorText")))
                elif m == "Network.responseReceived":
                    requests.append(msg["params"]["response"]["url"])
                elif m == "Runtime.exceptionThrown":
                    d = msg["params"]["exceptionDetails"]
                    errors.append(d.get("exception", {}).get("description") or d.get("text"))
                elif m == "Log.entryAdded" and msg["params"]["entry"].get("level") == "error":
                    errors.append(msg["params"]["entry"].get("text"))

        print("--- external requests ---")
        for u in requests:
            if not u.startswith("http://127.0.0.1") and not u.startswith("data:"):
                print("  ", u[:120])
        print("--- failed ---")
        for u, err in failed[:15]:
            print(f"   {err}: {u[:120]}")
        print("--- errors ---")
        for e in errors[:10]:
            print("  ", (e or "")[:300])
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
