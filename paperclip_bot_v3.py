#!/usr/bin/env python3
# 🥷 混沌武士 Paperclip AI · Telegram Bot (闭环版 v3)
# 完整命令: /start /wallet /pnl /withdraw /cs /help

import os
import json
import re
import time
import requests
from datetime import datetime
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes
)

# ============== 配置 ==============
BOT_TOKEN = os.environ.get(
    "PAPERCLIP_BOT_TOKEN",
    "8734542487:AAEtrTM24xCdjyB2MYj8DNp0R4xuLMCOJEc"
)
DEPOSIT_ADDR = "0x352f5Cb1CA167500D27741676ab9efA4B07D3D30"

DATA_FILE = "/root/.openclaw/workspace/paperclip_users.json"
WALLET_MAP_FILE = "/root/.openclaw/workspace/wallet_map.json"
WITHDRAW_QUEUE = "/root/.openclaw/workspace/withdraw_queue.json"

ADMIN_CHAT_ID = 7204010604  # 老板（你）

# ============== 数据 ==============
def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path) as f: return json.load(f)
        except: return default
    return default

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_user(uid):
    users = load_json(DATA_FILE, {})
    return users.get(uid), users

# ============== 6 个命令 ==============
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """启动 + 显示完整路径"""
    user = update.effective_user
    users = load_json(DATA_FILE, {})
    uid = str(user.id)
    
    if uid not in users:
        users[uid] = {
            "username": user.username or user.first_name,
            "chat_id": user.id,
            "tier": None,
            "deposited": 0,
            "balance": 0,
            "total_pnl": 0,
            "activated_at": None,
            "created_at": datetime.now().isoformat()
        }
        save_json(DATA_FILE, users)
    
    await update.message.reply_text(
        f"🥷 你好 {user.first_name}，我是混沌武士\n\n"
        f"**完整路径**：\n\n"
        f"**1️⃣ 绑定地址** `/wallet 0x你的BSC`\n"
        f"**2️⃣ 充值 USDT** 到 `{DEPOSIT_ADDR}` (BSC BEP-20)\n"
        f"**3️⃣ 自动激活** 15秒内通知\n"
        f"**4️⃣ 查PnL** `/pnl`\n"
        f"**5️⃣ 提现** `/withdraw 金额 地址`\n\n"
        f"❓ /help  💬 /cs",
        parse_mode="Markdown"
    )


async def cmd_wallet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """绑定BSC地址"""
    user = update.effective_user
    
    if not ctx.args:
        await update.message.reply_text(
            "📬 **绑定 BSC 地址**\n\n"
            "用法：`/wallet 0xAbC...`\n\n"
            "绑定后，充值时我能主动通知你。",
            parse_mode="Markdown"
        )
        return
    
    wallet = ctx.args[0].strip()
    if not re.match(r'^0x[0-9a-fA-F]{40}$', wallet):
        await update.message.reply_text("❌ 地址格式不对")
        return
    
    wmap = load_json(WALLET_MAP_FILE, {})
    wmap[wallet.lower()] = user.id
    save_json(WALLET_MAP_FILE, wmap)
    
    users = load_json(DATA_FILE, {})
    uid = str(user.id)
    if uid in users:
        users[uid]["wallet"] = wallet
        save_json(DATA_FILE, users)
    
    await update.message.reply_text(
        f"✅ 已绑定 `{wallet}`\n\n"
        f"充值 USDT 到 `{DEPOSIT_ADDR}` 后我会通知你。",
        parse_mode="Markdown"
    )


