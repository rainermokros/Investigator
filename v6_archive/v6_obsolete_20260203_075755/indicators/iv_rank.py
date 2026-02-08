"""
IV Rank Calculator

Calculates Implied Volatility Rank (IVR) to adjust delta targets.
IVR = (Current IV - 52-week Low IV) / (52-week High IV - 52-week Low IV) × 100

Usage:
    iv_rank = IVRankCalculator()
    ivr = iv_rank.calculate('SPY')
    delta_target = iv_rank.adjust_delta(base_delta=0.18, iv_rank=ivr, strategy_type='iron_condor')
"""

import yaml
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import polars as pl
from deltalake import DeltaTable
from loguru import logger


class IVRankCalculator:
    """Calculate IV rank for delta adjustment."""

    def __init__(self, lookback_days: int = 60, config_path: Optional[str] = None):
        """
        Initialize IV rank calculator.

        Args:
            lookback_days: Historical period for IV rank (default 60 days)
            config_path: Path to strategy_deltas.yaml config file
        """
        self.lookback_days = lookback_days
        if config_path:
            self.config_path = Path(config_path)
        else:
            # Default to v6/config/strategy_deltas.yaml
            self.config_path = Path(__file__).parent.parent.parent.parent / "config" / "strategy_deltas.yaml"

    def calculate(self, symbol: str) -> float:
        """
        Calculate current IV rank for symbol.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)

        Returns:
            IV rank (0-100)
        """
        try:
            # Load historical IV data from market_bars table
            dt = DeltaTable('data/lake/market_bars')
            df = pl.from_pandas(dt.to_pandas())

            # Filter for symbol and lookback period
            cutoff_date = datetime.now() - timedelta(days=self.lookback_days)
            df_filtered = df.filter(
                (pl.col('symbol') == symbol) &
                (pl.col('timestamp') >= cutoff_date) &
                (pl.col('interval') == '1d')  # Daily bars
            )

            if df_filtered.is_empty():
                logger.warning(f"No IV data for {symbol}, defaulting to IVR=50")
                return 50.0

            # Get IV range (use 'iv' column with implied volatility data)
            # Filter out null IV values
            df_with_iv = df_filtered.filter(pl.col('iv').is_not_null())

            if df_with_iv.is_empty():
                logger.warning(f"No valid IV data for {symbol}, defaulting to IVR=50")
                return 50.0

            iv_high = df_with_iv.select(pl.col('iv').max()).item()
            iv_low = df_with_iv.select(pl.col('iv').min()).item()

            # Get most recent IV
            iv_current = df_with_iv.sort('timestamp', descending=True).row(0, named=True)['iv']

            # Calculate IV rank
            if iv_high == iv_low or iv_high is None or iv_low is None:
                logger.warning(f"No IV variation for {symbol}, defaulting to IVR=50")
                return 50.0

            iv_rank = ((iv_current - iv_low) / (iv_high - iv_low)) * 100

            # Clamp to 0-100 range
            iv_rank = max(0.0, min(100.0, iv_rank))

            logger.info(f"{symbol} IV Rank: {iv_rank:.1f}% "
                       f"(Current IV: {iv_current:.2f}, "
                       f"Range: {iv_low:.2f}-{iv_high:.2f})")

            return iv_rank

        except Exception as e:
            logger.error(f"Failed to calculate IV rank for {symbol}: {e}")
            return 50.0  # Default to middle

    def adjust_delta(
        self,
        base_delta: float,
        iv_rank: float,
        strategy_type: str
    ) -> float:
        """
        Adjust delta target based on IV rank.

        Args:
            base_delta: Base delta target (e.g., 0.18 for Iron Condor)
            iv_rank: Current IV rank (0-100)
            strategy_type: 'iron_condor', 'credit_spread', etc.

        Returns:
            Adjusted delta target

        Raises:
            ValueError: If strategy not supported in current IV tier
        """
        # Load IV adjustments from config
        try:
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
        except Exception as e:
            logger.error(f"Failed to load config from {self.config_path}: {e}")
            return base_delta  # Return unadjusted delta

        iv_adjustments = config.get('iv_rank_adjustments', {})

        # Determine IV tier
        if iv_rank >= 75:
            tier = iv_adjustments.get('very_high_iv', {})
        elif iv_rank >= 50:
            tier = iv_adjustments.get('high_iv', {})
        elif iv_rank >= 25:
            tier = iv_adjustments.get('moderate_iv', {})
        else:
            tier = iv_adjustments.get('low_iv', {})

        # Check if should use debit spreads instead
        if tier.get('use_debit_spreads', False):
            logger.warning(
                f"IV rank {iv_rank:.1f}% is too low for credit spreads. "
                f"Consider using debit spreads instead."
            )
            # Still return adjusted delta, but warn user

        # Determine delta key based on strategy type
        if strategy_type in ['iron_condor', 'iron_condor_45_21']:
            key = 'iron_condor_short_delta'
        elif strategy_type in ['credit_spread', 'bull_put_spread', 'bear_call_spread']:
            key = 'credit_spread_short_delta'
        elif strategy_type in ['put_spread']:
            key = 'credit_spread_short_delta'  # Use same as credit spread
        else:
            logger.warning(f"Unknown strategy type '{strategy_type}', using base delta")
            return base_delta

        # Get delta min/max from tier
        delta_min = tier.get(f'{key}_min')
        delta_max = tier.get(f'{key}_max')

        if delta_min is None or delta_max is None:
            logger.warning(
                f"{strategy_type} not configured for IV tier {tier.get('description', 'unknown')}. "
                f"Using base delta {base_delta:.2f}"
            )
            return base_delta

        # Return midpoint of range
        adjusted_delta = (delta_min + delta_max) / 2

        logger.info(
            f"Delta adjusted: {base_delta:.2f} → {adjusted_delta:.2f} "
            f"(IVR={iv_rank:.0f}%, tier={tier.get('description', 'unknown')})"
        )

        return adjusted_delta

    def get_iv_tier(self, iv_rank: float) -> dict:
        """
        Get IV tier configuration for given IV rank.

        Args:
            iv_rank: Current IV rank (0-100)

        Returns:
            Dictionary with tier configuration
        """
        try:
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            return {}

        iv_adjustments = config.get('iv_rank_adjustments', {})

        if iv_rank >= 75:
            return iv_adjustments.get('very_high_iv', {})
        elif iv_rank >= 50:
            return iv_adjustments.get('high_iv', {})
        elif iv_rank >= 25:
            return iv_adjustments.get('moderate_iv', {})
        else:
            return iv_adjustments.get('low_iv', {})

    def should_use_debit_spreads(self, iv_rank: float) -> bool:
        """
        Check if debit spreads are preferred over credit spreads based on IV rank.

        Args:
            iv_rank: Current IV rank (0-100)

        Returns:
            True if debit spreads are preferred
        """
        tier = self.get_iv_tier(iv_rank)
        return tier.get('use_debit_spreads', False)
