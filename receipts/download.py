#!/usr/bin/env python3
"""
EX予約 領収書ダウンロード CLI

使い方:
  python receipts/download.py [--months N] [index ...]

  --months N : 何ヶ月前まで遡るか（デフォルト: 2）
  index      : ダウンロードするインデックス（複数可）
               省略すると一覧表示のみ

例:
  python receipts/download.py            # 直近2ヶ月の一覧を表示
  python receipts/download.py --months 6 # 直近6ヶ月の一覧を表示
  python receipts/download.py 5 6 7      # index 5,6,7 をダウンロード
  python receipts/download.py --months 6 5 6 7

事前準備:
  browser-use --profile "Default" --session ex open https://shinkansen1.jr-central.co.jp/RSV_P/index.htm
"""

import sys
import asyncio

from ex_cdp import find_cdp_port
from ex_session import load_env, ensure_logged_in, SessionExpired
from ex_receipts import fetch_receipt_list, download_receipt, date_to_filename, OUT_DIR


def parse_args():
    """--months N と残りのインデックス整数を解析"""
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
