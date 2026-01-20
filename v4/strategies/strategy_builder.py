"""
V4 Strategy Builder - Build option strategies using real IB data

This module provides simplified strategy building logic that directly queries IB
for option prices and selects strikes based on price distance (not delta).

All strategies (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD) use the same underlying logic:
1. Connect to IB
2. Get current price
3. Find expiration ~45 DTE
4. Select strikes based on price
5. Get option premiums (mid of bid/ask)
6. Return legs with all details

Usage:
    from v4.strategies.strategy_builder import StrategyBuilder
    from v4.config import Config

    config = Config()
    builder = StrategyBuilder(config)

    # Build Iron Condor for IWM
    legs = await builder.build_iron_condor('IWM', ib_conn)
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from v4.utils.logging_setup import get_logger


class StrategyBuilder:
    """
    Build option strategies using real IB data.

    This is the WORKING implementation from simple_ic_check.py that generates
    correct strikes and premiums for all strategies.
    """

    def __init__(self, config):
        """Initialize strategy builder."""
        self.config = config
        self.logger = get_logger(__name__)

    async def _find_strike_by_delta(
        self,
        ib_conn,
        symbol: str,
        strikes: List[float],
        expiration: str,
        right: str,
        target_delta: float
    ) -> float:
        """
        Find strike with delta closest to target.

        Args:
            ib_conn: IB connection
            symbol: Underlying symbol
            strikes: Available strike prices
            expiration: Expiration (YYYYMMDD)
            right: 'PUT' or 'CALL'
            target_delta: Target delta (negative for puts, positive for calls)

        Returns:
            Strike price with closest delta

        Raises:
            ValueError: If no delta data available (aggressive - skip trade)
        """
        from ib_async import Option

        closest_strike = None
        min_delta_diff = float('inf')

        for strike in strikes:
            opt = Option(symbol, expiration, strike, right, 'SMART')
            await ib_conn.ib.qualifyContractsAsync(opt)

            try:
                [ticker] = await ib_conn.ib.reqTickersAsync(opt)

                if ticker.modelGreeks and ticker.modelGreeks.delta:
                    delta_diff = abs(ticker.modelGreeks.delta - target_delta)

                    if delta_diff < min_delta_diff:
                        min_delta_diff = delta_diff
                        closest_strike = strike
            except Exception as e:
                self.logger.warning(f"Failed to get delta for {right} ${strike}: {e}")
                continue

        if closest_strike is None:
            # AGGRESSIVE: Skip trade if no delta data available
            raise ValueError(
                f"❌ NO DELTA DATA for {right} options - cannot select strikes. "
                f"Skipping trade (no fallback to dollar offsets)."
            )

        self.logger.info(
            f"Selected {right} ${closest_strike} with delta ~{target_delta:.2f}"
        )
        return closest_strike

    async def build_iron_condor(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 43,
        put_width: float = 5.0,
        call_width: float = 5.0
    ) -> List[Dict[str, Any]]:
        """
        Build Iron Condor legs using real IB data.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ib_conn: Active IB connection
            target_dte: Target days to expiration (default: 43)
            put_width: Width of put spread (default: 5.0)
            call_width: Width of call spread (default: 5.0)

        Returns:
            List of 4 legs: [long_put, short_put, short_call, long_call]
        """
        try:
            from ib_async import Stock, Option

            # Get current price
            stock = Stock(symbol, 'SMART', 'USD')
            await ib_conn.ib.qualifyContractsAsync(stock)
            [ticker] = await ib_conn.ib.reqTickersAsync(stock)
            price = ticker.marketPrice()

            self.logger.info(f"{symbol} price: ${price:.2f}")

            # Get option chains
            chains = await ib_conn.ib.reqSecDefOptParamsAsync(
                stock.symbol, '', stock.secType, stock.conId
            )

            # Find expiration ~target_dte days out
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
                raise ValueError(f"No suitable expirations found for {symbol}")

            # Pick closest to target_dte
            target_exp = min(expirations, key=lambda x: abs(x[1] - target_dte))
            expiration_str = target_exp[0]

            # Calculate DTE
            exp_date = datetime.strptime(expiration_str, '%Y%m%d')
            dte = (exp_date - datetime.now()).days

            self.logger.info(f"Expiration: {expiration_str} ({dte} DTE)")

            # Get strikes around price
            all_strikes = set()
            for chain in chains:
                for strike in chain.strikes:
                    if abs(strike - price) < 20:
                        all_strikes.add(strike)

            strikes = sorted(all_strikes)

            # Build IC strikes using delta-based selection (15 delta target)
            short_put = await self._find_strike_by_delta(
                ib_conn, symbol, strikes, expiration_str, 'PUT', -0.15
            )
            long_put = short_put - put_width

            short_call = await self._find_strike_by_delta(
                ib_conn, symbol, strikes, expiration_str, 'CALL', 0.15
            )
            long_call = short_call + call_width

            self.logger.info(
                f"IC Strikes: PUT {long_put:.0f}/{short_put:.0f} "
                f"CALL {short_call:.0f}/{long_call:.0f}"
            )

            # Get option prices
            legs = []
            for strike, right, action in [
                (long_put, 'PUT', 'BUY'),
                (short_put, 'PUT', 'SELL'),
                (short_call, 'CALL', 'SELL'),
                (long_call, 'CALL', 'BUY')
            ]:
                opt = Option(symbol, expiration_str, strike, right, 'SMART')
                await ib_conn.ib.qualifyContractsAsync(opt)

                [ticker] = await ib_conn.ib.reqTickersAsync(opt)

                # Use mid price
                if ticker.bid and ticker.ask:
                    premium = (ticker.bid + ticker.ask) / 2
                else:
                    premium = ticker.last or ticker.marketPrice() or 0

                legs.append({
                    'leg_number': len(legs) + 1,
                    'action': action,
                    'right': right,
                    'strike': strike,
                    'quantity': 1,
                    'expiration': expiration_str,
                    'dte': dte,
                    'premium': premium,
                    'bid': ticker.bid,
                    'ask': ticker.ask,
                    'delta': ticker.modelGreeks.delta if ticker.modelGreeks else None,
                    'gamma': ticker.modelGreeks.gamma if ticker.modelGreeks else None,
                    'theta': ticker.modelGreeks.theta if ticker.modelGreeks else None,
                    'vega': ticker.modelGreeks.vega if ticker.modelGreeks else None,
                })

            return legs

        except Exception as e:
            self.logger.error(f"Error building Iron Condor for {symbol}: {e}")
            raise ValueError(f"Cannot build Iron Condor: {e}")

    async def build_call_spread(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 43,
        width: float = 5.0
    ) -> List[Dict[str, Any]]:
        """
        Build Call Spread legs using real IB data.

        Args:
            symbol: Underlying symbol
            ib_conn: Active IB connection
            target_dte: Target days to expiration
            width: Width between strikes (default: 5.0)

        Returns:
            List of 2 legs: [short_call, long_call]
        """
        try:
            from ib_async import Stock, Option

            # Get current price
            stock = Stock(symbol, 'SMART', 'USD')
            await ib_conn.ib.qualifyContractsAsync(stock)
            [ticker] = await ib_conn.ib.reqTickersAsync(stock)
            price = ticker.marketPrice()

            self.logger.info(f"{symbol} price: ${price:.2f}")

            # Get option chains
            chains = await ib_conn.ib.reqSecDefOptParamsAsync(
                stock.symbol, '', stock.secType, stock.conId
            )

            # Find expiration
            expirations = set()
            for chain in chains:
                for exp in chain.expirations:
                    try:
                        exp_date = datetime.strptime(exp, '%Y%m%d')
                        days = (exp_date - datetime.now()).days
                        if 30 <= days <= 50:
                            expirations.add((exp, days))
                    except:
                        pass

            if not expirations:
                raise ValueError(f"No suitable expirations found for {symbol}")

            target_exp = min(expirations, key=lambda x: abs(x[1] - target_dte))
            expiration_str = target_exp[0]

            exp_date = datetime.strptime(expiration_str, '%Y%m%d')
            dte = (exp_date - datetime.now()).days

            # Get strikes around price
            all_strikes = set()
            for chain in chains:
                for strike in chain.strikes:
                    if abs(strike - price) < 20:
                        all_strikes.add(strike)

            strikes = sorted(all_strikes)

            # Build call spread using delta-based selection (20 delta target)
            short_call = await self._find_strike_by_delta(
                ib_conn, symbol, strikes, expiration_str, 'CALL', 0.20
            )
            long_call = short_call + width

            self.logger.info(
                f"Call Spread: {short_call:.0f}/{long_call:.0f}"
            )

            # Get option prices
            legs = []
            for strike, right, action in [
                (short_call, 'CALL', 'SELL'),
                (long_call, 'CALL', 'BUY')
            ]:
                opt = Option(symbol, expiration_str, strike, right, 'SMART')
                await ib_conn.ib.qualifyContractsAsync(opt)

                [ticker] = await ib_conn.ib.reqTickersAsync(opt)

                if ticker.bid and ticker.ask:
                    premium = (ticker.bid + ticker.ask) / 2
                else:
                    premium = ticker.last or ticker.marketPrice() or 0

                legs.append({
                    'leg_number': len(legs) + 1,
                    'action': action,
                    'right': right,
                    'strike': strike,
                    'quantity': 1,
                    'expiration': expiration_str,
                    'dte': dte,
                    'premium': premium,
                    'bid': ticker.bid,
                    'ask': ticker.ask,
                    'delta': ticker.modelGreeks.delta if ticker.modelGreeks else None,
                    'gamma': ticker.modelGreeks.gamma if ticker.modelGreeks else None,
                    'theta': ticker.modelGreeks.theta if ticker.modelGreeks else None,
                    'vega': ticker.modelGreeks.vega if ticker.modelGreeks else None,
                })

            return legs

        except Exception as e:
            self.logger.error(f"Error building Call Spread for {symbol}: {e}")
            raise ValueError(f"Cannot build Call Spread: {e}")

    async def build_put_spread(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 43,
        width: float = 5.0
    ) -> List[Dict[str, Any]]:
        """
        Build Put Spread legs using real IB data.

        Args:
            symbol: Underlying symbol
            ib_conn: Active IB connection
            target_dte: Target days to expiration
            width: Width between strikes (default: 5.0)

        Returns:
            List of 2 legs: [short_put, long_put]
        """
        try:
            from ib_async import Stock, Option

            # Get current price
            stock = Stock(symbol, 'SMART', 'USD')
            await ib_conn.ib.qualifyContractsAsync(stock)
            [ticker] = await ib_conn.ib.reqTickersAsync(stock)
            price = ticker.marketPrice()

            self.logger.info(f"{symbol} price: ${price:.2f}")

            # Get option chains
            chains = await ib_conn.ib.reqSecDefOptParamsAsync(
                stock.symbol, '', stock.secType, stock.conId
            )

            # Find expiration
            expirations = set()
            for chain in chains:
                for exp in chain.expirations:
                    try:
                        exp_date = datetime.strptime(exp, '%Y%m%d')
                        days = (exp_date - datetime.now()).days
                        if 30 <= days <= 50:
                            expirations.add((exp, days))
                    except:
                        pass

            if not expirations:
                raise ValueError(f"No suitable expirations found for {symbol}")

            target_exp = min(expirations, key=lambda x: abs(x[1] - target_dte))
            expiration_str = target_exp[0]

            exp_date = datetime.strptime(expiration_str, '%Y%m%d')
            dte = (exp_date - datetime.now()).days

            # Get strikes around price
            all_strikes = set()
            for chain in chains:
                for strike in chain.strikes:
                    if abs(strike - price) < 20:
                        all_strikes.add(strike)

            strikes = sorted(all_strikes)

            # Build put spread using delta-based selection (-20 delta target)
            short_put = await self._find_strike_by_delta(
                ib_conn, symbol, strikes, expiration_str, 'PUT', -0.20
            )
            long_put = short_put - width

            self.logger.info(
                f"Put Spread: {short_put:.0f}/{long_put:.0f}"
            )

            # Get option prices
            legs = []
            for strike, right, action in [
                (short_put, 'PUT', 'SELL'),
                (long_put, 'PUT', 'BUY')
            ]:
                opt = Option(symbol, expiration_str, strike, right, 'SMART')
                await ib_conn.ib.qualifyContractsAsync(opt)

                [ticker] = await ib_conn.ib.reqTickersAsync(opt)

                if ticker.bid and ticker.ask:
                    premium = (ticker.bid + ticker.ask) / 2
                else:
                    premium = ticker.last or ticker.marketPrice() or 0

                legs.append({
                    'leg_number': len(legs) + 1,
                    'action': action,
                    'right': right,
                    'strike': strike,
                    'quantity': 1,
                    'expiration': expiration_str,
                    'dte': dte,
                    'premium': premium,
                    'bid': ticker.bid,
                    'ask': ticker.ask,
                    'delta': ticker.modelGreeks.delta if ticker.modelGreeks else None,
                    'gamma': ticker.modelGreeks.gamma if ticker.modelGreeks else None,
                    'theta': ticker.modelGreeks.theta if ticker.modelGreeks else None,
                    'vega': ticker.modelGreeks.vega if ticker.modelGreeks else None,
                })

            return legs

        except Exception as e:
            self.logger.error(f"Error building Put Spread for {symbol}: {e}")
            raise ValueError(f"Cannot build Put Spread: {e}")
