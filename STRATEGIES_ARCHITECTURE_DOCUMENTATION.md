# Comprehensive Trading Strategies Architecture & Implementation

## Overview

This document provides detailed architecture and working principles for all trading strategies in the Real-Time Options Trading Engine. The system includes four distinct strategies, each designed for different market conditions and risk management approaches.

## Strategy 1: Options Straddle with Order Book Averaging

### Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Entry Phase   │    │   PnL Phase     │    │   Exit Phase    │
│   (Staggered)   │───►│   (Fixed Avg)   │───►│   (SL/Force)    │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
   Order Book API         Fixed Entry Price          LTP Monitoring
   Avg Price Calc       (Frozen @ Entry)         (Dynamic SL Check)
```

### Core Components

#### 1. Strategy1State Class
- **Purpose**: Manages trade lifecycle and state persistence
- **Key Attributes**:
  - `strike, ce_token, pe_token`: Option contract identifiers
  - `entry_avg_price`: Fixed order book average price (frozen at entry completion)
  - `sl_price`: Stop-loss level (entry_avg_price + SL_BUFFER)
  - `remaining_qty`: Quantity left to exit
  - `status`: Current trade status

#### 2. Entry Engine
- **Execution Times**: Configurable staggered entries (e.g., 11:22:30, 11:22:40)
- **Pricing**: Order book average prices (SELL side trades)
- **Quantity**: Dynamic lots per entry based on total quantity
- **Flow**:
  ```
  1. Wait for entry time
  2. Fetch order book avg_price
  3. Execute SELL straddle
  4. Update state and persist to MongoDB
  5. Repeat for all entry times
  ```

#### 3. Monitoring Engine
- **Data Sources**:
  - LTP: Real-time from Redis (for SL checks)
  - Entry Price: Frozen order book average (for PnL calculation)
- **SL Logic**: Combined LTP >= sl_price triggers exit
- **Exit Types**:
  - **SL Exit**: Square-off remaining quantity when SL hit
  - **Force Exit**: Time-based exit at FORCE_EXIT_TIME
- **PnL Calculation**: `(entry_avg_price - combined_ltp) * executed_qty`

#### 4. Persistence Layer
- **MongoDB Collection**: `strategy1_orders`
- **Crash Recovery**: Resume monitoring using stored state
- **Data Fields**: Entry prices, SL levels, remaining quantity, status

### Configuration Parameters
```python
ENTRY_TIMES = [dtime(11, 22, 30), dtime(11, 22, 40)]  # Staggered entries
SL_BUFFER = 5  # Points above entry for SL
FORCE_EXIT_TIME = dtime(11, 25)  # Force exit time
ORDER_BOOK_INTERVAL = 1.0  # Monitoring frequency
```

### Working Flow

1. **Initialization**: Check MongoDB for existing active strategy
2. **Entry Phase**: Execute staggered SELL straddles using order book prices
3. **Monitoring Phase**: Track LTP vs SL, calculate PnL using fixed entry price
4. **Exit Phase**: SL hit or force exit with quantity management
5. **Persistence**: Real-time MongoDB updates for crash recovery

---

## Strategy 2: ATM-Based Multi-Level SL/Target System

### Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Trade Manager │    │   Multi-Level   │    │   Sequential    │
│   (Container)   │    │   SL/Target     │    │   Exit Logic    │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
   Thread per Trade        Lot-wise Levels         1 Lot per Hit
   (Independent)         (Configurable)          (Progressive)
```

### Core Components

#### 1. TradeManager Class
- **Purpose**: Orchestrates multiple concurrent trades
- **Features**:
  - Thread-per-trade architecture
  - Global SL monitoring
  - Redis health checks
  - WebSocket data freshness validation

#### 2. Multi-Level Stop Loss
- **Configuration**:
  ```python
  SL_LEVELS = [23, 24, 26]  # Points above entry per lot
  DEFAULT_MID_SL = 24  # Fallback for extra lots
  ```
- **Logic**: Each lot gets its own SL level in sequence
- **Example**: 3 lots → SL1: entry+23, SL2: entry+24, SL3: entry+26
- **Exit**: 1 lot exits when its SL level is hit

