#!/usr/bin/env python
"""Simple test to get SPY option chain parameters."""
from ib_async import IB, Stock

ib = IB()
try:
    ib.connect('127.0.0.1', 4002, clientId=100)

    # Get SPY contract
    stock = Stock('SPY', 'SMART', 'USD')
    qualified = ib.qualifyContracts(stock)
    print(f'✓ SPY Contract: {qualified[0]}')

    # Get option chain parameters
    chains = ib.reqSecDefOptParams(qualified[0].symbol, 'STK', qualified[0].conId)
    print(f'\nFound {len(chains)} chains for SPY\n')

    for chain in chains[:3]:  # First 3 exchanges
        print(f'=== Exchange: {chain.exchange} ===')
        print(f'Trading Class: {chain.tradingClass}')
        print(f'Multiplier: {chain.multiplier}')
        print(f'Expirations ({len(chain.expirations)} total): {chain.expirations[:10]}')
        print(f'Strikes ({len(chain.strikes)} total): {chain.strikes[:5]}...')
        print()

    ib.disconnect()
except Exception as e:
    print(f'Error: {e}')
    import traceback
    traceback.print_exc()
