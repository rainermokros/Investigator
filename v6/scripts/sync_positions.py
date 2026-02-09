#!/usr/bin/env python3
"""
Position Sync Script - Sync IB positions to Delta Lake

Fetches current positions from IB Gateway and writes to Delta Lake.
This should run on a schedule (e.g., every 5 minutes) to keep position
data current for health checks and monitoring.

Usage:
    python scripts/sync_positions.py

The script will:
1. Connect to IB Gateway
2. Fetch all current option positions
3. Write to data/lake/position_updates Delta Lake table
4. Log summary of synced positions
"""

import asyncio
import sys
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict

import numpy as np
import polars as pl
from deltalake import DeltaTable, write_deltalake
from ib_async import IB
from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.config.client_id_registry import ClientIDRegistry

DELTA_PATH = "/home/bigballs/project/bot/v6/data/lake/position_updates"


async def fetch_ib_positions() -> List[Dict]:
    """
    Fetch current option positions from IB Gateway.

    Returns:
        List of position dictionaries
    """
    # Get client ID from registry
    registry = ClientIDRegistry()
    client_id = registry.get_client_id("sync_positions")

    ib = IB()
    try:
        logger.info("Connecting to IB Gateway...")
        await ib.connectAsync(
            host='127.0.0.1',
            port=4002,
            clientId=client_id,
            timeout=10
        )
        logger.success("✓ Connected to IB Gateway")

        # Wait for positions to be loaded
        await asyncio.sleep(0.5)

        # Get all positions directly
        positions = list(ib.positions())

        if not positions:
            logger.info("No positions found in IB account")
            ib.disconnect()
            return []

        # Filter and format option positions
        option_positions = []

        # First, collect all option contracts
        option_contracts = []
        for position in positions:
            if position.position == 0:
                continue  # Skip closed positions

            contract = position.contract
            if not hasattr(contract, 'right'):
                continue  # Skip non-options

            option_contracts.append({
                'contract': contract,
                'position': position.position,
                'avgCost': position.avgCost if position.avgCost else np.nan,
            })

        if not option_contracts:
            logger.info("No option positions found")
            ib.disconnect()
            return []

        # Request market data for all option contracts
        tickers = []
        for item in option_contracts:
            ticker = ib.reqMktData(item['contract'], "", False, False)
            tickers.append({
                'ticker': ticker,
                'contract': item['contract'],
                'position': item['position'],
                'avgCost': item['avgCost'],
            })

        # Wait for market data to populate (longer delay for options)
        await asyncio.sleep(3)

        # Fetch underlying prices for Black-Scholes fallback
        underlying_prices = {}
        symbols_to_fetch = set(item['contract'].symbol for item in tickers)

        for symbol in symbols_to_fetch:
            try:
                # Create a stock contract for the underlying
                from ib_async import Stock
                stock_contract = Stock(symbol, 'SMART', 'USD')
                # Qualify the contract first
                qualified = await ib.qualifyContractsAsync(stock_contract)
                if qualified:
                    stock_contract = qualified[0]
                    stock_ticker = ib.reqMktData(stock_contract, "", False, False)
                    await asyncio.sleep(1)
                    if stock_ticker.last and hasattr(stock_ticker.last, 'price') and stock_ticker.last.price:
                        underlying_prices[symbol] = float(stock_ticker.last.price)
                        logger.info(f"Got underlying price for {symbol}: {underlying_prices[symbol]}")
                    ib.cancelMktData(stock_contract)
            except Exception as e:
                logger.warning(f"Could not fetch underlying price for {symbol}: {e}")
                continue

        # If we couldn't get underlying prices from IB, try Delta Lake
        if not underlying_prices:
            logger.info("No underlying prices from IB, trying Delta Lake...")
            try:
                from deltalake import DeltaTable
                dt = DeltaTable('/home/bigballs/project/bot/v6/data/lake/futures_snapshots/')
                futures = pl.from_pandas(dt.to_pandas())
                # Map futures symbols to ETFs
                symbol_map = {'ES': 'SPY', 'NQ': 'QQQ', 'RTY': 'IWM'}
                for item in futures.sort('timestamp', descending=True).head(10).iter_rows(named=True):
                    if item['symbol'] in symbol_map and symbol_map[item['symbol']] not in underlying_prices:
                        etf_symbol = symbol_map[item['symbol']]
                        # Rough approximation: ETF price ≈ futures price / 10 (for SPY/QQQ) or direct (for IWM)
                        if item['symbol'] == 'RTY':
                            underlying_prices[etf_symbol] = item['last']
                        else:
                            underlying_prices[etf_symbol] = item['last'] / 10
                        logger.info(f"Got {etf_symbol} price from {item['symbol']} futures: {underlying_prices[etf_symbol]}")
            except Exception as e:
                logger.warning(f"Could not fetch underlying prices from Delta Lake: {e}")

        # Now format positions with market prices
        for item in tickers:
            ticker = item['ticker']
            contract = item['contract']
            pos_size = item['position']
            avg_cost = item['avgCost']

            # Get market price (midpoint of bid/ask, or last if bid/ask unavailable)
            market_price = np.nan
            price_source = "IB"

            if ticker.marketPrice() and ticker.marketPrice() > 0:
                market_price = float(ticker.marketPrice())
            elif ticker.last and hasattr(ticker.last, 'price') and ticker.last.price and ticker.last.price > 0:
                market_price = float(ticker.last.price)
            elif ticker.bid and ticker.ask and ticker.bid > 0 and ticker.ask > 0:
                market_price = (float(ticker.bid) + float(ticker.ask)) / 2
            else:
                # Fallback: Use simple Black-Scholes approximation for option price
                # This is a rough estimate for monitoring purposes only
                symbol = contract.symbol
                if symbol in underlying_prices and hasattr(contract, 'strike') and hasattr(contract, 'right'):
                    S = underlying_prices[symbol]  # Underlying price
                    K = float(contract.strike)     # Strike price
                    T = max(0.01, 30/365)          # Time to expiry (assume 30 days minimum)
                    r = 0.05                       # Risk-free rate
                    sigma = 0.20                   # Volatility (use default)

                    # Simple intrinsic value + minimal time value
                    intrinsic = max(0, S - K) if contract.right == 'C' else max(0, K - S)
                    time_value = S * sigma * np.sqrt(T) * 0.4  # Rough approximation

                    market_price = intrinsic + time_value
                    price_source = "BS"
                    logger.debug(f"Using BS pricing for {symbol} {contract.right} {K}: S={S}, price={market_price:.2f}")

            # Calculate market value and unrealized P&L
            multiplier = float(contract.multiplier) if hasattr(contract, 'multiplier') else 100
            market_value = market_price * pos_size * multiplier if not np.isnan(market_price) else np.nan
            avg_cost_value = avg_cost * pos_size * multiplier if not np.isnan(avg_cost) else np.nan
            unrealized_pnl = market_value - avg_cost_value if not np.isnan(market_value) and not np.isnan(avg_cost_value) else np.nan

            option_positions.append({
                'conid': contract.conId,
                'symbol': contract.symbol,
                'right': contract.right,
                'strike': contract.strike,
                'expiry': contract.lastTradeDateOrContractMonth,
                'position': pos_size,
                'market_price': market_price,
                'market_value': market_value,
                'average_cost': avg_cost,
                'unrealized_pnl': unrealized_pnl,
                'timestamp': datetime.now(),
                'date': date.today(),
            })

        # Cancel market data subscriptions
        for item in tickers:
            try:
                ib.cancelMktData(item['contract'])
            except:
                pass

        ib.disconnect()
        logger.success(f"✓ Fetched {len(option_positions)} positions from IB")
        return option_positions

    except Exception as e:
        logger.error(f"Failed to fetch positions from IB: {e}")
        raise


