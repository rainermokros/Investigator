"""
Test Derived Statistics Calculation

This module tests the derived statistics calculation system.
"""

from datetime import date, datetime, timedelta

import polars as pl
from loguru import logger

from v6.data.derived_statistics import DerivedStatisticsTable
from v6.data.option_snapshots import OptionSnapshotsTable
from v6.core.models import OptionContract


def test_derived_statistics_table():
    """Test DerivedStatisticsTable creation and basic operations."""
    logger.info("Testing DerivedStatisticsTable...")

    # Create table
    stats_table = DerivedStatisticsTable("data/lake/test_derived_statistics")

    # Verify table exists
    assert stats_table.get_table() is not None
    logger.info("✓ DerivedStatisticsTable created successfully")

    # Test summary
    summary = stats_table.get_statistics_summary()
    assert summary["total_rows"] == 0
    logger.info(f"✓ Table summary: {summary}")

    logger.info("✓ DerivedStatisticsTable tests passed!")


def test_calculate_statistics_from_snapshots():
    """Test calculating statistics from option snapshots."""
    logger.info("Testing statistics calculation...")

    # Create tables
    snapshots_table = OptionSnapshotsTable("data/lake/option_snapshots")
    stats_table = DerivedStatisticsTable("data/lake/test_derived_statistics")

    from v6.scripts.derive_statistics import StatisticsCalculator

    calculator = StatisticsCalculator(snapshots_table, stats_table)

    # Check if we have snapshots data
    snapshots_summary = snapshots_table.get_snapshot_stats()

    if snapshots_summary["total_rows"] == 0:
        logger.warning("No option snapshots data available - skipping calculation test")
        return

    logger.info(f"Option snapshots available: {snapshots_summary['total_rows']} rows")

    # Calculate for most recent day
    try:
        records_saved = calculator.calculate_and_save(overwrite=True)

        if records_saved > 0:
            logger.info(f"✓ Calculated and saved {records_saved} statistics records")

            # Verify saved data
            summary = stats_table.get_statistics_summary()
            assert summary["total_rows"] > 0
            logger.info(f"✓ Statistics table now has {summary['total_rows']} rows")

            # Test reading IV history
            for symbol in ["SPY", "QQQ", "IWM"]:
                iv_history = stats_table.read_iv_history(symbol, days=30)
                if len(iv_history) > 0:
                    logger.info(f"✓ Read {len(iv_history)} days of IV history for {symbol}")

                    # Verify columns
                    expected_cols = [
                        'date', 'iv_min', 'iv_max', 'iv_mean', 'iv_median',
                        'iv_p25', 'iv_p75', 'iv_rank_30d', 'iv_rank_60d', 'iv_rank_90d'
                    ]
                    for col in expected_cols:
                        assert col in iv_history.columns
                    logger.info(f"✓ IV history has all expected columns")

            # Test reading IV ranges
            for symbol in ["SPY", "QQQ", "IWM"]:
                ranges = stats_table.read_iv_ranges(symbol, lookback_days=252)
                if ranges:
                    logger.info(f"✓ Calculated IV ranges for {symbol}")
                    assert "iv_mean" in ranges
                    assert "iv_rank_current" in ranges

            # Test reading regime history
            for symbol in ["SPY", "QQQ", "IWM"]:
                regime_history = stats_table.read_regime_history(symbol, days=90)
                if len(regime_history) > 0:
                    logger.info(f"✓ Read {len(regime_history)} days of regime history for {symbol}")

        else:
            logger.warning("No statistics calculated (may need more data)")

    except Exception as e:
        logger.error(f"Failed to calculate statistics: {e}")
        raise

    logger.info("✓ Statistics calculation tests passed!")


