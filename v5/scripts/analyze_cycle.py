#!/usr/bin/env python3
"""
V5 Caretaker Bot - Post-Cycle Analysis

Analyze caretaker performance after market close.
Generates KPIs and decision breakdown from snapshots and decisions.

Usage:
    # Analyze latest data
    python v5/scripts/analyze_cycle.py

    # Analyze specific date
    python v5/scripts/analyze_cycle.py 2024-01-15

    # Analyze date range
    python v5/scripts/analyze_cycle.py 2024-01-15 2024-01-20
"""

import sqlite3
import sys
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import pandas as pd

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

DB_PATH = PROJECT_ROOT / "db" / "sentiment_data.db"


# =============================================================================
# Analysis Functions
# =============================================================================

def analyze_snapshots(date_str: str = None) -> pd.DataFrame:
    """
    Analyze position snapshots for a given date.

    Args:
        date_str: Date string (YYYY-MM-DD), or None for latest

    Returns:
        DataFrame with snapshots
    """
    conn = sqlite3.connect(DB_PATH)

    if date_str:
        query = """
            SELECT * FROM position_snapshots
            WHERE snapshot_date = ?
            ORDER BY snapshot_timestamp
        """
        snapshots = pd.read_sql_query(query, conn, params=(date_str,))
    else:
        # Get latest date
        date_query = "SELECT MAX(snapshot_date) FROM position_snapshots"
        date_result = pd.read_sql_query(date_query, conn)
        if date_result.iloc[0]['MAX(snapshot_date)'] is None:
            print("No snapshots found in database")
            return pd.DataFrame()

        latest_date = date_result.iloc[0]['MAX(snapshot_date)']
        print(f"Analyzing latest date: {latest_date}")

        query = """
            SELECT * FROM position_snapshots
            WHERE snapshot_date = ?
            ORDER BY snapshot_timestamp
        """
        snapshots = pd.read_sql_query(query, conn, params=(latest_date,))

    conn.close()
    return snapshots


def analyze_decisions(date_str: str = None) -> pd.DataFrame:
    """
    Analyze decisions for a given date.

    Args:
        date_str: Date string (YYYY-MM-DD), or None for latest

    Returns:
        DataFrame with decisions
    """
    conn = sqlite3.connect(DB_PATH)

    if date_str:
        query = """
            SELECT * FROM position_decisions
            WHERE decision_date = ?
            ORDER BY decision_timestamp
        """
        decisions = pd.read_sql_query(query, conn, params=(date_str,))
    else:
        # Get latest date
        date_query = "SELECT MAX(decision_date) FROM position_decisions"
        date_result = pd.read_sql_query(date_query, conn)
        if date_result.iloc[0]['MAX(decision_date)'] is None:
            print("No decisions found in database")
            return pd.DataFrame()

        latest_date = date_result.iloc[0]['MAX(decision_date)']
        print(f"Analyzing decisions for: {latest_date}")

        query = """
            SELECT * FROM position_decisions
            WHERE decision_date = ?
            ORDER BY decision_timestamp
        """
        decisions = pd.read_sql_query(query, conn, params=(latest_date,))

    conn.close()
    return decisions


def print_snapshot_summary(snapshots: pd.DataFrame):
    """Print summary statistics for snapshots."""
    if len(snapshots) == 0:
        print("\nNo snapshots to analyze")
        return

    print(f"\n{'='*70}")
    print(f"SNAPSHOT SUMMARY")
    print(f"{'='*70}")
    print(f"Total snapshots: {len(snapshots)}")
    print(f"Positions monitored: {snapshots['strategy_execution_id'].nunique()}")
    print(f"Symbols: {', '.join(snapshots['symbol'].unique())}")

    # Decision breakdown
    print(f"\n--- Decision Breakdown ---")
    decisions = snapshots['decision'].value_counts()
    for decision, count in decisions.items():
        print(f"  {decision}: {count}")

    # Greeks summary
    print(f"\n--- Portfolio Greeks (avg) ---")
    print(f"Net Delta: {snapshots['net_delta'].mean():.3f}")
    print(f"Net Gamma: {snapshots['net_gamma'].mean():.3f}")
    print(f"Net Theta: ${snapshots['net_theta'].mean():.2f}/day")
    print(f"Net Vega: {snapshots['net_vega'].mean():.3f}")
    print(f"IV Avg: {snapshots['implied_volatility_avg'].mean():.2%}")

    # UPL summary
    print(f"\n--- UPL Summary ---")
    print(f"UPL Range: ${snapshots['upl'].min():.2f} to ${snapshots['upl'].max():.2f}")
    print(f"UPL Mean: ${snapshots['upl'].mean():.2f}")
    print(f"UPL Std: ${snapshots['upl'].std():.2f}")
    print(f"UPL % Mean: {snapshots['upl_percent'].mean():.1f}%")

    # DTE summary
    print(f"\n--- DTE Summary ---")
    print(f"DTE Range: {snapshots['dte_current'].min()} to {snapshots['dte_current'].max()} days")
    print(f"DTE Mean: {snapshots['dte_current'].mean():.1f} days")

    # Per-symbol breakdown
    print(f"\n--- Per-Symbol Breakdown ---")
    for symbol in snapshots['symbol'].unique():
        symbol_data = snapshots[snapshots['symbol'] == symbol]
        print(f"\n{symbol}:")
        print(f"  Snapshots: {len(symbol_data)}")
        print(f"  Positions: {symbol_data['strategy_execution_id'].nunique()}")
        print(f"  Avg UPL: ${symbol_data['upl'].mean():.2f}")
        print(f"  Avg Delta: {symbol_data['net_delta'].mean():.3f}")
        print(f"  Avg DTE: {symbol_data['dte_current'].mean():.1f} days")


