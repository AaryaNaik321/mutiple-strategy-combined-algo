
# """
# Algo Trading Engine - FastAPI Server
# Provides REST API endpoints for controlling trading operations
# """
# import sys
# import os

# # Add the backend directory to Python path for proper imports
# sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# from fastapi import FastAPI
# from fastapi.middleware.cors import CORSMiddleware
# from routers.api import router as api_router
# from routers.market import router as market_router

# app = FastAPI(
#     title="Algo Trading Engine",
#     description="Real-time algorithmic trading engine with live PNL streaming",
#     version="1.0.0"
# )

# # Add CORS middleware for frontend integration
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],  # Configure appropriately for production
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # Include routers with proper prefixes
# app.include_router(api_router, prefix="/api", tags=["Trading API"])

# @app.get("/")
# async def root():
#     """
#     Root endpoint with API information
#     """
#     return {
#         "message": "Algo Trading Engine API",
#         "version": "1.0.0",
#         "docs": "/docs",
#         "redoc": "/redoc",
#         "endpoints": {
#             "trading": "/api/strategy2/*",
#             "market_data": "/api/market/*",
#             "system": "/api/system/*"
#         }
#     }

# @app.get("/health")
# async def health_check():
#     """
#     Health check endpoint
#     """
#     return {"status": "healthy", "service": "algo-trading-engine"}

# if __name__ == "__main__":
#     import uvicorn
#     print("🚀 Starting Algo Trading Engine FastAPI Server")
#     print("="*60)
#     print("📊 Available endpoints:")
#     print("   • GET / - API information")
#     print("   • GET /health - Health check")
#     print("   • GET /docs - Interactive API documentation")
#     print("   • GET /redoc - Alternative API documentation")
#     print("   • POST /api/strategy2/start - Start Strategy2")
#     print("   • POST /api/strategy2/stop - Stop Strategy2")
#     print("   • GET /api/strategy2/live-pnl - Live PNL streaming")
#     print("   • POST /api/market/ws/start - Start market WebSocket")
#     print("   • POST /api/market/ws/stop - Stop market WebSocket")
#     print("   • GET /api/market/index-ltp - Live index LTP streaming")
#     print("   • GET /api/system/status - System status")
#     print("="*60)
#     print("🌐 Server will be available at: http://localhost:8000")
#     print("📚 API Docs: http://localhost:8000/docs")
#     print("="*60)

#     uvicorn.run(
#         "main:app",
#         host="0.0.0.0",
#         port=8000,
#         reload=True,
#         log_level="info"
#     )

"""
Main Orchestrator
Starts WebSocket data feed and trading strategy
"""
from market_ws import start_ws, load_tokens
from strategy2 import run_strategy_2
from token_map_loader import token_map
import threading
import time

def main():
    print("Starting Algo Trading Engine")
    print("="*50)

    # Load all tokens for WebSocket subscription
    all_tokens = load_tokens()
    print(f"Loaded {len(all_tokens)} tokens for market data")

    # Start WebSocket connection in background thread
    print("Starting WebSocket connection...")
    threading.Thread(
        target=start_ws,
        args=(all_tokens,),
        daemon=True
    ).start()

    # Wait a bit for WebSocket to establish connection
    print("Waiting for WebSocket connection...")
    time.sleep(3)

    # Start the trading strategy
    print("Starting Strategy-2...")
    try:
        run_strategy_2(token_map)
    except KeyboardInterrupt:
        print("\nStrategy stopped by user")
    except Exception as e:
        print(f"\nStrategy error: {e}")

if __name__ == "__main__":
    main() 