# V5 Delta Lake Schema Design

**Date:** 2026-01-17
**Storage Engine:** Delta Lake (Parquet format)
**Compute Engine:** Polars (for performance, no Spark dependency)

---

## Schema Design Principles

From `delta-lake-lakehouse-architecture` skill:

1. **ACID Transactions** - All writes must be atomic, consistent, isolated, durable
2. **Partition by Date** - NOT by symbol (prevents small file problem)
3. **Financial Precision** - Use `Decimal(10,3)` for prices
4. **Time Travel Enabled** - Every commit creates immutable snapshot
5. **Schema Evolution Controlled** - Disable auto-merge in production
6. **MVCC Concurrency** - Writes don't block reads

---

## Table Schemas

### 1. option_snapshots (Raw IB Options Data)

**Purpose:** Store raw options market data from Interactive Brokers

**Partitioning:** `snapshot_date` (daily partition)
**Z-Ordering:** `(symbol, expiration_date, strike)` for efficient filtering

**Schema:**
```python
schema = pa.schema([
    # Metadata
    ('snapshot_date', pa.date32()),           # Partition key
    ('snapshot_timestamp', pa.timestamp('ns')), # When data was fetched
    ('symbol', pa.string()),                  # Underlying symbol (SPY, QQQ, IWM)
    ('conid', pa.int64()),                    # IB contract ID

    # Contract Specification
    ('expiration_date', pa.date32()),         # Option expiration date
    ('strike', pa.decimal128(10, 3)),         # Strike price (decimal precision)
    ('right', pa.string()),                   # 'CALL' or 'PUT'
    ('exchange', pa.string()),                # 'SMART'
    ('currency', pa.string()),                # 'USD'

    # Market Data
    ('bid', pa.decimal128(10, 3)),            # Bid price
    ('ask', pa.decimal128(10, 3)),            # Ask price
    ('mid', pa.decimal128(10, 3)),            # Midpoint (bid+ask)/2
    ('last', pa.decimal128(10, 3)),           # Last trade price
    ('volume', pa.int64()),                   # Daily volume
    ('open_interest', pa.int64()),            # Open interest

    # Greeks (from IB modelGreeks)
    ('delta', pa.float64()),                  # Delta
    ('gamma', pa.float64()),                  # Gamma
    ('theta', pa.float64()),                  # Theta
    ('vega', pa.float64()),                   # Vega
    ('implied_volatility', pa.float64()),     # IV (from modelGreeks.impliedVol)

    # Data Quality
    ('batch_id', pa.string()),                # For idempotent writes (symbol_timestamp)
])
```

**Primary Key:** `(snapshot_date, symbol, expiration_date, strike, right, batch_id)`

**Storage Location:** `v5/data/lake/option_snapshots/`

---

### 2. market_data_daily (Aggregated OHLCV)

**Purpose:** Daily OHLCV bars for underlying assets

**Partitioning:** `date`
**Z-Ordering:** `(symbol, date)`

**Schema:**
```python
schema = pa.schema([
    # Metadata
    ('date', pa.date32()),                    # Partition key
    ('symbol', pa.string()),                  # Underlying symbol
    ('what_to_show', pa.string()),            # 'TRADES', 'OPTION_IMPLIED_VOLATILITY', etc
    ('sec_type', pa.string()),                # 'STK', 'IND', 'FUT'

    # OHLCV Data
    ('open', pa.decimal128(10, 3)),
    ('high', pa.decimal128(10, 3)),
    ('low', pa.decimal128(10, 3)),
    ('close', pa.decimal128(10, 3)),
    ('volume', pa.int64()),
    ('average', pa.decimal128(10, 3)),        # VWAP
    ('bar_count', pa.int64()),                # Number of trades
])
```

**Primary Key:** `(date, symbol, what_to_show)`

**Storage Location:** `v5/data/lake/market_data_daily/`

---

### 3. features_normalized (ML-Ready Features)

**Purpose:** Z-score normalized features for ML model consumption

**Partitioning:** `date`
**Z-Ordering:** `(symbol, feature_name)`

