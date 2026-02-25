# websocket.py
import websocket
import json
import threading
import time
import pandas as pd
import winsound
from redis_store import (
    set_ltp,
    set_index_ltp,
    set_atm
)

# ============================================================
# ALERT SYSTEM
# ============================================================

def alert_sound(times=3):
    """
    Play urgent alert sound for connection issues
    """
    for _ in range(times):
        winsound.Beep(1500, 500)
        time.sleep(0.2)

# ============================================================
# CONFIG
# ============================================================

APOLLO_WS_URL = "ws://192.168.160.10:3032"

# ============================================================
# GLOBAL STATE FOR WS LIVELINESS TRACKING
# ============================================================

LAST_TICK_TIME = 0.0  # Timestamp of last valid market tick (index or option)

SESSION_TOKEN = "$2a$10$1s1s97YN5.3aA12Zkn0qIO"
GSCID = "M041"
GCID = 5

INDEX_TOKEN = "101999957"  # NIFTY 50
EXCEL_PATH_NIFTY = r"C:\Users\user\Desktop\Algo\backend\NIFTY_STRIKE_LADDER_1.xlsx"

# ============================================================
# HELPERS
# ============================================================

def round_atm(val: float) -> int:
    """
    Convert index LTP to nearest ATM strike
    Example: 25687 → 25700
    """
    val = int(val)
    return (val // 50) * 50 + (50 if val % 50 >= 25 else 0)

# ============================================================
# HEARTBEAT (MANDATORY FOR APOLLO)
# ============================================================

def send_heartbeat(ws):
    """
    Apollo closes idle sockets.
    Heartbeat every 20s keeps it alive.
    """
    while True:
        time.sleep(20)
        try:
            ws.send(json.dumps({
                "request": {
                    "data": {
                        "gcid": GCID,
                        "sessionId": SESSION_TOKEN
                    },
                    "response_format": "json",
                    "request_type": "subscribe",
                    "streaming_type": "HeartBeat"
                }
            }))
        except:
            break

# ============================================================
# WEBSOCKET WATCHDOG THREAD
# ============================================================

def websocket_watchdog(ws):
    """
    Background watchdog thread that monitors WS health.
    Runs every 5 seconds, closes WS if no tick received for >10 seconds.
    Stops automatically when WS is closed.
    """
    print("WebSocket watchdog started")

    while True:
        time.sleep(5)  # Check every 5 seconds

        try:
            current_time = time.time()

            # Check if WS is still alive and if data is stale
            if ws.sock and not ws.sock.closed:
                global LAST_TICK_TIME
                time_since_last_tick = current_time - LAST_TICK_TIME

                if time_since_last_tick > 10.0:  # No tick for more than 10 seconds
                    print(f"WARNING: WS STALE - no tick for {time_since_last_tick:.1f}s, reconnecting...")
                    alert_sound(3)  # Urgent alert for stale connection
                    try:
                        ws.close()  # Gracefully close the WebSocket
                        print("WebSocket closed by watchdog")
                    except Exception as e:
                        print(f"❌ Error closing stale WebSocket: {e}")
                    break  # Exit watchdog loop
            else:
                # WebSocket is already closed, exit watchdog
                print("WebSocket watchdog stopped (WS closed)")
                break

        except Exception as e:
            print(f"WebSocket watchdog error: {e}")
            break

# ============================================================
# CALLBACKS
# ============================================================

def on_open(ws):
    """
    Called once TCP + WS handshake is complete
    """
    timestamp = time.strftime("%H:%M:%S", time.localtime())
    print(f"WebSocket connected at {timestamp}")
    winsound.Beep(800, 300)  # Success beep for reconnection

    # ---- LOGIN ----
    try:
        ws.send(json.dumps({
            "request": {
                "data": {
                    "gscid": GSCID,
                    "gcid": GCID,
                    "sessionId": SESSION_TOKEN,
                    "device_type": "0"
                },
                "response_format": "json",
                "request_type": "subscribe",
                "streaming_type": "login"
            }
        }))
        print("Login request sent")
    except Exception as e:
        print(f"Error sending login request: {e}")

    # Start heartbeat in background
    threading.Thread(
        target=send_heartbeat,
        args=(ws,),
        daemon=True
    ).start()

    # Start watchdog thread to monitor WS health
    threading.Thread(
        target=websocket_watchdog,
        args=(ws,),
        daemon=True
    ).start()


def on_message(ws, message):
    """
    Handles ALL incoming messages from Apollo
    """
    try:
        if isinstance(message, bytes):
            message = message.decode("utf-8")
        msg = json.loads(message)
    except Exception as e:
        print(f"Error parsing WebSocket message: {e}")
        return

    try:
        r = msg.get("response", {})
        stype = r.get("streaming_type")

        # ---------------- LOGIN RESPONSE ----------------
        if stype == "LoginResponse":
            print("Login successful")
            return

        # ---------------- INDEX DATA ----------------
        if stype == "index":
            data = r.get("data", {})
            ltp = data.get("ltp")

            if ltp:
                ltp = float(ltp)

            # Store + publish via Redis
            set_index_ltp(ltp)

            atm = round_atm(ltp)
            set_atm(atm)

            # Update global tick timestamp
            LAST_TICK_TIME = time.time()

            print(f"INDEX | LTP={ltp} | ATM={atm} | Tick: {LAST_TICK_TIME:.1f}")
            return

        # ---------------- OPTION DATA ----------------
        if stype == "marketPicture":
            data = r.get("data", {})
            token = data.get("symbol")
            ltp = data.get("ltp")

            if token and ltp:
                ltp = float(ltp)

                # Store + publish via Redis
                set_ltp(token, ltp)

                # Update global tick timestamp
                LAST_TICK_TIME = time.time()

                print(f"TOKEN={token} | LTP={ltp} | Tick: {LAST_TICK_TIME:.1f}")
            return

    except Exception as e:
        print(f"Error processing WebSocket message: {e}")
        # Don't return - allow message processing to continue


def on_error(ws, error):
    timestamp = time.strftime("%H:%M:%S", time.localtime())
    print(f"WebSocket error at {timestamp}: {error}")


def on_close(ws, code, msg):
    timestamp = time.strftime("%H:%M:%S", time.localtime())
    print(f"WebSocket closed at {timestamp} | Code: {code} | Message: {msg}")
    alert_sound(5)  # Urgent alert for connection loss

# ============================================================
# AUTO-RECONNECT WS LOOP
# ============================================================

def start_ws(tokens: list[str]):
    """
    Starts WS with auto-reconnect loop.
    On any close/error/watchdog-triggered close:
    - Sleep 3 seconds
    - Recreate WebSocketApp
    - Re-login
    - Re-subscribe all required streams
    """
    reconnect_count = 0

    while True:
        try:
            reconnect_count += 1
            timestamp = time.strftime("%H:%M:%S", time.localtime())

            print(f"\nWS RECONNECT #{reconnect_count} at {timestamp}")

            ws = websocket.WebSocketApp(
                APOLLO_WS_URL,
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close
            )

            # Start WebSocket in background thread
            ws_thread = threading.Thread(
                target=lambda: ws.run_forever(
                    ping_interval=30,
                    ping_timeout=10
                ),
                daemon=True
            )
            ws_thread.start()

            # Give login time to complete
            time.sleep(3)

            # ========================================================
            # STEP 1: UNSUBSCRIBE DEFAULT INDEX (MANDATORY)
            # ========================================================

            print("Unsubscribing default index feed")

            try:
                ws.send(json.dumps({
                    "request": {
                        "data": {
                            "symbols": [{"symbol": INDEX_TOKEN}]
                        },
                        "response_format": "json",
                        "gscid": GSCID,
                        "gcid": GCID,
                        "request_type": "unsubscribe",
                        "streaming_type": "index"
                    }
                }))
            except Exception as e:
                print(f"Error unsubscribing default index: {e}")

            time.sleep(1)

            # ========================================================
            # STEP 2: SUBSCRIBE INDEX (CLEAN)
            # ========================================================

            print("Subscribing to index")

            try:
                ws.send(json.dumps({
                    "request": {
                        "data": {
                            "symbols": [{"symbol": INDEX_TOKEN}]
                        },
                        "response_format": "json",
                        "gscid": GSCID,
                        "gcid": GCID,
                        "request_type": "subscribe",
                        "streaming_type": "index"
                    }
                }))
            except Exception as e:
                print(f"Error subscribing to index: {e}")

            time.sleep(0.5)

            # ========================================================
            # STEP 3: SUBSCRIBE ALL OPTION TOKENS
            # ========================================================

            print(f"Subscribing to {len(tokens)} option tokens")

            try:
                ws.send(json.dumps({
                    "request": {
                        "data": {
                            "symbols": [{"symbol": t} for t in tokens]
                        },
                        "response_format": "json",
                        "gscid": GSCID,
                        "gcid": GCID,
                        "request_type": "subscribe",
                        "streaming_type": "marketPicture"
                    }
                }))
                print("Subscriptions complete")
            except Exception as e:
                print(f"Error subscribing to option tokens: {e}")

            # Wait for WebSocket thread to finish (will happen on close/error)
            ws_thread.join()

        except KeyboardInterrupt:
            print("\nWebSocket auto-reconnect stopped by user")
            break
        except Exception as e:
            print(f"WebSocket auto-reconnect error: {e}")

        # Sleep before reconnecting (unless interrupted)
        try:
            print("Sleeping 3 seconds before reconnect...")
            time.sleep(3)
        except KeyboardInterrupt:
            print("\nWebSocket auto-reconnect interrupted")
            break

# ============================================================
# TOKEN LOADER
# ============================================================

def load_tokens():
    """
    Loads all CE + PE Greek tokens from Excel
    """
    df = pd.read_excel(EXCEL_PATH_NIFTY)

    ce = df["CE_GreekToken"].dropna().astype(str).tolist()
    pe = df["PE_GreekToken"].dropna().astype(str).tolist()

    return sorted(set(ce + pe))

# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    tokens = load_tokens()
    start_ws(tokens)

    print("Market data streaming...")
    while True:
        time.sleep(0.1)
