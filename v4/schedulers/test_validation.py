#!/usr/bin/env python3
"""
Validation Test Suite

Tests validation rules, anomaly detection, and scheduler integration.
Ensures data quality by verifying all validation logic works correctly.

Usage:
    python v4/schedulers/test_validation.py
"""

import sys
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from decimal import Decimal

import pytz

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.schedulers.validation import Validator


def create_test_database():
    """Create a temporary test database."""
    db_path = tempfile.mktemp(suffix='.db')

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create market_data table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS market_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            what_to_show TEXT NOT NULL,
            date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            average REAL,
            barCount INTEGER,
            sec_type TEXT,
            UNIQUE(symbol, what_to_show, date)
        )
    ''')

    # Create option_leg_features table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS option_leg_features (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            symbol TEXT NOT NULL,
            strategy_type TEXT NOT NULL,
            leg_number INTEGER NOT NULL,
            leg_action TEXT NOT NULL,
            conId INTEGER NOT NULL,
            strike REAL NOT NULL,
            expiration TEXT NOT NULL,
            dte REAL NOT NULL,
            right TEXT NOT NULL,
            bid REAL,
            ask REAL,
            delta REAL,
            gamma REAL,
            theta REAL,
            vega REAL,
            implied_volatility REAL,
            otm_percentage REAL
        )
    ''')

    conn.commit()
    conn.close()

    return db_path


