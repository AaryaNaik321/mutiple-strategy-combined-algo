# redis_store.py
import redis
import json
import time
from datetime import datetime

# Redis connection with error handling
def get_redis_connection():
    """Get Redis connection with retry logic"""
    global r
    max_retries = 3
    for attempt in range(max_retries):
        try:
            r = redis.Redis(host="localhost", port=6379, decode_responses=True, socket_timeout=5, socket_connect_timeout=5)
            r.ping()  # Test connection
            return r
        except redis.ConnectionError as e:
            print(f"Redis connection attempt {attempt + 1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            continue
        except Exception as e:
            print(f"Redis error: {e}")
            if attempt < max_retries - 1:
                time.sleep(1)
            continue
    print("Failed to connect to Redis after all retries")
    return None

r = get_redis_connection()
# we have upated code and added many new method that are related to the sub/pub
# ================= CHANNEL NAMES =================
# CHANNELS ARE USED TO PUBLISH AND SUBSCRIBE TO THE DATA 
CH_INDEX = "STREAM:INDEX"
CH_LTP = "STREAM:LTP"
CH_PNL = "STREAM:PNL"
CH_GLOBAL = "STREAM:GLOBAL"
CH_COMBINED = "STREAM:COMBINED_LTP"   # ✅ NEW
CH_STRATEGY1 = "STREAM:STRATEGY1"
CH_TRADE_PNL = "STREAM:TRADE_PNL" # ✅ NEW
CH_MARKET_DEPTH = "STREAM:MARKET_DEPTH"  # ✅ NEW - Market Depth Channel

# ================= PRICE CACHE =================

def set_ltp(token: str, ltp: float):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot set LTP")
            return

        r.hset("LTP", token, ltp)

        r.publish(CH_LTP, json.dumps({
            "token": token,
            "ltp": ltp,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error setting LTP for token {token}: {e}")
        # Try to reconnect
        r = get_redis_connection()


def set_index_ltp(ltp: float):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot set index LTP")
            return

        r.set("INDEX_LTP", ltp)

        r.publish(CH_INDEX, json.dumps({
            "index": "NIFTY",
            "ltp": ltp,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error setting index LTP: {e}")
        # Try to reconnect
        r = get_redis_connection()


def get_ltp(token: str):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot get LTP")
            return None

        val = r.hget("LTP", token)
        return float(val) if val else None
    except Exception as e:
        print(f"Error getting LTP for token {token}: {e}")
        return None


def get_index_ltp():
    global r
    try:
        if r is None:
            print("Redis not connected - cannot get index LTP")
            return None

        val = r.get("INDEX_LTP")
        return float(val) if val else None
    except Exception as e:
        print(f"Error getting index LTP: {e}")
        return None


# ================= ATM =================

def set_atm(atm: int):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot set ATM")
            return

        r.set("ATM_STRIKE", atm)
    except Exception as e:
        print(f"Error setting ATM: {e}")


def get_atm():
    global r
    try:
        if r is None:
            print("Redis not connected - cannot get ATM")
            return None

        val = r.get("ATM_STRIKE")
        return int(val) if val else None
    except Exception as e:
        print(f"Error getting ATM: {e}")
        return None


# ================= MARKET DEPTH =================
# 🔥 NEW FUNCTION FOR MARKET DEPTH PUBLISHING

def publish_market_depth(token: str, level2: list, ltp: float = None):
    """
    Publish raw market depth (level2) to Redis channel
    
    Args:
        token: Option token
        level2: Raw level2 array from Apollo WebSocket
        ltp: Last traded price (optional)
    
    Published to: STREAM:MARKET_DEPTH
    
    Payload format:
    {
        "token": "<option_token>",
        "level2": <raw level2 array>,
        "LTP": <price>,
        "ts": "<UTC timestamp>"
    }
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish market depth")
            return

        payload = {
            "token": token,
            "level2": level2,
            "LTP": ltp,
            "ts": datetime.now().isoformat()
        }
        
        # Publish to dedicated market depth channel
        r.publish(CH_MARKET_DEPTH, json.dumps(payload))
        
    except Exception as e:
        print(f"Error publishing market depth for {token}: {e}")
        # Try to reconnect
        r = get_redis_connection()


# ================= COMBINED LTP STREAM =================
# 🔥 USED BY STRATEGY

def publish_combined_ltp(
    trade_id: str,
    ce_token: str,
    pe_token: str,
    ce_ltp: float,
    pe_ltp: float
):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish combined LTP")
            return

        combined = ce_ltp + pe_ltp

        r.publish(CH_COMBINED, json.dumps({
            "trade_id": trade_id,
            "ce_token": ce_token,
            "pe_token": pe_token,
            "ce_ltp": ce_ltp,
            "pe_ltp": pe_ltp,
            "combined_ltp": combined,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error publishing combined LTP for trade {trade_id}: {e}")
        # Try to reconnect
        r = get_redis_connection()


# ================= PNL STREAM =================

def publish_trade_pnl(trade_id: str, ce, pe, ce_ltp, pe_ltp, pnl):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish trade PnL")
            return

        r.publish(CH_PNL, json.dumps({
            "trade_id": trade_id,
            "ce": ce,
            "pe": pe,
            "ce_ltp": ce_ltp,
            "pe_ltp": pe_ltp,
            "combined_ltp": ce_ltp + pe_ltp,
            "pnl": pnl,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error publishing trade PnL for trade {trade_id}: {e}")
        # Try to reconnect
        r = get_redis_connection()


def publish_global_pnl(global_pnl: float):
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish global PnL")
            return

        r.publish(CH_GLOBAL, json.dumps({
            "global_pnl": global_pnl,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error publishing global PnL: {e}")
        # Try to reconnect
        r = get_redis_connection()

# ================= LTP DEPTH STORAGE =================

def set_ltp_depth(token: str, depth_data: dict):
    """
    Store LTP + DEPTH data in Redis with key LTP_DEPTH:{token}
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot set LTP depth")
            return

        key = f"LTP_DEPTH:{token}"
        r.set(key, json.dumps({
            **depth_data,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error setting LTP depth for token {token}: {e}")

def get_ltp_depth(token: str):
    """
    Retrieve LTP + DEPTH data from Redis
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot get LTP depth")
            return None

        key = f"LTP_DEPTH:{token}"
        val = r.get(key)
        return json.loads(val) if val else None
    except Exception as e:
        print(f"Error getting LTP depth for token {token}: {e}")
        return None

# ================= STRATEGY1 STREAMS =================

CH_STRATEGY1_PNL = "SUBSCRIBE STREAM:PNL_STRATEGY1"  # Updated to match user requirement
CH_STRATEGY1_COMBINED = "STREAM:STRATEGY1_COMBINED_LTP"

def publish_strategy1_pnl(
    strategy_id: str,
    avg_price: float,
    combined_ltp: float,
    pnl: float,
    remaining_qty: int
):
    """
    Publishes Strategy-1 PnL data
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish Strategy-1 PnL")
            return

        r.publish(CH_STRATEGY1_PNL, json.dumps({
            "strategy_id": strategy_id,
            "avg_price": round(avg_price, 2),
            "combined_ltp": round(combined_ltp, 2),
            "pnl": round(pnl, 2),
            "remaining_qty": remaining_qty,
            "ts": datetime.now().isoformat()
        }))
        print(f"[REDIS] Published Strategy-1 PnL: {strategy_id} | PnL: Rs.{round(pnl, 2):.2f}")
    except Exception as e:
        print(f"Error publishing Strategy-1 PnL for {strategy_id}: {e}")
        # Try to reconnect
        r = get_redis_connection()

def publish_strategy1_combined_ltp(strategy_id: str, combined_ltp: float):
    """
    Publishes Strategy-1 combined LTP data
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish Strategy-1 combined LTP")
            return

        r.publish(CH_STRATEGY1_COMBINED, json.dumps({
            "strategy_id": strategy_id,
            "combined_ltp": round(combined_ltp, 2),
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error publishing Strategy-1 combined LTP for {strategy_id}: {e}")
        # Try to reconnect
        r = get_redis_connection()

# ================= REDIS HEALTH CHECK =================

def check_redis_connection():
    """
    Check if Redis connection is healthy
    Returns True if connected, False otherwise
    """
    try:
        if r is None:
            return False
        r.ping()
        return True
    except Exception as e:
        print(f"Redis connection check failed: {e}")
        return False

def reconnect_redis():
    """
    Force reconnection to Redis
    """
    print("Attempting to reconnect to Redis...")
    global r
    r = get_redis_connection()
    if r is not None:
        print("Redis reconnected successfully")
        return True
    else:
        print("Redis reconnection failed")
        return False

# ================= LEGACY STRATEGY1 STATE (DEPRECATED) =================
def publish_strategy1_state(payload: dict):
    """
    Publishes live state of Strategy-1 (legacy function)
    """
    global r
    try:
        if r is None:
            print("Redis not connected - cannot publish Strategy-1 state")
            return

        r.publish(CH_STRATEGY1, json.dumps({
            **payload,
            "ts": datetime.now().isoformat()
        }))
    except Exception as e:
        print(f"Error publishing Strategy-1 state: {e}")
        # Try to reconnect
        r = get_redis_connection()