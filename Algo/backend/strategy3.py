
# import time
# import uuid
# import threading
# import json
# import winsound
# from datetime import datetime, time as dtime

# import redis
# from pymongo import MongoClient

# from redis_store import get_ltp
# from order import place_single_order
# from token_map_loader import token_map

# # ================= CONFIG =================

# STRATEGY = "STRATEGY_3"

# ENTRY_TIMES = [
#     dtime(9, 20),
#     dtime(9, 35),
#     dtime(9, 50),
#     dtime(10, 5),
#     dtime(10, 20),
#     dtime(10, 35),
#     dtime(10, 50),
#     dtime(11, 5),
#     dtime(11, 20),
#     dtime(11, 35),
#     dtime(11, 50),
#     dtime(12, 5),
#     dtime(12, 20),
#     dtime(12, 35),
#     dtime(12, 50),
#     dtime(13, 5),
#     dtime(13, 20),
#     dtime(13, 35),
#     dtime(13, 50),
#     dtime(14, 5),
#     dtime(14, 20),
#     dtime(14, 35),
#     dtime(14, 50),
#     dtime(15, 5)
# ]

# FORCE_EXIT_TIME = dtime(15, 15)

# PREMIUM_THRESHOLD = 80.0
# SL_PERCENT = 0.30  # 10% SL

# TRADE_SYMBOL = "NIFTY"
# LOT_SIZE = 65
# LOTS = 1  # Now supports lot-wise SL
# QTY = LOT_SIZE * LOTS

# SELL = "2"
# BUY = "1"

# # ================= REDIS =================

# redis_client = redis.Redis(
#     host="localhost",
#     port=6379,
#     decode_responses=True
# )

# REDIS_CHANNEL = "STREAM:PREMUIM"

# # ================= DATABASE =================

# mongo = MongoClient("localhost", 27017)
# db = mongo["Algo_trading"]
# ORDERS = db["orders_strategy_3"]

# # ================= TIME HELPERS =================

# def now_time():
#     return datetime.now().time()

# def wait_until(t: dtime):
#     while now_time() < t:
#         time.sleep(0.5)

# # ================= SL & TARGET POINT GENERATION =================

# def generate_sl_points(base_sl: float, lots: int) -> list:
#     """
#     Generate staggered SL points based on number of lots
    
#     Args:
#         base_sl: Base SL points calculated as (entry/2) * SL_PERCENT
#         lots: Number of lots
    
#     Returns:
#         List of SL points (distances, not prices)
#     """
#     if lots == 1:
#         return [base_sl]
#     elif lots == 2:
#         return [base_sl - 1, base_sl]
#     elif lots == 3:
#         return [base_sl - 1, base_sl, base_sl + 1]
#     else:
#         # For lots > 3, use uniform base_sl (no widening beyond ±1)
#         return [base_sl] * lots

# def generate_target_points(base_sl: float, lots: int) -> list:
#     """
#     Generate staggered TARGET points (mirror of SL logic)
    
#     Args:
#         base_sl: Base SL points (same as used for SL calculation)
#         lots: Number of lots
    
#     Returns:
#         List of TARGET points (distances, not prices)
#     """
#     if lots == 1:
#         return [base_sl]
#     elif lots == 2:
#         return [base_sl - 1, base_sl]
#     elif lots == 3:
#         return [base_sl - 1, base_sl, base_sl + 1]
#     else:
#         # For lots > 3, use uniform base_sl (no widening beyond ±1)
#         return [base_sl] * lots

# # ================= STRIKE SELECTION =================

# def select_best_strikes(token_map):
#     best_ce, best_pe = None, None

#     for strike, (ce, pe) in token_map.items():
#         ce_ltp = get_ltp(ce)
#         pe_ltp = get_ltp(pe)

#         if ce_ltp and ce_ltp < PREMIUM_THRESHOLD:
#             if not best_ce or ce_ltp > best_ce["ltp"]:
#                 best_ce = {"token": ce, "ltp": ce_ltp}

#         if pe_ltp and pe_ltp < PREMIUM_THRESHOLD:
#             if not best_pe or pe_ltp > best_pe["ltp"]:
#                 best_pe = {"token": pe, "ltp": pe_ltp}

#     return best_ce, best_pe

# # ================= TRADE MANAGER =================

# class TradeManager:
#     def __init__(self):
#         self.trades = {}
#         self.lock = threading.Lock()

#     def add(self, trade):
#         with self.lock:
#             self.trades[trade["trade_id"]] = trade

#         threading.Thread(
#             target=self.monitor_trade,
#             args=(trade,),
#             daemon=True
#         ).start()

#     def remove(self, trade_id):
#         with self.lock:
#             self.trades.pop(trade_id, None)

#     # ================= MONITOR =================

#     def monitor_trade(self, trade):
#         tid = trade["trade_id"]
        
