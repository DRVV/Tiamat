#!/usr/bin/env python3
"""
EX予約 領収書ダウンロード CLI

使い方:
  python download.py --project-root /path/to/project [--months N] [--otp CODE] [index ...]

  --project-root : プロジェクトルート（.env と receipts/ の親ディレクトリ）
  --months N     : 何ヶ月前まで遡るか（デフォルト: 2）
  --otp CODE     : OTPコード（SMS認証が必要な場合に渡す）
  index          : ダウンロードするインデックス（複数可、省略で一覧のみ）
"""

import sys
import json
import asyncio

from ex_cdp import find_cdp_port
from ex_session import load_env, ensure_logged_in, SessionExpired
from ex_receipts import fetch_receipt_list, download_receipt, date_to_filename, get_out_dir


def parse_args():
    args = sys.argv[1:]
    months_back = 2
    indices = []
    project_root = None
    otp = None
    i = 0
    while i < len(args):
        if args[i] == "--months" and i + 1 < len(args):
            months_back = int(args[i + 1])
            i += 2
        elif args[i] == "--project-root" and i + 1 < len(args):
            project_root = args[i + 1]
            i += 2
        elif args[i] == "--otp" and i + 1 < len(args):
            otp = args[i + 1]
            i += 2
        else:
            indices.append(int(args[i]))
            i += 1
    if not project_root:
        print("ERROR: --project-root is required")
        sys.exit(1)
    return project_root, months_back, otp, indices


async def main():
    project_root, months_back, otp, dl_indices = parse_args()

    env = load_env(project_root)
    out_dir = get_out_dir(project_root)

    port = find_cdp_port()
    print(f"CDP port: {port}")

    await ensure_logged_in(port, env["EX_ID"], env["EX_PASS"], otp=otp)

    print(f"→ 領収書一覧を取得中（直近 {months_back} ヶ月）...")
    receipts = await fetch_receipt_list(port, months_back)

    if not receipts:
        print("ERROR: 領収書が見つかりません（ページ構造が変わった可能性があります）")
        return

    print(f"\n  {'':3} {'日付':^16} {'金額':>10}  {'番号':<6}  {'種別'}  ファイル")
    print("─" * 66)
    for i, r in enumerate(receipts):
        fname = date_to_filename(r["date"])
        exists = "✓" if (out_dir / fname).exists() else " "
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
                out_path = await download_receipt(port, rel_idx, env["EX_ATENA"], target["date"], out_dir)
                print("SAVED: " + json.dumps({
                    "path": str(out_path.resolve()),
                    "date": target["date"],
                    "amount": target["amount"],
                    "atena": env["EX_ATENA"],
                }, ensure_ascii=False))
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
