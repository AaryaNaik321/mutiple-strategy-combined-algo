#!/usr/bin/env python3
"""
Strategy 4 - ATM-Based Split SL Ladder Strategy with MongoDB Crash Recovery
Features:
1. Uses ATM strike from Redis at entry time (like Strategy 2)
2. Token map lookup for CE/PE tokens
3. Dynamic symmetric split SL ladder based on entry_avg + buffer
4. Liquidity-aware chunked square-off (max 26 lots/order)
5. MongoDB crash recovery - resumes monitoring after restart
6. Dedicated Redis channel: strategy4_pnl
"""

import time
import json
import requests
import redis
import pandas as pd
import pytz
import uuid
from datetime import datetime, time as dtime, timedelta
from typing import List, Dict, Tuple, Optional
from pymongo import MongoClient
from redis_store import get_ltp, get_atm 
from token_map_loader import token_map

# ============================================================
# CONFIGURATION
# ============================================================

BASE_REST_URL = "http://192.168.160.10:3344"
REST_SESSION_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MTYyLCJnc2NpZCI6Ik0wNDEiLCJicm9rZXIiOiJNYW55b2ciLCJtZXNzYWdlX3JhdGUiOjk5OSwiaWF0IjoxNzcxNTUzOTk2LCJleHAiOjE3NzE2NDAzOTYsImlzcyI6ImF1dGgwIn0.R_cIHveKRPH1x_Jk2OOz-ipI4UCCahDDyMc4DQ6eZz98fNqAgtmNbTyT-fMCxV5EaM7bffCwk4Jjz006l0zXuYNt7-uqpJaAs2Emik9Mfwcp9mlnm4Cr3EgIYrU7BX3I1ZMXZUb9Y3wL0NeQ_EOKPRJfhoXWUdlWX5YAIMwz0Oi6VlIrcJ9VTDT8NKaIezAiWRX6DlRNaFEzznQJ8D2KtZbVj89RdlGZRsz0rCcGUpfCk7v3TsUwC1qieWlhtAEXQdXvSu-by9wyeu_7l3uck-Kyv6cn7QMDe9adC-T7vlYqnNJfIgugxYh05KCLpNQj9tFGs-Y-i46MeZ1d_VmRu0j95ZvmhuLVCmlSOyCTh7qF8isFV3XfvWJVHWJNxDlBmc7B3mKipTPfME6mwZanZF4fPCoK7slmOmH884TR7gjWPn8x4-AvmkHdMkoPPPEj07XVvGUptvzpmrkSg3IqJIn9j1MXH5labkWuhr34q2VKmGzKeRwric9NCitd_jCH"

STRATEGY_NAME = "STRATEGY_4"

# Entry configuration
ENTRY_PLAN = [
    {"time": "09:16:00", "lots": 5},
    {"time": "09:16:10", "lots": 5},
    {"time": "09:16:20", "lots": 5},
    {"time": "09:16:30", "lots": 5},
]

LOT_SIZE = 65
MAX_LOTS_PER_ORDER = 26

INTERVAL_PNL_GUARD = -31200
FORCE_EXIT_TIME = dtime(15, 25)
TIME_BUFFER_BEFORE_NEXT_ENTRY = 3

# Split SL Configuration
SPLIT_SL_CONFIG = {
    "avg_buffer": 24.0,
    "interval": 1.0,
    "split_per_side": 1
}

UTC = pytz.utc
IST = pytz.timezone("Asia/Kolkata")

MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB = "Algo_trading"
MONGO_COLLECTION_ORDERS = "strategy4_orders"
MONGO_COLLECTION_CONFIG = "split_sl_config"

# ============================================================
# REDIS & MONGODB
# ============================================================

redis_client = redis.Redis(host="localhost", port=6379, decode_responses=True)
REDIS_CHANNEL = "strategy4_pnl"
REDIS_DEPTH_CHANNEL = "STREAM:MARKET_DEPTH"

mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client[MONGO_DB]
orders_collection = mongo_db[MONGO_COLLECTION_ORDERS]
split_sl_collection = mongo_db[MONGO_COLLECTION_CONFIG]

