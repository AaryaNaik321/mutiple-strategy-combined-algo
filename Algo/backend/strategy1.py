# strategy1.py
import time
import uuid
import threading
import winsound
from datetime import datetime, time as dtime, timedelta
from typing import Dict, List, Optional, Tuple
import pandas as pd
import pytz

from redis_store import (
    get_ltp,
    publish_strategy1_pnl,
    publish_strategy1_combined_ltp
)
from order import sell_straddle, squareoff_straddle
import requests
import json
from mongo import (
    save_strategy1_order,
    update_strategy1_order_status,
    update_strategy1_runtime,
    get_strategy1_order,
    find_strategy1_by_params,
    update_strategy1_after_entry,
    update_strategy1_after_exit,
    create_strategy1_unique_index
)
from market_ws import LAST_TICK_TIME
from order_book import get_order_book, calculate_avg_buy_sell_by_time

# ================= CONFIG =================

BASE_REST_URL = "http://192.168.160.10:3344"
# SESSION_TOKEN EXPIRED - UPDATE WITH NEW TOKEN FROM BROKER LOGIN
SESSION_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MTYyLCJnc2NpZCI6Ik0wNDEiLCJicm9rZXIiOiJNYW55b2ciLCJtZXNzYWdlX3JhdGUiOjUsImlhdCI6MTc2OTk5OTAzMCwiZXhwIjoxNzcwMDg1NDMwLCJpc3MiOiJhdXRoMCJ9.l8MtzeimOMk_oQOHuUgj3GOM72H_skZUOCA_BoyTFkfbDg3y_2SmGPI7mr19eQPaCdHTY8HpEVEVr4MwENfBAa0D_My4nM0VmEo19FpVPTy9FULcbHaAvWQFPJGwyIBsWplzI07ZXHNLJ0sQPS--aqbF9rOK3p5Vv-hL_ZW9biiR73U38TAj23laN5hcP8HMVGbcDnZw6GRTIQI6qAzOLcKU7ZIGfofJXgP9U8ryc6ju7coRRutoZmPcbvfXul2DFfUea7vb7F_cRzgSAdwf7i_EJf4A6KDKhkfCrUYZ7qdyiwWfOU8ZZF9oJoLWZhshLwsiuIoK1nkqhtmQFXY3kNOYihTl5fOyph0ZUUsAX8l2vceNOhFXub6FOi0MB3YY7gN66ZPV-FZhw0u-e0VGxwZIzRAcrFwpdkimX9xk8Vg-m3GxGhRcvgBdn6ROB8izw-nvo0qMbziolSETVpf5epx1X-eIsHoTK4mvY0eIMyOUVdum1XIrR2w47GRIk_SM"
HEADERS = {
    "Authorization": SESSION_TOKEN,
    "Content-Type": "application/json"
}

UTC = pytz.utc
IST = pytz.timezone("Asia/Kolkata")

# ================= CONFIG =================

STRATEGY = "STRATEGY_1"

# Staggered entry times - can be configured as needed
ENTRY_TIMES = [
    dtime(11, 22, 30),   # 9:58:30 AM
    dtime(11, 22, 40)    # 9:58:40 AM
]

# Exit configuration
SL_BUFFER = 5  # Stop-loss = avg_price + 25
FORCE_EXIT_TIME = dtime(11, 25)
ORDER_BOOK_INTERVAL = 1.0  # Monitoring interval



# ================= TIME HELPERS =================

def is_after_force_exit():
    return datetime.now().time() >= FORCE_EXIT_TIME

def is_market_data_fresh():
    """
    Check if market data is fresh (last tick within 30 seconds).
    Returns True if data is fresh, False if stale.
    """
    current_time = time.time()
    time_since_last_tick = current_time - LAST_TICK_TIME
    return time_since_last_tick <= 30.0  # Increased from 5 to 30 seconds

