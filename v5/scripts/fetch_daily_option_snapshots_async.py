#!/usr/bin/env python3
"""
V5 Daily Option Chain Snapshot Fetcher - OPTIMIZED ASYNC VERSION

⚠️  DEPRECATED - Use the main V5 script instead

**Status:** EXPERIMENTAL - Not integrated with production pipeline

**Active Script:** v5/scripts/fetch_daily_option_snapshots.py

**Reason for Deprecation:**
- This version uses Delta Lake (experimental for this use case)
- Not integrated with job coordination system
- Main V5 script is better tested and documented

**When to use this version:**
- If you want Delta Lake storage for ML workloads
- For experimental parallel processing
- NOT for production trading

**Documentation:** See SNAPSHOT_SCRIPTS_ARCHITECTURE.md

---

Legacy documentation below (for reference only):

Runs once per day (e.g., 9:40 AM ET) to capture option chains with:
- Async/parallel fetching across symbols (SPY, QQQ, IWM)
- Parallel market data requests within each symbol
- Delta Lake storage (no SQLite)
- Full error handling and retries

Performance improvements:
- OLD: ~3 minutes (serial with delays)
- NEW: ~30-45 seconds (parallel, no artificial delays)

Data stored in Delta Lake option_snapshots table.
"""

import asyncio
import datetime
import sys
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from ib_async import IB, Stock, Option

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v5.utils.nyse_calendar import is_trading_day, should_skip_today, wait_until_market_open
from v5.config.constants import DELTA_TABLES
from v5.utils.delta_writer import OptionSnapshotsWriter
import polars as pl

# =============================================================================
# Configuration
# =============================================================================

CLIENT_ID = 101
PORT = 4002
TARGET_DTE = 45
TARGET_SYMBOLS = ['SPY', 'QQQ', 'IWM']

# Parallel processing
MAX_PARALLEL_REQUESTS = 10  # Max concurrent market data requests per symbol
MAX_PARALLEL_SYMBOLS = 3     # Process all 3 symbols in parallel

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY = 1.0  # seconds

# =============================================================================
# Logging
# =============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# Async Option Chain Fetcher
# =============================================================================