**Schema:**
```python
schema = pa.schema([
    # Metadata
    ('date', pa.date32()),                    # Partition key
    ('symbol', pa.string()),                  # Underlying symbol

    # Normalized Features (z-score, lag=1 to prevent data leakage)
    # 30 trades features from V4
    ('intrabar_strength', pa.float64()),
    ('wick_body_ratio', pa.float64()),
    ('upper_wick', pa.float64()),
    ('lower_wick', pa.float64()),
    ('price_efficiency_ratio', pa.float64()),
    ('average_deviation', pa.float64()),
    ('volume_concentration', pa.float64()),
    ('avg_position_strength', pa.float64()),
    ('trade_size', pa.float64()),
    ('trade_impact', pa.float64()),
    ('avg_dev_norm', pa.float64()),
    ('close_vs_avg', pa.float64()),
    ('open_efficiency', pa.float64()),
    ('midpoint_bias', pa.float64()),
    ('close_position', pa.float64()),
    ('open_position', pa.float64()),
    ('body_midpoint', pa.float64()),
    ('volume_per_price', pa.float64()),
    ('trade_velocity', pa.float64()),
    ('volume_intensity', pa.float64()),
    ('bar_count_efficiency', pa.float64()),
    ('volume_range_pressure', pa.float64()),
    ('total_wick_ratio', pa.float64()),
    ('wick_imbalance', pa.float64()),
    ('body_symmetry', pa.float64()),
    ('trade_density', pa.float64()),
    ('average_reversion', pa.float64()),
    ('range_utilization', pa.float64()),
    ('volume_average_gap', pa.float64()),
    ('body_position', pa.float64()),

    # 45 IV features
    ('iv_premium_shift', pa.float64()),
    ('iv_expectation_range', pa.float64()),
    ('iv_richness', pa.float64()),
    ('iv_cheapness', pa.float64()),
    ('iv_momentum', pa.float64()),
    ('iv_skew_direction', pa.float64()),
    ('option_demand_pressure', pa.float64()),
    ('iv_buying_interest', pa.float64()),
    ('iv_selling_pressure', pa.float64()),
    ('iv_accumulation', pa.float64()),
    ('iv_distribution', pa.float64()),
    ('iv_absorption', pa.float64()),
    ('fear_gauge_shift', pa.float64()),
    ('complacency_gauge', pa.float64()),
    ('iv_panic_ratio', pa.float64()),
    ('iv_stress_test', pa.float64()),
    ('market_anxiety', pa.float64()),
    ('iv_relaxation', pa.float64()),
    ('iv_efficiency', pa.float64()),
    ('iv_mean_reversion', pa.float64()),
    ('iv_oscillation', pa.float64()),
    ('iv_stabilization', pa.float64()),
    ('iv_convergence', pa.float64()),
    ('iv_regime_level', pa.float64()),
    ('iv_trend_strength', pa.float64()),
    ('iv_body_ratio', pa.float64()),
    ('iv_wick_ratio', pa.float64()),
    ('iv_upper_rejection', pa.float64()),
    ('iv_lower_support', pa.float64()),
    ('iv_crush_potential', pa.float64()),
    ('iv_expansion_room', pa.float64()),
    ('iv_asymmetry', pa.float64()),
    ('premium_exhaustion', pa.float64()),
    ('iv_recovery_strength', pa.float64()),
    ('iv_peak_decay', pa.float64()),
    ('iv_volatility', pa.float64()),
    ('iv_midpoint_cross', pa.float64()),
    ('iv_body_position', pa.float64()),
    ('iv_center_gravity', pa.float64()),
    ('iv_premium_gradient', pa.float64()),

    # 4 HV features
    ('hv_low', pa.float64()),
    ('hv_high', pa.float64()),
    ('hv_close', pa.float64()),
    ('hv_open', pa.float64()),

    # 40 trend/momentum/alpha/volume features
    # momentum_1d ... momentum_10d
    # trend_z_10 ... trend_z_100
    # alpha_1d ... alpha_10d
    # volume_ratio_1d ... volume_ratio_10d
])
```

**Storage Location:** `v5/data/lake/features_normalized/`

**Note:** New features (momentum, trend, alpha, volume) will be stored in separate table `features_technical`

---

### 4. features_technical (Technical Indicators)

**Purpose:** Trend, momentum, alpha, volume features (40 features)

**Partitioning:** `date`
**Z-Ordering:** `(symbol, feature_name)`

