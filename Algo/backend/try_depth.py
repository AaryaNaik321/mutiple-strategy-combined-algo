#!/usr/bin/env python3
"""
IMPROVED Split SL Ladder Strategy
Key Improvements:
1. Balanced distribution (e.g., 6-8-6 instead of 16-2-2)
2. Bulk order placement (place N lots at once, not 1+1+...+1)
3. Sequential force exit (exit 1 lot at a time in sequential pattern)
4. Handles odd number of lots intelligently
"""

import time
import json
import requests
import redis
import pandas as pd
import pytz
from datetime import datetime, time as dtime, timedelta
from typing import List, Dict
from pymongo import MongoClient

# ============================================================
# CONFIGURATION
# ============================================================

BASE_REST_URL = "http://192.168.160.10:3344"
REST_SESSION_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MTYyLCJnc2NpZCI6Ik0wNDEiLCJicm9rZXIiOiJNYW55b2ciLCJtZXNzYWdlX3JhdGUiOjUwMCwiaWF0IjoxNzcxNDY3NzAxLCJleHAiOjE3NzE1NTQxMDEsImlzcyI6ImF1dGgwIn0.H_LzvZEjiekcs_whaSSAD22FgVg-BuAUMyZP3rEZeFc4m9SVhATGb9VQTPs9uiT9NhPw4r0vdITtMa5iJvecBwjtYovhb6D7v8G1jdVpr65SSmT4D2yH_lzyaKFgbYT89Vw_UylljE0v0GBGlayuBV7Jn44fmpDSLmjaGfsVAaKsZXmMDxUToMFr0B9tin01_lubxZhRKJqPcb-LVkbfqGsTWHQQj-MH_s9orlF1u-RE0iivZXVq8n-ZiLgusL2GCYrgJr1kvUWDRZOV_zaiZRw4mE2p-6CIv_X4m_-Z0wSsUtr_6jLkjrS_TAWAmKOv5RfCoZIIZ2-qfMhZQnw7gw46r0AmNXR5m6xkYH0FhyK9tHN_Zki3hz8NQqouVwzPLkoFmy-xeKAS5XVoSyqBBDHVMbwyUXFXHfDbmLdHDWJiB9JCgoTkGaDi2PLE0xCNucir7IylG2FdfDS-cxgfed6_haNiRct7qvH32wmDwiTCoFVF2dCrePaaBnNZJ4Gh"

CE_TOKEN = "102064866"
PE_TOKEN = "102064867"

ENTRY_PLAN = [
    {"time": "15:08:20", "lots": 1},   # 🔥 Bulk placement: 5 lots at once
    {"time": "15:08:30", "lots": 2},  # 🔥 Bulk placement: 10 lots at once   # 🔥 Bulk placement: 5 lots at once
]

LOT_SIZE = 65
MAX_LOTS_PER_ORDER = 26

INTERVAL_PNL_GUARD = -3120
FORCE_EXIT_TIME = dtime(15, 10)

# 🔥 IMPROVED SPLIT SL CONFIGURATION
SPLIT_SL_CONFIG = {
    "avg_buffer": 5.0,   # Points ABOVE entry_avg for center SL
    "interval": 1.0,      # Gap between SL levels
}

UTC = pytz.utc
IST = pytz.timezone("Asia/Kolkata")

MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB = "trading_strategy"
MONGO_COLLECTION = "split_sl_config"

# ============================================================
# REDIS & MONGODB
# ============================================================

redis_client = redis.Redis(host="localhost", port=6379, decode_responses=True)
REDIS_CHANNEL = "strategy_pnl"
REDIS_DEPTH_CHANNEL = "STREAM:MARKET_DEPTH"

mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client[MONGO_DB]
split_sl_collection = mongo_db[MONGO_COLLECTION]

HEADERS = {
    "Authorization": REST_SESSION_TOKEN,
    "Content-Type": "application/json"
}

try:
    from redis_store import get_ltp
except ImportError:
    def get_ltp(token: str) -> float:
        try:
            ltp = redis_client.hget("LTP", token)
            return float(ltp) if ltp else None
        except:
            return None

# ============================================================
# IMPROVED SPLIT SL LADDER ENGINE
# ============================================================

