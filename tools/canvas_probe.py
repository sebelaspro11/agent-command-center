"""Inspect the live dashboard canvas: size, WebGL context, pixel sample."""

import asyncio
import json
import subprocess
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
PORT = 9334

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
    "--user-data-dir=/tmp/cdp-profile2",
    "about:blank",
]

PROBE = r"""
(() => {
  const c = document.querySelector('canvas');
  if (!c) return { canvas: false };
  const r = c.getBoundingClientRect();
  const gl = c.getContext('webgl2') || c.getContext('webgl');
  let pixel = null;
  try {
    const px = new Uint8Array(4);
    if (gl) {
      gl.readPixels(Math.floor(c.width/2), Math.floor(c.height/2), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      pixel = Array.from(px);
    }
  } catch (e) { pixel = 'err:' + e.message; }
  return {
    canvas: true,
    cssW: Math.round(r.width), cssH: Math.round(r.height),
    bufW: c.width, bufH: c.height,
    hasGL: !!gl,
    glVersion: gl ? gl.getParameter(gl.VERSION) : null,
    pixel,
  };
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

        async with websockets.connect(ws_url, max_size=40_000_000) as ws:
            await ws.send(json.dumps({"id": 1, "method": "Runtime.enable"}))
            await ws.send(json.dumps({"id": 2, "method": "Page.enable"}))
            await ws.send(json.dumps({"id": 3, "method": "Page.navigate", "params": {"url": URL}}))
            await asyncio.sleep(10)
            await ws.send(json.dumps({
                "id": 10,
                "method": "Runtime.evaluate",
                "params": {"expression": PROBE, "returnByValue": True, "awaitPromise": False},
            }))
            deadline = time.time() + 20
            while time.time() < deadline:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                if msg.get("id") == 10:
                    print(json.dumps(msg.get("result", {}).get("result", {}).get("value"), indent=2))
                    return 0
            print("no probe result")
            return 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
