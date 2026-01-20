#!/usr/bin/env python3
"""
Standalone script to show REAL IB margin requirements for strategies.
This is a test script - does NOT place actual orders.

Usage:
    python3 v4/scripts/show_real_margins.py
"""

import asyncio
import sys
import os
from datetime import datetime

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection
from v4.dashboard.components.data_loader import DashboardDataLoader
from v4.dashboard.components.strategy_planner import StrategyPlanner
from v4.strategies.strategy_router import StrategyRouter
from v4.dashboard.pages.planned_orders import load_market_data, get_strategy_details


async def get_real_margin_with_timing(ib_conn, symbol, legs):
    """Get margin requirement and time it."""
    import time
    start = time.time()
    try:
        margin = await ib_conn.get_margin_requirement(symbol, legs)
        elapsed = time.time() - start
        return margin, elapsed, None
    except Exception as e:
        elapsed = time.time() - start
        return 0.0, elapsed, str(e)


async def main():
    """Main function to show real margins."""
    print("\n" + "="*80)
    print(" REAL IB MARGIN REQUIREMENTS FOR STRATEGIES")
    print("="*80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Load config and connect to IB
    config = Config()
    ib_conn = IBConnection(config)

    print("\n1. Connecting to IB...")
    connected = await ib_conn.connect()

    if not connected:
        print("❌ Could not connect to IB")
        return

    print("✓ Connected to IB")

    # Load predictions
    print("\n2. Loading ML predictions...")
    loader = DashboardDataLoader()
    predictions_df = loader.get_latest_predictions()

    if predictions_df.empty:
        print("❌ No predictions available")
        await ib_conn.disconnect()
        return

    print(f"✓ Loaded {len(predictions_df)} predictions")

    # Plan strategies
    print("\n3. Planning strategies...")
    planner = StrategyPlanner()
    router = StrategyRouter(config)
    planned_df = planner.plan_strategies(predictions_df)

    print(f"✓ Planned {len(planned_df)} strategies")

    # Process each strategy
    print("\n" + "="*80)
    print(" LOADING MARKET DATA AND CALCULATING REAL MARGINS")
    print("="*80)

    results = []

    for idx, row in planned_df.iterrows():
        symbol = row['symbol']
        strategy_type = row['strategy_type']
        confidence = row['confidence']

        print(f"\n{'='*80}")
        print(f"SYMBOL: {symbol}")
        print(f"Strategy: {strategy_type}")
        print(f"Confidence: {confidence:.1%}")
        print(f"{'='*80}")

        if strategy_type == 'NONE':
            print(f"Reason: {row['reason']}")
            continue

        try:
            # Load market data
            print(f"  ⏳ Loading market data from IB...")
            import time
            md_start = time.time()
            market_data = await load_market_data(symbol, ib_conn)
            md_elapsed = time.time() - md_start
            print(f"  ✓ Market data loaded in {md_elapsed:.2f}s")
            print(f"     Price: ${market_data.get('price', 0):.2f}")

            # Get ML probability
            pred_row = predictions_df[predictions_df['symbol'] == symbol].iloc[0]
            ml_probability = float(pred_row['confidence'])

            # Route to strategy to get signal with legs
            signal = router.route(symbol, ml_probability, market_data)

            if signal and signal.trade_signal:
                legs = signal.trade_signal.metadata.get('legs', [])
                print(f"  ✓ Strategy generated: {len(legs)} legs")

                # Get strategy details
                strategy_details = get_strategy_details(legs)
                print(f"     Strikes: {strategy_details['strikes_list']}")
                print(f"     DTE: {strategy_details['dte']} days")
                print(f"     Total Premium: ${strategy_details['total_premium']:.2f}")

                # Get REAL margin from IB
                print(f"  ⏳ Getting REAL margin from IB (whatIfOrder)...")
                margin, margin_time, error = await get_real_margin_with_timing(ib_conn, symbol, legs)

                if error:
                    print(f"  ❌ Error getting margin: {error}")
                else:
                    print(f"  ✓ REAL margin: ${margin:,.2f} (in {margin_time:.2f}s)")

                results.append({
                    'symbol': symbol,
                    'strategy_type': strategy_type,
                    'confidence': confidence,
                    'legs': legs,
                    'strategy_details': strategy_details,
                    'margin_required': margin if not error else 0.0,
                    'margin_time': margin_time,
                    'error': error
                })
            else:
                print(f"  ⚠️ No signal generated")

        except Exception as e:
            print(f"  ❌ Error: {e}")
            import traceback
            traceback.print_exc()

    # Summary
    print("\n" + "="*80)
    print(" SUMMARY")
    print("="*80)

    if results:
        total_margin = sum(r['margin_required'] for r in results if r['margin_required'] > 0)
        total_time = sum(r['margin_time'] for r in results if r['margin_time'] > 0)

        print(f"\nStrategies with valid margins: {len([r for r in results if r['margin_required'] > 0])}")
        print(f"Total margin required: ${total_margin:,.2f}")
        print(f"Total margin calculation time: {total_time:.2f}s")

        print("\nDetailed results:")
        for r in results:
            if r['error']:
                print(f"  {r['symbol']}: {r['strategy_type']} - ERROR: {r['error']}")
            else:
                print(f"  {r['symbol']}: {r['strategy_type']} - ${r['margin_required']:,.2f} ({r['margin_time']:.2f}s)")

    # Disconnect
    print("\n" + "="*80)
    await ib_conn.disconnect()
    print("✓ Disconnected from IB")
    print("="*80)


if __name__ == "__main__":
    asyncio.run(main())