#### 3. Multi-Level Target System
- **Configuration**:
  ```python
  TARGET_LEVELS = [1400, 1500, 1600]  # Points below entry per lot
  DEFAULT_MID_TARGET = 1500  # Fallback for extra lots
  ```
- **Logic**: Profit-taking levels below entry price
- **Exit**: 1 lot exits when its target level is hit

#### 4. Execution Schedule
- **Times**: 24 fixed execution slots (9:16 to 15:00)
- **ATM Selection**: Dynamic strike selection from Redis
- **Quantity**: Fixed lots per trade (LOTS_PER_TRADE = 1)

### Trade Lifecycle

#### Entry Phase
```
1. Wait for execution time
2. Get ATM strike from Redis
3. Lookup CE/PE tokens from token_map
4. Execute SELL straddle at current LTP
5. Initialize SL and target ladders
6. Start monitoring thread
```

#### Monitoring Phase
```
While positions open:
├── Check data freshness (5s timeout)
├── Update PnL for remaining quantity
├── Check multi-level SL conditions
├── Check multi-level target conditions
├── Check global SL (optional)
├── Check time-based exit
└── Publish metrics to Redis
```

#### Exit Phase
```
Per trade monitoring:
├── SL Hit → Exit 1 lot → Increment sl_hit_count → Update ladder
├── Target Hit → Exit 1 lot → Increment target_hit_count → Update ladder
├── Time Exit → Sequential lot exits (1 lot per minute)
└── All lots exited → Close trade
```

### Data Flow

#### Redis Channels
- **strategy2_pnl**: Real-time trade metrics
- **STREAM:PREMUIM**: Legacy channel for UI
- **Global PnL**: Portfolio-level metrics

#### MongoDB Schema
```json
{
  "trade_id": "uuid",
  "ce_token": "token_id",
  "pe_token": "token_id",
  "entry_premium": 150.50,
  "quantity": 65,
  "remaining_quantity": 65,
  "pnl": 245.25,
  "sl_levels": [24, 25, 26],
  "sl_hit_count": 0,
  "target_levels": [1400, 1500, 1600],
  "target_hit_count": 0,
  "status": "OPEN"
}
```

### Risk Management Features

1. **Multi-Level SL**: Progressive risk reduction
2. **Global SL**: Portfolio-level emergency stop
3. **Time-Based Exit**: End-of-day position closure
4. **Data Validation**: WebSocket freshness checks
5. **Redis Health**: Connection monitoring and reconnection

---

## Strategy 3: Lot-wise Staggered SL (Two Implementations)

### Implementation A: Basic Version (Commented)
- **Status**: Reference implementation with commented code
- **Features**: Lot-wise SL without MongoDB persistence
- **Limitation**: No crash recovery capability

### Implementation B: Production Version (Active)

#### Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Strike        │    │   Lot-wise      │    │   MongoDB       │
│   Selection     │    │   SL Levels     │    │   Persistence   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
   Premium Filter         Per-lot SL Calc         Crash Recovery
   (< PREMIUM_THRESHOLD)   (Staggered Points)     (State Restore)
```

### Core Components

#### 1. Strike Selection Engine
- **Premium Filter**: Selects CE/PE under PREMIUM_THRESHOLD (80.0)
- **Highest Premium**: Chooses most expensive options meeting criteria
- **Token Mapping**: Uses pre-loaded token_map for strike resolution

#### 2. SL Point Generation
```python
def generate_sl_points(base_sl: float, lots: int) -> list:
    """
    Staggered SL points for progressive exit
    Examples:
    1 lot:  [base_sl]
    2 lots: [base_sl-1, base_sl]
    3 lots: [base_sl-1, base_sl, base_sl+1]
    4+ lots: [base_sl] * lots (uniform)
    """