def write_positions_to_delta_lake(positions: List[Dict]) -> None:
    """
    Write positions to Delta Lake table.

    Args:
        positions: List of position dictionaries
    """
    if not positions:
        logger.info("No positions to write to Delta Lake")
        return

    # Create DataFrame
    df = pl.DataFrame(positions)

    # Write to Delta Lake (overwrite mode - we want current state)
    try:
        write_deltalake(
            DELTA_PATH,
            df,
            mode="overwrite",
        )
        logger.success(f"✓ Wrote {len(positions)} positions to {DELTA_PATH}")
    except Exception as e:
        logger.error(f"Failed to write positions to Delta Lake: {e}")
        raise


async def main():
    """
    Main entry point for position sync.
    """
    logger.info("=" * 80)
    logger.info("POSITION SYNC - IB Gateway → Delta Lake")
    logger.info("=" * 80)
    logger.info(f"Time: {datetime.now()}")
    logger.info("")

    try:
        # Fetch positions from IB
        positions = await fetch_ib_positions()

        # Write to Delta Lake
        write_positions_to_delta_lake(positions)

        # Summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("POSITION SYNC SUMMARY")
        logger.info("=" * 80)

        if positions:
            # Group by symbol
            by_symbol = {}
            for pos in positions:
                symbol = pos['symbol']
                if symbol not in by_symbol:
                    by_symbol[symbol] = []
                by_symbol[symbol].append(pos)

            for symbol, pos_list in by_symbol.items():
                logger.info(f"  {symbol}: {len(pos_list)} leg(s)")

            logger.success(f"✓ Successfully synced {len(positions)} positions")
        else:
            logger.info("  No positions to sync")

        return 0

    except Exception as e:
        logger.error(f"Position sync failed: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
