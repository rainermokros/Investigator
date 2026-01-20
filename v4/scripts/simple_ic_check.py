#!/usr/bin/env python3
"""
Simple Iron Condor Checker - No fancy stuff, just numbers
"""

import asyncio
import sys
from datetime import datetime

# Simple path setup
sys.path.insert(0, '.')

async def main():
    try:
        from ib_async import IB
    except ImportError:
        print("ERROR: ib_async not installed. Run: pip install ib_async")
        return

    symbol = "IWM"
    port = 4002

    print(f"Simple IC Check for {symbol}")
    print(f"Connecting to IB Gateway on port {port}...")
    print()

    ib = IB()

    try:
        await ib.connectAsync('127.0.0.1', port, clientId=1)
        print(f"✓ Connected to IB")
    except Exception as e:
        print(f"✗ Failed to connect: {e}")
        print()
        print("Make sure IB Gateway is running on port 4002")
        return

    try:
        # Get stock price
        from ib_async import Stock
        stock = Stock(symbol, 'SMART', 'USD')
        ticks = await ib.qualifyContractsAsync(stock)

        [ticker] = await ib.reqTickersAsync(stock)
        price = ticker.marketPrice()
        print(f"✓ {symbol} price: ${price:.2f}")
        print()

        # Find expiration ~43 days out
        from ib_async import Option
        chains = await ib.reqSecDefOptParamsAsync(stock.symbol, '', stock.secType, stock.conId)

        # Find expirations
        expirations = set()
        for chain in chains:
            for exp in chain.expirations:
                try:
                    exp_date = datetime.strptime(exp, '%Y%m%d')
                    days = (exp_date - datetime.now()).days
                    if 30 <= days <= 50:  # Target around 43 days
                        expirations.add((exp, days))
                except:
                    pass

        if not expirations:
            print("✗ No suitable expirations found")
            return

        # Pick closest to 43 days
        target_exp = min(expirations, key=lambda x: abs(x[1] - 43))
        expiration_str = target_exp[0]
        print(f"✓ Expiration: {expiration_str} ({target_exp[1]} DTE)")
        print()

        # Get option chain
        from ib_async import Option

        # Find strikes around current price
        all_strikes = set()
        for chain in chains:
            for strike in chain.strikes:
                if abs(strike - price) < 20:
                    all_strikes.add(strike)

        strikes = sorted(all_strikes)

        # Build IC strikes: Put spread below, Call spread above
        put_width = 5
        call_width = 5

        # Short puts and calls around price
        short_put = min([s for s in strikes if s < price], key=lambda x: abs(x - (price - 6)))
        long_put = short_put - put_width

        short_call = min([s for s in strikes if s > price], key=lambda x: abs(x - (price + 9)))
        long_call = short_call + call_width

        ic_strikes = [
            (long_put, 'PUT', 'BUY'),
            (short_put, 'PUT', 'SELL'),
            (short_call, 'CALL', 'SELL'),
            (long_call, 'CALL', 'BUY')
        ]

        print("Iron Condor Strikes:")
        print(f"  PUT Spread:  ${long_put:.0f} / ${short_put:.0f}")
        print(f"  CALL Spread: ${short_call:.0f} / ${long_call:.0f}")
        print()

        # Get option prices
        legs = []
        for strike, right, action in ic_strikes:
            opt = Option(symbol, expiration_str, strike, right, 'SMART')
            await ib.qualifyContractsAsync(opt)

            [ticker] = await ib.reqTickersAsync(opt)
            mid_price = (ticker.bid + ticker.ask) / 2 if ticker.bid and ticker.ask else ticker.last or ticker.marketPrice() or 0

            legs.append({
                'strike': strike,
                'right': right,
                'action': action,
                'premium': mid_price,
                'bid': ticker.bid,
                'ask': ticker.ask
            })

        # Display legs
        print("="*60)
        print("IRON CONDOR LEGS")
        print("="*60)
        print()

        for i, leg in enumerate(legs, 1):
            action = leg['action']
            right = leg['right'][0]
            strike = leg['strike']
            premium = leg['premium']
            bid = leg['bid']
            ask = leg['ask']

            # SELL = credit (positive), BUY = debit (negative)
            amount = premium * 100 if action == 'SELL' else -premium * 100

            print(f"Leg {i}: {action:4} {right} ${strike:.2f}")
            print(f"       Bid: ${bid:.2f}  Ask: ${ask:.2f}  Mid: ${premium:.2f}")
            print(f"       Total: ${amount:+.2f}")
            print()

        # Calculate totals
        credit = sum(l['premium'] for l in legs if l['action'] == 'SELL')
        debit = sum(l['premium'] for l in legs if l['action'] == 'BUY')
        net_credit = credit - debit

        # Max risk = spread width (5 points) * 100 - net credit
        spread_width = 5  # Each spread is 5 points wide
        max_risk = (spread_width * 100) - (net_credit * 100)
        max_return = net_credit * 100

        print("="*60)
        print("SUMMARY")
        print("="*60)
        print()
        print(f"Total Credit: ${credit*100:.2f}")
        print(f"Total Debit:  ${debit*100:.2f}")
        print(f"NET CREDIT:   ${net_credit*100:.2f}")
        print()
        print(f"Max Risk:     ${max_risk:.2f}")
        print(f"Max Return:   ${max_return:.2f}")
        print(f"ROR:          {max_return/max_risk * 100:.1f}%")
        print()

        # Breakevens
        lower_be = short_put + net_credit
        upper_be = short_call - net_credit

        print(f"Breakevens: ${lower_be:.2f} / ${upper_be:.2f}")
        print()

        # Compare with reference
        print("="*60)
        print("REFERENCE COMPARISON")
        print("="*60)
        print()
        print("Your reference:")
        print("  PUT Spread:  $255.00 / $260.00")
        print("  CALL Spread: $275.00 / $280.00")
        print("  Net Credit: $252.00")
        print("  Breakevens: $257.48 / $277.52")
        print()
        print(f"Our output:")
        print(f"  PUT Spread:  ${long_put:.2f} / ${short_put:.2f}")
        print(f"  CALL Spread: ${short_call:.2f} / ${long_call:.2f}")
        print(f"  Net Credit: ${net_credit*100:.2f}")
        print(f"  Breakevens: ${lower_be:.2f} / ${upper_be:.2f}")
        print()

    finally:
        ib.disconnect()
        print("✓ Disconnected from IB")


if __name__ == '__main__':
    asyncio.run(main())
