import requests
import json
import time
from datetime import datetime
# ⚠️ PROVIDED BY BROKER
BROKER_USERNAME = "J010"        # broker REST username
BROKER_PASSWORD = "greek@123"       # broker REST password
GSCID = "J010"                   # trading client id
TRADING_PASSWORD = "Jj@123456"     # trading ctcl password (plain, will hash)

BASE_REST_URL = "http://192.168.160.10:3344"
AUTH_URL = "http://greekapi.greeksoft.in:3001/auth/greek/sessiontoken"
# ============================================================
# CONFIG
# ============================================================
def get_session_token():
    payload = {
        "username": "J010",
        "password": "greek@123",
        "validFor": "1d"
    }
    r = requests.post(AUTH_URL, json=payload)
    r.raise_for_status()
    token = r.json()["sessionToken"]
    return token

session_token = get_session_token()
print("✅ Session Token:", session_token)



BASE_REST_URL = "http://192.168.160.10:3344"

HEADERS = {
    "Authorization": session_token,   # <-- from jloginNew
    "Content-Type": "application/json"
}

TRADE_SYMBOL = "SENSEX"
EXCHANGE = "BSE"          # SENSEX → BSE
SIDE = "1"                # 1 = BUY, 2 = SELL

CE_TOKEN = "202007288"
PE_TOKEN = "202007365"

# ============================================================
# ORDER FUNCTIONS
# ============================================================

def place_single_order(
    gtoken: str,
    qty: int,
    lots: int,
    side: str
):
    """
    Place a single market order using explicit qty & lots
    """
    url = f"{BASE_REST_URL}/NewOrderRequest"

    payload = {
        "request": {
            "data": {
                "trigger_price": "0",
                "gtoken": gtoken,
                "side": side,
                "gcid": "2",
                "validity": "0",
                "price": "0",
                "exchange": EXCHANGE,
                "disclosed_qty": "0",
                "tradeSymbol": TRADE_SYMBOL,
                "lot": str(lots),          # ✅ LOTS
                "order_type": "2",         # MARKET
                "product": "0",            # INTRADAY
                "qty": str(qty),           # ✅ QTY
                "corderid": str(int(time.time())),
                "amo": "0",
                "gtdExpiry": "",
                "is_post_closed": "0",
                "is_preopen_order": "0",
                "isSqOffOrder": "false",
                "offline": "0",
                "is_restapi": "1",
                "iprocli": "2",
                "strategyName": "STRADDLE"
            },
            "response_format": "json",
            "request_type": "subscribe",
            "streaming_type": "NewOrderRequest"
        }
    }

    response = requests.post(
        url,
        headers=HEADERS,
        json=payload,
        timeout=10
    )

    response.raise_for_status()
    return response.json()


def place_straddle_order(
    ce_token: str,
    pe_token: str,
    qty: int,
    lots: int,
    side: str
):
    """
    Place CE + PE together
    """
    print(f"🚀 CE → Qty={qty}, Lots={lots}")
    ce_resp = place_single_order(
        gtoken=ce_token,
        qty=qty,
        lots=lots,
        side=side
    )

    time.sleep(0.1)

    print(f"🚀 PE → Qty={qty}, Lots={lots}")
    pe_resp = place_single_order(
        gtoken=pe_token,
        qty=qty,
        lots=lots,
        side=side
    )

    return {
        "CE": ce_resp,
        "PE": pe_resp
    }


# ============================================================
# TIME UTILS
# ============================================================

def current_time():
    return datetime.now().strftime("%H:%M:%S")


# ============================================================
# MAIN EXECUTION
# ============================================================

if __name__ == "__main__":

    # 🔥 SPLIT EXECUTION PLAN
    # Explicit QTY + LOTS per time
    SPLITS = [
        {"time": "09:16:10", "qty": 60, "lots": 3},
        {"time": "09:16:20", "qty": 60, "lots": 3},
        {"time": "09:16:30", "qty": 40, "lots": 2},
    ]

    executed_times = set()

    print("🟢 Waiting for split execution times...\n")

    while True:
        now = current_time()

        for split in SPLITS:
            t = split["time"]

            # Skip already executed splits
            if t in executed_times:
                continue

            if now >= t:
                qty = split["qty"]
                lots = split["lots"]

                print(
                    f"\n⏰ TIME HIT → {t} | "
                    f"QTY={qty} | LOTS={lots}"
                )

                result = place_straddle_order(
                    ce_token=CE_TOKEN,
                    pe_token=PE_TOKEN,
                    qty=qty,
                    lots=lots,
                    side=SIDE
                )

                print("✅ ORDER RESPONSE:")
                print(json.dumps(result, indent=2))

                executed_times.add(t)

        # Exit when all splits executed
        if len(executed_times) == len(SPLITS):
            print("\n🎉 ALL SPLIT ORDERS EXECUTED SUCCESSFULLY")
            break

        time.sleep(0.2)
