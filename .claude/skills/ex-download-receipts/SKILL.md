---
name: ex-download-receipts
description: >
  EX予約（東海道新幹線）の領収書をダウンロードして、PDFの内容（日付・金額・宛名）を1件ずつ検証するスキル。
  ユーザーが「EX領収書」「新幹線領収書」「EXダウンロード」「領収書を落とす」などと言ったとき、
  または /ex-download-receipts を呼び出したときに使用する。
  月数指定（--months N）やインデックス指定（5 6 7）にも対応。
---

# EX予約 領収書ダウンロード＆検証

EX予約サイトから領収書PDFをダウンロードし、内容（日付・金額・宛名）が正しいか1件ずつ確認する。

## 引数の解釈

| 入力例 | 解釈 |
|--------|------|
| `/ex-download-receipts` | 直近2ヶ月、未ダウンロード分を処理 |
| `/ex-download-receipts --months 4` | 直近4ヶ月 |
| `/ex-download-receipts 5 6 7` | インデックス 5,6,7 のみ |
| `/ex-download-receipts --months 3 0 1` | 直近3ヶ月の一覧から 0,1 をダウンロード |

## 共通変数

スキル全体で使う変数をここで定義する。スクリプトのパスはこのファイルからの相対パス。

```
SCRIPT=.claude/skills/ex-download-receipts/scripts/download.py
ROOT=<プロジェクトのワーキングディレクトリ（pwd）>
```

## Step 0: ブラウザセッション起動

スクリプトは browser-use 経由の Chrome セッションに CDP で接続する。
まず既存セッションの有無を確認する：

```bash
browser-use --session ex status 2>&1
```

セッションが存在しなければ、ユーザーに **headless（バックグラウンド）か headed（画面表示あり）** か尋ねる。

- **headless**（デフォルト推奨）: 画面を開かずにバックグラウンドで動作する
- **headed**: 実際にブラウザウィンドウが表示される。デバッグや動作確認に便利

```bash
# headless の場合
browser-use --profile "Default" --session ex open "https://shinkansen1.jr-central.co.jp/RSV_P/index.htm"

# headed の場合
browser-use --profile "Default" --session ex --headed open "https://shinkansen1.jr-central.co.jp/RSV_P/index.htm"
```

起動後、5秒ほど待ってから次のステップへ進む。

## Step 1: 一覧取得

```bash
python $SCRIPT --project-root $ROOT [--months N]
```

出力された一覧を表示してユーザーに確認する。
インデックスが引数で指定されていない場合、「ダウンロードするインデックスを指定してください」と促す。

### OTP が要求された場合

スクリプトが `OTP_REQUIRED` を出力した場合、SMS認証が必要。
ユーザーに「SMSに届いたOTPコード（6桁）を教えてください」と尋ね、`--otp` 引数付きで再実行する：

```bash
python $SCRIPT --project-root $ROOT [--months N] --otp <CODE>
```

OTP入力後は一覧取得の出力に戻るので、通常フローに合流する。

## Step 2: 一括ダウンロード

対象インデックスをすべてまとめて1回で実行する。1件ずつ呼び出すとログインチェックや一覧取得が毎回走って無駄が多いので、必ずまとめて渡す。

```bash
python $SCRIPT --project-root $ROOT [--months N] <idx1> <idx2> ...
```

stdoutから `SAVED:` で始まる行をすべて収集し、各行のJSONをパースする：

```
SAVED: {"path": "/abs/path/to/receipt_YYYYMMDD.pdf", "date": "2026年2月13日", "amount": "14,230", "atena": "アクセンチュア株式会社"}
```

## Step 3: PDF検証（1件ずつ）

ダウンロードされた各PDFに対して：

### 3a. PDF読み取り

Read ツールで `path` のPDFを読む。

### 3b. 検証

以下の3点を確認する：

| 検証項目 | 合格条件 | 注意 |
|----------|----------|------|
| 日付 | PDFに `date` と同じ日付が記載されている | 「乗車日」「払戻日」「発行日」など表記は問わない |
| 金額 | PDFの金額合計が `amount` と一致する | カンマありなし・¥記号は無視して数値比較 |
| 宛名 | PDFに `atena` の文字列が含まれている | 部分一致でOK |

### 3c. 結果報告

```
[0] 2026年2月13日  ¥14,230  ✓ PASS
[1] 2026年3月25日  ¥8,910   ✗ FAIL (宛名が見つかりません: PDFには「株式会社〇〇」と記載)
```

## Step 4: サマリー

全件処理後、表形式でまとめて報告する：

```
## 結果サマリー

| # | 日付 | 金額 | 結果 | 備考 |
|---|------|------|------|------|
| 0 | 2026年2月13日 | ¥14,230 | ✓ PASS | |
| 1 | 2026年3月25日 | ¥8,910  | ✗ FAIL | 宛名不一致 |

合計: 2件中 1件 PASS / 1件 FAIL
```

FAILがある場合は原因をまとめてユーザーに伝える。

## 注意事項

- **夜間（23:30〜5:30）は領収書発行機能が停止する。** この時間帯に実行するとエラーになるので、ユーザーに伝えて中断する。
- `receipts/` 内の既存PDFファイル名と重複する場合は上書きされる。