def wait_until(target_time):
    """
    Simple wait function that blocks until the target time.
    """
    now = datetime.now()
    target_dt = datetime.combine(now.date(), target_time)
    if target_dt < now:
        # If target time has passed today, wait for tomorrow
        target_dt = datetime.combine(now.date() + timedelta(days=1), target_time)

    wait_seconds = (target_dt - now).total_seconds()
    if wait_seconds > 0:
        print(f"Waiting {wait_seconds:.1f} seconds for execution time {target_time}")
        time.sleep(wait_seconds)

# ================= ORDER BOOK API =================

def get_order_book():
    """Get order book data from API"""
    url = f"{BASE_REST_URL}/getOrderBookDetailWithLegV2"
    params = {
        "exchangeType": "ALL",
        "ClientCode": "66",
        "Order_Status": "ALL",
        "Ordertype": "All",
        "gscid": "M041"
    }
    r = requests.get(url, headers=HEADERS, params=params, timeout=15)
    r.raise_for_status()
    return r.json()

def calculate_avg_buy_sell_by_time(order_book_json, granularity="minute"):
    """Calculate time-wise average prices from order book data"""
    records = order_book_json.get("data", [])
    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)

    # Only traded orders
    df = df[df["order_status"] == "Traded"]

    # Normalize
    df["AvgTrdPrice"] = pd.to_numeric(df["AvgTrdPrice"], errors="coerce")
    df["traded_qty"] = pd.to_numeric(df["traded_qty"], errors="coerce")
    df["side"] = pd.to_numeric(df["side"], errors="coerce")

    df["token"] = df["token"].astype(str)
    df["tradeSymbol"] = df["tradeSymbol"].astype(str)
    df["side_label"] = df["side"].map({1: "BUY", 2: "SELL"})

    # UTC → IST
    df["trade_time"] = (
        pd.to_datetime(df["LogTime"], unit="s", errors="coerce")
        .dt.tz_localize(UTC)
        .dt.tz_convert(IST)
    )

    df = df.dropna(subset=["trade_time"])

    # Date & time string only
    df["date"] = df["trade_time"].dt.date
    df["time_hms"] = df["trade_time"].dt.strftime("%H:%M:%S")

    # Time bucket
    if granularity == "minute":
        df["time_bucket"] = df["trade_time"].dt.floor("min")
    elif granularity == "second":
        df["time_bucket"] = df["trade_time"].dt.floor("S")
    else:
        raise ValueError("granularity must be 'minute' or 'second'")

    # Aggregate
    def agg_func(x):
        return pd.Series({
            "date": x["date"].iloc[0],
            "time_hms": x["time_hms"].iloc[0],
            "total_qty": int(x["traded_qty"].sum()),
            "avg_price": round(
                (x["AvgTrdPrice"] * x["traded_qty"]).sum()
                / x["traded_qty"].sum(),
                4
            )
        })

    result = (
        df.groupby(["time_bucket", "token", "tradeSymbol", "side_label"])
        .apply(agg_func, include_groups=False)
        .reset_index()
        .sort_values("time_bucket")
    )

    cols = [
        "time_bucket", "date", "time_hms",
        "token", "tradeSymbol", "side_label",
        "total_qty", "avg_price"
    ]
    return result[cols]

def get_token_avg_price_from_order_book(token: str, side: str = "SELL") -> Optional[float]:
    """
    Get the latest avg_price for a specific token from order book data
    Returns the most recent avg_price for the specified token and side
    """
    try:
        order_book = get_order_book()
        df_timewise = calculate_avg_buy_sell_by_time(order_book, granularity="minute")

        if df_timewise.empty:
            return None

        # Filter for the specific token and side
        token_df = df_timewise[
            (df_timewise["token"] == str(token)) &
            (df_timewise["side_label"] == side)
        ]

        if not token_df.empty:
            # Sort by time (most recent first) and get the latest price
            token_df = token_df.sort_values("time_bucket", ascending=False)
            latest_price = token_df.iloc[0]["avg_price"]
            return round(float(latest_price), 2)

        return None
    except Exception as e:
        print(f"Error getting avg price from order book for token {token}: {e}")
        return None

# ================= ORDER BOOK HELPERS =================

