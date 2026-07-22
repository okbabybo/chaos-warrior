#!/usr/bin/env python3
# 🥷 Paperclip AI · 提现审核脚本 (人工操作)
# 用法:
#   python3 paperclip_withdraw.py list          # 看所有pending提现
#   python3 paperclip_withdraw.py approve <id>  # 批准
#   python3 paperclip_withdraw.py reject <id>   # 拒绝
#   python3 paperclip_withdraw.py execute <id>  # 实际BSC转账
#
# 注意: execute 需要BSC上有BNB做gas,操作员需自行处理

import os
import sys
import json
import requests
from datetime import datetime

DATA_FILE = "/root/.openclaw/workspace/paperclip_users.json"
WITHDRAW_QUEUE = "/root/.openclaw/workspace/withdraw_queue.json"
TELEGRAM_TOKEN = os.environ.get(
    "PAPERCLIP_BOT_TOKEN",
    "8734542487:AAEtrTM24xCdjyB2MYj8DNp0R4xuLMCOJEc"
)
COMPANY_BSC_KEY = os.environ.get("COMPANY_BSC_PRIVATE_KEY", "")  # 公司钱包私钥
USDT_BEP20 = "0x55d398326f99059fF775485246999027B3197955"
BSC_RPCS = ["https://bsc-dataseed.binance.org"]


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path) as f: return json.load(f)
        except: return default
    return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def notify_user(chat_id, msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
            timeout=10
        )
        return True
    except:
        return False


def cmd_list():
    """列出所有提现请求"""
    queue = load_json(WITHDRAW_QUEUE, [])
    if not queue:
        print("📋 无提现请求")
        return

    print(f"📋 共 {len(queue)} 条提现请求:\n")
    for i, w in enumerate(queue):
        print(f"[{i}] {w['id']}")
        print(f"    用户: {w.get('username', '?')} ({w.get('chat_id', '?')})")
        print(f"    金额: ${w['amount']}")
        print(f"    地址: {w['address']}")
        print(f"    状态: {w['status']}")
        print(f"    申请: {w.get('requested_at', '?')}")
        print()


def cmd_approve(wid):
    """批准提现"""
    queue = load_json(WITHDRAW_QUEUE, [])
    for w in queue:
        if w["id"] == wid:
            w["status"] = "approved"
            w["approved_at"] = datetime.now().isoformat()
            save_json(WITHDRAW_QUEUE, queue)
            print(f"✅ 已批准 {wid}")
            # 通知用户
            notify_user(w.get("chat_id"), f"✅ 提现请求已批准\n金额: ${w['amount']}\n即将转账到 {w['address']}")
            return
    print(f"❌ 找不到 {wid}")


def cmd_reject(wid, reason="操作员拒绝"):
    """拒绝提现"""
    queue = load_json(WITHDRAW_QUEUE, [])
    for w in queue:
        if w["id"] == wid:
            w["status"] = "rejected"
            w["rejected_at"] = datetime.now().isoformat()
            w["reason"] = reason
            save_json(WITHDRAW_QUEUE, queue)
            print(f"✅ 已拒绝 {wid}")
            notify_user(w.get("chat_id"), f"❌ 提现被拒绝\n原因: {reason}")
            return
    print(f"❌ 找不到 {wid}")


def cmd_execute(wid):
    """实际执行BSC转账"""
    if not COMPANY_BSC_KEY:
        print("❌ 需要设置 COMPANY_BSC_PRIVATE_KEY 环境变量")
        print("   export COMPANY_BSC_PRIVATE_KEY=0x...")
        return

    queue = load_json(WITHDRAW_QUEUE, [])
    for w in queue:
        if w["id"] != wid:
            continue
        if w["status"] != "approved":
            print(f"❌ 状态不是approved: {w['status']}")
            return

        print(f"🚀 执行转账 ${w['amount']} USDT → {w['address']}")
        print("⚠️ 请用 web3.py 或手动转账,然后更新状态为 completed")
        # 实际操作由人完成(或调用web3脚本)
        w["status"] = "executing"
        w["executing_at"] = datetime.now().isoformat()
        save_json(WITHDRAW_QUEUE, queue)


def main():
    if len(sys.argv) < 2:
        print("用法:")
        print("  python3 paperclip_withdraw.py list")
        print("  python3 paperclip_withdraw.py approve <id>")
        print("  python3 paperclip_withdraw.py reject <id>")
        print("  python3 paperclip_withdraw.py execute <id>")
        return

    cmd = sys.argv[1]
    if cmd == "list":
        cmd_list()
    elif cmd == "approve" and len(sys.argv) > 2:
        cmd_approve(sys.argv[2])
    elif cmd == "reject" and len(sys.argv) > 2:
        reason = sys.argv[3] if len(sys.argv) > 3 else "操作员拒绝"
        cmd_reject(sys.argv[2], reason)
    elif cmd == "execute" and len(sys.argv) > 2:
        cmd_execute(sys.argv[2])
    else:
        print(f"❌ 未知命令: {cmd}")


if __name__ == "__main__":
    main()