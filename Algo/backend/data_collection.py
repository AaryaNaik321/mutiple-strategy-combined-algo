#!/usr/bin/env python3
"""
Minute-wise CE + PE Data Collector (IST Timezone)
Collects LTP data for a single CE-PE pair and stores in MongoDB with IST timestamps
"""

import time
import redis
from datetime import datetime
from pymongo import MongoClient
from typing import Optional
import pytz

# ============================================================
# CONFIGURATION
# ============================================================

# IST Timezone
IST = pytz.timezone('Asia/Kolkata')

class Config:
    """Centralized configuration"""
    
    # Token Configuration
    CE_TOKEN = "102049787"
    CE_SYMBOL = "NIFTY2620325100CE"
    
    PE_TOKEN = "102049788"
    PE_SYMBOL = "NIFTY2620325100PE"
    
    # Redis Configuration
    REDIS_HOST = "localhost"
    REDIS_PORT = 6379
    REDIS_LTP_HASH = "LTP"
    
    # MongoDB Configuration
    MONGO_URI = "mongodb://localhost:27017"
    MONGO_DB = "Algo_trading"
    MONGO_COLLECTION = "market_data"
    
    # Timing
    POLL_INTERVAL = 0.5  # seconds


# ============================================================
# DATA COLLECTOR
# ============================================================

class MinuteDataCollector:
    """Collects and stores minute-wise CE+PE data with IST timestamps"""
    
    def __init__(self):
        # Redis connection
        self.redis_client = redis.Redis(
            host=Config.REDIS_HOST,
            port=Config.REDIS_PORT,
            decode_responses=True
        )
        
        # MongoDB connection
        self.mongo_client = MongoClient(Config.MONGO_URI)
        self.db = self.mongo_client[Config.MONGO_DB]
        self.collection = self.db[Config.MONGO_COLLECTION]
        
        # Minute buffer
        self.minute_buffer = {
            "ce_ltp": None,
            "pe_ltp": None
        }
        
        # Track current minute (IST)
        self.current_minute = datetime.now(IST).minute
        
        print("✅ Connections established (IST mode)")
        print(f"   Current IST time: {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S %Z')}")
    
    def get_ltp(self, token: str) -> Optional[float]:
        """Get LTP from Redis"""
        try:
            ltp = self.redis_client.hget(Config.REDIS_LTP_HASH, token)
            return float(ltp) if ltp else None
        except Exception as e:
            print(f"❌ Redis error for token {token}: {e}")
            return None
    
    def update_buffer(self):
        """Update minute buffer with latest LTP values"""
        ce_ltp = self.get_ltp(Config.CE_TOKEN)
        pe_ltp = self.get_ltp(Config.PE_TOKEN)
        
        if ce_ltp is not None:
            self.minute_buffer["ce_ltp"] = ce_ltp
        
        if pe_ltp is not None:
            self.minute_buffer["pe_ltp"] = pe_ltp
    
    def flush_to_mongodb(self):
        """Flush minute buffer to MongoDB with IST timestamp"""
        ce_ltp = self.minute_buffer["ce_ltp"]
        pe_ltp = self.minute_buffer["pe_ltp"]
        
        # Skip if no data collected
        if ce_ltp is None or pe_ltp is None:
            print(f"\n⚠️  Skipping flush - incomplete data (CE: {ce_ltp}, PE: {pe_ltp})")
            return
        
        # Create IST timestamp for this minute (round down to minute boundary)
        timestamp = datetime.now(IST).replace(second=0, microsecond=0)
        
        # Create document
        document = {
            "ce_token": Config.CE_TOKEN,
            "pe_token": Config.PE_TOKEN,
            "ce_symbol": Config.CE_SYMBOL,
            "pe_symbol": Config.PE_SYMBOL,
            "ce_ltp": round(ce_ltp, 2),
            "pe_ltp": round(pe_ltp, 2),
            "combined_ltp": round(ce_ltp + pe_ltp, 2),
            "timestamp": timestamp,  # IST timezone-aware datetime
            "timezone": "Asia/Kolkata"
        }
        
        try:
            self.collection.insert_one(document)
            print(f"\n🟢 Stored @ {timestamp.strftime('%Y-%m-%d %H:%M:%S %Z')} | "
                  f"CE: {ce_ltp:.2f} | PE: {pe_ltp:.2f} | Combined: {ce_ltp + pe_ltp:.2f}")
        except Exception as e:
            print(f"\n❌ MongoDB insert failed: {e}")
        
        # Reset buffer
        self.minute_buffer = {
            "ce_ltp": None,
            "pe_ltp": None
        }
    
    def check_minute_boundary(self) -> bool:
        """Check if minute boundary crossed (IST)"""
        now = datetime.now(IST)
        
        if now.minute != self.current_minute:
            self.current_minute = now.minute
            return True
        
        return False
    
    def run(self):
        """Main collection loop"""
        print("\n" + "="*60)
        print("📡 MINUTE-WISE DATA COLLECTOR STARTED (IST)")
        print("="*60)
        print(f"CE Token: {Config.CE_TOKEN} ({Config.CE_SYMBOL})")
        print(f"PE Token: {Config.PE_TOKEN} ({Config.PE_SYMBOL})")
        print(f"Poll Interval: {Config.POLL_INTERVAL}s")
        print("="*60 + "\n")
        
        try:
            while True:
                # Check if minute boundary crossed (IST)
                if self.check_minute_boundary():
                    self.flush_to_mongodb()
                
                # Update buffer with latest LTPs
                self.update_buffer()
                
                # Display current buffer state (IST time)
                ce = self.minute_buffer["ce_ltp"]
                pe = self.minute_buffer["pe_ltp"]
                if ce is not None and pe is not None:
                    combined = ce + pe
                    now = datetime.now(IST).strftime("%H:%M:%S")
                    print(f"[{now} IST] CE: {ce:7.2f} | PE: {pe:7.2f} | Combined: {combined:7.2f}", end='\r')
                
                # Sleep before next poll
                time.sleep(Config.POLL_INTERVAL)
        
        except KeyboardInterrupt:
            print("\n\n🛑 Stopping data collector...")
            self.stop()
    
    def stop(self):
        """Cleanup and close connections"""
        # Flush any remaining data
        if self.minute_buffer["ce_ltp"] is not None and self.minute_buffer["pe_ltp"] is not None:
            print("📝 Flushing final data...")
            self.flush_to_mongodb()
        
        # Close connections
        self.redis_client.close()
        self.mongo_client.close()
        
        print("✅ Connections closed")
        print("🏁 Data collector stopped")


# ============================================================
# ENTRY POINT
# ============================================================

def main():
    """Main entry point"""
    collector = MinuteDataCollector()
    collector.run()


if __name__ == "__main__":
    main()