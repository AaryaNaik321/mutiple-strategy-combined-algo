"""
Order execution (REST)
✔ Symbol-aware
✔ BOTH lots & qty required
✔ Strict validation
✔ Frontend-ready response
"""

import requests
import time
import json

# ================= AUTH =================

# SESSION_TOKEN EXPIRED - UPDATE WITH NEW TOKEN FROM BROKER LOGIN
SESSION_TOKEN = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MTYyLCJnc2NpZCI6Ik0wNDEiLCJicm9rZXIiOiJNYW55b2ciLCJtZXNzYWdlX3JhdGUiOjk5OSwiaWF0IjoxNzcxNTUzOTk2LCJleHAiOjE3NzE2NDAzOTYsImlzcyI6ImF1dGgwIn0.R_cIHveKRPH1x_Jk2OOz-ipI4UCCahDDyMc4DQ6eZz98fNqAgtmNbTyT-fMCxV5EaM7bffCwk4Jjz006l0zXuYNt7-uqpJaAs2Emik9Mfwcp9mlnm4Cr3EgIYrU7BX3I1ZMXZUb9Y3wL0NeQ_EOKPRJfhoXWUdlWX5YAIMwz0Oi6VlIrcJ9VTDT8NKaIezAiWRX6DlRNaFEzznQJ8D2KtZbVj89RdlGZRsz0rCcGUpfCk7v3TsUwC1qieWlhtAEXQdXvSu-by9wyeu_7l3uck-Kyv6cn7QMDe9adC-T7vlYqnNJfIgugxYh05KCLpNQj9tFGs-Y-i46MeZ1d_VmRu0j95ZvmhuLVCmlSOyCTh7qF8isFV3XfvWJVHWJNxDlBmc7B3mKipTPfME6mwZanZF4fPCoK7slmOmH884TR7gjWPn8x4-AvmkHdMkoPPPEj07XVvGUptvzpmrkSg3IqJIn9j1MXH5labkWuhr34q2VKmGzKeRwric9NCitd_jCH"
BASE_REST_URL = "http://192.168.160.10:3344"

HEADERS = {
    "Authorization": SESSION_TOKEN.strip(),
    "Content-Type": "application/json"
}

# ================= SYMBOL CONFIG =================

SYMBOL_CONFIG = {
    "NIFTY": {
        "exchange": "NSE",
        "lot_size": 65
    },
    "SENSEX": {
        "exchange": "BSE",
        "lot_size": 20
    }
}

# ================= CORE ORDER =================

def place_single_order(
    *,
    gtoken: str,
    side: str,                 # "1" BUY | "2" SELL
    strategy: str,
    trade_symbol: str,
    lots: int,
    qty: int
):
    """
    User MUST pass:
    - lots
    - qty
    """

    trade_symbol = trade_symbol.upper()

    if trade_symbol not in SYMBOL_CONFIG:
        raise ValueError(f"Unsupported trade symbol: {trade_symbol}")

    cfg = SYMBOL_CONFIG[trade_symbol]
    lot_size = cfg["lot_size"]

    # ---------------- STRICT VALIDATION ----------------
    expected_qty = lots * lot_size
    if qty != expected_qty:
        raise ValueError(
            f"Invalid qty for {trade_symbol}: "
            f"lots={lots}, lot_size={lot_size}, expected_qty={expected_qty}, got_qty={qty}"
        )

    # ---------------- PAYLOAD ----------------
    payload = {
        "request": {
            "data": {
                "trigger_price": "0",
                "gtoken": gtoken,
                "side": side,
                "gcid": "5",
                "validity": "0",
                "price": "0",
                "exchange": "NSE",
                "disclosed_qty": "0",
                "tradeSymbol": trade_symbol,
                "lot": str(lots),
                "order_type": "2",
                "product": "0",
                "qty": str(qty),
                "corderid": str(int(time.time())),
                "amo": "0",
                "gtdExpiry": "",
                "is_post_closed": "0",
                "is_preopen_order": "0",
                "isSqOffOrder": "false",
                "offline": "0",
                "is_restapi": "1",
                "iprocli": "2",
                "strategyName": strategy
            },
            "response_format": "json",
            "request_type": "subscribe",
            "streaming_type": "NewOrderRequest"
        }
    }

    # ---------------- API CALL ----------------
    response = requests.post(
        f"{BASE_REST_URL}/NewOrderRequest",
        headers=HEADERS,
        json=payload,
        timeout=10
    )

    response.raise_for_status()
    result = response.json()

    # ---------------- LOG FOR FRONTEND ----------------
    print("\n📨 ORDER API RESPONSE")
    print("=" * 60)
    print(json.dumps(result, indent=2))
    print("=" * 60)

    return result

