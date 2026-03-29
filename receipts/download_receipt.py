#!/usr/bin/env python3
"""
EX予約 領収書ダウンロードスクリプト

使い方:
  python receipts/download_receipt.py [--months N] [index ...]

  --months N : 何ヶ月前まで遡るか（デフォルト: 2）
  index      : ダウンロードするインデックス（複数可）
               省略すると一覧表示のみ

例:
  python receipts/download_receipt.py            # 直近2ヶ月の一覧を表示
  python receipts/download_receipt.py --months 6 # 直近6ヶ月の一覧を表示
  python receipts/download_receipt.py 5 6 7      # index 5,6,7 をダウンロード
  python receipts/download_receipt.py --months 6 5 6 7

事前準備:
  browser-use --profile "Default" --session ex open https://shinkansen1.jr-central.co.jp/RSV_P/index.htm
"""

import sys, re, json, base64, asyncio, subprocess
from datetime import date, timedelta
from pathlib import Path
import websockets
import requests

# ── 定数 ──────────────────────────────────────────────────────────────────────

EX_LOGIN_URL = "https://shinkansen1.jr-central.co.jp/RSV_P/index.htm"
ENV_PATH     = Path(__file__).parent.parent / ".env"
OUT_DIR      = Path(__file__).parent

# ── 設定 ──────────────────────────────────────────────────────────────────────

def load_env():
    env = {}
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env

# ── CDP ヘルパー ───────────────────────────────────────────────────────────────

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

# ── ページ正規化：どこにいてもメインメニューへ戻る ────────────────────────────

class SessionExpired(Exception):
    pass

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
            # ポーリング中にログインページへ遷移した場合も検出
            r = await js(ws, "!!document.querySelector('#pw-2')", 2)
            if r["result"]["result"].get("value"):
                raise SessionExpired("セッションが切れています。再ログインが必要です。")

    raise SessionExpired("メニューへの遷移がタイムアウトしました。")

# ── ログイン ───────────────────────────────────────────────────────────────────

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
            # ログインページでなければ遷移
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

# ── 領収書一覧の取得 ───────────────────────────────────────────────────────────

def from_yyyymm(months_back):
    """今日から months_back ヶ月前の YYYYMM 文字列を返す"""
    today = date.today()
    year  = today.year
    month = today.month - months_back
    while month <= 0:
        month += 12
        year  -= 1
    return f"{year}{month:02d}"

