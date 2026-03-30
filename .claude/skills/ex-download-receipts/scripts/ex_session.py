"""
EX予約 ログイン・セッション管理
"""

import asyncio
from pathlib import Path
import websockets

from ex_cdp import EX_LOGIN_URL, get_shinkansen_tabs, js, js_click


class SessionExpired(Exception):
    pass


def load_env(project_root):
    """project_root/.env から環境変数を読み込む"""
    env_path = Path(project_root) / ".env"
    env = {}
    with open(env_path) as f:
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


async def ensure_logged_in(port, ex_id, ex_pass, otp=None):
    """未ログインならログイン。OTPが必要な場合はシグナルを出力して終了。

    --otp が渡されていれば OTP を入力して認証を完了する。
    OTP が必要だが渡されていなければ SMS を送信し、
    stdout に OTP_REQUIRED を出力して呼び出し元に制御を返す。
    """
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, "document.querySelector('a[name=\"b-10\"]') !== null", 1)
        if r["result"]["result"].get("value"):
            print("✓ ログイン済み")
            return

    # OTP入力待ち状態で --otp が渡された場合
    if otp:
        tab = get_shinkansen_tabs(port)[0]
        async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
            r = await js(ws, "document.querySelector('input[name=\"tx01\"]') !== null", 1)
            if r["result"]["result"].get("value"):
                print("→ OTP入力中...")
                await js_click(ws, (
                    "document.querySelector('[id*=fancybox-close], .fancybox-close')?.click();"
                    f"document.querySelector('input[name=\"tx01\"]').value='{otp}';"
                    "document.querySelector('input[name=\"b2\"]').click();"
                ))
                await asyncio.sleep(3)
                print("✓ ログイン完了")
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

    # OTPが引数で渡されていなければシグナルを出して終了
    print("OTP_REQUIRED")
    raise SystemExit(0)
