import os

# .envを手動パース
env_vars = {}
with open("/Users/naoki.shimode/Projects/tiamat/.env") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            env_vars[k.strip()] = v.strip()

EX_ID   = env_vars["EX_ID"]
EX_PASS = env_vars["EX_PASS"]

browser.input(2, EX_ID)    # 会員ID
browser.input(3, EX_PASS)  # パスワード
browser.keys("Enter")       # ログイン送信
browser.wait(3)