# ================= STRADDLE =================

def sell_straddle(
    *,
    ce_token: str,
    pe_token: str,
    strategy: str,
    trade_symbol: str,
    lots: int,
    side: int,
    qty: int,
    ce_premium: float = None,
    pe_premium: float = None,
    total_premium: float = None
):
    print(f"\nSELL STRADDLE | {trade_symbol}")
    print(f"Lots={lots} | Qty={qty}")

    # Print premium details if provided
    if ce_premium is not None and pe_premium is not None and total_premium is not None:
        print(f"Premium - CE: Rs.{ce_premium} | PE: Rs.{pe_premium} | Total: Rs.{total_premium}")
        print(f"Tokens - CE: {ce_token} | PE: {pe_token}")

    ce_resp = place_single_order(
        gtoken=ce_token,
        side=side,
        strategy=strategy,
        trade_symbol=trade_symbol,
        lots=lots,
        qty=qty
    )

    time.sleep(0.1)

    pe_resp = place_single_order(
        gtoken=pe_token,
        side=side,
        strategy=strategy,
        trade_symbol=trade_symbol,
        lots=lots,
        qty=qty
    )

    return {
        "CE": ce_resp,
        "PE": pe_resp
    }

# ================= SQUARE OFF =================

def squareoff_straddle(
    *,
    ce_token: str,
    pe_token: str,
    qty: int,
    strategy: str,
    trade_symbol: str = "NIFTY"
):
    """
    Square off existing straddle position
    Buys back CE and PE positions to exit
    """
    print(f"Squaring off {trade_symbol} straddle...")

    # Calculate lots from quantity
    cfg = SYMBOL_CONFIG[trade_symbol]
    lots = qty // cfg["lot_size"]

    # Validate that qty matches lots * lot_size
    expected_qty = lots * cfg["lot_size"]
    if qty != expected_qty:
        raise ValueError(f"Invalid qty for squareoff: got {qty}, expected {expected_qty} for {lots} lots")

    print(f"  Lots: {lots} | Qty per leg: {qty}")

    ce_resp = place_single_order(
        gtoken=ce_token,
        lots=lots,
        side="1",  # BUY to exit
        qty=qty,
        strategy=strategy,
        trade_symbol=trade_symbol
    )

    time.sleep(0.1)

    pe_resp = place_single_order(
        gtoken=pe_token,
        lots=lots,
        side="1",  # BUY to exit
        qty=qty,
        strategy=strategy,
        trade_symbol=trade_symbol
    )

    return {
        "CE": ce_resp,
        "PE": pe_resp
    }

# ================= TEST =================

# if __name__ == "__main__":

#     result = sell_straddle(
#         ce_token="202007288",
#         pe_token="202007365",
#         lots=2,
#         side=2,
#         qty=130,                 # ✅ MUST MATCH lot_size
#         strategy="STRATEGY_2",
#         trade_symbol="NIFTY"
#     )

#     print("\n✅ FINAL STRADDLE RESPONSE:")
#     print(json.dumps(result, indent=2))
