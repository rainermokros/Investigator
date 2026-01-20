import asyncio
from ib_async import IB, Stock, util

async def on_ticker_update(ticker):
    """
    This is the callback function that runs whenever new data arrives.
    It is asynchronous, so you could even trigger other async tasks here 
    (like saving to a DB) without blocking the market data stream.
    """
    # We filter to ensure we have a last price or a bid/ask to display
    if ticker.last or (ticker.bid and ticker.ask):
        print(
            f"UPDATE {ticker.contract.symbol:<4} | "
            f"Last: {ticker.last:>8.2f} | "
            f"Bid: {ticker.bid:>8.2f} | "
            f"Ask: {ticker.ask:>8.2f} | "
            f"Vol: {ticker.volume}"
        )

async def main():
    ib = IB()
    
    # 1. CONNECT ASYNCHRONOUSLY
    # 7497 is the default TWS Paper Trading port. 
    # Use 7496 for Live, or 4001/4002 for Gateway.
    try:
        print("Connecting to TWS...")
        await ib.connectAsync('127.0.0.1', 4001, clientId=1323)
        print("Connected successfully.")
    except Exception as e:
        print(f"Could not connect: {e}")
        print("Make sure TWS is running and API connections are enabled.")
        return

    # 2. DEFINE CONTRACTS
    symbols = ['SPY', 'QQQ', 'IWM']
    contracts = [Stock(symbol, 'SMART', 'USD') for symbol in symbols]

    # 3. QUALIFY CONTRACTS (ASYNCHRONOUSLY)
    # This resolves the contract details with the server to ensure they are valid.
    print(f"Qualifying contracts: {symbols}...")
    contracts = await ib.qualifyContractsAsync(*contracts)
    print("Contracts qualified.")

    # 4. SUBSCRIBE TO MARKET DATA
    print("Requesting market data...")
    for contract in contracts:
        # reqMktData sends a request to TWS to start streaming top-of-book data
        ticker = ib.reqMktData(contract, '', False, False)
        
        # Attach our async callback to the 'updateEvent' of the ticker
        ticker.updateEvent += on_ticker_update

    print("---------------------------------------------------------")
    print("Streaming Data (Press Ctrl+C to stop)")
    print("---------------------------------------------------------")

    # 5. KEEP ALIVE WITHOUT SLEEP
    # Instead of while True: time.sleep(1), we create a Future that never completes.
    # This allows the asyncio event loop to run indefinitely, processing incoming
    # network packets and firing our 'on_ticker_update' event.
    try:
        await asyncio.get_running_loop().create_future()
    except asyncio.CancelledError:
        print("\nStopping...")
    finally:
        ib.disconnect()
        print("Disconnected.")

if __name__ == '__main__':
    try:
        # asyncio.run() manages the main event loop
        asyncio.run(main())
    except KeyboardInterrupt:
        pass