async def fetch_receipt_list(port, months_back=2):
    """領収書一覧ページへ遷移してデータを取得。[{no, date, amount}] を返す"""
    await go_to_menu(port)

    # 領収書一覧リンクをクリック
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, "document.querySelector('a[name=\"b-10\"]') !== null", 1)
        if not r["result"]["result"].get("value"):
            raise RuntimeError("領収書一覧リンクが見つかりません。ログイン状態を確認してください。")
        await js_click(ws, "document.querySelector('a[name=\"b-10\"]').click()")
    await asyncio.sleep(3)

    # From 日付を months_back ヶ月前に設定して再検索
    target_ym = from_yyyymm(months_back)
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, f"""
            (() => {{
                const sel = document.querySelector('select[name="sel-1"]');
                if (!sel) return 'no sel-1';
                // 選択肢の中で target_ym 以前の最新のものを選ぶ（target_ym に最も近い）
                const target = '{target_ym}';
                const opts = Array.from(sel.options).map(o => o.value).filter(v => v <= target);
                const chosen = opts.length ? opts[0] : sel.options[sel.options.length - 1].value;
                sel.value = chosen;
                sel.dispatchEvent(new Event('change', {{bubbles: true}}));
                // From 日を 1 日に設定
                const selDay = document.querySelector('select[name="sel-2"]');
                if (selDay) {{
                    const minDay = Array.from(selDay.options).map(o => o.value).sort((a,b)=>a-b)[0];
                    selDay.value = minDay;
                    selDay.dispatchEvent(new Event('change', {{bubbles: true}}));
                }}
                const btn = document.querySelector('button[type="submit"]');
                if (btn) btn.click();
                return chosen;
            }})()
        """, 1)
        chosen = r["result"]["result"].get("value", "?")
        print(f"   照会範囲: {chosen[:4]}年{int(chosen[4:]):d}月〜")
    await asyncio.sleep(3)

    # article > h3 + table 構造をパース
    tab = get_shinkansen_tabs(port)[0]
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{tab['id']}") as ws:
        r = await js(ws, r"""
            (() => {
                const results = [];
                document.querySelectorAll('article').forEach(article => {
                    const h3 = article.querySelector('h3.f22_h3_rcpt_num');
                    if (!h3) return;
                    const no = h3.textContent.replace(/\s+/g, ' ').match(/お預かり番号[：: ]+(\d+)/);
                    if (!no) return;
                    // ページ上の実際のボタン rel 属性からインデックスを取得
                    const btn = article.querySelector('[rel^="but-a-"]');
                    const relAttr = btn ? btn.getAttribute('rel') : null;
                    const relIdx = relAttr ? relAttr.match(/but-a-(\d+)-/)?.[1] : null;
                    let date = null, amount = null, kind = null;
                    article.querySelectorAll('table').forEach(t => {
                        const text = t.textContent.replace(/\s+/g, ' ');
                        const d = text.match(/乗車日[：: ]+(\d{4}年\d{1,2}月\d{1,2}日)/);
                        const r = text.match(/払戻日[：: ]+(\d{4}年\d{1,2}月\d{1,2}日)/);
                        const a = text.match(/金額 ￥([\d,]+)/);
                        const k = text.match(/内容[：: ]+(\S+)/);
                        if (d) { date = d[1]; kind = '購入'; }
                        if (r && !date) { date = r[1]; kind = '払戻'; }
                        if (a) amount = a[1];
                        if (k && !kind) kind = k[1];
                    });
                    if (date && amount) {
                        results.push({ no: no[1], date, amount, kind: kind||'?', relIdx });
                    }
                });
                return JSON.stringify(results);
            })()
        """, 1)

    raw = r["result"]["result"].get("value", "[]")
    return json.loads(raw)

# ── 領収書ダウンロード ─────────────────────────────────────────────────────────

def date_to_filename(date_str):
    """'2026年3月25日' → 'receipt_20260325.pdf'"""
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", date_str)
    if m:
        y, mo, d = m.groups()
        return f"receipt_{y}{int(mo):02d}{int(d):02d}.pdf"
    return "receipt_unknown.pdf"

async def download_receipt(port, rel_index, atena, ride_date):
    tab = get_shinkansen_tabs(port)[0]
    main_id = tab["id"]

    # 対象の領収書ビューを開く（ページ上の実際の rel インデックスを使用）
    print(f"  領収書ビューを開く...")
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{main_id}") as ws:
        await js_click(ws, f"document.querySelector('[rel=\"but-a-{rel_index}-1\"]').click()")
    await asyncio.sleep(3)

    # 余分なタブを閉じて before を記録（新ウィンドウ検出の基準）
    close_extra_tabs(port, main_id)
    before = {t["id"] for t in requests.get(f"http://localhost:{port}/json").json()}

    # 宛名入力 + 印刷クリック（fire-and-forget）
    tab = get_shinkansen_tabs(port)[0]
    main_id = tab["id"]
    print(f"  宛名入力 + 印刷クリック...")
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{main_id}") as ws:
        await js_click(ws, (
            f"document.querySelector('input[name=\"i1\"]').value='{atena}';"
            f"document.querySelector('input[name=\"i2\"]').value='';"
            f"document.querySelector('input[name=\"b1\"]').click();"
        ))

    # 新しい shinkansen タブが開くのを待つ（最大15秒）
    print("  印刷ウィンドウ待ち...", end="", flush=True)
    pdf_tab = None
    for _ in range(30):
        await asyncio.sleep(0.5)
        try:
            tabs = requests.get(f"http://localhost:{port}/json").json()
        except Exception:
            continue
        candidates = [t for t in tabs
                      if t["id"] not in before
                      and t.get("type") == "page"
                      and "shinkansen" in t.get("url", "")]
        if candidates:
            pdf_tab = candidates[0]
            break

    if pdf_tab:
        print(f" 検出")
        await asyncio.sleep(2)
    else:
        # タイムアウト：印刷ウィンドウが既に開いていたか、現タブに内容がある
        print(f" タイムアウト（現タブを使用）")
        pdf_tab = get_shinkansen_tabs(port)[0]
        await asyncio.sleep(1)

    # PDF 生成前にログインページでないか確認
    async with websockets.connect(pdf_tab["webSocketDebuggerUrl"]) as ws:
        r = await js(ws, "!!document.querySelector('#pw-2')", 99)
        if r["result"]["result"].get("value"):
            raise SessionExpired("印刷中にセッションが切れました。")

    # PDF 生成
    print("  PDF生成...")
    async with websockets.connect(pdf_tab["webSocketDebuggerUrl"]) as ws:
        msg = await cdp(ws, "Page.printToPDF", {
            "printBackground": True,
            "paperWidth": 8.27,
            "paperHeight": 11.69,
        }, 1)

    if "error" in msg:
        raise RuntimeError(f"PDF生成失敗: {msg['error']}")

    filename = date_to_filename(ride_date)
    out_path = OUT_DIR / filename
    pdf_bytes = base64.b64decode(msg["result"]["data"])
    with open(out_path, "wb") as f:
        f.write(pdf_bytes)
    print(f"  ✓ saved: {out_path} ({len(pdf_bytes):,} bytes)")

    # 余分なウィンドウを閉じる
    close_extra_tabs(port, main_id)
    return out_path

