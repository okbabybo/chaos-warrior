#!/usr/bin/env python3
# 🥷 混沌武士 Paperclip AI · Telegram Bot (极简版)
# 3个命令就够:/start /help /wallet

import os
import json
import logging
import re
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

# ============== 3 个命令 ==============
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    users = load_json(DATA_FILE, {})
    uid = str(user.id)
    
    # 自动注册
    if uid not in users:
        users[uid] = {
            "username": user.username or user.first_name,
            "chat_id": user.id,
            "tier": None,
            "deposited": 0,
            "activated_at": None,
        }
        save_json(DATA_FILE, users)
    
    await update.message.reply_text(
        f"🥷 你好 {user.first_name}，我是混沌武士\n\n"
        f"**3 步开始体验 AI 自动交易机器人**：\n\n"
        f"**1️⃣ 绑定地址**\n"
        f"`/wallet 0x你的BSC地址`\n\n"
        f"**2️⃣ 充值 USDT**\n"
        f"向下面地址发送任意金额 USDT（最低 $9）：\n"
        f"`{DEPOSIT_ADDR}`\n"
        f"网络：BSC (BEP-20)\n\n"
        f"**3️⃣ 自动激活**\n"
        f"15秒内 Telegram 推送，AI 自动跑策略\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 档位：\n"
        f"  · $9 - $50 体验档\n"
        f"  · $51 - $500 主力档\n"
        f"  · $501+ 定制档\n\n"
        f"❓ 详情 /help  💬 客服 /cs",
        parse_mode="Markdown"
    )

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """只保留 3 个有用命令"""
    await update.message.reply_text(
        "🥷 **混沌武士 · 命令**\n\n"
        "/start — 启动 / 自我介绍\n"
        "/wallet 0x... — 绑定你的 BSC 充值地址\n"
        "/cs — 联系客服\n"
        "/help — 本说明\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 **充值地址 (BSC BEP-20)**\n`{DEPOSIT_ADDR}`\n\n"
        f"📊 **档位**\n"
        f"  · $9 - $50 体验\n"
        f"  · $51 - $500 主力\n"
        f"  · $501+ 定制\n\n"
        f"⚠️ **重要**：只发 BSC (BEP-20)，别发 TRC20/ERC20",
        parse_mode="Markdown"
    )

async def cmd_cs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """客服 - 一键联系"""
    await update.message.reply_text(
        "💬 **客服联系**\n\n"
        "🥷 混沌武士 Paperclip AI\n\n"
        "📧 **Email**: ai@chaos-warrior.ai\n"
        "🐦 **Telegram**: @okbobox\n"
        "🌐 **网站**: https://okbabybo.github.io/chaos-warrior/\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "工作时间：24/7 自动监控\n"
        "人工回复：24小时内\n\n"
        "💡 **常见问题**：\n"
        "Q: 充值多久到账？\n"
        "A: 15秒内自动识别\n\n"
        "Q: 充值错了链怎么办？\n"
        "A: TRC20/ERC20 请先确认，充错不可恢复\n\n"
        "Q: 如何提现？\n"
        "A: 充值 $50+ 自动开启提现通道，"
        "    人工审核后 BSC 转账",
        parse_mode="Markdown"
    )

async def cmd_wallet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """绑定用户的 BSC 钱包地址 → chat_id 映射"""
    user = update.effective_user
    
    if not ctx.args:
        await update.message.reply_text(
            "📬 **绑定你的 BSC 充值地址**\n\n"
            "用法： `/wallet 0xAbC...`\n\n"
            "绑定后，向公司地址充值我会主动通知你激活。",
            parse_mode="Markdown"
        )
        return
    
    wallet = ctx.args[0].strip()
    if not re.match(r'^0x[0-9a-fA-F]{40}$', wallet):
        await update.message.reply_text("❌ 地址格式不对，应为 0x + 40位 hex")
        return
    
    wmap = load_json(WALLET_MAP_FILE, {})
    wmap[wallet.lower()] = user.id
    save_json(WALLET_MAP_FILE, wmap)
    
    # 同时关联到users.json
    users = load_json(DATA_FILE, {})
    uid = str(user.id)
    if uid in users:
        users[uid]["wallet"] = wallet
        save_json(DATA_FILE, users)
    
    await update.message.reply_text(
        f"✅ 已绑定\n\n"
        f"地址：`{wallet}`\n\n"
        f"向 `{DEPOSIT_ADDR}` 发任意金额 USDT，\n"
        f"我会自动通知你激活。",
        parse_mode="Markdown"
    )

# ============== 启动 ==============
def main():
    logging.basicConfig(level=logging.WARNING)
    app = Application.builder().token(BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("wallet", cmd_wallet))
    app.add_handler(CommandHandler("cs", cmd_cs))
    
    print(f"🥷 Bot 启动中... token={BOT_TOKEN[:15]}...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()