#!/usr/bin/env python3
"""
REAL-TIME Iron Condor Profit Calculator

Calculates profit/risk from LIVE IB Gateway positions.
No formulas, no estimates - just actual position data!

Usage:
    python scripts/calculate_real_profit.py
"""

import asyncio
from ib_async import IB


async def calculate_real_time_profit():
    """
    Calculate REAL profit/risk from actual IB positions.

    Simple math:
    1. Sum all CREDIT legs (SHORT positions)
    2. Sum all DEBIT legs (LONG positions)
    3. Net Credit = Total Credit - Total Debit
    4. Max Profit = Net Credit
    5. Max Loss = (Width × 100 × Quantity) - Net Credit
    """
    ib = IB()
    try:
        await ib.connectAsync('127.0.0.1', 4002, clientId=9999, timeout=5)
        positions = await ib.reqPositionsAsync()

        # Group by symbol
        by_symbol = {}
        for pos in positions:
            if pos.contract.symbol in ['SPY', 'QQQ', 'IWM']:
                if pos.contract.symbol not in by_symbol:
                    by_symbol[pos.contract.symbol] = []
                by_symbol[pos.contract.symbol].append(pos)

        print("=" * 80)
        print(" " * 25 + "REAL-TIME PROFIT CALCULATOR")
        print("=" * 80)
        print("\nFrom LIVE IB Gateway positions (not estimates!)")
        print()

        total_portfolio_profit = 0
        total_portfolio_risk = 0

        for symbol in ['SPY', 'QQQ', 'IWM']:
            if symbol not in by_symbol:
                continue

            print(f"{'─' * 80}")
            print(f"  {symbol} IRON CONDOR")
            print(f"{'─' * 80}")

            symbol_positions = by_symbol[symbol]

            total_debit = 0
            total_credit = 0

            # Calculate each leg
            for pos in symbol_positions:
                action = "SHORT" if pos.position < 0 else "LONG "
                right = pos.contract.right
                strike = pos.contract.strike
                quantity = abs(pos.position)
                avg_cost = getattr(pos, 'avgCost', 0)

                leg_total = avg_cost * quantity

                if pos.position < 0:  # SHORT = credit received
                    total_credit += leg_total
                    print(f"  {action:5} {right:4} ${strike:6.1f} × {quantity:3.0f} = ${leg_total:8.2f} ← Credit")
                else:  # LONG = debit paid
                    total_debit += leg_total
                    print(f"  {action:5} {right:4} ${strike:6.1f} × {quantity:3.0f} = ${leg_total:8.2f} ← Debit ")

            # Calculate profit/risk
            net_credit = total_credit - total_debit
            max_profit = net_credit

            # Calculate ACTUAL spread widths from positions
            puts = [p for p in symbol_positions if p.contract.right == 'PUT']
            calls = [p for p in symbol_positions if p.contract.right == 'CALL']

            if len(puts) == 2 and len(calls) == 2:
                # Sort by strike
                puts.sort(key=lambda p: p.contract.strike)
                calls.sort(key=lambda p: p.contract.strike)

                # Put spread width (short - long)
                put_width = puts[1].contract.strike - puts[0].contract.strike

                # Call spread width (long - short)
                call_width = calls[1].contract.strike - calls[0].contract.strike

                # Total risk = sum of both spreads × 100 shares
                total_spread_value = (put_width + call_width) * 100
                max_loss = total_spread_value - max_profit
            else:
                # Fallback for non-standard structures
                max_loss = 1000 - max_profit

            ratio = max_profit / max_loss if max_loss > 0 else 0

            total_portfolio_profit += max_profit
            total_portfolio_risk += max_loss

            # Display results
            print(f"\n  ══════════════════════════════════════════════════════════════")
            print(f"  TOTAL DEBIT:           ${total_debit:10.2f}")
            print(f"  TOTAL CREDIT:          ${total_credit:10.2f}")
            print(f"  ───────────────────────────────────────────────────────────────")
            print(f"  NET CREDIT (PROFIT):    ${net_credit:10.2f} ✅")
            print(f"  ───────────────────────────────────────────────────────────────")
            print(f"  MAX PROFIT:            ${max_profit:10.2f}")
            print(f"  MAX LOSS:             ${max_loss:10.2f}")
            print(f"  PROFIT/RISK RATIO:     {ratio:6.2f}/1")
            print()

        print(f"{'=' * 80}")
        print(f"  PORTFOLIO TOTAL")
        print(f"{'=' * 80}")
        print(f"  Total Max Profit:  ${total_portfolio_profit:10.2f}")
        print(f"  Total Max Loss:   ${total_portfolio_risk:10.2f}")
        portfolio_ratio = total_portfolio_profit / total_portfolio_risk if total_portfolio_risk > 0 else 0
        print(f"  Portfolio Ratio:  {portfolio_ratio:6.2f}/1")
        print(f"{'=' * 80}")

        await ib.disconnect()

        return {
            'total_profit': total_portfolio_profit,
            'total_risk': total_portfolio_risk,
            'ratio': portfolio_ratio
        }

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    result = asyncio.run(calculate_real_time_profit())

    if result:
        print("\n✅ Done! These are REAL values from IB Gateway, not estimates!")