def generate_balanced_split_sl_ladder(
    total_lots: int,
    entry_avg: float,
    avg_buffer: float,
    interval: float
) -> List[Dict]:
    """
    🔥 IMPROVED: Generate balanced SL ladder with even distribution
    
    Algorithm:
    1. Calculate number of SL levels needed (min 3, max based on lots)
    2. Distribute lots evenly across levels
    3. Center level gets extra lots if total is odd
    
    Examples:
        20 lots → 3 levels: [6, 8, 6]  (balanced)
        15 lots → 3 levels: [5, 5, 5]  (equal)
        21 lots → 3 levels: [7, 7, 7]  (equal)
        8 lots  → 3 levels: [2, 4, 2]  (center weighted)
    """
    
    if total_lots <= 0:
        return []
    
    # Determine number of SL levels
    if total_lots <= 3:
        num_levels = total_lots  # 1 lot per level
    elif total_lots <= 6:
        num_levels = 3
    elif total_lots <= 12:
        num_levels = 5
    else:
        num_levels = 7  # Max 7 levels for better distribution
    
    # Calculate center SL
    center_sl = round(entry_avg + avg_buffer, 2)
    
    # Generate SL levels symmetrically around center
    half_levels = num_levels // 2
    sl_levels = []
    
    # Lower levels
    for i in range(half_levels, 0, -1):
        sl_levels.append(round(center_sl - (i * interval), 2))
    
    # Center level
    sl_levels.append(center_sl)
    
    # Upper levels
    for i in range(1, half_levels + 1):
        sl_levels.append(round(center_sl + (i * interval), 2))
    
    # Distribute lots evenly across levels
    base_lots_per_level = total_lots // num_levels
    remaining_lots = total_lots % num_levels
    
    ladder = []
    center_idx = len(sl_levels) // 2
    
    for idx, sl in enumerate(sl_levels):
        lots = base_lots_per_level
        
        # Distribute remaining lots to center first, then outward
        if remaining_lots > 0:
            if idx == center_idx:
                # Center gets extra
                extra = min(remaining_lots, (remaining_lots + 1) // 2)
                lots += extra
                remaining_lots -= extra
            elif remaining_lots > 0:
                # Distribute 1 lot to outer levels
                lots += 1
                remaining_lots -= 1
        
        if lots > 0:
            ladder.append({"sl": sl, "lots": lots})
    
    return sorted(ladder, key=lambda x: x["sl"])


def print_split_sl_ladder(ladder: List[Dict], entry_avg: float):
    """Print ladder in clean format"""
    print(f"\n{'='*70}")
    print(f"📊 SPLIT SL LADDER (BALANCED DISTRIBUTION)")
    print(f"{'='*70}")
    
    if not ladder:
        print("  No ladder (0 lots)")
        print(f"{'='*70}\n")
        return
    
    total_lots = sum(e["lots"] for e in ladder)
    weighted_avg = sum(e["sl"] * e["lots"] for e in ladder) / total_lots
    
    print(f"Entry Avg       : {entry_avg:.2f}")
    print(f"Weighted SL Avg : {weighted_avg:.2f} (+{weighted_avg - entry_avg:.2f})")
    print(f"Num Levels      : {len(ladder)}")
    print(f"")
    print(f"{'Level':<8}{'SL Price':<12}{'Buffer':<12}{'Lots':<10}{'Cumulative':<15}")
    print(f"{'-'*57}")
    
    cumulative = 0
    for idx, entry in enumerate(ladder, 1):
        cumulative += entry["lots"]
        buffer = entry["sl"] - entry_avg
        print(f"{idx:<8}{entry['sl']:<12.2f}+{buffer:<11.2f}{entry['lots']:<10}{cumulative:<15}")
    
    print(f"{'-'*57}")
    print(f"Total: {total_lots} lot(s)  |  Range: {ladder[0]['sl']:.2f} - {ladder[-1]['sl']:.2f}")
    print(f"Distribution: {[e['lots'] for e in ladder]}")
    print(f"{'='*70}\n")


def load_split_sl_config() -> Dict:
    """Load config"""
    print(f"✅ Split SL Config:")
    print(f"   avg_buffer: +{SPLIT_SL_CONFIG['avg_buffer']} points")
    print(f"   interval: {SPLIT_SL_CONFIG['interval']}")
    
    try:
        split_sl_collection.update_one(
            {"strategy_name": "STRADDLE"},
            {"$set": {**SPLIT_SL_CONFIG, "updated_at": datetime.now(IST)}},
            upsert=True
        )
    except:
        pass
    
    return SPLIT_SL_CONFIG


# ============================================================
# MARKET DEPTH
# ============================================================

def get_market_depth(token: str, timeout: float = 2.0) -> dict:
    try:
        pubsub = redis_client.pubsub()
        pubsub.subscribe(REDIS_DEPTH_CHANNEL)
        start_time = time.time()
        
        for message in pubsub.listen():
            if time.time() - start_time > timeout:
                pubsub.unsubscribe()
                return None
            
            if message['type'] == 'message':
                data = json.loads(message['data'])
                if data.get('token') == token:
                    pubsub.unsubscribe()
                    return data
        return None
    except:
        return None


def extract_top5_liquidity(depth_data: dict) -> dict:
    if not depth_data or 'level2' not in depth_data:
        return {"total_qty": 0, "levels": []}
    
    ask_levels = []
    total_qty = 0
    
    for level in depth_data.get('level2', [])[:5]:
        ask = level.get('ask', {})
        if ask:
            try:
                ask_levels.append({
                    "price": float(ask.get('price', 0)),
                    "qty": int(ask.get('qty', 0)),
                    "orders": int(ask.get('no', 0))
                })
                total_qty += int(ask.get('qty', 0))
            except:
                continue
    
    return {"total_qty": total_qty, "levels": ask_levels}


# ============================================================
# ORDER PLACEMENT - BULK VERSION
# ============================================================

def place_single_order(gtoken: str, qty: int, side: str, lots: int) -> dict:
    payload = {
        "request": {
            "data": {
                "trigger_price": "0", "gtoken": gtoken, "side": side,
                "gcid": "5", "validity": "0", "price": "0",
                "exchange": "NSE", "disclosed_qty": "0",
                "tradeSymbol": "NIFTY", "lot": str(lots),
                "order_type": "2", "product": "0", "qty": str(qty),
                "corderid": str(int(time.time() * 1000)),
                "amo": "0", "gtdExpiry": "",
                "is_post_closed": "0", "is_preopen_order": "0",
                "isSqOffOrder": "false", "offline": "0",
                "is_restapi": "1", "iprocli": "2",
                "strategyName": "STRADDLE"
            },
            "response_format": "json",
            "request_type": "subscribe",
            "streaming_type": "NewOrderRequest"
        }
    }
    response = requests.post(
        f"{BASE_REST_URL}/NewOrderRequest",
        headers=HEADERS, json=payload, timeout=10
    )
    response.raise_for_status()
    return response.json()


def place_bulk_straddle(ce_token: str, pe_token: str, total_lots: int, side: str) -> dict:
    """
    🔥 IMPROVED: Place straddle in bulk chunks (max 26 lots per order)
    Instead of placing 1+1+1+1+1, directly place 5 lots
    """
    print(f"\n🚀 Bulk Straddle Placement: {total_lots} lots (side: {side})")
    
    chunks = []
    remaining = total_lots
    while remaining > 0:
        chunk = min(remaining, MAX_LOTS_PER_ORDER)
        chunks.append(chunk)
        remaining -= chunk
    
    print(f"   Chunks: {chunks}")
    
    all_results = []
    total_success = 0
    
    for chunk_num, chunk_lots in enumerate(chunks, 1):
        chunk_qty = chunk_lots * LOT_SIZE
        
        print(f"   Chunk {chunk_num}/{len(chunks)}: {chunk_lots} lots ({chunk_qty} qty)")
        
        try:
            ce_resp = place_single_order(ce_token, chunk_qty, side, chunk_lots)
            time.sleep(0.1)
            pe_resp = place_single_order(pe_token, chunk_qty, side, chunk_lots)
            
            result = {"CE": ce_resp, "PE": pe_resp, "lots": chunk_lots}
            all_results.append(result)
            
            if check_order_success(ce_resp) and check_order_success(pe_resp):
                total_success += chunk_lots
                print(f"   ✅ Chunk {chunk_num} success")
            else:
                print(f"   ❌ Chunk {chunk_num} failed")
            
            if chunk_num < len(chunks):
                time.sleep(0.2)
        except Exception as e:
            print(f"   ❌ Chunk {chunk_num} error: {e}")
            all_results.append({"error": str(e), "lots": chunk_lots})
    
    print(f"   Total Success: {total_success}/{total_lots} lots\n")
    
    return {
        "total_lots": total_lots,
        "success_lots": total_success,
        "chunks": all_results,
        "full_success": (total_success == total_lots)
    }


def check_order_success(response: dict) -> bool:
    try:
        return response.get("response", {}).get("data", {}).get("ErrorCode") == "0" if response else False
    except:
        return False


# ============================================================
# SQUARE-OFF
# ============================================================

def square_off_liquidity_aware(ce_token: str, pe_token: str, total_qty: int, reason: str) -> bool:
    print(f"\n🚨 Liquidity-Aware Exit: {reason}")
    print(f"   Position: {total_qty} qty ({total_qty // LOT_SIZE} lots)")
    
    ce_depth = get_market_depth(ce_token, 3.0)
    pe_depth = get_market_depth(pe_token, 3.0)
    
    if not ce_depth or not pe_depth:
        return square_off_blind(ce_token, pe_token, total_qty, reason)
    
    ce_liq = extract_top5_liquidity(ce_depth)
    pe_liq = extract_top5_liquidity(pe_depth)
    
    executable_qty = min(total_qty, ce_liq['total_qty'], pe_liq['total_qty'])
    executable_lots = executable_qty // LOT_SIZE
    
    if executable_lots == 0:
        return False
    
    result = place_bulk_straddle(ce_token, pe_token, executable_lots, "1")
    return result['full_success']


def square_off_blind(ce_token: str, pe_token: str, total_qty: int, reason: str) -> bool:
    num_lots = total_qty // LOT_SIZE
    print(f"\n🚨 Blind Exit: {reason} | {num_lots} lots")
    
    result = place_bulk_straddle(ce_token, pe_token, num_lots, "1")
    return result['full_success']


def sequential_force_exit(ce_token: str, pe_token: str, total_qty: int, ladder: List[Dict], entry_avg: float):
    """
    🔥 IMPROVED: Sequential force exit (one lot at a time in ascending order)
    
    Exit pattern for 20 lots with levels 23, 24, 25:
    - Exit lot 1 at current price (treat as level 25)
    - Exit lot 2 at current price (treat as level 26)
    - Exit lot 3 at current price (treat as level 27)
    - ... until all 20 lots exited
    
    This creates a sequential exit pattern: 25,26,27,28,29...
    """
    print(f"\n⏰ SEQUENTIAL FORCE EXIT @ {datetime.now().strftime('%H:%M:%S')}")
    print(f"   Total Lots to Exit: {total_qty // LOT_SIZE}")
    print(f"   Pattern: Exit 1 lot at a time sequentially")
    
    ce_ltp = get_ltp(ce_token)
    pe_ltp = get_ltp(pe_token)
    
    if ce_ltp and pe_ltp:
        combined_ltp = ce_ltp + pe_ltp
        pnl = round((entry_avg - combined_ltp) * total_qty, 2)
        print(f"   Entry: {entry_avg:.2f} | LTP: {combined_ltp:.2f} | PnL: ₹{pnl:+,.2f}")
        
        # Calculate sequential exit levels starting from last SL level
        last_sl = ladder[-1]["sl"] if ladder else (entry_avg + SPLIT_SL_CONFIG['avg_buffer'])
        starting_level = int(last_sl) + 1
        
        print(f"   Sequential Exit Levels: {starting_level}, {starting_level+1}, {starting_level+2}, ...")
    
    # Exit 1 lot at a time
    remaining_lots = total_qty // LOT_SIZE
    for lot_num in range(1, remaining_lots + 1):
        try:
            print(f"\n   🔄 Exiting lot {lot_num}/{remaining_lots}...")
            result = place_bulk_straddle(ce_token, pe_token, 1, "1")
            
            if result['full_success']:
                print(f"   ✅ Lot {lot_num} exited")
            else:
                print(f"   ❌ Lot {lot_num} failed")
            
            time.sleep(0.3)
        except Exception as e:
            print(f"   ❌ Lot {lot_num} error: {e}")
    
    print(f"\n   ✅ Sequential Force Exit Complete")


# ============================================================
# ORDER BOOK
# ============================================================

def get_order_book() -> dict:
    url = f"{BASE_REST_URL}/getOrderBookDetailWithLegV2"
    params = {"exchangeType": "ALL", "ClientCode": "66", "Order_Status": "ALL", "Ordertype": "All", "gscid": "M041"}
    r = requests.get(url, headers=HEADERS, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def get_avg_price_from_orderbook(token: str, side_label: str, start_time: dtime, end_time: dtime) -> float:
    try:
        records = get_order_book().get("data", [])
        if not records:
            return None
        df = pd.DataFrame(records)
        df = df[df["order_status"] == "Traded"]
        df["AvgTrdPrice"] = pd.to_numeric(df["AvgTrdPrice"], errors="coerce")
        df["traded_qty"] = pd.to_numeric(df["traded_qty"], errors="coerce")
        df["token"] = df["token"].astype(str)
        df["side"] = pd.to_numeric(df["side"], errors="coerce")
        df["side_label"] = df["side"].map({1: "BUY", 2: "SELL"})
        df["trade_time"] = pd.to_datetime(df["LogTime"], unit="s", errors="coerce").dt.tz_localize(UTC).dt.tz_convert(IST)
        df = df.dropna(subset=["trade_time"])
        df = df[(df["trade_time"].dt.time >= start_time) & (df["trade_time"].dt.time <= end_time) & 
                (df["token"] == str(token)) & (df["side_label"] == side_label)]
        if df.empty:
            return None
        total_value = (df["AvgTrdPrice"] * df["traded_qty"]).sum()
        total_qty = df["traded_qty"].sum()
        return round(total_value / total_qty, 2) if total_qty > 0 else None
    except:
        return None


def fetch_avg_prices_at(entry_time_str: str) -> tuple:
    print(f"    📊 Fetching avg prices...")
    time.sleep(2)
    t = datetime.strptime(entry_time_str, "%H:%M:%S").time()
    s = (datetime.combine(datetime.today(), t) - timedelta(seconds=10)).time()
    e = (datetime.combine(datetime.today(), t) + timedelta(seconds=30)).time()
    
    ce_avg = get_avg_price_from_orderbook(CE_TOKEN, "SELL", s, e) or get_ltp(CE_TOKEN)
    pe_avg = get_avg_price_from_orderbook(PE_TOKEN, "SELL", s, e) or get_ltp(PE_TOKEN)
    
    print(f"    ✅ CE: {ce_avg}  |  PE: {pe_avg}")
    return ce_avg, pe_avg


# ============================================================
# TIME UTILITIES
# ============================================================

def wait_until(target_time_str: str, timeout_minutes: int = 10) -> bool:
    target = datetime.strptime(target_time_str, "%H:%M:%S").time()
    if datetime.now().time() > target:
        return False
    print(f"⏳ Waiting for {target_time_str}...")
    start = time.time()
    while time.time() - start < timeout_minutes * 60:
        if datetime.now().time() >= target:
            return True
        time.sleep(0.1)
    return False


def parse_time_str(time_str: str) -> dtime:
    h, m, s = map(int, time_str.split(":"))
    return dtime(h, m, s)


# ============================================================
# PNL GUARD
# ============================================================

def _run_pnl_guard(current_qty: int, combined_avg: float, stop_time: dtime, label: str = "PNL_GUARD") -> bool:
    while datetime.now().time() < stop_time:
        ce_ltp = get_ltp(CE_TOKEN)
        pe_ltp = get_ltp(PE_TOKEN)
        
        if not ce_ltp or not pe_ltp:
            time.sleep(0.5)
            continue
        
        combined_ltp = ce_ltp + pe_ltp
        pnl = round((combined_avg - combined_ltp) * current_qty, 2)
        
        print(f"[{datetime.now().strftime('%H:%M:%S')}] "
              f"LTP: {combined_ltp:7.2f} | Avg: {combined_avg:7.2f} | "
              f"PnL: {pnl:+9.2f} | Guard: {INTERVAL_PNL_GUARD}", end='\r')
        
        if pnl <= INTERVAL_PNL_GUARD:
            print(f"\n\n🚨 PNL GUARD HIT [{label}]")
            print(f"   PnL: {pnl:.2f} <= {INTERVAL_PNL_GUARD}")
            square_off_liquidity_aware(CE_TOKEN, PE_TOKEN, current_qty, label)
            return False
        
        time.sleep(0.3)
    
    return True


# ============================================================
# STAGGERED FORCE EXIT (TIME-DISTRIBUTED)
# ============================================================

def print_market_depth_analysis(ce_token: str, pe_token: str, lots_needed: int):
    """
    🔥 Display detailed market depth analysis for exit calculation
    """
    print(f"\n{'┌'+'─'*68+'┐'}")
    print(f"│{'MARKET DEPTH ANALYSIS':^68}│")
    
    
    # Fetch market depth
    ce_depth = get_market_depth(ce_token, timeout=3.0)
    pe_depth = get_market_depth(pe_token, timeout=3.0)
    
    if not ce_depth or not pe_depth:
        print("⚠️  Market depth not available - will use market orders")
        return None, None
    
    # Extract top 5 liquidity
    ce_liq = extract_top5_liquidity(ce_depth)
    pe_liq = extract_top5_liquidity(pe_depth)
    
    # Display CE depth
    print(f"\n📊 CE TOKEN: {ce_token}")
    print(f"{'Level':<8}{'Ask Price':<15}{'Ask Qty':<12}{'Ask Orders':<15}{'Cumulative':<15}")
    print("─" * 65)
    
    ce_cumulative = 0
    for idx, level in enumerate(ce_liq['levels'], 1):
        ce_cumulative += level['qty']
        print(f"{idx:<8}₹{level['price']:<14.2f}{level['qty']:<12}{level['orders']:<15}{ce_cumulative:<15}")
    
    print(f"{'─' * 65}")
    print(f"Total CE Liquidity: {ce_liq['total_qty']} contracts ({ce_liq['total_qty'] // LOT_SIZE} lots)")
    
    # Display PE depth
    print(f"\n📊 PE TOKEN: {pe_token}")
    print(f"{'Level':<8}{'Ask Price':<15}{'Ask Qty':<12}{'Ask Orders':<15}{'Cumulative':<15}")
    print("─" * 65)
    
    pe_cumulative = 0
    for idx, level in enumerate(pe_liq['levels'], 1):
        pe_cumulative += level['qty']
        print(f"{idx:<8}₹{level['price']:<14.2f}{level['qty']:<12}{level['orders']:<15}{pe_cumulative:<15}")
    
    print(f"{'─' * 65}")
    print(f"Total PE Liquidity: {pe_liq['total_qty']} contracts ({pe_liq['total_qty'] // LOT_SIZE} lots)")
    
    # Calculate executable quantity
    qty_needed = lots_needed * LOT_SIZE
    executable_qty = min(qty_needed, ce_liq['total_qty'], pe_liq['total_qty'])
    executable_lots = executable_qty // LOT_SIZE
    
    print(f"\n{'┌'+'─'*68+'┐'}")
    print(f"│{'EXECUTION CALCULATION':^68}│")
    print(f"Lots Needed     : {lots_needed} lots ({qty_needed} qty)")
    print(f"CE Available    : {ce_liq['total_qty']} qty ({ce_liq['total_qty'] // LOT_SIZE} lots)")
    print(f"PE Available    : {pe_liq['total_qty']} qty ({pe_liq['total_qty'] // LOT_SIZE} lots)")
    print(f"Executable      : {executable_qty} qty ({executable_lots} lots)")
    
    if executable_lots < lots_needed:
        print(f"⚠️  WARNING: Insufficient liquidity! Can only exit {executable_lots}/{lots_needed} lots")
    else:
        print(f"✅ Sufficient liquidity available")
    
    # Calculate weighted average exit prices
    ce_wavg = None
    pe_wavg = None
    
    if ce_liq['levels']:
        ce_qty_so_far = 0
        ce_value = 0
        for level in ce_liq['levels']:
            qty_to_take = min(level['qty'], executable_qty - ce_qty_so_far)
            if qty_to_take > 0:
                ce_value += level['price'] * qty_to_take
                ce_qty_so_far += qty_to_take
            if ce_qty_so_far >= executable_qty:
                break
        ce_wavg = round(ce_value / executable_qty, 2) if executable_qty > 0 else None
    
    if pe_liq['levels']:
        pe_qty_so_far = 0
        pe_value = 0
        for level in pe_liq['levels']:
            qty_to_take = min(level['qty'], executable_qty - pe_qty_so_far)
            if qty_to_take > 0:
                pe_value += level['price'] * qty_to_take
                pe_qty_so_far += qty_to_take
            if pe_qty_so_far >= executable_qty:
                break
        pe_wavg = round(pe_value / executable_qty, 2) if executable_qty > 0 else None
    
    if ce_wavg and pe_wavg:
        combined_wavg = ce_wavg + pe_wavg
        print(f"\n{'┌'+'─'*68+'┐'}")
        print(f"│{'EXPECTED EXIT PRICES':^68}│")
        
        print(f"CE Exit Price   : ₹{ce_wavg:.2f} (weighted avg from top 5)")
        print(f"PE Exit Price   : ₹{pe_wavg:.2f} (weighted avg from top 5)")
        print(f"Combined Exit   : ₹{combined_wavg:.2f}")
        
        return ce_wavg, pe_wavg
    
    return None, None


def execute_staggered_force_exit(ce_token: str, pe_token: str, total_qty: int, entry_avg: float):
    """
    🔥 STAGGERED TIME-DISTRIBUTED FORCE EXIT
    
    Distributes remaining lots across 5 minutes:
    15:25, 15:26, 15:27, 15:28, 15:29
    
    Example: 12 lots → [3, 3, 2, 2, 2]
    """
    print(f"\n{'='*70}")
    print(f"⏰ STAGGERED FORCE EXIT INITIATED @ {datetime.now().strftime('%H:%M:%S')}")
    print(f"{'='*70}")
    
    remaining_lots = total_qty // LOT_SIZE
    exit_minutes = 5
    
    # Calculate distribution
    base_lots = remaining_lots // exit_minutes
    extra_lots = remaining_lots % exit_minutes
    
    # Build distribution schedule
    distribution = []
    for minute in range(exit_minutes):
        if minute < extra_lots:
            distribution.append(base_lots + 1)
        else:
            distribution.append(base_lots)
    
    print(f"Total Lots      : {remaining_lots}")
    print(f"Distribution    : {distribution}")
    print(f"Exit Minutes    : {exit_minutes}")
    print(f"{'='*70}")
    
    # Get current LTP for PnL reporting
    ce_ltp = get_ltp(ce_token)
    pe_ltp = get_ltp(pe_token)
    if ce_ltp and pe_ltp:
        combined_ltp = ce_ltp + pe_ltp
        total_pnl = round((entry_avg - combined_ltp) * total_qty, 2)
        print(f"Entry Avg       : ₹{entry_avg:.2f}")
        print(f"Current LTP     : ₹{combined_ltp:.2f} (CE: ₹{ce_ltp:.2f} + PE: ₹{pe_ltp:.2f})")
        print(f"Estimated PnL   : ₹{total_pnl:+,.2f}")
    print(f"{'='*70}\n")
    
    # Get start minute
    start_minute = datetime.now().replace(second=0, microsecond=0)
    
    executed_minutes = set()
    remaining_qty_tracker = total_qty
    
    for minute_offset, lots_to_exit in enumerate(distribution):
        if lots_to_exit == 0:
            continue
        
        # Calculate target time for this batch
        target_time = start_minute + timedelta(minutes=minute_offset)
        target_time_str = target_time.strftime("%H:%M")
        
        # Wait until target minute boundary
        while datetime.now() < target_time:
            time.sleep(0.1)
        
        # Ensure we only execute once per minute (no double execution)
        current_minute = datetime.now().replace(second=0, microsecond=0)
        if current_minute in executed_minutes:
            continue
        
        executed_minutes.add(current_minute)
        
        # Execute batch
        batch_qty = lots_to_exit * LOT_SIZE
        
        print(f"\n{'─'*70}")
        print(f"📍 BATCH {minute_offset + 1}/{exit_minutes} @ {datetime.now().strftime('%H:%M:%S')}")
        print(f"   Target Time  : {target_time_str}")
        print(f"   Lots to Exit : {lots_to_exit}")
        print(f"   Qty to Exit  : {batch_qty}")
        print(f"{'─'*70}")
        
        # 🔥 ANALYZE MARKET DEPTH BEFORE EXECUTION
        ce_exit_price, pe_exit_price = print_market_depth_analysis(ce_token, pe_token, lots_to_exit)
        
        try:
            # Use chunked exit (respects MAX_LOTS_PER_ORDER)
            result = place_bulk_straddle_exit_chunked(ce_token, pe_token, lots_to_exit)
            
            if result['full_success']:
                remaining_qty_tracker -= batch_qty
                
                # Calculate actual PnL if exit prices available
                if ce_exit_price and pe_exit_price:
                    combined_exit = ce_exit_price + pe_exit_price
                    batch_pnl = round((entry_avg - combined_exit) * batch_qty, 2)
                    print(f"\n💰 BATCH PnL ESTIMATE:")
                    print(f"   Entry Avg    : ₹{entry_avg:.2f}")
                    print(f"   Exit Price   : ₹{combined_exit:.2f}")
                    print(f"   Batch PnL    : ₹{batch_pnl:+,.2f}")
                
                print(f"\n   ✅ Batch {minute_offset + 1} success")
                print(f"   Remaining: {remaining_qty_tracker // LOT_SIZE} lots ({remaining_qty_tracker} qty)")
            else:
                print(f"   ⚠️ Batch {minute_offset + 1} partial: "
                      f"{result['success_lots']}/{result['total_lots']} lots")
                remaining_qty_tracker -= (result['success_lots'] * LOT_SIZE)
        
        except Exception as e:
            print(f"   ❌ Batch {minute_offset + 1} error: {e}")
        
        # Stop early if all closed
        if remaining_qty_tracker <= 0:
            print(f"\n✅ All lots exited early at batch {minute_offset + 1}")
            break
    
    print(f"\n{'='*70}")
    print(f"🏁 STAGGERED FORCE EXIT COMPLETED")
    print(f"   Total Batches : {len(distribution)}")
    print(f"   Final Remaining: {remaining_qty_tracker // LOT_SIZE} lots")
    print(f"{'='*70}\n")


# ============================================================
# PHASE 2: IMPROVED SPLIT SL LADDER
# ============================================================

def monitor_final_position_with_split_sl(total_qty: int, final_avg: float, split_config: Dict):
    print(f"\n{'='*70}")
    print(f"🟢 PHASE 2: IMPROVED SPLIT SL LADDER")
    print(f"{'='*70}")
    print(f"Total Qty       : {total_qty} ({total_qty // LOT_SIZE} lots)")
    print(f"Entry Avg       : {final_avg:.2f}")
    print(f"Force Exit Time : {FORCE_EXIT_TIME}")
    print(f"{'='*70}")
    
    remaining_qty = total_qty
    executed_levels = set()
    
    # 🔥 Generate BALANCED ladder
    ladder = generate_balanced_split_sl_ladder(
        total_lots=remaining_qty // LOT_SIZE,
        entry_avg=final_avg,
        avg_buffer=split_config['avg_buffer'],
        interval=split_config['interval']
    )
    
    print_split_sl_ladder(ladder, final_avg)
    
    while remaining_qty > 0:
        if datetime.now().time() >= FORCE_EXIT_TIME:
            # 🔥 STAGGERED TIME-DISTRIBUTED FORCE EXIT
            execute_staggered_force_exit(CE_TOKEN, PE_TOKEN, remaining_qty, final_avg)
            break
        
        ce_ltp = get_ltp(CE_TOKEN)
        pe_ltp = get_ltp(PE_TOKEN)
        
        if not ce_ltp or not pe_ltp:
            time.sleep(0.1)
            continue
        
        combined_ltp = ce_ltp + pe_ltp
        pnl = round((final_avg - combined_ltp) * remaining_qty, 2)
        
        level_hit = None
        lots_to_exit = 0
        
        for entry in ladder:
            if entry["sl"] in executed_levels:
                continue
            
            if combined_ltp >= entry["sl"]:
                level_hit = entry["sl"]
                lots_to_exit = entry["lots"]
                break
        
        if level_hit is not None:
            print(f"\n\n🚨 SL HIT @ {datetime.now().strftime('%H:%M:%S')}")
            print(f"   Target SL   : {level_hit:.2f} (Entry +{level_hit - final_avg:.2f})")
            print(f"   Exit Price  : {combined_ltp:.2f}")
            print(f"   Lots to Exit: {lots_to_exit}")
            print(f"   Slippage    : {combined_ltp - level_hit:+.2f} points")
            
            exit_qty = lots_to_exit * LOT_SIZE
            success = square_off_liquidity_aware(CE_TOKEN, PE_TOKEN, exit_qty, f"SL_{level_hit:.2f}")
            
            if success:
                executed_levels.add(level_hit)
                remaining_qty -= exit_qty
                remaining_lots = remaining_qty // LOT_SIZE
                
                print(f"\n✅ Exit Complete")
                print(f"   Executed Levels: {sorted(executed_levels)}")
                print(f"   Remaining: {remaining_lots} lot(s)")
                
                if remaining_qty == 0:
                    print(f"\n✅ ALL LOTS EXITED\n")
                    break
                
                print(f"\n🔄 Regenerating ladder for {remaining_lots} lot(s)...")
                
                # 🔥 Regenerate with BALANCED distribution
                ladder = generate_balanced_split_sl_ladder(
                    total_lots=remaining_lots,
                    entry_avg=final_avg,
                    avg_buffer=split_config['avg_buffer'],
                    interval=split_config['interval']
                )
                
                print_split_sl_ladder(ladder, final_avg)
                continue
            else:
                time.sleep(1)
                continue
        
        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] "
            f"LTP: {combined_ltp:7.2f} | Avg: {final_avg:7.2f} | "
            f"PnL: {pnl:+9.2f} | Remaining: {remaining_qty} qty",
            end='\r'
        )
        
        time.sleep(0.1)
    
    print(f"\n{'='*70}")
    print("🏁 PHASE 2 COMPLETED")
    print(f"{'='*70}\n")


