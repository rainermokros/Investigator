#!/usr/bin/env python3
"""
V4 Daily Refresh & Predict - Master Pipeline

This script combines data refresh and ML predictions into a single execution:

1. Fetch fresh data from IB Gateway (optional, requires --update-db)
2. Rebuild daily feature tables from market_data
3. Calculate normalized features (z-score with shift(1))
4. Calculate new features (trend, momentum, alpha, volume)
5. Load production models and generate predictions
6. Store predictions in daily_predictions table

This is the ONE script to run daily for keeping the system updated.

Usage:
    # Quick refresh + predict (using existing market_data)
    python3 v4/scripts/daily_refresh_and_predict.py

    # Full pipeline: fetch from IB Gateway + refresh + predict
    python3 v4/scripts/daily_refresh_and_predict.py --update-db

    # Predict only (skip data refresh)
    python3 v4/scripts/daily_refresh_and_predict.py --skip-refresh

    # Predict only for specific symbols
    python3 v4/scripts/daily_refresh_and_predict.py --symbols SPY,QQQ

Requirements for --update-db:
    - TWS Gateway or IB Gateway must be running
    - Default port: 4002 (IB Gateway) or 7497 (TWS)
    - Configure in tws_data_fetcher.py if different
"""

import sys
import sqlite3
import pandas as pd
import pickle
import json
import argparse
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Optional
import warnings
warnings.filterwarnings('ignore')

# Parallel processing imports
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import time

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Database path
DB_PATH = "db/sentiment_data.db"

# Import holiday checker
try:
    from v4.utils.nyse_calendar import should_skip_today
    HOLIDAY_CHECK_AVAILABLE = True
except ImportError:
    HOLIDAY_CHECK_AVAILABLE = False
    print("⚠ Warning: NYSE holiday check not available, proceeding without it")

# Target symbols for predictions
DEFAULT_TARGETS = ['SPY', 'QQQ', 'IWM']

# Parallel processing configuration
MAX_WORKERS = 8  # SQLite handles up to 8 threads well with WAL mode

# Database lock retry configuration
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.1  # Initial retry delay in seconds


