"""Wait until an agent shows WORKING in the dashboard, then screenshot it."""

import asyncio
import base64
import json
import subprocess
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/ui-working.png"
WAIT = float(sys.argv[3]) if len(sys.argv) > 3 else 150.0
PORT = 9337

CHROME = [
    "chromium", "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
    "--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=swiftshader",
    "--window-size=1600,900", f"--remote-debugging-port={PORT}",
    "--user-data-dir=/tmp/cdp-profile5", "about:blank",
]

POLL = """
(() => {
  const working = document.querySelectorAll('.roster-row.is-working').length;
  const thinking = document.querySelectorAll('.roster-row.is-thinking').length;
  return working + ':' + thinking;
})()
"""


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

        async with websockets.connect(ws_url, max_size=60_000_000) as ws:
            await ws.send(json.dumps({"id": 1, "method": "Page.enable"}))
            await ws.send(json.dumps({"id": 2, "method": "Runtime.enable"}))
            await ws.send(json.dumps({"id": 3, "method": "Page.navigate", "params": {"url": URL}}))
            await asyncio.sleep(8)

            deadline = time.time() + WAIT
            msg_id = 100
            shot = False
            while time.time() < deadline:
                msg_id += 1
                await ws.send(json.dumps({
                    "id": msg_id, "method": "Runtime.evaluate",
                    "params": {"expression": POLL, "returnByValue": True},
                }))
                value = None
                inner = time.time() + 4
                while time.time() < inner:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    msg = json.loads(raw)
                    if msg.get("id") == msg_id:
                        value = msg.get("result", {}).get("result", {}).get("value")
                        break
                if value and value.split(":")[0] not in ("0", ""):
                    print(f"working detected ({value}) at {time.strftime('%H:%M:%S')}")
                    await asyncio.sleep(2.0)
                    await ws.send(json.dumps({
                        "id": 900, "method": "Page.captureScreenshot",
                        "params": {"format": "png"},
                    }))
                    cap_deadline = time.time() + 20
                    while time.time() < cap_deadline:
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                        except asyncio.TimeoutError:
                            continue
                        msg = json.loads(raw)
                        if msg.get("id") == 900:
                            open(OUT, "wb").write(base64.b64decode(msg["result"]["data"]))
                            print("saved", OUT)
                            shot = True
                            break
                    break
                await asyncio.sleep(1.0)

            if not shot:
                print("never saw a WORKING state within", WAIT, "s")
                return 2
            return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
