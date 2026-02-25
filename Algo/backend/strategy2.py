# strategy2.py
import time
import uuid
import threading
import winsound
from datetime import datetime, time as dtime, timedelta

from redis_store import (
    get_ltp,
    get_atm,
    publish_combined_ltp,
    publish_trade_pnl,
    publish_global_pnl,
    check_redis_connection,
    reconnect_redis
)

import json
from mongo import update_order_status, save_trade_to_orders
from ws_client import LAST_TICK_TIME
from order import squareoff_straddle, sell_straddle
from pymongo import MongoClient

# ================= DATABASE CONFIG =================
MONGO_CLIENT = MongoClient('localhost', 27017)
DB = MONGO_CLIENT['Algo_trading']
ORDERS_COLLECTION = DB['orders']


def load_existing_trades(manager):
    """
    Load existing open trades from MongoDB and add them to the TradeManager.
    Only loads trades from today to avoid loading old positions.
    Rebuilds sl_levels, sl_hit_count, target_levels, target_hit_count from DB.
    """
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    existing_trades = list(ORDERS_COLLECTION.find({
        "strategy": "STRATEGY_2",
        "status": "OPEN",
        "remaining_quantity": {"$gt": 0},
        "timestamp": {"$gte": today}
    }).sort("timestamp", 1))

    loaded_count = 0
    for trade_data in existing_trades:
        # --- SL state from DB ---
        sl_levels = trade_data.get("sl_levels", SL_LEVELS.copy())
        sl_hit_count = trade_data.get("sl_hit_count", 0)
        if not isinstance(sl_levels, list):
            sl_levels = SL_LEVELS.copy()

        # --- Target state from DB ---
        target_levels = trade_data.get("target_levels", TARGET_LEVELS.copy())
        target_hit_count = trade_data.get("target_hit_count", 0)
        if not isinstance(target_levels, list):
            target_levels = TARGET_LEVELS.copy()

        trade = {
            "trade_id": trade_data.get("trade_id"),
            "ce": trade_data.get("ce_token"),
            "pe": trade_data.get("pe_token"),
            "entry": trade_data.get("entry_premium", 0),
            "qty": trade_data.get("quantity", 0),
            "remaining_qty": trade_data.get("remaining_quantity", 0),
            "pnl": trade_data.get("pnl", 0),
            "status": trade_data.get("status", "OPEN"),
            "exit_reason": trade_data.get("exit_reason"),
            "strategy": trade_data.get("strategy"),
            "symbol": trade_data.get("symbol"),
            "atm": trade_data.get("strike_price"),
            "ce_entry": trade_data.get("ce_entry_price", 0),
            "pe_entry": trade_data.get("pe_entry_price", 0),
            # SL state
            "sl_levels": sl_levels,
            "sl_hit_count": sl_hit_count,
            # Target state
            "target_levels": target_levels,
            "target_hit_count": target_hit_count,
            # Timing
            "last_pnl_update": 0
        }

        manager.add(trade)
        loaded_count += 1

        print(
            f"Loaded trade: {trade['trade_id']} | "
            f"CE: {trade['ce']} | PE: {trade['pe']} | "
            f"Qty: {trade['remaining_qty']} | "
            f"Entry: Rs.{trade['entry']:.2f} | "
            f"SL Levels: {trade['sl_levels']} | SL Hits: {trade['sl_hit_count']} | "
            f"Target Levels: {trade['target_levels']} | Target Hits: {trade['target_hit_count']}"
        )

    if loaded_count > 0:
        print(f"Successfully loaded {loaded_count} existing open trades from database")
    else:
        print("No existing open trades found in database")

    return loaded_count


# ================= CONFIG =================

STRATEGY = "STRATEGY_2"

LOT_SIZE = 65
LOTS_PER_TRADE = 1
QTY_PER_TRADE = LOT_SIZE * LOTS_PER_TRADE  # 195

GLOBAL_SL = 9_000_000_000_000_000_000
TIME_BASED_EXIT_TIME = dtime(15,25)

# ================= MULTI STOP LOSS CONFIG =================
# Each lot gets its own SL level in order.
# Lot 1 SL = 24 points above entry
# Lot 2 SL = 25 points above entry
# Lot 3 SL = 26 points above entry
# If LOTS_PER_TRADE > len(SL_LEVELS), extra lots use DEFAULT_MID_SL
SL_LEVELS = [23, 24, 26]
DEFAULT_MID_SL = 24

