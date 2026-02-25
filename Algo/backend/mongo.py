"""MongoDB adapter (simple)"""
# mongo_store.py
from pymongo import MongoClient
from datetime import datetime

client = MongoClient("mongodb://localhost:27017")
db = client["Algo_trading"]

def save_trade(strategy: str, data: dict):
    data["timestamp"] = datetime.now()
    db[strategy].insert_one(data)

def get_trades(strategy: str):
    return list(db[strategy].find({}, {"_id": 0}))

def save_order(data: dict):
    """Save order to 'orders' collection"""
    data["timestamp"] = datetime.now()
    db["orders"].insert_one(data)

def save_trade_to_orders(trade_data: dict):
    """Save trade data to orders collection with all required fields"""
    # Ensure all required fields are present
    order_data = {
        "trade_id": trade_data.get("trade_id"),
        "ce_token": trade_data.get("ce"),
        "pe_token": trade_data.get("pe"),
        "strike_price": trade_data.get("atm"),  # ATM strike price
        "entry_premium": trade_data.get("entry"),
        "sl_levels": trade_data.get("sl_levels", [24, 25, 26]),  # Store SL levels array
        "sl_hit_count": trade_data.get("sl_hit_count", 0),  # Store SL hit count
        "target": trade_data.get("target", 2400),  # Store target
        "quantity": trade_data.get("qty"),
        "remaining_quantity": trade_data.get("remaining_qty"),
        "pnl": trade_data.get("pnl", 0.0),
        "status": trade_data.get("status", "OPEN"),
        "exit_reason": trade_data.get("exit_reason"),
        "strategy": trade_data.get("strategy"),
        "symbol": trade_data.get("symbol"),
        "ce_entry_price": trade_data.get("ce_entry"),
        "pe_entry_price": trade_data.get("pe_entry"),
        "timestamp": datetime.now(),
        "updated_at": datetime.now()
    }
    db["orders"].insert_one(order_data)

def update_order_status(trade_id: str, status: str, pnl: float = None):
    """Update order status in 'orders' collection"""
    update_data = {"status": status, "updated_at": datetime.now()}
    if pnl is not None:
        update_data["pnl"] = pnl
    db["orders"].update_one(
        {"trade_id": trade_id},
        {"$set": update_data}
    )

def get_active_orders():
    """Get all active orders"""
    return list(db["orders"].find({"status": "OPEN"}, {"_id": 0}))

def update_trade_runtime(
    trade_id: str,
    remaining_qty: int,
    combined_ltp: float,
    pnl: float,
    status: str
):
    db["strategy1"].update_one(
        {"trade_id": trade_id},
        {
            "$set": {
                "remaining_quantity": remaining_qty,
                "combined_ltp": combined_ltp,
                "pnl": pnl,
                "status": status,
                "updated_at": datetime.now()
            }
        }
    )

# ================= STRATEGY1_ORDERS COLLECTION =================

def save_strategy1_order(order_data: dict):
    """
    Save Strategy-1 order to strategy1_orders collection
    Uses upsert to prevent duplicates based on strategy_id
    """
    data = {
        "strategy_id": order_data.get("strategy_id"),
        "trade_date": datetime.combine(datetime.now().date(), datetime.min.time()),  # Add trade_date for resume logic
        "strike": order_data.get("strike"),
        "ce_token": order_data.get("ce_token"),
        "pe_token": order_data.get("pe_token"),
        "ce_entry_price": order_data.get("ce_entry_price", 0.0),  # Individual leg prices
        "pe_entry_price": order_data.get("pe_entry_price", 0.0),
        "entry_avg_price": order_data.get("entry_avg_price", 0.0),  # Combined avg_price
        "sl_price": order_data.get("sl_price", 0.0),
        "total_qty": order_data.get("total_qty"),
        "remaining_qty": order_data.get("remaining_qty", order_data.get("total_qty")),
        "executed_qty": order_data.get("executed_qty", 0),
        "entry_count": order_data.get("entry_count", 0),
        "status": order_data.get("status", "INITIALIZING"),
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }

    # Upsert based on strategy_id to prevent duplicates
    db["strategy1_orders"].replace_one(
        {"strategy_id": data["strategy_id"]},
        data,
        upsert=True
    )