# Removed get_token_depth_from_order_book - we only use LTP data after entries complete


def get_live_ltp(token: str) -> Optional[float]:
    """
    Get live LTP data directly (not from Redis cache).
    Used during monitoring phase for real-time price data.
    """
    try:
        # For live data, we could fetch from order book API or use WebSocket direct data
        # For now, using Redis data as proxy for live data (WebSocket keeps it updated)
        # In production, this could be modified to fetch directly from exchange API
        return get_ltp(token)
    except Exception as e:
        print(f"Error getting live LTP for token {token}: {e}")
        return None


# ================= PNL CALCULATION =================

def calculate_strategy1_pnl(avg_combined: float, combined_ltp: float, executed_qty: int) -> float:
    """
    Calculate PnL for Strategy-1: (avg_combined - combined_ltp) * executed_qty
    Where:
    - avg_combined = CE avg_price + PE avg_price (from order book)
    - combined_ltp = CE LTP + PE LTP (current market prices)
    """
    return round((avg_combined - combined_ltp) * executed_qty, 2)

# ================= STRATEGY STATE =================

class Strategy1State:
    def __init__(self, strike: int, ce_token: str, pe_token: str, total_qty: int):
        self.strategy_id = str(uuid.uuid4())
        self.strike = strike
        self.ce_token = ce_token
        self.pe_token = pe_token
        self.total_qty = total_qty
        self.remaining_qty = total_qty

        # Price tracking - Fixed avg_price from order book at entry time
        self.entry_avg_price = 0.0  # Fixed entry average price from order book (set once at entry completion)
        self.sl_price = 0.0

        # Individual leg prices from order book
        self.ce_entry_price = 0.0  # Fixed CE avg_price from order book
        self.pe_entry_price = 0.0  # Fixed PE avg_price from order book

        # Entry tracking
        self.entries = []  # List of entry prices for each staggered entry
        self.entry_count = 0

        # Exit control
        self.exit_paused = False
        self.last_sl_check_time = 0

        # Status
        self.status = "INITIALIZING"
        self.created_at = datetime.now()

    def add_entry(self, ce_price: float, pe_price: float):
        """Add a new entry using order book avg_price"""
        from strategy1 import ENTRY_TIMES
        num_entries = len(ENTRY_TIMES)

        combined_price = ce_price + pe_price
        self.entries.append(combined_price)
        self.entry_count += 1

        # Set final entry prices when all entries are complete
        # Use the order book avg_price values directly
        if self.entry_count >= num_entries:
            # Set the individual leg prices from order book
            self.ce_entry_price = ce_price
            self.pe_entry_price = pe_price
            self.entry_avg_price = combined_price  # Combined price for this entry
            self.sl_price = self.entry_avg_price + SL_BUFFER
            print(f"Entry {self.entry_count}/{num_entries} completed | CE: Rs.{ce_price:.2f} | PE: Rs.{pe_price:.2f} | Combined: Rs.{combined_price:.2f} | SL: Rs.{self.sl_price:.2f}")
        else:
            print(f"Entry {self.entry_count}/{num_entries} completed | CE: Rs.{ce_price:.2f} | PE: Rs.{pe_price:.2f} | Combined: Rs.{combined_price:.2f}")

    def is_complete(self) -> bool:
        """Check if all entries are completed"""
        from strategy1 import ENTRY_TIMES
        return self.entry_count >= len(ENTRY_TIMES)

    def should_exit(self, current_combined_ltp: float) -> bool:
        """Check if stop-loss condition is met"""
        return current_combined_ltp >= self.sl_price

    # Removed update_live_avg_price - using fixed order book avg_price for PnL

    def update_pnl(self) -> float:
        """Calculate and return current PnL using fixed order book avg_price"""
        if self.entry_avg_price == 0.0:
            return 0.0

        # Get current LTP for combined market price
        ce_ltp = get_live_ltp(self.ce_token)
        pe_ltp = get_live_ltp(self.pe_token)

        if not ce_ltp or not pe_ltp:
            return 0.0

        combined_ltp = ce_ltp + pe_ltp
        executed_qty = self.total_qty - self.remaining_qty

        # PnL = (entry_avg_price - combined_ltp) * executed_qty
        # entry_avg_price comes from order book avg_price values
        pnl = calculate_strategy1_pnl(self.entry_avg_price, combined_ltp, executed_qty)

        return pnl

