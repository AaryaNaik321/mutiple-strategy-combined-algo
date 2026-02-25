import requests
import pandas as pd
import pytz

# ================= CONFIG =================
session_token  = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MTYyLCJnc2NpZCI6Ik0wNDEiLCJicm9rZXIiOiJNYW55b2ciLCJtZXNzYWdlX3JhdGUiOjUsImlhdCI6MTc2OTczOTM4MiwiZXhwIjoxNzY5ODI1NzgyLCJpc3MiOiJhdXRoMCJ9.AyW-dcdQhIWbWFih--hO7EK7EX2kU7i8Nri_0hhrMWKOdxir9rkADmWKBa4eR68vri9FJ4ealKfQzNTU-AT3615V1aVlZ-ToQYHdAYd552cgtrntDDRVKj2goaHDgT9n_2qcWbHozpGPuRJfAFxlsEntiCuRJsMxmFNq_P1I6uxTKcAjnUN_qkXHrWXEtUCDRlQm4z19SAc7m-yoH76dLUHRPRQDgeseojnxUkEB-Y67cUkkyvHsWwmIkzjUuX6p2Z3TVit05mwC1AgXBNvMimeLld7tuZAw9nLue-3_0asc5BAMdXosx4nzhpxed3ET5vAmdGKBwDY7osP2IxxIIL9_RIjavX7TFkzb3x2xmhsG6nghVAmc1rXx6EMkG7SSq3dJ_Wm4oz-OTYqNAcIqn_pxXcSrNKT5DZeRyW_dFhG86q5DeGywM-JraBdTAedmG1tBSg5I718DWEqhuh1pWnZMT514u6O92BQoR-icbbqEXRrkgKWgafTFLNy1Geqr"
BASE_REST_URL = "http://192.168.160.10:3344"
SESSION_TOKEN = session_token  # already logged in

HEADERS = {
    "Authorization": SESSION_TOKEN,
    "Content-Type": "application/json"
}

UTC = pytz.utc
IST = pytz.timezone("Asia/Kolkata")

# ================= API =================

def get_order_book():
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

# ================= CORE LOGIC =================

def calculate_avg_buy_sell_by_time(order_book_json, granularity="minute"):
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
        df["time_bucket"] = df["trade_time"].dt.floor("T")
    elif granularity == "second":
        df["time_bucket"] = df["trade_time"].dt.floor("S")
    else:
        raise ValueError("granularity must be 'minute' or 'second'")

    # Aggregate
    result = (
        df.groupby(["time_bucket", "token", "tradeSymbol", "side_label"])
        .apply(lambda x: pd.Series({
            "date": x["date"].iloc[0],
            "time_hms": x["time_hms"].iloc[0],
            "total_qty": int(x["traded_qty"].sum()),
            "avg_price": round(
                (x["AvgTrdPrice"] * x["traded_qty"]).sum()
                / x["traded_qty"].sum(),
                4
            )
        }))
        .reset_index()
        .sort_values("time_bucket")
    )

    cols = [
        "time_bucket", "date", "time_hms",
        "token", "tradeSymbol", "side_label",
        "total_qty", "avg_price"
    ]
    return result[cols]

# ================= RUN =================

if __name__ == "__main__":

    order_book = get_order_book()

    df_timewise = calculate_avg_buy_sell_by_time(
        order_book,
        granularity="minute"
    )

    print("\n📊 TIME-WISE AVG BUY / SELL (IST)")
    print("=" * 120)
    print(df_timewise.to_string(index=False))
    print("=" * 120)



