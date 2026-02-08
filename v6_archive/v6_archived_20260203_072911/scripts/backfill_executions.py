#!/usr/bin/env python3
"""
Backfill Strategy Executions to Delta Lake

This script manually adds executions that were placed before
logging was fixed in run_strategist.py

Usage:
    python scripts/backfill_executions.py
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

import polars as pl
from deltalake import write_deltalake
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def backfill_jan_30_executions():
    """
    Add Jan 30 executions to Delta Lake.

    These were executed at ~10:05 AM on Jan 30, 2026
    but weren't logged due to the missing _save_execution_to_deltalake() method.
    """

    logger.info("=" * 70)
    logger.info("BACKFILL: Jan 30, 2026 Executions")
    logger.info("=" * 70)

    # Sentinel value for open positions (matches existing data)
    OPEN_SENTINEL = datetime(2000, 1, 1, 0, 0, 0)

    # Execution data from Jan 30
    executions = [
        {
            'execution_id': 'bf_SPY_20260130_100500',
            'strategy_id': 1,
            'symbol': 'SPY',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 150.0,
                'underlying_price': 500.0,
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'SELL',
                    'strike': 475.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'BUY',
                    'strike': 485.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'SELL',
                    'strike': 505.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'BUY',
                    'strike': 515.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
            ]),
        },
        {
            'execution_id': 'bf_QQQ_20260130_100500',
            'strategy_id': 1,
            'symbol': 'QQQ',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 145.0,
                'underlying_price': 540.0,
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'SELL',
                    'strike': 515.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'BUY',
                    'strike': 525.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'SELL',
                    'strike': 565.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'BUY',
                    'strike': 575.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
            ]),
        },
        {
            'execution_id': 'bf_IWM_20260130_100500',
            'strategy_id': 1,
            'symbol': 'IWM',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 75.0,
                'underlying_price': 225.0,
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'SELL',
                    'strike': 215.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'PUT',
                    'action': 'BUY',
                    'strike': 225.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'SELL',
                    'strike': 252.0,
                    'expiration': '2026-03-20',
                    'quantity': -1,
                    'status': 'filled',
                },
                {
                    'leg_id': str(uuid.uuid4()),
                    'right': 'CALL',
                    'action': 'BUY',
                    'strike': 260.0,
                    'expiration': '2026-03-20',
                    'quantity': 1,
                    'status': 'filled',
                },
            ]),
        },
    ]

    # Write to Delta Lake
    df = pl.DataFrame(executions)

    logger.info(f"\n📊 Writing {len(executions)} executions to Delta Lake...")
    logger.info(f"\n{df.select(['execution_id', 'symbol', 'strategy_type', 'status', 'entry_time'])}")

    write_deltalake('data/lake/strategy_executions', df, mode='append')

    logger.info("\n✅ Backfill complete!")

    # Verify
    logger.info("\n📊 Verifying backfill...")
    df_all = pl.read_delta('data/lake/strategy_executions')
    logger.info(f"Total executions: {len(df_all)}")

    # Group by date
    logger.info(f"\n📅 Execution dates:")
    df_dates = df_all.select(
        pl.col('entry_time').cast(pl.Date).alias('date')
    )
    for row in df_dates.unique().sort('date').iter_rows(named=True):
        count = df_all.filter(
            pl.col('entry_time').cast(pl.Date) == row['date']
        ).shape[0]
        logger.info(f"   {row['date']}: {count} executions")

    return True


if __name__ == "__main__":
    try:
        success = backfill_jan_30_executions()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)
