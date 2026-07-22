#!/usr/bin/env python3
# 🥷 Paperclip AI · BSC链上USDT(BEP-20)自动监听 (raw RPC版)
import os
import json
import time
import logging
import requests
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

# ============== 配置 ==============
DEPOSIT_ADDR = "0x352f5Cb1CA167500D27741676ab9efA4B07D3D30"
DEPOSIT_ADDR_LOWER = DEPOSIT_ADDR.lower()
USDT_BEP20 = "0x55d398326f99059fF775485246999027B3197955"
BSC_RPCS = [
    "https://bsc-dataseed.binance.org",
    "https://bsc-dataseed1.defibit.io",
    "https://bsc-dataseed1.ninicoin.io",
]
USDT_DECIMALS = 6
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

DATA_FILE = "/root/.openclaw/workspace/paperclip_users.json"
STATE_FILE = "/root/.openclaw/workspace/monitor_state.json"
WALLET_MAP_FILE = "/root/.openclaw/workspace/wallet_map.json"
POLL_INTERVAL = 15

TIERS = {
    "trial":  {"min": 9,    "max": 50,      "name": "体验"},
    "main":   {"min": 51,   "max": 500,     "name": "主力"},
    "custom": {"min": 501,  "max": 999999,  "name": "定制"},
}

# ============== 工具 ==============
def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except:
            return default
    return default

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def rpc_call(method, params, rpc=None):
    """直接用 requests 调 BSC RPC,绕过 web3.py"""
    if rpc is None:
        rpc = BSC_RPCS[0]
    r = requests.post(rpc, json={
        "jsonrpc": "2.0", "method": method, "params": params, "id": 1
    }, timeout=15)
    return r.json()

def pad_topic(addr):
    """地址填充成topic格式"""
    return "0x" + addr.lower().replace("0x","").rjust(64, "0")

# ============== 监控核心 ==============
def get_block_txs(block_num):
    """用 eth_getBlockByNumber 拿block(含tx列表,full_transactions=False只看hash)"""
    block_hex = hex(block_num)
    result = rpc_call("eth_getBlockByNumber", [block_hex, False])
    if "result" in result and result["result"]:
        return result["result"].get("transactions", [])
    return []

def get_tx_receipt(tx_hash):
    """拿交易 receipt 找 logs"""
    result = rpc_call("eth_getTransactionReceipt", [tx_hash])
    if "result" in result and result["result"]:
        return result["result"]
    return None

def get_block_number():
    result = rpc_call("eth_blockNumber", [])
    if "result" in result:
        return int(result["result"], 16)
    return 0

def scan_block(block_num):
    """扫描一个block,检测USDT转入"""
    
    txs = get_block_txs(block_num)
    detected = []
    
    for tx_hash in txs:
        receipt = get_tx_receipt(tx_hash)
        if not receipt:
            continue
        
        logs = receipt.get("logs", [])
        for log in logs:
            # log.address == USDT合约
            if log.get("address", "").lower() != USDT_BEP20.lower():
                continue
            
            topics = log.get("topics", [])
            if len(topics) < 3:
                continue
            # topics[0] = Transfer, topics[1] = from, topics[2] = to
            if topics[0].lower() != TRANSFER_TOPIC:
                continue
            
            to_addr_hex = topics[2].hex()[-40:] if hasattr(topics[2], 'hex') else topics[2][-40:]
            if to_addr_hex.lower() != DEPOSIT_ADDR_LOWER.replace("0x",""):
                continue
            
            # 命中!
            from_addr_hex = topics[1].hex()[-40:] if hasattr(topics[1], 'hex') else topics[1][-40:]
            amount_raw_hex = log.get("data", "0x0")
            if isinstance(amount_raw_hex, str) and amount_raw_hex.startswith("0x"):
                amount_raw = int(amount_raw_hex, 16)
            else:
                amount_raw = int.from_bytes(amount_raw_hex, 'big') if amount_raw_hex else 0
            amount_usdt = amount_raw / (10 ** USDT_DECIMALS)
            
            detected.append({
                "tx_hash": tx_hash if isinstance(tx_hash, str) else tx_hash.hex(),
                "from": "0x" + from_addr_hex,
                "to": "0x" + to_addr_hex,
                "amount_usdt": amount_usdt,
                "block": block_num,
                "timestamp": int(time.time()),
            })
    
    return detected

# ============== 数据处理 ==============
def match_tier(amount_usdt):
    """档位判定 - 现在所有金额都返回档位,即使小额也算trial并通知"""
    for tier, info in TIERS.items():
        if info["min"] <= amount_usdt <= info["max"]:
            return tier
    # 低于$9也算trial(小额测试也欢迎)
    if amount_usdt < 9:
        return "trial"
    return "custom"