#         print(f"\n🎯 Monitor Started for {tid}")
#         print(f"   CE: Token={trade['ce']['token']}, Entry={trade['ce']['entry']:.2f}")
#         print(f"   CE SL Levels: {[f'{sl:.2f}' for sl in trade['ce']['sl_levels']]}")
#         print(f"   CE Target Levels: {[f'{tp:.2f}' for tp in trade['ce']['target_levels']]}")
#         print(f"   PE: Token={trade['pe']['token']}, Entry={trade['pe']['entry']:.2f}")
#         print(f"   PE SL Levels: {[f'{sl:.2f}' for sl in trade['pe']['sl_levels']]}")
#         print(f"   PE Target Levels: {[f'{tp:.2f}' for tp in trade['pe']['target_levels']]}")

#         while tid in self.trades:
#             ce = trade["ce"]
#             pe = trade["pe"]

#             # Get LTPs with validation
#             ce_ltp = None
#             pe_ltp = None
            
#             ce_active = ce["sl_hit_count"] < LOTS and ce["target_hit_count"] < LOTS
#             pe_active = pe["sl_hit_count"] < LOTS and pe["target_hit_count"] < LOTS
            
#             if ce_active:
#                 ce_ltp = get_ltp(ce["token"])
#                 if ce_ltp is not None:
#                     ce_ltp = float(ce_ltp)
            
#             if pe_active:
#                 pe_ltp = get_ltp(pe["token"])
#                 if pe_ltp is not None:
#                     pe_ltp = float(pe_ltp)

#             # ---------- CE MONITORING ----------
#             if ce_ltp and ce_active:
#                 # Calculate PNL for remaining lots
#                 remaining_lots = LOTS - max(ce["sl_hit_count"], ce["target_hit_count"])
#                 ce["pnl"] = round((ce["entry"] - ce_ltp) * remaining_lots * LOT_SIZE, 2)
                
#                 # Get current active SL and Target levels
#                 active_sl = ce["sl_levels"][ce["sl_hit_count"]]
#                 active_target = ce["target_levels"][ce["target_hit_count"]]
                
#                 # Check SL hit
#                 sl_hit = ce_ltp >= active_sl
                
#                 # Check target hit
#                 target_hit = ce_ltp <= active_target
                
#                 if sl_hit:
#                     print(f"\n🧨 CE SL HIT! (Lot {ce['sl_hit_count'] + 1}/{LOTS})")
#                     print(f"   LTP: {ce_ltp:.2f} | SL: {active_sl:.2f}")
                    
#                     try:
#                         # Exit exactly 1 lot
#                         place_single_order(
#                             gtoken=ce["token"],
#                             side=BUY,
#                             strategy=STRATEGY,
#                             trade_symbol=TRADE_SYMBOL,
#                             lots=1,
#                             qty=LOT_SIZE
#                         )
                        
#                         # Increment SL hit count (move to next SL level)
#                         ce["sl_hit_count"] += 1
#                         ce["exit_prices"].append(ce_ltp)
#                         ce["exit_times"].append(datetime.utcnow())
                        
#                         print(f"   ✅ CE Buy order placed (1 lot at SL)")
#                         print(f"   Remaining CE lots: {LOTS - max(ce['sl_hit_count'], ce['target_hit_count'])}")
#                         winsound.Beep(1000, 300)
                        
#                     except Exception as e:
#                         print(f"   ❌ CE order failed: {e}")
                
#                 elif target_hit:
#                     print(f"\n🎯 CE TARGET HIT! (Lot {ce['target_hit_count'] + 1}/{LOTS})")
#                     print(f"   LTP: {ce_ltp:.2f} | Target: {active_target:.2f}")
                    
#                     try:
#                         # Exit exactly 1 lot at target
#                         place_single_order(
#                             gtoken=ce["token"],
#                             side=BUY,
#                             strategy=STRATEGY,
#                             trade_symbol=TRADE_SYMBOL,
#                             lots=1,
#                             qty=LOT_SIZE
#                         )
                        
#                         # Increment target hit count (move to next target level)
#                         ce["target_hit_count"] += 1
#                         ce["exit_prices"].append(ce_ltp)
#                         ce["exit_times"].append(datetime.utcnow())
                        
#                         print(f"   ✅ CE Buy order placed (1 lot at TARGET)")
#                         print(f"   Remaining CE lots: {LOTS - max(ce['sl_hit_count'], ce['target_hit_count'])}")
#                         winsound.Beep(1500, 300)
                        
#                     except Exception as e:
#                         print(f"   ❌ CE order failed: {e}")

#             # ---------- PE MONITORING ----------
#             if pe_ltp and pe_active:
#                 # Calculate PNL for remaining lots
#                 remaining_lots = LOTS - max(pe["sl_hit_count"], pe["target_hit_count"])
#                 pe["pnl"] = round((pe["entry"] - pe_ltp) * remaining_lots * LOT_SIZE, 2)
                
