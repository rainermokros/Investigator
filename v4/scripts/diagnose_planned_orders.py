#!/usr/bin/env python3
"""
Diagnostic script to identify bottlenecks in planned_orders.py startup.

Tests each operation sequentially with timing to identify the slow part.
"""

import asyncio
import time
import sys
from datetime import datetime, timedelta

# Add v4 to path
sys.path.insert(0, '/home/bigballs/project/bot')

from v4.config import Config
from v4.execution.ib_connection import IBConnection


async def test_ib_connection(config):
    """Test 1: IB Connection speed"""
    print("\n" + "="*60)
    print("TEST 1: IB Connection Speed")
    print("="*60)

    start = time.time()
    # Use client_id 999 to avoid conflicts
    ib_conn = IBConnection(config, client_id=999)
    connected = await ib_conn.connect()
    elapsed = time.time() - start

    print(f"✓ Connected: {connected}")
    print(f"⏱️  Time: {elapsed:.2f}s")

    return ib_conn if connected else None


async def test_market_data_price(ib_conn, symbol):
    """Test 2: Get underlying price (load_market_data part 1)"""
    print("\n" + "="*60)
    print(f"TEST 2: Get Underlying Price for {symbol}")
    print("="*60)

    from ib_async.contract import Stock

    start = time.time()

    # Create stock contract
    stock_contract = Stock(
        symbol=symbol,
        exchange='SMART',
        currency='USD'
    )

    # Qualify contract
    start_qualify = time.time()
    qualified_contract = await ib_conn.ib.qualifyContractsAsync(stock_contract)
    elapsed_qualify = time.time() - start_qualify

    if qualified_contract and len(qualified_contract) > 0:
        stock_contract = qualified_contract[0]
        print(f"✓ Qualified: conId={stock_contract.conId}")
    else:
        print(f"✗ Could not qualify contract")
        return None

    # Request market data
    start_req = time.time()
    ticker = ib_conn.ib.reqMktData(stock_contract, "", False, False)
    await asyncio.sleep(2)  # THIS IS THE 2-SECOND WAIT!
    elapsed_req = time.time() - start_req

    # Get price
    if ticker.marketPrice():
        current_price = ticker.marketPrice()
    elif ticker.last():
        current_price = ticker.last()
    elif ticker.bid() and ticker.ask():
        current_price = (ticker.bid() + ticker.ask()) / 2
    else:
        current_price = None

    elapsed_total = time.time() - start

    print(f"✓ Price: ${current_price}")
    print(f"⏱️  Qualify: {elapsed_qualify:.2f}s")
    print(f"⏱️  Request + 2s wait: {elapsed_req:.2f}s")
    print(f"⏱️  Total: {elapsed_total:.2f}s")

    return current_price


async def test_option_chain_params(ib_conn, symbol, current_price):
    """Test 3: Get option chain parameters (expirations and strikes)"""
    print("\n" + "="*60)
    print(f"TEST 3: Get Option Chain Parameters for {symbol}")
    print("="*60)

    start = time.time()

    # Request option chain parameters
    sec_def_list = await ib_conn.ib.reqSecDefOptParamsAsync(
        symbol,      # underlyingSymbol
        '',          # futFopExchange (empty for stocks)
        'STK',       # underlyingSecType
        0            # underlyingConId (0 for stocks)
    )

    elapsed_req = time.time() - start

    if not sec_def_list or len(sec_def_list) == 0:
        print(f"✗ No option chain data")
        return None, None

    sec_def = sec_def_list[0]
    expirations = sec_def.expirations
    strikes = sec_def.strikes

    # Filter strikes around price (within 10%)
    filtered_strikes = [
        s for s in strikes
        if abs(s - current_price) / current_price <= 0.10
    ]

    elapsed_total = time.time() - start

    print(f"✓ Expirations: {len(expirations)}")
    print(f"✓ Strikes: {len(strikes)} total, {len(filtered_strikes)} filtered")
    print(f"⏱️  Request time: {elapsed_req:.2f}s")
    print(f"⏱️  Total time: {elapsed_total:.2f}s")

    return expirations, filtered_strikes


