#!/usr/bin/env python3
"""
FIXED Test script to see what option data IS available from IB.

Changes from original:
1. Dynamically finds ATM strike (avoids hardcoded 620).
2. Aggregates expirations from ALL exchanges (fixes chains[0] bug).
3. Qualifies contracts in Test 4 before requesting data.
4. Tries both TWS (7497) and Gateway (4002) ports.
"""

import datetime
from ib_async import IB, Contract, Option, Stock

def test_option_data_availability():
    """Test what option data is available from IB."""

    print("=" * 80)
    print("TESTING AVAILABLE OPTION DATA FROM IB (FIXED)")
    print("=" * 80)
    print(f"Started at: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    # Configuration
    SYMBOL = 'QQQ'
    TARGET_DTE = 45
    
    ib = IB()
    
    # 1. Improved Connection Logic (Try TWS then Gateway)
    ports_to_try = [7497, 7496, 4002, 4001]
    connected = False
    
    for port in ports_to_try:
        try:
            print(f"Attempting connection on port {port}...")
            ib.connect('127.0.0.1', port, clientId=1)
            print(f"✓ Connected to IB on port {port}")
            connected = True
            break
        except Exception:
            continue
            
    if not connected:
        print("✗ Failed to connect to TWS or IB Gateway.")
        return

    try:
        # Get Underlying Price First (for dynamic strike selection)
        stock = Stock(SYMBOL, 'SMART', 'USD')
        ib.qualifyContracts(stock)
        
        print(f"Fetching current price for {SYMBOL}...")
        stock_ticker = ib.reqTickers(stock)[0]
        
        # Fallback if market is closed and no last price
        current_price = stock_ticker.marketPrice()
        if not current_price or str(current_price) == 'nan':
            current_price = stock_ticker.close if stock_ticker.close else 0
            
        print(f"  Current {SYMBOL} Price: ${current_price:.2f}")

        if current_price == 0:
            print("  ✗ Could not determine stock price. Exiting.")
            return

        # 2. FIX: Aggregate chains from all exchanges
        print(f"\nFetching option chains for {SYMBOL}...")
        chains = ib.reqSecDefOptParams(
            stock.symbol, '', stock.secType, stock.conId
        )

        if not chains:
            print("  ✗ No option chains found (check permissions/symbol)")
            return

        # Collect all valid expirations into a set to avoid duplicates
        all_expirations = set()
        for chain in chains:
            for exp in chain.expirations:
                all_expirations.add(exp)
        
        sorted_expirations = sorted(list(all_expirations))

        # Find closest expiry to target DTE
        now = datetime.datetime.now()
        target_date = now + datetime.timedelta(days=TARGET_DTE)
        
        closest_expiry = None
        min_diff = float('inf')

        for exp in sorted_expirations:
            try:
                # Handle YYYYMMDD format safely
                exp_clean = exp.replace('-', '') 
                exp_date = datetime.datetime.strptime(exp_clean, '%Y%m%d')
                diff = abs((exp_date - target_date).days)

                if diff < min_diff:
                    min_diff = diff
                    closest_expiry = exp_clean
            except ValueError:
                continue
        
        # 3. FIX: Select ATM Strike dynamically
        # Round current price to nearest 5 or 1 (simple logic)
        atm_strike = round(current_price)
        
        print(f"  Target: {TARGET_DTE} DTE | Closest Expiry: {closest_expiry}")
        print(f"  Target Strike (ATM): {atm_strike}")

        print("-" * 80)

        # Test 1: Get current option data (market snapshot)
        print("\n1. TESTING CURRENT OPTION DATA (Market Snapshot)")
        print("-" * 80)

        for right, name in [('C', 'CALL'), ('P', 'PUT')]:
            try:
                # Create contract
                option = Option(
                    symbol=SYMBOL,
                    lastTradeDateOrContractMonth=closest_expiry,
                    strike=atm_strike,
                    right=right,
                    exchange='SMART'
                )

                # FIX: Qualify allows us to see if this specific combo exists
                qualified = ib.qualifyContracts(option)
                if not qualified:
                    # If exact ATM doesn't exist, try to find one nearby? 
                    # For simplicity, we just report failure here, but real code would search available strikes.
                    print(f"  ✗ Could not qualify {name} at strike {atm_strike}. (Strike might not exist)")
                    continue

                option_contract = qualified[0]

                # Get current market data
                ticker = ib.reqTickers(option_contract)[0]
                
                # Check delay status
                data_type = "Real-Time" if ticker.marketDataType == 1 else "Frozen/Delayed"

                print(f"\n  {name} Option (ConId: {option_contract.conId}) [{data_type}]:")
                print(f"    Bid: ${ticker.bid:.2f}" if ticker.bid else "    Bid: N/A")
                print(f"    Ask: ${ticker.ask:.2f}" if ticker.ask else "    Ask: N/A")
                print(f"    Last: ${ticker.last:.2f}" if ticker.last else "    Last: N/A")
                
                # Get Greeks if available
                if ticker.modelGreeks:
                    greeks = ticker.modelGreeks
                    print(f"    IV: {greeks.impliedVol:.4f}" if greeks.impliedVol else "    IV: N/A")
                    print(f"    Delta: {greeks.delta:.4f}" if greeks.delta else "    Delta: N/A")
                else:
                    print("    Greeks: N/A (requires live data/subscriptions)")

            except Exception as e:
                print(f"  ✗ Error getting {name} data: {e}")

        # Test 2: Get historical data for underlying stock
        print("\n\n2. TESTING HISTORICAL DATA FOR UNDERLYING STOCK")
        print("-" * 80)
        # ... (Test 2 code remains mostly same, it was fine) ...
        try:
            print("Fetching 1 week of daily bars for QQQ stock...")
            bars = ib.reqHistoricalData(
                stock, '', '1 W', '1 day', 'TRADES', True, 1
            )
            if bars:
                print(f"  ✓ Received {len(bars)} bars")
                print(f"    Last Close: {bars[-1].close}")
            else:
                print("  ✗ No bars received")
        except Exception as e:
            print(f"  Error: {e}")

        # Test 4: Option Chain Snapshot (Fixed)
        print("\n\n4. TESTING OPTION CHAIN SNAPSHOT (FIXED)")
        print("-" * 80)

        try:
            # We already have chains, let's use the 'strikes' from the first valid chain 
            # OR better, aggregate strikes like we did expirations
            
            # Simple aggregation of strikes
            all_strikes = set()
            for chain in chains:
                for s in chain.strikes:
                    all_strikes.add(s)
            
            sorted_strikes = sorted(list(all_strikes))
            
            # Filter near current price
            nearby_strikes = [s for s in sorted_strikes if abs(s - current_price) < 5]
            nearby_strikes = nearby_strikes[:5] # Limit to 5

            print(f"  Testing {len(nearby_strikes)} strikes near ${current_price:.2f}...")

            for strike in nearby_strikes:
                for right in ['C', 'P']:
                    option = Option(
                        symbol=SYMBOL,
                        lastTradeDateOrContractMonth=closest_expiry,
                        strike=strike,
                        right=right,
                        exchange='SMART'
                    )

                    try:
                        # FIX: Qualify BEFORE requesting tickers
                        qualified_opts = ib.qualifyContracts(option)
                        if not qualified_opts:
                            continue
                            
                        ticker = ib.reqTickers(qualified_opts[0])[0]
                        
                        price = ticker.marketPrice()
                        if price and str(price) != 'nan':
                            option_type = "CALL" if right == 'C' else "PUT "
                            iv_str = "N/A"
                            if ticker.modelGreeks and ticker.modelGreeks.impliedVol:
                                iv_str = f"{ticker.modelGreeks.impliedVol:.4f}"
                                
                            print(f"    ${strike} {option_type}: ${price:.2f} (IV: {iv_str})")
                    except Exception as e:
                        pass # Squelch errors for cleaner output in loop

        except Exception as e:
            print(f"  ✗ Error fetching option chain: {e}")

    finally:
        if ib.isConnected():
            ib.disconnect()
            print("\n✓ Disconnected")

if __name__ == '__main__':
    test_option_data_availability()