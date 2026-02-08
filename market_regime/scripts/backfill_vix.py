#!/usr/bin/env python3
"""
VIX Historical Data Backfill Script

Fetches 10 years of daily bars for VXX (VIX ETF).
VXX tracks VIX futures and provides VIX exposure as a tradeable STK contract.

Saves data to Parquet file in data/raw/.

Run with: python scripts/backfill_vix.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.ib_connection import IBConnection
from src.ingestion.contract_resolver import get_contract
from src.ingestion.historical_fetcher import PacingCompliance, fetch_10_years_daily
from datetime import datetime


def fetch_vxx_10_years():
    """Fetch 10 years of VXX daily bars (VIX ETF proxy)."""
    # Create connection manager
    conn = IBConnection()

    try:
        # Connect to IB Gateway
        ib = conn.connect()
        pacer = PacingCompliance()

        # Get VXX contract (STK - VIX ETF)
        contract = get_contract('VXX', 'STK')

        print("=" * 60)
        print("VIX Historical Data Backfill (using VXX ETF)")
        print("=" * 60)
        print()
        print("Contract: VXX (iPath S&P 500 VIX ST Futures ETN)")
        print("         VIX proxy as tradeable STK contract")
        print("Duration: 10 years of daily bars")
        print()
        print("Estimated time: ~3 minutes (with pacing delays)")
        print()
        print("File will be saved to: data/raw/VIX_daily.parquet")
        print()
        print("-" * 60)
        print()

        # Use existing fetch function (same as SPY/QQQ/IWM/GLD)
        df = fetch_10_years_daily(ib, contract, 'VXX', pacer)

        # Save to Parquet (save as VIX_daily.parquet for consistency)
        output_path = "data/raw/VIX_daily.parquet"
        df.to_parquet(output_path, index=False)

        print()
        print("-" * 60)
        print(f"✓ VXX: Saved {len(df)} bars to {output_path}")
        print(f"  Date range: {df['date'].min()} to {df['date'].max()}")
        print("-" * 60)
        print()
        print("Note: File saved as VIX_daily.parquet for consistency")
        print("      with Phase 2 Plan 03 expectations.")
        print("-" * 60)
        print()

        return df

    finally:
        # Always disconnect
        conn.disconnect()


def main():
    """Run the VIX backfill (using VXX ETF)."""
    try:
        fetch_vxx_10_years()
        print()
        print("=" * 60)
        print("✓ VIX Backfill complete!")
        print("=" * 60)
    except Exception as e:
        print()
        print("=" * 60)
        print(f"✗ VIX Backfill failed: {e}")
        print("=" * 60)
        raise


if __name__ == "__main__":
    main()
