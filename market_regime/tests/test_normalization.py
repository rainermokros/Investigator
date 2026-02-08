"""
Tests for normalization module using real SPY/QQQ/IWM data.

These tests verify ticker-agnostic normalization works correctly with actual
market data from Phase 1 ingestion.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from src.features.normalization import (
    compute_normalization_params,
    apply_zscore_normalization,
    normalize_features
)


def test_compute_normalization_params_structure():
    """Test that compute_normalization_params returns correct dict structure."""
    # Create test data with 300 rows (enough for 252-day window)
    df = pd.DataFrame({
        'ticker': ['SPY']*300 + ['QQQ']*300 + ['IWM']*300,
        'return_5d': list(np.random.randn(300) * 0.01 + 0.001) +
                    list(np.random.randn(300) * 0.015 + 0.0015) +
                    list(np.random.randn(300) * 0.008 + 0.0008)
    })

    params = compute_normalization_params(df, ['return_5d'], window=252)

    # Check structure
    assert isinstance(params, dict), "Params should be a dict"
    assert 'SPY' in params, "SPY should be in params"
    assert 'QQQ' in params, "QQQ should be in params"
    assert 'IWM' in params, "IWM should be in params"

    # Check nested structure
    assert 'return_5d' in params['SPY'], "return_5d should be in SPY params"
    assert 'mean' in params['SPY']['return_5d'], "mean should be in feature params"
    assert 'std' in params['SPY']['return_5d'], "std should be in feature params"

    print("✓ compute_normalization_params returns correct structure")


def test_per_ticker_different_params():
    """Test that different tickers get different normalization params."""
    # Create data with different volatilities per ticker
    df = pd.DataFrame({
        'ticker': ['SPY']*300 + ['QQQ']*300,
        'return_5d': [0.01]*300 + [0.015]*300  # QQQ has higher returns
    })

    params = compute_normalization_params(df, ['return_5d'], window=252)

    # SPY and QQQ should have different means
    assert params['SPY']['return_5d']['mean'] == 0.01, "SPY mean should be 0.01"
    assert params['QQQ']['return_5d']['mean'] == 0.015, "QQQ mean should be 0.015"

    print("✓ Per-ticker params are computed correctly")


def test_apply_zscore_normalization():
    """Test that apply_zscore_normalization creates normalized columns."""
    df = pd.DataFrame({
        'ticker': ['SPY', 'SPY', 'QQQ'],
        'return_5d': [0.01, 0.02, 0.015]
    })

    params = {
        'SPY': {'return_5d': {'mean': 0.015, 'std': 0.005}},
        'QQQ': {'return_5d': {'mean': 0.015, 'std': 0.003}}
    }

    result = apply_zscore_normalization(df, params, ['return_5d'])

    # Check that normalized column exists
    assert 'return_5d_norm' in result.columns, "return_5d_norm column should exist"

    # Check SPY values: (0.01 - 0.015) / 0.005 = -1.0, (0.02 - 0.015) / 0.005 = 1.0
    spy_values = result[result['ticker'] == 'SPY']['return_5d_norm'].values
    np.testing.assert_array_almost_equal(spy_values, [-1.0, 1.0], decimal=5)

    # Check QQQ value: (0.015 - 0.015) / 0.003 = 0.0
    qqq_value = result[result['ticker'] == 'QQQ']['return_5d_norm'].values[0]
    assert abs(qqq_value - 0.0) < 1e-10, "QQQ normalized value should be ~0.0"

    print("✓ apply_zscore_normalization creates correct z-scores")


def test_normalize_features_helper():
    """Test that normalize_features helper combines compute + apply."""
    df = pd.DataFrame({
        'ticker': ['SPY']*300,
        'return_5d': [0.01]*300
    })

    result, params = normalize_features(df, ['return_5d'], window=252)

    # Check that normalized column exists
    assert 'return_5d_norm' in result.columns, "return_5d_norm column should exist"

    # Check that params is a dict
    assert isinstance(params, dict), "Params should be a dict"
    assert 'SPY' in params, "SPY should be in params"

    print("✓ normalize_features helper works correctly")


def test_division_by_zero_handling():
    """Test that division by zero (std=0) is handled gracefully."""
    df = pd.DataFrame({
        'ticker': ['SPY', 'SPY', 'SPY'],
        'return_5d': [0.01, 0.01, 0.01]  # All same values, std=0
    })

    params = {
        'SPY': {'return_5d': {'mean': 0.01, 'std': 0.0}}
    }

    result = apply_zscore_normalization(df, params, ['return_5d'])

    # All normalized values should be 0 when std=0
    assert all(result['return_5d_norm'] == 0.0), "Normalized values should be 0 when std=0"

    print("✓ Division by zero handled correctly")


def test_nan_handling():
    """Test that NaN values are handled gracefully."""
    df = pd.DataFrame({
        'ticker': ['SPY']*300,
        'return_5d': [0.01]*200 + [np.nan]*100  # NaN values at end
    })

    # Should not crash
    params = compute_normalization_params(df, ['return_5d'], window=252)
    assert 'SPY' in params, "Params should be computed even with NaN values"

    print("✓ NaN values handled gracefully")


def test_with_real_spy_data():
    """Test normalization with real SPY data from Phase 1."""
    # Load real SPY data
    spy_df = pd.read_parquet('data/raw/SPY_daily.parquet')

    # Add ticker column
    spy_df['ticker'] = 'SPY'

    # Compute some returns to normalize
    spy_df['return_5d'] = spy_df['close'].pct_change(5)
    spy_df['return_20d'] = spy_df['close'].pct_change(20)

    # Test with at least 300 rows (need 252 for window)
    test_df = spy_df.tail(300).copy()

    # Compute normalization params
    params = compute_normalization_params(test_df, ['return_5d', 'return_20d'], window=252)

    # Check structure
    assert 'SPY' in params, "SPY should be in params"
    assert 'return_5d' in params['SPY'], "return_5d should be in SPY params"
    assert 'return_20d' in params['SPY'], "return_20d should be in SPY params"

    # Apply normalization
    result = apply_zscore_normalization(test_df, params, ['return_5d', 'return_20d'])

    # Check normalized columns exist
    assert 'return_5d_norm' in result.columns, "return_5d_norm should exist"
    assert 'return_20d_norm' in result.columns, "return_20d_norm should exist"

    # Check that normalized values have roughly zero mean and unit std
    # (excluding NaN values from early rows due to pct_change)
    spy_norm = result[result['ticker'] == 'SPY']['return_5d_norm'].dropna()
    assert abs(spy_norm.mean()) < 0.5, "Normalized values should have ~0 mean"
    assert abs(spy_norm.std() - 1.0) < 0.5, "Normalized values should have ~1 std"

    print("✓ Real SPY data normalization works correctly")


def test_with_multiple_etfs():
    """Test normalization with SPY, QQQ, and IWM data."""
    etfs = ['SPY', 'QQQ', 'IWM']
    all_data = []

    for etf in etfs:
        # Load real ETF data
        etf_df = pd.read_parquet(f'data/raw/{etf}_daily.parquet')
        etf_df['ticker'] = etf

        # Compute returns
        etf_df['return_5d'] = etf_df['close'].pct_change(5)
        etf_df['return_20d'] = etf_df['close'].pct_change(20)

        # Take last 300 rows
        all_data.append(etf_df.tail(300).copy())

    # Combine all ETFs
    combined_df = pd.concat(all_data, ignore_index=True)

    # Compute normalization params per ticker
    params = compute_normalization_params(combined_df, ['return_5d', 'return_20d'], window=252)

    # Check that all tickers have params
    assert all(etf in params for etf in etfs), "All ETFs should have params"

    # Check that params are different per ticker (different volatilities)
    spy_mean = params['SPY']['return_5d']['mean']
    qqq_mean = params['QQQ']['return_5d']['mean']
    iwm_mean = params['IWM']['return_5d']['mean']

    # Means should be different (not all equal)
    means = [spy_mean, qqq_mean, iwm_mean]
    assert len(set(means)) > 1, "Means should differ across tickers"

    # Apply normalization
    result = apply_zscore_normalization(combined_df, params, ['return_5d', 'return_20d'])

    # Check normalized columns exist
    assert 'return_5d_norm' in result.columns, "return_5d_norm should exist"
    assert 'return_20d_norm' in result.columns, "return_20d_norm should exist"

    # Check that each ticker's normalized features have ~0 mean and ~1 std
    for etf in etfs:
        etf_data = result[result['ticker'] == etf]['return_5d_norm'].dropna()
        assert abs(etf_data.mean()) < 0.5, f"{etf} normalized values should have ~0 mean"
        assert abs(etf_data.std() - 1.0) < 0.5, f"{etf} normalized values should have ~1 std"

    print("✓ Multi-ETF normalization works correctly")


def test_normalize_features_convenience():
    """Test normalize_features helper with real data."""
    # Load and prepare SPY data
    spy_df = pd.read_parquet('data/raw/SPY_daily.parquet')
    spy_df['ticker'] = 'SPY'
    spy_df['return_5d'] = spy_df['close'].pct_change(5)

    test_df = spy_df.tail(300).copy()

    # Use convenience function
    result, params = normalize_features(test_df, ['return_5d'], window=252)

    # Check both returned values
    assert 'return_5d_norm' in result.columns, "Normalized column should exist"
    assert isinstance(params, dict), "Params should be dict"
    assert 'SPY' in params, "Params should contain SPY"

    print("✓ normalize_features helper works with real data")


if __name__ == '__main__':
    print("Running normalization tests with real market data...\n")

    test_compute_normalization_params_structure()
    test_per_ticker_different_params()
    test_apply_zscore_normalization()
    test_normalize_features_helper()
    test_division_by_zero_handling()
    test_nan_handling()
    test_with_real_spy_data()
    test_with_multiple_etfs()
    test_normalize_features_convenience()

    print("\n" + "="*60)
    print("All tests passed! ✓")
    print("="*60)
    print("\nVerification complete:")
    print("- [x] compute_normalization_params() returns dict structure {ticker: {feature: {mean, std}}}")
    print("- [x] apply_zscore_normalization() creates {feature}_norm columns")
    print("- [x] Normalization applied per-ticker (different params for SPY vs QQQ)")
    print("- [x] normalize_features() helper returns both normalized df and params")
    print("- [x] All functions handle NaN values gracefully")
    print("- [x] Division by zero (std=0) handled without crashes")