# ================= MULTI TARGET CONFIG =================
# Each lot gets its own target level in order.
# Lot 1 Target = 2400 points below entry
# Lot 2 Target = 2200 points below entry
# Lot 3 Target = 2000 points below entry
# If LOTS_PER_TRADE > len(TARGET_LEVELS), extra lots use DEFAULT_MID_TARGET
TARGET_LEVELS = [1400, 1500, 1600]
DEFAULT_MID_TARGET = 1500

EXECUTION_TIMES = [

    dtime(9, 16), 
    dtime(9, 30),
    dtime(9, 45),
    dtime(10, 0),
    dtime(10, 15),
    dtime(10, 30),
    dtime(10, 45),
    dtime(11, 0),
    dtime(11, 15),
    dtime(11, 30),
    dtime(11, 45),
    dtime(12, 0),
    dtime(12, 15),
    dtime(12, 30),
    dtime(12, 45),
    dtime(13, 0),
    dtime(13, 15),
    dtime(13, 30),
    dtime(13, 45),
    dtime(14, 0),
    dtime(14, 15),
    dtime(14, 30),
    dtime(14, 45),
    dtime(15, 0)
]

SELL = 2
BUY = 1


# ================= TIME HELPERS =================
def wait_until(target_time):
    """Block until target_time today. If already passed, waits until tomorrow."""
    now = datetime.now()
    target_dt = datetime.combine(now.date(), target_time)
    if target_dt < now:
        target_dt = datetime.combine(now.date() + timedelta(days=1), target_time)

    wait_seconds = (target_dt - now).total_seconds()
    if wait_seconds > 0:
        print(f"Waiting {wait_seconds:.1f} seconds for execution time {target_time}")
        time.sleep(wait_seconds)


# ================= PNL =================
def calc_pnl(entry, current, qty):
    return round((entry - current) * qty, 2)


def is_market_data_fresh():
    """Check if market data is fresh (last tick within 5 seconds)."""
    return (time.time() - LAST_TICK_TIME) <= 5.0


# ================= EXIT HELPERS =================
def is_time_based_exit():
    return datetime.now().time() >= TIME_BASED_EXIT_TIME


def execute_time_based_exit(manager):
    """
    Trade-centric staggered exit:
    - 1 lot per trade per minute
    - BUY CE+PE together
    - Clean thread shutdown
    """
    print("⏰ TIME BASED EXIT STARTED")

    active_trades = []
    for trade in manager.open_trades():
        lots = trade["remaining_qty"] // LOT_SIZE
        if lots > 0:
            active_trades.append({
                "trade": trade,
                "lots": lots
            })

    if not active_trades:
        print("No active trades to exit")
        return

    max_lots = max(t["lots"] for t in active_trades)

    for round_no in range(max_lots):
        print(f"EXIT ROUND {round_no + 1}")

        for t in active_trades[:]:
            trade = t["trade"]
            if t["lots"] <= 0:
                continue

            squareoff_straddle(
                ce_token=trade["ce"],
                pe_token=trade["pe"],
                qty=LOT_SIZE,
                strategy=STRATEGY,
                trade_symbol="NIFTY"
            )

            trade["remaining_qty"] -= LOT_SIZE
            t["lots"] -= 1

            update_order_status(
                trade["trade_id"],
                "TIME_EXIT_PARTIAL",
                trade["pnl"]
            )

            if t["lots"] == 0:
                update_order_status(
                    trade["trade_id"],
                    "TIME_EXIT_COMPLETE",
                    trade["pnl"]
                )
                manager.remove(trade["trade_id"])
                active_trades.remove(t)

        if round_no < max_lots - 1:
            time.sleep(60)

    print("🏁 TIME BASED EXIT COMPLETED")


# ================= TRADE MANAGER =================

