#!/usr/bin/env python3
"""
Sync IB Positions to Delta Lake

Pulls actual positions from IB Gateway and saves to strategy_executions table.
Run this after executing strategies to ensure Delta Lake is in sync.
"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from collections import defaultdict

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


async def sync_ib_positions_to_deltalake():
    """
    Pull actual positions from IB Gateway and save to Delta Lake.

    This ensures Delta Lake matches what IB actually has.
    """

    print("=" * 70)
    print("SYNCING IB POSITIONS TO DELTA LAKE")
    print("=" * 70)

    # Connect to IB Gateway using IBConnectionManager
    from v6.utils.ib_connection import IBConnectionManager

    conn_manager = IBConnectionManager(
        host='127.0.0.1',
        port=4002,
        client_id=999
    )

    try:
        await conn_manager.connect()
        print("✅ Connected to IB Gateway")
        ib = conn_manager.ib
    except Exception as e:
        print(f"❌ Failed to connect: {e}")
        return False

    # Request positions
    print("Requesting positions...")
    positions = await ib.reqPositionsAsync()

    # Filter to option positions only
    option_positions = [p for p in positions if p.contract.secType == 'OPT']

    print(f"✅ Found {len(option_positions)} option positions")

    if len(option_positions) == 0:
        print("⚠️  No option positions found in IB")
        await ib.disconnect()
        return True

    # Group positions by symbol and expiry to identify strategies
    strategies = defaultdict(lambda: {
        'symbol': None,
        'expiry': None,
        'legs': [],
    })

    for pos in option_positions:
        symbol = pos.contract.symbol
        expiry = pos.contract.lastTradeDateOrContractMonth
        right = pos.contract.right
        strike = pos.contract.strike
        quantity = pos.position
        # IB returns avgCost multiplied by 100 (contract multiplier)
        avg_cost = (pos.avgCost / 100.0) if hasattr(pos, 'avgCost') else 0.0

        key = f"{symbol}_{expiry}"
        strategies[key]['symbol'] = symbol
        strategies[key]['expiry'] = expiry

        strategies[key]['legs'].append({
            'right': right,
            'strike': strike,
            'quantity': quantity,
            'avg_cost': avg_cost
        })

    print(f"✅ Identified {len(strategies)} strategies")

    # Get existing executions from Delta Lake
    dt = DeltaTable('data/lake/strategy_executions')
    df_existing = pl.from_pandas(dt.to_pandas())

    today_str = datetime.now().strftime('%Y-%m-%d')
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # Check and save each strategy
    saved_count = 0
    skipped_count = 0

    for key, strategy_data in strategies.items():
        symbol = strategy_data['symbol']
        expiry = strategy_data['expiry']

        # Check if we already recorded this today
        existing_today = df_existing.filter(
            (pl.col('symbol') == symbol) &
            (pl.col('entry_time') >= today_start)
        )

        if len(existing_today) > 0:
            print(f"  ⏭️  Skipping {symbol} {expiry} - already recorded today")
            skipped_count += 1
            continue

        # Create new execution record
        import uuid
        execution_id = str(uuid.uuid4())[:12]

        new_execution = {
            'execution_id': execution_id,
            'strategy_id': 1,
            'symbol': symbol,
            'strategy_type': 'iron_condor',
            'status': 'filled',
            'entry_params': '{}',
            'entry_time': datetime.now(),
            'fill_time': datetime.now(),
            'close_time': None,
            'legs_json': json.dumps(strategy_data['legs']),
        }

        # Save to Delta Lake - use pandas to avoid schema issues
        import pandas as pd
        df_pd = pd.DataFrame([new_execution])
        write_deltalake('data/lake/strategy_executions', df_pd, mode='append')

        print(f"  ✅ Saved {symbol} {expiry} - ID: {execution_id}")
        saved_count += 1

    # Verify total
    dt = DeltaTable('data/lake/strategy_executions')
    df_verify = pl.from_pandas(dt.to_pandas())

    # Disconnect using connection manager
    await conn_manager.disconnect()

    print()
    print("=" * 70)
    print(f"✅ SYNC COMPLETE")
    print(f"   Saved: {saved_count} new executions")
    print(f"   Skipped: {skipped_count} (already recorded)")
    print(f"   Total in Delta Lake: {len(df_verify)}")
    print("=" * 70)

    return True


if __name__ == "__main__":
    try:
        success = asyncio.run(sync_ib_positions_to_deltalake())
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