**Schema:**
```python
schema = pa.schema([
    # Metadata
    ('date', pa.date32()),
    ('symbol', pa.string()),

    # Momentum features (10)
    ('momentum_1d', pa.float64()),
    ('momentum_2d', pa.float64()),
    ('momentum_3d', pa.float64()),
    ('momentum_4d', pa.float64()),
    ('momentum_5d', pa.float64()),
    ('momentum_6d', pa.float64()),
    ('momentum_7d', pa.float64()),
    ('momentum_8d', pa.float64()),
    ('momentum_9d', pa.float64()),
    ('momentum_10d', pa.float64()),

    # Trend features (10)
    ('trend_z_10', pa.float64()),
    ('trend_z_20', pa.float64()),
    ('trend_z_30', pa.float64()),
    ('trend_z_40', pa.float64()),
    ('trend_z_50', pa.float64()),
    ('trend_z_60', pa.float64()),
    ('trend_z_70', pa.float64()),
    ('trend_z_80', pa.float64()),
    ('trend_z_90', pa.float64()),
    ('trend_z_100', pa.float64()),

    # Alpha features (10)
    ('alpha_1d', pa.float64()),
    ('alpha_2d', pa.float64()),
    ('alpha_3d', pa.float64()),
    ('alpha_4d', pa.float64()),
    ('alpha_5d', pa.float64()),
    ('alpha_6d', pa.float64()),
    ('alpha_7d', pa.float64()),
    ('alpha_8d', pa.float64()),
    ('alpha_9d', pa.float64()),
    ('alpha_10d', pa.float64()),

    # Volume ratio features (10)
    ('volume_ratio_1d', pa.float64()),
    ('volume_ratio_2d', pa.float64()),
    ('volume_ratio_3d', pa.float64()),
    ('volume_ratio_4d', pa.float64()),
    ('volume_ratio_5d', pa.float64()),
    ('volume_ratio_6d', pa.float64()),
    ('volume_ratio_7d', pa.float64()),
    ('volume_ratio_8d', pa.float64()),
    ('volume_ratio_9d', pa.float64()),
    ('volume_ratio_10d', pa.float64()),
])
```

**Storage Location:** `v5/data/lake/features_technical/`

---

### 5. predictions (Daily ML Predictions)

**Purpose:** Store daily trading predictions from XGBoost models

**Partitioning:** `prediction_date`
**Z-Ordering:** `(symbol, prediction_date)`

**Schema:**
```python
schema = pa.schema([
    # Metadata
    ('prediction_date', pa.date32()),         # Prediction is FOR this date
    ('feature_date', pa.date32()),           # Based on features from this date
    ('symbol', pa.string()),                  # Underlying symbol
    ('created_at', pa.timestamp('ns')),      # When prediction was generated

    # Prediction Results
    ('prediction', pa.int8()),                # 0 (DOWN) or 1 (UP)
    ('probability', pa.float64()),            # Probability score (0.0 - 1.0)
    ('confidence', pa.string()),              # 'HIGH', 'MEDIUM', 'LOW'

    # Model Metadata
    ('model_version', pa.string()),           # e.g., 'v4_1.0'
    ('model_type', pa.string()),              # e.g., 'XGBClassifier'
    ('feature_count', pa.int32()),            # Number of features used

    # Backtesting (filled later)
    ('actual_return', pa.float64()),          # Actual next-day return (for validation)
    ('correct', pa.bool_()),                  # Was prediction correct?
])
```

**Primary Key:** `(prediction_date, symbol)`

**Storage Location:** `v5/data/lake/predictions/`

---

## Storage Configuration

### Delta Lake Table Properties

```python
# Enable ACID transactions
configuration = {
    # Prevent data corruption
    'delta.schema.enforcement': 'true',        # Reject bad data
    'delta.enableSchemaEvolution': 'false',    # No auto-changes

    # Time travel settings
    'delta.logRetentionDuration': 'interval 90 days',  # Keep 90 days of history
    'delta.deletedFileRetentionDuration': 'interval 7 days',

    # Performance tuning
    'delta.autoOptimize.optimizeWrite': 'true',        # Auto-optimize small files
    'delta.autoOptimize.autoCompact': 'true',          # Auto-compaction
    'delta.targetFileSize': '1073741824',              # 1GB target file size

    # Concurrency
    'delta.enableChangeDataFeed': 'false',             # Disable CDF (not needed)
    'delta isolationLevel': 'snapshotIsolation',       # MVCC for concurrent reads
}
```

