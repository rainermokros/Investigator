"""
V5 Caretaker Bot - IB Data Fetcher

Fetch real-time Greeks and market data from IB API for option positions.

This module bypasses V4's mock implementations and fetches live data directly
from IB API using contract IDs stored in V4 database.

Classes:
    IBDataFetcher: Fetch real-time Greeks from IB for option positions

Usage:
    from v5.caretaker.ib_data_fetcher import IBDataFetcher
    from v5.utils.ib_connection import IBConnectionManager

    ib_conn = IBConnectionManager()
    await ib_conn.connect()

    fetcher = IBDataFetcher(ib_conn)
    snapshot = await fetcher.fetch_live_position_data(strategy_id=123)
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from ib_async import IB, Option, Stock
from ib_async.contract import Contract

from v5.caretaker.models import LegData, PositionSnapshot
from v5.utils.ib_connection import IBConnectionManager

logger = logging.getLogger(__name__)

# =============================================================================
# Retry Configuration
# =============================================================================

MAX_RETRIES = 3
RETRY_DELAY = 1.0  # Initial delay in seconds
OPERATION_TIMEOUT = 10.0  # Timeout for individual IB operations (seconds)


# =============================================================================
# IB Data Fetcher
# =============================================================================

class IBDataFetcher:
    """
    Fetch real-time Greeks from IB for option positions.

    Bypasses V4's mock implementations by:
    1. Reading position structure from V4 database (conids, strikes, etc.)
    2. Fetching live market data directly from IB API
    3. Extracting Greeks from ticker.modelGreeks (REAL data, not mock)

    Attributes:
        ib_conn: IB connection manager
        ib: IB connection (shortcut to ib_conn.ib)
    """

    def __init__(self, ib_conn: IBConnectionManager):
        """
        Initialize IB data fetcher.

        Args:
            ib_conn: IB connection manager
        """
        self.ib_conn = ib_conn
        self.ib = ib_conn.ib
        self.logger = logger

    async def _retry_operation(
        self,
        operation_name: str,
        operation_func,
        *args,
        max_retries: int = MAX_RETRIES,
        **kwargs
    ):
        """
        Execute an async operation with retry logic and exponential backoff.

        Args:
            operation_name: Description of the operation for logging
            operation_func: Async function to execute
            *args: Positional arguments for operation_func
            max_retries: Maximum number of retry attempts
            **kwargs: Keyword arguments for operation_func

        Returns:
            Result of operation_func

        Raises:
            Exception: If all retries fail
        """
        last_exception = None

        for attempt in range(max_retries):
            try:
                # Execute with timeout
                result = await asyncio.wait_for(
                    operation_func(*args, **kwargs),
                    timeout=OPERATION_TIMEOUT
                )
                if attempt > 0:
                    self.logger.info(f"{operation_name} succeeded on attempt {attempt + 1}/{max_retries}")
                return result

            except asyncio.TimeoutError:
                last_exception = asyncio.TimeoutError(f"{operation_name} timed out after {OPERATION_TIMEOUT}s")
                self.logger.warning(f"{operation_name} timed out (attempt {attempt + 1}/{max_retries})")

            except Exception as e:
                last_exception = e
                self.logger.warning(f"{operation_name} failed (attempt {attempt + 1}/{max_retries}): {e}")

            # Retry with exponential backoff
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (2 ** attempt)
                self.logger.info(f"Retrying {operation_name} in {delay:.1f}s...")
                await asyncio.sleep(delay)

        # All retries failed
        self.logger.error(f"{operation_name} failed after {max_retries} attempts")
        raise last_exception

    async def fetch_live_position_data(
        self,
        strategy_execution_id: int,
        position: Dict[str, Any],
        strategy_repo  # Changed from v4_logger
    ) -> PositionSnapshot:
        """
        Fetch real-time Greeks and market data for a position.

        Args:
            strategy_execution_id: Strategy ID from Delta Lake
            position: Position dict (symbol, strategy_type, etc.)
            strategy_repo: StrategyRepository instance for reading legs

        Returns:
            PositionSnapshot with live Greeks and UPL

        Raises:
            ConnectionError: If IB connection fails
            ValueError: If position not found or has no legs
        """
        # Ensure connected
        if not self.ib_conn.is_connected:
            raise ConnectionError("Not connected to IB Gateway")

        # Get legs from Delta Lake
        db_legs = strategy_repo.get_legs_by_execution(strategy_execution_id)

        if not db_legs:
            raise ValueError(f"No legs found for strategy {strategy_execution_id}")

        # Fetch live data for each open leg
        live_legs = []
        for db_leg in db_legs:
            if db_leg['status'] != 'OPEN':
                self.logger.debug(f"Skipping closed leg {db_leg['id']}")
                continue

            try:
                live_leg = await self._fetch_leg_data(position['symbol'], db_leg)
                live_legs.append(live_leg)
            except Exception as e:
                self.logger.error(f"Failed to fetch data for leg {db_leg['id']}: {e}")
                # Use stale data from DB if fetch fails
                live_leg = LegData.from_db_row(db_leg)
                live_legs.append(live_leg)

        if not live_legs:
            raise ValueError(f"No open legs found for strategy {strategy_execution_id}")

        # Aggregate to position level
        return self._aggregate_snapshot(
            strategy_execution_id,
            position,
            live_legs
        )

    async def _fetch_leg_data(self, symbol: str, db_leg: Dict[str, Any]) -> LegData:
        """
        Fetch live data for a single option leg from IB with retry logic.

        Args:
            symbol: Underlying symbol
            db_leg: Leg dict from V4 database

        Returns:
            LegData with live Greeks
        """
        # Create IB Option contract
        contract = Option(
            symbol=symbol,
            right=db_leg['right'],
            strike=db_leg['strike'],
            lastTradeDateOrContractMonth=db_leg['expiration'].replace('-', ''),
            exchange='SMART',
            currency='USD'
        )

        leg_desc = f"{symbol} {db_leg['right']} @ {db_leg['strike']} {db_leg['expiration']}"

        try:
            # Qualify contract with retry logic
            async def qualify_contract():
                await self.ib.qualifyContractsAsync(contract)

            await self._retry_operation(
                f"Qualify contract {leg_desc}",
                qualify_contract
            )

        except Exception as e:
            self.logger.error(f"Failed to qualify contract {leg_desc} after retries: {e}")
            # Use stale data from DB as fallback
            self.logger.info(f"Using stale data from DB for {leg_desc}")
            return LegData.from_db_row(db_leg)

        try:
            # Request ticker data with retry logic
            async def fetch_ticker():
                tickers = await self.ib.reqTickersAsync(contract)
                return tickers[0] if tickers else None

            ticker = await self._retry_operation(
                f"Fetch ticker {leg_desc}",
                fetch_ticker
            )

            if not ticker or not ticker.modelGreeks:
                self.logger.warning(f"No modelGreeks available for {leg_desc}")
                self.logger.info(f"Using stale data from DB for {leg_desc}")
                return LegData.from_db_row(db_leg)

        except Exception as e:
            self.logger.error(f"Failed to fetch ticker for {leg_desc} after retries: {e}")
            # Use stale data from DB as fallback
            self.logger.info(f"Using stale data from DB for {leg_desc}")
            return LegData.from_db_row(db_leg)

        # Extract Greeks from modelGreeks
        greeks = ticker.modelGreeks

        # Calculate mid-market price
        bid = ticker.bid if ticker.bid else 0
        ask = ticker.ask if ticker.ask else 0
        mid_price = (bid + ask) / 2 if (bid > 0 and ask > 0) else ticker.last

        # Calculate DTE
        dte = self._calculate_dte(db_leg['expiration'])

        return LegData(
            leg_id=db_leg['id'],
            leg_number=db_leg['leg_number'],
            action=db_leg['action'],
            right=db_leg['right'],
            strike=db_leg['strike'],
            expiration=db_leg['expiration'],
            dte=dte,
            premium=mid_price if mid_price else db_leg.get('current_premium', db_leg['premium']),
            entry_premium=db_leg['premium'],
            quantity=db_leg['quantity'],
            delta=greeks.delta if hasattr(greeks, 'delta') else db_leg.get('delta', 0.0),
            gamma=greeks.gamma if hasattr(greeks, 'gamma') else db_leg.get('gamma', 0.0),
            theta=greeks.theta if hasattr(greeks, 'theta') else db_leg.get('theta', 0.0),
            vega=greeks.vega if hasattr(greeks, 'vega') else db_leg.get('vega', 0.0),
            iv=greeks.impliedVol if hasattr(greeks, 'impliedVol') else 0.0,
            conid=db_leg.get('conid'),
            status=db_leg.get('status', 'OPEN'),
        )

    def _aggregate_snapshot(
        self,
        strategy_execution_id: int,
        position: Dict[str, Any],
        live_legs: List[LegData]
    ) -> PositionSnapshot:
        """
        Aggregate leg data to position-level snapshot.

        Args:
            strategy_execution_id: Strategy ID
            position: Position dict from V4
            live_legs: List of LegData with live Greeks

        Returns:
            PositionSnapshot with aggregated Greeks
        """
        # Calculate Greeks (net across all legs)
        # SELL legs: subtract delta/gamma/theta/vega
        # BUY legs: add delta/gamma/theta/vega
        net_delta = 0.0
        net_gamma = 0.0
        net_theta = 0.0
        net_vega = 0.0
        iv_sum = 0.0
        current_premium_net = 0.0

        for leg in live_legs:
            multiplier = -1 if leg.action == 'SELL' else 1
            quantity = leg.quantity

            net_delta += leg.delta * quantity * multiplier
            net_gamma += leg.gamma * quantity * multiplier
            net_theta += leg.theta * quantity * multiplier
            net_vega += leg.vega * quantity * multiplier
            iv_sum += leg.iv

            # Net premium (SELL adds, BUY subtracts)
            if leg.action == 'SELL':
                current_premium_net += leg.premium * leg.quantity
            else:
                current_premium_net -= leg.premium * leg.quantity

        # Average IV
        iv_avg = iv_sum / len(live_legs) if live_legs else 0.0

        # Calculate DTE (minimum across legs)
        dte_current = min((leg.dte for leg in live_legs), default=0)

        # Calculate UPL
        # For credit strategies (iron condor, credit spreads):
        # UPL = (entry_premium - current_premium) * 100
        entry_premium = position['total_premium']
        upl = (entry_premium - current_premium_net) * 100
        upl_percent = (upl / (entry_premium * 100)) * 100 if entry_premium > 0 else 0.0

        return PositionSnapshot(
            strategy_execution_id=strategy_execution_id,
            symbol=position['symbol'],
            strategy_type=position['strategy_type'],
            entry_date=position.get('execution_date', ''),
            total_premium_entry=entry_premium,
            dte_current=dte_current,
            current_premium_net=current_premium_net,
            upl=upl,
            upl_percent=upl_percent,
            net_delta=net_delta,
            net_gamma=net_gamma,
            net_theta=net_theta,
            net_vega=net_vega,
            iv_avg=iv_avg,
            iv_entry=position.get('iv_entry', iv_avg),  # Fallback to current IV for backward compatibility
            legs=live_legs,
        )

    def _calculate_dte(self, expiration: str) -> int:
        """
        Calculate days to expiration from expiration date string.

        Args:
            expiration: Expiration date (YYYY-MM-DD)

        Returns:
            Days to expiration (trading days, rounded up)
        """
        try:
            exp_date = datetime.strptime(expiration, '%Y-%m-%d')
            # Use IB server time (approximated as current time)
            # In production, this should come from IB server
            now = datetime.now()
            delta = exp_date - now
            return max(0, delta.days)
        except Exception as e:
            self.logger.error(f"Failed to calculate DTE for {expiration}: {e}")
            return 0

    async def fetch_underlying_price(self, symbol: str) -> Optional[float]:
        """
        Fetch current underlying price from IB with retry logic.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)

        Returns:
            Current price or None if fetch fails
        """
        try:
            # Qualify contract with retry logic
            contract = Stock(symbol, 'SMART', 'USD')

            async def qualify_and_fetch():
                await self.ib.qualifyContractsAsync(contract)
                tickers = await self.ib.reqTickersAsync(contract)
                ticker = tickers[0] if tickers else None

                if ticker and ticker.marketPrice():
                    return ticker.marketPrice()
                return None

            return await self._retry_operation(
                f"Fetch underlying price for {symbol}",
                qualify_and_fetch
            )

        except Exception as e:
            self.logger.error(f"Failed to fetch underlying price for {symbol} after retries: {e}")
            return None

    async def fetch_underlying_1h_change(self, symbol: str) -> float:
        """
        Fetch 1-hour price change for underlying (for catastrophe protection) with retry logic.

        Args:
            symbol: Underlying symbol

        Returns:
            1-hour change as decimal (e.g., -0.03 for -3%)
        """
        try:
            # Fetch current price with retry
            current_price = await self.fetch_underlying_price(symbol)
            if not current_price:
                self.logger.warning(f"No current price available for {symbol}, cannot calculate 1h change")
                return 0.0

            # Fetch historical data with retry logic
            contract = Stock(symbol, 'SMART', 'USD')

            async def fetch_historical_data():
                await self.ib.qualifyContractsAsync(contract)
                bars = await self.ib.reqHistoricalDataAsync(
                    contract,
                    endDateTime='',
                    durationStr='1 hour',
                    barSizeSetting='1 hour',
                    whatToShow='TRADES',
                    useRTH=False,
                )
                return bars

            bars = await self._retry_operation(
                f"Fetch historical data for {symbol}",
                fetch_historical_data
            )

            if len(bars) >= 2:
                old_price = bars[0].close if bars[0].close else bars[0].open
                if old_price and old_price > 0:
                    change = (current_price - old_price) / old_price
                    self.logger.debug(f"{symbol} 1h change: {change:.2%}")
                    return change

            self.logger.warning(f"Insufficient historical data for {symbol} to calculate 1h change")
            return 0.0

        except Exception as e:
            self.logger.error(f"Failed to fetch 1h change for {symbol} after retries: {e}")
            return 0.0


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging
    from v5.data.strategy_repository import StrategyRepository  # V5 native implementation

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    async def main():
        print("=" * 70)
        print("IB Data Fetcher Test")
        print("=" * 70)

        # Connect to IB
        from v5.utils.ib_connection import IBConnectionManager
        ib_conn = IBConnectionManager()
        await ib_conn.connect()

        # Create fetcher
        fetcher = IBDataFetcher(ib_conn)

        # Get V5 strategy repository
        strategy_repo = StrategyRepository()

        # Get open positions
        open_positions = strategy_repo.get_open_positions()
        print(f"\nFound {len(open_positions)} open positions")

        if open_positions:
            # Test first position
            position = open_positions[0]
            print(f"\nTesting position {position['id']}: {position['symbol']} {position['strategy_type']}")

            try:
                snapshot = await fetcher.fetch_live_position_data(
                    position['id'],
                    position,
                    strategy_repo
                )

                print(f"\n✓ Snapshot created:")
                print(f"  UPL: ${snapshot.upl:.2f} ({snapshot.upl_percent:.1f}%)")
                print(f"  DTE: {snapshot.dte_current} days")
                print(f"  Net Delta: {snapshot.net_delta:.3f}")
                print(f"  Net Gamma: {snapshot.net_gamma:.3f}")
                print(f"  Net Theta: ${snapshot.net_theta:.2f}/day")
                print(f"  Net Vega: {snapshot.net_vega:.3f}")
                print(f"  IV Avg: {snapshot.iv_avg:.2%}")

            except Exception as e:
                print(f"\n✗ Failed: {e}")

        await ib_conn.disconnect()

    asyncio.run(main())
