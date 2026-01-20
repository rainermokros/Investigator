#!/usr/bin/env python3
"""
V4 Strategy Builder CLI

Fast command-line tool to build and verify option strategies using real IB data.

Usage:
    python v4/scripts/build_strategy_cli.py --symbol IWM --strategy IRON_CONDOR --dte 45

    python v4/scripts/build_strategy_cli.py --symbol SPY --strategy CALL_SPREAD --dte 45

    python v4/scripts/build_strategy_cli.py --symbol QQQ --strategy PUT_SPREAD --dte 45

Output:
    - Strike prices for each leg
    - Premiums for each leg
    - Total net credit/debit
    - Max risk and max return
    - Breakeven points
    - Greeks for each leg
"""

import argparse
import asyncio
import sys
from datetime import datetime, timedelta
from typing import Dict, Any, List

# Add parent directory to path
sys.path.insert(0, '.')


async def build_strategy(
    symbol: str,
    strategy_type: str,
    target_dte: int = 45,
    connect_to_ib: bool = True
):
    """
    Build strategy and display details.

    Args:
        symbol: Underlying symbol (SPY, QQQ, IWM)
        strategy_type: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
        target_dte: Target days to expiration (default 45 - "lucky number")
        connect_to_ib: If True, use real IB data; if False, use mock data
    """
    from v4.config import Config
    from v4.strategies.iron_condor_strategy import IronCondorStrategy
    from v4.strategies.call_spread_strategy import CallSpreadStrategy
    from v4.strategies.put_spread_strategy import PutSpreadStrategy
    from v4.execution.ib_connection import IBConnection

    print(f"\n{'='*80}")
    print(f"STRATEGY BUILDER CLI")
    print(f"{'='*80}")
    print(f"Symbol:         {symbol}")
    print(f"Strategy:       {strategy_type}")
    print(f"Target DTE:     {target_dte} days")
    print(f"Connect to IB:  {connect_to_ib}")
    print(f"{'='*80}\n")

    # Initialize config
    config = Config()

    # Connect to IB for real data
    ib_conn = None
    market_data = None

    if connect_to_ib:
        print("🔄 Connecting to IB for real market data...")
        ib_conn = IBConnection(config)
        connected = await ib_conn.connect()

        if connected:
            print("✓ Connected to IB")

            # Get real market data
            from v4.dashboard.pages.planned_orders import load_market_data

            try:
                market_data = await load_market_data(symbol, ib_conn)

                # Check if option chain has real data
                option_chain = market_data.get('option_chain', {})
                call_count = len(option_chain.get('CALL', {}))
                put_count = len(option_chain.get('PUT', {}))

                print(f"✓ Current price: ${market_data['price']:.2f}")

                if call_count == 0 and put_count == 0:
                    print("⚠️  WARNING: Option chain is empty!")
                    print("   → Cannot build strategy without real IB data")
                    print()
                    print("This usually means:")
                    print("  1. TWS Gateway is not running")
                    print("  2. Market data subscriptions are not active")
                    print("  3. Symbol is not valid or not supported")
                    print()
                    print("Please:")
                    print("  1. Start TWS Gateway and log in")
                    print("  2. Enable ActiveX/Socket clients")
                    print("  3. Configure API settings")
                    print("  4. Ensure market data subscriptions are active")
                    await ib_conn.disconnect()
                    return
                else:
                    print(f"✓ Option chain: {call_count} CALLs, {put_count} PUTs\n")
            except Exception as e:
                print(f"❌ Error loading market data: {e}")
                import traceback
                traceback.print_exc()
                await ib_conn.disconnect()
                return
        else:
            print("❌ Failed to connect to IB")
            print()
            print("Cannot build strategy without real IB data.")
            print()
            print("Please ensure:")
            print("  1. TWS Gateway is running")
            print("  2. API port is correct (default: 7497)")
            print("  3. API connections are enabled in TWS")
            print()
            await ib_conn.disconnect()
            return

    if not connect_to_ib or not market_data:
        # Use mock data
        mock_price = {
            'SPY': 450.0,
            'QQQ': 380.0,
            'IWM': 266.58  # Real price from user's example
        }.get(symbol, 400.0)

        market_data = {
            'symbol': symbol,
            'price': mock_price,
            'option_chain': {},  # Empty = strategies use fallback
            'greeks': {}
        }

        print(f"Using mock data (price: ${mock_price:.2f})\n")

    # Create strategy
    if strategy_type.upper() == 'IRON_CONDOR':
        strategy = IronCondorStrategy(config, target_dte=target_dte)
    elif strategy_type.upper() == 'CALL_SPREAD':
        strategy = CallSpreadStrategy(config, target_dte=target_dte)
    elif strategy_type.upper() == 'PUT_SPREAD':
        strategy = PutSpreadStrategy(config, target_dte=target_dte)
    else:
        print(f"❌ Unknown strategy: {strategy_type}")
        print(f"   Valid options: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD")
        return

    # Set ML probability to trigger strategy
    ml_prob_map = {
        'IRON_CONDOR': 0.55,    # Neutral zone
        'CALL_SPREAD': 0.75,   # High confidence UP
        'PUT_SPREAD': 0.25     # High confidence DOWN
    }

    market_data['ml_probability'] = ml_prob_map[strategy_type.upper()]

    # Build strategy
    print(f"🔨 Building {strategy_type.upper()}...\n")

    # Debug: Check if option_chain has real data
    if connect_to_ib and market_data.get('option_chain'):
        opt_chain = market_data['option_chain']
        print(f"📊 Option Chain Status:")
        print(f"   Has expiration: {'expiration_yyyymmdd' in opt_chain}")
        if 'expiration_yyyymmdd' in opt_chain:
            print(f"   Real IB expiration: {opt_chain['expiration_yyyymmdd']}")
        print(f"   CALL strikes: {len(opt_chain.get('CALL', {}))}")
        print(f"   PUT strikes: {len(opt_chain.get('PUT', {}))}")
        print()

    try:
        signals = strategy.analyze(market_data)
    except ValueError as e:
        print(f"❌ CANNOT BUILD STRATEGY")
        print(f"   {e}")
        print()
        if connect_to_ib:
            print("This means IB data is missing or incomplete.")
            print("Possible causes:")
            print("  - TWS Gateway not connected")
            print("  - Option chain not available for this symbol")
            print("  - Market data delayed/missing")
        return

    if not signals:
        print(f"❌ No signal generated for {strategy_type}")
        return

    signal = signals[0]

    if not signal.trade_signal:
        print(f"❌ No trade signal in signal")
        return

    legs = signal.trade_signal.metadata.get('legs', [])

    if not legs:
        print(f"❌ No legs in trade signal")
        return

    # Display strategy details
    print(f"\n{'='*80}")
    print(f"STRATEGY DETAILS")
    print(f"{'='*80}\n")

    # Calculate summary stats
    total_credit = 0.0
    total_debit = 0.0
    wing_width = 0.0

    strikes_list = []

    for leg in legs:
        action = leg['action']
        right = leg['right']
        strike = leg['strike']
        premium = leg.get('premium', 0.0)
        delta = leg.get('delta', 0.0)

        strikes_list.append(strike)

        if action == 'SELL':
            total_credit += premium
        else:  # BUY
            total_debit += premium

        # Calculate wing width
        if len(strikes_list) >= 2:
            wing_width = max(strikes_list) - min(strikes_list)

    # Net premium (credit - debit)
    net_premium = total_credit - total_debit
    max_return = net_premium * 100  # Per contract (100 shares)
    max_risk = (wing_width * 100) - max_return

    # Breakevens
    short_put_strike = legs[0]['strike'] if legs[0]['right'] == 'PUT' else legs[1]['strike']
    short_call_strike = legs[2]['strike'] if legs[2]['right'] == 'CALL' else legs[3]['strike']

    breakeven_lower = short_put_strike + net_premium
    breakeven_upper = short_call_strike - net_premium

    # Display legs
    print(f"LEGS ({len(legs)} total):\n")

    for i, leg in enumerate(legs, 1):
        action = leg['action']
        right = leg['right']
        strike = leg['strike']
        premium = leg.get('premium', 0.0)
        delta = leg.get('delta', 0.0)
        gamma = leg.get('gamma', 0.0)
        theta = leg.get('theta', 0.0)
        vega = leg.get('vega', 0.0)

        action_symbol = '🔴' if action == 'SELL' else '🟢'
        right_symbol = right[0]  # C or P

        print(f"  Leg {i}: {action_symbol} {action:4} {right_symbol} ${strike:7.2f} | "
              f"Premium: ${premium:6.2f} | "
              f"Δ: {delta:7.3f} | "
              f"Γ: {gamma:7.3f} | "
              f"Θ: {theta:7.3f} | "
              f"V: {vega:7.3f}")

    print(f"\n{'='*80}")
    print(f"SUMMARY")
    print(f"{'='*80}\n")

    print(f"Symbol:              {symbol}")
    print(f"Current Price:       ${market_data['price']:.2f}")
    print(f"Strategy:            {strategy_type.upper()}")
    print(f"DTE:                 {target_dte} days")
    print(f"Strikes:             {strikes_list}")
    print(f"Wing Width:          ${wing_width:.2f}")
    print()
    print(f"Total Credit:        ${total_credit*100:7.2f}")
    print(f"Total Debit:         ${total_debit*100:7.2f}")
    print(f"{'─'*80}")
    print(f"NET CREDIT:          ${net_premium*100:7.2f} ← Entry credit (per contract)")
    print(f"{'─'*80}")
    print(f"MAX RISK:            ${max_risk:7.2f} (at ${short_put_strike:.2f})")
    print(f"MAX RETURN:          ${max_return:7.2f} (at ${market_data['price']:.2f})")
    print(f"RETURN ON RISK:      {(max_return/max_risk)*100:7.1f}%")
    print(f"ANNUALIZED ROR:      {(max_return/max_risk)*100 * (365/target_dte):7.1f}%")
    print()
    print(f"BREAKEVENS:")
    print(f"  Lower:              ${breakeven_lower:.2f}")
    print(f"  Upper:              ${breakeven_upper:.2f}")
    print()

    # Probability of profit (approximation based on breakeven width)
    breakeven_width = breakeven_upper - breakeven_lower
    pop_approx = 1.0 - (breakeven_width / (2 * market_data['price']))
    pop_approx = max(0.0, min(1.0, pop_approx))

    print(f"PROBABILITY OF PROFIT: {pop_approx*100:.1f}% (approximation)")
    print()

    # Margin requirement (from IB if connected)
    if ib_conn and ib_conn.is_connected:
        print(f"Getting real margin from IB...")
        try:
            margin = await ib_conn.get_margin_requirement(symbol, legs)
            print(f"REAL MARGIN (IB):    ${margin:7.2f}")
            print()
        except Exception as e:
            print(f"⚠️  Could not get margin from IB: {e}")
            print(f"FALLBACK MARGIN:     ${max_risk:7.2f}")
            print()
    else:
        print(f"ESTIMATED MARGIN:    ${max_risk:7.2f}")
        print()

    print(f"{'='*80}")
    print(f"VERIFICATION CHECKLIST")
    print(f"{'='*80}\n")

    print(f"☐ Strikes align with current price (${market_data['price']:.2f})")
    print(f"☐ Premiums are realistic (not $0.00)")
    print(f"☐ Net credit positive for credit spreads")
    print(f"☐ Wing width appropriate (${wing_width:.2f})")
    print(f"☐ Breakevens are outside current price")
    print(f"☐ Delta is neutral for Iron Condor")
    print(f"☐ Greeks are within expected ranges")
    print()

    # Disconnect from IB
    if ib_conn:
        try:
            await ib_conn.disconnect()
            print("✓ Disconnected from IB")
        except:
            pass

    print(f"{'='*80}")
    print(f"Build complete!")
    print(f"{'='*80}\n")