HEADERS = {
    "Authorization": REST_SESSION_TOKEN,
    "Content-Type": "application/json"
}

# ============================================================
# MONGODB OPERATIONS
# ============================================================

def save_position_to_db(position: Dict):
    """Save position to MongoDB"""
    try:
        orders_collection.update_one(
            {"position_id": position["position_id"]},
            {"$set": {
                **position,
                "updated_at": datetime.now(IST)
            }},
            upsert=True
        )
        print(f"💾 Saved position {position['position_id']} to MongoDB")
    except Exception as e:
        print(f"❌ MongoDB save error: {e}")


def update_position_status(position_id: str, status: str, pnl: float = None):
    """Update position status in MongoDB"""
    try:
        update_fields = {
            "status": status,
            "updated_at": datetime.now(IST)
        }
        if pnl is not None:
            update_fields["pnl"] = pnl
        
        orders_collection.update_one(
            {"position_id": position_id},
            {"$set": update_fields}
        )
    except Exception as e:
        print(f"❌ MongoDB update error: {e}")


def load_existing_positions() -> List[Dict]:
    """
    Load existing open positions from MongoDB for crash recovery
    Purely MongoDB-driven - extracts ce_token, pe_token, entry_avg, remaining_qty, executed_levels
    Only loads positions from today, does NOT fetch ATM or resolve tokens
    """
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    try:
        existing_positions = list(orders_collection.find({
            "strategy": STRATEGY_NAME,
            "status": "OPEN",
            "remaining_qty": {"$gt": 0},
            "timestamp": {"$gte": today}
        }).sort("timestamp", 1))

        if existing_positions:
            print(f"\n{'='*70}")
            print(f"🔄 CRASH RECOVERY - Found {len(existing_positions)} open position(s)")
            print(f"{'='*70}")

            for pos in existing_positions:
                print(f"Position ID    : {pos['position_id']}")
                print(f"CE Token       : {pos['ce_token']}")
                print(f"PE Token       : {pos['pe_token']}")
                print(f"Entry Avg      : {pos['entry_avg']:.2f}")
                print(f"Remaining Qty  : {pos['remaining_qty']} ({pos['remaining_qty'] // LOT_SIZE} lots)")
                print(f"Executed Levels: {pos.get('executed_levels', [])}")
                print(f"ATM Strike     : {pos.get('atm_strike', 'N/A')}")
                print(f"{'-'*70}")

            print(f"{'='*70}\n")

        return existing_positions

    except Exception as e:
        print(f"❌ Error loading positions from MongoDB: {e}")
        return []


# ============================================================
# TOKEN MAP & ATM RESOLUTION
# ============================================================

def get_tokens_for_atm(token_map: Dict, entry_time: str) -> Optional[Tuple[str, str, int]]:
    """Get CE and PE tokens for current ATM strike from Redis"""
    atm_strike = get_atm()
    
    if atm_strike is None:
        print(f"❌ [{entry_time}] ATM strike not available in Redis")
        return None
    
    if atm_strike not in token_map:
        print(f"❌ [{entry_time}] ATM strike {atm_strike} not found in token map")
        return None
    
    ce_token, pe_token = token_map[atm_strike]
    
    print(f"✅ [{entry_time}] ATM Strike: {atm_strike}")
    print(f"   CE Token: {ce_token}  |  PE Token: {pe_token}")
    
    return ce_token, pe_token, atm_strike


# ============================================================
# SPLIT SL LADDER ENGINE
# ============================================================

