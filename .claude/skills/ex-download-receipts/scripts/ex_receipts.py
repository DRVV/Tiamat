"""
EX予約 領収書一覧取得・PDF ダウンロード
"""

import re, json, base64, asyncio
from datetime import date
from pathlib import Path
import requests
import websockets

from ex_cdp import get_shinkansen_tabs, close_extra_tabs, cdp, js, js_click
from ex_session import SessionExpired, go_to_menu


def get_out_dir(project_root):
    return Path(project_root) / "receipts"


def from_yyyymm(months_back):
    """今日から months_back ヶ月前の YYYYMM 文字列を返す"""
    today = date.today()
    year  = today.year
    month = today.month - months_back
    while month <= 0:
        month += 12
        year  -= 1
    return f"{year}{month:02d}"


def date_to_filename(date_str):
    """'2026年3月25日' → 'receipt_20260325.pdf'"""
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", date_str)
    if m:
        y, mo, d = m.groups()
        return f"receipt_{y}{int(mo):02d}{int(d):02d}.pdf"
    return "receipt_unknown.pdf"


async def fetch_receipt_list(port, months_back=2):
    """領収書一覧ページへ遷移してデータを取得。

    Returns:
        list of dict: {no, date, amount, kind, relIdx}
        relIdx はページ上の but-a-N-1 の N（払戻等の非表示エントリを含む連番）
    """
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
                const target = '{target_ym}';
                const opts = Array.from(sel.options).map(o => o.value).filter(v => v <= target);
                const chosen = opts.length ? opts[0] : sel.options[sel.options.length - 1].value;
                sel.value = chosen;
                sel.dispatchEvent(new Event('change', {{bubbles: true}}));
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


async def download_receipt(port, rel_index, atena, ride_date, out_dir):
    """指定した領収書を PDF として out_dir に保存する。

    Args:
        port: CDP ポート番号
        rel_index: ページ上の but-a-N-1 の N（fetch_receipt_list の relIdx）
        atena: 宛名文字列
        ride_date: 乗車日文字列（ファイル名生成に使用）
        out_dir: PDF 保存先ディレクトリ

    Returns:
        Path: 保存した PDF のパス
    """
    out_dir = Path(out_dir)
    tab = get_shinkansen_tabs(port)[0]
    main_id = tab["id"]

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
        print(" 検出")
        await asyncio.sleep(2)
    else:
        print(" タイムアウト（現タブを使用）")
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
    out_path = out_dir / filename
    pdf_bytes = base64.b64decode(msg["result"]["data"])
    with open(out_path, "wb") as f:
        f.write(pdf_bytes)
    print(f"  ✓ saved: {out_path} ({len(pdf_bytes):,} bytes)")

    # 次のダウンロードに備えてクリーンアップ
    close_extra_tabs(port, main_id)
    async with websockets.connect(f"ws://localhost:{port}/devtools/page/{main_id}") as ws:
        await js_click(ws, "history.back()")
    await asyncio.sleep(2)

    return out_path
