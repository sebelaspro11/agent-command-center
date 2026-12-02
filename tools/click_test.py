"""Click a roster row via CDP, then screenshot to prove interaction works."""

import asyncio
import base64
import json
import subprocess
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
CLICK_INDEX = int(sys.argv[2]) if len(sys.argv) > 2 else 3
OUT = sys.argv[3] if len(sys.argv) > 3 else "/tmp/ui-selected.png"
PORT = 9336

CHROME = [
    "chromium", "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
    "--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=swiftshader",
    "--window-size=1600,900", f"--remote-debugging-port={PORT}",
    "--user-data-dir=/tmp/cdp-profile4", "about:blank",
]

CLICK = f"""
(() => {{
  const rows = document.querySelectorAll('.roster-row');
  if (!rows.length) return 'no rows';
  rows[{CLICK_INDEX}].click();
  return 'clicked ' + rows[{CLICK_INDEX}].innerText.replace(/\\n/g, ' | ');
}})()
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
            await asyncio.sleep(9)

            cmd = {"id": 20, "method": "Runtime.evaluate",
                   "params": {"expression": CLICK, "returnByValue": True}}
            await ws.send(json.dumps(cmd))

            result = None
            deadline = time.time() + 15
            while time.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                if msg.get("id") == 20:
                    result = msg.get("result", {}).get("result", {}).get("value")
                    break
            print("click result:", result)

            await asyncio.sleep(3.5)  # let the camera fly in

            await ws.send(json.dumps({"id": 21, "method": "Page.captureScreenshot",
                                      "params": {"format": "png"}}))
            deadline = time.time() + 20
            while time.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                if msg.get("id") == 21:
                    data = msg["result"]["data"]
                    open(OUT, "wb").write(base64.b64decode(data))
                    print("saved", OUT)
                    return 0
            print("no screenshot")
            return 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