# ============================================================
# TIMED EXECUTION
# ============================================================

_execution_started = False

def start_execution():
    global _execution_started
    if _execution_started:
        return
    _execution_started = True
    print(f"\n🟢 TIMED EXECUTION @ {datetime.now().strftime('%H:%M:%S')}\n")
    _run_timed_strategy()


def _run_timed_strategy():
    total_qty = 0
    current_avg = 0.0
    
    for i, entry in enumerate(ENTRY_PLAN):
        if not wait_until(entry["time"]):
            continue
        
        print(f"\n📍 Entry {i+1}/{len(ENTRY_PLAN)} @ {entry['time']} — {entry['lots']} lots")
        
        # 🔥 BULK PLACEMENT
        result = place_bulk_straddle(CE_TOKEN, PE_TOKEN, entry['lots'], "2")
        placed_lots = result['success_lots']
        
        if placed_lots == 0:
            continue
        
        total_qty += placed_lots * LOT_SIZE
        print(f"✅ {placed_lots} lots placed | Total: {total_qty // LOT_SIZE} lots")
        
        ce_avg, pe_avg = fetch_avg_prices_at(entry["time"])
        current_avg = ce_avg + pe_avg
        
        is_last = (i == len(ENTRY_PLAN) - 1)
        
        if is_last:
            stop_time = (datetime.now() + timedelta(seconds=5)).time()
        else:
            next_dt = datetime.combine(datetime.today(), parse_time_str(ENTRY_PLAN[i + 1]["time"]))
            stop_time = (next_dt - timedelta(seconds=3)).time()
        
        guard_passed = _run_pnl_guard(total_qty, current_avg, stop_time, f"TIMED_{i+1}")
        
        if not guard_passed:
            return
        
        if is_last:
            break
    
    if total_qty == 0:
        return
    
    split_config = load_split_sl_config()
    monitor_final_position_with_split_sl(total_qty, current_avg, split_config)
    print("\n🏁 COMPLETED\n")