#                 # Get current active SL and Target levels
#                 active_sl = pe["sl_levels"][pe["sl_hit_count"]]
#                 active_target = pe["target_levels"][pe["target_hit_count"]]
                
#                 # Check SL hit
#                 sl_hit = pe_ltp >= active_sl
                
#                 # Check target hit
#                 target_hit = pe_ltp <= active_target
                
#                 if sl_hit:
#                     print(f"\n🧨 PE SL HIT! (Lot {pe['sl_hit_count'] + 1}/{LOTS})")
#                     print(f"   LTP: {pe_ltp:.2f} | SL: {active_sl:.2f}")
                    
#                     try:
#                         # Exit exactly 1 lot
#                         place_single_order(
#                             gtoken=pe["token"],
#                             side=BUY,
#                             strategy=STRATEGY,
#                             trade_symbol=TRADE_SYMBOL,
#                             lots=1,
#                             qty=LOT_SIZE
#                         )
                        
#                         # Increment SL hit count (move to next SL level)
#                         pe["sl_hit_count"] += 1
#                         pe["exit_prices"].append(pe_ltp)
#                         pe["exit_times"].append(datetime.utcnow())
                        
#                         print(f"   ✅ PE Buy order placed (1 lot at SL)")
#                         print(f"   Remaining PE lots: {LOTS - max(pe['sl_hit_count'], pe['target_hit_count'])}")
#                         winsound.Beep(1000, 300)
                        
#                     except Exception as e:
#                         print(f"   ❌ PE order failed: {e}")
                
#                 elif target_hit:
#                     print(f"\n🎯 PE TARGET HIT! (Lot {pe['target_hit_count'] + 1}/{LOTS})")
#                     print(f"   LTP: {pe_ltp:.2f} | Target: {active_target:.2f}")
                    
#                     try:
#                         # Exit exactly 1 lot at target
#                         place_single_order(
#                             gtoken=pe["token"],
#                             side=BUY,
#                             strategy=STRATEGY,
#                             trade_symbol=TRADE_SYMBOL,
#                             lots=1,
#                             qty=LOT_SIZE
#                         )
                        
#                         # Increment target hit count (move to next target level)
#                         pe["target_hit_count"] += 1
#                         pe["exit_prices"].append(pe_ltp)
#                         pe["exit_times"].append(datetime.utcnow())
                        
#                         print(f"   ✅ PE Buy order placed (1 lot at TARGET)")
#                         print(f"   Remaining PE lots: {LOTS - max(pe['sl_hit_count'], pe['target_hit_count'])}")
#                         winsound.Beep(1500, 300)
                        
#                     except Exception as e:
#                         print(f"   ❌ PE order failed: {e}")

#             # Calculate combined metrics
#             combined = (ce_ltp or 0) + (pe_ltp or 0)
#             total_pnl = ce.get("pnl", 0) + pe.get("pnl", 0)
            
#             # Calculate status
#             ce_done = max(ce["sl_hit_count"], ce["target_hit_count"]) >= LOTS
#             pe_done = max(pe["sl_hit_count"], pe["target_hit_count"]) >= LOTS

#             # ---------- REDIS STREAM ----------
#             redis_client.publish(
#                 REDIS_CHANNEL,
#                 json.dumps({
#                     "strategy": STRATEGY,
#                     "trade_id": tid,
#                     "ce_token": ce["token"],
#                     "pe_token": pe["token"],
#                     "ce_ltp": ce_ltp,
#                     "pe_ltp": pe_ltp,
#                     "ce_pnl": ce.get("pnl", 0),
#                     "pe_pnl": pe.get("pnl", 0),
#                     "ce_lots_remaining": LOTS - max(ce["sl_hit_count"], ce["target_hit_count"]),
#                     "pe_lots_remaining": LOTS - max(pe["sl_hit_count"], pe["target_hit_count"]),
#                     "ce_active_sl": ce["sl_levels"][ce["sl_hit_count"]] if not ce_done else None,
#                     "pe_active_sl": pe["sl_levels"][pe["sl_hit_count"]] if not pe_done else None,
#                     "ce_active_target": ce["target_levels"][ce["target_hit_count"]] if not ce_done else None,
#                     "pe_active_target": pe["target_levels"][pe["target_hit_count"]] if not pe_done else None,
#                     "combined_premium": round(combined, 2),
#                     "pnl": round(total_pnl, 2),
#                     "qty": QTY,
#                     "ts": datetime.utcnow().isoformat()
#                 })
#             )

#             # ---------- FINALIZE ----------
#             if ce_done and pe_done:
#                 trade["status"] = "CLOSED"
#                 trade["final_pnl"] = round(total_pnl, 2)
#                 trade["closed_at"] = datetime.utcnow()
                
