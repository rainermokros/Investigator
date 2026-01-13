#!/usr/bin/env python3
"""
Generate daily binary targets for ML training.

Uses 5-day forward price return with z-score normalization (6-month rolling window).
Fixed z-score thresholds: -0.5 (bearish, DOWN), +0.5 (bullish, UP).
Middle 1/3 (ambiguous/sideways) dropped.

Per-asset calculation: SPY, QQQ, IWM each have own volatility profile.
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import sqlite3


def setup_logging(symbol: str = None) -> logging.Logger:
    """Setup logging to file."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = f"/tmp/generate_targets_{timestamp}.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )

    logger = logging.getLogger(__name__)
    logger.info(f"Logging to: {log_file}")
    return logger


def load_price_data(db_path: str, symbols: list, start_date: str = None, end_date: str = None) -> pd.DataFrame:
    """
    Load daily closing prices from market_data table.

    Aggregates intraday data to daily closing prices (last close of each day).
    Filters out bad prices (< 1 or > 10000).
    """
    conn = sqlite3.connect(db_path)

    # Aggregate to daily closing prices
    query = f"""
        SELECT
            DATE(date) as date,
            symbol,
            MAX(close) as close
        FROM market_data
        WHERE symbol IN ({','.join(['?' for _ in symbols])})
            AND close > 1
            AND close < 10000
    """
    params = symbols.copy()

    if start_date:
        query += " AND DATE(date) >= ?"
        params.append(start_date)

    if end_date:
        query += " AND DATE(date) <= ?"
        params.append(end_date)

    query += " GROUP BY DATE(date), symbol ORDER BY DATE(date), symbol"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if df.empty:
        raise ValueError(f"No data found for symbols: {symbols}")

    return df


def calculate_targets(df: pd.DataFrame, logger: logging.Logger) -> pd.DataFrame:
    """
    Calculate binary targets using z-score normalization.

    Process:
    1. Calculate 5-day forward return
    2. Calculate 6-month rolling statistics (per asset)
    3. Normalize to z-scores
    4. Classify with fixed thresholds (-0.5, +0.5)
    5. Drop middle 1/3 (ambiguous/sideways)

    Returns DataFrame with targets for each symbol.
    """
    results = []

    for symbol in df['symbol'].unique():
        logger.info(f"Processing {symbol}...")

        # Filter single symbol
        symbol_df = df[df['symbol'] == symbol].copy().sort_values('date')

        # Calculate 5-day forward return
        symbol_df['future_return'] = symbol_df['close'].shift(-5) / symbol_df['close'] - 1

        # 6-month rolling statistics (126 trading days)
        window = 126
        symbol_df['rolling_mean'] = symbol_df['future_return'].rolling(window).mean()
        symbol_df['rolling_std'] = symbol_df['future_return'].rolling(window).std()

        # Normalize to z-scores
        symbol_df['z_score'] = (symbol_df['future_return'] - symbol_df['rolling_mean']) / symbol_df['rolling_std']

        # Classify with fixed thresholds
        conditions = [
            symbol_df['z_score'] <= -0.5,   # Lowest 1/3 → 0 (bearish)
            symbol_df['z_score'] >= 0.5,    # Highest 1/3 → 1 (bullish)
        ]
        choices = [0, 1]
        symbol_df['target_value'] = np.select(conditions, choices, default=np.nan)

        # Keep only columns we need
        result = symbol_df[[
            'date', 'symbol', 'future_return', 'z_score',
            'rolling_mean', 'rolling_std', 'target_value'
        ]].copy()

        results.append(result)

        # Log statistics
        valid_targets = result.dropna(subset=['target_value'])
        logger.info(f"{symbol}: Total rows={len(result)}, Valid targets={len(valid_targets)}, "
                   f"Dropped={len(result) - len(valid_targets)}")

        if len(valid_targets) > 0:
            class_counts = valid_targets['target_value'].value_counts()
            logger.info(f"{symbol} class balance: {class_counts.to_dict()}")

            z_stats = valid_targets['z_score'].describe()
            logger.info(f"{symbol} z-score stats: mean={z_stats['mean']:.4f}, "
                       f"std={z_stats['std']:.4f}, min={z_stats['min']:.4f}, "
                       f"max={z_stats['max']:.4f}")

    # Combine all symbols
    combined = pd.concat(results, ignore_index=True)

    # Drop middle 1/3 (target_value is NaN)
    combined = combined.dropna(subset=['target_value'])
    combined['target_value'] = combined['target_value'].astype(int)

    return combined