# ============================================================
# MAIN
# ============================================================

def main():
    print("\n" + "="*70)
    print("🚀 IMPROVED SPLIT SL LADDER - PRODUCTION")
    print("="*70)
    print(f"CE: {CE_TOKEN}  |  PE: {PE_TOKEN}")
    print(f"Lot Size: {LOT_SIZE}  |  Max Lots/Order: {MAX_LOTS_PER_ORDER}")
    print(f"PnL Guard: {INTERVAL_PNL_GUARD}  |  Force Exit: {FORCE_EXIT_TIME}")
    print("\n🔥 IMPROVEMENTS:")
    print("   1. Balanced distribution (e.g., 6-8-6 instead of 16-2-2)")
    print("   2. Bulk order placement (5 lots at once, not 1+1+1+1+1)")
    print("   3. Sequential force exit (1 lot at a time)")
    print("="*70)
    
    split_config = load_split_sl_config()
    
    print("\n⏳ Checking Redis...")
    for i in range(10):
        if get_ltp(CE_TOKEN) and get_ltp(PE_TOKEN):
            print(f"✅ Redis OK")
            break
        time.sleep(2)
    else:
        print("❌ Redis not ready")
        return
    
    print("\n🟢 Starting Execution...\n")
    start_execution()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Stopped\n")


if __name__ == "__main__":
    main() 