# ── メイン ────────────────────────────────────────────────────────────────────

def parse_args():
    """--months N と 残りのインデックス整数を解析"""
    args = sys.argv[1:]
    months_back = 2
    indices = []
    i = 0
    while i < len(args):
        if args[i] == "--months" and i + 1 < len(args):
            months_back = int(args[i + 1])
            i += 2
        else:
            indices.append(int(args[i]))
            i += 1
    return months_back, indices

async def main():
    env = load_env()
    months_back, dl_indices = parse_args()

    port = find_cdp_port()
    print(f"CDP port: {port}")

    await ensure_logged_in(port, env["EX_ID"], env["EX_PASS"])

    print(f"→ 領収書一覧を取得中（直近 {months_back} ヶ月）...")
    receipts = await fetch_receipt_list(port, months_back)

    if not receipts:
        print("ERROR: 領収書が見つかりません（ページ構造が変わった可能性があります）")
        return

    print(f"\n  {'':3} {'日付':^16} {'金額':>10}  {'番号':<6}  {'種別'}  ファイル")
    print("─" * 66)
    for i, r in enumerate(receipts):
        fname = date_to_filename(r["date"])
        exists = "✓" if (OUT_DIR / fname).exists() else " "
        marker = " ◀" if i in dl_indices else ""
        print(f"  [{i}] {r['date']:<16} ¥{r['amount']:<10} {r['no']:<6}  {r.get('kind','?'):<4}  [{exists}]{marker}")

    if not dl_indices:
        print("\n（ダウンロードするには index を引数で指定してください）")
        return

    print(f"\n宛名: {env['EX_ATENA']}")
    for idx in dl_indices:
        if idx >= len(receipts):
            print(f"  [{idx}] ERROR: 範囲外")
            continue
        target = receipts[idx]
        rel_idx = target.get("relIdx") or str(idx)
        print(f"\n→ [{idx}] {target['date']}  ¥{target['amount']}  {target.get('kind','?')} をダウンロード")
        # 毎回一覧ページへ戻ってから個別ダウンロード
        # セッション切れの場合は再ログインして1回リトライ
        for attempt in range(2):
            try:
                await ensure_logged_in(port, env["EX_ID"], env["EX_PASS"])
                await fetch_receipt_list(port, months_back)
                await download_receipt(port, rel_idx, env["EX_ATENA"], target["date"])
                break
            except SessionExpired as e:
                if attempt == 0:
                    print(f"  ⚠ {e} 再ログイン中...")
                    await ensure_logged_in(port, env["EX_ID"], env["EX_PASS"])
                else:
                    print(f"  ✗ [{idx}] 再試行後も失敗: {e}")
                    break

if __name__ == "__main__":
    asyncio.run(main())
