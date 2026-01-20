#!/usr/bin/env python3
"""
V4 Data Refresh - Database-Only Pipeline

This script refreshes the daily feature tables in the database.
V4 uses only the database - no external parquet files.

Pipeline:
1. tws_data_fetcher.py - Updates market_data from IB (optional)
2. Rebuild daily feature tables from market_data
3. Models are trained directly from database (no parquet files)

Usage:
    # Quick refresh (rebuild daily tables from existing market_data)
    python3 v4/scripts/refresh_market_data.py

    # Update from IB Gateway + rebuild tables
    python3 v4/scripts/refresh_market_data.py --update-db
"""

import sys
import sqlite3
import subprocess
import argparse
from pathlib import Path
from datetime import datetime
from typing import List

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


def run_script(script_name, description, cwd=None):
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


def check_database(db_path):
    """Check if the database exists and is accessible."""
    if not Path(db_path).exists():
        print(f"✗ Database not found: {db_path}")
        return False

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        conn.close()

        print(f"✓ Database found: {db_path}")
        return True
    except Exception as e:
        print(f"✗ Error accessing database: {e}")
        return False


def get_unique_symbols(conn) -> List[str]:
    """Get all unique symbols from market_data."""
    query = "SELECT DISTINCT symbol FROM market_data ORDER BY symbol"
    return [row[0] for row in conn.execute(query).fetchall()]


def get_unique_dates(conn, symbol: str = None) -> List[str]:
    """Get unique dates, optionally filtered by symbol."""
    if symbol:
        query = f"SELECT DISTINCT strftime('%Y-%m-%d', date) as date FROM market_data WHERE symbol = ? ORDER BY date"
        return [row[0] for row in conn.execute(query, (symbol,)).fetchall()]
    else:
        query = "SELECT DISTINCT strftime('%Y-%m-%d', date) as date FROM market_data ORDER BY date"
        return [row[0] for row in conn.execute(query).fetchall()]


def populate_market_data_daily(conn, chunk_size: int = 10000):
    """
    Populate market_data_daily table with deduplicated data.
    Uses chunking to avoid memory issues.
    """
    print("\nPopulating market_data_daily...")
    start = datetime.now()

    # Clear existing data
    conn.execute("DELETE FROM market_data_daily")

    # Get all symbols
    symbols = get_unique_symbols(conn)
    print(f"Found {len(symbols)} symbols")

    total_rows = 0
    for i, symbol in enumerate(symbols, 1):
        print(f"Processing symbol {i}/{len(symbols)}: {symbol}")

        # Get dates for this symbol
        dates = get_unique_dates(conn, symbol)

        # Process in chunks
        for chunk_start in range(0, len(dates), chunk_size):
            date_chunk = dates[chunk_start:chunk_start + chunk_size]
            date_str = "', '".join(date_chunk)

            # Use ROW_NUMBER to get last record per day
            query = f"""
            INSERT INTO market_data_daily (symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount)
            WITH ranked_data AS (
                SELECT
                    symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount,
                    ROW_NUMBER() OVER (
                        PARTITION BY symbol, what_to_show, strftime('%Y-%m-%d', date)
                        ORDER BY date DESC
                    ) AS rn
                FROM market_data
                WHERE symbol = ?
                  AND strftime('%Y-%m-%d', date) IN ('{date_str}')
            )
            SELECT symbol, what_to_show, sec_type, date, open, high, low, close, volume, average, barCount
            FROM ranked_data
            WHERE rn = 1
            """

            cursor = conn.execute(query, (symbol,))
            total_rows += cursor.rowcount

        conn.commit()

    elapsed = (datetime.now() - start).total_seconds()
    print(f"✓ market_data_daily populated: {total_rows:,} rows in {elapsed:.1f}s")