#                 print(f"\n✅ Trade {tid} COMPLETED")
#                 print(f"   CE: All {LOTS} lots exited | SL Hits: {ce['sl_hit_count']} | Target Hits: {ce['target_hit_count']} | PNL: {ce.get('pnl', 0):.2f}")
#                 print(f"   PE: All {LOTS} lots exited | SL Hits: {pe['sl_hit_count']} | Target Hits: {pe['target_hit_count']} | PNL: {pe.get('pnl', 0):.2f}")
#                 print(f"   Total PNL: {trade['final_pnl']:.2f}")
                
#                 ORDERS.update_one({"trade_id": tid}, {"$set": trade})
#                 self.remove(tid)
#                 return

#             time.sleep(1)

#     def force_exit_all(self):
#         print("\n⏰ FORCE EXIT ALL POSITIONS")

#         for trade in list(self.trades.values()):
#             tid = trade["trade_id"]
#             print(f"\n📌 Force exiting {tid}")
            
#             for leg_name in ("ce", "pe"):
#                 leg = trade[leg_name]
#                 remaining_lots = LOTS - max(leg["sl_hit_count"], leg["target_hit_count"])
                
#                 if remaining_lots > 0:
#                     ltp = get_ltp(leg["token"])
#                     print(f"   Closing {leg_name.upper()}: Token={leg['token']}, Remaining Lots={remaining_lots}, LTP={ltp}")
                    
#                     try:
#                         place_single_order(
#                             gtoken=leg["token"],
#                             side=BUY,
#                             strategy=STRATEGY,
#                             trade_symbol=TRADE_SYMBOL,
#                             lots=remaining_lots,
#                             qty=remaining_lots * LOT_SIZE
#                         )
                        
#                         leg["sl_hit_count"] = LOTS
#                         leg["target_hit_count"] = LOTS
#                         leg["status"] = "CLOSED_FORCE"
#                         leg["exit_prices"].append(ltp)
#                         leg["exit_times"].append(datetime.utcnow())
                        
#                         if ltp:
#                             leg["pnl"] = round((leg["entry"] - ltp) * remaining_lots * LOT_SIZE, 2)
                        
#                         print(f"   ✅ {leg_name.upper()} closed ({remaining_lots} lots)")
#                     except Exception as e:
#                         print(f"   ❌ {leg_name.upper()} exit failed: {e}")

#             trade["status"] = "CLOSED_FORCE"
#             trade["closed_at"] = datetime.utcnow()
            
#             total_pnl = trade["ce"].get("pnl", 0) + trade["pe"].get("pnl", 0)
#             trade["final_pnl"] = round(total_pnl, 2)
            
#             ORDERS.update_one({"trade_id": tid}, {"$set": trade})
#             self.remove(tid)
            
#             print(f"   Final PNL: {trade['final_pnl']:.2f}")

# # ================= STRATEGY CORE =================

# def run_strategy_3():
#     print("🚀 STRATEGY-3 STARTED (LOT-WISE STAGGERED SL)")
#     print(f"   Entry Times: {[t.strftime('%H:%M') for t in ENTRY_TIMES]}")
#     print(f"   Force Exit: {FORCE_EXIT_TIME.strftime('%H:%M')}")
#     print(f"   Premium Threshold: {PREMIUM_THRESHOLD}")
#     print(f"   SL Percentage: {SL_PERCENT * 100}%")
#     print(f"   Total Lots: {LOTS}")

#     manager = TradeManager()
#     executed = set()

#     for t in ENTRY_TIMES:
#         wait_until(t)

#         if t in executed:
#             print(f"⏭️ Skipping {t.strftime('%H:%M')} (already executed)")
#             continue
        
#         executed.add(t)
#         print(f"\n⏰ Entry Time: {t.strftime('%H:%M')}")

#         # Select strikes
#         ce, pe = select_best_strikes(token_map)
#         if not ce or not pe:
#             print("❌ No suitable strikes found")
#             continue

#         print(f"✅ Selected Strikes:")
#         print(f"   CE: Token={ce['token']}, LTP={ce['ltp']:.2f}")
#         print(f"   PE: Token={pe['token']}, LTP={pe['ltp']:.2f}")

#         # Calculate base SL (unchanged from original)
#         entry = ce["ltp"] + pe["ltp"]
#         base_sl = round((entry / 2) * SL_PERCENT, 2)
        
#         # Generate lot-wise SL points
#         sl_points = generate_sl_points(base_sl, LOTS)
        
#         # Generate lot-wise TARGET points (same as SL)
#         target_points = generate_target_points(base_sl, LOTS)

#         print(f"   Combined Entry: {entry:.2f}")
#         print(f"   Base SL/Target Points: {base_sl:.2f}")
#         print(f"   Generated SL Points: {sl_points}")
#         print(f"   Generated Target Points: {target_points}")

#         trade_id = str(uuid.uuid4())