class TradeManager:
    def __init__(self):
        self.trades = {}
        self.monitor_threads = {}
        self.ws_disconnected_alert_active = False

    def add(self, trade):
        self.trades[trade["trade_id"]] = trade
        thread = threading.Thread(target=self.monitor_trade, args=(trade, self))
        thread.daemon = True
        self.monitor_threads[trade["trade_id"]] = thread
        thread.start()

    def remove(self, trade_id):
        self.trades.pop(trade_id, None)
        if trade_id in self.monitor_threads:
            self.monitor_threads.pop(trade_id)

    def global_pnl(self):
        return sum(t["pnl"] for t in self.trades.values())

    def open_trades(self):
        return list(self.trades.values())

    def monitor_trade(self, trade, manager):
        """
        Monitor a single trade in a separate thread.
        Handles: LTP streaming, PnL updates, Global SL, Multi-Level SL, Multi-Level Target.
        """
        trade_id = trade["trade_id"]
        ce = trade["ce"]
        pe = trade["pe"]

        while trade["remaining_qty"] > 0 and trade_id in manager.trades:

            # ==================== DATA AVAILABILITY CHECK ====================
            try:
                ce_ltp_check = get_ltp(ce)
                pe_ltp_check = get_ltp(pe)

                if not ce_ltp_check or not pe_ltp_check:
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    if not manager.ws_disconnected_alert_active:
                        manager.ws_disconnected_alert_active = True
                        print(f"No LTP data available at {timestamp} - waiting for market data")
                    time.sleep(1)
                    continue

                if not is_market_data_fresh():
                    if not manager.ws_disconnected_alert_active:
                        manager.ws_disconnected_alert_active = True
                        timestamp = datetime.now().strftime("%H:%M:%S")
                        print(f"WebSocket stale at {timestamp} but LTP data available - continuing monitoring")
                else:
                    if manager.ws_disconnected_alert_active:
                        manager.ws_disconnected_alert_active = False
                        timestamp = datetime.now().strftime("%H:%M:%S")
                        print(f"WebSocket active at {timestamp} - market data flowing")

                ce_ltp = ce_ltp_check
                pe_ltp = pe_ltp_check
                combined = ce_ltp + pe_ltp

            except Exception as e:
                print(f"Data check error {trade_id}: {e}")
                time.sleep(1)
                continue

            # ==================== REDIS HEALTH CHECK ====================
            try:
                if not check_redis_connection():
                    print(f"Redis connection lost for {trade_id} - attempting reconnection")
                    if not reconnect_redis():
                        print(f"Failed to reconnect Redis for {trade_id} - continuing without publishing")
                        time.sleep(1)
                        continue
            except Exception as e:
                print(f"Redis check error {trade_id}: {e}")

            # ==================== STREAM LTP & PNL ====================
            try:
                publish_combined_ltp(trade_id, ce, pe, ce_ltp, pe_ltp)

                trade["pnl"] = calc_pnl(trade["entry"], combined, trade["remaining_qty"])

                publish_trade_pnl(trade_id, ce, pe, ce_ltp, pe_ltp, trade["pnl"])

                # Update PnL in MongoDB every 30 seconds
                current_time = time.time()
                last_update = trade.get('last_pnl_update', 0)
                if current_time - last_update >= 30:
                    try:
                        update_order_status(trade_id, "OPEN", trade["pnl"])
                        trade['last_pnl_update'] = current_time
                        print(f"PnL updated for {trade_id}: Rs.{trade['pnl']:.2f}")
                    except Exception as e:
                        print(f"PnL DB update error for {trade_id}: {e}")

                # Heartbeat every 60 seconds
                heartbeat_time = trade.get('last_heartbeat', 0)
                if current_time - heartbeat_time >= 60:
                    print(
                        f"[HEARTBEAT] {trade_id} | "
                        f"CE: Rs.{ce_ltp:.2f} | PE: Rs.{pe_ltp:.2f} | "
                        f"Combined: Rs.{combined:.2f} | "
                        f"Remaining Qty: {trade['remaining_qty']} | "
                        f"SL Hits: {trade.get('sl_hit_count', 0)} | "
                        f"Target Hits: {trade.get('target_hit_count', 0)}"
                    )
                    trade['last_heartbeat'] = current_time

                g_pnl = manager.global_pnl()
                if check_redis_connection():
                    publish_global_pnl(g_pnl)

            except Exception as e:
                print(f"Stream/PnL error {trade_id}: {e}")
                time.sleep(1)
                continue

            # ==================== GLOBAL SL ====================
            try:
                if g_pnl <= -GLOBAL_SL:
                    print("⛔ GLOBAL SL HIT - Squaring off all trades")
                    for t in manager.open_trades():
                        squareoff_straddle(
                            ce_token=t["ce"],
                            pe_token=t["pe"],
                            qty=t["remaining_qty"],
                            strategy=STRATEGY,
                            trade_symbol="NIFTY"
                        )
                    import sys
                    sys.exit(0)
            except Exception as e:
                print(f"Global SL error: {e}")

            # ==================== MULTI LEVEL STOP LOSS ====================
            #
            # - Each lot has its own SL from SL_LEVELS [24, 25, 26]
            # - sl_hit_count tracks which SL is currently active
            # - When SL triggers → exit 1 lot → sl_hit_count increments → next SL becomes active
            # - If lots > len(SL_LEVELS), extra lots use DEFAULT_MID_SL
            #
            # Example: Entry = 150, 3 lots
            #   Lot 1: sl_price = 150 + 24 = 174  →  hit → exit 1 lot
            #   Lot 2: sl_price = 150 + 25 = 175  →  hit → exit 1 lot
            #   Lot 3: sl_price = 150 + 26 = 176  →  hit → exit 1 lot → CLOSED_SL
            #
            # If 5 lots with SL_LEVELS = [24, 25, 26]:
            #   Lot 1: 24, Lot 2: 25, Lot 3: 26, Lot 4: DEFAULT_MID_SL(25), Lot 5: DEFAULT_MID_SL(25)
            #
            try:
                # Backward compatibility
                if "sl_levels" not in trade:
                    trade["sl_levels"] = SL_LEVELS.copy()
                if "sl_hit_count" not in trade:
                    trade["sl_hit_count"] = 0

                lots_remaining = trade["remaining_qty"] // LOT_SIZE
                if lots_remaining <= 0:
                    break

                sl_index = trade["sl_hit_count"]

                # Pick SL points: use defined level or fallback to DEFAULT_MID_SL
                if sl_index < len(trade["sl_levels"]):
                    sl_points = trade["sl_levels"][sl_index]
                else:
                    sl_points = DEFAULT_MID_SL

                sl_price = trade["entry"] + sl_points

                if combined >= sl_price:
                    print(
                        f"🔴 SL HIT | Trade:{trade_id} | "
                        f"SL#{sl_index + 1} | "
                        f"Points:{sl_points} | "
                        f"SL Price:{sl_price:.2f} | "
                        f"Combined:{combined:.2f} | "
                        f"Lots Remaining:{lots_remaining}"
                    )

                    winsound.Beep(1000, 500)

                    # Exit exactly ONE LOT
                    squareoff_straddle(
                        ce_token=ce,
                        pe_token=pe,
                        qty=LOT_SIZE,
                        strategy=STRATEGY,
                        trade_symbol="NIFTY"
                    )

                    trade["remaining_qty"] -= LOT_SIZE
                    trade["sl_hit_count"] += 1

                    # Persist to MongoDB
                    ORDERS_COLLECTION.update_one(
                        {"trade_id": trade_id},
                        {"$set": {
                            "sl_levels": trade["sl_levels"],
                            "sl_hit_count": trade["sl_hit_count"],
                            "status": f"SL_PARTIAL_{trade['sl_hit_count']}",
                            "pnl": trade["pnl"],
                            "remaining_quantity": trade["remaining_qty"],
                            "updated_at": datetime.now()
                        }}
                    )

                    print(
                        f"🟡 SL PARTIAL EXIT | Trade:{trade_id} | "
                        f"Exited 1 lot ({LOT_SIZE} qty) | "
                        f"Remaining Qty:{trade['remaining_qty']}"
                    )

                    # All lots exited via SL
                    if trade["remaining_qty"] <= 0:
                        update_order_status(trade_id, "CLOSED_SL", trade["pnl"])
                        print(f"🔴 Trade {trade_id} FULLY CLOSED via SL")
                        manager.remove(trade_id)
                        break

            except Exception as e:
                print(f"Multi SL error {trade_id}: {e}")

            # ==================== MULTI LEVEL TARGET ====================
            #
            # Exact same structure as SL but in reverse direction (price goes DOWN for profit).
            # - Each lot has its own target from TARGET_LEVELS [2400, 2200, 2000]
            # - target_hit_count tracks which target is currently active
            # - When target triggers → exit 1 lot → target_hit_count increments → next target becomes active
            # - If lots > len(TARGET_LEVELS), extra lots use DEFAULT_MID_TARGET
            #
            # Example: Entry = 150, 3 lots
            #   Lot 1: target_price = 150 - 2400 = -2250  →  hit → exit 1 lot
            #   Lot 2: target_price = 150 - 2200 = -2050  →  hit → exit 1 lot
            #   Lot 3: target_price = 150 - 2000 = -1850  →  hit → exit 1 lot → CLOSED_TARGET
            #
            # If 5 lots with TARGET_LEVELS = [2400, 2200, 2000]:
            #   Lot 1: 2400, Lot 2: 2200, Lot 3: 2000, Lot 4: DEFAULT_MID_TARGET(2200), Lot 5: DEFAULT_MID_TARGET(2200)
            #
            try:
                # Backward compatibility
                if "target_levels" not in trade:
                    trade["target_levels"] = TARGET_LEVELS.copy()
                if "target_hit_count" not in trade:
                    trade["target_hit_count"] = 0

                lots_remaining = trade["remaining_qty"] // LOT_SIZE
                if lots_remaining <= 0:
                    break

                target_index = trade["target_hit_count"]

                # Pick target points: use defined level or fallback to DEFAULT_MID_TARGET
                if target_index < len(trade["target_levels"]):
                    target_points = trade["target_levels"][target_index]
                else:
                    target_points = DEFAULT_MID_TARGET

                target_price = trade["entry"] - target_points

                if combined <= target_price:
                    profit_points = trade["entry"] - combined
                    print(
                        f"🟢 TARGET HIT | Trade:{trade_id} | "
                        f"Target#{target_index + 1} | "
                        f"Points:{target_points} | "
                        f"Target Price:{target_price:.2f} | "
                        f"Combined:{combined:.2f} | "
                        f"Profit:{profit_points:.2f} pts | "
                        f"Lots Remaining:{lots_remaining}"
                    )

                    # 2 beeps for target
                    for _ in range(2):
                        winsound.Beep(1000, 500)
                        time.sleep(0.2)

                    # Exit exactly ONE LOT
                    squareoff_straddle(
                        ce_token=ce,
                        pe_token=pe,
                        qty=LOT_SIZE,
                        strategy=STRATEGY,
                        trade_symbol="NIFTY"
                    )

                    trade["remaining_qty"] -= LOT_SIZE
                    trade["target_hit_count"] += 1

                    # Persist to MongoDB
                    ORDERS_COLLECTION.update_one(
                        {"trade_id": trade_id},
                        {"$set": {
                            "target_levels": trade["target_levels"],
                            "target_hit_count": trade["target_hit_count"],
                            "status": f"TARGET_PARTIAL_{trade['target_hit_count']}",
                            "pnl": trade["pnl"],
                            "remaining_quantity": trade["remaining_qty"],
                            "updated_at": datetime.now()
                        }}
                    )

                    print(
                        f"🟢 TARGET PARTIAL EXIT | Trade:{trade_id} | "
                        f"Exited 1 lot ({LOT_SIZE} qty) | "
                        f"Remaining Qty:{trade['remaining_qty']}"
                    )

                    # All lots exited via Target
                    if trade["remaining_qty"] <= 0:
                        update_order_status(trade_id, "CLOSED_TARGET", trade["pnl"])
                        print(f"🟢 Trade {trade_id} FULLY CLOSED via TARGET")
                        manager.remove(trade_id)
                        break

            except Exception as e:
                print(f"Multi Target error {trade_id}: {e}")

            time.sleep(1)


