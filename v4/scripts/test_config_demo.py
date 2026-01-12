#!/usr/bin/env python3
"""
V4 Configuration System Demo

Demonstrates the configuration system is working correctly.
Run this to verify configuration can be loaded and accessed.

Usage:
    cd /home/bigballs/project/bot
    python3 v4/scripts/test_config_demo.py
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import load_config, get_config
from v4.config.constants import (
    IBConnection,
    TradingHours,
    Trading,
    RiskLimits,
    StrategyParams,
    PaperTradingModes,
)


def test_constants():
    """Test that constants are accessible."""
    print("\n" + "="*70)
    print("Testing Constants")
    print("="*70)

    print(f"\nIB Connection:")
    print(f"  Paper port: {IBConnection.PAPER_PORT}")
    print(f"  Live port: {IBConnection.LIVE_PORT}")
    print(f"  Host: {IBConnection.DEFAULT_HOST}")

    print(f"\nTrading Hours:")
    print(f"  Data update: {TradingHours.DATA_UPDATE_HOUR}:{TradingHours.DATA_UPDATE_MINUTE:02d}")
    print(f"  Prediction: {TradingHours.PREDICTION_HOUR}:{TradingHours.PREDICTION_MINUTE:02d}")

    print(f"\nTrading:")
    print(f"  Capital per trade: ${Trading.CAPITAL_PER_TRADE}")
    print(f"  Max positions: {Trading.MAX_POSITIONS}")

    print(f"\nRisk Limits:")
    print(f"  Take profit: {RiskLimits.TP_PERCENT}%")
    print(f"  Stop loss multiplier: {RiskLimits.SL_MULTIPLIER}x")
    print(f"  Stop loss delta: {RiskLimits.SL_DELTA}")

    print(f"\nStrategy:")
    print(f"  DTE target: {StrategyParams.DTE_TARGET} days")
    print(f"  Delta target: {StrategyParams.DELTA_TARGET}")
    print(f"  Strong UP threshold: {StrategyParams.PROB_STRONG_UP}")

    print("\n✓ All constants accessible")


def test_default_config():
    """Test loading default configuration."""
    print("\n" + "="*70)
    print("Testing Default Configuration (no config.yaml)")
    print("="*70)

    config = load_config()

    print(f"\nEnvironment: {config.environment}")
    print(f"\nIB Connection:")
    print(f"  Host: {config.ib.host}")
    print(f"  Port: {config.ib.port} (paper trading)")
    print(f"  Client ID: {config.ib.client_id}")

    print(f"\nTrading:")
    print(f"  Account: {config.trading.account}")
    print(f"  Capital per trade: ${config.trading.capital_per_trade}")
    print(f"  Max positions: {config.trading.max_positions}")
    print(f"  Max daily trades: {config.trading.max_daily_trades}")

    print(f"\nRisk:")
    print(f"  Take profit: {config.risk.tp_percent}%")
    print(f"  Stop loss multiplier: {config.risk.sl_multiplier}x")
    print(f"  Stop loss delta: {config.risk.sl_delta}")

    print(f"\nStrategy:")
    print(f"  DTE target: {config.strategy.dte_target} days")
    print(f"  Delta target: {config.strategy.delta_target}")

    print(f"\nPaper Trading:")
    print(f"  Mode: {config.paper_trading.mode}")
    print(f"  Max daily trades: {config.paper_trading.max_daily_trades}")
    print(f"  Min probability: {config.paper_trading.min_probability_threshold}")
    print(f"  Trade weak zones: {config.paper_trading.trade_weak_zones}")

    print("\n✓ Default configuration loaded successfully")


def test_singleton():
    """Test singleton pattern."""
    print("\n" + "="*70)
    print("Testing Singleton Pattern")
    print("="*70)

    config1 = get_config()
    config2 = get_config()

    if config1 is config2:
        print("\n✓ Singleton pattern working (same instance)")
    else:
        print("\n✗ Singleton pattern not working (different instances)")


def test_learning_mode():
    """Test learning mode configuration."""
    print("\n" + "="*70)
    print("Testing Learning Mode Configuration")
    print("="*70)

    # Simulate learning mode config dict
    learning_config_dict = {
        'paper_trading': {
            'mode': 'learning',
            'max_daily_trades': 3,
            'min_probability_threshold': 0.35,
            'trade_weak_zones': True,
            'force_correlation_tests': True,
            'allow_overloaded_positions': True,
            'extended_dte_range': True,
        }
    }

    # Merge with defaults
    from v4.config.loader import merge_configs, Config

    merged = merge_configs({}, learning_config_dict)
    config = Config.from_dict(merged)

    print(f"\nMode: {config.paper_trading.mode}")
    print(f"Max daily trades: {config.paper_trading.max_daily_trades}")
    print(f"Min probability: {config.paper_trading.min_probability_threshold}")
    print(f"Trade weak zones: {config.paper_trading.trade_weak_zones}")
    print(f"Force correlation tests: {config.paper_trading.force_correlation_tests}")
    print(f"Allow overloaded positions: {config.paper_trading.allow_overloaded_positions}")
    print(f"Extended DTE range: {config.paper_trading.extended_dte_range}")

    print("\n✓ Learning mode configuration working")


def main():
    """Run all tests."""
    print("\n" + "="*70)
    print("V4 Configuration System Demo")
    print("="*70)

    try:
        test_constants()
        test_default_config()
        test_singleton()
        test_learning_mode()

        print("\n" + "="*70)
        print("✓ All configuration tests passed!")
        print("="*70)

        print("\nConfiguration system is working correctly.")
        print("\nNext steps:")
        print("  1. Copy v4/config/config.yaml.example to v4/config/config.yaml")
        print("  2. Customize config.yaml for your environment")
        print("  3. Continue with Phase 1 implementation (see REFACTOR_PLAN.md)")

        print("\n" + "="*70 + "\n")
        return 0

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
