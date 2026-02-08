"""
Market Stress Gatekeeper

This module provides the MarketStressGatekeeper class that monitors market stress
indicators and acts as a gatekeeper to automatically disable risky strategies
during stress conditions.

Key features:
- Monitors VIX level and percentile (60-day lookback)
- Monitors VIX Term Structure (VIX spot vs VIX3M futures)
- Monitors Put/Call Ratio (30-day average vs current)
- Calculates stress score (0-100)
- Enables/disables strategy classes based on stress level
- Blocks entry if stress > threshold

Stress Scoring (0-100):
- 40%: VIX percentile (0-100)
- 30%: Term structure (backwardation = 100, contango = 0)
- 30%: Put/Call ratio percentile

Usage:
    from v6.strategy_builder.decision_engine.market_stress_gatekeeper import (
        MarketStressGatekeeper,
        StressLevel,
        MarketMode,
    )

    gatekeeper = MarketStressGatekeeper(ib_conn=ib_conn)
    stress_state = await gatekeeper.calculate_stress("SPY")

    if stress_state.stress_score > 80:
        logger.warning(f"SEVERE stress: {stress_state.stress_score}")
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple
from datetime import datetime, timedelta

import polars as pl
from loguru import logger
from deltalake import DeltaTable

from v6.strategy_builder.models import StrategyType


logger = logger.bind(component="MarketStressGatekeeper")


class StressLevel(str, Enum):
    """Market stress levels."""
    NORMAL = "normal"           # Stress < 30
    ELEVATED = "elevated"       # Stress 30-60
    HIGH = "high"               # Stress 60-80
    SEVERE = "severe"           # Stress > 80


class MarketMode(str, Enum):
    """Trading mode based on stress."""
    CAPITAL_PRESERVATION = "capital_preservation"  # SEVERE: only long vol, debit spreads
    DEFENSIVE = "defensive"                          # HIGH: only defined-risk strategies
    CAUTIOUS = "cautious"                           # ELEVATED: reduce size, avoid naked
    NORMAL = "normal"                               # NORMAL: all strategies enabled


@dataclass
class MarketStressState:
    """Current market stress state."""
    stress_score: float           # 0-100
    stress_level: StressLevel
    market_mode: MarketMode
    vix: float
    vix_percentile: float         # 0-100
    term_structure_slope: float   # positive=contango, negative=backwardation
    put_call_ratio: float
    put_call_percentile: float    # 0-100
    calculated_at: datetime

    def is_strategy_allowed(self, strategy_type: StrategyType) -> Tuple[bool, str]:
        """
        Check if strategy is allowed under current market mode.

        Args:
            strategy_type: StrategyType to check

        Returns:
            (allowed, reason) tuple
        """
        # Strategy type mappings based on risk profile
        # Map existing StrategyType to risk categories
        short_vol_strategies = {
            StrategyType.IRON_CONDOR,
            StrategyType.SHORT_CALL,
            StrategyType.SHORT_PUT,
        }

        long_vol_strategies = {
            StrategyType.LONG_CALL,
            StrategyType.LONG_PUT,
        }

        defined_risk_strategies = {
            StrategyType.IRON_CONDOR,
            StrategyType.VERTICAL_SPREAD,
        }

        naked_strategies = {
            StrategyType.SHORT_CALL,
            StrategyType.SHORT_PUT,
        }

        # Rules based on market mode
        if self.market_mode == MarketMode.CAPITAL_PRESERVATION:
            # Only long volatility, debit spreads
            if strategy_type in long_vol_strategies:
                return True, "allowed (long vol in severe stress)"
            if strategy_type in defined_risk_strategies:
                return True, "allowed (defined risk in severe stress)"
            return False, "short vol disabled in severe stress"

        elif self.market_mode == MarketMode.DEFENSIVE:
            # Only defined-risk strategies
            if strategy_type in defined_risk_strategies:
                return True, "allowed (defined risk in high stress)"
            if strategy_type in long_vol_strategies:
                return True, "allowed (long vol in high stress)"
            return False, "naked short disabled in high stress"

        elif self.market_mode == MarketMode.CAUTIOUS:
            # Reduce size, avoid naked
            if strategy_type in naked_strategies:
                return False, "naked short disabled in elevated stress"
            return True, "allowed (reduce size in elevated stress)"

        else:  # MarketMode.NORMAL
            # All strategies allowed
            return True, "allowed"

    def __repr__(self) -> str:
        """Return string representation of stress state."""
        return (
            f"MarketStressState(score={self.stress_score:.1f}, "
            f"level={self.stress_level.value}, mode={self.market_mode.value}, "
            f"vix={self.vix:.1f}, term_slope={self.term_structure_slope:.2f})"
        )


class MarketStressGatekeeper:
    """
    Monitor market stress and gate strategy entry.

    Indicators:
    - VIX level and percentile (60-day lookback)
    - VIX Term Structure (VIX spot vs VIX3M futures)
    - Put/Call Ratio (30-day average vs current)

    Scoring (0-100):
    - 40%: VIX percentile (0-100)
    - 30%: Term structure (backwardation = 100, contango = 0)
    - 30%: Put/Call ratio percentile
    """

    VIX_TERM_THRESHOLD = 0.0  # VIX3M - VIX (negative = backwardation)

    def __init__(
        self,
        ib_conn=None,
        severe_threshold: float = 80.0,
        high_threshold: float = 60.0,
        elevated_threshold: float = 30.0,
        delta_lake_path: str = "data/lake",
    ):
        """
        Initialize market stress gatekeeper.

        Args:
            ib_conn: IB connection for VIX futures data
            severe_threshold: Stress threshold for SEVERE mode (default: 80)
            high_threshold: Stress threshold for HIGH mode (default: 60)
            elevated_threshold: Stress threshold for ELEVATED mode (default: 30)
            delta_lake_path: Path to Delta Lake data directory
        """
        self.ib_conn = ib_conn
        self.severe_threshold = severe_threshold
        self.high_threshold = high_threshold
        self.elevated_threshold = elevated_threshold
        self.delta_lake_path = delta_lake_path
        self.logger = logger

    async def calculate_stress(self, symbol: str = "SPY") -> MarketStressState:
        """
        Calculate current market stress level.

        Args:
            symbol: Underlying symbol (for Put/Call ratio)

        Returns:
            MarketStressState with stress score and market mode
        """
        # Get VIX data
        vix = await self._get_vix()
        vix_percentile = await self._get_vix_percentile(vix)

        # Get term structure
        term_slope = await self._get_term_structure_slope()

        # Get put/call ratio
        pc_ratio = await self._get_put_call_ratio(symbol)
        pc_percentile = await self._get_pc_percentile(pc_ratio, symbol)

        # Calculate stress score (weighted)
        stress_score = (
            0.40 * vix_percentile +
            0.30 * self._term_slope_to_score(term_slope) +
            0.30 * pc_percentile
        )

        # Determine stress level and market mode
        stress_level = self._score_to_level(stress_score)
        market_mode = self._level_to_mode(stress_level)

        state = MarketStressState(
            stress_score=stress_score,
            stress_level=stress_level,
            market_mode=market_mode,
            vix=vix,
            vix_percentile=vix_percentile,
            term_structure_slope=term_slope,
            put_call_ratio=pc_ratio,
            put_call_percentile=pc_percentile,
            calculated_at=datetime.now(),
        )

        self.logger.info(
            f"Calculated stress for {symbol}: {stress_score:.1f} "
            f"({stress_level.value}, {market_mode.value}) "
            f"VIX={vix:.1f} ({vix_percentile:.0f}th %ile) "
            f"Term={term_slope:.2f} P/C={pc_ratio:.2f} ({pc_percentile:.0f}th %ile)"
        )

        return state

    def _term_slope_to_score(self, slope: float) -> float:
        """
        Convert term structure slope to stress score.

        - Positive slope (contango): 0-30 stress
        - Zero slope (flat): 40-50 stress
        - Negative slope (backwardation): 60-100 stress
        """
        if slope > 0:
            return min(30, slope * 10)
        elif slope == 0:
            return 45.0
        else:
            # Backwardation = high stress
            return min(100, 60 + abs(slope) * 20)

    def _score_to_level(self, score: float) -> StressLevel:
        """Convert stress score to stress level."""
        if score >= self.severe_threshold:
            return StressLevel.SEVERE
        elif score >= self.high_threshold:
            return StressLevel.HIGH
        elif score >= self.elevated_threshold:
            return StressLevel.ELEVATED
        else:
            return StressLevel.NORMAL

    def _level_to_mode(self, level: StressLevel) -> MarketMode:
        """Convert stress level to market mode."""
        mapping = {
            StressLevel.SEVERE: MarketMode.CAPITAL_PRESERVATION,
            StressLevel.HIGH: MarketMode.DEFENSIVE,
            StressLevel.ELEVATED: MarketMode.CAUTIOUS,
            StressLevel.NORMAL: MarketMode.NORMAL,
        }
        return mapping[level]

    async def _get_vix(self) -> float:
        """
        Get current VIX value.

        Returns:
            Current VIX value (default: 18.0 if not available)
        """
        try:
            # Try to get from Delta Lake futures_snapshots
            vix_data_path = f"{self.delta_lake_path}/futures_snapshots"
            if DeltaTable.is_deltatable(vix_data_path):
                dt = DeltaTable(vix_data_path)

                # Read latest VIX data
                df = pl.from_pandas(
                    dt.to_pandas(filters=[("symbol", "=", "VIX")])
                )

                if len(df) > 0:
                    latest = df.sort("timestamp", descending=True).row(0)
                    vix = latest[2]  # Assuming 'close' is at index 2
                    self.logger.debug(f"Got VIX from Delta Lake: {vix:.2f}")
                    return vix
        except Exception as e:
            self.logger.warning(f"Failed to get VIX from Delta Lake: {e}")

        # Fallback to IB connection or default
        if self.ib_conn:
            try:
                # Try to get VIX from IB
                import ib_async
                vix_contract = ib_async.Index("VIX", "CBOE", "USD")
                vix_bars = await self.ib_conn.get_historical_bars(
                    vix_contract, "1 day", 1
                )
                if vix_bars:
                    vix = vix_bars[-1].close
                    self.logger.debug(f"Got VIX from IB: {vix:.2f}")
                    return vix
            except Exception as e:
                self.logger.warning(f"Failed to get VIX from IB: {e}")

        # Default VIX value
        self.logger.debug("Using default VIX: 18.0")
        return 18.0

    async def _get_vix_percentile(self, vix: float) -> float:
        """
        Calculate VIX percentile (60-day lookback).

        Args:
            vix: Current VIX value

        Returns:
            VIX percentile (0-100)
        """
        try:
            vix_data_path = f"{self.delta_lake_path}/futures_snapshots"
            if DeltaTable.is_deltatable(vix_data_path):
                dt = DeltaTable(vix_data_path)

                # Read 60 days of VIX data
                cutoff = datetime.now() - timedelta(days=60)
                df = pl.from_pandas(
                    dt.to_pandas(filters=[
                        ("symbol", "=", "VIX"),
                        ("timestamp", ">=", cutoff.isoformat())
                    ])
                )

                if len(df) > 10:
                    vix_values = df["close"].to_list()
                    # Calculate percentile
                    percentile = sum(1 for v in vix_values if v <= vix) / len(vix_values) * 100
                    self.logger.debug(f"VIX percentile: {percentile:.1f}")
                    return percentile
        except Exception as e:
            self.logger.warning(f"Failed to calculate VIX percentile: {e}")

        # Default: VIX of 18 is ~50th percentile
        if vix < 15:
            return 20.0
        elif vix < 20:
            return 50.0
        elif vix < 25:
            return 70.0
        else:
            return 90.0

    async def _get_term_structure_slope(self) -> float:
        """
        Calculate VIX term structure slope.

        Returns:
            VIX3M - VIX (positive = contango, negative = backwardation)
        """
        try:
            if self.ib_conn:
                import ib_async
                # Get VIX spot and VIX3M futures
                vix_contract = ib_async.Index("VIX", "CBOE", "USD")
                vix3m_contract = ib_async.Future(
                    "VX", "202503", "CFE",  # Need to dynamically determine expiry
                )

                # For now, use a simpler approach
                # VIX3M is typically 2-5 points above VIX in contango
                vix = await self._get_vix()

                # Try to get from Delta Lake
                vix_data_path = f"{self.delta_lake_path}/futures_snapshots"
                if DeltaTable.is_deltatable(vix_data_path):
                    dt = DeltaTable(vix_data_path)

                    # Look for VIX futures (VX)
                    df = pl.from_pandas(
                        dt.to_pandas(filters=[("symbol", "=", "VX")])
                    )

                    if len(df) > 0:
                        latest = df.sort("timestamp", descending=True).row(0)
                        vix3m = latest[2]  # close price
                        slope = vix3m - vix
                        self.logger.debug(f"Term structure slope: {slope:.2f} (VIX3M={vix3m:.2f})")
                        return slope
        except Exception as e:
            self.logger.warning(f"Failed to get term structure: {e}")

        # Default: Normal contango (VIX3M typically 2-3 points above VIX)
        vix = await self._get_vix()
        return 2.0  # Positive slope = contango

    async def _get_put_call_ratio(self, symbol: str) -> float:
        """
        Get current Put/Call ratio for symbol.

        Args:
            symbol: Underlying symbol

        Returns:
            Put/Call ratio (default: 1.0)
        """
        try:
            options_path = f"{self.delta_lake_path}/option_snapshots"
            if DeltaTable.is_deltatable(options_path):
                dt = DeltaTable(options_path)

                # Read latest options data
                cutoff = datetime.now() - timedelta(days=1)
                df = pl.from_pandas(
                    dt.to_pandas(filters=[
                        ("symbol", "=", symbol),
                        ("timestamp", ">=", cutoff.isoformat())
                    ])
                )

                if len(df) > 0:
                    # Calculate put/call volume ratio
                    put_volume = df.filter(pl.col("right") == "P")["volume"].sum()
                    call_volume = df.filter(pl.col("right") == "C")["volume"].sum()

                    if call_volume > 0:
                        pc_ratio = put_volume / call_volume
                        self.logger.debug(f"Put/Call ratio for {symbol}: {pc_ratio:.2f}")
                        return pc_ratio
        except Exception as e:
            self.logger.warning(f"Failed to get Put/Call ratio: {e}")

        # Default: neutral ratio
        return 1.0

    async def _get_pc_percentile(self, ratio: float, symbol: str) -> float:
        """
        Calculate Put/Call ratio percentile (30-day lookback).

        Args:
            ratio: Current Put/Call ratio
            symbol: Underlying symbol

        Returns:
            Put/Call ratio percentile (0-100)
        """
        try:
            options_path = f"{self.delta_lake_path}/option_snapshots"
            if DeltaTable.is_deltatable(options_path):
                dt = DeltaTable(options_path)

                # Read 30 days of historical data
                cutoff = datetime.now() - timedelta(days=30)
                df = pl.from_pandas(
                    dt.to_pandas(filters=[
                        ("symbol", "=", symbol),
                        ("timestamp", ">=", cutoff.isoformat())
                    ])
                )

                if len(df) > 0:
                    # Calculate daily ratios
                    daily_ratios = []
                    for day in range(30):
                        day_cutoff = datetime.now() - timedelta(days=day)
                        day_df = df.filter(
                            pl.col("timestamp").dt.date() == day_cutoff.date()
                        )
                        if len(day_df) > 0:
                            put_vol = day_df.filter(pl.col("right") == "P")["volume"].sum()
                            call_vol = day_df.filter(pl.col("right") == "C")["volume"].sum()
                            if call_vol > 0:
                                daily_ratios.append(put_vol / call_vol)

                    if daily_ratios:
                        percentile = sum(1 for r in daily_ratios if r <= ratio) / len(daily_ratios) * 100
                        self.logger.debug(f"P/C percentile: {percentile:.1f}")
                        return percentile
        except Exception as e:
            self.logger.warning(f"Failed to calculate P/C percentile: {e}")

        # Default based on ratio value
        if ratio < 0.7:
            return 20.0  # Very low (bullish)
        elif ratio < 1.0:
            return 40.0  # Low
        elif ratio < 1.3:
            return 60.0  # Normal
        else:
            return 80.0  # High (bearish)


def create_market_stress_gatekeeper(
    ib_conn=None,
    severe_threshold: float = 80.0,
    high_threshold: float = 60.0,
    elevated_threshold: float = 30.0,
    delta_lake_path: str = "data/lake",
) -> MarketStressGatekeeper:
    """
    Factory function to create MarketStressGatekeeper.

    This is the recommended way to create the gatekeeper for production use.

    Args:
        ib_conn: IB connection for VIX futures data
        severe_threshold: Stress threshold for SEVERE mode (default: 80)
        high_threshold: Stress threshold for HIGH mode (default: 60)
        elevated_threshold: Stress threshold for ELEVATED mode (default: 30)
        delta_lake_path: Path to Delta Lake data directory

    Returns:
        MarketStressGatekeeper instance

    Example:
        >>> from v6.strategy_builder.decision_engine.market_stress_gatekeeper import (
        ...     create_market_stress_gatekeeper
        ... )
        >>>
        >>> gatekeeper = create_market_stress_gatekeeper()
        >>> stress_state = await gatekeeper.calculate_stress("SPY")
    """
    return MarketStressGatekeeper(
        ib_conn=ib_conn,
        severe_threshold=severe_threshold,
        high_threshold=high_threshold,
        elevated_threshold=elevated_threshold,
        delta_lake_path=delta_lake_path,
    )