# ================= STRATEGY CORE =================

def run_strategy_2(token_map):

    manager = TradeManager()
    executed_times = set()
    monitor_mode = False
    last_ltp_log_time = 0

    print("Strategy-2 started")
    print(
        f"Config → Lots/Trade: {LOTS_PER_TRADE} | Qty/Trade: {QTY_PER_TRADE} | "
        f"SL Levels: {SL_LEVELS} | DEFAULT_MID_SL: {DEFAULT_MID_SL} | "
        f"Target Levels: {TARGET_LEVELS} | DEFAULT_MID_TARGET: {DEFAULT_MID_TARGET}"
    )

    # Load existing open trades from database
    try:
        loaded_trades = load_existing_trades(manager)
        if loaded_trades > 0:
            print(f"Entering monitoring mode with {loaded_trades} existing trades")
            monitor_mode = True
    except Exception as e:
        print(f"Warning: Could not load existing trades: {e}")
        print("Starting fresh without existing trades")

    while True:
        now = datetime.now()

        # Find next execution time that hasn't been executed yet
        next_exec_time = None
        for exec_time in EXECUTION_TIMES:
            if exec_time not in executed_times:
                exec_dt = datetime.combine(now.date(), exec_time)
                if exec_dt > now:
                    next_exec_time = exec_time
                    break

        # ==================== MONITOR-ONLY MODE ====================
        if next_exec_time is None:
            if not monitor_mode:
                monitor_mode = True
                print("All execution slots completed — entering monitor-only mode")

            current_time = time.time()
            if current_time - last_ltp_log_time >= 30:
                last_ltp_log_time = current_time
                atm = get_atm()
                if atm in token_map:
                    ce, pe = token_map[atm]
                    ce_ltp = get_ltp(ce)
                    pe_ltp = get_ltp(pe)
                    if ce_ltp and pe_ltp:
                        timestamp = datetime.now().strftime("%H:%M:%S")
                        print(
                            f"[{timestamp}] MONITOR MODE | "
                            f"CE: Rs.{ce_ltp:.2f} | PE: Rs.{pe_ltp:.2f} | "
                            f"Combined: Rs.{ce_ltp + pe_ltp:.2f}"
                        )

            if is_time_based_exit():
                execute_time_based_exit(manager)

            time.sleep(1)
            continue

        # ==================== WAIT FOR NEXT EXECUTION TIME ====================
        print(f"Waiting for execution time {next_exec_time}")
        wait_until(next_exec_time)

        executed_times.add(next_exec_time)
        print(f"Executing trade at {next_exec_time}")

        # ==================== PRE-CHECKS ====================
        atm = get_atm()
        if atm not in token_map:
            print(f"ATM {atm} not in token_map — skipping")
            continue

        ce, pe = token_map[atm]

        ce_entry = get_ltp(ce)
        pe_entry = get_ltp(pe)
        if not ce_entry or not pe_entry:
            print(f"LTP not available for CE {ce} or PE {pe} — skipping")
            continue

        entry_premium = ce_entry + pe_entry
        trade_id = str(uuid.uuid4())

        print(f"\n{'=' * 60}")
        print(f"NEW TRADE ENTRY | {trade_id}")
        print(f"   ATM Strike: {atm}")
        print(f"   CE Token: {ce} (Rs.{ce_entry:.2f}) | PE Token: {pe} (Rs.{pe_entry:.2f})")
        print(f"   Entry Premium: Rs.{entry_premium:.2f}")
        print(f"   Lots: {LOTS_PER_TRADE} | Total Qty: {QTY_PER_TRADE}")
        print(f"   SL Levels: {SL_LEVELS} | DEFAULT_MID_SL: {DEFAULT_MID_SL}")
        print(f"   Target Levels: {TARGET_LEVELS} | DEFAULT_MID_TARGET: {DEFAULT_MID_TARGET}")
        print(f"{'=' * 60}\n")

        # ==================== SELL STRADDLE ====================
        result = sell_straddle(
            ce_token=ce,
            pe_token=pe,
            lots=LOTS_PER_TRADE,
            qty=QTY_PER_TRADE,
            side=SELL,
            strategy=STRATEGY,
            trade_symbol="NIFTY"
        )

        print("STRADDLE RESPONSE:")
        print(json.dumps(result, indent=2))

        # ==================== BUILD TRADE OBJECT ====================
        trade = {
            "trade_id": trade_id,
            "ce": ce,
            "pe": pe,
            "entry": entry_premium,
            "qty": QTY_PER_TRADE,
            "remaining_qty": QTY_PER_TRADE,
            "pnl": 0.0,
            "status": "OPEN",
            "exit_reason": None,
            "strategy": STRATEGY,
            "symbol": "NIFTY",
            "atm": atm,
            "ce_entry": ce_entry,
            "pe_entry": pe_entry,
            # SL state
            "sl_levels": SL_LEVELS.copy(),       # [24, 25, 26] — one per lot
            "sl_hit_count": 0,                   # tracks which SL level is active
            # Target state
            "target_levels": TARGET_LEVELS.copy(), # [2400, 2200, 2000] — one per lot
            "target_hit_count": 0                  # tracks which target level is active
        }

        # Save to MongoDB
        save_trade_to_orders(trade.copy())

        # Start monitoring thread
        manager.add(trade)
        print(f"Trade {trade_id} placed and monitoring started\n")

        time.sleep(0.5) 

if __name__ == "__main__": 
    from token_map_loader import token_map
    run_strategy_2(token_map)