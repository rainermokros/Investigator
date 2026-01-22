"""
V5 Strategy Builder Module

Builds option strategies (Iron Condor, Call Spread, Put Spread)
with REAL market data from Delta Lake option_snapshots table.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from ib_async import Stock
import polars as pl
import deltalake as dl

logger = logging.getLogger(__name__)


class StrategyBuilder:
    """
    Builds option strategies for entry using REAL market data.

    Reads from option_snapshots table to get actual bid/ask prices and Greeks.
    No more placeholder premiums!
    """

    def __init__(self, config):
        """
        Initialize StrategyBuilder.

        Args:
            config: Config object with strategy parameters
        """
        self.config = config
        self.snapshots_path = config.get('delta_tables.option_snapshots') if hasattr(config, 'get') else None

    def _get_option_snapshots(self, symbol: str) -> pl.DataFrame:
        """
        Get option snapshots from Delta Lake for a symbol.

        Args:
            symbol: Underlying symbol

        Returns:
            Polars DataFrame with option data
        """
        try:
            from v5.config.constants import DELTA_TABLES
            snapshots_path = DELTA_TABLES.get("option_snapshots")

            if not snapshots_path:
                logger.error("option_snapshots path not found in constants")
                return pl.DataFrame()

            dt = dl.DeltaTable(str(snapshots_path))
            df = pl.from_pandas(dt.to_pandas())

            # Filter for symbol and remove placeholder rows
            df = df.filter(
                (pl.col("symbol") == symbol) &
                (pl.col("strike") > 0)
            )

            # Filter out rows with invalid prices
            df = df.filter(
                (pl.col("bid") > 0) | (pl.col("ask") > 0)
            )

            return df

        except Exception as e:
            logger.error(f"Failed to get option snapshots for {symbol}: {e}")
            return pl.DataFrame()

    async def build_iron_condor(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 45
    ) -> List[Dict[str, Any]]:
        """
        Build an Iron Condor strategy using REAL market data.

        Args:
            symbol: Underlying symbol
            ib_conn: IB connection to fetch price
            target_dte: Target days to expiration

        Returns:
            List of leg dictionaries with REAL premiums from IB
        """
        # Get underlying price
        underlying_price, iv = await self._get_market_data(symbol, ib_conn)

        # Get real option data from Delta Lake
        options_df = self._get_option_snapshots(symbol)

        if options_df.is_empty():
            logger.error(f"No option data found for {symbol}")
            return []

        # Find ATM strike
        atm_strike = self._find_atm_strike(options_df, underlying_price)

        # Select strikes for Iron Condor
        # Short strikes: ATM or slightly OTM
        short_call_strike = self._select_strike(options_df, 'CALL', atm_strike, delta_range=(0.30, 0.40))
        short_put_strike = self._select_strike(options_df, 'PUT', atm_strike, delta_range=(-0.40, -0.30))

        # Long strikes: further OTM for protection
        long_call_strike = self._select_strike(options_df, 'CALL', short_call_strike, offset=10)
        long_put_strike = self._select_strike(options_df, 'PUT', short_put_strike, offset=-10)

        # VALIDATE Iron Condor structure (prevent inversion like Strategy 18)
        if short_put_strike >= short_call_strike:
            raise ValueError(
                f"Invalid Iron Condor structure for {symbol}: "
                f"short PUT (${short_put_strike}) >= short CALL (${short_call_strike}). "
                f"Strikes are inverted! Cannot create strategy."
            )

        # Verify wing widths are positive
        put_width = short_put_strike - long_put_strike
        call_width = long_call_strike - short_call_strike
        if put_width <= 0 or call_width <= 0:
            raise ValueError(
                f"Invalid Iron Condor wing widths for {symbol}: "
                f"PUT spread=${put_width:.2f}, CALL spread=${call_width:.2f}. "
                f"Both must be positive."
            )

        logger.info(
            f"{symbol} Iron Condor structure validated: "
            f"LP=${long_put_strike}, SP=${short_put_strike}, "
            f"SC=${short_call_strike}, LC=${long_call_strike}"
        )

        # Get expiration from data (use as-is from option_snapshots)
        expiration_date = options_df['expiration_date'][0]

        # Build legs with REAL market prices
        legs = []

        # Short Call
        short_call = self._get_option_data(options_df, short_call_strike, 'CALL')
        legs.append({
            'leg_number': 1,
            'action': 'SELL',
            'right': 'CALL',
            'strike': short_call_strike,
            'expiration': expiration_date,
            'dte_entry': target_dte,
            'dte': target_dte,
            'quantity': 1,
            'premium': short_call['mid'],  # Use mid-price for fair value
            'entry_price': short_call['mid'],
            'delta': short_call.get('delta', 0.0),
            'gamma': short_call.get('gamma', 0.0),
            'theta': short_call.get('theta', 0.0),
            'vega': short_call.get('vega', 0.0),
        })

        # Long Call (protection)
        long_call = self._get_option_data(options_df, long_call_strike, 'CALL')
        legs.append({
            'leg_number': 2,
            'action': 'BUY',
            'right': 'CALL',
            'strike': long_call_strike,
            'expiration': expiration_date,
            'dte_entry': target_dte,
            'dte': target_dte,
            'quantity': 1,
            'premium': long_call['mid'],  # Use mid-price for fair value
            'entry_price': long_call['mid'],
            'delta': long_call.get('delta', 0.0),
            'gamma': long_call.get('gamma', 0.0),
            'theta': long_call.get('theta', 0.0),
            'vega': long_call.get('vega', 0.0),
        })

        # Short Put
        short_put = self._get_option_data(options_df, short_put_strike, 'PUT')
        legs.append({
            'leg_number': 3,
            'action': 'SELL',
            'right': 'PUT',
            'strike': short_put_strike,
            'expiration': expiration_date,
            'dte_entry': target_dte,
            'dte': target_dte,
            'quantity': 1,
            'premium': short_put['mid'],  # Use mid-price for fair value
            'entry_price': short_put['mid'],
            'delta': short_put.get('delta', 0.0),
            'gamma': short_put.get('gamma', 0.0),
            'theta': short_put.get('theta', 0.0),
            'vega': short_put.get('vega', 0.0),
        })

        # Long Put (protection)
        long_put = self._get_option_data(options_df, long_put_strike, 'PUT')
        legs.append({
            'leg_number': 4,
            'action': 'BUY',
            'right': 'PUT',
            'strike': long_put_strike,
            'expiration': expiration_date,
            'dte_entry': target_dte,
            'dte': target_dte,
            'quantity': 1,
            'premium': long_put['mid'],  # Use mid-price for fair value
            'entry_price': long_put['mid'],
            'delta': long_put.get('delta', 0.0),
            'gamma': long_put.get('gamma', 0.0),
            'theta': long_put.get('theta', 0.0),
            'vega': long_put.get('vega', 0.0),
        })

        logger.info(
            f"Built IRON_CONDOR for {symbol} with mid-price premiums: "
            f"SC=${short_call['mid']:.2f}, SP=${short_put['mid']:.2f}, "
            f"LC=${long_call['mid']:.2f}, LP=${long_put['mid']:.2f}"
        )

        # Validate legs before returning
        self._validate_strategy_legs(legs, "IRON_CONDOR", symbol)

        return legs

    async def build_call_spread(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 45
    ) -> List[Dict[str, Any]]:
        """Build a Call Spread (bearish) strategy using REAL market data."""
        underlying_price, iv = await self._get_market_data(symbol, ib_conn)
        options_df = self._get_option_snapshots(symbol)

        if options_df.is_empty():
            logger.error(f"No option data found for {symbol}")
            return []

        atm_strike = self._find_atm_strike(options_df, underlying_price)

        # Select strikes
        short_strike = self._select_strike(options_df, 'CALL', atm_strike, delta_range=(0.30, 0.40))
        long_strike = self._select_strike(options_df, 'CALL', short_strike, offset=10)

        # Get expiration from data (use as-is from option_snapshots)
        expiration_date = options_df['expiration_date'][0]

        # Get REAL option data
        short_opt = self._get_option_data(options_df, short_strike, 'CALL')
        long_opt = self._get_option_data(options_df, long_strike, 'CALL')

        legs = [
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'CALL',
                'strike': short_strike,
                'expiration': expiration_date,
                'dte_entry': target_dte,
                'dte': target_dte,
                'quantity': 1,
                'premium': short_opt['mid'],  # Use mid-price for fair value
                'entry_price': short_opt['mid'],
                'delta': short_opt.get('delta', 0.0),
                'gamma': short_opt.get('gamma', 0.0),
                'theta': short_opt.get('theta', 0.0),
                'vega': short_opt.get('vega', 0.0),
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'CALL',
                'strike': long_strike,
                'expiration': expiration_date,
                'dte_entry': target_dte,
                'dte': target_dte,
                'quantity': 1,
                'premium': long_opt['mid'],  # Use mid-price for fair value
                'entry_price': long_opt['mid'],
                'delta': long_opt.get('delta', 0.0),
                'gamma': long_opt.get('gamma', 0.0),
                'theta': long_opt.get('theta', 0.0),
                'vega': long_opt.get('vega', 0.0),
            },
        ]

        logger.info(
            f"Built CALL_SPREAD for {symbol} with mid-price premiums: "
            f"short=${short_opt['mid']:.2f}, long=${long_opt['mid']:.2f}"
        )

        # Validate legs before returning
        self._validate_strategy_legs(legs, "CALL_SPREAD", symbol)

        return legs

    async def build_put_spread(
        self,
        symbol: str,
        ib_conn,
        target_dte: int = 45
    ) -> List[Dict[str, Any]]:
        """Build a Put Spread (bullish) strategy using REAL market data."""
        underlying_price, iv = await self._get_market_data(symbol, ib_conn)
        options_df = self._get_option_snapshots(symbol)

        if options_df.is_empty():
            logger.error(f"No option data found for {symbol}")
            return []

        atm_strike = self._find_atm_strike(options_df, underlying_price)

        # Select strikes
        short_strike = self._select_strike(options_df, 'PUT', atm_strike, delta_range=(-0.40, -0.30))
        long_strike = self._select_strike(options_df, 'PUT', short_strike, offset=-10)

        # Get expiration from data (use as-is from option_snapshots)
        expiration_date = options_df['expiration_date'][0]

        # Get REAL option data
        short_opt = self._get_option_data(options_df, short_strike, 'PUT')
        long_opt = self._get_option_data(options_df, long_strike, 'PUT')

        legs = [
            {
                'leg_number': 1,
                'action': 'SELL',
                'right': 'PUT',
                'strike': short_strike,
                'expiration': expiration_date,
                'dte_entry': target_dte,
                'dte': target_dte,
                'quantity': 1,
                'premium': short_opt['mid'],  # Use mid-price for fair value
                'entry_price': short_opt['mid'],
                'delta': short_opt.get('delta', 0.0),
                'gamma': short_opt.get('gamma', 0.0),
                'theta': short_opt.get('theta', 0.0),
                'vega': short_opt.get('vega', 0.0),
            },
            {
                'leg_number': 2,
                'action': 'BUY',
                'right': 'PUT',
                'strike': long_strike,
                'expiration': expiration_date,
                'dte_entry': target_dte,
                'dte': target_dte,
                'quantity': 1,
                'premium': long_opt['mid'],  # Use mid-price for fair value
                'entry_price': long_opt['mid'],
                'delta': long_opt.get('delta', 0.0),
                'gamma': long_opt.get('gamma', 0.0),
                'theta': long_opt.get('theta', 0.0),
                'vega': long_opt.get('vega', 0.0),
            },
        ]

        logger.info(
            f"Built PUT_SPREAD for {symbol} with mid-price premiums: "
            f"short=${short_opt['mid']:.2f}, long=${long_opt['mid']:.2f}"
        )

        # Validate legs before returning
        self._validate_strategy_legs(legs, "PUT_SPREAD", symbol)

        return legs

    def _find_atm_strike(self, options_df: pl.DataFrame, underlying_price: float) -> float:
        """Find at-the-money strike."""
        try:
            # Find strike closest to underlying price
            atm = options_df.filter(
                pl.col('right') == 'CALL'  # Use CALL options for reference
            ).sort(
                pl.col('strike').abs() - underlying_price
            ).row(0, named=True)
            return atm['strike']
        except:
            # Fallback: round to nearest strike increment
            return round(underlying_price / 5) * 5

    def _select_strike(
        self,
        options_df: pl.DataFrame,
        right: str,
        reference_strike: float,
        delta_range: Optional[tuple] = None,
        offset: Optional[int] = None
    ) -> float:
        """
        Select a strike based on criteria.

        Args:
            options_df: Option data
            right: CALL or PUT
            reference_strike: Reference strike for selection
            delta_range: (min_delta, max_delta) for delta-based selection
            offset: Strike offset from reference

        Returns:
            Selected strike price

        Raises:
            ValueError: If no suitable strike found
        """
        filtered = options_df.filter(pl.col('right') == right)

        if delta_range:
            min_delta, max_delta = delta_range
            filtered = filtered.filter(
                (pl.col('delta') >= min_delta) &
                (pl.col('delta') <= max_delta)
            )
            if not filtered.is_empty():
                return filtered.row(0, named=True)['strike']

        if offset:
            target_strike = reference_strike + offset

            # Get available strikes
            available_strikes = filtered['strike'].to_list()
            if not available_strikes:
                raise ValueError(
                    f"No {right} strikes available for selection from {reference_strike}"
                )

            # Find closest available strike
            closest = min(available_strikes, key=lambda s: abs(s - target_strike))

            # Verify it's on correct side of reference
            if offset > 0:
                # Need HIGHER strike
                if closest <= reference_strike:
                    # Closest is not higher, find next higher
                    higher_strikes = [s for s in available_strikes if s > reference_strike]
                    if not higher_strikes:
                        raise ValueError(
                            f"No {right} strikes available above {reference_strike}"
                        )
                    closest = min(higher_strikes, key=lambda s: abs(s - target_strike))
            elif offset < 0:
                # Need LOWER strike
                if closest >= reference_strike:
                    # Closest is not lower, find next lower
                    lower_strikes = [s for s in available_strikes if s < reference_strike]
                    if not lower_strikes:
                        raise ValueError(
                            f"No {right} strikes available below {reference_strike}"
                        )
                    closest = min(lower_strikes, key=lambda s: abs(s - target_strike))

            return closest

        # Fallback: return reference strike
        return reference_strike

    def _get_option_data(self, options_df: pl.DataFrame, strike: float, right: str) -> Dict[str, Any]:
        """
        Get option data for a specific strike and right.

        Args:
            options_df: Option data DataFrame
            strike: Strike price
            right: CALL or PUT

        Returns:
            Dictionary with bid, ask, mid, and Greeks

        Raises:
            ValueError: If no data found or no valid prices
        """
        filtered = options_df.filter(
            (pl.col('strike') == strike) &
            (pl.col('right') == right)
        )

        if filtered.is_empty():
            raise ValueError(
                f"No option data found for {right} ${strike}. "
                f"Cannot build strategy with missing market data."
            )

        row = filtered.row(0, named=True)

        # Extract bid/ask
        bid = float(row['bid']) if row['bid'] and row['bid'] > 0 else None
        ask = float(row['ask']) if row['ask'] and row['ask'] > 0 else None

        # Calculate mid-price (use for premium calculations)
        if bid and ask:
            mid = (bid + ask) / 2.0
        elif bid:
            mid = bid
        elif ask:
            mid = ask
        else:
            raise ValueError(
                f"No valid price data for {right} ${strike}. "
                f"Cannot build strategy with missing prices (bid={bid}, ask={ask})."
            )

        return {
            'bid': bid,
            'ask': ask,
            'mid': mid,  # Use this for premium calculations
            'delta': float(row['delta']) if row['delta'] else 0.0,
            'gamma': float(row['gamma']) if row['gamma'] else 0.0,
            'theta': float(row['theta']) if row['theta'] else 0.0,
            'vega': float(row['vega']) if 'vega' in row and row['vega'] else 0.0,
        }

    async def _get_market_data(self, symbol: str, ib_conn) -> tuple:
        """
        Get underlying price from IB.

        Args:
            symbol: Underlying symbol
            ib_conn: IB connection

        Returns:
            Tuple of (price, iv)
        """
        try:
            from ib_async import Stock
            stock = Stock(symbol, 'SMART', 'USD')
            await ib_conn.ib.qualifyContractsAsync(stock)
            tickers = await ib_conn.ib.reqTickersAsync(stock)
            ticker = tickers[0] if tickers else None

            if ticker:
                price = ticker.marketPrice()
                if price is None:
                    price = ticker.last if ticker.last else ticker.close

                iv = 0.20  # Default 20% IV
                if hasattr(ticker, 'modelGreeks') and ticker.modelGreeks:
                    iv = ticker.modelGreeks.impliedVol if ticker.modelGreeks.impliedVol else 0.20

                return (price, iv) if price else (0, 0.20)
            else:
                return (0, 0.20)
        except Exception as e:
            logger.warning(f"Error fetching market data for {symbol}: {e}")
            return (0, 0.20)

    def _get_strike_width(self, underlying_price: float) -> float:
        """Get strike width based on underlying price."""
        if underlying_price < 100:
            return 5.0
        elif underlying_price < 300:
            return 10.0
        elif underlying_price < 500:
            return 20.0
        else:
            return 50.0

    def _validate_iron_condor_structure(
        self,
        long_put_strike: float,
        short_put_strike: float,
        short_call_strike: float,
        long_call_strike: float,
        symbol: str
    ) -> None:
        """
        Validate Iron Condor strike structure.

        Args:
            long_put_strike: Long put strike (lowest)
            short_put_strike: Short put strike
            short_call_strike: Short call strike
            long_call_strike: Long call strike (highest)
            symbol: Underlying symbol (for error messages)

        Raises:
            ValueError: If structure is invalid
        """
        errors = []

        # Rule 1: Strikes must be in ascending order
        if not (long_put_strike < short_put_strike <
                short_call_strike < long_call_strike):
            errors.append(
                f"Strikes not in ascending order: "
                f"LP={long_put_strike}, SP={short_put_strike}, "
                f"SC={short_call_strike}, LC={long_call_strike}"
            )

        # Rule 2: Put spread must have positive width
        put_width = short_put_strike - long_put_strike
        if put_width <= 0:
            errors.append(f"Put spread width <= 0: {put_width}")

        # Rule 3: Call spread must have positive width
        call_width = long_call_strike - short_call_strike
        if call_width <= 0:
            errors.append(f"Call spread width <= 0: {call_width}")

        # Rule 4: Widths should be reasonable (not too narrow)
        if put_width < 1.0:
            errors.append(f"Put spread too narrow: {put_width}")
        if call_width < 1.0:
            errors.append(f"Call spread too narrow: {call_width}")

        # Rule 5: Wings should be roughly symmetric (warn if >2x difference)
        width_ratio = max(put_width, call_width) / min(put_width, call_width)
        if width_ratio > 2.0:
            logger.warning(
                f"{symbol} Iron Condor wings asymmetric: "
                f"put_width={put_width:.1f}, call_width={call_width:.1f}, "
                f"ratio={width_ratio:.1f}x"
            )

        if errors:
            error_msg = f"Invalid Iron Condor structure for {symbol}:\n" + "\n".join(errors)
            raise ValueError(error_msg)

        logger.info(
            f"✓ {symbol} Iron Condor structure valid: "
            f"LP={long_put_strike}, SP={short_put_strike}, "
            f"SC={short_call_strike}, LC={long_call_strike}"
        )

    def _validate_strategy_legs(
        self,
        legs: List[Dict[str, Any]],
        strategy_type: str,
        symbol: str
    ) -> None:
        """
        Validate generated strategy legs.

        Args:
            legs: List of leg dictionaries
            strategy_type: Type of strategy (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD)
            symbol: Underlying symbol

        Raises:
            ValueError: If legs are invalid
        """
        if not legs:
            raise ValueError(f"{symbol}: No legs generated for {strategy_type}")

        # Check for zero premiums
        zero_premium_legs = [
            i for i, leg in enumerate(legs)
            if leg.get('premium', 0) == 0
        ]
        if zero_premium_legs:
            raise ValueError(
                f"{symbol} {strategy_type}: Legs {zero_premium_legs} have zero premium. "
                f"Strategy cannot be executed."
            )

        # Check for zero quantities
        zero_qty_legs = [
            i for i, leg in enumerate(legs)
            if leg.get('quantity', 0) == 0
        ]
        if zero_qty_legs:
            raise ValueError(
                f"{symbol} {strategy_type}: Legs {zero_qty_legs} have zero quantity. "
                f"Check strategy configuration."
            )

        # Check for missing Greeks
        missing_greeks = []
        for i, leg in enumerate(legs):
            if leg.get('delta', 0) == 0 and leg.get('premium', 0) > 0:
                missing_greeks.append(i)

        if missing_greeks:
            logger.warning(
                f"{symbol} {strategy_type}: Legs {missing_greeks} missing Greeks data. "
                f"Risk calculations may be inaccurate."
            )

        # Iron Condor specific validation
        if strategy_type == "IRON_CONDOR" and len(legs) == 4:
            strikes = [leg['strike'] for leg in legs]
            actions = [leg['action'] for leg in legs]
            rights = [leg['right'] for leg in legs]

            # Verify leg order: LP, SP, SC, LC
            if not (actions == ['BUY', 'SELL', 'SELL', 'BUY']):
                logger.warning(
                    f"{symbol}: Unexpected leg order: {actions}. "
                    f"Expected: BUY PUT, SELL PUT, SELL CALL, BUY CALL"
                )

            logger.info(f"✓ {symbol} {strategy_type} legs validated")

