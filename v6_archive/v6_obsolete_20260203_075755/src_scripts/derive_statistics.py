"""
Derive Daily Statistics from Option Snapshots

This module calculates derived statistics from option snapshots data.
Runs daily (or on-demand) to compute IV ranges, percentiles, Greeks stats,
and other metrics that don't require real-time updates.

Usage:
    python -m src.v6.scripts.derive_statistics
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

import polars as pl
from loguru import logger

from v6.data.derived_statistics import DerivedStatisticsTable
from v6.data.option_snapshots import OptionSnapshotsTable


@dataclass
class DailyStatistics:
    """Container for daily derived statistics."""
    date: date
    symbol: str
    iv_min: float
    iv_max: float
    iv_mean: float
    iv_median: float
    iv_std: float
    iv_p25: float
    iv_p75: float
    iv_rank_30d: float
    iv_rank_60d: float
    iv_rank_90d: float
    iv_percentile_1y: float
    delta_mean: float
    gamma_mean: float
    theta_mean: float
    vega_mean: float
    volume_total: int
    open_interest_total: int
    put_call_ratio: float
    atm_iv_mean: float
    otom_iv_mean: float
    itm_iv_mean: float
    term_structure_slope: float
    vix_close: float
    underlying_close: float
    underlying_return: float
    volatility_20d: float
    trend_20d: float
    regime: str


class StatisticsCalculator:
    """
    Calculate daily derived statistics from option snapshots.

    Computes:
    - IV statistics (min, max, mean, median, std, percentiles)
    - IV ranks (30d, 60d, 90d, 1y)
    - Greeks statistics (mean delta, gamma, theta, vega)
    - Volume and open interest totals
    - Put/call ratio
    - ATM/OTM/ITM IV means
    - Term structure slope
    - Market regime classification
    """

    def __init__(
        self,
        snapshots_table: OptionSnapshotsTable,
        stats_table: DerivedStatisticsTable
    ):
        """
        Initialize statistics calculator.

        Args:
            snapshots_table: OptionSnapshotsTable instance
            stats_table: DerivedStatisticsTable instance
        """
        self.snapshots_table = snapshots_table
        self.stats_table = stats_table

    def calculate_day(
        self,
        target_date: Optional[date] = None,
        symbols: list[str] = ["SPY", "QQQ", "IWM"]
    ) -> pl.DataFrame:
        """
        Calculate derived statistics for a specific day.

        Args:
            target_date: Date to calculate (default: most recent trading day)
            symbols: List of symbols to process (default: SPY, QQQ, IWM)

        Returns:
            pl.DataFrame: Daily statistics for all symbols
        """
        if target_date is None:
            target_date = self._get_most_recent_trading_day()

        logger.info(f"Calculating derived statistics for {target_date}")

        stats_list = []

        for symbol in symbols:
            try:
                daily_stats = self._calculate_symbol_day(symbol, target_date)
                if daily_stats:
                    stats_list.append(daily_stats)
            except Exception as e:
                logger.error(f"Failed to calculate statistics for {symbol} on {target_date}: {e}")
                continue

        if not stats_list:
            logger.warning(f"No statistics calculated for {target_date}")
            return pl.DataFrame()

        # Convert to DataFrame
        stats_df = pl.DataFrame([s.__dict__ for s in stats_list])

        # Add updated timestamp
        stats_df = stats_df.with_columns([
            pl.lit(datetime.now()).alias("updated_at")
        ])

        logger.info(f"✓ Calculated {len(stats_df)} daily statistics records for {target_date}")

        return stats_df

    def _calculate_symbol_day(self, symbol: str, target_date: date) -> Optional[DailyStatistics]:
        """
        Calculate statistics for a single symbol on a specific day.

        Args:
            symbol: Underlying symbol
            target_date: Target date

        Returns:
            DailyStatistics: Calculated statistics or None if insufficient data
        """
        # Read option snapshots for the day
        dt = self.snapshots_table.get_table()

        # Read all data for symbol
        all_df = pl.from_pandas(dt.to_pandas()).filter(
            pl.col("symbol") == symbol
        )

        # Filter to target date
        start_of_day = datetime.combine(target_date, datetime.min.time())
        end_of_day = datetime.combine(target_date, datetime.max.time())

        day_df = all_df.filter(
            (pl.col("timestamp") >= start_of_day) &
            (pl.col("timestamp") <= end_of_day) &
            (pl.col("iv").is_not_null()) &
            (pl.col("iv") > 0)
        )

        if len(day_df) == 0:
            logger.warning(f"No option data found for {symbol} on {target_date}")
            return None

        # Calculate IV statistics
        iv_stats = self._calculate_iv_statistics(day_df, all_df, symbol, target_date)

        # Calculate Greeks statistics
        greeks_stats = self._calculate_greeks_statistics(day_df)

        # Calculate volume and OI
        volume_stats = self._calculate_volume_statistics(day_df)

        # Calculate put/call ratio
        put_call_ratio = self._calculate_put_call_ratio(day_df)

        # Calculate ATM/OTM/ITM IV means
        atm_iv, otom_iv, itm_iv = self._calculate_moneyness_iv(day_df)

        # Calculate term structure slope
        term_slope = self._calculate_term_structure_slope(day_df)

        # Get VIX and underlying price (use latest from day)
        vix_close = self._get_vix_close(day_df)
        underlying_close = self._get_underlying_close(day_df)

        # Calculate returns and volatility
        underlying_return, volatility_20d = self._calculate_return_volatility(
            all_df, target_date
        )

        # Calculate trend
        trend_20d = self._calculate_trend(all_df, target_date)

        # Classify market regime
        regime = self._classify_regime(
            iv_stats["iv_mean"],
            volatility_20d,
            trend_20d
        )

        return DailyStatistics(
            date=target_date,
            symbol=symbol,
            iv_min=iv_stats["iv_min"],
            iv_max=iv_stats["iv_max"],
            iv_mean=iv_stats["iv_mean"],
            iv_median=iv_stats["iv_median"],
            iv_std=iv_stats["iv_std"],
            iv_p25=iv_stats["iv_p25"],
            iv_p75=iv_stats["iv_p75"],
            iv_rank_30d=iv_stats["iv_rank_30d"],
            iv_rank_60d=iv_stats["iv_rank_60d"],
            iv_rank_90d=iv_stats["iv_rank_90d"],
            iv_percentile_1y=iv_stats["iv_percentile_1y"],
            delta_mean=greeks_stats["delta_mean"],
            gamma_mean=greeks_stats["gamma_mean"],
            theta_mean=greeks_stats["theta_mean"],
            vega_mean=greeks_stats["vega_mean"],
            volume_total=volume_stats["volume_total"],
            open_interest_total=volume_stats["oi_total"],
            put_call_ratio=put_call_ratio,
            atm_iv_mean=atm_iv,
            otom_iv_mean=otom_iv,
            itm_iv_mean=itm_iv,
            term_structure_slope=term_slope,
            vix_close=vix_close,
            underlying_close=underlying_close,
            underlying_return=underlying_return,
            volatility_20d=volatility_20d,
            trend_20d=trend_20d,
            regime=regime
        )

    def _calculate_iv_statistics(
        self,
        day_df: pl.DataFrame,
        all_df: pl.DataFrame,
        symbol: str,
        target_date: date
    ) -> dict:
        """Calculate IV statistics for the day."""
        iv_col = day_df.select("iv")

        iv_min = iv_col.select(pl.col("iv").min()).item()
        iv_max = iv_col.select(pl.col("iv").max()).item()
        iv_mean = iv_col.select(pl.col("iv").mean()).item()
        iv_median = iv_col.select(pl.col("iv").median()).item()
        iv_std = iv_col.select(pl.col("iv").std()).item()
        iv_p25 = iv_col.select(pl.col("iv").quantile(0.25)).item()
        iv_p75 = iv_col.select(pl.col("iv").quantile(0.75)).item()

        # Calculate IV ranks using historical data
        iv_rank_30d = self._calculate_iv_rank(all_df, symbol, target_date, 30, iv_mean)
        iv_rank_60d = self._calculate_iv_rank(all_df, symbol, target_date, 60, iv_mean)
        iv_rank_90d = self._calculate_iv_rank(all_df, symbol, target_date, 90, iv_mean)
        iv_percentile_1y = self._calculate_iv_rank(all_df, symbol, target_date, 252, iv_mean)

        return {
            "iv_min": iv_min,
            "iv_max": iv_max,
            "iv_mean": iv_mean,
            "iv_median": iv_median,
            "iv_std": iv_std,
            "iv_p25": iv_p25,
            "iv_p75": iv_p75,
            "iv_rank_30d": iv_rank_30d,
            "iv_rank_60d": iv_rank_60d,
            "iv_rank_90d": iv_rank_90d,
            "iv_percentile_1y": iv_percentile_1y,
        }

    def _calculate_iv_rank(
        self,
        all_df: pl.DataFrame,
        symbol: str,
        target_date: date,
        lookback_days: int,
        current_iv: float
    ) -> float:
        """
        Calculate IV rank over lookback period.

        IV Rank = (Current IV - Min IV) / (Max IV - Min IV) * 100
        """
        start_date = target_date - timedelta(days=lookback_days * 2)  # Get more data for safety

        # Filter historical data
        hist_df = all_df.filter(
            (pl.col("timestamp") >= datetime.combine(start_date, datetime.min.time())) &
            (pl.col("timestamp") < datetime.combine(target_date, datetime.min.time())) &
            (pl.col("iv").is_not_null()) &
            (pl.col("iv") > 0)
        )

        if len(hist_df) < 10:  # Need minimum data
            return 50.0  # Default to middle

        # Calculate daily IV means using group_by
        daily_iv = hist_df.with_columns([
            pl.col("timestamp").dt.truncate("1d").alias("date")
        ]).group_by("date").agg(
            pl.col("iv").mean().alias("daily_iv")
        ).drop_nulls().tail(lookback_days)

        if len(daily_iv) < 10:
            return 50.0

        iv_min = daily_iv.select(pl.col("daily_iv").min()).item()
        iv_max = daily_iv.select(pl.col("daily_iv").max()).item()

        if iv_max - iv_min == 0:
            return 50.0

        iv_rank = ((current_iv - iv_min) / (iv_max - iv_min)) * 100

        return max(0.0, min(100.0, iv_rank))  # Clamp to 0-100

    def _calculate_greeks_statistics(self, day_df: pl.DataFrame) -> dict:
        """Calculate Greeks statistics for the day."""
        return {
            "delta_mean": day_df.select(pl.col("delta").mean()).item() or 0.0,
            "gamma_mean": day_df.select(pl.col("gamma").mean()).item() or 0.0,
            "theta_mean": day_df.select(pl.col("theta").mean()).item() or 0.0,
            "vega_mean": day_df.select(pl.col("vega").mean()).item() or 0.0,
        }

    def _calculate_volume_statistics(self, day_df: pl.DataFrame) -> dict:
        """Calculate volume and open interest statistics."""
        return {
            "volume_total": day_df.select(pl.col("volume").fill_null(0).sum()).item(),
            "oi_total": day_df.select(pl.col("open_interest").fill_null(0).sum()).item(),
        }

    def _calculate_put_call_ratio(self, day_df: pl.DataFrame) -> float:
        """Calculate put/call volume ratio."""
        put_volume = day_df.filter(
            pl.col("right") == "P"
        ).select(pl.col("volume").fill_null(0).sum()).item() or 0

        call_volume = day_df.filter(
            pl.col("right") == "C"
        ).select(pl.col("volume").fill_null(0).sum()).item() or 0

        if call_volume == 0:
            return 0.0

        return put_volume / call_volume

    def _calculate_moneyness_iv(self, day_df: pl.DataFrame) -> tuple[float, float, float]:
        """Calculate ATM, OTM, and ITM IV means."""
        # ATM: delta between -0.3 and -0.2 for puts, 0.2-0.3 for calls
        # ITM: delta < -0.5 for puts, > 0.5 for calls
        # OTM: delta > -0.2 for puts, < 0.2 for calls

        atm_iv = day_df.filter(
            pl.col("delta").is_between(-0.3, -0.2) |
            pl.col("delta").is_between(0.2, 0.3)
        ).select(pl.col("iv").mean()).item() or 0.0

        itm_iv = day_df.filter(
            (pl.col("delta") < -0.5) | (pl.col("delta") > 0.5)
        ).select(pl.col("iv").mean()).item() or 0.0

        otom_iv = day_df.filter(
            (pl.col("right") == "P") & (pl.col("delta") > -0.2) |
            (pl.col("right") == "C") & (pl.col("delta") < 0.2)
        ).select(pl.col("iv").mean()).item() or 0.0

        return atm_iv, otom_iv, itm_iv

    def _calculate_term_structure_slope(self, day_df: pl.DataFrame) -> float:
        """
        Calculate IV term structure slope.

        Positive slope = contango (higher IV for longer expiries)
        Negative slope = backwardation
        """
        # Group by expiry and calculate mean IV
        expiry_iv = day_df.group_by("expiry").agg(
            pl.col("iv").mean().alias("mean_iv")
        ).sort("expiry")

        if len(expiry_iv) < 2:
            return 0.0

        # Calculate slope between first and last expiry
        first_iv = expiry_iv.row(0)[1]
        last_iv = expiry_iv.row(-1)[1]

        return last_iv - first_iv

    def _get_vix_close(self, day_df: pl.DataFrame) -> float:
        """Get VIX close price (placeholder - would need VIX data)."""
        # This would require VIX option chain or index data
        # For now, return 0 as placeholder
        return 0.0

    def _get_underlying_close(self, day_df: pl.DataFrame) -> float:
        """
        Estimate underlying close price from ATM options.

        Uses put-call parity or midpoint of ATM strikes.
        """
        # Get ATM strikes (delta near 0)
        atm_strikes = day_df.filter(
            pl.col("delta").is_between(-0.1, 0.1)
        ).select("strike").unique()

        if len(atm_strikes) > 0:
            return atm_strikes.row(0)[0]

        # Fallback: use mean of all strikes
        return day_df.select(pl.col("strike").mean()).item()

    def _calculate_return_volatility(
        self,
        all_df: pl.DataFrame,
        target_date: date
    ) -> tuple[float, float]:
        """
        Calculate daily return and 20-day volatility.

        Returns:
            tuple: (daily_return, volatility_20d)
        """
        # Get daily underlying prices
        start_date = target_date - timedelta(days=30)

        daily_prices = all_df.filter(
            (pl.col("timestamp") >= datetime.combine(start_date, datetime.min.time())) &
            (pl.col("timestamp") <= datetime.combine(target_date, datetime.max.time()))
        ).with_columns([
            pl.col("timestamp").dt.truncate("1d").alias("date")
        ]).group_by("date").agg(
            pl.col("strike").mean().alias("underlying_price")
        ).drop_nulls().sort("date")

        if len(daily_prices) < 2:
            return 0.0, 0.0

        # Calculate daily returns
        returns_df = daily_prices.with_columns([
            pl.col("underlying_price").pct_change().alias("return")
        ]).drop_nulls()

        if len(returns_df) == 0:
            return 0.0, 0.0

        # Latest daily return
        daily_return = returns_df.select(pl.col("return")).row(-1)[0] or 0.0

        # 20-day volatility (annualized std of returns)
        if len(returns_df) >= 20:
            recent_returns = returns_df.tail(20)
            volatility = recent_returns.select(
                pl.col("return").std() * (252 ** 0.5)
            ).item()
        else:
            volatility = returns_df.select(
                pl.col("return").std() * (252 ** 0.5)
            ).item()

        return daily_return, volatility or 0.0

    def _calculate_trend(self, all_df: pl.DataFrame, target_date: date) -> float:
        """
        Calculate 20-day trend using linear regression slope.

        Returns:
            float: Trend strength (positive = uptrend, negative = downtrend)
        """
        start_date = target_date - timedelta(days=25)

        daily_prices = all_df.filter(
            (pl.col("timestamp") >= datetime.combine(start_date, datetime.min.time())) &
            (pl.col("timestamp") <= datetime.combine(target_date, datetime.max.time()))
        ).with_columns([
            pl.col("timestamp").dt.truncate("1d").alias("date")
        ]).group_by("date").agg(
            pl.col("strike").mean().alias("underlying_price")
        ).drop_nulls().sort("date").tail(20)

        if len(daily_prices) < 10:
            return 0.0

        # Simple linear regression slope
        prices = daily_prices.select("underlying_price").to_series().to_list()
        n = len(prices)

        # Calculate slope
        x_mean = (n - 1) / 2
        y_mean = sum(prices) / n

        numerator = sum((i - x_mean) * (prices[i] - y_mean) for i in range(n))
        denominator = sum((i - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            return 0.0

        slope = numerator / denominator

        # Normalize by mean price
        trend = slope / y_mean if y_mean != 0 else 0.0

        return trend

    def _classify_regime(
        self,
        iv_mean: float,
        volatility_20d: float,
        trend_20d: float
    ) -> str:
        """
        Classify market regime based on volatility and trend.

        Regimes:
        - low_vol: IV and volatility below average
        - high_vol: IV and volatility above average
        - trending: Strong directional movement (trend > threshold)
        - range_bound: Low volatility, no clear trend
        """
        # These thresholds could be calibrated based on historical data
        vol_threshold = 0.20  # 20% annualized
        trend_threshold = 0.01  # 1% daily trend

        if volatility_20d > vol_threshold:
            return "high_vol"
        elif abs(trend_20d) > trend_threshold:
            return "trending"
        elif volatility_20d < vol_threshold * 0.7:
            return "low_vol"
        else:
            return "range_bound"

    def _get_most_recent_trading_day(self) -> date:
        """Get the most recent trading day (excluding weekends)."""
        today = date.today()

        # If today is weekend, go back to Friday
        if today.weekday() == 5:  # Saturday
            return today - timedelta(days=1)
        elif today.weekday() == 6:  # Sunday
            return today - timedelta(days=2)

        # If it's before market close, use yesterday
        current_time = datetime.now().time()
        market_close = datetime.strptime("16:00:00", "%H:%M:%S").time()

        if current_time < market_close:
            return today - timedelta(days=1)

        return today

    def calculate_and_save(
        self,
        target_date: Optional[date] = None,
        symbols: list[str] = ["SPY", "QQQ", "IWM"],
        overwrite: bool = False
    ) -> int:
        """
        Calculate statistics and save to Delta Lake.

        Args:
            target_date: Date to calculate (default: most recent trading day)
            symbols: List of symbols to process
            overwrite: Whether to overwrite existing data

        Returns:
            int: Number of statistics records saved
        """
        # Calculate statistics
        stats_df = self.calculate_day(target_date, symbols)

        if len(stats_df) == 0:
            return 0

        # Save to Delta Lake
        if overwrite:
            self.stats_table.overwrite_day(stats_df)
        else:
            return self.stats_table.write_statistics(stats_df)

        return len(stats_df)


def main():
    """Main entry point for standalone execution."""
    from loguru import logger

    # Configure logging
    logger.remove()
    logger.add(
        "logs/derive_statistics.log",
        rotation="10 MB",
        level="INFO",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}"
    )
    logger.add(lambda msg: print(msg, end=""), level="INFO")

    logger.info("Starting derived statistics calculation...")

    # Create tables
    snapshots_table = OptionSnapshotsTable()
    stats_table = DerivedStatisticsTable()

    # Create calculator
    calculator = StatisticsCalculator(snapshots_table, stats_table)

    # Calculate for most recent trading day
    try:
        records_saved = calculator.calculate_and_save(overwrite=True)

        if records_saved > 0:
            logger.info(f"✓ Successfully calculated and saved {records_saved} statistics records")
        else:
            logger.warning("No statistics records saved (may be missing data)")

        # Print summary
        summary = stats_table.get_statistics_summary()
        logger.info(f"Statistics table summary: {summary}")

    except Exception as e:
        logger.error(f"Failed to calculate derived statistics: {e}")
        raise

    logger.info("Derived statistics calculation complete!")


if __name__ == "__main__":
    main()
