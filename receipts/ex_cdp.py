"""
CDP（Chrome DevTools Protocol）低レベルヘルパー
"""

import re, json, asyncio, subprocess
import requests
import websockets

EX_LOGIN_URL = "https://shinkansen1.jr-central.co.jp/RSV_P/index.htm"


def find_cdp_port():
    """browser-use が起動した Chrome の CDP ポートを ps から取得"""
    result = subprocess.run(["ps", "aux"], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        if "remote-debugging-port" in line and "browser-use-user-data-dir" in line:
            m = re.search(r"--remote-debugging-port=(\d+)", line)
            if m:
                return int(m.group(1))
    raise RuntimeError(
        "CDPポートが見つかりません。\n"
        f"  browser-use --profile 'Default' --session ex open {EX_LOGIN_URL}\n"
        "を実行してください。"
    )


def get_shinkansen_tabs(port):
    tabs = requests.get(f"http://localhost:{port}/json").json()
    return [t for t in tabs if "shinkansen" in t.get("url", "") and t.get("type") == "page"]


def close_extra_tabs(port, keep_id):
    for t in requests.get(f"http://localhost:{port}/json").json():
        if t["id"] != keep_id and t.get("type") == "page":
            requests.get(f"http://localhost:{port}/json/close/{t['id']}")


async def cdp(ws, method, params={}, uid=1, timeout=15):
    await ws.send(json.dumps({"id": uid, "method": method, "params": params}))
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if msg.get("id") == uid:
            return msg


async def js(ws, expr, uid=1):
    """JS を実行して結果を返す"""
    return await cdp(ws, "Runtime.evaluate", {"expression": expr}, uid)


async def js_click(ws, expr, uid=1):
    """クリック等のユーザー操作を模倣（応答を待たずに抜ける）"""
    await ws.send(json.dumps({"id": uid, "method": "Runtime.evaluate",
                              "params": {"expression": expr, "userGesture": True}}))
    await asyncio.sleep(0.3)
