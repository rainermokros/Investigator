"""
Historical Data Fetcher with Pacing Compliance

Fetches historical daily bars from IBKR with:
- Request throttling to avoid pacing violations (Error 162)
- Chunked fetching for 10-year backfills
- RTH filtering for Regular Trading Hours only
- Progress tracking during backfill
"""

import time
from collections import deque
from datetime import datetime, timedelta
from threading import Lock
from typing import List

from ib_async import IB, util
from ib_async.contract import Contract

import pandas as pd


class PacingCompliance:
    """
    IBKR pacing violation prevention.

    IBKR enforces:
    - 60 requests per 10 minutes
    - No identical requests within 15 seconds

    This class tracks request timestamps and blocks until
    safe to make the next request.
    """

    def __init__(self, requests_per_10min: int = 60):
        """
        Initialize pacing compliance tracker.

        Args:
            requests_per_10min: Maximum requests allowed in 10-minute window
        """
        self.request_history = deque()  # Track (timestamp, contract_key) tuples
        self.lock = Lock()
        self.requests_per_10min = requests_per_10min

    def wait_if_needed(self, contract_key: str) -> None:
        """
        Block until safe to make next request.

        Enforces two rules:
        1. No more than 60 requests in any 10-minute window
        2. No identical requests (same contract_key) within 15 seconds

        Args:
            contract_key: Identifier for this request type (e.g., "SPY_daily")
        """
        with self.lock:
            now = time.time()

            # Remove requests older than 10 minutes (600 seconds)
            while self.request_history and self.request_history[0][0] < now - 600:
                self.request_history.popleft()

            # Check if we've hit the 10-minute limit
            if len(self.request_history) >= self.requests_per_10min:
                # Calculate how long to wait until oldest request expires
                sleep_time = 600 - (now - self.request_history[0][0])
                if sleep_time > 0:
                    print(f"Pacing limit reached. Sleeping {sleep_time:.1f}s")
                    time.sleep(sleep_time)
                    # Refresh now after sleeping
                    now = time.time()

            # Check for identical request within 15 seconds
            # Find the most recent request for this specific contract_key
            last_same_contract_time = None
            for timestamp, key in reversed(self.request_history):
                if key == contract_key:
                    last_same_contract_time = timestamp
                    break

            if last_same_contract_time is not None:
                time_since_last = now - last_same_contract_time
                if time_since_last < 15:
                    time.sleep(15 - time_since_last)
                    # Refresh now after sleeping
                    now = time.time()

            # Record this request with its contract key (using current time after any sleeps)
            self.request_history.append((now, contract_key))


def fetch_10_years_daily(
    ib: IB, contract: Contract, symbol: str, pacer: PacingCompliance
) -> pd.DataFrame:
    """
    Fetch 10 years of daily bars in 1-year chunks.

    IBKR doesn't allow 10 years of daily data in a single request.
    This function chunks the request into 1-year segments and
    stitches the results together.

    Args:
        ib: Connected IB instance
        contract: IBKR Contract object
        symbol: Ticker symbol (for progress reporting)
        pacer: PacingCompliance instance for throttling

    Returns:
        pandas DataFrame with columns:
        - date (index): Trading date
        - open: Opening price
        - high: Highest price
        - low: Lowest price
        - close: Closing price
        - volume: Trading volume
        - barCount: Number of bars in this aggregation
        - average: Average price
    """
    all_bars = []
    end_date = datetime.now()

    # Fetch in 1-year chunks (10 iterations for 10 years)
    for year in range(10):
        # Throttle request to avoid pacing violations
        pacer.wait_if_needed(f"{symbol}_daily")

        # Request 1 year of daily bars
        bars = ib.reqHistoricalData(
            contract,
            endDateTime=end_date.strftime("%Y%m%d %H:%M:%S"),
            durationStr="1 Y",
            barSizeSetting="1 day",
            whatToShow="TRADES",
            useRTH=True,  # Regular Trading Hours only
            formatDate=1,  # Format as yyyymmdd
        )

        all_bars.extend(bars)

        # Move end date back 1 year for next chunk
        end_date = end_date - timedelta(days=365)

        print(f"{symbol}: Fetched year {year + 1}, total bars: {len(all_bars)}")

    # Convert to DataFrame
    # util.df() creates DataFrame with proper datetime indexing
    df = util.df(all_bars)

    # IB returns data in descending chronological order (newest first)
    # Reverse to get ascending order (oldest first)
    df = df.iloc[::-1]

    # Reset index to make date a column
    df = df.reset_index(drop=False)

    return df


def backfill_all_stocks() -> None:
    """
    Orchestrate 10-year backfill for all stock symbols.

    Fetches historical daily bars for SPY, QQQ, IWM, and GLD,
    then saves each to Parquet files in data/raw/.

    This is a one-time operation to establish historical baseline.
    After backfill, use daily appends to stay current.

    Files created:
    - data/raw/SPY_daily.parquet
    - data/raw/QQQ_daily.parquet
    - data/raw/IWM_daily.parquet
    - data/raw/GLD_daily.parquet
    """
    from .ib_connection import IBConnection
    from .contract_resolver import get_contract

    # Create connection manager
    conn = IBConnection()

    try:
        # Connect to IB Gateway
        ib = conn.connect()

        # Create pacing compliance tracker
        pacer = PacingCompliance()

        # Define symbols to backfill
        symbols = ["SPY", "QQQ", "IWM", "GLD"]

        # Fetch data for each symbol
        for symbol in symbols:
            print(f"\n=== Backfilling {symbol} ===")

            # Get contract
            contract = get_contract(symbol, "STK")

            # Fetch 10 years of daily bars
            df = fetch_10_years_daily(ib, contract, symbol, pacer)

            # Save to Parquet
            output_path = f"data/raw/{symbol}_daily.parquet"
            df.to_parquet(output_path, index=False)

            print(
                f"{symbol}: Saved {len(df)} bars to {output_path}\n"
                f"  Date range: {df['date'].min()} to {df['date'].max()}"
            )

    finally:
        # Always disconnect
        conn.disconnect()


# Convenience function for async compatibility
async def backfill_all_stocks_async() -> None:
    """
    Async wrapper for backfill_all_stocks.

    Provided for compatibility but delegates to sync version.
    """
    backfill_all_stocks()