#         # Place sell orders (unchanged)
#         try:
#             place_single_order(
#                 gtoken=ce["token"],
#                 side=SELL,
#                 strategy=STRATEGY,
#                 trade_symbol=TRADE_SYMBOL,
#                 lots=LOTS,
#                 qty=QTY
#             )
#             print(f"   ✅ CE Sell order placed ({LOTS} lots)")

#             place_single_order(
#                 gtoken=pe["token"],
#                 side=SELL,
#                 strategy=STRATEGY,
#                 trade_symbol=TRADE_SYMBOL,
#                 lots=LOTS,
#                 qty=QTY
#             )
#             print(f"   ✅ PE Sell order placed ({LOTS} lots)")

#         except Exception as e:
#             print(f"   ❌ Order placement failed: {e}")
#             continue

#         # Create trade object with lot-wise SL and TARGET levels
#         trade = {
#             "trade_id": trade_id,
#             "strategy": STRATEGY,
#             "status": "OPEN",
#             "entry": entry,
#             "base_sl": base_sl,
#             "sl_points": sl_points,
#             "target_points": target_points,
#             "ce": {
#                 "token": ce["token"],
#                 "entry": ce["ltp"],
#                 "sl_levels": [ce["ltp"] + sp for sp in sl_points],          # Convert points to prices
#                 "target_levels": [ce["ltp"] - tp for tp in target_points],  # Convert points to prices (opposite direction)
#                 "sl_hit_count": 0,
#                 "target_hit_count": 0,
#                 "pnl": 0.0,
#                 "status": "OPEN",
#                 "exit_prices": [],
#                 "exit_times": []
#             },
#             "pe": {
#                 "token": pe["token"],
#                 "entry": pe["ltp"],
#                 "sl_levels": [pe["ltp"] + sp for sp in sl_points],          # Convert points to prices
#                 "target_levels": [pe["ltp"] - tp for tp in target_points],  # Convert points to prices (opposite direction)
#                 "sl_hit_count": 0,
#                 "target_hit_count": 0,
#                 "pnl": 0.0,
#                 "status": "OPEN",
#                 "exit_prices": [],
#                 "exit_times": []
#             },
#             "created_at": datetime.utcnow()
#         }

#         print(f"   CE SL Levels: {[f'{sl:.2f}' for sl in trade['ce']['sl_levels']]}")
#         print(f"   CE Target Levels: {[f'{tp:.2f}' for tp in trade['ce']['target_levels']]}")
#         print(f"   PE SL Levels: {[f'{sl:.2f}' for sl in trade['pe']['sl_levels']]}")
#         print(f"   PE Target Levels: {[f'{tp:.2f}' for tp in trade['pe']['target_levels']]}")

#         ORDERS.insert_one(trade)
#         manager.add(trade)

#     # Wait for force exit time
#     wait_until(FORCE_EXIT_TIME)
#     manager.force_exit_all()

#     print("\n🏁 STRATEGY-3 COMPLETED")

# # ================= RUN =================

# if __name__ == "__main__":
#     run_strategy_3()
import time
import uuid
import threading
import json
import winsound
from datetime import datetime, time as dtime

import redis
from pymongo import MongoClient

from redis_store import get_ltp
from order import place_single_order
from token_map_loader import token_map

# ================= CONFIG =================

STRATEGY = "STRATEGY_3"

ENTRY_TIMES = [
    dtime(9, 20), 
    dtime(9, 35),
    dtime(9, 50),
    dtime(10, 5),
    dtime(10, 20),
    dtime(10, 35),
    dtime(10, 50),
    dtime(11, 5),
    dtime(11, 20),
    dtime(11, 35),
    dtime(11, 50),
    dtime(12, 5),
    dtime(12, 20),
    dtime(12, 35),
    dtime(12, 50),
    dtime(13, 5),
    dtime(13, 20),
    dtime(13, 35),
    dtime(13, 50),
    dtime(14, 5),
    dtime(14, 20),
    dtime(14, 35),
    dtime(14, 50),
    dtime(15, 5)
]

FORCE_EXIT_TIME = dtime(15, 25)

PREMIUM_THRESHOLD = 80.0
SL_PERCENT = 0.30  # 30% SL

TRADE_SYMBOL = "NIFTY"
LOT_SIZE = 65
LOTS = 1  # Supports lot-wise SL
QTY = LOT_SIZE * LOTS

SELL = "2"
BUY = "1"

# ================= REDIS =================

redis_client = redis.Redis(
    host="localhost",
    port=6379,
    decode_responses=True
)

REDIS_CHANNEL = "STREAM:PREMUIM"

# ================= DATABASE =================

mongo = MongoClient("localhost", 27017)
db = mongo["Algo_trading"]
ORDERS = db["orders_strategy_3"]

# ================= TIME HELPERS =================

def now_time():
    return datetime.now().time()

def wait_until(t: dtime):
    while now_time() < t:
        time.sleep(0.5)

# ================= SL POINT GENERATION =================

