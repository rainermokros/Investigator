"""
Market Crowding Detector Module

This module provides market crowding and trade popularity detection by analyzing
open interest skew, put/call ratios, and volume spikes. Identifies when too many
traders are positioned the same way, which can diminish edge and increase exit risk.

Key features:
- CrowdingDetector: Analyze OI skew, put/call ratio, volume spikes
- Open interest skew: negative = crowded calls, positive = crowded puts
- Put/call ratio compared to 30-day distribution (5th/95th percentile)
- Volume spike detection: >2x 30-day average
- Crowding score: 0-100 quantifies trade popularity
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from deltalake import DeltaTable
from loguru import logger


@dataclass
class CrowdingMetrics:
    """Crowding metrics for a single symbol."""
    symbol: str
    crowding_score: float  # 0-100, higher = more crowded
    signal: str  # 'crowded_call', 'crowded_put', 'neutral'
    put_call_ratio: float
    pc_ratio_5th_pct: float  # 5th percentile for comparison
    pc_ratio_95th_pct: float  # 95th percentile for comparison
    volume_ratio: float  # current / 30-day average
    oi_skew: float  # (put_OI - call_OI) / total_OI
    timestamp: datetime


class CrowdingDetector:
    """
    Detect market crowding and trade popularity.

    Analyzes open interest skew, put/call ratios, and volume spikes to identify
    when too many traders are positioned the same way.

    Crowding indicators:
    - OI skew: (put_OI - call_OI) / total_OI
      - Negative = crowded calls (everyone bullish)
      - Positive = crowded puts (everyone bearish)
    - Put/call ratio: compared to 30-day distribution
      - < 5th percentile = crowded calls
      - > 95th percentile = crowded puts
    - Volume spike: current volume > 2x 30-day average
    - Crowding score: 0-100 (weighted combination of metrics)
    """

    # Default symbols to analyze
    DEFAULT_SYMBOLS = ['SPY', 'QQQ', 'IWM']

    # Crowding thresholds
    VOLUME_SPIKE_THRESHOLD = 2.0  # 2x average
    PC_RATIO_LOW_THRESHOLD = 0.05  # 5th percentile
    PC_RATIO_HIGH_THRESHOLD = 0.95  # 95th percentile

    def __init__(
        self,
        delta_lake_path: str = "v6/data/lake",
        option_snapshots_table: str = "option_snapshots",
        lookback_days: int = 30,
    ):
        """
        Initialize crowding detector.

        Args:
            delta_lake_path: Path to Delta Lake data lake
            option_snapshots_table: Name of option snapshots table
            lookback_days: Days to look back for historical comparison
        """
        self.delta_lake_path = Path(delta_lake_path)
        self.option_snapshots_path = self.delta_lake_path / option_snapshots_table
        self.lookback_days = lookback_days

        # Verify table exists
        if not DeltaTable.is_deltatable(str(self.option_snapshots_path)):
            logger.warning(
                f"Option snapshots table not found: {self.option_snapshots_path}. "
                "Crowding detection will return empty results."
            )

        logger.info(
            f"CrowdingDetector initialized: lookback={lookback_days} days, "
            f"table={option_snapshots_table}"
        )

    def detect_crowded_trades(
        self,
        symbols: Optional[List[str]] = None,
    ) -> Dict[str, Dict]:
        """
        Detect crowding across multiple symbols.

        Args:
            symbols: List of symbols to analyze (default: DEFAULT_SYMBOLS)

        Returns:
            Dict mapping symbol to crowding metrics:
            {
                'SPY': {
                    'crowding_score': 75,
                    'signal': 'crowded_call',
                    'put_call_ratio': 0.8,
                    'volume_ratio': 2.3,
                    'oi_skew': -0.15
                }
            }
        """
        if symbols is None:
            symbols = self.DEFAULT_SYMBOLS

        results = {}

        for symbol in symbols:
            try:
                metrics = self._analyze_symbol_crowding(symbol)
                if metrics:
                    results[symbol] = {
                        'crowding_score': metrics.crowding_score,
                        'signal': metrics.signal,
                        'put_call_ratio': metrics.put_call_ratio,
                        'volume_ratio': metrics.volume_ratio,
                        'oi_skew': metrics.oi_skew,
                    }
            except Exception as e:
                logger.error(f"Error analyzing crowding for {symbol}: {e}")
                continue

        logger.info(f"Detected crowding for {len(results)}/{len(symbols)} symbols")
        return results

    def _analyze_symbol_crowding(self, symbol: str) -> Optional[CrowdingMetrics]:
        """
        Analyze crowding for a single symbol.

        Args:
            symbol: Symbol to analyze

        Returns:
            CrowdingMetrics or None if insufficient data
        """
        # Load recent option data
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.lookback_days)

        try:
            option_data = self._load_option_data(symbol, start_date, end_date)
        except Exception as e:
            logger.error(f"Failed to load option data for {symbol}: {e}")
            return None

        if option_data.empty:
            logger.warning(f"No option data available for {symbol}")
            return None

        # Calculate metrics
        oi_skew = self.calculate_oi_skew(option_data)
        pc_analysis = self.analyze_put_call_ratio(symbol, option_data)
        volume_spike = self.detect_volume_spike(symbol, option_data)

        # Determine crowding signal
        signal = 'neutral'
        if pc_analysis['current'] < pc_analysis['5th_percentile']:
            signal = 'crowded_call'
        elif pc_analysis['current'] > pc_analysis['95th_percentile']:
            signal = 'crowded_put'

        # Calculate crowding score (0-100)
        crowding_score = self._calculate_crowding_score(
            oi_skew=oi_skew,
            pc_ratio=pc_analysis['current'],
            pc_5th=pc_analysis['5th_percentile'],
            pc_95th=pc_analysis['95th_percentile'],
            volume_ratio=volume_spike['ratio'] if volume_spike['detected'] else 1.0,
        )

        return CrowdingMetrics(
            symbol=symbol,
            crowding_score=crowding_score,
            signal=signal,
            put_call_ratio=pc_analysis['current'],
            pc_ratio_5th_pct=pc_analysis['5th_percentile'],
            pc_ratio_95th_pct=pc_analysis['95th_percentile'],
            volume_ratio=volume_spike['ratio'] if volume_spike['detected'] else 1.0,
            oi_skew=oi_skew,
            timestamp=datetime.now(),
        )

    def _load_option_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """
        Load option data from Delta Lake.

        Args:
            symbol: Symbol to load
            start_date: Start date
            end_date: End date

        Returns:
            DataFrame with option data
        """
        if not DeltaTable.is_deltatable(str(self.option_snapshots_path)):
            return pd.DataFrame()

        dt = DeltaTable(str(self.option_snapshots_path))

        # Load data for symbol and date range
        # Use Delta Lake's scan with filters for efficiency
        df = dt.to_pandas(
            filters=[
                ('symbol', '=', symbol),
                ('timestamp', '>=', start_date.isoformat()),
                ('timestamp', '<=', end_date.isoformat()),
            ],
            columns=['timestamp', 'strike', 'expiry', 'right', 'volume', 'open_interest'],
        )

        if df.empty:
            return pd.DataFrame()

        # Convert timestamp
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['date'] = df['timestamp'].dt.date

        return df

    def calculate_oi_skew(
        self,
        option_data: pd.DataFrame,
    ) -> float:
        """
        Calculate open interest skew.

        OI skew = (put_OI - call_OI) / total_OI

        Args:
            option_data: DataFrame with option data (latest snapshot)

        Returns:
            OI skew (negative = call crowding, positive = put crowding)
        """
        if option_data.empty:
            return 0.0

        # Get latest snapshot
        latest_timestamp = option_data['timestamp'].max()
        latest_data = option_data[option_data['timestamp'] == latest_timestamp]

        if latest_data.empty:
            return 0.0

        # Sum OI by option type
        call_oi = latest_data[latest_data['right'] == 'C']['open_interest'].sum()
        put_oi = latest_data[latest_data['right'] == 'P']['open_interest'].sum()
        total_oi = call_oi + put_oi

        if total_oi == 0:
            return 0.0

        skew = (put_oi - call_oi) / total_oi
        return skew

    def analyze_put_call_ratio(
        self,
        symbol: str,
        option_data: pd.DataFrame,
    ) -> Dict[str, float]:
        """
        Analyze put/call ratio compared to historical distribution.

        Args:
            symbol: Symbol to analyze
            option_data: DataFrame with option data

        Returns:
            Dict with current ratio, 5th percentile, 95th percentile
        """
        if option_data.empty:
            return {
                'current': 1.0,
                '5th_percentile': 0.8,
                '95th_percentile': 1.2,
            }

        # Calculate daily put/call ratio
        daily_pc = (
            option_data.groupby('date')
            .apply(
                lambda x: (
                    x[x['right'] == 'P']['open_interest'].sum()
                    / x[x['right'] == 'C']['open_interest'].sum()
                    if x[x['right'] == 'C']['open_interest'].sum() > 0
                    else 1.0
                )
            )
            .reset_index(name='pc_ratio')
        )

        if daily_pc.empty:
            return {
                'current': 1.0,
                '5th_percentile': 0.8,
                '95th_percentile': 1.2,
            }

        # Current ratio (latest day)
        current_ratio = daily_pc['pc_ratio'].iloc[-1]

        # Percentiles
        pct_5 = daily_pc['pc_ratio'].quantile(0.05)
        pct_95 = daily_pc['pc_ratio'].quantile(0.95)

        return {
            'current': float(current_ratio),
            '5th_percentile': float(pct_5),
            '95th_percentile': float(pct_95),
        }

    def detect_volume_spike(
        self,
        symbol: str,
        option_data: pd.DataFrame,
    ) -> Dict:
        """
        Detect volume spike (>2x 30-day average).

        Args:
            symbol: Symbol to analyze
            option_data: DataFrame with option data

        Returns:
            Dict with detected (bool), ratio (current/avg), current_vol, avg_vol
        """
        if option_data.empty:
            return {'detected': False, 'ratio': 0.0, 'current_vol': 0, 'avg_vol': 0}

        # Calculate daily total volume
        daily_volume = option_data.groupby('date')['volume'].sum().reset_index()

        if daily_volume.empty:
            return {'detected': False, 'ratio': 0.0, 'current_vol': 0, 'avg_vol': 0}

        # Current volume (latest day)
        current_vol = daily_volume['volume'].iloc[-1]

        # 30-day average (exclude latest day)
        if len(daily_volume) > 1:
            avg_vol = daily_volume['volume'].iloc[:-1].mean()
        else:
            avg_vol = current_vol

        if avg_vol == 0:
            return {'detected': False, 'ratio': 0.0, 'current_vol': current_vol, 'avg_vol': 0}

        ratio = current_vol / avg_vol
        detected = ratio >= self.VOLUME_SPIKE_THRESHOLD

        return {
            'detected': detected,
            'ratio': float(ratio),
            'current_vol': int(current_vol),
            'avg_vol': float(avg_vol),
        }

    def _calculate_crowding_score(
        self,
        oi_skew: float,
        pc_ratio: float,
        pc_5th: float,
        pc_95th: float,
        volume_ratio: float,
    ) -> float:
        """
        Calculate overall crowding score (0-100).

        Higher score = more crowded.

        Score components:
        - Put/call ratio extremeness: 0-50 points
        - Volume spike: 0-30 points
        - OI skew extremeness: 0-20 points

        Args:
            oi_skew: Open interest skew
            pc_ratio: Current put/call ratio
            pc_5th: 5th percentile put/call ratio
            pc_95th: 95th percentile put/call ratio
            volume_ratio: Volume ratio (current/avg)

        Returns:
            Crowding score (0-100)
        """
        score = 0.0

        # Put/call ratio extremeness (0-50 points)
        # Calculate how many standard deviations from the mean
        pc_range = pc_95th - pc_5th
        if pc_range > 0:
            if pc_ratio < pc_5th:
                # Crowded calls - how far below 5th percentile
                pct_below = (pc_5th - pc_ratio) / pc_range
                score += min(50, pct_below * 100)
            elif pc_ratio > pc_95th:
                # Crowded puts - how far above 95th percentile
                pct_above = (pc_ratio - pc_95th) / pc_range
                score += min(50, pct_above * 100)

        # Volume spike (0-30 points)
        if volume_ratio > 1.0:
            vol_score = min(30, (volume_ratio - 1.0) * 15)
            score += vol_score

        # OI skew extremeness (0-20 points)
        # Absolute skew > 0.3 is extreme
        skew_score = min(20, abs(oi_skew) * 66.67)
        score += skew_score

        return min(100.0, score)


def detect_crowded_trades(
    symbols: Optional[List[str]] = None,
    delta_lake_path: str = "v6/data/lake",
) -> Dict[str, Dict]:
    """
    Convenience function to detect crowded trades.

    Args:
        symbols: List of symbols to analyze (default: SPY, QQQ, IWM)
        delta_lake_path: Path to Delta Lake data lake

    Returns:
        Dict mapping symbol to crowding metrics
    """
    detector = CrowdingDetector(delta_lake_path=delta_lake_path)
    return detector.detect_crowded_trades(symbols=symbols)
