#!/usr/bin/env python3
# 🥷 Paperclip AI · PnL每日结算引擎
# 逻辑: 读取bot20x/bot-king的真实盈亏,按用户份额分账
# 跑法: crontab每天 23:55 跑一次,生成每日PnL快照

import os
import json
import time
import requests
from datetime import datetime, timezone, timedelta

# ============== 配置 ==============
DATA_FILE = "/root/.openclaw/workspace/paperclip_users.json"
PNL_HISTORY_FILE = "/root/.openclaw/workspace/paperclip_pnl_history.json"
TELEGRAM_TOKEN = os.environ.get(
    "PAPERCLIP_BOT_TOKEN",
    "8734542487:AAEtrTM24xCdjyB2MYj8DNp0R4xuLMCOJEc"
)

# 跑bot的账户（现在是你的币安账户+你自己的钱）
# AI总体盈亏由 bot20x 和 bot-king 实际收益决定
TRADING_BOTS = ["bot20x", "bot-king"]


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path) as f: return json.load(f)
        except: return default
    return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_bot20x_pnl():
    """从 bot20x 状态文件读取今日PnL"""
    # bot20x 的PnL逻辑: st_btc.json + st_eth.json 含 realized_profit
    total_pnl = 0
    initial_total = 0
    for st_file in ["st_btc.json", "st_eth.json"]:
        path = f"/root/.openclaw/workspace/{st_file}"
        if not os.path.exists(path):
            continue
        try:
            with open(path) as f:
                st = json.load(f)
            # st里可能有 realized_profit / unrealized_pnl
            realized = st.get("realized_profit", 0) or 0
            unrealized = st.get("unrealized_pnl", 0) or 0
            total_pnl += float(realized) + float(unrealized)
        except:
            continue
    return total_pnl


def get_botking_pnl():
    """从 bot-king 状态读取今日PnL"""
    path = "/root/.openclaw/workspace/bot_king_state.json"
    if not os.path.exists(path):
        return 0
    try:
        with open(path) as f:
            st = json.load(f)
        return float(st.get("realized_profit", 0) or 0) + float(st.get("unrealized_pnl", 0) or 0)
    except:
        return 0


def compute_ai_daily_pnl():
    """计算AI今日总体PnL (USDT)"""
    bot20x = get_bot20x_pnl()
    botking = get_botking_pnl()
    return bot20x + botking


def allocate_pnl_to_users():
    """按用户份额分配PnL"""
    users = load_json(DATA_FILE, {})
    history = load_json(PNL_HISTORY_FILE, {"daily": []})

    ai_daily_pnl = compute_ai_daily_pnl()
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    yesterday = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=1)).strftime("%Y-%m-%d")

    # 算AI总用户份额 (用deposited总额)
    total_deposited = sum(
        u.get("deposited", 0)
        for u in users.values()
        if isinstance(u, dict) and u.get("deposited", 0) > 0
    )

    if total_deposited == 0:
        print("⚠️ 无用户充值,跳过结算")
        return

    # 按比例分配
    pnl_pct = ai_daily_pnl / total_deposited if total_deposited else 0

    daily_snapshot = {
        "date": today,
        "ai_daily_pnl_usdt": round(ai_daily_pnl, 4),
        "ai_daily_pnl_pct": round(pnl_pct * 100, 4),
        "total_deposited": round(total_deposited, 4),
        "user_pnl": {}
    }

    for uid, user in users.items():
        if not isinstance(user, dict):
            continue
        deposited = user.get("deposited", 0)
        if deposited <= 0:
            continue

        user_pnl_amount = deposited * pnl_pct

        # 累计到用户账户
        user.setdefault("balance", deposited)  # 初始余额=充的钱
        user["balance"] = round(user["balance"] + user_pnl_amount, 6)
        user["total_pnl"] = round(user.get("total_pnl", 0) + user_pnl_amount, 6)
        user["last_pnl_date"] = today
        user["last_pnl_amount"] = round(user_pnl_amount, 6)

        daily_snapshot["user_pnl"][uid] = {
            "username": user.get("username", "?"),
            "deposited": deposited,
            "pnl_amount": round(user_pnl_amount, 6),
            "balance": user["balance"]
        }

    # 保存历史
    history["daily"].append(daily_snapshot)
    history["daily"] = history["daily"][-90:]  # 保留90天
    save_json(PNL_HISTORY_FILE, history)
    save_json(DATA_FILE, users)

    print(f"✅ {today} PnL结算完成")
    print(f"   AI总体PnL: ${ai_daily_pnl:.4f} ({pnl_pct*100:.4f}%)")
    print(f"   用户总份额: ${total_deposited:.4f}")
    print(f"   分配给 {len(daily_snapshot['user_pnl'])} 个用户")

    return daily_snapshot


def notify_users_pnl(snapshot):
    """Telegram 推送每日PnL给用户"""
    if not snapshot:
        return

    for uid, info in snapshot.get("user_pnl", {}).items():
        # 用户的chat_id - 通过钱包映射或users.json
        users = load_json(DATA_FILE, {})
        user = users.get(uid, {})
        chat_id = user.get("chat_id")

        # 如果是wallet地址,查wallet_map
        if not chat_id and uid.startswith("0x"):
            wallet_map = load_json("/root/.openclaw/workspace/wallet_map.json", {})
            chat_id = wallet_map.get(uid)

        if not chat_id:
            continue

        pnl = info["pnl_amount"]
        balance = info["balance"]
        pnl_emoji = "📈" if pnl >= 0 else "📉"

        msg = (
            f"📊 **每日PnL报告** ({snapshot['date']})\n\n"
            f"{pnl_emoji} 当日盈亏：**${pnl:+.4f}**\n"
            f"💰 当前余额：**${balance:.4f}**\n\n"
            f"🤖 AI总体盈亏率：{snapshot['ai_daily_pnl_pct']:+.4f}%\n"
            f"📈 你的份额：${info['deposited']:.2f}\n\n"
            f"提现：发 /cs 联系客服"
        )

        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
                timeout=10
            )
        except Exception as e:
            print(f"通知 {uid} 失败: {e}")


def main():
    print(f"🥷 PnL结算启动 @ {datetime.now()}")
    snapshot = allocate_pnl_to_users()
    if snapshot:
        notify_users_pnl(snapshot)
    print(f"✅ 全部完成")


if __name__ == "__main__":
    main()