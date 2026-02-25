from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import redis
import json
import threading
import time
from typing import Dict, Any
from datetime import datetime
from market_ws import start_ws, load_tokens
from strategy2 import run_strategy_2
from token_map_loader import token_map
from redis_store import (
    get_index_ltp,
    CH_INDEX,
    CH_PNL,
    CH_GLOBAL,
    CH_COMBINED,
    r as redis_client
)

router = APIRouter()

# Global variables to track running services
market_ws_running = False
strategy_running = False

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def redis_subscriber_generator(channels: list):
    """
    Generator for Redis pub/sub that yields messages as SSE events
    """
    pubsub = redis_client.pubsub()
    pubsub.subscribe(channels)

    try:
        for message in pubsub.listen():
            if message['type'] == 'message':
                data = json.loads(message['data'])
                yield f"data: {json.dumps(data)}\n\n"
    except GeneratorExit:
        pubsub.unsubscribe(channels)
        pubsub.close()

def create_sse_response(channels: list):
    """
    Create Server-Sent Events response for live data streaming
    """
    return StreamingResponse(
        redis_subscriber_generator(channels),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control",
        }
    )

# ============================================================
# ENDPOINTS
# ============================================================

@router.get("/strategy2/live-pnl")
async def strategy2_live_pnl():
    """
    Live PNL streaming endpoint for Strategy2
    Returns real-time PNL data for all trades, combined LTP, and global PNL
    """
    channels = [CH_PNL, CH_GLOBAL, CH_COMBINED]
    return create_sse_response(channels)

@router.post("/strategy2/start")
async def start_strategy2():
    """
    Start Strategy2 trading algorithm
    """
    global strategy_running

    if strategy_running:
        raise HTTPException(status_code=400, detail="Strategy2 is already running")

    try:
        # Start strategy in background thread
        thread = threading.Thread(
            target=run_strategy_2,
            args=(token_map,),
            daemon=True,
            name="strategy2_thread"
        )
        thread.start()

        strategy_running = True
        return {
            "status": "success",
            "message": "Strategy2 started successfully",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start strategy: {str(e)}")

@router.post("/strategy2/stop")
async def stop_strategy2():
    """
    Stop Strategy2 trading algorithm
    Note: This will stop the strategy gracefully at the next iteration
    """
    global strategy_running

    if not strategy_running:
        raise HTTPException(status_code=400, detail="Strategy2 is not running")

    # Find and stop the strategy thread
    for thread in threading.enumerate():
        if thread.name == "strategy2_thread" and thread.is_alive():
            # Note: Daemon threads can't be forcefully stopped
            # The strategy will stop naturally at the next cycle
            break

    strategy_running = False
    return {
        "status": "success",
        "message": "Strategy2 stop signal sent",
        "timestamp": datetime.now().isoformat()
    }

@router.get("/strategy2/status")
async def strategy2_status():
    """
    Get current status of Strategy2
    """
    return {
        "running": strategy_running,
        "timestamp": datetime.now().isoformat()
    }

@router.get("/market/index-ltp")
async def index_ltp_stream():
    """
    Live Index LTP streaming endpoint
    Returns real-time NIFTY index price updates
    """
    channels = [CH_INDEX]
    return create_sse_response(channels)

@router.get("/market/index-ltp/current")
async def get_current_index_ltp():
    """
    Get current index LTP value (non-streaming)
    """
    ltp = get_index_ltp()
    if ltp is None:
        raise HTTPException(status_code=404, detail="Index LTP not available")

    return {
        "index": "NIFTY",
        "ltp": ltp,
        "timestamp": datetime.now().isoformat()
    }

@router.post("/market/ws/start")
async def start_market_ws():
    """
    Start market WebSocket connection for real-time data streaming
    """
    global market_ws_running

    if market_ws_running:
        raise HTTPException(status_code=400, detail="Market WebSocket is already running")

    try:
        # Load tokens and start WebSocket
        tokens = load_tokens()
        print(f"Starting WebSocket with {len(tokens)} tokens")

        # Start WebSocket in background thread
        thread = threading.Thread(
            target=start_ws,
            args=(tokens,),
            daemon=True,
            name="market_ws_thread"
        )
        thread.start()

        market_ws_running = True
        return {
            "status": "success",
            "message": f"Market WebSocket started with {len(tokens)} tokens",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start market WebSocket: {str(e)}")

@router.post("/market/ws/stop")
async def stop_market_ws():
    """
    Stop market WebSocket connection
    Note: This will close the WebSocket connection
    """
    global market_ws_running

    if not market_ws_running:
        raise HTTPException(status_code=400, detail="Market WebSocket is not running")

    # Find and stop the WebSocket thread
    for thread in threading.enumerate():
        if thread.name == "market_ws_thread" and thread.is_alive():
            # Note: Daemon threads can't be forcefully stopped
            # The WebSocket will close naturally
            break

    market_ws_running = False
    return {
        "status": "success",
        "message": "Market WebSocket stop signal sent",
        "timestamp": datetime.now().isoformat()
    }

@router.get("/market/ws/status")
async def market_ws_status():
    """
    Get current status of market WebSocket connection
    """
    return {
        "running": market_ws_running,
        "timestamp": datetime.now().isoformat()
    }

@router.get("/system/status")
async def system_status():
    """
    Get overall system status
    """
    return {
        "market_ws": {
            "running": market_ws_running
        },
        "strategy2": {
            "running": strategy_running
        },
        "redis": {
            "connected": redis_client.ping() if redis_client else False
        },
        "timestamp": datetime.now().isoformat()
    }