# ================= CRASH-SAFE PERSISTENCE =================

def load_strategy1_state_from_db(doc: dict) -> Strategy1State:
    """
    Reconstruct Strategy1State from MongoDB document for resume functionality
    """
    state = Strategy1State(
        strike=doc["strike"],
        ce_token=doc["ce_token"],
        pe_token=doc["pe_token"],
        total_qty=doc["total_qty"]
    )

    # Restore critical state from database
    state.strategy_id = doc["strategy_id"]
    state.total_qty = doc["total_qty"]
    state.remaining_qty = doc["remaining_qty"]
    state.executed_qty = doc.get("executed_qty", state.total_qty - state.remaining_qty)

    # Restore price information (frozen from order book)
    state.ce_entry_price = doc.get("ce_entry_price", 0.0)
    state.pe_entry_price = doc.get("pe_entry_price", 0.0)
    state.entry_avg_price = doc.get("entry_avg_price", 0.0)
    state.sl_price = doc.get("sl_price", 0.0)

    # Restore entry tracking
    state.entry_count = doc.get("entry_count", 4)  # Assume complete if resuming
    state.status = doc["status"]

    # Mark as complete since we're resuming from DB
    if state.entry_count >= 4:
        state.status = "ACTIVE"

    print(f"Restored Strategy1State from DB: {state.strategy_id}")
    print(f"  Remaining Qty: {state.remaining_qty}/{state.total_qty}")
    print(f"  Entry Price: CE Rs.{state.ce_entry_price:.2f} + PE Rs.{state.pe_entry_price:.2f} = Rs.{state.entry_avg_price:.2f}")
    print(f"  SL Price: Rs.{state.sl_price:.2f}")

    return state

# ================= TRADE EXECUTION =================

def execute_sell_straddle(state: Strategy1State, lots_per_entry: int):
    """
    Execute one SELL straddle entry using order book avg_price for accurate pricing
    Gets the latest avg_price values from order book as shown in order_book.py output
    """
    from strategy1 import ENTRY_TIMES
    num_entries = len(ENTRY_TIMES)
    print(f"\nExecuting SELL straddle entry {state.entry_count + 1}/{num_entries}")

    # Get the latest avg_price from order book data (SELL side)
    ce_price = get_token_avg_price_from_order_book(state.ce_token, side="SELL")
    pe_price = get_token_avg_price_from_order_book(state.pe_token, side="SELL")

    # Fallback to Redis LTP if order book data not available
    if not ce_price:
        ce_price = get_ltp(state.ce_token)
        if ce_price:
            print(f"Using Redis LTP for CE: Rs.{ce_price:.2f}")
        else:
            print(f"No price data available for CE {state.ce_token}")
    else:
        print(f"Using order book avg_price for CE: Rs.{ce_price:.2f}")

    if not pe_price:
        pe_price = get_ltp(state.pe_token)
        if pe_price:
            print(f"Using Redis LTP for PE: Rs.{pe_price:.2f}")
        else:
            print(f"No price data available for PE {state.pe_token}")
    else:
        print(f"Using order book avg_price for PE: Rs.{pe_price:.2f}")

    if not ce_price or not pe_price:
        print(f"Price data not available for CE {state.ce_token} or PE {state.pe_token} - skipping entry")
        return False

    qty_per_entry = lots_per_entry * 65  # NIFTY lot size

    print(f"Entry {state.entry_count + 1} | CE avg_price: Rs.{ce_price:.2f} | PE avg_price: Rs.{pe_price:.2f} | Qty: {qty_per_entry}")

    try:
        result = sell_straddle(
            ce_token=state.ce_token,
            pe_token=state.pe_token,
            lots=lots_per_entry,
            qty=qty_per_entry,
            side=2,  # SELL
            strategy=STRATEGY,
            trade_symbol="NIFTY",
            ce_premium=ce_price,
            pe_premium=pe_price,
            total_premium=ce_price + pe_price
        )

        print("[OK] SELL straddle entry completed")

        # Add to state using order book avg_price
        state.add_entry(ce_price, pe_price)

        # Save to MongoDB after successful entry
        entry_data = {
            "ce_entry_price": state.ce_entry_price,
            "pe_entry_price": state.pe_entry_price,
            "entry_avg_price": state.entry_avg_price,
            "sl_price": state.sl_price,
            "remaining_qty": state.remaining_qty,
            "executed_qty": state.total_qty - state.remaining_qty,
            "entry_count": state.entry_count,
            "status": "INITIALIZING" if state.entry_count < 4 else "ACTIVE"
        }
        update_strategy1_after_entry(state.strategy_id, entry_data)

        return True

    except Exception as e:
        print(f"[ERROR] Error executing SELL straddle entry: {e}")
        return False