def generate_sl_points(base_sl: float, lots: int) -> list:
    """
    Generate staggered SL points based on number of lots
    
    Args:
        base_sl: Base SL points calculated as (entry/2) * SL_PERCENT
        lots: Number of lots
    
    Returns:
        List of SL points (distances, not prices)
    
    Examples:
        1 lot:  [base_sl]
        2 lots: [base_sl - 1, base_sl]
        3 lots: [base_sl - 1, base_sl, base_sl + 1]
        4+ lots: [base_sl] * lots (uniform)
    """
    if lots == 1:
        return [base_sl]
    elif lots == 2:
        return [base_sl - 1, base_sl]
    elif lots == 3:
        return [base_sl - 1, base_sl, base_sl + 1]
    else:
        # For lots > 3, use uniform base_sl
        return [base_sl] * lots

# ================= STRIKE SELECTION =================

def select_best_strikes(token_map):
    """
    Select best CE and PE strikes under premium threshold
    Returns highest premium options under PREMIUM_THRESHOLD
    """
    best_ce, best_pe = None, None

    for strike, (ce, pe) in token_map.items():
        ce_ltp = get_ltp(ce)
        pe_ltp = get_ltp(pe)

        if ce_ltp and ce_ltp < PREMIUM_THRESHOLD:
            if not best_ce or ce_ltp > best_ce["ltp"]:
                best_ce = {"token": ce, "ltp": ce_ltp}

        if pe_ltp and pe_ltp < PREMIUM_THRESHOLD:
            if not best_pe or pe_ltp > best_pe["ltp"]:
                best_pe = {"token": pe, "ltp": pe_ltp}

    return best_ce, best_pe

# ================= TRADE MANAGER =================