def print_decision_summary(decisions: pd.DataFrame):
    """Print summary statistics for decisions."""
    if len(decisions) == 0:
        print("\nNo decisions to analyze")
        return

    print(f"\n{'='*70}")
    print(f"DECISION SUMMARY")
    print(f"{'='*70}")
    print(f"Total decisions: {len(decisions)}")

    # Decision type breakdown
    print(f"\n--- Decision Types ---")
    decision_counts = decisions['decision'].value_counts()
    for decision, count in decision_counts.items():
        print(f"  {decision}: {count}")

    # Triggered rules breakdown
    print(f"\n--- Triggered Rules ---")
    rule_counts = decisions['triggered_rule'].value_counts()
    for rule, count in rule_counts.items():
        print(f"  {rule}: {count}")

    # Success rate
    print(f"\n--- Execution Success ---")
    success_count = decisions['success'].sum()
    total_count = len(decisions)
    success_rate = (success_count / total_count * 100) if total_count > 0 else 0
    print(f"Success: {success_count}/{total_count} ({success_rate:.1f}%)")

    # Action breakdown
    print(f"\n--- Actions Taken ---")
    action_counts = decisions['action_taken'].value_counts()
    for action, count in action_counts.items():
        print(f"  {action}: {count}")

    # Per-symbol breakdown
    print(f"\n--- Per-Symbol Decisions ---")
    for symbol in decisions['symbol'].unique():
        symbol_data = decisions[decisions['symbol'] == symbol]
        print(f"\n{symbol}:")
        print(f"  Total decisions: {len(symbol_data)}")
        print(f"  CLOSE: {len(symbol_data[symbol_data['decision'] == 'CLOSE'])}")
        print(f"  ROLL: {len(symbol_data[symbol_data['decision'] == 'ROLL'])}")
        print(f"  HOLD: {len(symbol_data[symbol_data['decision'] == 'HOLD'])}")


def analyze_decision_rules(decisions: pd.DataFrame):
    """Analyze which rules triggered most frequently."""
    if len(decisions) == 0:
        return

    print(f"\n{'='*70}")
    print(f"DECISION RULES ANALYSIS")
    print(f"{'='*70}")

    # Filter out HOLD decisions
    active_decisions = decisions[decisions['decision'] != 'HOLD']

    if len(active_decisions) == 0:
        print("No active decisions (CLOSE/ROLL) to analyze")
        return

    # Rule breakdown
    print(f"\n--- Rules Triggered ---")
    rule_counts = active_decisions['triggered_reason'].value_counts() if 'triggered_reason' in active_decisions.columns else active_decisions['triggered_rule'].value_counts()
    for rule, count in rule_counts.items():
        pct = (count / len(active_decisions)) * 100
        print(f"  {rule}: {count} ({pct:.1f}%)")


def calculate_kpis(snapshots: pd.DataFrame, decisions: pd.DataFrame):
    """Calculate KPIs for the date."""
    print(f"\n{'='*70}")
    print(f"KEY PERFORMANCE INDICATORS")
    print(f"{'='*70}")

    if len(snapshots) == 0:
        print("No data for KPI calculation")
        return

    # Monitoring frequency
    if len(snapshots) > 1:
        timestamps = pd.to_datetime(snapshots['snapshot_timestamp'])
        time_diffs = timestamps.diff().dt.total_seconds()
        avg_interval = time_diffs.mean()
        print(f"\n--- Monitoring Frequency ---")
        print(f"Avg interval: {avg_interval:.0f} seconds")

    # Profitability
    profitable = len(snapshots[snapshots['upl'] > 0])
    total = len(snapshots)
    win_rate = (profitable / total * 100) if total > 0 else 0
    print(f"\n--- Profitability ---")
    print(f"Profitable snapshots: {profitable}/{total} ({win_rate:.1f}%)")

    # Decision rate
    if len(decisions) > 0:
        active_decisions = len(decisions[decisions['decision'] != 'HOLD'])
        decision_rate = (active_decisions / len(decisions) * 100)
        print(f"\n--- Decision Rate ---")
        print(f"Active decisions: {active_decisions}/{len(decisions)} ({decision_rate:.1f}%)")


# =============================================================================
# Main
# =============================================================================

def main():
    """Main entry point."""
    print("=" * 70)
    print("V5 Caretaker Bot - Post-Cycle Analysis")
    print("=" * 70)

    # Parse arguments
    if len(sys.argv) > 1:
        date_str = sys.argv[1]
        try:
            datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            print(f"Invalid date format: {date_str}. Use YYYY-MM-DD")
            sys.exit(1)
    else:
        date_str = None

    # Analyze snapshots
    snapshots = analyze_snapshots(date_str)
    if len(snapshots) > 0:
        print_snapshot_summary(snapshots)
    else:
        print("\nNo snapshots found")

    # Analyze decisions
    decisions = analyze_decisions(date_str)
    if len(decisions) > 0:
        print_decision_summary(decisions)
        analyze_decision_rules(decisions)
    else:
        print("\nNo decisions found")

    # Calculate KPIs
    calculate_kpis(snapshots, decisions)

    print(f"\n{'='*70}")
    print("Analysis complete")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