class AsyncOptionChainFetcher:
    """
    Async option chain fetcher with parallel processing.

    Features:
    - Process multiple symbols in parallel
    - Fetch market data for multiple contracts in parallel
    - Write to Delta Lake (not SQLite)
    - Comprehensive error handling
    """

    def __init__(self, ib: IB):
        """
        Initialize async fetcher.

        Args:
            ib: Connected IB instance
        """
        self.ib = ib
        self.writer = OptionSnapshotsWriter()

    async def get_existing_contracts(self, snapshot_date: str) -> Set[tuple]:
        """
        Query Delta Lake for existing contracts (avoid duplicates).

        Args:
            snapshot_date: Snapshot date (YYYY-MM-DD)

        Returns:
            Set of (symbol, expiration, strike, right) tuples
        """
        try:
            dt = DELTA_TABLES["option_snapshots"]
            if not (dt / "_delta_log").exists():
                return set()

            import deltalake as dl
            table = dl.DeltaTable(str(dt))

            # Read existing contracts for this date
            existing_df = pl.from_pandas(
                table.to_pandas(filters=f"snapshot_date = '{snapshot_date}'")
            )

            if existing_df.is_empty():
                return set()

            # Build set of contract keys
            existing = set()
            for row in existing_df.iter_rows(named=True):
                existing.add((
                    row['symbol'],
                    int(row['expiration_date'].strftime('%Y%m%d')),
                    row['strike'],
                    row['right']
                ))

            logger.info(f"Found {len(existing)} existing contracts for {snapshot_date}")
            return existing

        except Exception as e:
            logger.warning(f"Error reading existing contracts: {e}")
            return set()

    async def fetch_symbol_data(
        self,
        symbol: str,
        existing_contracts: Set[tuple]
    ) -> List[Dict[str, Any]]:
        """
        Fetch option chain data for a single symbol (async).

        Args:
            symbol: Symbol to fetch (SPY, QQQ, IWM)
            existing_contracts: Set of existing contracts to skip

        Returns:
            List of option data dictionaries
        """
        logger.info(f"{'='*80}")
        logger.info(f"Fetching {symbol}")
        logger.info(f"{'='*80}")

        try:
            # 1. Get current price
            stock = Stock(symbol, 'SMART', 'USD')
            await self.ib.qualifyContractsAsync(stock)

            logger.info(f"Fetching {symbol} price...")
            stock_tickers = await self.ib.reqTickersAsync(stock)

            if not stock_tickers:
                logger.error(f"No price data for {symbol}")
                return []

            stock_ticker = stock_tickers[0]
            current_price = (
                stock_ticker.close or
                stock_ticker.marketPrice or
                ((stock_ticker.bid + stock_ticker.ask) / 2 if stock_ticker.bid and stock_ticker.ask else None)
            )

            if not current_price:
                logger.error(f"Could not get price for {symbol}")
                return []

            logger.info(f"{symbol} price: ${current_price:.2f}")

            # 2. Get option chains
            chains = await self.ib.reqSecDefOptParamsAsync(stock.symbol, '', stock.secType, stock.conId)

            if not chains:
                logger.error(f"No option chains for {symbol}")
                return []

            smart_chains = [c for c in chains if c.exchange == 'SMART' and c.multiplier == '100']

            # 3. Find best expiration
            today = datetime.date.today()
            all_expirations = set()

            for chain in smart_chains:
                all_expirations.update(chain.expirations)

            candidates = []
            for exp_str in all_expirations:
                try:
                    exp_date = datetime.datetime.strptime(exp_str, '%Y%m%d').date()
                    dte = (exp_date - today).days
                    diff = abs(dte - TARGET_DTE)
                    if dte >= 0:
                        strikes_for_exp = set()
                        for chain in smart_chains:
                            if exp_str in chain.expirations:
                                strikes_for_exp.update(chain.strikes)

                        if len(strikes_for_exp) >= 20:
                            candidates.append((exp_str, dte, diff, len(strikes_for_exp)))
                except:
                    continue

            candidates.sort(key=lambda x: (x[2], -x[3]))

            if not candidates:
                logger.error(f"No valid expirations for {symbol}")
                return []

            best_exp = candidates[0][0]
            best_dte = candidates[0][1]

            logger.info(f"Selected expiration: {best_exp} (DTE: {best_dte})")

            # 4. Get strikes (ATM ±3 indexes)
            available_strikes = set()
            for chain in smart_chains:
                if best_exp in chain.expirations:
                    available_strikes.update(chain.strikes)

            available_strikes = sorted(available_strikes)

            # Find ATM strike index
            atm_idx = min(range(len(available_strikes)),
                          key=lambda i: abs(available_strikes[i] - current_price))

            # Select ATM ±3 indexes (7 strikes total)
            index_range = 3
            min_idx = max(0, atm_idx - index_range)
            max_idx = min(len(available_strikes) - 1, atm_idx + index_range)

            selected_strikes = available_strikes[min_idx:max_idx + 1]

            logger.info(f"Selected {len(selected_strikes)} strikes (ATM ±{index_range} indexes)")
            logger.info(f"Range: ${selected_strikes[0]} - ${selected_strikes[-1]}")

            # 5. Create contracts
            contracts = []
            for strike in selected_strikes:
                for right in ['C', 'P']:
                    contracts.append(Option(symbol, best_exp, strike, right, 'SMART'))

            logger.info(f"Qualifying {len(contracts)} contracts...")

            # 6. Qualify contracts (in batches)
            qualified = []
            batch_size = 50

            for i in range(0, len(contracts), batch_size):
                batch = contracts[i:i+batch_size]
                try:
                    batch_qualified = await self.ib.qualifyContractsAsync(*batch)
                    batch_qualified = [c for c in batch_qualified if c is not None]
                    qualified.extend(batch_qualified)
                    logger.info(f"  Qualified batch {i//batch_size + 1}: {len(batch_qualified)}/{len(batch)}")
                except Exception as e:
                    logger.error(f"Error qualifying batch {i//batch_size + 1}: {e}")
                    continue

            if not qualified:
                logger.error(f"No qualified contracts for {symbol}")
                return []

            logger.info(f"✓ Qualified {len(qualified)} contracts")

            # 7. Fetch market data in PARALLEL (key optimization!)
            logger.info(f"Fetching market data (parallel, max {MAX_PARALLEL_REQUESTS} at a time)...")

            option_data = await self._fetch_market_data_parallel(
                qualified,
                symbol,
                best_exp,
                best_dte,
                existing_contracts
            )

            logger.info(f"✓ Captured {len(option_data)} options for {symbol}")
            return option_data

        except Exception as e:
            logger.error(f"Error fetching {symbol}: {e}", exc_info=True)
            return []

    async def _fetch_market_data_parallel(
        self,
        contracts: List,
        symbol: str,
        expiration: str,
        dte: int,
        existing_contracts: Set[tuple]
    ) -> List[Dict[str, Any]]:
        """
        Fetch market data for multiple contracts in parallel.

        Args:
            contracts: List of qualified Option contracts
            symbol: Underlying symbol
            expiration: Expiration string
            dte: Days to expiration
            existing_contracts: Set of existing contracts to skip

        Returns:
            List of option data dictionaries
        """
        semaphore = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)

        async def fetch_with_semaphore(contract):
            """Fetch single contract with semaphore limiting."""
            async with semaphore:
                return await self._fetch_single_contract(contract, symbol, expiration, dte, existing_contracts)

        # Fetch all contracts in parallel
        tasks = [fetch_with_semaphore(c) for c in contracts]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out failures and None results
        option_data = []
        for result in results:
            if isinstance(result, Exception):
                continue
            if result is not None:
                option_data.append(result)

        return option_data

    async def _fetch_single_contract(
        self,
        contract,
        symbol: str,
        expiration: str,
        dte: int,
        existing_contracts: Set[tuple]
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch market data for a single contract with retry logic.

        Args:
            contract: Option contract
            symbol: Underlying symbol
            expiration: Expiration string
            dte: Days to expiration
            existing_contracts: Set to check for duplicates

        Returns:
            Option data dict or None if failed
        """
        # Check if already exists
        right_str = 'CALL' if contract.right == 'C' else 'PUT'
        contract_key = (symbol, int(expiration), contract.strike, right_str)

        if contract_key in existing_contracts:
            return None

        # Retry logic
        for attempt in range(MAX_RETRIES):
            try:
                tickers = await self.ib.reqTickersAsync(contract)

                if not tickers or len(tickers) == 0:
                    return None

                ticker = tickers[0]

                # Check for Greeks
                if not hasattr(ticker, 'modelGreeks') or not ticker.modelGreeks:
                    return None

                greeks = ticker.modelGreeks
                bid = ticker.bid
                ask = ticker.ask
                mid = (bid + ask) / 2 if (bid and ask) else None

                return {
                    'snapshot_date': datetime.date.today().isoformat(),
                    'snapshot_timestamp': datetime.datetime.now(),
                    'symbol': symbol,
                    'conid': contract.conId,
                    'expiration_date': datetime.datetime.strptime(expiration, '%Y%m%d').date(),
                    'dte': dte,
                    'strike': contract.strike,
                    'right': right_str,
                    'exchange': 'SMART',
                    'currency': 'USD',
                    'bid': bid,
                    'ask': ask,
                    'mid': mid,
                    'last': ticker.last,
                    'volume': ticker.volume,
                    'open_interest': ticker.openInterest if hasattr(ticker, 'openInterest') else 0,
                    'delta': greeks.delta,
                    'gamma': greeks.gamma,
                    'theta': greeks.theta,
                    'vega': greeks.vega,
                    'implied_volatility': greeks.impliedVol if hasattr(greeks, 'impliedVol') else 0.0,
                    'batch_id': f"async_fetch_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
                }

            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY * (2 ** attempt)
                    await asyncio.sleep(delay)
                else:
                    logger.debug(f"Failed to fetch {symbol} {contract.strike} {contract.right}: {e}")
                    return None

        return None

    async def fetch_all_symbols(self, symbols: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch option chains for all symbols in parallel.

        Args:
            symbols: List of symbols to fetch

        Returns:
            Combined list of option data from all symbols
        """
        existing_contracts = await self.get_existing_contracts(datetime.date.today().isoformat())

        # Fetch all symbols in parallel
        tasks = [self.fetch_symbol_data(s, existing_contracts) for s in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Combine results
        all_data = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Error fetching {symbols[i]}: {result}")
                continue
            if result:
                all_data.extend(result)

        return all_data

    def save_to_delta_lake(self, option_data: List[Dict[str, Any]]) -> int:
        """
        Save option data to Delta Lake.

        Args:
            option_data: List of option data dictionaries

        Returns:
            Number of rows saved
        """
        if not option_data:
            return 0

        try:
            # Convert to Polars DataFrame
            df = pl.DataFrame(option_data)

            # Write to Delta Lake
            rows_written = self.writer.write(df, mode="append", dedup_columns=["snapshot_date", "symbol", "expiration_date", "strike", "right"])

            logger.info(f"✓ Saved {rows_written} rows to Delta Lake")
            return rows_written

        except Exception as e:
            logger.error(f"Error saving to Delta Lake: {e}", exc_info=True)
            return 0


# =============================================================================
# Main
# =============================================================================

async def main_async():
    """Async main function."""
    logger.info("="*80)
    logger.info("V5 DAILY OPTION SNAPSHOT FETCHER - ASYNC VERSION")
    logger.info(f"Port: {PORT} | Client ID: {CLIENT_ID}")
    logger.info(f"Target DTE: {TARGET_DTE}")
    logger.info(f"Symbols: {', '.join(TARGET_SYMBOLS)}")
    logger.info(f"Max parallel requests: {MAX_PARALLEL_REQUESTS}")
    logger.info("="*80)

    # Check if today is a trading day
    should_skip, skip_reason = should_skip_today()
    if should_skip:
        logger.warning(f"SKIP: {skip_reason}")
        return 0

    # Wait until 9:40 AM ET
    logger.info("Waiting until 9:40 AM ET...")
    wait_time = wait_until_market_open(9, 40)
    if wait_time.total_seconds() > 0:
        import time as time_module
        wait_seconds = int(wait_time.total_seconds())
        wait_minutes = wait_seconds // 60
        logger.info(f"Waiting {wait_minutes} minutes...")
        time_module.sleep(wait_seconds)

    # Connect to IB
    ib = IB()
    try:
        await ib.connectAsync('127.0.0.1', PORT, clientId=CLIENT_ID)
        logger.info("✓ Connected to IB")
    except Exception as e:
        logger.error(f"❌ Error connecting: {e}")
        return 1

    try:
        # Create fetcher
        fetcher = AsyncOptionChainFetcher(ib)

        # Fetch all symbols in parallel (KEY OPTIMIZATION!)
        start_time = datetime.datetime.now()
        option_data = await fetcher.fetch_all_symbols(TARGET_SYMBOLS)
        elapsed = (datetime.datetime.now() - start_time).total_seconds()

        logger.info(f"✓ Fetched {len(option_data)} contracts in {elapsed:.1f}s")

        # Save to Delta Lake
        inserted = fetcher.save_to_delta_lake(option_data)

        if inserted == 0:
            logger.error("❌ No data saved")
            return 1

        # Health check
        MIN_TOTAL = 24  # Minimum viable data
        if inserted < MIN_TOTAL:
            logger.error(f"❌ Health check failed: Only {inserted} contracts (need {MIN_TOTAL})")
            return 1

        logger.info(f"✓ SUCCESS: Captured {inserted} contracts")
        logger.info(f"✓ Performance: {elapsed:.1f}s (was ~180s serial)")
        logger.info("DONE")
        return 0

    finally:
        ib.disconnect()
        logger.info("✓ Disconnected from IB")


def main():
    """Entry point."""
    try:
        return asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("Interrupted")
        return 1
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