class TradeManager:
    def __init__(self):
        self.trades = {}
        self.lock = threading.Lock()

    def add(self, trade):
        with self.lock:
            self.trades[trade["trade_id"]] = trade

        threading.Thread(
            target=self.monitor_trade,
            args=(trade,),
            daemon=True
        ).start()

    def remove(self, trade_id):
        with self.lock:
            self.trades.pop(trade_id, None)

    # ================= MONITOR =================

    def monitor_trade(self, trade):
        tid = trade["trade_id"]
        
        print(f"\n🎯 Monitor Started for {tid}")
        print(f"   CE: Token={trade['ce']['token']}, Entry={trade['ce']['entry']:.2f}")
        print(f"   CE SL Levels: {[f'{sl:.2f}' for sl in trade['ce']['sl_levels']]}")
        print(f"   PE: Token={trade['pe']['token']}, Entry={trade['pe']['entry']:.2f}")
        print(f"   PE SL Levels: {[f'{sl:.2f}' for sl in trade['pe']['sl_levels']]}")

        while tid in self.trades:
            ce = trade["ce"]
            pe = trade["pe"]

            # Get LTPs with validation
            ce_ltp = None
            pe_ltp = None
            
            ce_active = ce["sl_hit_count"] < LOTS
            pe_active = pe["sl_hit_count"] < LOTS
            
            if ce_active:
                ce_ltp = get_ltp(ce["token"])
                if ce_ltp is not None:
                    ce_ltp = float(ce_ltp)
            
            if pe_active:
                pe_ltp = get_ltp(pe["token"])
                if pe_ltp is not None:
                    pe_ltp = float(pe_ltp)

            # ---------- CE MONITORING ----------
            if ce_ltp and ce_active:
                # Calculate PNL for remaining lots
                remaining_lots = LOTS - ce["sl_hit_count"]
                ce["pnl"] = round((ce["entry"] - ce_ltp) * remaining_lots * LOT_SIZE, 2)
                
                # Get current active SL level
                active_sl = ce["sl_levels"][ce["sl_hit_count"]]
                
                # Check SL hit
                sl_hit = ce_ltp >= active_sl
                
                if sl_hit:
                    print(f"\n🚨 CE SL HIT! (Lot {ce['sl_hit_count'] + 1}/{LOTS})")
                    print(f"   LTP: {ce_ltp:.2f} | SL: {active_sl:.2f}")
                    
                    try:
                        # Exit exactly 1 lot
                        place_single_order(
                            gtoken=ce["token"],
                            side=BUY,
                            strategy=STRATEGY,
                            trade_symbol=TRADE_SYMBOL,
                            lots=1,
                            qty=LOT_SIZE
                        )
                        
                        # Increment SL hit count (move to next SL level)
                        ce["sl_hit_count"] += 1
                        ce["exit_prices"].append(ce_ltp)
                        ce["exit_times"].append(datetime.utcnow())
                        
                        print(f"   ✅ CE Buy order placed (1 lot at SL)")
                        print(f"   Remaining CE lots: {LOTS - ce['sl_hit_count']}")
                        winsound.Beep(1000, 300)
                        
                    except Exception as e:
                        print(f"   ❌ CE order failed: {e}")

            # ---------- PE MONITORING ----------
            if pe_ltp and pe_active:
                # Calculate PNL for remaining lots
                remaining_lots = LOTS - pe["sl_hit_count"]
                pe["pnl"] = round((pe["entry"] - pe_ltp) * remaining_lots * LOT_SIZE, 2)
                
                # Get current active SL level
                active_sl = pe["sl_levels"][pe["sl_hit_count"]]
                
                # Check SL hit
                sl_hit = pe_ltp >= active_sl
                
                if sl_hit:
                    print(f"\n🚨 PE SL HIT! (Lot {pe['sl_hit_count'] + 1}/{LOTS})")
                    print(f"   LTP: {pe_ltp:.2f} | SL: {active_sl:.2f}")
                    
                    try:
                        # Exit exactly 1 lot
                        place_single_order(
                            gtoken=pe["token"],
                            side=BUY,
                            strategy=STRATEGY,
                            trade_symbol=TRADE_SYMBOL,
                            lots=1,
                            qty=LOT_SIZE
                        )
                        
                        # Increment SL hit count (move to next SL level)
                        pe["sl_hit_count"] += 1
                        pe["exit_prices"].append(pe_ltp)
                        pe["exit_times"].append(datetime.utcnow())
                        
                        print(f"   ✅ PE Buy order placed (1 lot at SL)")
                        print(f"   Remaining PE lots: {LOTS - pe['sl_hit_count']}")
                        winsound.Beep(1000, 300)
                        
                    except Exception as e:
                        print(f"   ❌ PE order failed: {e}")

            # Calculate combined metrics
            combined = (ce_ltp or 0) + (pe_ltp or 0)
            total_pnl = ce.get("pnl", 0) + pe.get("pnl", 0)
            
            # Calculate status
            ce_done = ce["sl_hit_count"] >= LOTS
            pe_done = pe["sl_hit_count"] >= LOTS

            # ---------- REDIS STREAM ----------
            redis_client.publish(
                REDIS_CHANNEL,
                json.dumps({
                    "strategy": STRATEGY,
                    "trade_id": tid,
                    "ce_token": ce["token"],
                    "pe_token": pe["token"],
                    "ce_ltp": ce_ltp,
                    "pe_ltp": pe_ltp,
                    "ce_pnl": ce.get("pnl", 0),
                    "pe_pnl": pe.get("pnl", 0),
                    "ce_lots_remaining": LOTS - ce["sl_hit_count"],
                    "pe_lots_remaining": LOTS - pe["sl_hit_count"],
                    "ce_active_sl": ce["sl_levels"][ce["sl_hit_count"]] if not ce_done else None,
                    "pe_active_sl": pe["sl_levels"][pe["sl_hit_count"]] if not pe_done else None,
                    "combined_premium": round(combined, 2),
                    "pnl": round(total_pnl, 2),
                    "qty": QTY,
                    "ts": datetime.utcnow().isoformat()
                })
            )

            # ---------- FINALIZE ----------
            if ce_done and pe_done:
                trade["status"] = "CLOSED"
                trade["final_pnl"] = round(total_pnl, 2)
                trade["closed_at"] = datetime.utcnow()
                
                print(f"\n✅ Trade {tid} COMPLETED")
                print(f"   CE: All {LOTS} lots exited at SL | SL Hits: {ce['sl_hit_count']} | PNL: {ce.get('pnl', 0):.2f}")
                print(f"   PE: All {LOTS} lots exited at SL | SL Hits: {pe['sl_hit_count']} | PNL: {pe.get('pnl', 0):.2f}")
                print(f"   Total PNL: {trade['final_pnl']:.2f}")
                
                ORDERS.update_one({"trade_id": tid}, {"$set": trade})
                self.remove(tid)
                return

            time.sleep(1)

    def force_exit_all(self):
        """Force exit all remaining positions at FORCE_EXIT_TIME"""
        print("\n⏰ FORCE EXIT ALL POSITIONS")

        for trade in list(self.trades.values()):
            tid = trade["trade_id"]
            print(f"\n📌 Force exiting {tid}")
            
            for leg_name in ("ce", "pe"):
                leg = trade[leg_name]
                remaining_lots = LOTS - leg["sl_hit_count"]
                
                if remaining_lots > 0:
                    ltp = get_ltp(leg["token"])
                    print(f"   Closing {leg_name.upper()}: Token={leg['token']}, Remaining Lots={remaining_lots}, LTP={ltp}")
                    
                    try:
                        place_single_order(
                            gtoken=leg["token"],
                            side=BUY,
                            strategy=STRATEGY,
                            trade_symbol=TRADE_SYMBOL,
                            lots=remaining_lots,
                            qty=remaining_lots * LOT_SIZE
                        )
                        
                        leg["sl_hit_count"] = LOTS
                        leg["status"] = "CLOSED_FORCE"
                        leg["exit_prices"].append(ltp)
                        leg["exit_times"].append(datetime.utcnow())
                        
                        if ltp:
                            leg["pnl"] = round((leg["entry"] - ltp) * remaining_lots * LOT_SIZE, 2)
                        
                        print(f"   ✅ {leg_name.upper()} closed ({remaining_lots} lots)")
                    except Exception as e:
                        print(f"   ❌ {leg_name.upper()} exit failed: {e}")

            trade["status"] = "CLOSED_FORCE"
            trade["closed_at"] = datetime.utcnow()
            
            total_pnl = trade["ce"].get("pnl", 0) + trade["pe"].get("pnl", 0)
            trade["final_pnl"] = round(total_pnl, 2)
            
            ORDERS.update_one({"trade_id": tid}, {"$set": trade})
            self.remove(tid)
            
            print(f"   Final PNL: {trade['final_pnl']:.2f}")