def generate_split_sl_ladder(
    actual_open_lots: int,
    entry_avg: float,
    avg_buffer: float,
    interval: float,
    split_per_side: int
) -> List[Dict]:
    """Generate symmetric SL ladder"""
    if actual_open_lots <= 0:
        return []
    
    center_sl = round(entry_avg + avg_buffer, 2)
    base_levels = []
    
    for i in range(split_per_side, 0, -1):
        base_levels.append(round(center_sl - (i * interval), 2))
    
    base_levels.append(center_sl)
    
    for i in range(1, split_per_side + 1):
        base_levels.append(round(center_sl + (i * interval), 2))
    
    total_base_levels = len(base_levels)
    
    if actual_open_lots <= total_base_levels:
        selected_levels = []
        
        if actual_open_lots % 2 == 1:
            pairs_needed = actual_open_lots // 2
            center_idx = split_per_side
            selected_levels.append(base_levels[center_idx])
            
            for i in range(1, pairs_needed + 1):
                selected_levels.append(base_levels[center_idx - i])
                selected_levels.append(base_levels[center_idx + i])
        else:
            pairs_needed = actual_open_lots // 2
            center_idx = split_per_side
            
            for i in range(1, pairs_needed + 1):
                selected_levels.append(base_levels[center_idx - i])
                selected_levels.append(base_levels[center_idx + i])
        
        return [{"sl": round(level, 2), "lots": 1} for level in sorted(selected_levels)]
    
    lot_distribution = {level: 1 for level in base_levels}
    extra_lots = actual_open_lots - total_base_levels
    center_idx = split_per_side
    center_level = base_levels[center_idx]
    
    if extra_lots % 2 == 1:
        lot_distribution[center_level] += 1
        extra_lots -= 1
    
    pair_idx = 1
    while extra_lots > 0 and pair_idx <= split_per_side:
        lower_level = base_levels[center_idx - pair_idx]
        upper_level = base_levels[center_idx + pair_idx]
        lot_distribution[lower_level] += 1
        lot_distribution[upper_level] += 1
        extra_lots -= 2
        pair_idx += 1
    
    if extra_lots > 0:
        lot_distribution[center_level] += extra_lots
    
    return [
        {"sl": round(level, 2), "lots": lot_distribution[level]}
        for level in sorted(base_levels)
    ]


def print_split_sl_ladder(ladder: List[Dict], entry_avg: float):
    """Print ladder"""
    print(f"\n{'='*70}")
    print(f"📊 SPLIT SL LADDER - STRATEGY 4")
    print(f"{'='*70}")
    
    if not ladder:
        print("  No ladder (0 lots)")
        print(f"{'='*70}\n")
        return
    
    total_lots = sum(e["lots"] for e in ladder)
    weighted_avg = sum(e["sl"] * e["lots"] for e in ladder) / total_lots
    
    print(f"Entry Avg       : {entry_avg:.2f}")
    print(f"Center SL       : {weighted_avg:.2f} (+{weighted_avg - entry_avg:.2f})")
    print(f"")
    print(f"{'SL Level':<15}{'Buffer':<12}{'Lots':<10}{'Cumulative':<15}")
    print(f"{'-'*52}")
    
    cumulative = 0
    for entry in ladder:
        cumulative += entry["lots"]
        buffer = entry["sl"] - entry_avg
        print(f"{entry['sl']:<15.2f}+{buffer:<11.2f}{entry['lots']:<10}{cumulative:<15}")
    
    print(f"{'-'*52}")
    print(f"Total: {total_lots} lot(s)")
    print(f"{'='*70}\n")


