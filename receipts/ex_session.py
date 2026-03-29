"""
EX予約 ログイン・セッション管理
"""

import asyncio
from pathlib import Path
import websockets

from ex_cdp import EX_LOGIN_URL, get_shinkansen_tabs, js, js_click

ENV_PATH = Path(__file__).parent.parent / ".env"


class SessionExpired(Exception):
    pass


def load_env():
    env = {}
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env


async def go_to_menu(port):
    """現在のページ状態によらずメインメニューへ遷移する。
    ログインページに戻っていたら SessionExpired を送出する。"""
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        # すでにメニューにいれば何もしない
        r = await js(ws, "document.querySelector('a[name=\"b-10\"]') !== null", 1)
        if r["result"]["result"].get("value"):
            return

        # ログインフォームが出ていたらセッション切れ
        r = await js(ws, "!!document.querySelector('#pw-2')", 2)
        if r["result"]["result"].get("value"):
            raise SessionExpired("セッションが切れています。再ログインが必要です。")

        # 全ログイン済みページのナビに「メニュー」リンクがあればクリック
        r = await js(ws, "!!Array.from(document.querySelectorAll('a')).find(a => a.textContent.trim() === 'メニュー')", 3)
        if r["result"]["result"].get("value"):
            await js_click(ws, "Array.from(document.querySelectorAll('a')).find(a => a.textContent.trim() === 'メニュー').click()")
        else:
            await js_click(ws, f"location.href='{EX_LOGIN_URL}'")

    # メニューが表示されるまで最大10秒ポーリング
    for _ in range(20):
        await asyncio.sleep(0.5)
        tab = get_shinkansen_tabs(port)[0]
        async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
            r = await js(ws, "document.querySelector('a[name=\"b-10\"]') !== null", 1)
            if r["result"]["result"].get("value"):
                return
            r = await js(ws, "!!document.querySelector('#pw-2')", 2)
            if r["result"]["result"].get("value"):
                raise SessionExpired("セッションが切れています。再ログインが必要です。")

    raise SessionExpired("メニューへの遷移がタイムアウトしました。")


async def ensure_logged_in(port, ex_id, ex_pass):
    """未ログインならログイン。OTPが必要な場合は対話入力。"""
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, "document.querySelector('a[name=\"b-10\"]') !== null", 1)
        if r["result"]["result"].get("value"):
            print("✓ ログイン済み")
            return

    # ログインフォームへ遷移
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, "document.querySelector('#pw-2') !== null", 1)
        if not r["result"]["result"].get("value"):
            await js_click(ws, f"location.href='{EX_LOGIN_URL}'")
            await asyncio.sleep(3)

    print("→ ログイン中...")
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        await js_click(ws, (
            f"document.querySelector('#pw-2').value='{ex_id}';"
            f"document.querySelector('#pw-1').value='{ex_pass}';"
            f"document.querySelector('#sb-1').click();"
        ))
    await asyncio.sleep(3)

    # OTP 画面チェック
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, "document.querySelector('input[name=\"b3\"]') !== null", 1)
        if not r["result"]["result"].get("value"):
            print("✓ ログイン完了（OTP不要）")
            return

        print("→ SMS送信...")
        await js_click(ws, "document.querySelector('input[name=\"b3\"]').click()")
    await asyncio.sleep(2)

    otp = input("OTPを入力してください（6桁）: ").strip()
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        await js_click(ws, (
            "document.querySelector('[id*=fancybox-close], .fancybox-close')?.click();"
            f"document.querySelector('input[name=\"tx01\"]').value='{otp}';"
            "document.querySelector('input[name=\"b2\"]').click();"
        ))
    await asyncio.sleep(3)
    print("✓ ログイン完了")