def update_strategy1_order_status(strategy_id: str, status: str, pnl: float = None):
    """
    Update Strategy-1 order status
    """
    update_data = {
        "status": status,
        "updated_at": datetime.now()
    }
    if pnl is not None:
        update_data["pnl"] = pnl

    db["strategy1_orders"].update_one(
        {"strategy_id": strategy_id},
        {"$set": update_data}
    )

def update_strategy1_runtime(
    strategy_id: str,
    remaining_qty: int,
    combined_ltp: float,
    pnl: float,
    status: str
):
    """
    Update Strategy-1 runtime data
    """
    db["strategy1_orders"].update_one(
        {"strategy_id": strategy_id},
        {
            "$set": {
                "remaining_qty": remaining_qty,
                "combined_ltp": combined_ltp,
                "pnl": pnl,
                "status": status,
                "updated_at": datetime.now()
            }
        }
    )

def get_strategy1_orders(status: str = None):
    """
    Get Strategy-1 orders, optionally filtered by status
    """
    query = {}
    if status:
        query["status"] = status
    return list(db["strategy1_orders"].find(query, {"_id": 0}))

def get_strategy1_order(strategy_id: str):
    """
    Get a specific Strategy-1 order by strategy_id
    """
    return db["strategy1_orders"].find_one({"strategy_id": strategy_id}, {"_id": 0})

def find_strategy1_by_params(strike: int, ce_token: str, pe_token: str, trade_date=None):
    """
    Find existing Strategy-1 by strike, tokens, and trade_date
    Used for resume logic to prevent duplicate strategies
    """
    if trade_date is None:
        # Convert to datetime at midnight for MongoDB compatibility
        today = datetime.now().date()
        trade_date = datetime.combine(today, datetime.min.time())

    query = {
        "strike": strike,
        "ce_token": ce_token,
        "pe_token": pe_token,
        "trade_date": trade_date
    }

    return db["strategy1_orders"].find_one(query, {"_id": 0})

def update_strategy1_after_entry(strategy_id: str, entry_data: dict):
    """
    Update Strategy-1 after successful entry
    entry_data should contain: ce_entry_price, pe_entry_price, entry_avg_price,
    sl_price, remaining_qty, executed_qty, entry_count, status
    """
    update_data = {
        "ce_entry_price": entry_data.get("ce_entry_price", 0.0),
        "pe_entry_price": entry_data.get("pe_entry_price", 0.0),
        "entry_avg_price": entry_data.get("entry_avg_price", 0.0),
        "sl_price": entry_data.get("sl_price", 0.0),
        "remaining_qty": entry_data.get("remaining_qty", 0),
        "executed_qty": entry_data.get("executed_qty", 0),
        "entry_count": entry_data.get("entry_count", 0),
        "status": entry_data.get("status", "ACTIVE"),
        "updated_at": datetime.now()
    }

    db["strategy1_orders"].update_one(
        {"strategy_id": strategy_id},
        {"$set": update_data}
    )

def update_strategy1_after_exit(strategy_id: str, exit_data: dict):
    """
    Update Strategy-1 after successful exit (partial or full)
    exit_data should contain: remaining_qty, executed_qty, status, pnl
    """
    update_data = {
        "remaining_qty": exit_data.get("remaining_qty", 0),
        "executed_qty": exit_data.get("executed_qty", 0),
        "status": exit_data.get("status", "ACTIVE"),
        "pnl": exit_data.get("pnl", 0.0),
        "updated_at": datetime.now()
    }

    db["strategy1_orders"].update_one(
        {"strategy_id": strategy_id},
        {"$set": update_data}
    )

def create_strategy1_unique_index():
    """
    Create unique index to prevent duplicate strategies
    Index on: strike, ce_token, pe_token, trade_date
    """
    try:
        db["strategy1_orders"].create_index(
            [("strike", 1), ("ce_token", 1), ("pe_token", 1), ("trade_date", 1)],
            unique=True,
            name="strategy1_unique_idx"
        )
        print("Created unique index for strategy1_orders")
    except Exception as e:
        print(f"Index creation failed (may already exist): {e}")