def create_tables(conn: sqlite3.Connection, logger: logging.Logger):
    """Create model_targets table if not exists."""
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS model_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            symbol TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_value INTEGER NOT NULL,
            future_return REAL NOT NULL,
            z_score REAL NOT NULL,
            rolling_mean REAL NOT NULL,
            rolling_std REAL NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(date, symbol, target_type)
        )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_model_targets_date ON model_targets(date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_model_targets_symbol ON model_targets(symbol)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_model_targets_type ON model_targets(target_type)")

    conn.commit()
    logger.info("Database table 'model_targets' created/verified")


def insert_targets(conn: sqlite3.Connection, targets_df: pd.DataFrame, force: bool, logger: logging.Logger):
    """Insert targets to database."""
    cursor = conn.cursor()

    target_type = 'binary_forward_5d_zscore'

    # Check if data already exists
    cursor.execute("""
        SELECT COUNT(*) FROM model_targets
        WHERE target_type = ?
    """, (target_type,))

    existing_count = cursor.fetchone()[0]

    if existing_count > 0 and not force:
        logger.warning(f"Database already has {existing_count} targets with type '{target_type}'. "
                      f"Use --force to overwrite.")
        return

    if force:
        logger.info(f"Deleting existing targets (force mode)...")
        cursor.execute("DELETE FROM model_targets WHERE target_type = ?", (target_type,))
        conn.commit()

    # Prepare data for insertion
    targets_df['target_type'] = target_type

    # Skip rows where z_score is NaN (rolling window warmup)
    insert_df = targets_df.dropna(subset=['z_score', 'rolling_mean', 'rolling_std'])

    if len(insert_df) == 0:
        logger.warning("No valid data to insert (all NaN after rolling window warmup)")
        return

    # Insert data
    inserted = 0
    for _, row in insert_df.iterrows():
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO model_targets
                (date, symbol, target_type, target_value, future_return, z_score, rolling_mean, rolling_std)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                row['date'],
                row['symbol'],
                row['target_type'],
                int(row['target_value']),
                float(row['future_return']),
                float(row['z_score']),
                float(row['rolling_mean']),
                float(row['rolling_std'])
            ))
            inserted += 1
        except Exception as e:
            logger.error(f"Error inserting row {row['date']}, {row['symbol']}: {e}")

    conn.commit()
    logger.info(f"Inserted {inserted} targets to database")


def main():
    """Main execution."""
    parser = argparse.ArgumentParser(description="Generate daily binary targets for ML training")
    parser.add_argument('--symbols', type=str, default='SPY,QQQ,IWM',
                       help='Comma-separated list of symbols (default: SPY,QQQ,IWM)')
    parser.add_argument('--start-date', type=str, default=None,
                       help='Start date (YYYY-MM-DD), for backfill')
    parser.add_argument('--end-date', type=str, default=None,
                       help='End date (YYYY-MM-DD), for backfill')
    parser.add_argument('--force', action='store_true',
                       help='Overwrite existing targets')
    parser.add_argument('--db-path', type=str, default='db/sentiment_data.db',
                       help='Path to database')

    args = parser.parse_args()

    # Setup
    logger = setup_logging()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    logger.info(f"Starting target generation for symbols: {symbols}")
    logger.info(f"Date range: {args.start_date or 'earliest'} to {args.end_date or 'latest'}")
    logger.info(f"Force mode: {args.force}")

    try:
        # Load data
        logger.info("Loading price data from database...")
        df = load_price_data(args.db_path, symbols, args.start_date, args.end_date)
        logger.info(f"Loaded {len(df)} rows for {len(symbols)} symbols")

        # Calculate targets
        logger.info("Calculating targets with z-score normalization...")
        targets_df = calculate_targets(df, logger)

        if len(targets_df) == 0:
            logger.error("No targets generated (all rows dropped)")
            return 1

        # Insert to database
        logger.info("Inserting targets to database...")
        conn = sqlite3.connect(args.db_path)
        create_tables(conn, logger)
        insert_targets(conn, targets_df, args.force, logger)
        conn.close()

        logger.info("Target generation complete!")
        return 0

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