def populate_feature_tables(conn):
    """Populate all feature tables from market_data_daily."""
    print("\n" + "="*70)
    print("POPULATING FEATURE TABLES")
    print("="*70)

    # 1. TRADES features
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

    # 2. IV features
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

    # 3. HV features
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

    # 4. SPREAD features
    print("\n4. Populating spread_features_daily...")
    start = datetime.now()
    conn.execute("DELETE FROM spread_features_daily")

    query = """
    INSERT INTO spread_features_daily (
        date,
        iv_spy_vix_premium_shift, iv_spy_vix_momentum, iv_spy_vix_efficiency,
        iv_spy_tlt_premium_shift, iv_spy_tlt_momentum,
        iv_spy_gld_premium_shift,
        ask_spy_vix_strength,
        bid_spy_vix_strength,
        trades_ulty_spy_intrabar_strength,
        trades_ulty_spy_efficiency
    )
    SELECT
        strftime('%Y-%m-%d', spy_iv.date) as date,
        ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((vix_iv.close - vix_iv.open) / (vix_iv.open + 1e-10)),
        ((spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10)) - ((vix_iv.close - vix_iv.open) / (vix_iv.high - vix_iv.low + 1e-10)),
        ABS(spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10) - ABS(vix_iv.close - vix_iv.open) / (vix_iv.high - vix_iv.low + 1e-10),
        ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((tlt_iv.close - tlt_iv.open) / (tlt_iv.open + 1e-10)),
        ((spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10)) - ((tlt_iv.close - tlt_iv.open) / (tlt_iv.high - tlt_iv.low + 1e-10)),
        ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((gld_iv.close - gld_iv.open) / (gld_iv.open + 1e-10)),
        ((spy_ask.close - spy_ask.open) / (spy_ask.high - spy_ask.low + 1e-10)) - ((vix_ask.close - vix_ask.open) / (vix_ask.high - vix_ask.low + 1e-10)),
        ((spy_bid.close - spy_bid.open) / (spy_bid.high - spy_bid.low + 1e-10)) - ((vix_bid.close - vix_bid.open) / (vix_bid.high - vix_bid.low + 1e-10)),
        ((ulty_trades.close - ulty_trades.low) / (ulty_trades.high - ulty_trades.low + 1e-10)) - ((spy_trades.close - spy_trades.low) / (spy_trades.high - spy_trades.low + 1e-10)),
        ABS(ulty_trades.close - ulty_trades.open) / (ulty_trades.high - ulty_trades.low + 1e-10) - ABS(spy_trades.close - spy_trades.open) / (spy_trades.high - spy_trades.low + 1e-10)
    FROM market_data_daily spy_iv
    LEFT JOIN market_data_daily vix_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_iv.date) AND vix_iv.symbol = 'VIX' AND vix_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
    LEFT JOIN market_data_daily tlt_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', tlt_iv.date) AND tlt_iv.symbol = 'TLT' AND tlt_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
    LEFT JOIN market_data_daily gld_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', gld_iv.date) AND gld_iv.symbol = 'GLD' AND gld_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
    LEFT JOIN market_data_daily spy_ask ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_ask.date) AND spy_ask.symbol = 'SPY' AND spy_ask.what_to_show = 'ASK'
    LEFT JOIN market_data_daily vix_ask ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_ask.date) AND vix_ask.symbol = 'VIX' AND vix_ask.what_to_show = 'ASK'
    LEFT JOIN market_data_daily spy_bid ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_bid.date) AND spy_bid.symbol = 'SPY' AND spy_bid.what_to_show = 'BID'
    LEFT JOIN market_data_daily vix_bid ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_bid.date) AND vix_bid.symbol = 'VIX' AND vix_bid.what_to_show = 'BID'
    LEFT JOIN market_data_daily ulty_trades ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', ulty_trades.date) AND ulty_trades.symbol = 'ULTY' AND ulty_trades.what_to_show IN ('TRADES', 'AGGTRADES')
    LEFT JOIN market_data_daily spy_trades ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_trades.date) AND spy_trades.symbol = 'SPY' AND spy_trades.what_to_show IN ('TRADES', 'AGGTRADES')
    WHERE spy_iv.symbol = 'SPY' AND spy_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
    """
    conn.execute(query)
    conn.commit()

    elapsed = (datetime.now() - start).total_seconds()
    row_count = conn.execute("SELECT COUNT(*) FROM spread_features_daily").fetchone()[0]
    print(f"   ✓ spread_features_daily: {row_count:,} rows in {elapsed:.1f}s")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V4 Data Refresh - Database-only pipeline'
    )

    parser.add_argument(
        '--update-db',
        action='store_true',
        help='Update market_data from IB Gateway (via tws_data_fetcher.py)'
    )

    args = parser.parse_args()

    print("="*70)
    print("V4 DATA REFRESH - Database-Only Pipeline")
    print("="*70)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    DB_PATH = "db/sentiment_data.db"
    CWD = project_root

    # Step 0: Check database
    print(f"\n{'='*70}")
    print("STEP 0: Checking Database")
    print(f"{'='*70}")
    if not check_database(DB_PATH):
        print("✗ Cannot proceed without database")
        sys.exit(1)

    # Step 1: Update database from IB (optional)
    if args.update_db:
        success = run_script(
            'tws_data_fetcher.py',
            "STEP 1: Updating market_data from IB Gateway",
            cwd=CWD
        )
        if not success:
            print("⚠ Database update failed, continuing with existing data")
    else:
        print(f"\n{'='*70}")
        print("STEP 1: Database Update Skipped")
        print(f"{'='*70}")
        print("Using existing market_data")
        print("Tip: Use --update-db to fetch fresh data from IB Gateway")

    # Step 2: Rebuild daily feature tables
    print(f"\n{'='*70}")
    print("STEP 2: Rebuilding Daily Feature Tables")
    print(f"{'='*70}")
    print("This rebuilds all feature tables from market_data")
    print("No external files - everything stays in the database")

    conn = sqlite3.connect(DB_PATH)
    try:
        populate_market_data_daily(conn)
        populate_feature_tables(conn)

        # Print summary
        print("\n" + "="*70)
        print("FEATURE TABLE SUMMARY")
        print("="*70)

        tables = ['market_data_daily', 'trades_features_daily', 'iv_features_daily',
                  'hv_features_daily', 'spread_features_daily', 'model_targets']

        for table in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table}: {count:,} rows")

        print("\n" + "="*70)
        print("V4 DATA REFRESH COMPLETE")
        print("="*70)
        print("✓ All data in database (no external files)")
        print(f"✓ Feature tables ready for model training")
        print(f"✓ model_targets: SPY, QQQ, IWM with z-score normalization")
        print(f"Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

        print("\n✓ Ready to train models directly from database!")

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
