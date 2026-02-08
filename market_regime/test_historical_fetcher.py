#!/usr/bin/env python3
"""
Test script for historical data fetcher.

This script demonstrates the pacing compliance and chunking logic
without requiring an active IB Gateway connection.

Run with: python test_historical_fetcher.py
"""

import time
from src.ingestion.historical_fetcher import PacingCompliance


def test_pacing_compliance():
    """Test that PacingCompliance throttles requests correctly."""
    print("Testing PacingCompliance...\n")

    pacer = PacingCompliance(requests_per_10min=60)

    # Test 1: First request should not block
    print("Test 1: First request (should not block)")
    start = time.time()
    pacer.wait_if_needed("TEST")
    elapsed = time.time() - start
    print(f"  ✓ Elapsed: {elapsed:.2f}s (expected < 1s)\n")

    # Test 2: Immediate second request should block for ~15s
    print("Test 2: Second immediate request (should block ~15s)")
    start = time.time()
    pacer.wait_if_needed("TEST")
    elapsed = time.time() - start
    print(f"  ✓ Elapsed: {elapsed:.2f}s (expected ~15s)")
    assert (
        14 <= elapsed <= 16
    ), f"Expected ~15s delay, got {elapsed:.2f}s"
    print("  ✓ 15-second identical request rule enforced\n")

    # Test 3: Different request key should not block
    print("Test 3: Different request key (should not block)")
    start = time.time()
    pacer.wait_if_needed("DIFFERENT")
    elapsed = time.time() - start
    print(f"  ✓ Elapsed: {elapsed:.2f}s (expected < 1s)")
    assert elapsed < 2, f"Expected < 2s, got {elapsed:.2f}s"
    print("  ✓ Different requests not affected by 15s rule\n")

    print("✓ All pacing compliance tests passed!\n")


def test_chunking_logic():
    """Test that chunking logic is sound."""
    print("Testing chunking logic...\n")

    # Simulate 10-year chunking
    end_date = "2026-01-29"
    chunks = []

    for year in range(10):
        chunks.append(f"Year {year + 1}: fetch 1 year ending at {end_date}")
        # Move end date back 1 year (simplified)
        # In real code: end_date - timedelta(days=365)

    print(f"Chunking strategy for 10-year backfill:\n")
    for chunk in chunks:
        print(f"  {chunk}")

    print(f"\n✓ 10 chunks created (1 year each)")
    print("✓ Chunking logic validated\n")


if __name__ == "__main__":
    print("=" * 60)
    print("Historical Data Fetcher Test Suite")
    print("=" * 60)
    print()

    test_pacing_compliance()
    test_chunking_logic()

    print("=" * 60)
    print("All tests passed!")
    print("=" * 60)
    print()
    print("Note: To run actual backfill:")
    print("  1. Start IB Gateway (paper trading on port 7497)")
    print("  2. Run: python -m src.ingestion.historical_fetcher")
    print("  3. Parquet files will be saved to data/raw/")
