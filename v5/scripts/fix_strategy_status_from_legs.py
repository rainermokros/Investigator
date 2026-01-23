#!/usr/bin/env python3
"""
Fix Strategy Status from Legs - Reconcile strategy_executions.status with option_legs.status

This script fixes data inconsistencies where strategy_executions shows CLOSED but
option_legs shows OPEN (meaning the position is still actually open in IB).

Usage:
    python v5/scripts/fix_strategy_status_from_legs.py --dry-run  # Preview changes
    python v5/scripts/fix_strategy_status_from_legs.py --apply     # Apply fixes
"""

import sys
from pathlib import Path
import argparse

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import polars as pl
import deltalake as dl
from datetime import datetime

from v5.config.constants import DELTA_TABLES


def find_status_mismatches() -> pl.DataFrame:
    """
    Find strategies where execution.status != legs.status (for OPEN legs).

    Returns:
        DataFrame with mismatched strategies
    """
    executions_path = DELTA_TABLES["strategy_executions"]
    legs_path = DELTA_TABLES["option_legs"]

    if not (executions_path / "_delta_log").exists() or not (legs_path / "_delta_log").exists():
        print("❌ Required tables don't exist")
        return pl.DataFrame()

    # Load data
    dt_exec = dl.DeltaTable(str(executions_path))
    executions_df = pl.from_pandas(dt_exec.to_pandas())

    dt_legs = dl.DeltaTable(str(legs_path))
    legs_df = pl.from_pandas(dt_legs.to_pandas())

    # Find strategies with OPEN legs
    strategies_with_open_legs = legs_df.filter(
        pl.col("status") == "OPEN"
    )["strategy_execution_id"].unique().to_list()

    if not strategies_with_open_legs:
        print("✓ No OPEN legs found")
        return pl.DataFrame()

    # Find executions marked CLOSED but have OPEN legs (the mismatch!)
    mismatches = executions_df.filter(
        (pl.col("id").is_in(strategies_with_open_legs)) &
        (pl.col("status") == "CLOSED")
    )

    return mismatches


def show_mismatches(mismatches: pl.DataFrame) -> None:
    """Display mismatched strategies."""
    if mismatches.is_empty():
        print("\n✅ No status mismatches found!")
        return

    print(f"\n⚠️  Found {len(mismatches)} strategies with status mismatches:")
    print("=" * 80)

    for strategy in mismatches.iter_rows(named=True):
        print(f"\n📋 Strategy {strategy['id']}:")
        print(f"   Symbol: {strategy['symbol']}")
        print(f"   Type: {strategy['strategy_type']}")
        print(f"   Execution Date: {strategy['execution_date']}")
        print(f"   Current Status: ❌ {strategy['status']} (WRONG!)")
        print(f"   Should Be: 🟢 OPEN (legs are still open)")
        print(f"   Total Premium: ${strategy['total_premium']:,.2f}")


def fix_strategy_status(strategy_id: int) -> bool:
    """
    Update a single strategy's status to OPEN in Delta Lake.

    Args:
        strategy_id: Strategy execution ID to fix

    Returns:
        True if successful, False otherwise
    """
    executions_path = DELTA_TABLES["strategy_executions"]

    try:
        dt = dl.DeltaTable(str(executions_path))

        # Load current data
        df = pl.from_pandas(dt.to_pandas())

        # Update status for the specific strategy
        updated_df = df.with_columns(
            pl.when(pl.col("id") == strategy_id)
            .then(pl.lit("OPEN"))
            .otherwise(pl.col("status"))
            .alias("status")
        )

        # Write back to Delta Lake
        (
            dt.delete()
        )

        # Convert to pandas and write using DeltaTable API
        dt = dl.write_deltalake(
            str(executions_path),
            updated_df.to_pandas(),
            mode="overwrite"
        )

        print(f"   ✅ Updated strategy {strategy_id} to OPEN")
        return True

    except Exception as e:
        print(f"   ❌ Failed to update strategy {strategy_id}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Fix strategy_executions status to match option_legs status"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying them"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply fixes to update strategy status"
    )

    args = parser.parse_args()

    if not args.dry_run and not args.apply:
        parser.print_help()
        print("\n⚠️  Please specify either --dry-run or --apply")
        sys.exit(1)

    if args.dry_run and args.apply:
        print("❌ Cannot specify both --dry-run and --apply")
        sys.exit(1)

    print("=" * 80)
    print("🔧 Strategy Status Reconciliation Tool")
    print("=" * 80)
    print(f"Mode: {'DRY RUN (no changes)' if args.dry_run else 'APPLY CHANGES'}")
    print(f"Timestamp: {datetime.now()}")
    print("=" * 80)

    # Find mismatches
    mismatches = find_status_mismatches()

    if mismatches.is_empty():
        print("\n✅ All strategy statuses are consistent!")
        sys.exit(0)

    # Show what we found
    show_mismatches(mismatches)

    # Confirm before applying
    if args.apply:
        print("\n" + "=" * 80)
        response = input(f"Update {len(mismatches)} strategies to OPEN? (yes/no): ")

        if response.lower() != "yes":
            print("❌ Cancelled")
            sys.exit(0)

        print("\n🔧 Applying fixes...")
        print("-" * 80)

        # Fix each strategy
        success_count = 0
        for strategy in mismatches.iter_rows(named=True):
            if fix_strategy_status(strategy["id"]):
                success_count += 1

        print("-" * 80)
        print(f"\n✅ Successfully updated {success_count}/{len(mismatches)} strategies")

        if success_count < len(mismatches):
            print(f"⚠️  {len(mismatches) - success_count} strategies failed to update")

    else:
        print("\n" + "=" * 80)
        print("🔍 Dry run complete. To apply changes, run:")
        print(f"   python {__file__} --apply")


if __name__ == "__main__":
    main()