# ================= MONITORING THREAD =================

def monitor_strategy1(state: Strategy1State):
    """
    Monitor Strategy-1 state and handle exits after all orders are placed.
    Uses fixed order book avg_price for PnL calculations.
    SL monitoring uses LTP data compared against order book avg_price + buffer.
    """
    print(f"Started monitoring Strategy-1: {state.strategy_id}")
    print(f"Using fixed order book avg_price: CE Rs.{state.ce_entry_price:.2f} + PE Rs.{state.pe_entry_price:.2f} = Rs.{state.entry_avg_price:.2f}")
    print(f"SL Level: Rs.{state.sl_price:.2f} (order book avg_price + {SL_BUFFER})")

    last_pnl_publish = 0
    last_combined_ltp_publish = 0

    while not state.status.startswith("COMPLETED"):
        try:
            current_time = time.time()

            # ---------- DATA FRESHNESS CHECK ----------
            if not is_market_data_fresh():
                print(f"[WARNING] Market data stale - skipping monitoring cycle")
                time.sleep(1)
                continue

            # Get live LTP data for SL monitoring
            ce_ltp = get_live_ltp(state.ce_token)
            pe_ltp = get_live_ltp(state.pe_token)

            if not ce_ltp or not pe_ltp:
                time.sleep(1)
                continue

            combined_ltp = ce_ltp + pe_ltp

            # Publish combined LTP periodically (using LTP for market view)
            if current_time - last_combined_ltp_publish >= 1.0:  # Every second
                publish_strategy1_combined_ltp(state.strategy_id, combined_ltp)
                last_combined_ltp_publish = current_time

            # Calculate and publish PnL periodically using fixed entry_avg_price
            if current_time - last_pnl_publish >= 2.0:  # Every 2 seconds
                pnl = state.update_pnl()
                executed_qty = state.total_qty - state.remaining_qty

                print(f"[PNL] Publishing: avg_price={state.entry_avg_price:.2f}, ltp={combined_ltp:.2f}, pnl={pnl:.2f}, qty={executed_qty}")

                # Publish PnL data: (order_book_avg_price, combined_ltp, pnl, executed_qty)
                publish_strategy1_pnl(
                    state.strategy_id,
                    state.entry_avg_price,  # Fixed order book avg_price
                    combined_ltp,  # current combined LTP
                    pnl,
                    executed_qty  # executed quantity, not remaining
                )
                last_pnl_publish = current_time

            # ---------- STOP LOSS CHECK ----------
            sl_hit = state.should_exit(combined_ltp)

            if sl_hit:
                print(f"STOP LOSS HIT | Current: Rs.{combined_ltp:.2f} | SL: Rs.{state.sl_price:.2f}")

                # Audio alert
                for _ in range(3):
                    winsound.Beep(1000, 500)
                    time.sleep(0.2)

                # Execute full straddle square-off using remaining quantity
                if state.remaining_qty > 0:
                    # Ensure quantity is multiple of lot size (65)
                    exit_qty = state.remaining_qty - (state.remaining_qty % 65)
                    if exit_qty == 0:
                        print(f"[WARNING] Remaining quantity {state.remaining_qty} not multiple of lot size (65) - cannot exit")
                        continue

                    print(f"Executing full square-off | Qty: {exit_qty}")

                    result = squareoff_straddle(
                        ce_token=state.ce_token,
                        pe_token=state.pe_token,
                        qty=exit_qty,
                        strategy=STRATEGY,
                        trade_symbol="NIFTY"
                    )

                    if result:
                        print("[OK] Full square-off completed")

                        # Update remaining quantity and status
                        state.remaining_qty -= exit_qty
                        state.status = "COMPLETED_SL"
                        executed_qty = state.total_qty - state.remaining_qty

                        # Calculate final PnL
                        pnl = state.update_pnl()

                        # Persist final exit state to MongoDB
                        exit_data = {
                            "remaining_qty": state.remaining_qty,
                            "executed_qty": executed_qty,
                            "status": state.status,
                            "pnl": pnl
                        }
                        update_strategy1_after_exit(state.strategy_id, exit_data)

                        print(f"[DONE] Strategy-1 completed via STOP LOSS | Final PnL: Rs.{pnl:.2f}")
                        break
                    else:
                        print("[ERROR] Square-off failed - strategy will continue monitoring")

            # ---------- FORCE EXIT CHECK ----------
            if is_after_force_exit():
                print("[TIMEOUT] FORCE EXIT TIME reached")

                # Audio alert
                for _ in range(5):
                    winsound.Beep(800, 500)
                    time.sleep(0.2)

                if state.remaining_qty > 0:
                    # Execute full straddle square-off using remaining quantity
                    # Ensure quantity is multiple of lot size (65)
                    exit_qty = state.remaining_qty - (state.remaining_qty % 65)
                    if exit_qty == 0:
                        print(f"[WARNING] Remaining quantity {state.remaining_qty} not multiple of lot size (65) - cannot exit")
                        # Still complete the strategy
                        state.status = "COMPLETED_FORCE"
                        executed_qty = state.total_qty - state.remaining_qty
                        pnl = 0.0  # No positions, no PnL

                        exit_data = {
                            "remaining_qty": state.remaining_qty,
                            "executed_qty": executed_qty,
                            "status": state.status,
                            "pnl": pnl
                        }
                        update_strategy1_after_exit(state.strategy_id, exit_data)
                        print("[DONE] Strategy-1 completed via FORCE EXIT (no positions to square off)")
                        break

                    print(f"Executing full square-off | Qty: {exit_qty}")

                    result = squareoff_straddle(
                        ce_token=state.ce_token,
                        pe_token=state.pe_token,
                        qty=exit_qty,
                        strategy=STRATEGY,
                        trade_symbol="NIFTY"
                    )

                    if result:
                        print("[OK] Full square-off completed")

                        # Update remaining quantity and status
                        state.remaining_qty -= exit_qty
                        state.status = "COMPLETED_FORCE"
                        executed_qty = state.total_qty - state.remaining_qty

                        # Calculate final PnL
                        pnl = state.update_pnl()

                        # Persist final exit state to MongoDB
                        exit_data = {
                            "remaining_qty": state.remaining_qty,
                            "executed_qty": executed_qty,
                            "status": state.status,
                            "pnl": pnl
                        }
                        update_strategy1_after_exit(state.strategy_id, exit_data)

                        print(f"[DONE] Strategy-1 completed via FORCE EXIT | Final PnL: Rs.{pnl:.2f}")
                        break
                    else:
                        print("[ERROR] Force square-off failed - strategy will continue monitoring")
                else:
                    # No positions to square off - complete immediately
                    state.status = "COMPLETED_FORCE"
                    executed_qty = 0
                    pnl = 0.0

                    exit_data = {
                        "remaining_qty": state.remaining_qty,
                        "executed_qty": executed_qty,
                        "status": state.status,
                        "pnl": pnl
                    }
                    update_strategy1_after_exit(state.strategy_id, exit_data)
                    print("[DONE] Strategy-1 completed via FORCE EXIT (no positions held)")
                    break

            time.sleep(ORDER_BOOK_INTERVAL)

        except Exception as e:
            print(f"Error in Strategy-1 monitor: {e}")
            time.sleep(1)
            continue