def process_deposit(deposit, users, wallet_map):
    amount = deposit["amount_usdt"]
    from_addr = deposit["from"]
    tx_hash = deposit["tx_hash"]
    
    tier = match_tier(amount)
    is_small = amount < 9  # 小额标记
    
    uid_key = from_addr.lower()
    if uid_key not in users:
        users[uid_key] = {
            "wallet": from_addr,
            "tier": tier,
            "deposited": 0,
            "activated_at": None,
            "history": [],
            "via": "auto_monitor"
        }
    
    user = users[uid_key]
    user["tier"] = tier
    user["deposited"] = round(user.get("deposited", 0) + amount, 6)
    if not user.get("activated_at"):
        user["activated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    user["history"].append({
        "type": "deposit",
        "amount": amount,
        "tier": tier,
        "tx_hash": tx_hash,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S")
    })
    
    save_json(DATA_FILE, users)
    
    msg = (
        f"💰 **充值到账**\n\n"
        f"金额：**${amount} USDT**\n"
        f"档位：**{TIERS[tier]['name']}**\n"
        f"来源：`{from_addr[:10]}...{from_addr[-6:]}`\n"
        f"Tx：`{tx_hash[:20]}...`\n"
        f"时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"✅ 已自动激活 AI 策略\n"
        f"🤖 bot-king + bot20x 同步运行中"
    )
    
    chat_id = wallet_map.get(uid_key)
    return chat_id, msg

def notify_telegram(chat_id, msg):
    token = os.environ.get(
        "PAPERCLIP_BOT_TOKEN",
        "8734542487:AAEtrTM24xCdjyB2MYj8DNp0R4xuLMCOJEc"
    )
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
            timeout=10
        )
        return r.status_code == 200 and r.json().get("ok")
    except Exception as e:
        logging.error(f"通知失败: {e}")
        return False

# ============== 主循环 ==============
def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler("/root/.openclaw/workspace/monitor_deposit.log"),
            logging.StreamHandler()
        ]
    )
    logging.info("🥷 Paperclip AI · BSC链上监听启动 (raw RPC)")
    
    state = load_json(STATE_FILE, {"last_block": 0, "scanned_blocks": []})
    users = load_json(DATA_FILE, {})
    wallet_map = load_json(WALLET_MAP_FILE, {})
    
    # 初始化:启动时回看1000个block补扫历史
    current = get_block_number()
    if state["last_block"] == 0:
        state["last_block"] = current - 1000
        logging.info(f"首次启动,补扫历史 1000 blocks")
    else:
        # 也补扫最后100个,防万一之前漏了
        if state["last_block"] < current - 100:
            state["last_block"] = current - 100
            logging.info(f"上次扫描距今较远,补扫 100 blocks")
    logging.info(f"监听地址: {DEPOSIT_ADDR}")
    logging.info(f"USDT合约: {USDT_BEP20}")
    logging.info(f"当前块: {current}, 从块 {state['last_block']} 开始扫描")
    logging.info(f"轮询间隔: {POLL_INTERVAL}秒")
    logging.info(f"档位: {json.dumps(TIERS, ensure_ascii=False)}")
    
    while True:
        try:
            current = get_block_number()
            last = state["last_block"]
            
            if current > last:
                # 一次最多追10个block
                to_scan = list(range(last + 1, min(current + 1, last + 11)))
                total_detected = 0
                
                for block_num in to_scan:
                    try:
                        deposits = scan_block(block_num)
                        for d in deposits:
                            chat_id, msg = process_deposit(d, users, wallet_map)
                            total_detected += 1
                            logging.info(f"💰 ${d['amount_usdt']} USDT 充值 (block {block_num})")
                            
                            if chat_id:
                                if notify_telegram(chat_id, msg):
                                    logging.info(f"   ✅ Telegram通知已发")
                                else:
                                    logging.warning(f"   ⚠️ Telegram通知失败")
                            else:
                                logging.info(f"   无wallet绑定,跳过通知")
                        
                        time.sleep(0.5)
                    except Exception as e:
                        logging.error(f"block {block_num} 失败: {e}")
                        time.sleep(1)
                        continue
                
                state["last_block"] = to_scan[-1]
                save_json(STATE_FILE, state)
                
                if total_detected > 0:
                    logging.info(f"本轮扫描 {len(to_scan)} blocks, 发现 {total_detected} 笔充值")
            
            time.sleep(POLL_INTERVAL)
        except KeyboardInterrupt:
            logging.info("停止监听")
            break
        except Exception as e:
            logging.error(f"主循环异常: {e}", exc_info=True)
            time.sleep(30)

if __name__ == "__main__":
    main()