async def cmd_pnl(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """查PnL"""
    user = update.effective_user
    uid = str(user.id)
    user_data, _ = get_user(uid)
    
    if not user_data:
        await update.message.reply_text("请先 /start")
        return
    
    if user_data.get("deposited", 0) == 0:
        await update.message.reply_text(
            "⚠️ 尚未充值\n\n"
            f"向 `{DEPOSIT_ADDR}` 充值后查询 PnL。",
            parse_mode="Markdown"
        )
        return
    
    deposited = user_data.get("deposited", 0)
    balance = user_data.get("balance", deposited)
    total_pnl = user_data.get("total_pnl", 0)
    pnl_pct = (total_pnl / deposited * 100) if deposited else 0
    last_date = user_data.get("last_pnl_date", "—")
    last_amount = user_data.get("last_pnl_amount", 0)
    
    pnl_emoji = "📈" if total_pnl >= 0 else "📉"
    
    await update.message.reply_text(
        f"📊 **{user.first_name} 的账户**\n\n"
        f"💰 已充：**${deposited:.2f}**\n"
        f"{pnl_emoji} 累计盈亏：**${total_pnl:+.4f}** ({pnl_pct:+.2f}%)\n"
        f"💼 当前余额：**${balance:.4f}**\n\n"
        f"📅 上次结算：{last_date}\n"
        f"   当时盈亏：${last_amount:+.4f}\n\n"
        f"提现：`/withdraw 金额 BSC地址`\n"
        f"客服：`/cs`",
        parse_mode="Markdown"
    )


async def cmd_withdraw(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """提现申请"""
    user = update.effective_user
    uid = str(user.id)
    user_data, _ = get_user(uid)
    
    if not user_data or user_data.get("deposited", 0) == 0:
        await update.message.reply_text("⚠️ 尚未充值，无法提现")
        return
    
    balance = user_data.get("balance", 0)
    tier = user_data.get("tier", "trial")
    
    # 档位门槛
    if tier == "trial":
        await update.message.reply_text(
            "⚠️ **体验档不可提现**\n\n"
            "请升级到主力档 ($99+) 后再提现。",
            parse_mode="Markdown"
        )
        return
    
    if balance < 50:
        await update.message.reply_text(
            f"⚠️ 余额不足\n\n"
            f"当前余额：${balance:.2f}\n"
            f"提现门槛：$50 USDT",
            parse_mode="Markdown"
        )
        return
    
    if len(ctx.args) < 2:
        await update.message.reply_text(
            f"💸 **提现申请**\n\n"
            f"用法：`/withdraw 金额 BSC地址`\n\n"
            f"例如：`/withdraw 50 0xAbC...`\n\n"
            f"你的余额：**${balance:.4f}**\n"
            f"门槛：$50 USDT",
            parse_mode="Markdown"
        )
        return
    
    try:
        amount = float(ctx.args[0])
    except:
        await update.message.reply_text("❌ 金额格式不对")
        return
    
    address = ctx.args[1].strip()
    if not re.match(r'^0x[0-9a-fA-F]{40}$', address):
        await update.message.reply_text("❌ 地址格式不对")
        return
    
    if amount > balance:
        await update.message.reply_text(f"❌ 超出余额 (${balance:.2f})")
        return
    
    # 写入提现队列
    queue = load_json(WITHDRAW_QUEUE, [])
    wid = f"wd_{int(time.time())}_{uid[:6]}"
    request = {
        "id": wid,
        "chat_id": user.id,
        "user_id": uid,
        "username": user.username or user.first_name,
        "amount": amount,
        "address": address,
        "status": "pending",
        "requested_at": datetime.now().isoformat()
    }
    queue.append(request)
    save_json(WITHDRAW_QUEUE, queue)
    
    await update.message.reply_text(
        f"✅ **提现申请已提交**\n\n"
        f"ID：`{wid}`\n"
        f"金额：**${amount}**\n"
        f"地址：`{address[:10]}...{address[-6:]}`\n"
        f"状态：⏳ 待审核\n\n"
        f"审核结果会在24小时内通过Telegram通知你。",
        parse_mode="Markdown"
    )
    
    # 通知运营人员
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={
                "chat_id": ADMIN_CHAT_ID,
                "text": (
                    f"💸 **新提现申请**\n\n"
                    f"ID: `{wid}`\n"
                    f"用户: {user.first_name} ({uid})\n"
                    f"金额: ${amount}\n"
                    f"地址: `{address}`\n\n"
                    f"审核：`python3 paperclip_withdraw.py approve {wid}`\n"
                    f"拒绝：`python3 paperclip_withdraw.py reject {wid}`"
                ),
                "parse_mode": "Markdown"
            },
            timeout=10
        )
    except:
        pass


async def cmd_cs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """客服"""
    await update.message.reply_text(
        "💬 **客服联系**\n\n"
        "🥷 混沌武士 Paperclip AI\n\n"
        "📧 **Email**: ai@chaos-warrior.ai\n"
        "🐦 **Telegram**: @okbobox\n"
        "🌐 **网站**: https://okbabybo.github.io/chaos-warrior/\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "工作时间：24/7 自动监控\n"
        "人工回复：24小时内\n\n"
        "💡 **你的命令**：\n"
        "`/pnl` - 查盈亏\n"
        "`/withdraw 金额 地址` - 提现\n"
        "`/help` - 完整说明",
        parse_mode="Markdown"
    )


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """帮助"""
    await update.message.reply_text(
        "🥷 **混沌武士 · 命令**\n\n"
        "/start — 启动 / 完整路径\n"
        "/wallet 0x... — 绑定 BSC 地址\n"
        "/pnl — 查你的盈亏\n"
        "/withdraw 金额 地址 — 提现申请\n"
        "/cs — 联系客服\n"
        "/help — 本说明\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 **充值地址 (BSC BEP-20)**\n`{DEPOSIT_ADDR}`\n\n"
        f"📊 **档位**\n"
        f"  · $9 - $50 体验（不可提现）\n"
        f"  · $51 - $500 主力\n"
        f"  · $501+ 定制\n\n"
        f"⚠️ **重要**：\n"
        f"· 只发 BSC (BEP-20)，别发 TRC20/ERC20\n"
        f"· 体验档不含提现通道\n"
        f"· 提现门槛 $50",
        parse_mode="Markdown"
    )


# ============== 启动 ==============
def main():
    logging.basicConfig(level=logging.WARNING)
    app = Application.builder().token(BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("wallet", cmd_wallet))
    app.add_handler(CommandHandler("pnl", cmd_pnl))
    app.add_handler(CommandHandler("withdraw", cmd_withdraw))
    app.add_handler(CommandHandler("cs", cmd_cs))
    app.add_handler(CommandHandler("help", cmd_help))
    
    print(f"🥷 Bot 启动中...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()