# ================= STRATEGY CORE =================

def run_strategy_3():
    print("🚀 STRATEGY-3 STARTED (LOT-WISE STAGGERED SL ONLY)")
    print(f"   Entry Times: {[t.strftime('%H:%M') for t in ENTRY_TIMES]}")
    print(f"   Force Exit: {FORCE_EXIT_TIME.strftime('%H:%M')}")
    print(f"   Premium Threshold: {PREMIUM_THRESHOLD}")
    print(f"   SL Percentage: {SL_PERCENT * 100}%")
    print(f"   Total Lots: {LOTS}")

    manager = TradeManager()
    executed = set()

    for t in ENTRY_TIMES:
        wait_until(t)

        if t in executed:
            print(f"⏭️ Skipping {t.strftime('%H:%M')} (already executed)")
            continue
        
        executed.add(t)
        print(f"\n⏰ Entry Time: {t.strftime('%H:%M')}")

        # Select strikes
        ce, pe = select_best_strikes(token_map)
        if not ce or not pe:
            print("❌ No suitable strikes found")
            continue

        print(f"✅ Selected Strikes:")
        print(f"   CE: Token={ce['token']}, LTP={ce['ltp']:.2f}")
        print(f"   PE: Token={pe['token']}, LTP={pe['ltp']:.2f}")

        # Calculate base SL
        entry = ce["ltp"] + pe["ltp"]
        base_sl = round((entry / 2) * SL_PERCENT, 2)
        
        # Generate lot-wise SL points
        sl_points = generate_sl_points(base_sl, LOTS)

        print(f"   Combined Entry: {entry:.2f}")
        print(f"   Base SL Points: {base_sl:.2f}")
        print(f"   Generated SL Points: {sl_points}")

        trade_id = str(uuid.uuid4())

        # Place sell orders
        try:
            place_single_order(
                gtoken=ce["token"],
                side=SELL,
                strategy=STRATEGY,
                trade_symbol=TRADE_SYMBOL,
                lots=LOTS,
                qty=QTY
            )
            print(f"   ✅ CE Sell order placed ({LOTS} lots)")

            place_single_order(
                gtoken=pe["token"],
                side=SELL,
                strategy=STRATEGY,
                trade_symbol=TRADE_SYMBOL,
                lots=LOTS,
                qty=QTY
            )
            print(f"   ✅ PE Sell order placed ({LOTS} lots)")

        except Exception as e:
            print(f"   ❌ Order placement failed: {e}")
            continue

        # Create trade object with lot-wise SL levels
        trade = {
            "trade_id": trade_id,
            "strategy": STRATEGY,
            "status": "OPEN",
            "entry": entry,
            "base_sl": base_sl,
            "sl_points": sl_points,
            "ce": {
                "token": ce["token"],
                "entry": ce["ltp"],
                "sl_levels": [ce["ltp"] + sp for sp in sl_points],  # Convert points to prices
                "sl_hit_count": 0,
                "pnl": 0.0,
                "status": "OPEN",
                "exit_prices": [],
                "exit_times": []
            },
            "pe": {
                "token": pe["token"],
                "entry": pe["ltp"],
                "sl_levels": [pe["ltp"] + sp for sp in sl_points],  # Convert points to prices
                "sl_hit_count": 0,
                "pnl": 0.0,
                "status": "OPEN",
                "exit_prices": [],
                "exit_times": []
            },
            "created_at": datetime.utcnow()
        }

        print(f"   CE SL Levels: {[f'{sl:.2f}' for sl in trade['ce']['sl_levels']]}")
        print(f"   PE SL Levels: {[f'{sl:.2f}' for sl in trade['pe']['sl_levels']]}")

        ORDERS.insert_one(trade)
        manager.add(trade)

    # Wait for force exit time
    wait_until(FORCE_EXIT_TIME)
    manager.force_exit_all()

    print("\n🏁 STRATEGY-3 COMPLETED")

# ================= RUN =================

if __name__ == "__main__":
    run_strategy_3()