---

## Write Strategy

### Idempotent Writes (Prevent Duplicates)

```python
def write_option_snapshots(df: pl.DataFrame):
    """
    Write option snapshots with idempotency guarantees.

    Strategy:
    1. Generate batch_id = f"{symbol}_{snapshot_timestamp}"
    2. Read existing data for snapshot_date
    3. Filter out records that already exist
    4. Write only new records
    """
    # Generate batch_id
    batch_id = f"{df['symbol'][0]}_{df['snapshot_timestamp'][0]}"

    # Check for existing records
    dt = dl.DeltaTable('v5/data/lake/option_snapshots')
    existing = dt.to_pandas(
        filter=f"snapshot_date = '{df['snapshot_date'][0]}' AND batch_id = '{batch_id}'"
    )

    if len(existing) > 0:
        logger.info(f"Batch {batch_id} already exists, skipping write")
        return

    # Write new data
    dl.write_deltatable(
        'v5/data/lake/option_snapshots',
        df,
        mode='append',
        partition_by=['snapshot_date']
    )
```

---

## Read Strategy

### Time Travel for Backtesting

```python
def get_historical_prediction(date: str, version: int = None):
    """
    Get predictions as of specific version/time for backtesting.

    Args:
        date: Prediction date (e.g., '2026-01-15')
        version: Delta Lake version (optional, uses latest if None)

    Returns:
        DataFrame with predictions
    """
    dt = dl.DeltaTable('v5/data/lake/predictions')

    if version:
        # Read specific version
        df = dt.to_pandas(
            version=version,
            filter=f"prediction_date = '{date}'"
        )
    else:
        # Read latest
        df = dt.to_pandas(
            filter=f"prediction_date = '{date}'"
        )

    return df
```

---

## Maintenance Operations

### Daily Compaction (Run Weekly)

```python
def optimize_tables():
    """
    Optimize Delta Lake tables for performance.

    Run: Weekly (Sundays at 2 AM)
    """
    tables = [
        'v5/data/lake/option_snapshots',
        'v5/data/lake/market_data_daily',
        'v5/data/lake/features_normalized',
        'v5/data/lake/features_technical',
        'v5/data/lake/predictions',
    ]

    for table in tables:
        dt = dl.DeltaTable(table)

        # Z-Order for data skipping
        dt.optimize.optimize(
            z_order_by=['symbol', 'expiration_date', 'strike']
        )

        # Compact small files
        dt.optimize.compact()

        print(f"✓ Optimized {table}")
```

### Vacuum Old Data (Run Monthly)

```python
def vacuum_old_data():
    """
    Remove old Delta Lake log files.

    Run: Monthly (1st of month at 3 AM)
    Retention: 90 days (configurable)
    """
    tables = [
        'v5/data/lake/option_snapshots',
        'v5/data/lake/predictions',
        # ... other tables
    ]

    for table in tables:
        dt = dl.DeltaTable(table)
        dt.vacuum(retention_hours=90*24)
        print(f"✓ Vacuumed {table}")
```

---

## Migration Path (V4 → V5)

### Phase 1: Start Fresh (Recommended)

**Strategy:**
1. Design new Delta Lake schemas (done in this document)
2. Start fresh in V5 (no SQLite migration)
3. Run V5 pipeline in parallel with V4
4. Compare outputs, validate correctness
5. Switch to V5 when confident

**Benefits:**
- Clean schema design (no legacy baggage)
- Optimize for Delta Lake from day 1
- Lower risk (V4 still works)
- Easy to rollback

---

## Summary

This schema design follows Delta Lake best practices:

✅ **Partition by date** (not symbol) to prevent small file problem
✅ **Z-Order by symbol** for efficient filtering
✅ **Decimal precision** for financial data
✅ **Time travel enabled** for backtesting
✅ **ACID transactions** for data integrity
✅ **Idempotent writes** with batch_id
✅ **Optimization routines** for performance
✅ **Controlled schema evolution** (disabled in production)

**Next Steps:**
1. Create tables with initial schema
2. Implement Phase 1B (IB connection)
3. Implement Phase 1C (data fetching)
4. Implement Phase 1D (Delta Lake writes)