def load_split_sl_config() -> Dict:
    """Load config"""
    print(f"✅ Split SL Config:")
    print(f"   avg_buffer: +{SPLIT_SL_CONFIG['avg_buffer']}")
    print(f"   interval: {SPLIT_SL_CONFIG['interval']}")
    print(f"   split_per_side: {SPLIT_SL_CONFIG['split_per_side']}")
    
    try:
        split_sl_collection.update_one(
            {"strategy_name": STRATEGY_NAME},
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
# ORDER PLACEMENT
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
                "strategyName": STRATEGY_NAME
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


def check_order_success(response: dict) -> bool:
    try:
        return response.get("response", {}).get("data", {}).get("ErrorCode") == "0" if response else False
    except:
        return False


def place_single_lot_straddle(ce_token: str, pe_token: str, side: str) -> dict:
    ce_resp = place_single_order(ce_token, LOT_SIZE, side, 1)
    time.sleep(0.2)
    pe_resp = place_single_order(pe_token, LOT_SIZE, side, 1)
    return {"CE": ce_resp, "PE": pe_resp}


def place_n_lots_straddle(ce_token: str, pe_token: str, lots: int, side: str) -> list:
    results = []
    for lot_num in range(1, lots + 1):
        print(f"    Lot {lot_num}/{lots}...")
        results.append(place_single_lot_straddle(ce_token, pe_token, side))
        time.sleep(0.2)
    return results


def count_placed_lots(results: list) -> int:
    return sum(1 for r in results if check_order_success(r["CE"]) and check_order_success(r["PE"]))


def place_bulk_straddle_exit_chunked(ce_token: str, pe_token: str, total_lots: int) -> dict:
    print(f"\n🚀 Chunked Exit: {total_lots} lots")
    
    chunks = []
    remaining = total_lots
    while remaining > 0:
        chunk = min(remaining, MAX_LOTS_PER_ORDER)
        chunks.append(chunk)
        remaining -= chunk
    
    all_results = []
    total_success = 0
    
    for chunk_num, chunk_lots in enumerate(chunks, 1):
        chunk_qty = chunk_lots * LOT_SIZE
        
        try:
            ce_resp = place_single_order(ce_token, chunk_qty, "1", chunk_lots)
            time.sleep(0.1)
            pe_resp = place_single_order(pe_token, chunk_qty, "1", chunk_lots)
            
            result = {"CE": ce_resp, "PE": pe_resp, "lots": chunk_lots}
            all_results.append(result)
            
            if check_order_success(ce_resp) and check_order_success(pe_resp):
                total_success += chunk_lots
            
            if chunk_num < len(chunks):
                time.sleep(0.2)
        except Exception as e:
            all_results.append({"error": str(e), "lots": chunk_lots})
    
    return {
        "total_lots": total_lots,
        "success_lots": total_success,
        "chunks": all_results,
        "full_success": (total_success == total_lots)
    }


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
    
    result = place_bulk_straddle_exit_chunked(ce_token, pe_token, executable_lots)
    return result['full_success']


def square_off_blind(ce_token: str, pe_token: str, total_qty: int, reason: str) -> bool:
    num_lots = total_qty // LOT_SIZE
    print(f"\n🚨 Blind Exit: {reason} | {num_lots} lots")
    
    success = 0
    for lot_num in range(1, num_lots + 1):
        try:
            result = place_single_lot_straddle(ce_token, pe_token, "1")
            if check_order_success(result["CE"]) and check_order_success(result["PE"]):
                success += 1
            time.sleep(0.3)
        except:
            pass
    
    return success == num_lots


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


def fetch_avg_prices_at(ce_token: str, pe_token: str, entry_time_str: str) -> tuple:
    """Fetch avg prices"""
    print(f"    📊 Fetching avg prices...")
    time.sleep(2)
    t = datetime.strptime(entry_time_str, "%H:%M:%S").time()
    s = (datetime.combine(datetime.today(), t) - timedelta(seconds=10)).time()
    e = (datetime.combine(datetime.today(), t) + timedelta(seconds=30)).time()
    
    ce_avg = get_avg_price_from_orderbook(ce_token, "SELL", s, e) or get_ltp(ce_token)
    pe_avg = get_avg_price_from_orderbook(pe_token, "SELL", s, e) or get_ltp(pe_token)
    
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

def _run_pnl_guard(ce_token: str, pe_token: str, current_qty: int, combined_avg: float, stop_time: dtime, label: str, position_id: str) -> bool:
    last_db_update = time.time()
    
    while datetime.now().time() < stop_time:
        ce_ltp = get_ltp(ce_token)
        pe_ltp = get_ltp(pe_token)
        
        if not ce_ltp or not pe_ltp:
            time.sleep(0.5)
            continue
        
        combined_ltp = ce_ltp + pe_ltp
        pnl = round((combined_avg - combined_ltp) * current_qty, 2)
        
        print(f"[{datetime.now().strftime('%H:%M:%S')}] "
              f"LTP: {combined_ltp:7.2f} | Avg: {combined_avg:7.2f} | "
              f"PnL: {pnl:+9.2f} | Guard: {INTERVAL_PNL_GUARD}", end='\r')
        
        # Update MongoDB every 30 seconds
        if time.time() - last_db_update >= 30:
            update_position_status(position_id, "OPEN", pnl)
            last_db_update = time.time()
        
        # Publish to Redis
        try:
            redis_client.publish(REDIS_CHANNEL, json.dumps({
                "strategy": STRATEGY_NAME,
                "phase": label,
                "position_id": position_id,
                "ce_token": ce_token,
                "pe_token": pe_token,
                "ce_ltp": round(ce_ltp, 2),
                "pe_ltp": round(pe_ltp, 2),
                "combined_ltp": round(combined_ltp, 2),
                "avg_price": round(combined_avg, 2),
                "pnl": pnl,
                "pnl_guard": INTERVAL_PNL_GUARD,
                "qty": current_qty,
                "timestamp": datetime.now(IST).isoformat()
            }))
        except:
            pass
        
        if pnl <= INTERVAL_PNL_GUARD:
            print(f"\n\n🚨 PNL GUARD HIT [{label}]")
            print(f"   PnL: {pnl:.2f} <= {INTERVAL_PNL_GUARD}")
            square_off_liquidity_aware(ce_token, pe_token, current_qty, label)
            # Update MongoDB immediately after exit
            update_position_status(position_id, "CLOSED_PNL_GUARD", pnl)
            return False
        
        time.sleep(0.3)
    
    return True


# ============================================================
# PHASE 2: SPLIT SL LADDER WITH MONGODB
# ============================================================

def monitor_final_position_with_split_sl(ce_token: str, pe_token: str, total_qty: int, final_avg: float, split_config: Dict, position_id: str, executed_levels_from_db: set = None):
    """Monitor with split SL ladder and MongoDB persistence"""
    
    print(f"\n{'='*70}")
    print(f"🟢 PHASE 2: SPLIT SL LADDER - STRATEGY 4")
    print(f"{'='*70}")
    print(f"Position ID     : {position_id}")
    print(f"CE Token        : {ce_token}")
    print(f"PE Token        : {pe_token}")
    print(f"Total Qty       : {total_qty} ({total_qty // LOT_SIZE} lots)")
    print(f"Entry Avg       : {final_avg:.2f}")
    print(f"Force Exit Time : {FORCE_EXIT_TIME}")
    print(f"{'='*70}")
    
    remaining_qty = total_qty
    executed_levels = executed_levels_from_db if executed_levels_from_db else set()
    last_db_update = time.time()
    
    ladder = generate_split_sl_ladder(
        actual_open_lots=remaining_qty // LOT_SIZE,
        entry_avg=final_avg,
        avg_buffer=split_config['avg_buffer'],
        interval=split_config['interval'],
        split_per_side=split_config['split_per_side']
    )
    
    print_split_sl_ladder(ladder, final_avg)
    
    while remaining_qty > 0:
        if datetime.now().time() >= FORCE_EXIT_TIME:
            print(f"\n⏰ FORCE EXIT @ {datetime.now().strftime('%H:%M:%S')}")
            
            ce_ltp = get_ltp(ce_token)
            pe_ltp = get_ltp(pe_token)
            
            if ce_ltp and pe_ltp:
                combined_ltp = ce_ltp + pe_ltp
                pnl = round((final_avg - combined_ltp) * remaining_qty, 2)
                print(f"   Entry: {final_avg:.2f} | LTP: {combined_ltp:.2f} | PnL: ₹{pnl:+,.2f}")
            
            square_off_liquidity_aware(ce_token, pe_token, remaining_qty, "FORCE_EXIT")
            update_position_status(position_id, "CLOSED_FORCE_EXIT", pnl)
            break
        
        ce_ltp = get_ltp(ce_token)
        pe_ltp = get_ltp(pe_token)
        
        if not ce_ltp or not pe_ltp:
            time.sleep(0.1)
            continue
        
        combined_ltp = ce_ltp + pe_ltp
        pnl = round((final_avg - combined_ltp) * remaining_qty, 2)
        
        # Update MongoDB every 30 seconds
        if time.time() - last_db_update >= 30:
            orders_collection.update_one(
                {"position_id": position_id},
                {"$set": {
                    "pnl": pnl,
                    "remaining_qty": remaining_qty,
                    "executed_levels": list(executed_levels),
                    "updated_at": datetime.now(IST)
                }}
            )
            last_db_update = time.time()
        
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
            
            exit_qty = lots_to_exit * LOT_SIZE
            success = square_off_liquidity_aware(ce_token, pe_token, exit_qty, f"SL_{level_hit:.2f}")
            
            if success:
                executed_levels.add(level_hit)
                remaining_qty -= exit_qty
                remaining_lots = remaining_qty // LOT_SIZE
                
                # Update MongoDB immediately after exit - ensure all fields are updated
                orders_collection.update_one(
                    {"position_id": position_id},
                    {"$set": {
                        "remaining_qty": remaining_qty,
                        "executed_levels": list(executed_levels),
                        "pnl": pnl,
                        "status": "CLOSED_SL_COMPLETE" if remaining_qty == 0 else "OPEN",
                        "updated_at": datetime.now(IST)
                    }}
                )
                
                print(f"\n✅ Exit Complete")
                print(f"   Executed Levels: {sorted(executed_levels)}")
                print(f"   Remaining: {remaining_lots} lot(s)")
                
                if remaining_qty == 0:
                    print(f"\n✅ ALL LOTS EXITED\n")
                    break
                
                print(f"\n🔄 Regenerating ladder for {remaining_lots} lot(s)...")
                ladder = generate_split_sl_ladder(
                    actual_open_lots=remaining_lots,
                    entry_avg=final_avg,
                    avg_buffer=split_config['avg_buffer'],
                    interval=split_config['interval'],
                    split_per_side=split_config['split_per_side']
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
# MAIN STRATEGY EXECUTION
# ============================================================

def run_strategy_4(token_map: Dict):
    """Main strategy with crash recovery"""
    
    print("\n" + "="*70)
    print("🚀 STRATEGY 4 - ATM-BASED SPLIT SL LADDER WITH CRASH RECOVERY")
    print("="*70)
    print(f"Strategy: {STRATEGY_NAME}")
    print(f"MongoDB: {MONGO_DB}.{MONGO_COLLECTION_ORDERS}")
    print(f"Redis Channel: {REDIS_CHANNEL}")
    print("="*70)
    
    if not token_map:
        print("❌ Token map empty")
        return
    
    # Load split SL config
    split_config = load_split_sl_config()
    
    # Check Redis
    print("\n⏳ Checking Redis...")
    for i in range(10):
        atm = get_atm()
        if atm:
            print(f"✅ Redis OK | ATM: {atm}")
            break
        time.sleep(2)
    else:
        print("❌ Redis not ready")
        return
    
    # 🔥 CRASH RECOVERY: Purely MongoDB-driven recovery
    existing_positions = load_existing_positions()

    if existing_positions:
        print("🔄 Resuming monitoring of existing positions...")
        print("   Recovery is MongoDB-driven - using stored tokens only\n")

        for pos in existing_positions:
            # Extract all data directly from MongoDB - NO ATM resolution, NO token map lookup
            ce_token = pos['ce_token']
            pe_token = pos['pe_token']
            entry_avg = pos['entry_avg']
            remaining_qty = pos['remaining_qty']
            position_id = pos['position_id']
            executed_levels = set(pos.get('executed_levels', []))

            print(f"\n📍 Resuming Position: {position_id}")
            print(f"   CE Token: {ce_token}  |  PE Token: {pe_token}")
            print(f"   Entry Avg: {entry_avg:.2f}")
            print(f"   Remaining: {remaining_qty // LOT_SIZE} lots")
            print(f"   Executed Levels: {sorted(executed_levels)}")

            # Directly resume monitoring with stored tokens
            monitor_final_position_with_split_sl(
                ce_token, pe_token,
                remaining_qty, entry_avg,
                split_config, position_id,
                executed_levels
            )

        print("\n✅ All recovered positions completed\n")
        return
    
    # No existing positions - start fresh
    print("\n🟢 Starting Fresh Execution...\n")
    
    total_qty = 0
    current_avg = 0.0
    ce_token = None
    pe_token = None
    position_id = str(uuid.uuid4())
    
    for i, entry in enumerate(ENTRY_PLAN):
        if not wait_until(entry["time"]):
            print(f"⏭️ Skipping {i+1} @ {entry['time']}")
            continue
        
        print(f"\n{'='*70}")
        print(f"📍 ENTRY {i+1}/{len(ENTRY_PLAN)} @ {entry['time']} — {entry['lots']} lots")
        print(f"{'='*70}")
        
        # Get tokens from ATM
        tokens_result = get_tokens_for_atm(token_map, entry["time"])
        
        if tokens_result is None:
            print(f"❌ No tokens - skipping")
            continue
        
        ce_token, pe_token, atm_strike = tokens_result
        
        # Place orders
        results = place_n_lots_straddle(ce_token, pe_token, entry['lots'], "2")
        placed_lots = count_placed_lots(results)
        
        if placed_lots == 0:
            print(f"❌ No lots placed")
            continue
        
        total_qty += placed_lots * LOT_SIZE
        print(f"✅ {placed_lots} lots | Total: {total_qty // LOT_SIZE} lots")
        
        # Fetch avg prices
        ce_avg, pe_avg = fetch_avg_prices_at(ce_token, pe_token, entry["time"])
        current_avg = ce_avg + pe_avg
        
        print(f"📊 Combined Avg: {current_avg:.2f}")
        
        # 🔥 Save to MongoDB after first entry
        if i == 0:
            position_data = {
                "position_id": position_id,
                "strategy": STRATEGY_NAME,
                "ce_token": ce_token,
                "pe_token": pe_token,
                "atm_strike": atm_strike,
                "entry_avg": current_avg,
                "total_qty": total_qty,
                "remaining_qty": total_qty,
                "executed_levels": [],
                "pnl": 0.0,
                "status": "OPEN",
                "timestamp": datetime.now(IST),
                "updated_at": datetime.now(IST)
            }
            save_position_to_db(position_data)
        else:
            # Update existing position
            orders_collection.update_one(
                {"position_id": position_id},
                {"$set": {
                    "total_qty": total_qty,
                    "remaining_qty": total_qty,
                    "entry_avg": current_avg,
                    "updated_at": datetime.now(IST)
                }}
            )
        
        is_last = (i == len(ENTRY_PLAN) - 1)
        
        if is_last:
            stop_time = (datetime.now() + timedelta(seconds=5)).time()
        else:
            next_dt = datetime.combine(datetime.today(), parse_time_str(ENTRY_PLAN[i + 1]["time"]))
            stop_time = (next_dt - timedelta(seconds=TIME_BUFFER_BEFORE_NEXT_ENTRY)).time()
        
        guard_passed = _run_pnl_guard(ce_token, pe_token, total_qty, current_avg, stop_time, f"TIMED_{i+1}", position_id)
        
        if not guard_passed:
            print("\n🛑 STOPPED")
            return
        
        if is_last:
            break
    
    if total_qty == 0:
        print("\n❌ No lots placed")
        return
    
    # Phase 2
    split_config = load_split_sl_config()
    monitor_final_position_with_split_sl(ce_token, pe_token, total_qty, current_avg, split_config, position_id)
    print("\n🏁 COMPLETED\n")


# ============================================================
# MAIN
# ============================================================

def main():
    """Entry point"""
    try:
        run_strategy_4(token_map)
    except KeyboardInterrupt:
        print("\n🛑 Stopped\n")
    except Exception as e:
        print(f"\n❌ Error: {e}\n")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()