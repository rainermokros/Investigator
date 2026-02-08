#!/usr/bin/env python3
"""
Historical Data Backfill Script

Fetches 10 years of daily bars for SPY, QQQ, IWM, and GLD.
Saves each symbol's data to Parquet files in data/raw/.

Run with: python scripts/backfill_historical_data.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.historical_fetcher import backfill_all_stocks


def main():
    """Run the backfill."""
    print("=" * 60)
    print("Historical Data Backfill")
    print("=" * 60)
    print()
    print("This will fetch 10 years of daily bars for:")
    print("  - SPY (SPDR S&P 500 ETF)")
    print("  - QQQ ( Invesco QQQ Trust)")
    print("  - IWM (iShares Russell 2000 ETF)")
    print("  - GLD (SPDR Gold Shares)")
    print()
    print("Estimated time: ~3 minutes (with pacing delays)")
    print()
    print("Files will be saved to: data/raw/")
    print()

    try:
        backfill_all_stocks()
        print()
        print("=" * 60)
        print("✓ Backfill complete!")
        print("=" * 60)
    except Exception as e:
        print()
        print("=" * 60)
        print(f"✗ Backfill failed: {e}")
        print("=" * 60)
        raise


if __name__ == "__main__":
    main()