```

#### 3. Trade State Management
- **Per-Leg Tracking**: Independent CE/PE monitoring
- **SL Hit Counting**: Tracks exited lots per leg
- **Exit Price Recording**: Historical exit data
- **MongoDB Sync**: Real-time state persistence

#### 4. Recovery System
- **Database Loading**: Restores open trades on restart
- **State Reconstruction**: Rebuilds SL levels and hit counts
- **Continuation**: Resumes monitoring from saved state

### Configuration Parameters
```python
ENTRY_TIMES = [dtime(10,5), dtime(10,20), ...]  # 16 time slots
FORCE_EXIT_TIME = dtime(15,25)  # End-of-day exit
PREMIUM_THRESHOLD = 80.0  # Max premium for selection
SL_PERCENT = 0.30  # 30% of average premium
LOTS = 1  # Lots per trade
```

### Working Flow

#### Initialization
```
1. Load existing trades from MongoDB
2. Reconstruct TradeManager with active positions
3. Resume monitoring threads for open trades
```

#### Main Loop
```
For each entry time:
├── Select best CE/PE under premium threshold
├── Calculate base SL (entry_avg * SL_PERCENT / 2)
├── Generate lot-wise SL points
├── Execute SELL straddle orders
├── Create trade object with SL levels
├── Save to MongoDB
└── Start monitoring thread
```

#### Monitoring Logic
```
Per trade, per leg (CE/PE):
├── Get current LTP
├── Check active SL level for current lot
├── If LTP >= SL level:
│   ├── Exit 1 lot at market
│   ├── Increment sl_hit_count
│   ├── Record exit price/time
│   └── Update MongoDB state
├── Calculate PnL for remaining lots
└── Publish metrics to Redis
```

#### Force Exit
```
At FORCE_EXIT_TIME:
├── Exit all remaining lots per trade
├── Update MongoDB with final status
├── Calculate final PnL
└── Clean up monitoring threads
```

### Data Persistence

#### MongoDB Document Structure
```json
{
  "trade_id": "uuid",
  "strategy": "STRATEGY_3",
  "entry": 125.50,
  "base_sl": 18.83,
  "sl_points": [17.83, 18.83],
  "ce": {
    "token": "ce_token_id",
    "entry": 67.25,
    "sl_levels": [85.08, 86.08],
    "sl_hit_count": 0,
    "exit_prices": [],
    "exit_times": [],
    "pnl": 0.0
  },
  "pe": {
    "token": "pe_token_id",
    "entry": 58.25,
    "sl_levels": [76.08, 77.08],
    "sl_hit_count": 0,
    "exit_prices": [],
    "exit_times": [],
    "pnl": 0.0
  },
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

---

## Strategy 4: ATM-Based Split SL Ladder with Crash Recovery

### Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Entry Phase   │    │   PnL Guard     │    │   Split SL      │
│   (Multi-Lot)  │───►│   (Per Entry)   │───►│   Ladder        │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
   Order Book Avg          Interval Guard          Symmetric Ladder
   Price Capture        (-31,200 threshold)     (Center + Spreads)
```

### Core Components

#### 1. Entry Engine
- **Schedule**: 4 staggered entries (09:16:00 to 09:16:30)
- **Quantity**: Progressive lots (5, 5, 5, 5 lots per entry)
- **Pricing**: Order book average prices post-execution
- **ATM Selection**: Dynamic strike from Redis at entry time

#### 2. PnL Guard System
- **Threshold**: INTERVAL_PNL_GUARD = -31,200
- **Scope**: Per entry interval monitoring
- **Action**: Emergency exit on threshold breach
- **Recovery**: MongoDB-driven position restoration

#### 3. Split SL Ladder Engine
```python
SPLIT_SL_CONFIG = {
    "avg_buffer": 24.0,      # Base buffer above entry
    "interval": 1.0,         # Spacing between levels
    "split_per_side": 1      # Levels above/below center
}
```

#### 4. Liquidity-Aware Exit
- **Market Depth**: Top 5 ask levels analysis
- **Chunked Execution**: Max 26 lots per order
- **Fallback**: Blind execution if depth unavailable

### Split SL Ladder Logic

#### Ladder Generation
```
Center SL = entry_avg + avg_buffer
Levels = [center-interval, center, center+interval] for split_per_side=1

Example: entry_avg=150, avg_buffer=24, interval=1
Levels = [149, 150, 151]  # center = 174 (150+24)
```

#### Lot Distribution
```
For 5 lots with 3 levels:
- Level 149: 2 lots (symmetric distribution)
- Level 150: 1 lot  (center gets extra for odd lots)
- Level 151: 2 lots (symmetric distribution)
```

#### Sequential Exit
```
Monitor combined LTP vs ladder levels
When LTP >= level_price:
├── Exit assigned lots for that level
├── Mark level as executed
├── Update remaining quantity
├── Regenerate ladder for remaining lots
└── Continue monitoring
```

### Working Phases

#### Phase 1: Entry & PnL Guard
```
For each entry slot:
├── Get ATM strike from Redis
├── Execute N lots straddle
├── Fetch order book avg prices
├── Calculate entry_avg = ce_avg + pe_avg
├── Run PnL guard until next entry or end
└── Accumulate position
```

#### Phase 2: Split SL Ladder
```
After all entries complete:
├── Generate symmetric SL ladder
├── Monitor LTP vs ladder levels
├── Exit lots when levels hit
├── Regenerate ladder after exits
├── Continue until all lots exited
└── Force exit at FORCE_EXIT_TIME
```

### Crash Recovery Architecture

#### MongoDB-Driven Recovery
- **Pure Database**: No ATM resolution on restart
- **Stored Tokens**: Uses saved ce_token, pe_token directly
- **State Restoration**: Rebuilds ladder from executed_levels
- **Continuation**: Resumes monitoring from saved state

#### Recovery Flow
```
1. Load existing positions from MongoDB
2. Extract ce_token, pe_token, entry_avg, remaining_qty
3. Reconstruct executed_levels set
4. Regenerate current ladder
5. Resume monitoring threads
6. Continue normal operation
```

### Configuration Parameters
```python
ENTRY_PLAN = [
    {"time": "09:16:00", "lots": 5},
    {"time": "09:16:10", "lots": 5},
    {"time": "09:16:20", "lots": 5},
    {"time": "09:16:30", "lots": 5}
]

SPLIT_SL_CONFIG = {
    "avg_buffer": 24.0,
    "interval": 1.0,
    "split_per_side": 1
}

INTERVAL_PNL_GUARD = -31200
FORCE_EXIT_TIME = dtime(15, 25)
```

### Data Flow

#### Redis Channels
- **strategy4_pnl**: Real-time position metrics
- **STREAM:MARKET_DEPTH**: Market depth subscription

#### MongoDB Collections
- **strategy4_orders**: Position data and state
- **split_sl_config**: Configuration persistence

---

## Comparative Analysis

| Strategy | Entry Method | SL Type | Recovery | Concurrency | Complexity |
|----------|-------------|---------|----------|-------------|------------|
| Strategy 1 | Staggered + Order Book | Fixed Buffer | MongoDB | Single Trade | Medium |
| Strategy 2 | Scheduled ATM | Multi-Level | None | Multi-Trade | High |
| Strategy 3 | Premium Filter | Lot-wise | MongoDB | Multi-Trade | High |
| Strategy 4 | ATM + PnL Guard | Split Ladder | MongoDB | Single Position | Very High |

### Strategy Selection Guidelines

- **Strategy 1**: Simple, reliable, order book accuracy focus
- **Strategy 2**: High-frequency multi-trade with complex SL/target
- **Strategy 3**: Production-grade with crash recovery and staggered SL
- **Strategy 4**: Advanced position management with liquidity awareness

### Common Architectural Patterns

1. **Thread-per-Trade**: Isolated monitoring threads
2. **State Persistence**: MongoDB for crash recovery
3. **Redis Communication**: Real-time metrics and health checks
4. **Order Book Integration**: Accurate pricing and depth analysis
5. **Staggered Execution**: Risk distribution over time
6. **Progressive Exits**: Lot-wise position reduction

This comprehensive architecture enables robust, scalable options trading with sophisticated risk management across multiple market conditions and timeframes.


