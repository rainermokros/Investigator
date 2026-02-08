-- Create Executions Delta Lake Table
--
-- This table stores historical execution data for parameter tuning.
-- Used by ParameterTuner to calculate optimal execution tolerances.
--
-- Schema:
-- - execution_id: Unique execution identifier
-- - timestamp: Execution timestamp
-- - symbol: Underlying symbol (SPY, QQQ, IWM, etc.)
-- - strategy_type: Strategy type (IRON_CONDOR, VERTICAL_SPREAD, etc.)
--
-- Order details:
-- - order_id: Order ID from broker
-- - action: BUY or SELL
-- - right: CALL or PUT
-- - strike: Option strike price
-- - expiration: Option expiration date
-- - quantity: Number of contracts
--
-- Price data at entry:
-- - limit_price: Limit price for order
-- - bid_at_entry: Bid price at order entry
-- - ask_at_entry: Ask price at order entry
-- - mid_at_entry: Midpoint at order entry
--
-- Fill data:
-- - status: FILLED, PARTIAL, CANCELLED
-- - fill_price: Actual fill price
-- - filled_at: Fill timestamp
--
-- Calculated metrics:
-- - slippage_pct: Slippage vs midpoint (%)
-- - fill_time_sec: Time to fill (seconds)
--
-- Context:
-- - iv_rank: IV rank at entry
-- - vix: VIX at entry
-- - regime: Market regime at entry
--
-- Partitioning:
-- - Partitioned by symbol for efficient queries
-- - Date column for time-based filtering

CREATE TABLE IF NOT EXISTS data.lake.executions (
    -- Execution metadata
    execution_id STRING,
    timestamp TIMESTAMP,
    symbol STRING,
    strategy_type STRING,

    -- Order details
    order_id STRING,
    action STRING,              -- BUY or SELL
    right STRING,               -- CALL or PUT
    strike FLOAT,
    expiration DATE,
    quantity INT,

    -- Price data at entry
    limit_price FLOAT,
    bid_at_entry FLOAT,
    ask_at_entry FLOAT,
    mid_at_entry FLOAT,

    -- Fill data
    status STRING,              -- FILLED, PARTIAL, CANCELLED
    fill_price FLOAT,
    filled_at TIMESTAMP,

    -- Calculated metrics
    slippage_pct FLOAT,         -- Calculated from mid
    fill_time_sec FLOAT,        -- Time to fill

    -- Context
    iv_rank FLOAT,
    vix FLOAT,
    regime STRING,
    date DATE                   -- For partitioning
) USING DELTA PARTITIONED BY (symbol);

-- Optimize with Z-ordering on date for time-series queries
OPTIMIZE data.lake.executions ZORDER BY (date);

-- Enable time travel for versioning
ALTER TABLE data.lake.executions SET TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true',
    'delta.logRetentionDuration' = 'interval 30 days',
    'delta.deletedFileRetentionDuration' = 'interval 7 days'
);