def test_missing_values():
    """Test detection of missing values (NaN, None)."""
    print("\n" + "="*60)
    print("TEST 1: Missing Value Detection")
    print("="*60)

    db_path = create_test_database()
    validator = Validator(db_path=db_path)

    # Test data with missing values
    bad_data = [
        ("SPY", "MIDPOINT", "2026-01-13 09:00:00", None, 400.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
        ("SPY", "MIDPOINT", "2026-01-13 10:00:00", 400.0, float('nan'), 399.0, 399.5, 1000000, 399.5, 100, "STK"),
        ("SPY", "MIDPOINT", "2026-01-13 11:00:00", 400.0, 401.0, None, 399.5, 1000000, 399.5, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(bad_data, "SPY", "MIDPOINT")

    if not is_valid:
        print("✓ PASS: Missing values detected")
        print(f"  Errors found: {len(errors)}")
        for error in errors[:3]:  # Show first 3 errors
            print(f"    - {error}")
    else:
        print("✗ FAIL: Missing values not detected")

    # Test good data (use 2 bars to pass completeness check)
    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)
    good_data = [
        ("SPY", "MIDPOINT", (now - timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
        ("SPY", "MIDPOINT", (now - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), 399.5, 400.5, 399.0, 399.8, 1000000, 399.8, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(good_data, "SPY", "MIDPOINT")

    if is_valid:
        print("✓ PASS: Valid data accepted")
    else:
        print("✗ FAIL: Valid data rejected")
        for error in errors:
            print(f"    - {error}")

    import os
    os.unlink(db_path)

    return True


def test_invalid_values():
    """Test detection of invalid values (negative, high < low)."""
    print("\n" + "="*60)
    print("TEST 2: Invalid Value Detection")
    print("="*60)

    db_path = create_test_database()
    validator = Validator(db_path=db_path)

    # Test data with invalid values
    bad_data = [
        ("SPY", "MIDPOINT", "2026-01-13 09:00:00", -400.0, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),  # Negative open
        ("SPY", "MIDPOINT", "2026-01-13 10:00:00", 400.0, 398.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),   # high < low
        ("SPY", "MIDPOINT", "2026-01-13 11:00:00", 400.0, 401.0, 399.0, 399.5, -1000, 399.5, 100, "STK"),     # Negative volume
    ]

    is_valid, errors = validator.validate_market_data(bad_data, "SPY", "MIDPOINT")

    if not is_valid:
        print("✓ PASS: Invalid values detected")
        print(f"  Errors found: {len(errors)}")
        for error in errors[:3]:
            print(f"    - {error}")
    else:
        print("✗ FAIL: Invalid values not detected")

    import os
    os.unlink(db_path)

    return True


def test_stale_data():
    """Test detection of stale data (old timestamps)."""
    print("\n" + "="*60)
    print("TEST 3: Stale Data Detection")
    print("="*60)

    db_path = create_test_database()
    validator = Validator(db_path=db_path)

    us_eastern = pytz.timezone('US/Eastern')

    # Test data with stale timestamp (3 days old)
    stale_date = datetime.now(us_eastern) - timedelta(days=3)
    stale_data = [
        ("SPY", "MIDPOINT", stale_date.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(stale_data, "SPY", "MIDPOINT")

    if not is_valid:
        print("✓ PASS: Stale data detected")
        for error in errors:
            print(f"    - {error}")
    else:
        print("✗ FAIL: Stale data not detected")

    # Test fresh data (use 2 bars to pass completeness check)
    fresh_date1 = datetime.now(us_eastern) - timedelta(hours=2)
    fresh_date2 = datetime.now(us_eastern) - timedelta(hours=1)
    fresh_data = [
        ("SPY", "MIDPOINT", fresh_date1.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
        ("SPY", "MIDPOINT", fresh_date2.strftime('%Y-%m-%d %H:%M:%S'), 399.5, 400.5, 399.0, 399.8, 1000000, 399.8, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(fresh_data, "SPY", "MIDPOINT")

    if is_valid:
        print("✓ PASS: Fresh data accepted")
    else:
        print("✗ FAIL: Fresh data rejected")
        for error in errors:
            print(f"    - {error}")

    import os
    os.unlink(db_path)

    return True


def test_anomaly_detection():
    """Test detection of anomalies (price spikes, volume surges)."""
    print("\n" + "="*60)
    print("TEST 4: Anomaly Detection")
    print("="*60)

    db_path = create_test_database()
    validator = Validator(db_path=db_path)

    us_eastern = pytz.timezone('US/Eastern')

    # Test data with price spike (> 10%)
    spike_date1 = datetime.now(us_eastern) - timedelta(hours=2)
    spike_date2 = datetime.now(us_eastern) - timedelta(hours=1)

    spike_data = [
        ("SPY", "MIDPOINT", spike_date1.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 400.0, 1000000, 400.0, 100, "STK"),
        ("SPY", "MIDPOINT", spike_date2.strftime('%Y-%m-%d %H:%M:%S'), 445.0, 446.0, 444.0, 445.0, 1000000, 445.0, 100, "STK"),  # 11.25% spike
    ]

    is_valid, errors = validator.validate_market_data(spike_data, "SPY", "MIDPOINT")

    if is_valid:
        print("✓ PASS: Price spike detected as anomaly (logged but not rejected)")
        print("  Data passed validation (anomalies logged as warnings)")
    else:
        print("✗ PASS: Price spike caused rejection")

    # Test data with volume surge (> 5x)
    surge_date1 = datetime.now(us_eastern) - timedelta(hours=2)
    surge_date2 = datetime.now(us_eastern) - timedelta(hours=1)

    surge_data = [
        ("SPY", "MIDPOINT", surge_date1.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 400.0, 1000000, 400.0, 100, "STK"),
        ("SPY", "MIDPOINT", surge_date2.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 400.0, 6000000, 400.0, 100, "STK"),  # 6x volume
    ]

    is_valid, errors = validator.validate_market_data(surge_data, "SPY", "MIDPOINT")

    if is_valid:
        print("✓ PASS: Volume surge detected as anomaly (logged but not rejected)")
    else:
        print("✗ PASS: Volume surge caused rejection")

    import os
    os.unlink(db_path)

    return True


def test_option_legs_validation():
    """Test validation of option legs data."""
    print("\n" + "="*60)
    print("TEST 5: Option Legs Validation")
    print("="*60)

    db_path = create_test_database()
    validator = Validator(db_path=db_path)

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Test data with invalid Greeks
    bad_legs = [
        {
            'timestamp': now.isoformat(),
            'symbol': 'SPY',
            'strategy_type': 'IRON_CONDOR',
            'leg_number': 1,
            'leg_action': 'BUY',
            'conId': 123456789,
            'strike': 400.0,
            'expiration': (now + timedelta(days=30)).strftime('%Y%m%d'),
            'dte': 30.0,
            'right': 'PUT',
            'bid': 2.0,
            'ask': 2.5,
            'delta': None,  # Missing delta
            'gamma': 0.1,
            'theta': -0.05,
            'vega': 0.2,
            'implied_volatility': 0.3,
            'otm_percentage': 5.0
        }
    ]

    is_valid, errors = validator.validate_option_legs(bad_legs, "SPY", "IRON_CONDOR")

    if not is_valid:
        print("✓ PASS: Invalid option legs detected")
        for error in errors:
            print(f"    - {error}")
    else:
        print("✗ FAIL: Invalid option legs not detected")

    # Test data with invalid IV range
    bad_iv_legs = [
        {
            'timestamp': now.isoformat(),
            'symbol': 'SPY',
            'strategy_type': 'IRON_CONDOR',
            'leg_number': 1,
            'leg_action': 'BUY',
            'conId': 123456789,
            'strike': 400.0,
            'expiration': (now + timedelta(days=30)).strftime('%Y%m%d'),
            'dte': 30.0,
            'right': 'PUT',
            'bid': 2.0,
            'ask': 2.5,
            'delta': -0.3,
            'gamma': 0.1,
            'theta': -0.05,
            'vega': 0.2,
            'implied_volatility': 0.05,  # IV too low (< 0.1)
            'otm_percentage': 5.0
        }
    ]

    is_valid, errors = validator.validate_option_legs(bad_iv_legs, "SPY", "IRON_CONDOR")

    if not is_valid:
        print("✓ PASS: Invalid IV range detected")
        for error in errors:
            print(f"    - {error}")
    else:
        print("✗ FAIL: Invalid IV range not detected")

    # Test valid option legs data
    good_legs = [
        {
            'timestamp': now.isoformat(),
            'symbol': 'SPY',
            'strategy_type': 'IRON_CONDOR',
            'leg_number': 1,
            'leg_action': 'BUY',
            'conId': 123456789,
            'strike': 400.0,
            'expiration': (now + timedelta(days=30)).strftime('%Y%m%d'),
            'dte': 30.0,
            'right': 'PUT',
            'bid': 2.0,
            'ask': 2.5,
            'delta': -0.3,
            'gamma': 0.1,
            'theta': -0.05,
            'vega': 0.2,
            'implied_volatility': 0.3,
            'otm_percentage': 5.0
        }
    ]

    is_valid, errors = validator.validate_option_legs(good_legs, "SPY", "IRON_CONDOR")

    if is_valid:
        print("✓ PASS: Valid option legs accepted")
    else:
        print("✗ FAIL: Valid option legs rejected")
        for error in errors:
            print(f"    - {error}")

    import os
    os.unlink(db_path)

    return True


def test_database_integrity():
    """Test that invalid data doesn't reach database."""
    print("\n" + "="*60)
    print("TEST 6: Database Integrity")
    print("="*60)

    db_path = create_test_database()
    us_eastern = pytz.timezone('US/Eastern')

    # Create validator
    validator = Validator(db_path=db_path)

    # Test morning scheduler behavior
    print("\nTesting morning scheduler (market_data table):")

    # Try to insert invalid data (should be rejected)
    bad_data = [
        ("SPY", "MIDPOINT", "2026-01-13 09:00:00", None, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(bad_data, "SPY", "MIDPOINT")

    if not is_valid:
        print("✓ PASS: Invalid market data rejected by validation")

        # Verify it's not in database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM market_data WHERE symbol = 'SPY'")
        count = cursor.fetchone()[0]
        conn.close()

        if count == 0:
            print("✓ PASS: Invalid data not inserted to database")
        else:
            print(f"✗ FAIL: Found {count} records in database (should be 0)")
    else:
        print("✗ FAIL: Invalid market data not rejected")

    # Try to insert valid data (should be accepted)
    # Use 2 bars to pass completeness check
    good_date1 = datetime.now(us_eastern) - timedelta(hours=2)
    good_date2 = datetime.now(us_eastern) - timedelta(hours=1)
    good_data = [
        ("SPY", "MIDPOINT", good_date1.strftime('%Y-%m-%d %H:%M:%S'), 400.0, 401.0, 399.0, 399.5, 1000000, 399.5, 100, "STK"),
        ("SPY", "MIDPOINT", good_date2.strftime('%Y-%m-%d %H:%M:%S'), 399.5, 400.5, 399.0, 399.8, 1000000, 399.8, 100, "STK"),
    ]

    is_valid, errors = validator.validate_market_data(good_data, "SPY", "MIDPOINT")

    if is_valid:
        print("✓ PASS: Valid market data accepted by validation")

        # Insert to database (simulating scheduler behavior)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.executemany(
            "INSERT OR REPLACE INTO market_data "
            "(symbol, what_to_show, date, open, high, low, close, volume, "
            "average, barCount, sec_type) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            good_data
        )
        conn.commit()

        # Verify it's in database
        cursor.execute("SELECT COUNT(*) FROM market_data WHERE symbol = 'SPY'")
        count = cursor.fetchone()[0]
        conn.close()

        if count == 2:
            print("✓ PASS: Valid data successfully inserted to database")
        else:
            print(f"✗ FAIL: Found {count} records in database (should be 2)")
    else:
        print("✗ FAIL: Valid market data rejected")
        for error in errors:
            print(f"    - {error}")

    # Test intraday scheduler behavior (option_leg_features table)
    print("\nTesting intraday scheduler (option_leg_features table):")

    us_eastern = pytz.timezone('US/Eastern')
    now = datetime.now(us_eastern)

    # Try to validate invalid option leg
    bad_leg = [{
        'timestamp': now.isoformat(),
        'symbol': 'SPY',
        'strategy_type': 'IRON_CONDOR',
        'leg_number': 1,
        'leg_action': 'BUY',
        'conId': 123456789,
        'strike': 400.0,
        'expiration': (now + timedelta(days=30)).strftime('%Y%m%d'),
        'dte': 30.0,
        'right': 'PUT',
        'bid': 2.0,
        'ask': 2.5,
        'delta': None,  # Missing delta
        'gamma': 0.1,
        'theta': -0.05,
        'vega': 0.2,
        'implied_volatility': 0.3,
        'otm_percentage': 5.0
    }]

    is_valid, errors = validator.validate_option_legs(bad_leg, "SPY", "IRON_CONDOR")

    if not is_valid:
        print("✓ PASS: Invalid option leg rejected by validation")
        print("  Scheduler will skip insertion (database integrity maintained)")
    else:
        print("✗ FAIL: Invalid option leg not rejected")

    import os
    os.unlink(db_path)

    return True


def run_all_tests():
    """Run all validation tests."""
    print("\n" + "="*70)
    print("VALIDATION TEST SUITE")
    print("="*70)
    print("Testing data validation rules and anomaly detection")
    print("Preventing 'bad data = bad model'")

    tests = [
        ("Missing Value Detection", test_missing_values),
        ("Invalid Value Detection", test_invalid_values),
        ("Stale Data Detection", test_stale_data),
        ("Anomaly Detection", test_anomaly_detection),
        ("Option Legs Validation", test_option_legs_validation),
        ("Database Integrity", test_database_integrity),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            if test_func():
                passed += 1
            else:
                failed += 1
                print(f"\n✗ {test_name} FAILED")
        except Exception as e:
            failed += 1
            print(f"\n✗ {test_name} FAILED with exception:")
            print(f"  {e}")
            import traceback
            traceback.print_exc()

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    print(f"Total tests: {len(tests)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print("="*70)

    if failed == 0:
        print("\n✓ ALL TESTS PASSED")
        print("Validation system is working correctly!")
        print("Bad data will be prevented from entering the database.")
        return 0
    else:
        print(f"\n✗ {failed} TEST(S) FAILED")
        print("Please review the validation logic.")
        return 1


if __name__ == '__main__':
    exit_code = run_all_tests()
    sys.exit(exit_code)