# ================= MAIN STRATEGY =================

def run_strategy_1(strike: int, ce_token: str, pe_token: str, total_qty: int):
    """
    Run Strategy-1 with crash-safe resume capability.

    Flow:
    1. Check MongoDB for existing strategy (same strike/tokens/today)
    2. If exists and ACTIVE: Resume monitoring only (no new orders)
    3. If exists and COMPLETED: Do nothing
    4. If not exists: Run fresh strategy with staggered entries
    5. After placing all orders, start calculating PnL and monitoring SL

    Entry Phase: Uses order book avg_price for accurate pricing
    Monitoring Phase: Uses live LTP for SL checks, order book avg_price for PnL
    """
    print("[STARTED] STRATEGY-1 STARTED")
    print(f"Strike: {strike} | CE: {ce_token} | PE: {pe_token} | Total Qty: {total_qty}")

    # Create unique index for crash safety
    create_strategy1_unique_index()

    # Check for existing strategy in MongoDB
    existing_strategy = find_strategy1_by_params(strike, ce_token, pe_token)

    if existing_strategy:
        status = existing_strategy.get("status", "UNKNOWN")
        strategy_id = existing_strategy["strategy_id"]

        print(f"[INFO] Found existing strategy: {strategy_id} (Status: {status})")

        if status.startswith("COMPLETED"):
            print("Strategy already completed - no action needed")
            return strategy_id

        elif status == "ACTIVE":
            print("[RESUME] Resuming ACTIVE strategy - loading state from database")
            # Resume monitoring only - DO NOT place new orders
            state = load_strategy1_state_from_db(existing_strategy)

            print("All entries completed - Strategy-1 resuming monitoring mode")
            print(f"Entry avg_price: CE Rs.{state.ce_entry_price:.2f} + PE Rs.{state.pe_entry_price:.2f} = Rs.{state.entry_avg_price:.2f}")
            print(f"SL Price: Rs.{state.sl_price:.2f} (order book avg_price + {SL_BUFFER})")

            # Start monitoring thread for resumed strategy
            monitor_thread = threading.Thread(target=monitor_strategy1, args=(state,), daemon=True)
            monitor_thread.start()

            # Wait for monitoring to complete
            monitor_thread.join()

            print("[DONE] STRATEGY-1 RESUME COMPLETED")
            return strategy_id

        else:
            print(f"[WARNING] Strategy in unknown status: {status} - treating as new")

    # No existing strategy or status requires fresh start
    print("[NEW] Starting fresh Strategy-1")
    print("Using order book avg_price for entry pricing and PnL calculation")

    # Calculate lots per entry based on number of entry times
    num_entries = len(ENTRY_TIMES)
    lots_per_entry = total_qty // (num_entries * 65)  # Dynamic entries, 65 lot size

    if lots_per_entry == 0:
        min_qty = num_entries * 65
        print(f"Invalid quantity - must be at least {min_qty} ({num_entries} entries x 65 lot size)")
        return

    print(f"Lots per entry: {lots_per_entry} | Qty per entry: {lots_per_entry * 65}")

    # Initialize strategy state
    state = Strategy1State(strike, ce_token, pe_token, total_qty)

    # Save initial state to MongoDB
    save_strategy1_order({
        "strategy_id": state.strategy_id,
        "strike": state.strike,
        "ce_token": state.ce_token,
        "pe_token": state.pe_token,
        "total_qty": state.total_qty,
        "remaining_qty": state.remaining_qty,
        "ce_entry_price": state.ce_entry_price,
        "pe_entry_price": state.pe_entry_price,
        "entry_avg_price": state.entry_avg_price,
        "sl_price": state.sl_price,
        "status": state.status
    })

    # Execute staggered entries at given times
    executed_times = set()

    while not state.is_complete():
        now = datetime.now()
        current_time = now.time()

        # Check for force exit
        if is_after_force_exit():
            print("[TIMEOUT] Force exit time reached before completing entries")
            break

        # Find next execution time
        next_exec_time = None
        for exec_time in ENTRY_TIMES:
            if exec_time not in executed_times:
                exec_dt = datetime.combine(now.date(), exec_time)
                if exec_dt > now:
                    next_exec_time = exec_time
                    break

        if next_exec_time is not None:
            # Wait for next execution time
            print(f"Waiting for entry time {next_exec_time}")
            wait_until(next_exec_time)

            # Mark as executed
            executed_times.add(next_exec_time)
            print(f"Executing entry at {next_exec_time}")

            # Execute sell straddle using order book avg_price
            num_entries = len(ENTRY_TIMES)
            if execute_sell_straddle(state, lots_per_entry):
                print(f"Entry {state.entry_count}/{num_entries} completed successfully")
            else:
                print(f"Entry {state.entry_count + 1}/{num_entries} failed - continuing with remaining entries")
        else:
            # All entry times have passed - execute remaining entries immediately
            print("All entry times have passed - executing remaining entries immediately")
            for exec_time in ENTRY_TIMES:
                if exec_time not in executed_times:
                    executed_times.add(exec_time)
                    print(f"Executing missed entry at {exec_time}")

                    num_entries = len(ENTRY_TIMES)
                    if execute_sell_straddle(state, lots_per_entry):
                        print(f"Entry {state.entry_count}/{num_entries} completed successfully")
                    else:
                        print(f"Entry {state.entry_count + 1}/{num_entries} failed - continuing with remaining entries")

                    # Small delay between entries
                    time.sleep(0.5)

        # Small delay between entries
        time.sleep(0.5)

    # Entry phase complete - now start monitoring regardless of completion status
    executed_qty = state.total_qty - state.remaining_qty
    print(f"[INFO] Entry phase complete - Executed: {executed_qty}/{state.total_qty}, Remaining: {state.remaining_qty}")

    # Always start monitoring for force exit handling, even with no positions
    state.status = "ACTIVE"
    update_strategy1_order_status(state.strategy_id, "ACTIVE", 0.0)

    if executed_qty > 0:
        print("Strategy-1 now in monitoring mode")
        print(f"Entry avg_price: CE Rs.{state.ce_entry_price:.2f} + PE Rs.{state.pe_entry_price:.2f} = Rs.{state.entry_avg_price:.2f}")
        print(f"SL Price: Rs.{state.sl_price:.2f} (avg_price + {SL_BUFFER})")
    else:
        print("Strategy-1 now in monitoring mode (no positions - waiting for force exit)")

    # Start monitoring thread for PnL calculation and SL monitoring
    monitor_thread = threading.Thread(target=monitor_strategy1, args=(state,), daemon=True)
    monitor_thread.start()

    # Wait for monitoring to complete
    monitor_thread.join()

    print("[DONE] STRATEGY-1 COMPLETED")
    return state.strategy_id

# ================= TEST =================

# if __name__ == "__main__":
#     print("=" * 80)
#     print("STRATEGY-1 TEST - Using Order Book avg_price for PnL")
#     print("=" * 80)

#     # Test parameters - Update with actual tokens from your order book
#     STRIKE = 25400  # Match your order book strike
#     CE_TOKEN = "102049801"  # From your order book example
#     PE_TOKEN = "102049802"  # From your order book example
#     TOTAL_QTY = 195  # Must be multiple of 65, minimum depends on number of entry times

#     print(f"Test Configuration:")
#     print(f"  Strike: {STRIKE}")
#     print(f"  CE Token: {CE_TOKEN}")
#     print(f"  PE Token: {PE_TOKEN}")
#     print(f"  Total Qty: {TOTAL_QTY}")
#     print(f"  Expected avg_price from order book: CE ~139.20, PE ~105.35")
#     print("=" * 80)

#     run_strategy_1(STRIKE, CE_TOKEN, PE_TOKEN, TOTAL_QTY)