def display_manual_strategy(
    symbol: str,
    strategy_type: str,
    target_dte: int,
    strikes: List[float],
    premiums: List[float]
):
    """
    Display manually entered strategy data.

    Args:
        symbol: Underlying symbol
        strategy_type: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
        target_dte: Days to expiration
        strikes: List of strike prices
        premiums: List of premiums per share
    """
    from datetime import datetime, timedelta

    # Mock price for IWM based on user's data
    mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 266.58}
    current_price = mock_prices.get(symbol, 400.0)

    # Calculate expiration date
    expiration_date = datetime.now() + timedelta(days=target_dte)
    expiration = expiration_date.strftime('%Y-%m-%d')

    # Determine legs based on strategy
    if strategy_type.upper() == 'IRON_CONDOR':
        if len(strikes) != 4:
            print(f"❌ Iron Condor requires 4 strikes, got {len(strikes)}")
            return

        actions = ['SELL', 'BUY', 'SELL', 'BUY']
        rights = ['PUT', 'PUT', 'CALL', 'CALL']
        leg_names = ['Short PUT', 'Long PUT', 'Short CALL', 'Long CALL']

    elif strategy_type.upper() == 'CALL_SPREAD':
        if len(strikes) != 2:
            print(f"❌ Call Spread requires 2 strikes, got {len(strikes)}")
            return

        actions = ['SELL', 'BUY']
        rights = ['CALL', 'CALL']
        leg_names = ['Short CALL', 'Long CALL']

    elif strategy_type.upper() == 'PUT_SPREAD':
        if len(strikes) != 2:
            print(f"❌ Put Spread requires 2 strikes, got {len(strikes)}")
            return

        actions = ['SELL', 'BUY']
        rights = ['PUT', 'PUT']
        leg_names = ['Short PUT', 'Long PUT']

    else:
        print(f"❌ Unknown strategy: {strategy_type}")
        return

    print(f"\n{'='*80}")
    print(f"MANUAL STRATEGY ENTRY")
    print(f"{'='*80}")
    print(f"Symbol:         {symbol}")
    print(f"Strategy:       {strategy_type.upper()}")
    print(f"Target DTE:     {target_dte} days")
    print(f"Expiration:     {expiration}")
    print(f"Current Price:  ${current_price:.2f}")
    print(f"{'='*80}\n")

    # Build legs
    legs = []
    for i, (strike, premium, action, right, name) in enumerate(
        zip(strikes, premiums, actions, rights, leg_names), 1
    ):
        legs.append({
            'leg_number': i,
            'action': action,
            'right': right,
            'strike': strike,
            'premium': premium,
            'name': name
        })

    # Calculate summary stats
    total_credit = 0.0
    total_debit = 0.0

    strikes_list = []

    for leg in legs:
        strikes_list.append(leg['strike'])
        if leg['action'] == 'SELL':
            total_credit += leg['premium']
        else:
            total_debit += leg['premium']

    net_premium = total_credit - total_debit
    wing_width = max(strikes_list) - min(strikes_list) if strikes_list else 0

    max_return = net_premium * 100
    max_risk = (wing_width * 100) - max_return

    # Breakevens
    if strategy_type.upper() == 'IRON_CONDOR':
        short_put_strike = strikes[0]
        short_call_strike = strikes[2]
        breakeven_lower = short_put_strike + net_premium
        breakeven_upper = short_call_strike - net_premium
    elif strategy_type.upper() == 'CALL_SPREAD':
        short_call_strike = strikes[0]
        breakeven_lower = short_call_strike + net_premium
        breakeven_upper = None
    elif strategy_type.upper() == 'PUT_SPREAD':
        short_put_strike = strikes[0]
        breakeven_upper = short_put_strike - net_premium
        breakeven_lower = None

    # Display legs
    print(f"LEGS ({len(legs)} total):\n")

    for leg in legs:
        action = leg['action']
        right = leg['right']
        strike = leg['strike']
        premium = leg['premium']
        name = leg['name']

        action_symbol = '🔴' if action == 'SELL' else '🟢'
        right_symbol = right[0]

        print(f"  {name:12} | {action_symbol} {action:4} {right_symbol} ${strike:7.2f} | "
              f"Premium: ${premium:6.2f}")

    print(f"\n{'='*80}")
    print(f"SUMMARY")
    print(f"{'='*80}\n")

    print(f"Symbol:              {symbol}")
    print(f"Current Price:       ${current_price:.2f}")
    print(f"Strategy:            {strategy_type.upper()}")
    print(f"DTE:                 {target_dte} days")
    print(f"Expiration:          {expiration}")
    print(f"Strikes:             {strikes_list}")
    print(f"Wing Width:          ${wing_width:.2f}")
    print()
    print(f"Total Credit:        ${total_credit*100:7.2f}")
    print(f"Total Debit:         ${total_debit*100:7.2f}")
    print(f"{'─'*80}")
    print(f"NET CREDIT:          ${net_premium*100:7.2f} ← Entry credit (per contract)")
    print(f"{'─'*80}")
    print(f"MAX RISK:            ${max_risk:7.2f}")
    print(f"MAX RETURN:          ${max_return:7.2f}")
    print(f"RETURN ON RISK:      {(max_return/max_risk)*100:7.1f}%")

    # Annualized return
    annualized_ror = (max_return/max_risk) * (365/target_dte) * 100
    print(f"ANNUALIZED ROR:      {annualized_ror:7.1f}%")
    print()

    print(f"BREAKEVENS:")
    if breakeven_lower:
        print(f"  Lower:              ${breakeven_lower:.2f}")
    if breakeven_upper:
        print(f"  Upper:              ${breakeven_upper:.2f}")
    print()

    # Probability of profit approximation
    if breakeven_lower and breakeven_upper:
        breakeven_width = breakeven_upper - breakeven_lower
        pop_approx = 1.0 - (breakeven_width / (2 * current_price))
        pop_approx = max(0.0, min(1.0, pop_approx))
        print(f"PROBABILITY OF PROFIT: {pop_approx*100:.1f}% (approximation)")
    elif breakeven_lower:
        # For spreads
        pop_approx = 0.5
        print(f"PROBABILITY OF PROFIT: ~{pop_approx*100:.0f}% (approximation)")
    print()

    print(f"ESTIMATED MARGIN:    ${max_risk:7.2f}")
    print()

    print(f"{'='*80}")
    print(f"VERIFICATION CHECKLIST")
    print(f"{'='*80}\n")

    print(f"☐ Premiums match your calculator")
    print(f"☐ Net credit positive for credit spreads")
    print(f"☐ Max risk and return match calculator")
    print(f"☐ Breakevens are correct")
    print(f"☐ Wing width appropriate (${wing_width:.2f})")
    print()

    print(f"{'='*80}")
    print(f"Build complete!")
    print(f"{'='*80}\n")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Build and verify option strategies using real IB data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  # Build Iron Condor for IWM with 35 DTE (real data)
  python v4/scripts/build_strategy_cli.py --symbol IWM --strategy IRON_CONDOR --dte 35

  # Build with manual strikes/premiums (for calculator verification)
  python v4/scripts/build_strategy_cli.py --symbol IWM --strategy IRON_CONDOR \\
    --strikes 260 255 275 280 --premiums 1.40 0.50 1.35 0.45

  # Build Call Spread for SPY (mock data)
  python v4/scripts/build_strategy_cli.py --symbol SPY --strategy CALL_SPREAD --no-ib

  # Build Put Spread for QQQ with 45 DTE
  python v4/scripts/build_strategy_cli.py --symbol QQQ --strategy PUT_SPREAD --dte 45
        '''
    )

    parser.add_argument(
        '--symbol',
        type=str,
        required=True,
        choices=['SPY', 'QQQ', 'IWM'],
        help='Underlying symbol'
    )

    parser.add_argument(
        '--strategy',
        type=str,
        required=True,
        choices=['IRON_CONDOR', 'CALL_SPREAD', 'PUT_SPREAD'],
        help='Strategy type'
    )

    parser.add_argument(
        '--dte',
        type=int,
        default=35,
        help='Target days to expiration (default: 35)'
    )

    parser.add_argument(
        '--no-ib',
        action='store_true',
        help='Use mock data instead of connecting to IB'
    )

    parser.add_argument(
        '--strikes',
        type=float,
        nargs='+',
        help='Manual strike prices (space-separated). Overrides IB data.'
    )

    parser.add_argument(
        '--premiums',
        type=float,
        nargs='+',
        help='Manual premiums per leg (space-separated). Use with --strikes.'
    )

    args = parser.parse_args()

    # Validate manual mode
    if (args.strikes is None) != (args.premiums is None):
        print("❌ Error: --strikes and --premiums must be used together")
        sys.exit(1)

    if args.strikes and len(args.strikes) != len(args.premiums):
        print(f"❌ Error: {len(args.strikes)} strikes but {len(args.premiums)} premiums - must be equal")
        sys.exit(1)

    # Run async or manual mode
    if args.strikes and args.premiums:
        # Manual mode - no async needed
        display_manual_strategy(
            symbol=args.symbol,
            strategy_type=args.strategy,
            target_dte=args.dte,
            strikes=args.strikes,
            premiums=args.premiums
        )
    else:
        # IB or mock mode
        asyncio.run(build_strategy(
            symbol=args.symbol,
            strategy_type=args.strategy,
            target_dte=args.dte,
            connect_to_ib=not args.no_ib
        ))


if __name__ == '__main__':
    main()