async def test_option_market_data(ib_conn, symbol, expiration, strikes_to_test, num_strikes=5):
    """Test 4: Get market data for actual options (the SLOW part!)"""
    print("\n" + "="*60)
    print(f"TEST 4: Get Option Market Data ({num_strikes} strikes × 2 types)")
    print("="*60)

    from ib_async import Option

    # Test first N strikes for both CALL and PUT
    test_strikes = strikes_to_test[:num_strikes] if len(strikes_to_test) > num_strikes else strikes_to_test

    print(f"Testing {len(test_strikes)} strikes for CALL and PUT...")

    total_start = time.time()
    times = []

    for right in ['CALL', 'PUT']:
        for strike in test_strikes:
            opt_start = time.time()

            opt_contract = Option(
                symbol=symbol,
                lastTradeDateOrContractMonth=expiration,
                strike=strike,
                right=right,
                exchange='SMART',
                currency='USD'
            )

            opt_ticker = ib_conn.ib.reqMktData(opt_contract, "", False, False)
            await asyncio.sleep(0.05)  # THIS IS THE 0.05s DELAY!

            opt_elapsed = time.time() - opt_start
            times.append(opt_elapsed)

    total_elapsed = time.time() - total_start

    print(f"✓ Completed {len(times)} option requests")
    print(f"⏱️  Per-request: {sum(times)/len(times):.3f}s (avg)")
    print(f"⏱️  Total time: {total_elapsed:.2f}s")
    print(f"⏱️  Projected for {len(strikes_to_test)} strikes: {total_elapsed * len(strikes_to_test) / num_strikes:.2f}s")

    return total_elapsed


async def test_margin_requirement(ib_conn, symbol):
    """Test 5: Get margin requirement using whatIfOrder"""
    print("\n" + "="*60)
    print(f"TEST 5: Get Margin Requirement for {symbol}")
    print("="*60)

    # Create dummy legs for testing
    legs = [
        {'action': 'SELL', 'right': 'CALL', 'strike': 450.0, 'quantity': 1, 'premium': 5.0},
        {'action': 'BUY', 'right': 'CALL', 'strike': 455.0, 'quantity': 1, 'premium': 3.0},
    ]

    start = time.time()
    try:
        margin = await ib_conn.get_margin_requirement(symbol, legs)
        elapsed = time.time() - start

        print(f"✓ Margin: ${margin:,.2f}")
        print(f"⏱️  Time: {elapsed:.2f}s")
        return margin
    except Exception as e:
        elapsed = time.time() - start
        print(f"✗ Error: {e}")
        print(f"⏱️  Time (failed): {elapsed:.2f}s")
        return 0.0


async def main():
    """Run all diagnostic tests"""
    print("\n" + "="*60)
    print("PLANNED_ORDERS.PY DIAGNOSTIC")
    print("="*60)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    config = Config()
    symbols = ['SPY', 'QQQ', 'IWM']

    # Test IB connection
    ib_conn = await test_ib_connection(config)

    if not ib_conn:
        print("\n❌ Cannot connect to IB - aborting tests")
        return

    try:
        # Test each symbol
        for symbol in symbols:
            print("\n" + "="*60)
            print(f"SYMBOL: {symbol}")
            print("="*60)

            symbol_start = time.time()

            # Test 2: Get underlying price
            current_price = await test_market_data_price(ib_conn, symbol)

            if not current_price:
                print(f"⚠️ Skipping {symbol} - could not get price")
                continue

            # Test 3: Get option chain parameters
            expirations, strikes = await test_option_chain_params(ib_conn, symbol, current_price)

            if not expirations or not strikes:
                print(f"⚠️ Skipping option chain test for {symbol}")
                continue

            # Find target expiration (~45 days out)
            target_dte = 45
            target_date = datetime.now() + timedelta(days=target_dte)
            best_exp = None

            for exp in expirations[:20]:  # Check first 20
                try:
                    exp_date = datetime.strptime(exp, '%Y%m%d')
                    if exp_date >= target_date:
                        best_exp = exp
                        break
                except:
                    continue

            if not best_exp and expirations:
                best_exp = expirations[0]

            # Test 4: Get option market data (sample of 5 strikes)
            if best_exp:
                await test_option_market_data(ib_conn, symbol, best_exp, strikes, num_strikes=5)

            # Test 5: Get margin requirement
            await test_margin_requirement(ib_conn, symbol)

            symbol_elapsed = time.time() - symbol_start

            print("\n" + "="*60)
            print(f"⏱️  TOTAL TIME FOR {symbol}: {symbol_elapsed:.2f}s")
            print("="*60)

        # Summary
        print("\n" + "="*60)
        print("SUMMARY")
        print("="*60)
        print("The bottlenecks are:")
        print("1. 2-second wait for underlying price per symbol")
        print("2. 0.05s delay per option (strikes × 2 types)")
        print("3. All operations are SEQUENTIAL (not parallel)")
        print("\nFor 3 symbols × ~40 options each = 120+ option requests")
        print("Plus 3 × 2s = 6 seconds for underlying prices")
        print("="*60)

    finally:
        # Disconnect
        print("\nDisconnecting from IB...")
        await ib_conn.disconnect()
        print("✓ Disconnected")


if __name__ == "__main__":
    asyncio.run(main())