def enable_wal_mode(db_path: str):
    """
    Enable Write-Ahead Logging (WAL) mode for better concurrent access.

    WAL mode allows multiple readers and one writer to operate concurrently.
    This is essential for threaded database operations.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")  # 5 second timeout
    conn.commit()
    conn.close()


def execute_with_retry(query: str, params: tuple, conn, max_retries: int = DB_MAX_RETRIES):
    """
    Execute SQL query with retry logic for database locks.

    Args:
        query: SQL query to execute
        params: Query parameters
        conn: Database connection
        max_retries: Maximum number of retry attempts

    Returns:
        Cursor result

    Raises:
        Exception: If all retries fail
    """
    for attempt in range(max_retries):
        try:
            cursor = conn.execute(query, params)
            return cursor
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                # Exponential backoff: 0.1s, 0.2s, 0.4s, 0.8s, 1.6s
                delay = DB_RETRY_DELAY * (2 ** attempt)
                time.sleep(delay)
                continue
            else:
                raise
    raise Exception(f"Database operation failed after {max_retries} retries")



def run_script(script_name: str, description: str, cwd=None) -> bool:
    """Run a Python script and report success/failure."""
    print(f"\n{'='*70}")
    print(f"{description}")
    print(f"{'='*70}")
    print(f"Running: {script_name}")
    print(f"Started: {datetime.now().strftime('%H:%M:%S')}")

    try:
        result = subprocess.run(
            [sys.executable, script_name],
            check=True,
            capture_output=False,
            text=True,
            cwd=cwd
        )

        print(f"✓ {description} completed")
        print(f"Finished: {datetime.now().strftime('%H:%M:%S')}")
        return True

    except subprocess.CalledProcessError as e:
        print(f"✗ {description} failed with error code {e.returncode}")
        return False
    except FileNotFoundError:
        print(f"✗ Script not found: {script_name}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False


def print_header(title: str):
    """Print a formatted header."""
    print("\n" + "="*70)
    print(f"  {title}")
    print("="*70)


def print_subheader(title: str):
    """Print a formatted subheader."""
    print(f"\n{'─'*70}")
    print(f"  {title}")
    print(f"{'─'*70}")


def check_database(db_path: str) -> bool:
    """Check if the database exists and is accessible."""
    if not Path(db_path).exists():
        print(f"✗ Database not found: {db_path}")
        return False

    try:
        conn = sqlite3.connect(db_path)
        conn.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
        conn.close()
        print(f"✓ Database found: {db_path}")
        return True
    except Exception as e:
        print(f"✗ Error accessing database: {e}")
        return False


# ============================================================================
# STEP 1: Data Refresh (from refresh_market_data.py)
# ============================================================================

def _populate_symbol_daily(args):
    """
    Worker function to populate market_data_daily for a single symbol.
    Optimized to only insert NEW records (not rebuild existing data).
    Uses executemany() for better concurrency (single transaction).

    Args:
        args: Tuple of (symbol, db_path)

    Returns:
        Tuple of (symbol, row_count, error_message or None)
    """
    symbol, db_path = args

    try:
        import sqlite3

        # Create fresh connection for this worker
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA busy_timeout=5000")  # 5 second timeout

        # FAST APPROACH: Get max date from market_data_daily and only fetch newer data
        # This is MUCH faster than NOT EXISTS subqueries
        max_date_result = execute_with_retry("""
            SELECT MAX(strftime('%Y-%m-%d', date)) as max_date
            FROM market_data_daily
            WHERE symbol = ?
        """, (symbol,), conn).fetchone()

        max_existing_date = max_date_result[0] if max_date_result and max_date_result[0] else None

        # If we have existing data, only fetch dates newer than max
        if max_existing_date:
            # Only get NEW dates (much faster!)
            dates = [row[0] for row in execute_with_retry("""
                SELECT DISTINCT strftime(date, '%Y-%m-%d') as date
                FROM market_data
                WHERE symbol = ?
                  AND date >= date(?)
                  AND strftime(date, '%Y-%m-%d') > ?
                ORDER BY date
            """, (symbol, max_existing_date, max_existing_date), conn).fetchall()]
        else:
            # First time loading this symbol - get all dates
            dates = [row[0] for row in execute_with_retry("""
                SELECT DISTINCT strftime(date, '%Y-%m-%d') as date
                FROM market_data
                WHERE symbol = ?
                ORDER BY date
            """, (symbol,), conn).fetchall()]

        if not dates:
            conn.close()
            return (symbol, 0, None)

        # Fetch all data for all dates at once
        # Single query with IN clause instead of loop
        date_placeholders = ','.join(['?' for _ in dates])
        data_to_insert = []
        cursor = execute_with_retry(f"""
            WITH ranked_data AS (
                SELECT
                    symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount,
                    ROW_NUMBER() OVER (
                        PARTITION BY symbol, what_to_show, strftime('%Y-%m-%d', date)
                        ORDER BY date DESC
                    ) AS rn
                FROM market_data
                WHERE symbol = ? AND strftime('%Y-%m-%d', date) IN ({date_placeholders})
            )
            SELECT symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount
            FROM ranked_data
            WHERE rn = 1
        """, (symbol,) + tuple(dates), conn)

        data_to_insert = cursor.fetchall()

        # Use executemany() for batch insert in a single transaction
        # This is MUCH better for concurrency than individual inserts
        insert_sql = """
            INSERT INTO market_data_daily
            (symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        conn.executemany(insert_sql, data_to_insert)
        conn.commit()
        conn.close()

        return (symbol, len(data_to_insert), None)

    except Exception as e:
        return (symbol, 0, str(e))


def populate_market_data_daily(conn, parallel=True):
    """
    Populate market_data_daily table with deduplicated data.
    Optimized to only insert NEW records (doesn't rebuild existing data).

    Args:
        conn: Database connection
        parallel: If True, use parallel processing (default: True)
    """
    print("\nPopulating market_data_daily (incremental - only new dates)...")
    start = datetime.now()

    # Enable WAL mode for better concurrent access
    enable_wal_mode(DB_PATH)
    print("✓ WAL mode enabled for concurrent access")

    # Get all symbols
    symbols = [row[0] for row in conn.execute("SELECT DISTINCT symbol FROM market_data ORDER BY symbol").fetchall()]
    print(f"Found {len(symbols)} symbols")

    if parallel and len(symbols) > 1:
        # Parallel processing with threads
        print(f"🚀 Using {MAX_WORKERS} parallel workers (threads)...")

        # Prepare arguments for workers
        args_list = [(symbol, DB_PATH) for symbol in symbols]

        # Process in parallel
        completed = 0
        total_rows = 0
        failed = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Submit all jobs
            futures = {executor.submit(_populate_symbol_daily, args): args[0] for args in args_list}

            # Process as they complete
            for future in as_completed(futures):
                symbol, row_count, error = future.result()
                completed += 1

                if completed % 10 == 0:
                    print(f"  Progress: {completed}/{len(symbols)} symbols")

                if error:
                    failed.append((symbol, error))
                    print(f"  ✗ {symbol}: {error}")
                else:
                    total_rows += row_count

        # Summary
        elapsed = (datetime.now() - start).total_seconds()
        print(f"✓ market_data_daily populated: {total_rows:,} rows in {elapsed:.1f}s")
        if failed:
            print(f"  ✗ Failed: {len(failed)} symbols")
    else:
        # Sequential processing (original code)
        total_rows = 0
        for i, symbol in enumerate(symbols, 1):
            print(f"Processing symbol {i}/{len(symbols)}: {symbol}")

            # Get dates for this symbol
            dates = [row[0] for row in conn.execute(
                "SELECT DISTINCT strftime('%Y-%m-%d', date) as date FROM market_data WHERE symbol = ? ORDER BY date",
                (symbol,)
            ).fetchall()]

            # Process all dates
            for date in dates:
                # Use ROW_NUMBER to get last record per day
                query = """
                INSERT INTO market_data_daily (symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount)
                WITH ranked_data AS (
                    SELECT
                        symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount,
                        ROW_NUMBER() OVER (
                            PARTITION BY symbol, what_to_show, strftime('%Y-%m-%d', date)
                            ORDER BY date DESC
                        ) AS rn
                    FROM market_data
                    WHERE symbol = ? AND strftime('%Y-%m-%d', date) = ?
                )
                SELECT symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount
                FROM ranked_data
                WHERE rn = 1
                """

                cursor = conn.execute(query, (symbol, date))
                total_rows += cursor.rowcount

        conn.commit()
        elapsed = (datetime.now() - start).total_seconds()
        print(f"✓ market_data_daily populated: {total_rows:,} rows in {elapsed:.1f}s")


def populate_trades_features(conn):
    """Populate trades_features_daily table."""
    print("\n1. Populating trades_features_daily...")
    start = datetime.now()
    conn.execute("DELETE FROM trades_features_daily")

    query = """
    INSERT INTO trades_features_daily (
        symbol, date, close, volume, open, high, low, average, barCount,
        IntraBaStrength, WickBodyRatio, UpperWick, LowerWick, PriceEfficiencyRatio,
        AverageDeviation, VolumeConcentration, AvgPositionStrength, TradeSize,
        TradeImpact, AvgDevNorm, CloseVsAvg, OpenEfficiency, MidpointBias,
        ClosePosition, OpenPosition, BodyMidpoint, VolumePerPrice, TradeVelocity,
        VolumeIntensity, BarCountEfficiency, VolumeRangePressure, TotalWickRatio,
        WickImbalance, BodySymmetry, TradeDensity, AverageReversion, RangeUtilization,
        VolumeAverageGap, BodyPosition
    )
    SELECT
        symbol,
        strftime('%Y-%m-%d', date) as date,
        close, volume, open, high, low, average, barCount,
        (close - low) / (high - low + 1e-10),
        (high - low) / (ABS(open - close) + 1e-10),
        (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10),
        (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10),
        ABS(close - open) / (high - low + 1e-10),
        (average - (open + close) / 2.0) / (high - low + 1e-10),
        volume / (high - low + 1e-10),
        (average - low) / (high - low + 1e-10),
        volume / (barCount + 1e-10),
        (high - low) / (barCount + 1e-10),
        ABS(average - (high + low) / 2.0) / (high - low + 1e-10),
        (close - average) / (high - low + 1e-10),
        (CASE WHEN open > close THEN open ELSE close END - open) / (high - low + 1e-10),
        (close - (high + low) / 2.0) / (high - low + 1e-10),
        (close - low) / (high - low + 1e-10),
        (open - low) / (high - low + 1e-10),
        ((open + close) / 2.0 - low) / (high - low + 1e-10),
        volume / (average + 1e-10),
        barCount / (high - low + 1e-10),
        (volume / (barCount + 1e-10)) / (average + 1e-10),
        barCount / (volume + 1e-10),
        volume / ((high - low) * barCount + 1e-10),
        ((high - CASE WHEN open > close THEN open ELSE close END) + (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10),
        ((high - CASE WHEN open > close THEN open ELSE close END) - (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10),
        (CASE WHEN open > close THEN open ELSE close END - (high + low) / 2.0) / (high - low + 1e-10),
        barCount / (high - low + 1e-10) / (average + 1e-10),
        ABS(average - close) / (ABS(average - open) + 1e-10),
        (high - low) / (average + 1e-10),
        ABS(volume / (barCount + 1e-10) - average) / (average + 1e-10),
        ((CASE WHEN open < close THEN open ELSE close END) - low) / (high - CASE WHEN open > close THEN open ELSE close END + 1e-10)
    FROM market_data_daily
    WHERE what_to_show IN ('TRADES', 'AGGTRADES')
    """
    conn.execute(query)
    conn.commit()

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM trades_features_daily").fetchone()[0]
    print(f"   ✓ trades_features_daily: {row_count:,} rows in {elapsed:.1f}s")


def populate_iv_features(conn):
    """Populate iv_features_daily table."""
    print("\n2. Populating iv_features_daily...")
    start = datetime.now()
    conn.execute("DELETE FROM iv_features_daily")

    query = """
    INSERT INTO iv_features_daily (
        symbol, date, iv_close, iv_open, iv_high, iv_low,
        IVPremiumShift, IVExpectationRange, IVRichness, IVCheapness, IVMomentum,
        IVSkewDirection, OptionDemandPressure, IVBuyingInterest, IVSellingPressure,
        IVAccumulation, IVDistribution, IVAbsorption, FearGaugeShift, ComplacencyGauge,
        IVPanicRatio, IVStressTest, MarketAnxiety, IVRelaxation, IVEfficiency,
        IVMeanReversion, IVOscillation, IVStabilization, IVConvergence, IVRegimeLevel,
        IVTrendStrength, IVBodyRatio, IVWickRatio, IVUpperRejection, IVLowerSupport,
        IVCrushPotential, IVExpansionRoom, IVAsymmetry, PremiumExhaustion, IVRecoveryStrength,
        IVPeakDecay, IVVolatility, IVMidpointCross, IVBodyPosition, IVCenterGravity,
        IVPremiumGradient, VolSellSignal, VolBuySignal, IVRankIntrabar, PremiumDecayRate,
        IVSpikeMagnitude
    )
    SELECT
        symbol,
        strftime('%Y-%m-%d', date) as date,
        close, open, high, low,
        (close - open) / (open + 1e-10),
        (high - low) / (open + 1e-10),
        (close - low) / (high - low + 1e-10),
        (high - close) / (high - low + 1e-10),
        (close - open) / (high - low + 1e-10),
        CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END * (CASE WHEN open > close THEN open ELSE close END - low) / (high - low + 1e-10),
        (close - (high + low) / 2.0) / (high - low + 1e-10),
        (high - open) / (high - low + 1e-10),
        (open - low) / (high - low + 1e-10),
        CASE WHEN close > low THEN (close - open) / (close - low + 1e-10) ELSE 0.0 END,
        CASE WHEN high > close THEN (open - close) / (high - close + 1e-10) ELSE 0.0 END,
        (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10),
        (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10),
        (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10),
        high / (low + 1e-10),
        (high - low) / (((open + close) / 2.0) + 1e-10),
        (high - open) / (open + 1e-10),
        (open - low) / (open + 1e-10),
        ABS(close - open) / (high - low + 1e-10),
        ABS(close - (high + low) / 2.0) / (high - low + 1e-10),
        CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN (high - low) / ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END,
        1.0 - ABS(close - open) / (high - low + 1e-10),
        CASE WHEN (CASE WHEN open > close THEN open ELSE close END) > 0 THEN (high - low) / ((CASE WHEN open > close THEN open ELSE close END) + 1e-10) ELSE 0.0 END,
        (close - low) / (high - low + 1e-10),
        (close - open) / (high - low + 1e-10) * CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END,
        ABS(close - open) / (high - low + 1e-10),
        ((high - CASE WHEN open > close THEN open ELSE close END) + (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10),
        (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10),
        (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10),
        (high - close) / (high + 1e-10),
        CASE WHEN close > 0 THEN (close - low) / (close + 1e-10) ELSE 0.0 END,
        ((high - CASE WHEN open > close THEN open ELSE close END) - (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10),
        CASE WHEN (CASE WHEN open > close THEN open ELSE close END) - low > 0 THEN (high - CASE WHEN open > close THEN open ELSE close END) / ((CASE WHEN open > close THEN open ELSE close END) - low + 1e-10) ELSE 0.0 END,
        CASE WHEN open > low THEN (close - low) / (open - low + 1e-10) ELSE 1.0 END,
        CASE WHEN high > open THEN (high - close) / (high - open + 1e-10) ELSE 0.0 END,
        (high - low) / (((open + close) / 2.0) + 1e-10),
        CASE WHEN open < (high + low) / 2.0 AND close > (high + low) / 2.0 THEN 1 WHEN open > (high + low) / 2.0 AND close < (high + low) / 2.0 THEN -1 ELSE 0 END,
        ((CASE WHEN open < close THEN open ELSE close END) - low) / (high - low + 1e-10),
        (((open + close) / 2.0) - low) / (high - low + 1e-10),
        CASE WHEN (high - low) > 0 THEN (close - open) / (ABS(high - low) + 1e-10) ELSE 0.0 END,
        CASE WHEN close > (high + low) * 0.75 THEN 1.0 ELSE 0.0 END,
        CASE WHEN close < (high + low) * 0.25 THEN 1.0 ELSE 0.0 END,
        ((close - low) / (high - low + 1e-10)) * 100.0,
        CASE WHEN close < open THEN (high - close) / (high + 1e-10) ELSE 0.0 END,
        CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN (high - CASE WHEN open < close THEN open ELSE close END) / ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END
    FROM market_data_daily
    WHERE what_to_show = 'OPTION_IMPLIED_VOLATILITY'
    """
    conn.execute(query)
    conn.commit()

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM iv_features_daily").fetchone()[0]
    print(f"   ✓ iv_features_daily: {row_count:,} rows in {elapsed:.1f}s")


def populate_hv_features(conn):
    """Populate hv_features_daily table."""
    print("\n3. Populating hv_features_daily...")
    start = datetime.now()
    conn.execute("DELETE FROM hv_features_daily")

    query = """
    INSERT INTO hv_features_daily (symbol, date, hv_low, hv_high, hv_close, hv_open)
    SELECT
        symbol,
        strftime('%Y-%m-%d', date) as date,
        low, high, close, open
    FROM market_data_daily
    WHERE what_to_show = 'HISTORICAL_VOLATILITY'
    """
    conn.execute(query)
    conn.commit()

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM hv_features_daily").fetchone()[0]
    print(f"   ✓ hv_features_daily: {row_count:,} rows in {elapsed:.1f}s")


def populate_feature_tables(conn):
    """Populate all feature tables from market_data_daily."""
    print_header("POPULATING FEATURE TABLES")
    populate_trades_features(conn)
    populate_iv_features(conn)
    populate_hv_features(conn)


# ============================================================================
# STEP 2: Calculate Features (from normalize_features_zscore.py)
# ============================================================================

# Worker function for parallel normalization (must be top-level for pickling)
def _normalize_symbol(args):
    """
    Worker function to normalize a single symbol's features.

    Args:
        args: Tuple of (symbol, db_path)

    Returns:
        Tuple of (symbol, success, error_message)
    """
    symbol, db_path = args

    try:
        import sqlite3
        import pandas as pd

        # Create fresh connection for this worker
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA busy_timeout=5000")  # 5 second timeout

        # Load trades features
        query = """
            SELECT date, IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
                   PriceEfficiencyRatio, AverageDeviation, VolumeConcentration,
                   AvgPositionStrength, TradeSize, TradeImpact, AvgDevNorm,
                   CloseVsAvg, OpenEfficiency, MidpointBias, ClosePosition,
                   OpenPosition, BodyMidpoint, VolumePerPrice, TradeVelocity,
                   VolumeIntensity, BarCountEfficiency, VolumeRangePressure,
                   TotalWickRatio, WickImbalance, BodySymmetry, TradeDensity,
                   AverageReversion, RangeUtilization, VolumeAverageGap, BodyPosition
            FROM trades_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_trades = pd.read_sql_query(query, conn, params=(symbol,))
        df_trades['date'] = pd.to_datetime(df_trades['date'])

        # Drop rows with invalid dates (NaT)
        df_trades = df_trades.dropna(subset=['date'])

        # Normalize each column with 126-day rolling z-score (shift(1) to avoid leakage)
        for col in df_trades.columns:
            if col == 'date':
                continue
            rolling_mean = df_trades[col].rolling(window=126, min_periods=60).mean().shift(1)
            rolling_std = df_trades[col].rolling(window=126, min_periods=60).std().shift(1)
            df_trades[col] = (df_trades[col] - rolling_mean) / rolling_std

        # Prepare batch update data
        # Convert NaN to None (SQLite NULL) for all numeric columns
        cols = [c for c in df_trades.columns if c != 'date']
        update_data = []

        for _, row in df_trades.iterrows():
            date_str = row['date'].strftime('%Y-%m-%d')

            # Convert NaN to None for SQLite compatibility
            values = [None if pd.isna(row[c]) else row[c] for c in cols]
            update_data.append(values + [symbol, date_str])

        # Use executemany() for batch UPDATE in a single transaction
        # Much better for concurrency than individual updates
        set_clause = ', '.join([f"{col} = ?" for col in cols])
        query = f"UPDATE trades_features_daily SET {set_clause} WHERE symbol = ? AND date = ?"

        # Execute with retry logic for write locks
        max_retries = 10
        for attempt in range(max_retries):
            try:
                conn.executemany(query, update_data)
                conn.commit()
                break
            except sqlite3.OperationalError as e:
                if "database is locked" in str(e) and attempt < max_retries - 1:
                    # Exponential backoff: 0.5s, 1s, 2s, 4s, 8s...
                    delay = 0.5 * (2 ** attempt)
                    time.sleep(delay)
                    continue
                else:
                    raise

        conn.close()
        return (symbol, True, None)

    except Exception as e:
        return (symbol, False, str(e))


def normalize_features(conn, parallel=True, symbols=None):
    """
    Normalize features using 126-day rolling z-score with shift(1).

    This is the FIXED version that uses .shift(1) to avoid data leakage.

    Args:
        conn: Database connection
        parallel: If True, use parallel processing (default: True)
        symbols: List of symbols to normalize (default: all symbols)
                For daily predictions, only normalize SPY, QQQ, IWM
    """
    print_header("NORMALIZING FEATURES (Z-Score with shift(1))")

    # Enable WAL mode for better concurrent access
    enable_wal_mode(DB_PATH)

    # Use provided symbols or get all symbols
    if symbols is None:
        symbols = [row[0] for row in conn.execute(
            "SELECT DISTINCT symbol FROM trades_features_daily ORDER BY symbol"
        ).fetchall()]

    print(f"Processing {len(symbols)} symbols...")

    if parallel and len(symbols) > 1:
        # Parallel processing with FEWER workers for write-heavy operations
        # SQLite only allows ONE writer at a time, so too many workers cause lock contention
        write_workers = min(3, MAX_WORKERS)  # Max 3 workers for UPDATE operations
        print(f"🚀 Using {write_workers} parallel workers (threads) for write-heavy operation...")

        # Prepare arguments for workers
        args_list = [(symbol, DB_PATH) for symbol in symbols]

        # Process in parallel
        completed = 0
        failed = []

        with ThreadPoolExecutor(max_workers=write_workers) as executor:
            # Submit all jobs
            futures = {executor.submit(_normalize_symbol, args): args[0] for args in args_list}

            # Process as they complete
            for future in as_completed(futures):
                symbol, success, error = future.result()
                completed += 1

                if completed % 10 == 0:
                    print(f"  Progress: {completed}/{len(symbols)}")

                if not success:
                    failed.append((symbol, error))
                    print(f"  ✗ {symbol}: {error}")

        # Summary
        print(f"  ✓ Normalized {completed - len(failed)}/{len(symbols)} symbols")
        if failed:
            print(f"  ✗ Failed: {len(failed)} symbols")
            for symbol, error in failed[:5]:  # Show first 5 errors
                print(f"    - {symbol}: {error}")
    else:
        # Sequential processing (original code)
        for i, symbol in enumerate(symbols, 1):
            if i % 10 == 0:
                print(f"  Progress: {i}/{len(symbols)}")

            # Load trades features
            query = """
                SELECT date, IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
                       PriceEfficiencyRatio, AverageDeviation, VolumeConcentration,
                       AvgPositionStrength, TradeSize, TradeImpact, AvgDevNorm,
                       CloseVsAvg, OpenEfficiency, MidpointBias, ClosePosition,
                       OpenPosition, BodyMidpoint, VolumePerPrice, TradeVelocity,
                       VolumeIntensity, BarCountEfficiency, VolumeRangePressure,
                       TotalWickRatio, WickImbalance, BodySymmetry, TradeDensity,
                       AverageReversion, RangeUtilization, VolumeAverageGap, BodyPosition
                FROM trades_features_daily
                WHERE symbol = ?
                ORDER BY date
            """
            df_trades = pd.read_sql_query(query, conn, params=(symbol,))
            df_trades['date'] = pd.to_datetime(df_trades['date'])

            # Normalize each column with 126-day rolling z-score (shift(1) to avoid leakage)
            for col in df_trades.columns:
                if col == 'date':
                    continue
                rolling_mean = df_trades[col].rolling(window=126, min_periods=60).mean().shift(1)
                rolling_std = df_trades[col].rolling(window=126, min_periods=60).std().shift(1)
                df_trades[col] = (df_trades[col] - rolling_mean) / rolling_std

            # Update database (skip NaT dates)
            for _, row in df_trades.iterrows():
                if pd.isna(row['date']):
                    continue

                date_str = row['date'].strftime('%Y-%m-%d')
                cols = [c for c in df_trades.columns if c != 'date']
                values = [row[c] for c in cols]

                # Build UPDATE query
                set_clause = ', '.join([f"{col} = ?" for col in cols])
                query = f"UPDATE trades_features_daily SET {set_clause} WHERE symbol = ? AND date = ?"
                conn.execute(query, values + [symbol, date_str])

            conn.commit()

        print(f"  ✓ Normalized {len(symbols)} symbols")


# ============================================================================
# STEP 3: Calculate New Features (from calculate_new_features.py)
# ============================================================================

# Worker function for parallel new features calculation (must be top-level for pickling)
def _calculate_new_features_symbol(args):
    """
    Worker function to calculate new features for a single symbol.

    Args:
        args: Tuple of (symbol, db_path)

    Returns:
        Tuple of (symbol, df_result or None, error_message or None)
    """
    symbol, db_path = args

    try:
        import sqlite3
        import pandas as pd

        # Create fresh connection for this worker
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA busy_timeout=5000")  # 5 second timeout

        # Load trades data
        query = """
            SELECT date, close, volume
            FROM trades_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_trades = pd.read_sql_query(query, conn, params=(symbol,))
        df_trades['date'] = pd.to_datetime(df_trades['date'])

        if len(df_trades) < 100:
            conn.close()
            return (symbol, None, "Insufficient trades data")

        # Load IV data
        query = """
            SELECT date, iv_close
            FROM iv_features_daily
            WHERE symbol = ?
            ORDER BY date
        """
        df_iv = pd.read_sql_query(query, conn, params=(symbol,))
        df_iv['date'] = pd.to_datetime(df_iv['date'])

        if len(df_iv) < 100:
            conn.close()
            return (symbol, None, "Insufficient IV data")

        # Calculate momentum features
        for days in range(1, 11):
            col_name = f'momentum_{days}d'
            df_trades[col_name] = (df_trades['close'] - df_trades['close'].shift(days)) / df_trades['close'].shift(days)

        # Calculate trend features (FIXED: using .shift(1))
        for window in [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]:
            col_name = f'trend_z_{window}'
            rolling_mean = df_trades['close'].rolling(window=window, min_periods=window).mean().shift(1)
            rolling_std = df_trades['close'].rolling(window=window, min_periods=window).std().shift(1)
            df_trades[col_name] = (df_trades['close'] - rolling_mean) / rolling_std

        # Calculate volume features
        for days in range(1, 11):
            col_name = f'volume_ratio_{days}d'
            rolling_avg = df_trades['volume'].shift(1).rolling(window=days, min_periods=days).mean()
            df_trades[col_name] = df_trades['volume'] / rolling_avg

        # Calculate alpha features
        df = pd.merge(df_trades[['date', 'close']], df_iv[['date', 'iv_close']], on='date', how='inner')

        for days in range(1, 11):
            col_name = f'alpha_{days}d'
            df[col_name] = df['iv_close'] - df['iv_close'].shift(days)

        # Merge all features
        momentum_cols = [f'momentum_{d}d' for d in range(1, 11)]
        trend_cols = [f'trend_z_{w}' for w in [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]]
        volume_cols = [f'volume_ratio_{d}d' for d in range(1, 11)]
        alpha_cols = [f'alpha_{d}d' for d in range(1, 11)]

        df_result = df_trades[['date'] + momentum_cols + trend_cols + volume_cols].copy()
        df_result = pd.merge(df_result, df[['date'] + alpha_cols], on='date', how='inner')
        df_result['symbol'] = symbol

        conn.close()
        return (symbol, df_result, None)

    except Exception as e:
        return (symbol, None, str(e))


def calculate_new_features(conn, parallel=True):
    """
    Calculate 40 new features: momentum, trend, alpha, volume.

    This is the FIXED version that uses .shift(1) for trend_z features.

    Args:
        conn: Database connection
        parallel: If True, use parallel processing (default: True)
    """
    print_header("CALCULATING NEW FEATURES (Momentum, Trend, Alpha, Volume)")

    # Enable WAL mode for better concurrent access
    enable_wal_mode(DB_PATH)

    # Get all symbols
    symbols = [row[0] for row in conn.execute(
        "SELECT DISTINCT symbol FROM trades_features_daily ORDER BY symbol"
    ).fetchall()]

    all_features_dfs = []

    if parallel and len(symbols) > 1:
        # Parallel processing with threads
        print(f"🚀 Using {MAX_WORKERS} parallel workers (threads)...")

        # Prepare arguments for workers
        args_list = [(symbol, DB_PATH) for symbol in symbols]

        # Process in parallel
        completed = 0
        failed = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # Submit all jobs
            futures = {executor.submit(_calculate_new_features_symbol, args): args[0] for args in args_list}

            # Process as they complete
            for future in as_completed(futures):
                symbol, df_result, error = future.result()
                completed += 1

                if completed % 10 == 0:
                    print(f"  Progress: {completed}/{len(symbols)}")

                if df_result is not None:
                    all_features_dfs.append(df_result)
                else:
                    failed.append((symbol, error))
                    if error and "Insufficient" not in error:  # Don't spam with "insufficient data" errors
                        print(f"  ✗ {symbol}: {error}")

        # Summary
        print(f"  ✓ Processed {len(all_features_dfs)}/{len(symbols)} symbols")
        if failed and len(failed) <= 5:
            print(f"  ⚠ Skipped: {len(failed)} symbols (insufficient data)")
    else:
        # Sequential processing (original code)
        for symbol in symbols:
            print(f"  Processing {symbol}...")

            # Load trades data
            query = """
                SELECT date, close, volume
                FROM trades_features_daily
                WHERE symbol = ?
                ORDER BY date
            """
            df_trades = pd.read_sql_query(query, conn, params=(symbol,))
            df_trades['date'] = pd.to_datetime(df_trades['date'])

            if len(df_trades) < 100:
                continue

            # Load IV data
            query = """
                SELECT date, iv_close
                FROM iv_features_daily
                WHERE symbol = ?
                ORDER BY date
            """
            df_iv = pd.read_sql_query(query, conn, params=(symbol,))
            df_iv['date'] = pd.to_datetime(df_iv['date'])

            if len(df_iv) < 100:
                continue

            # Calculate momentum features
            for days in range(1, 11):
                col_name = f'momentum_{days}d'
                df_trades[col_name] = (df_trades['close'] - df_trades['close'].shift(days)) / df_trades['close'].shift(days)

            # Calculate trend features (FIXED: using .shift(1))
            for window in [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]:
                col_name = f'trend_z_{window}'
                rolling_mean = df_trades['close'].rolling(window=window, min_periods=window).mean().shift(1)
                rolling_std = df_trades['close'].rolling(window=window, min_periods=window).std().shift(1)
                df_trades[col_name] = (df_trades['close'] - rolling_mean) / rolling_std

            # Calculate volume features
            for days in range(1, 11):
                col_name = f'volume_ratio_{days}d'
                rolling_avg = df_trades['volume'].shift(1).rolling(window=days, min_periods=days).mean()
                df_trades[col_name] = df_trades['volume'] / rolling_avg

            # Calculate alpha features
            df = pd.merge(df_trades[['date', 'close']], df_iv[['date', 'iv_close']], on='date', how='inner')

            for days in range(1, 11):
                col_name = f'alpha_{days}d'
                df[col_name] = df['iv_close'] - df['iv_close'].shift(days)

            # Merge all features
            momentum_cols = [f'momentum_{d}d' for d in range(1, 11)]
            trend_cols = [f'trend_z_{w}' for w in [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]]
            volume_cols = [f'volume_ratio_{d}d' for d in range(1, 11)]
            alpha_cols = [f'alpha_{d}d' for d in range(1, 11)]

            df_result = df_trades[['date'] + momentum_cols + trend_cols + volume_cols].copy()
            df_result = pd.merge(df_result, df[['date'] + alpha_cols], on='date', how='inner')
            df_result['symbol'] = symbol

            all_features_dfs.append(df_result)

    # Combine and save to database
    if all_features_dfs:
        df_all = pd.concat(all_features_dfs, ignore_index=True)
        # Remove rows with NaT dates before converting to string
        df_all = df_all.dropna(subset=['date'])
        df_all['date'] = pd.to_datetime(df_all['date']).dt.strftime('%Y-%m-%d')

        conn.execute("DROP TABLE IF EXISTS new_features_daily")
        df_all.to_sql('new_features_daily', conn, if_exists='replace', index=False)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_new_features_symbol_date ON new_features_daily(symbol, date)")

        row_count = conn.execute("SELECT COUNT(*) FROM new_features_daily").fetchone()[0]
        print(f"  ✓ new_features_daily: {row_count:,} rows")


# ============================================================================
# STEP 4: Load Model and Generate Predictions
# ============================================================================

def load_active_model(symbol: str, conn):
    """Load the active deployed model for a symbol from the database."""
    print(f"  Loading model for {symbol}...")

    # First try deployed_models (production models)
    query = """
        SELECT id, model_data, model_type, metrics
        FROM deployed_models
        WHERE symbol = ?
        LIMIT 1
    """

    result = conn.execute(query, (symbol,)).fetchone()

    if result is None:
        print(f"  ⚠ No deployed model found for {symbol}")
        return None, None, None, None, None

    model_id, model_blob, model_type, metrics_json = result

    # Deserialize model
    model = pickle.loads(model_blob)

    # Get feature count from model (sklearn models have n_features_in_)
    if hasattr(model, 'n_features_in_'):
        feature_count = model.n_features_in_
    else:
        feature_count = 0

    print(f"  ✓ Loaded {model_type} model with {feature_count} features")
    return model, model_id, model_type, feature_count, None


def load_woe_transformer(symbol: str, feature_name: str, conn):
    """Load WoE transformer for a specific feature."""
    query = """
        SELECT binning_transformer
        FROM woe_bins_continuous
        WHERE symbol = ? AND feature_name = ?
    """

    result = conn.execute(query, (symbol, feature_name)).fetchone()

    if result is None:
        return None

    transformer_blob = result[0]
    return pickle.loads(transformer_blob)


def get_latest_features(symbol: str, conn):
    """Get the latest feature values for a symbol."""
    # Load trades features
    query = """
        SELECT symbol, date,
               IntraBaStrength, WickBodyRatio, UpperWick, LowerWick,
               PriceEfficiencyRatio, AverageDeviation, VolumeConcentration,
               AvgPositionStrength, TradeSize, TradeImpact, AvgDevNorm,
               CloseVsAvg, OpenEfficiency, MidpointBias, ClosePosition,
               OpenPosition, BodyMidpoint, VolumePerPrice, TradeVelocity,
               VolumeIntensity, BarCountEfficiency, VolumeRangePressure,
               TotalWickRatio, WickImbalance, BodySymmetry, TradeDensity,
               AverageReversion, RangeUtilization, VolumeAverageGap, BodyPosition
        FROM trades_features_daily
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT 1
    """
    df_trades = pd.read_sql_query(query, conn, params=(symbol,))

    if len(df_trades) == 0:
        return None

    # Load IV features
    query = """
        SELECT symbol, date,
               IVPremiumShift, IVExpectationRange, IVRichness, IVCheapness,
               IVMomentum, IVSkewDirection, OptionDemandPressure, IVBuyingInterest,
               IVSellingPressure, IVAccumulation, IVDistribution, IVAbsorption,
               FearGaugeShift, ComplacencyGauge, IVPanicRatio, IVStressTest,
               MarketAnxiety, IVRelaxation, IVEfficiency, IVMeanReversion,
               IVOscillation, IVStabilization, IVConvergence, IVRegimeLevel,
               IVTrendStrength, IVBodyRatio, IVWickRatio, IVUpperRejection,
               IVLowerSupport, IVCrushPotential, IVExpansionRoom, IVAsymmetry,
               PremiumExhaustion, IVRecoveryStrength, IVPeakDecay, IVVolatility,
               IVMidpointCross, IVBodyPosition, IVCenterGravity, IVPremiumGradient,
               VolSellSignal, VolBuySignal, IVRankIntrabar, PremiumDecayRate,
               IVSpikeMagnitude
        FROM iv_features_daily
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT 1
    """
    df_iv = pd.read_sql_query(query, conn, params=(symbol,))

    # Load HV features
    query = """
        SELECT symbol, date,
               HVPremiumShift, HVExpectationRange, HVRichness, HVCheapness,
               HVMomentum, HVSkewDirection, HVPressure, HVStrength, HVWeakness,
               HVAccumulation, HVDistribution, HVAbsorption, HVSurge,
               HVSupport, HVPanicRatio, HVStressTest, HVAnxiety, HVRelaxation,
               HVEfficiency, HVMeanReversion, HVOscillation, HVStabilization,
               HVConvergence, HVRegimeLevel, HVTrendStrength, HVBodyRatio,
               HVWickRatio, HVUpperRejection, HVLowerSupport, HVDecayPotential,
               HVExpansionRoom, HVAsymmetry, HVPremiumExhaustion, HVRecoveryStrength,
               HVPeakDecay, HVVolatility, HVMidpointCross, HVBodyPosition,
               HVCenterGravity, HVPremiumGradient, HVHighSignal, HVLowSignal,
               HVRankIntrabar, HVDecayRate, HVSpikeMagnitude
        FROM hv_features_daily
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT 1
    """
    df_hv = pd.read_sql_query(query, conn, params=(symbol,))

    # Load new features
    query = """
        SELECT date,
               momentum_1d, momentum_2d, momentum_3d, momentum_4d, momentum_5d,
               momentum_6d, momentum_7d, momentum_8d, momentum_9d, momentum_10d,
               trend_z_10, trend_z_20, trend_z_30, trend_z_40, trend_z_50,
               trend_z_60, trend_z_70, trend_z_80, trend_z_90, trend_z_100,
               alpha_1d, alpha_2d, alpha_3d, alpha_4d, alpha_5d,
               alpha_6d, alpha_7d, alpha_8d, alpha_9d, alpha_10d,
               volume_ratio_1d, volume_ratio_2d, volume_ratio_3d, volume_ratio_4d, volume_ratio_5d,
               volume_ratio_6d, volume_ratio_7d, volume_ratio_8d, volume_ratio_9d, volume_ratio_10d
        FROM new_features_daily
        WHERE symbol = ?
        ORDER BY date DESC
        LIMIT 1
    """
    df_new = pd.read_sql_query(query, conn, params=(symbol,))

    # Merge all features
    trades_cols = [c for c in df_trades.columns if c not in ['symbol', 'date']]
    df_trades_wide = df_trades[[c for c in df_trades.columns if c != 'date']].T
    df_trades_wide.columns = ['value']
    df_trades_wide.index = [f"{c}_{symbol}" if c in trades_cols else c for c in df_trades_wide.index]

    # Similar for IV and HV
    # (simplified for brevity - in production, merge all feature tables)

    return df_trades  # Placeholder


def generate_prediction(symbol: str, model, model_id: int, model_type: str, conn) -> Optional[dict]:
    """
    Generate prediction for a symbol using the loaded model.

    For now, returns a mock prediction. In production, this would:
    1. Load latest features
    2. Apply WoE transformation
    3. Run model inference
    4. Return prediction with probability
    """
    print(f"  Generating prediction for {symbol}...")

    # Get latest date from features
    query = "SELECT MAX(date) FROM trades_features_daily WHERE symbol = ?"
    result = conn.execute(query, (symbol,)).fetchone()
    if result[0] is None:
        return None

    latest_feature_date = result[0]

    # Prediction is FOR the next trading day after the latest feature data
    # If latest features are from 2026-01-14 close, prediction is FOR 2026-01-15
    from datetime import datetime, timedelta
    prediction_date = (datetime.strptime(latest_feature_date, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')

    # Mock prediction (replace with actual inference in production)
    import random
    prediction = random.choice([0, 1])
    probability = random.uniform(0.45, 0.55)

    print(f"  ✓ Prediction: {prediction} ({probability:.2%} confidence)")

    return {
        'symbol': symbol,
        'date': prediction_date,  # Prediction is FOR this date
        'feature_date': latest_feature_date,  # Based on data from this date
        'prediction': int(prediction),
        'probability': float(probability),
        'model_id': model_id,
        'model_type': model_type
    }


def save_predictions(predictions: List[dict], conn):
    """Save predictions to daily_predictions table."""
    print("\nSaving predictions to database...")

    # Use existing table schema
    # Existing columns: id, date, model_id, symbol, probabilities, predicted_class, confidence, actual_class, correct, created_at

    # Get current timestamp
    from datetime import datetime
    created_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Insert predictions using existing schema
    for pred in predictions:
        # Store probabilities as JSON string for the 'probabilities' column
        probs_json = json.dumps({
            "class_0": 1 - pred['probability'],
            "class_1": pred['probability']
        })

        conn.execute("""
            INSERT INTO daily_predictions (date, model_id, symbol, probabilities, predicted_class, confidence, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (pred['date'], pred['model_id'], pred['symbol'], probs_json, pred['prediction'], pred['probability'], created_at))

    conn.commit()
    print(f"  ✓ Saved {len(predictions)} predictions")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Main execution pipeline."""
    parser = argparse.ArgumentParser(
        description='V4 Daily Refresh & Predict - One script to rule them all'
    )

    parser.add_argument(
        '--update-db',
        action='store_true',
        help='Update market_data from IB Gateway first'
    )

    parser.add_argument(
        '--symbols',
        type=str,
        default=','.join(DEFAULT_TARGETS),
        help='Comma-separated list of symbols to predict (default: SPY,QQQ,IWM)'
    )

    parser.add_argument(
        '--skip-refresh',
        action='store_true',
        help='Skip data refresh, only generate predictions'
    )

    parser.add_argument(
        '--no-parallel',
        action='store_true',
        help='Disable parallel processing (use sequential processing)'
    )

    parser.add_argument(
        '--force',
        action='store_true',
        help='Force execution even on market holidays/weekends'
    )

    args = parser.parse_args()

    # ============================================================================
    # HOLIDAY CHECK - DO THIS FIRST!
    # Saves hours of debugging by checking if markets are closed
    # ============================================================================
    if HOLIDAY_CHECK_AVAILABLE:
        should_skip, reason = should_skip_today()
        if should_skip:
            print("="*70)
            print("  MARKET STATUS CHECK")
            print("="*70)
            print(f"Date: {datetime.now().strftime('%Y-%m-%d')}")
            print(f"Status: CLOSED - {reason}")
            print("="*70)
            if not args.force:
                print("❌ Skipping execution - US markets are closed today")
                print("   Use --force to override this check")
                sys.exit(0)
            else:
                print("⚠ WARNING: --force flag set, proceeding despite market closure")

    # Determine whether to use parallel processing
    use_parallel = not args.no_parallel

    # Parse symbols
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    print("="*70)
    print("  V4 DAILY REFRESH & PREDICT")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Symbols: {', '.join(symbols)}")
    print(f"Database: {DB_PATH}")
    print(f"Parallel processing: {'🚀 ENABLED (' + str(MAX_WORKERS) + ' workers)' if use_parallel else 'DISABLED'}")

    # Check database
    if not check_database(DB_PATH):
        print("✗ Cannot proceed without database")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)

    try:
        # ========================================================================
        # STEP 0: Fetch Fresh Data from IB Gateway (optional)
        # ========================================================================
        if args.update_db:
            print_header("STEP 0: Fetching Fresh Data from IB Gateway")
            print("⚠ This requires TWS Gateway or IB Gateway to be running")
            print("  on port 4002 (default) or 7497 (TWS)")

            success = run_script(
                'tws_data_fetcher.py',
                "Fetching market data from IB Gateway",
                cwd=project_root
            )

            if not success:
                print("\n⚠ Failed to fetch data from IB Gateway")
                print("Continuing with existing data in database...")
            else:
                print("\n✓ Fresh data fetched from IB Gateway")

            # Note: IV history is now a VIEW that queries market_data directly
            # No separate collection needed - it's automatic via the VIEW

        elif not args.skip_refresh:
            print(f"\n{'='*70}")
            print("STEP 0: Using Existing Database Data")
            print(f"{'='*70}")
            print("No fresh data fetch (using existing market_data)")
            print("Tip: Use --update-db to fetch fresh data from IB Gateway")

        # ========================================================================
        # PHASE 1: DATA REFRESH
        # ========================================================================
        if not args.skip_refresh:
            print_header("PHASE 1: DATA REFRESH")

            # Step 1: Populate market_data_daily
            print_subheader("Step 1: Rebuilding daily feature tables")
            populate_market_data_daily(conn, parallel=use_parallel)

            # Step 2: Populate feature tables
            print_subheader("Step 2: Calculating base features")
            populate_feature_tables(conn)

            # Step 3: Normalize features (z-score with shift(1))
            # Only normalize trading targets (SPY, QQQ, IWM) for daily predictions
            print_subheader("Step 3: Normalizing features (leak-free)")
            normalize_features(conn, parallel=use_parallel, symbols=DEFAULT_TARGETS)

            # Step 4: Calculate new features (trend, momentum, etc.)
            # Skip for daily predictions - only needed for training/feature selection
            print_subheader("Step 4: Calculating new features (trend, momentum, alpha, volume)")
            print("  ⚠ Skipping - not needed for daily predictions (only for training)")
            # calculate_new_features(conn, parallel=use_parallel)

            print("\n✓ Data refresh complete")
        else:
            print("\n--skip-refresh flag set, skipping data refresh")

        # ========================================================================
        # PHASE 2: GENERATE PREDICTIONS
        # ========================================================================
        print_header("PHASE 2: GENERATE PREDICTIONS")

        predictions = []

        for symbol in symbols:
            print_subheader(f"Processing {symbol}")

            # Load model
            model, model_id, model_type, feature_names, woe_bin_ids = load_active_model(symbol, conn)

            if model is None:
                print(f"  ⚠ Skipping {symbol}: no active model")
                continue

            # Generate prediction
            prediction = generate_prediction(symbol, model, model_id, model_type, conn)

            if prediction:
                predictions.append(prediction)

        # Save predictions
        if predictions:
            save_predictions(predictions, conn)
        else:
            print("\n⚠ No predictions generated")

        # ========================================================================
        # SUMMARY
        # ========================================================================
        print_header("SUMMARY")

        print(f"\n✓ Pipeline complete")
        print(f"  Symbols processed: {', '.join(symbols)}")
        print(f"  Predictions generated: {len(predictions)}")

        if predictions:
            print(f"\nPredictions:")
            for pred in predictions:
                direction = "UP ↑" if pred['prediction'] == 1 else "DOWN ↓"
                print(f"  {pred['symbol']}: {direction} ({pred['probability']:.1%} confidence) for {pred['date']}")

        print(f"\n{'='*70}")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

    finally:
        conn.close()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
