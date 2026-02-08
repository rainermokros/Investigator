"""
Strategy Builder from Delta Lake Option Snapshots

Builds strategies using REAL option contracts from Delta Lake.
No IB queries needed for building - only for execution!

Usage:
    builder = DeltaLakeStrategyBuilder()
    strategy = await builder.build_iron_condor("SPY", underlying_price=695.46)
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional, Tuple
import polars as pl
from loguru import logger

from v6.strategies.models import (
    LegSpec,
    Strategy,
    StrategyType,
    OptionRight,
    LegAction,
)


@dataclass
class OptionContract:
    """Real option contract from Delta Lake."""
    symbol: str
    strike: float
    right: str  # "C" or "P"
    expiry: str  # YYYYMMDD
    expiry_date: date
    bid: float
    ask: float
    last_price: float
    timestamp: datetime


class DeltaLakeStrategyBuilder:
    """
    Build strategies using REAL option contracts from Delta Lake.

    **Workflow:**
    1. Read option_snapshots from Delta Lake
    2. Filter by DTE and symbol
    3. Select appropriate strikes (OTM puts/calls)
    4. Build strategy with REAL contracts
    5. Return strategy ready for execution

    **No IB queries needed for building!**
    """

    def __init__(
        self,
        option_snapshots_path: str = "data/lake/option_snapshots",
        min_dte: int = 21,
        max_dte: int = 60,
        min_open_interest: int = 10,
    ):
        self.option_snapshots_path = option_snapshots_path
        self.min_dte = min_dte
        self.max_dte = max_dte
        self.min_open_interest = min_open_interest

    def _get_available_contracts(
        self,
        symbol: str,
        target_dte: int = 45
    ) -> Tuple[List[OptionContract], datetime]:
        """
        Get available option contracts from Delta Lake.

        Returns:
            (list of contracts, latest_timestamp)
        """
        logger.info(f"   Reading option contracts from Delta Lake for {symbol}...")

        try:
            # Read all snapshots
            df = pl.read_delta(self.option_snapshots_path)

            # Filter by symbol
            df = df.filter(pl.col("symbol") == symbol)

            if len(df) == 0:
                logger.error(f"   No contracts found for {symbol}")
                return [], None

            # Get latest timestamp
            latest_ts = df.select(pl.col("timestamp").max()).item()
            logger.info(f"   Latest data: {latest_ts}")

            # Calculate DTE
            df = df.with_columns([
                pl.col("expiry").str.strptime(pl.Date, "%Y%m%d").alias("expiry_date")
            ])

            today = date.today()
            df = df.with_columns([
                (pl.col("expiry_date") - pl.lit(today)).dt.total_days().alias("dte")
            ])

            # Filter by DTE
            df = df.filter(
                (pl.col("dte") >= self.min_dte) &
                (pl.col("dte") <= self.max_dte)
            )

            # Find expiration closest to target_dte
            target_expiry_df = df.filter(
                pl.col("dte").is_between(target_dte - 7, target_dte + 7)
            )

            if len(target_expiry_df) == 0:
                logger.warning(f"   No expirations near {target_dte} DTE")
                # Use the closest available - get unique DTEs and pick first
                unique_dtes = df.select(pl.col("dte").unique()).sort("dte")
                best_dte = unique_dtes.row(0)[0]
            else:
                # Pick the exact or closest to target_dte from the filtered set
                unique_dtes = target_expiry_df.select(pl.col("dte").unique()).sort("dte")
                best_dte = unique_dtes.row(0)[0]

            # Filter by selected DTE
            df = df.filter(pl.col("dte") == best_dte)

            if len(df) == 0:
                logger.error(f"   No contracts in DTE range {self.min_dte}-{self.max_dte}")
                return [], None

            # Get unique expiry
            expiry = df.select(pl.col("expiry").unique()).item()
            logger.info(f"   Selected expiry: {expiry} ({df.select(pl.col('dte').unique()).item()} DTE)")

            # Get expiry_date for all contracts (same for all since we filtered by DTE)
            expiry_date = df.select(pl.col("expiry_date").unique()).item()

            # Convert to OptionContract objects
            contracts = []
            unique_contracts = df.select(["strike", "right", "expiry", "bid", "ask"]).unique()

            for row in unique_contracts.to_pandas().itertuples():
                contracts.append(OptionContract(
                    symbol=symbol,
                    strike=row.strike,
                    right=row.right,
                    expiry=row.expiry,
                    expiry_date=expiry_date,
                    bid=row.bid if row.bid > 0 else 0.0,
                    ask=row.ask if row.ask > 0 else 0.0,
                    last_price=row.last_price if hasattr(row, 'last_price') else 0.0,
                    timestamp=latest_ts
                ))

            logger.info(f"   Found {len(contracts)} unique contracts for expiry {expiry}")
            return contracts, latest_ts

        except Exception as e:
            logger.error(f"   Error reading Delta Lake: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return [], None

    def _select_iron_condor_strikes(
        self,
        contracts: List[OptionContract],
        underlying_price: float,
        put_width: float = 10.0,
        call_width: float = 10.0,
    ) -> dict:
        """
        Select strikes for Iron Condor from available contracts.

        Returns:
            Dict with long_put, short_put, short_call, long_call strikes
        """
        puts = [c for c in contracts if c.right == "P"]
        calls = [c for c in contracts if c.right == "C"]

        logger.info(f"   Available puts: {len(puts)}")
        logger.info(f"   Available calls: {len(calls)}")

        # Find OTM puts (strike < underlying)
        otm_puts = [p for p in puts if p.strike < underlying_price]
        if not otm_puts:
            raise ValueError("No OTM puts available")

        # Find OTM calls (strike > underlying)
        otm_calls = [c for c in calls if c.strike > underlying_price]
        if not otm_calls:
            raise ValueError("No OTM calls available")

        # Select short put (closest to underlying)
        short_put = min(otm_puts, key=lambda p: abs(p.strike - (underlying_price * 0.93)))
        long_put = short_put.strike - put_width

        # Verify long_put exists
        long_put_contract = next((p for p in puts if p.strike == long_put), None)
        if not long_put_contract:
            # Find closest available
            available_puts = [p.strike for p in puts]
            long_put = min(available_puts, key=lambda s: abs(s - (short_put.strike - put_width)))

        # Select short call (closest to underlying)
        short_call = min(otm_calls, key=lambda c: abs(c.strike - (underlying_price * 1.07)))
        long_call = short_call.strike + call_width

        # Verify long_call exists
        long_call_contract = next((c for c in calls if c.strike == long_call), None)
        if not long_call_contract:
            # Find closest available
            available_calls = [c.strike for c in calls]
            long_call = min(available_calls, key=lambda s: abs(s - (short_call.strike + call_width)))

        logger.info(f"   Selected strikes:")
        logger.info(f"     Long Put: ${long_put} | Short Put: ${short_put.strike}")
        logger.info(f"     Short Call: ${short_call.strike} | Long Call: ${long_call}")

        return {
            "long_put": long_put,
            "short_put": short_put.strike,
            "short_call": short_call.strike,
            "long_call": long_call,
        }

    async def build_iron_condor(
        self,
        symbol: str,
        underlying_price: float,
        put_width: float = 10.0,
        call_width: float = 10.0,
        target_dte: int = 45,
    ) -> Optional[Strategy]:
        """
        Build Iron Condor using REAL contracts from Delta Lake.

        Args:
            symbol: Underlying symbol
            underlying_price: Current price
            put_width: Width of put spread
            call_width: Width of call spread
            target_dte: Target days to expiration

        Returns:
            Strategy with real contracts, or None if build fails
        """
        logger.info(f"🔨 Building Iron Condor for {symbol} @ ${underlying_price:.2f} from Delta Lake...")

        # Get available contracts
        contracts, latest_ts = self._get_available_contracts(symbol, target_dte)

        if not contracts:
            logger.error(f"   No contracts available for {symbol}")
            return None

        # Select strikes
        try:
            strikes = self._select_iron_condor_strikes(
                contracts,
                underlying_price,
                put_width,
                call_width
            )
        except ValueError as e:
            logger.error(f"   ✗ Could not select strikes: {e}")
            return None

        # Create legs
        expiry_date = contracts[0].expiry_date

        # Helper to find contract and calculate mid price
        def get_leg_price(strike: float, right: str, action: str) -> float:
            """Find contract by strike/right and calculate mid price."""
            for contract in contracts:
                if contract.strike == strike and contract.right == right:
                    # Use mid price (bid + ask) / 2
                    # For better execution: use ask for BUY, bid for SELL
                    if contract.bid > 0 and contract.ask > 0:
                        if action == "BUY":
                            return contract.ask  # Buy at ask
                        else:
                            return contract.bid  # Sell at bid
                    elif contract.last_price > 0:
                        return contract.last_price  # Fallback to last price
            return 0.0  # No price available

        legs = [
            LegSpec(
                right=OptionRight.PUT,
                strike=strikes["long_put"],
                quantity=1,
                action=LegAction.BUY,
                expiration=expiry_date,
                price=get_leg_price(strikes["long_put"], "P", "BUY"),
            ),
            LegSpec(
                right=OptionRight.PUT,
                strike=strikes["short_put"],
                quantity=1,
                action=LegAction.SELL,
                expiration=expiry_date,
                price=get_leg_price(strikes["short_put"], "P", "SELL"),
            ),
            LegSpec(
                right=OptionRight.CALL,
                strike=strikes["short_call"],
                quantity=1,
                action=LegAction.SELL,
                expiration=expiry_date,
                price=get_leg_price(strikes["short_call"], "C", "SELL"),
            ),
            LegSpec(
                right=OptionRight.CALL,
                strike=strikes["long_call"],
                quantity=1,
                action=LegAction.BUY,
                expiration=expiry_date,
                price=get_leg_price(strikes["long_call"], "C", "BUY"),
            ),
        ]

        # Log leg prices
        logger.info(f"   Leg prices (for execution):")
        for leg in legs:
            logger.info(f"     {leg.action.value} {leg.right.value} ${leg.strike} @ ${leg.price:.2f}")

        # Validate strike order
        lp = legs[0].strike
        sp = legs[1].strike
        sc = legs[2].strike
        lc = legs[3].strike

        if not (lp < sp < sc < lc):
            logger.error(f"   ✗ Invalid strike order: {lp} < {sp} < {sc} < {lc}")
            return None

        # Calculate widths
        put_width_actual = sp - lp
        call_width_actual = lc - sc

        if abs(put_width_actual - put_width) > 2:
            logger.warning(f"   ⚠️  Put width: ${put_width_actual} (requested: ${put_width})")
        if abs(call_width_actual - call_width) > 2:
            logger.warning(f"   ⚠️  Call width: ${call_width_actual} (requested: ${call_width})")

        # Create strategy
        strategy = Strategy(
            strategy_id=f"IC_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            strategy_type=StrategyType.IRON_CONDOR,
            legs=legs,
            entry_time=datetime.now(),
            status="OPEN",
            metadata={
                "source": "delta_lake",
                "put_width": put_width_actual,
                "call_width": call_width_actual,
                "dte": (expiry_date - date.today()).days,
                "underlying_price": underlying_price,
                "expiry_str": contracts[0].expiry,
            }
        )

        logger.info(f"   ✅ Built Iron Condor from Delta Lake:")
        logger.info(f"      LP=${lp} SP=${sp} SC=${sc} LC=${lc}")
        logger.info(f"      Expiry: {contracts[0].expiry} ({(expiry_date - date.today()).days} DTE)")
        logger.info(f"      Put width: ${put_width_actual}")
        logger.info(f"      Call width: ${call_width_actual}")

        return strategy


# Convenience function
async def build_strategy_from_deltalake(
    symbol: str,
    underlying_price: float,
    strategy_type: str = "iron_condor",
    **kwargs
) -> Optional[Strategy]:
    """
    Build strategy from Delta Lake option data.

    Args:
        symbol: Underlying symbol
        underlying_price: Current price
        strategy_type: Strategy type (default: iron_condor)
        **kwargs: Strategy parameters

    Returns:
        Built strategy or None
    """
    builder = DeltaLakeStrategyBuilder()

    if strategy_type.lower() == "iron_condor":
        return await builder.build_iron_condor(
            symbol=symbol,
            underlying_price=underlying_price,
            **kwargs
        )
    else:
        logger.error(f"Unknown strategy type: {strategy_type}")
        return None
