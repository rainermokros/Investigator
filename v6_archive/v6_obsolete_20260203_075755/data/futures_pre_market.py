"""
Futures Pre-Market Data Fetcher Module

Provides pre-market futures data collection for ES, NQ, RTY futures.
Fetches current prices, previous close, calculates 5-day MA and % change.
Stores in Delta Lake futures_snapshots table.

Purpose: Provide early signals about market direction before ETFs open at 9:30 AM ET.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

import polars as pl
from deltalake import DeltaTable
from ib_async import Contract
from loguru import logger

from v6.config.futures_config import FuturesConfig, FuturesContract
from v6.utils.ib_connection import IBConnectionManager


@dataclass
class PreMarketData:
    """
    Pre-market futures data for dashboard display.

    Attributes:
        symbol: Futures symbol (ES, NQ, RTY)
        current_price: Current futures price
        previous_close: Previous close price (4pm ET)
        pct_change: Percentage change from previous close
        ma_5day: 5-day moving average
        timestamp: Data timestamp
    """
    symbol: str
    current_price: float
    previous_close: float
    pct_change: float
    ma_5day: Optional[float]
    timestamp: datetime


class PreMarketFetcher:
    """
    Fetch pre-market futures data for ES, NQ, RTY.

    Fetches current prices from IB, retrieves previous close from Delta Lake,
    calculates 5-day moving average and percentage change.

    Attributes:
        config: Futures configuration
        ib_conn: IB connection manager
        table_path: Path to Delta Lake futures_snapshots table
    """

    def __init__(
        self,
        config: Optional[FuturesConfig] = None,
        table_path: str = "data/lake/futures_snapshots"
    ):
        """
        Initialize pre-market fetcher.

        Args:
            config: Futures configuration (uses default if None)
            table_path: Path to Delta Lake futures_snapshots table
        """
        self.config = config or FuturesConfig()
        self.ib_conn = IBConnectionManager(
            host=self.config.connection.ib_host,
            port=self.config.connection.ib_port,
            client_id=self.config.connection.ib_client_id
        )
        self.table_path = Path(table_path)

        # Verify table exists
        if not DeltaTable.is_deltatable(str(self.table_path)):
            logger.warning(f"Delta Lake table not found: {self.table_path}")

        logger.info(f"✓ PreMarketFetcher initialized for symbols: {self.config.enabled_symbols}")

    async def fetch_pre_market_prices(self) -> Dict[str, float]:
        """
        Fetch current pre-market prices for ES, NQ, RTY.

        Args:
            None

        Returns:
            dict: Symbol to current price mapping
        """
        prices = {}

        await self.ib_conn.ensure_connected()

        for symbol in self.config.enabled_symbols:
            try:
                # Get contract specification
                contract_spec = self.config.get_contract(symbol)

                # Create IB contract
                contract = Contract(
                    secType=contract_spec.secType,
                    symbol=contract_spec.symbol,
                    exchange=contract_spec.exchange,
                    currency=contract_spec.currency
                )

                # For continuous futures, leave expiry empty
                if self.config.continuous_futures:
                    contract.lastTradeDateOrContractMonth = ""

                # Qualify contract
                qualified_contracts = await self.ib_conn.ib.qualifyContractsAsync(contract)
                if not qualified_contracts:
                    logger.error(f"Failed to qualify contract for {symbol}")
                    continue

                contract = qualified_contracts[0]

                # Request market data (snapshot, not subscription)
                self.ib_conn.ib.reqMktData(contract, "", False, True)

                # Wait a moment for data to arrive
                await asyncio.sleep(0.5)

                # Get ticker
                ticker = self.ib_conn.ib.ticker(contract)

                if ticker and ticker.last:
                    prices[symbol] = ticker.last
                    logger.info(f"✓ {symbol}: {ticker.last}")
                else:
                    logger.warning(f"No price data for {symbol}")

                # Cancel market data
                self.ib_conn.ib.cancelMktData(contract)

            except Exception as e:
                logger.error(f"Error fetching price for {symbol}: {e}")

        return prices

    async def fetch_historical_close(self) -> Dict[str, float]:
        """
        Fetch previous close prices (4pm ET) for ES, NQ, RTY.

        Reads from Delta Lake futures_snapshots table to find the last
        snapshot from the previous trading day around 4pm ET.

        Args:
            None

        Returns:
            dict: Symbol to previous close price mapping
        """
        closes = {}

        if not DeltaTable.is_deltatable(str(self.table_path)):
            logger.warning("Delta Lake table not found, cannot fetch historical close")
            return closes

        try:
            # Read data from Delta Lake
            dt = DeltaTable(str(self.table_path))
            df = pl.from_pandas(dt.to_pandas())

            if df.is_empty():
                logger.warning("No data in futures_snapshots table")
                return closes

            # Get previous trading day (yesterday or last weekday)
            today = datetime.now().date()
            yesterday = today - timedelta(days=1)

            # Find last snapshot before today's market open (9:30 AM ET)
            # Look for data from yesterday around 4pm ET
            for symbol in self.config.enabled_symbols:
                try:
                    # Filter by symbol
                    symbol_df = df.filter(
                        (pl.col("symbol") == symbol) &
                        (pl.col("timestamp") >= datetime.combine(yesterday, datetime.min.time())) &
                        (pl.col("timestamp") < datetime.combine(today, datetime.min.time()))
                    )

                    if symbol_df.is_empty():
                        logger.warning(f"No historical data found for {symbol}")
                        continue

                    # Get last snapshot of the day (closest to 4pm ET)
                    last_row = symbol_df.sort("timestamp", descending=True).row(0, named=True)
                    closes[symbol] = last_row["last"]
                    logger.info(f"✓ {symbol} previous close: {closes[symbol]}")

                except Exception as e:
                    logger.error(f"Error fetching historical close for {symbol}: {e}")

        except Exception as e:
            logger.error(f"Error reading historical data: {e}")

        return closes

    async def calculate_5day_ma(self, symbol: str) -> Optional[float]:
        """
        Calculate 5-day moving average for a futures symbol.

        Reads last 5 days of close prices from Delta Lake and calculates MA.

        Args:
            symbol: Futures symbol (ES, NQ, RTY)

        Returns:
            float: 5-day moving average or None if insufficient data
        """
        if not DeltaTable.is_deltatable(str(self.table_path)):
            return None

        try:
            # Read data from Delta Lake
            dt = DeltaTable(str(self.table_path))
            df = pl.from_pandas(dt.to_pandas())

            if df.is_empty():
                return None

            # Filter by symbol and last 5 days
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=7)  # 7 days to cover weekends

            symbol_df = df.filter(
                (pl.col("symbol") == symbol) &
                (pl.col("timestamp") >= datetime.combine(start_date, datetime.min.time()))
            )

            if symbol_df.is_empty():
                logger.warning(f"No data found for {symbol} 5-day MA calculation")
                return None

            # Get last snapshot of each day
            symbol_df = symbol_df.with_columns(
                pl.col("timestamp").dt.date().alias("date")
            )

            # Group by date and get last snapshot of each day
            daily_closes = symbol_df.group_by("date").agg(
                pl.col("last").last()
            ).sort("date", descending=True).head(5)

            if len(daily_closes) < 2:
                logger.warning(f"Insufficient data for {symbol} 5-day MA (need at least 2 days)")
                return None

            # Calculate MA
            ma_5day = daily_closes.select(pl.col("last").mean()).item()

            logger.info(f"✓ {symbol} 5-day MA: {ma_5day:.2f}")
            return ma_5day

        except Exception as e:
            logger.error(f"Error calculating 5-day MA for {symbol}: {e}")
            return None

    @staticmethod
    def calculate_pct_change(current: float, previous_close: float) -> float:
        """
        Calculate percentage change from previous close.

        Args:
            current: Current price
            previous_close: Previous close price

        Returns:
            float: Percentage change
        """
        if previous_close == 0:
            return 0.0

        pct_change = ((current - previous_close) / previous_close) * 100
        return round(pct_change, 2)

    async def fetch_all_pre_market_data(self) -> Dict[str, PreMarketData]:
        """
        Fetch all pre-market data for enabled symbols.

        Combines current prices, previous close, 5-day MA, and % change.

        Args:
            None

        Returns:
            dict: Symbol to PreMarketData mapping
        """
        logger.info("Fetching pre-market futures data...")

        # Fetch current prices
        current_prices = await self.fetch_pre_market_prices()

        # Fetch previous close
        previous_closes = await self.fetch_historical_close()

        # Calculate 5-day MA for each symbol
        ma_5day = {}
        for symbol in self.config.enabled_symbols:
            ma = await self.calculate_5day_ma(symbol)
            ma_5day[symbol] = ma

        # Combine into PreMarketData objects
        result = {}
        for symbol in self.config.enabled_symbols:
            if symbol not in current_prices:
                logger.warning(f"No current price for {symbol}")
                continue

            current = current_prices[symbol]
            previous = previous_closes.get(symbol, current)  # Default to current if no history
            pct_change = self.calculate_pct_change(current, previous)

            result[symbol] = PreMarketData(
                symbol=symbol,
                current_price=current,
                previous_close=previous,
                pct_change=pct_change,
                ma_5day=ma_5day.get(symbol),
                timestamp=datetime.now()
            )

        logger.info(f"✓ Fetched pre-market data for {len(result)} symbols")
        return result

    async def close(self):
        """Close IB connection."""
        await self.ib_conn.disconnect()
        logger.info("✓ PreMarketFetcher connection closed")
