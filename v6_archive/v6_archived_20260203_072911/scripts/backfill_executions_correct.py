#!/usr/bin/env python3
"""
CORRECTED Backfill for Jan 30 Executions

Uses ACTUAL strikes from IB Gateway, not made-up numbers!

Usage:
    python scripts/backfill_executions_correct.py
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

import polars as pl
from deltalake import write_deltalake
from loguru import logger

PROJECT_ROOT = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def backfill_jan_30_correct():
    """
    Add Jan 30 executions with ACTUAL strikes from IB Gateway.

    Real data from IB Gateway positions:
    - SPY: PUT 635/645, CALL 745/755
    - QQQ: PUT 575/585, CALL 670/680
    - IWM: PUT 235/245, CALL 282/290
    """

    logger.info("=" * 70)
    logger.info("CORRECTED BACKFILL: Jan 30, 2026 (ACTUAL IB DATA)")
    logger.info("=" * 70)

    OPEN_SENTINEL = datetime(2000, 1, 1, 0, 0, 0)

    executions = [
        {
            'execution_id': 'IC_SPY_20260130_100500',
            'strategy_id': 1,
            'symbol': 'SPY',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 500.0,
                'underlying_price': 695.0,  # Approx midpoint
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'BUY', 'strike': 635.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'SELL', 'strike': 645.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'SELL', 'strike': 745.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'BUY', 'strike': 755.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
            ]),
        },
        {
            'execution_id': 'IC_QQQ_20260130_100500',
            'strategy_id': 1,
            'symbol': 'QQQ',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 350.0,
                'underlying_price': 625.0,  # Approx midpoint
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'BUY', 'strike': 575.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'SELL', 'strike': 585.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'SELL', 'strike': 670.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'BUY', 'strike': 680.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
            ]),
        },
        {
            'execution_id': 'IC_IWM_20260130_100500',
            'strategy_id': 1,
            'symbol': 'IWM',
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': json.dumps({
                'net_credit': 150.0,
                'underlying_price': 263.0,  # Matches daily range!
            }),
            'entry_time': datetime(2026, 1, 30, 10, 5, 0),
            'fill_time': datetime(2026, 1, 30, 10, 5, 0),
            'close_time': OPEN_SENTINEL,
            'legs_json': json.dumps([
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'BUY', 'strike': 235.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'PUT', 'action': 'SELL', 'strike': 245.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'SELL', 'strike': 282.0, 'expiration': '2026-03-20', 'quantity': -2, 'status': 'filled'},
                {'leg_id': str(uuid.uuid4()), 'right': 'CALL', 'action': 'BUY', 'strike': 290.0, 'expiration': '2026-03-20', 'quantity': 2, 'status': 'filled'},
            ]),
        },
    ]

    df = pl.DataFrame(executions)

    logger.info(f"\n📊 Writing {len(executions)} CORRECTED executions...")
    logger.info(f"\n{df.select(['execution_id', 'symbol', 'entry_time'])}")

    # Append to the corrected table (without wrong backfills)
    write_deltalake('data/lake/strategy_executions_corrected', df, mode='append')

    logger.info("\n✅ CORRECTED backfill complete!")

    # Verify
    df_all = pl.read_delta('data/lake/strategy_executions_corrected')
    logger.info(f"\n📊 Total executions: {len(df_all)}")

    logger.info(f"\n📋 All Executions:")
    for row in df_all.sort('entry_time').iter_rows(named=True):
        logger.info(f"   {row['entry_time'].date()} - {row['symbol']} - {row['execution_id']}")

    return True


if __name__ == "__main__":
    try:
        success = backfill_jan_30_correct()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)
