#!/usr/bin/env python3
"""
V3 Paper Trading Mode Switcher

Utility to switch between Learning Mode and Validation Mode.

Learning Mode: Aggressive trading to generate "bad experience" and test edge cases
Validation Mode: Strict strategy rules to validate profitability

Usage:
    # Switch to learning mode
    python3 v3/mode_switcher.py --mode learning

    # Switch to validation mode
    python3 v3/mode_switcher.py --mode validation

    # Check current mode
    python3 v3/mode_switcher.py --status
"""

import argparse
import yaml
import sys
from pathlib import Path


def load_config(config_path: str = None) -> dict:
    """Load configuration from YAML file."""
    if config_path is None:
        # Try multiple possible paths
        possible_paths = [
            'config/config.yaml',
            'v3/config/config.yaml',
            '../config/config.yaml',
        ]
        for path in possible_paths:
            if Path(path).exists():
                config_path = path
                break

    if config_path is None:
        config_path = 'config/config.yaml'

    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"✗ Error loading config from {config_path}: {e}")
        sys.exit(1)


def save_config(config: dict, config_path: str = None):
    """Save configuration to YAML file."""
    if config_path is None:
        # Try multiple possible paths
        possible_paths = [
            'config/config.yaml',
            'v3/config/config.yaml',
            '../config/config.yaml',
        ]
        for path in possible_paths:
            if Path(path).exists():
                config_path = path
                break

    if config_path is None:
        config_path = 'config/config.yaml'

    try:
        with open(config_path, 'w') as f:
            yaml.safe_dump(config, f, default_flow_style=False, sort_keys=False)
        print(f"✓ Configuration saved to {config_path}")
    except Exception as e:
        print(f"✗ Error saving config: {e}")
        sys.exit(1)


def switch_mode(mode: str, config_path: str = None):
    """
    Switch paper trading mode.

    Args:
        mode: 'learning' or 'validation'
        config_path: Path to config file (auto-detected if None)
    """
    mode = mode.lower()
    if mode not in ['learning', 'validation']:
        print(f"✗ Invalid mode: {mode}")
        print("  Valid modes: learning, validation")
        sys.exit(1)

    # Find config path if not provided
    if config_path is None:
        possible_paths = [
            'config/config.yaml',
            'v3/config/config.yaml',
            '../config/config.yaml',
        ]
        for path in possible_paths:
            if Path(path).exists():
                config_path = path
                break
        if config_path is None:
            config_path = 'config/config.yaml'

    # Load current config
    config = load_config(config_path)
    current_mode = config.get('paper_trading', {}).get('mode', 'validation')

    if current_mode == mode:
        print(f"ℹ️  Already in {mode} mode")
        show_mode_status(mode)
        return

    # Update mode
    if 'paper_trading' not in config:
        config['paper_trading'] = {}
    config['paper_trading']['mode'] = mode

    # Save config
    save_config(config, config_path)

    print(f"\n{'='*70}")
    print(f"✓ Switched to {mode.upper()} MODE")
    print(f"{'='*70}")

    show_mode_status(mode)
    print_mode_summary(mode)


def show_mode_status(mode: str = None):
    """Show current mode status."""
    config = load_config()
    current_mode = mode or config.get('paper_trading', {}).get('mode', 'validation')

    mode_colors = {
        'learning': '🔴',  # Red = aggressive/risky
        'validation': '🟢'  # Green = safe/conservative
    }

    print(f"\nCurrent Mode: {mode_colors.get(current_mode, '⚪')} {current_mode.upper()}")
    print(f"Config File: v3/config/config.yaml")


def show_mode_summary(mode: str):
    """Show summary of mode settings."""
    summaries = {
        'learning': """
🎯 LEARNING MODE - Aggressive Testing

Goal: Generate 50-100 trades quickly to test edge cases

Key Changes:
  ✓ Min probability: 35% (trade on weak signals)
  ✓ Max trades per day: 3 (more trading opportunities)
  ✓ Trade WEAK zones: YES (test low-confidence trades)
  ✓ Correlation checks: IGNORED (test concentrated risk)
  ✓ Max positions: Override allowed (test overloading)
  ✓ DTE range: Extended to 35-60 days

Expected Outcomes:
  • More trades = faster learning
  • Lower win rate = expected in learning mode
  • Test error handling and recovery
  • Discover edge cases and failure modes

Duration: 30-60 days or until 50 trades completed
Then switch to validation mode.
        """,

        'validation': """
🎯 VALIDATION MODE - Strict Strategy Rules

Goal: Prove the strategy is actually profitable

Key Changes:
  ✓ Min probability: 70% (only strong signals)
  ✓ Max trades per day: 1 (conservative)
  ✓ Trade WEAK zones: NO (skip weak signals)
  ✓ Correlation checks: Enforced (manage risk)
  ✓ Max positions: Strict limit of 3
  ✓ DTE range: Strict 40-50 days

Expected Outcomes:
  • Higher win rate than learning mode
  • Fewer trades, higher quality
  • Prove strategy profitability
  • Validate before going live

Success Criteria:
  • Win rate ≥ 65%
  • Sharpe ratio ≥ 1.5
  • Max drawdown ≤ 20%
  • At least 50 trades
  • Duration ≥ 90 days
        """
    }

    print(summaries.get(mode, ''))


def show_comparison():
    """Show side-by-side comparison of modes."""
    config = load_config()
    current_mode = config.get('paper_trading', {}).get('mode', 'validation')

    print(f"\n{'='*70}")
    print("LEARNING MODE vs VALIDATION MODE - Side by Side")
    print(f"{'='*70}\n")

    print(f"{'Setting':<30} {'Learning':<20} {'Validation':<20}")
    print("-" * 70)

    comparisons = [
        ("Min Probability", "35%", "70%"),
        ("Max Daily Trades", "3", "1"),
        ("Trade WEAK Zones", "YES", "NO"),
        ("Correlation Checks", "Ignored", "Enforced"),
        ("Max Positions Limit", "Can override", "Strict"),
        ("DTE Range", "35-60 days", "40-50 days"),
        ("Purpose", "Test edge cases", "Prove profitability"),
        ("Expected Win Rate", "Lower (~50-60%)", "Higher (≥65%)"),
        ("Trade Frequency", "High (3/day)", "Low (1/day)"),
        ("Current Mode", "✓" if current_mode == "learning" else "", "✓" if current_mode == "validation" else ""),
    ]

    for setting, learning, validation in comparisons:
        print(f"{setting:<30} {learning:<20} {validation:<20}")

    print(f"\nCurrent: {current_mode.upper()}")
    print()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='V3 Paper Trading Mode Switcher',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 v3/mode_switcher.py --mode learning
  python3 v3/mode_switcher.py --mode validation
  python3 v3/mode_switcher.py --status
  python3 v3/mode_switcher.py --compare
        """
    )

    parser.add_argument(
        '--mode',
        type=str,
        choices=['learning', 'validation'],
        help='Switch to specified mode'
    )
    parser.add_argument(
        '--status',
        action='store_true',
        help='Show current mode status'
    )
    parser.add_argument(
        '--compare',
        action='store_true',
        help='Show side-by-side comparison of modes'
    )

    args = parser.parse_args()

    # Show comparison if requested
    if args.compare:
        show_comparison()
        show_mode_status()
        return

    # Show status if requested or no args
    if args.status or not args.mode:
        show_mode_status()
        if not args.mode:
            # Show comparison when no args provided
            show_comparison()
        return

    # Switch mode
    switch_mode(args.mode)


if __name__ == '__main__':
    main()
