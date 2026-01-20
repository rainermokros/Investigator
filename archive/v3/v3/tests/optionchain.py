import asyncio
import datetime
from ib_async import *

def main():
    # 1. Connect to IB
    # Adjust port as needed: 7497 for TWS, 4001 for IB Gateway (Live), 4002 (Paper)
    port = 4002 
    client_id = 1323
     
    print(f"Connecting to IB on port {port}...")
    ib = IB()
    try:
        ib.connect('127.0.0.1', port, clientId=client_id)
    except Exception as e:
        print(f"Error connecting: {e}")
        print("Please ensure TWS or IB Gateway is running and API connections are enabled.")
        return

    print("Connected!")

    # 2. Get the actual SPY asset price
    spy = Stock('SPY', 'SMART', 'USD')
    ib.qualifyContracts(spy)
    
    print("Fetching current SPY market price...")
    # reqTickers requests a snapshot of market data
    [spy_ticker] = ib.reqTickers(spy)
    
    current_price = spy_ticker.marketPrice()
    
    # Handle cases where market data might be delayed or unavailable
    if current_price != current_price: # Check for NaN
        # Fallback to close if market is closed and no live price
        if spy_ticker.close and spy_ticker.close > 0:
            current_price = spy_ticker.close
            print(f"Market appears closed. Using closing price: ${current_price:.2f}")
        else:
            print("Error: Could not fetch a valid price for SPY. Ensure you have market data subscriptions.")
            ib.disconnect()
            return
    else:
        print(f"Current SPY Price: ${current_price:.2f}")

    # 3. Find the Option Chain
    print("Requesting option chains (this may take a moment)...")
    chains = ib.reqSecDefOptParams(spy.symbol, '', spy.secType, spy.conId)
    
    if not chains:
        print("Error: No option chains found.")
        ib.disconnect()
        return

    # Filter for SMART exchange AND standard multiplier '100'
    smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']
    
    if not smart_chains:
        print("Error: No standard (multiplier=100) option chains found on SMART.")
        ib.disconnect()
        return

    # 4. Find the nearest DTE to 45 days
    target_dte = 45
    today = datetime.date.today()
    print(f"Targeting expiration with DTE closest to: {target_dte} days")

    # Collect all unique expirations from the SMART chains
    all_expirations = set()
    for chain in smart_chains:
        for exp in chain.expirations:
            all_expirations.add(exp)
            
    if not all_expirations:
        print("Error: No expirations found in SMART chains.")
        ib.disconnect()
        return

    candidates = []
    for exp_str in all_expirations:
        exp_date = datetime.datetime.strptime(exp_str, '%Y%m%d').date()
        dte = (exp_date - today).days
        diff = abs(dte - target_dte)
        if dte >= 0:
            candidates.append((exp_str, dte, diff))

    candidates.sort(key=lambda x: x[2])

    if not candidates:
        print("Error: No valid future expirations found.")
        ib.disconnect()
        return

    print("\nTop 3 Expiration Candidates found:")
    for i, (exp, dte, diff) in enumerate(candidates[:3]):
        print(f"  {i+1}. Date: {exp} | DTE: {dte} days | Diff from 45: {diff}")

    closest_expiration_str = candidates[0][0]
    closest_dte = candidates[0][1]
    
    print(f"\nSELECTED Expiration: {closest_expiration_str} (DTE: {closest_dte} days)")

    # 5. Find the ATM strike based on actual price
    available_strikes = set()
    strike_to_class = {}

    for chain in smart_chains:
        if closest_expiration_str in chain.expirations:
            for s in chain.strikes:
                available_strikes.add(s)
                # Map strike to trading class to help validation later
                if s not in strike_to_class or chain.tradingClass == 'SPY':
                    strike_to_class[s] = chain.tradingClass
            
    if not available_strikes:
        print(f"Error: No strikes found for expiration {closest_expiration_str}")
        ib.disconnect()
        return

    atm_strike = min(available_strikes, key=lambda x: abs(x - current_price))
    print(f"ATM Strike: {atm_strike}")

    # 6. Filter strikes: Select ONLY the nearest valid strike +/- 3% from ATM
    # This targets strikes roughly 3% OTM/ITM relative to the ATM strike
    target_up = atm_strike * 1.015
    target_down = atm_strike * 0.985
    
    strike_up = min(available_strikes, key=lambda x: abs(x - target_up))
    strike_down = min(available_strikes, key=lambda x: abs(x - target_down))
    
    selected_strikes = sorted(list(set([strike_down, strike_up])))
    
    print(f"Selected strikes +/- 3% from ATM ({atm_strike}): {selected_strikes} (Targets: {target_down:.2f}, {target_up:.2f})")

    # 7. Validate Strikes
    def error_handler(reqId, errorCode, errorString, contract):
        if errorCode == 200:
            return 
        pass

    ib.errorEvent += error_handler
    
    print("Validating contracts...")
    valid_contracts = []

    for strike in selected_strikes:
        try:
            t_class = strike_to_class.get(strike, '')
            
            c_contract = Option('SPY', closest_expiration_str, strike, 'C', 'SMART', tradingClass=t_class)
            p_contract = Option('SPY', closest_expiration_str, strike, 'P', 'SMART', tradingClass=t_class)
            
            qualified = ib.qualifyContracts(c_contract, p_contract)
            
            # Ensure we have valid objects and no Nones
            if len(qualified) == 2 and all(c is not None for c in qualified):
                valid_contracts.extend(qualified)
        except Exception:
            continue

    ib.errorEvent -= error_handler

    # Final safety filter to remove any accidentally included NoneTypes
    valid_contracts = [c for c in valid_contracts if c is not None]

    if not valid_contracts:
        print("Error: No valid contracts found after validation.")
        ib.disconnect()
        return

    # 8. Request Market Data and Deltas
    print("\nRequesting market data for valid options...")
    
    try:
        tickers = ib.reqTickers(*valid_contracts)
    except Exception as e:
        print(f"Error requesting tickers: {e}")
        ib.disconnect()
        return
    
    print("\n" + "="*80)
    print(f"{'Type':<5} | {'Strike':<8} | {'Bid':<8} | {'Ask':<8} | {'Last':<8} | {'Delta':<8} | {'Gamma':<8}")
    print("="*80)

    for ticker in tickers:
        contract = ticker.contract
        strike = contract.strike
        right = contract.right
        
        delta = "N/A"
        gamma = "N/A"
        
        if ticker.modelGreeks:
            delta = f"{ticker.modelGreeks.delta:.4f}"
            gamma = f"{ticker.modelGreeks.gamma:.4f}"
        
        bid = f"{ticker.bid:.2f}" if ticker.bid else "N/A"
        ask = f"{ticker.ask:.2f}" if ticker.ask else "N/A"
        last = f"{ticker.last:.2f}" if ticker.last else "N/A"

        print(f"{right:<5} | {strike:<8} | {bid:<8} | {ask:<8} | {last:<8} | {delta:<8} | {gamma:<8}")

    print("="*80)
    print("Done.")
    ib.disconnect()

if __name__ == '__main__':
    main()