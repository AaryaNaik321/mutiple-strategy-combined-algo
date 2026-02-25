from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers.api import router as api_router
from routers.market import router as market_router
from routers.statergy_2 import router as strategy_router

app = FastAPI(
    title="Algo Trading Engine",
    description="Real-time algorithmic trading engine with live PNL streaming",
    version="1.0.0"
)

# Add CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(api_router, prefix="/api", tags=["API"])
app.include_router(market_router, prefix="/market", tags=["Market"])
app.include_router(strategy_router, prefix="/strategy", tags=["Strategy"])

@app.get("/")
async def root():
    return {
        "message": "Algo Trading Engine API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc"
    }