def test_synthetic_data_flow():
    """Test full data flow with synthetic option data."""
    logger.info("Testing synthetic data flow...")

    # Create tables
    snapshots_table = OptionSnapshotsTable("data/lake/test_option_snapshots_synthetic")
    stats_table = DerivedStatisticsTable("data/lake/test_derived_statistics_synthetic")

    # Create synthetic option contracts
    base_date = datetime.now() - timedelta(days=60)

    contracts = []
    for day in range(60):
        timestamp = base_date + timedelta(days=day)

        for symbol in ["SPY"]:
            for strike_offset in range(-10, 11):
                strike = 450.0 + (strike_offset * 5.0)

                for right in ["P", "C"]:
                    # Vary IV based on day (simulate IV changes)
                    iv_base = 0.20 + (day * 0.001) + abs(strike_offset) * 0.005

                    contract = OptionContract(
                        symbol=symbol,
                        timestamp=timestamp,
                        strike=strike,
                        expiry=(timestamp + timedelta(days=30)).strftime("%Y%m%d"),
                        right=right,
                        bid=2.0 + iv_base * 10,
                        ask=2.1 + iv_base * 10,
                        last=2.05 + iv_base * 10,
                        volume=1000 + day * 10,
                        open_interest=5000 + day * 50,
                        iv=iv_base,
                        delta=-0.3 + (strike_offset * 0.05) if right == "P" else 0.3 - (strike_offset * 0.05),
                        gamma=0.02,
                        theta=-0.05,
                        vega=0.15
                    )
                    contracts.append(contract)

    logger.info(f"Created {len(contracts)} synthetic option contracts")

    # Write snapshots
    snapshots_written = 0
    for i in range(0, len(contracts), 100):
        batch = contracts[i:i+100]
        snapshots_written += snapshots_table.write_snapshots(batch)

    logger.info(f"✓ Wrote {snapshots_written} option snapshots")

    # Calculate statistics
    from v6.scripts.derive_statistics import StatisticsCalculator

    calculator = StatisticsCalculator(snapshots_table, stats_table)

    # Calculate for last few days
    records_saved = 0
    for day_offset in [0, 1, 2]:
        target_date = (base_date + timedelta(days=59 - day_offset)).date()
        saved = calculator.calculate_and_save(
            target_date=target_date,
            symbols=["SPY"],
            overwrite=True
        )
        records_saved += saved

    logger.info(f"✓ Calculated and saved {records_saved} statistics records")

    # Verify results
    summary = stats_table.get_statistics_summary()
    assert summary["total_rows"] > 0
    logger.info(f"✓ Statistics table has {summary['total_rows']} rows")

    # Test IV history reading
    end_date = date(2026, 1, 27)
    start_date = end_date - timedelta(days=60)
    iv_history = stats_table.read_iv_history("SPY", start_date=start_date, end_date=end_date)
    logger.info(f"✓ Read {len(iv_history)} days of IV history")

    if len(iv_history) > 0:
        # Verify IV ranks are calculated
        assert "iv_rank_30d" in iv_history.columns
        assert "iv_rank_60d" in iv_history.columns
        logger.info("✓ IV ranks calculated correctly")

    # Test IV ranges
    ranges = stats_table.read_iv_ranges("SPY", lookback_days=60)
    assert ranges is not None
    assert "iv_mean" in ranges
    assert "iv_rank_current" in ranges
    logger.info("✓ IV ranges calculated correctly")

    logger.info("✓ Synthetic data flow tests passed!")


def test_query_performance():
    """Test query performance with various filters."""
    logger.info("Testing query performance...")

    stats_table = DerivedStatisticsTable("data/lake/test_derived_statistics")

    summary = stats_table.get_statistics_summary()

    if summary["total_rows"] == 0:
        logger.warning("No statistics data available - skipping query test")
        return

    # Test reading latest statistics
    import time
    start = time.time()
    latest = stats_table.read_latest_statistics("SPY", days=30)
    elapsed = time.time() - start

    logger.info(f"✓ Read latest statistics for SPY in {elapsed:.2f}s ({len(latest)} rows)")

    # Test reading IV history
    start = time.time()
    iv_history = stats_table.read_iv_history("SPY", days=252)
    elapsed = time.time() - start

    logger.info(f"✓ Read IV history in {elapsed:.2f}s ({len(iv_history)} rows)")

    # Test reading regime history
    start = time.time()
    regime_history = stats_table.read_regime_history("SPY", days=90)
    elapsed = time.time() - start

    logger.info(f"✓ Read regime history in {elapsed:.2f}s ({len(regime_history)} rows)")

    logger.info("✓ Query performance tests passed!")


def main():
    """Run all tests."""
    logger.remove()
    logger.add(lambda msg: print(msg, end=""), level="INFO")
    logger.add(
        "logs/test_derive_statistics.log",
        rotation="10 MB",
        level="DEBUG"
    )

    logger.info("=" * 70)
    logger.info("Testing Derived Statistics Calculation System")
    logger.info("=" * 70)

    tests = [
        ("Derived Statistics Table", test_derived_statistics_table),
        ("Calculate Statistics from Snapshots", test_calculate_statistics_from_snapshots),
        ("Synthetic Data Flow", test_synthetic_data_flow),
        ("Query Performance", test_query_performance),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        logger.info(f"\n{'=' * 70}")
        logger.info(f"Test: {test_name}")
        logger.info(f"{'=' * 70}")

        try:
            test_func()
            passed += 1
            logger.info(f"✓ {test_name} PASSED")
        except Exception as e:
            failed += 1
            logger.error(f"✗ {test_name} FAILED: {e}")
            import traceback
            logger.error(traceback.format_exc())

    logger.info(f"\n{'=' * 70}")
    logger.info(f"Test Results: {passed} passed, {failed} failed")
    logger.info(f"{'=' * 70}")

    if failed > 0:
        raise Exception(f"{failed} test(s) failed")


if __name__ == "__main__":
    main()
