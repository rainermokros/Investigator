"""
Multi-Symbol Correlation Matrix Tracker Module

This module provides correlation matrix calculation and tracking for all traded symbols.
Monitors correlation spikes (assets moving together) and divergences (correlated assets
decoupling) to identify market regime changes and potential crowding.

Key features:
- CorrelationMatrix: Calculate 20-day rolling correlations for all symbol pairs
- Correlation spike detection: >0.9 correlation or z-score >2
- Divergence detection: correlated pairs breaking down (correlation drops >0.4)
- Hierarchical clustering for 70+ symbol visualization
- Delta Lake persistence for correlation history
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from deltalake import DeltaTable, write_deltalake
from loguru import logger
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform


@dataclass
class CorrelationPair:
    """Correlation metrics for a symbol pair."""
    symbol1: str
    symbol2: str
    correlation: float
    z_score: float  # deviation from historical mean
    is_spike: bool  # correlation > 0.9 or z-score > 2
    is_divergence: bool  # correlation breakdown from baseline
    timestamp: datetime


@dataclass
class CorrelationCluster:
    """Cluster of correlated symbols."""
    cluster_id: int
    symbols: List[str]
    avg_correlation: float
    size: int


class CorrelationMatrix:
    """
    Calculate and track multi-symbol correlation matrix.

    Monitors correlation across all traded symbols to identify:
    - Correlation spikes: assets moving together (risk-on/risk-off)
    - Divergences: correlated assets decoupling (regime change, news, data issue)

    Uses 20-day rolling window for correlation calculation with 60-day baseline
    for z-score and divergence detection.
    """

    # Default symbols (major ETFs)
    DEFAULT_SYMBOLS = [
        'SPY', 'QQQ', 'IWM', 'DIA', 'VTI', 'VOO', 'GLD', 'SLV', 'TLT',
        'XLF', 'XLK', 'XLE', 'XLV', 'XLI', 'XLU', 'XLRE', 'XLY', 'XLP',
        'XBI', 'ITB', 'KBE', 'KRE', 'SMH', 'SOXX', 'IBB', 'GDX', 'EEM',
        'EFA', 'VWO', 'VEA', 'VGK', 'VPL', 'VNQ', 'SCHD', 'DVY', 'VYM',
    ]

    # Correlation thresholds
    CORRELATION_WINDOW = 20  # days
    BASELINE_WINDOW = 60  # days for z-score calculation
    SPIKE_THRESHOLD = 0.9  # correlation threshold for spike
    Z_SCORE_THRESHOLD = 2.0  # z-score threshold for spike
    DIVERGENCE_THRESHOLD = 0.4  # correlation drop threshold for divergence
    BASELINE_CORRELATION = 0.8  # baseline correlation for divergence detection

    # Missing data threshold
    MAX_MISSING_PCT = 0.20  # drop symbols with >20% missing data

    def __init__(
        self,
        delta_lake_path: str = "v6/data/lake",
        symbols: Optional[List[str]] = None,
        market_data_table: str = "market_data_daily",
        correlation_history_table: str = "correlation_history",
    ):
        """
        Initialize correlation matrix tracker.

        Args:
            delta_lake_path: Path to Delta Lake data lake
            symbols: List of symbols to track (default: DEFAULT_SYMBOLS)
            market_data_table: Name of market data table
            correlation_history_table: Name of correlation history table
        """
        self.delta_lake_path = Path(delta_lake_path)
        self.market_data_path = self.delta_lake_path / market_data_table
        self.correlation_history_path = self.delta_lake_path / correlation_history_table
        self.symbols = symbols if symbols is not None else self.DEFAULT_SYMBOLS.copy()

        # Cache for correlation matrix
        self._cached_matrix: Optional[pd.DataFrame] = None
        self._cache_timestamp: Optional[datetime] = None
        self._cache_ttl = timedelta(hours=1)  # Cache for 1 hour

        # Ensure correlation history table exists
        self._ensure_correlation_history_table()

        logger.info(
            f"CorrelationMatrix initialized: {len(self.symbols)} symbols, "
            f"market_data={market_data_table}, history={correlation_history_table}"
        )

    def _ensure_correlation_history_table(self) -> None:
        """Create correlation history table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.correlation_history_path)):
            return

        # Create empty DataFrame with proper schema
        empty_df = pd.DataFrame({
            'date': pd.Series(dtype='datetime64[ns]'),
            'symbol1': pd.Series(dtype='str'),
            'symbol2': pd.Series(dtype='str'),
            'correlation': pd.Series(dtype='float64'),
            'z_score': pd.Series(dtype='float64'),
        })

        # Create empty table with a single dummy row (will be removed)
        dummy_df = pd.DataFrame([{
            'date': datetime.now(),
            'symbol1': 'DUMMY',
            'symbol2': 'DUMMY',
            'correlation': 0.0,
            'z_score': 0.0,
        }])

        write_deltalake(
            str(self.correlation_history_path),
            dummy_df,
            mode="overwrite",
        )

        # Remove the dummy row
        dt = DeltaTable(str(self.correlation_history_path))
        dt.delete("symbol1 = 'DUMMY'")

        logger.info(f"✓ Created Delta Lake table: {self.correlation_history_path}")

    def calculate_correlation_matrix(
        self,
        window_days: int = CORRELATION_WINDOW,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """
        Calculate correlation matrix for all symbol pairs.

        Args:
            window_days: Rolling window size in days
            use_cache: Use cached matrix if available (default: True)

        Returns:
            DataFrame with correlation matrix (symbols as index and columns)
        """
        # Check cache
        if use_cache and self._cached_matrix is not None:
            if self._cache_timestamp is not None:
                age = datetime.now() - self._cache_timestamp
                if age < self._cache_ttl:
                    logger.debug("Using cached correlation matrix")
                    return self._cached_matrix.copy()

        # Load market data
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.BASELINE_WINDOW + window_days)

        price_data = self._load_price_data(start_date, end_date)

        if price_data.empty:
            logger.warning("No price data available for correlation calculation")
            return pd.DataFrame()

        # Calculate returns
        returns = self._calculate_returns(price_data)

        if returns.empty:
            logger.warning("No returns data available for correlation calculation")
            return pd.DataFrame()

        # Calculate correlation matrix
        corr_matrix = returns.tail(window_days).corr()

        # Update cache
        self._cached_matrix = corr_matrix.copy()
        self._cache_timestamp = datetime.now()

        logger.info(
            f"Calculated correlation matrix: {len(corr_matrix)} symbols, "
            f"window={window_days} days"
        )

        return corr_matrix

    def detect_correlation_spike(
        self,
        window_days: int = CORRELATION_WINDOW,
        top_n: int = 10,
    ) -> List[CorrelationPair]:
        """
        Detect correlation spikes (highly correlated pairs).

        Args:
            window_days: Rolling window size
            top_n: Return top N pairs by correlation

        Returns:
            List of CorrelationPair with spikes
        """
        # Get current correlation matrix
        corr_matrix = self.calculate_correlation_matrix(window_days=window_days)

        if corr_matrix.empty:
            return []

        # Load historical data for z-score calculation
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.BASELINE_WINDOW + window_days)
        price_data = self._load_price_data(start_date, end_date)

        if price_data.empty:
            return []

        returns = self._calculate_returns(price_data)

        # Calculate rolling correlations for z-score baseline
        rolling_corrs = {}
        for i, sym1 in enumerate(corr_matrix.columns):
            for j, sym2 in enumerate(corr_matrix.columns):
                if i >= j:  # Only upper triangle (avoid duplicates)
                    continue

                # Skip if insufficient data
                if sym1 not in returns.columns or sym2 not in returns.columns:
                    continue

                # Calculate rolling correlations
                rolling_corr = (
                    returns[[sym1, sym2]]
                    .rolling(window=window_days)
                    .corr()
                    .unstack()[sym1][sym2]
                )

                if len(rolling_corr) > 0:
                    rolling_corrs[(sym1, sym2)] = rolling_corr

        # Detect spikes
        spikes = []
        for (sym1, sym2), rolling_corr in rolling_corrs.items():
            current_corr = corr_matrix.loc[sym1, sym2]

            # Calculate z-score
            hist_mean = rolling_corr.mean()
            hist_std = rolling_corr.std()

            if hist_std > 0:
                z_score = abs((current_corr - hist_mean) / hist_std)
            else:
                z_score = 0.0

            # Check thresholds
            is_spike = (
                current_corr >= self.SPIKE_THRESHOLD
                or z_score >= self.Z_SCORE_THRESHOLD
            )

            if is_spike:
                spikes.append(
                    CorrelationPair(
                        symbol1=sym1,
                        symbol2=sym2,
                        correlation=float(current_corr),
                        z_score=float(z_score),
                        is_spike=True,
                        is_divergence=False,
                        timestamp=datetime.now(),
                    )
                )

        # Sort by correlation and return top N
        spikes.sort(key=lambda x: x.correlation, reverse=True)

        logger.info(f"Detected {len(spikes)} correlation spikes, returning top {top_n}")

        return spikes[:top_n]

    def detect_divergences(
        self,
        window_days: int = CORRELATION_WINDOW,
    ) -> List[CorrelationPair]:
        """
        Detect divergences (correlated pairs breaking down).

        Args:
            window_days: Rolling window size

        Returns:
            List of CorrelationPair with divergences
        """
        # Get current correlation matrix
        corr_matrix = self.calculate_correlation_matrix(window_days=window_days)

        if corr_matrix.empty:
            return []

        # Load historical data for baseline
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.BASELINE_WINDOW + window_days)
        price_data = self._load_price_data(start_date, end_date)

        if price_data.empty:
            return []

        returns = self._calculate_returns(price_data)

        divergences = []
        for i, sym1 in enumerate(corr_matrix.columns):
            for j, sym2 in enumerate(corr_matrix.columns):
                if i >= j:  # Only upper triangle
                    continue

                # Skip if insufficient data
                if sym1 not in returns.columns or sym2 not in returns.columns:
                    continue

                # Calculate historical correlations
                rolling_corr = (
                    returns[[sym1, sym2]]
                    .rolling(window=window_days)
                    .corr()
                    .unstack()[sym1][sym2]
                )

                if len(rolling_corr) < 2:
                    continue

                # Current correlation
                current_corr = corr_matrix.loc[sym1, sym2]

                # Baseline correlation (60-day average)
                baseline_corr = rolling_corr.mean()

                # Check if baseline was high and now dropped
                if (
                    baseline_corr >= self.BASELINE_CORRELATION
                    and current_corr < baseline_corr - self.DIVERGENCE_THRESHOLD
                ):
                    # Calculate z-score
                    hist_std = rolling_corr.std()
                    if hist_std > 0:
                        z_score = (current_corr - baseline_corr) / hist_std
                    else:
                        z_score = 0.0

                    divergences.append(
                        CorrelationPair(
                            symbol1=sym1,
                            symbol2=sym2,
                            correlation=float(current_corr),
                            z_score=float(z_score),
                            is_spike=False,
                            is_divergence=True,
                            timestamp=datetime.now(),
                        )
                    )

        # Sort by correlation drop magnitude
        divergences.sort(key=lambda x: x.z_score)

        logger.info(f"Detected {len(divergences)} correlation divergences")

        return divergences

    def track_correlation_trend(
        self,
        pair: Tuple[str, str],
        window_days: int = CORRELATION_WINDOW,
    ) -> Dict[str, any]:
        """
        Track correlation trend for a specific pair.

        Args:
            pair: Tuple of (symbol1, symbol2)
            window_days: Rolling window size

        Returns:
            Dict with trend analysis: direction, current, mean, std, change
        """
        sym1, sym2 = pair

        # Load data
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.BASELINE_WINDOW + window_days)
        price_data = self._load_price_data(start_date, end_date)

        if price_data.empty or sym1 not in price_data.columns or sym2 not in price_data.columns:
            return {
                'pair': f"{sym1}-{sym2}",
                'direction': 'unknown',
                'current': None,
                'mean': None,
                'std': None,
                'change': None,
            }

        # Calculate returns and rolling correlation
        returns = self._calculate_returns(price_data[[sym1, sym2]])
        rolling_corr = (
            returns[[sym1, sym2]]
            .rolling(window=window_days)
            .corr()
            .unstack()[sym1][sym2]
        )

        if len(rolling_corr) < 2:
            return {
                'pair': f"{sym1}-{sym2}",
                'direction': 'insufficient_data',
                'current': None,
                'mean': None,
                'std': None,
                'change': None,
            }

        # Trend analysis
        current = rolling_corr.iloc[-1]
        mean = rolling_corr.mean()
        std = rolling_corr.std()
        change = current - rolling_corr.iloc[-2] if len(rolling_corr) >= 2 else 0.0

        # Determine direction
        if std > 0:
            z_score = (current - mean) / std
            if z_score > 1.0:
                direction = 'increasing'
            elif z_score < -1.0:
                direction = 'decreasing'
            else:
                direction = 'stable'
        else:
            direction = 'stable'

        return {
            'pair': f"{sym1}-{sym2}",
            'direction': direction,
            'current': float(current),
            'mean': float(mean),
            'std': float(std),
            'change': float(change),
        }

    def cluster_symbols(
        self,
        window_days: int = CORRELATION_WINDOW,
        n_clusters: int = 10,
    ) -> List[CorrelationCluster]:
        """
        Cluster symbols by correlation using hierarchical clustering.

        Useful for visualization with 70+ symbols.

        Args:
            window_days: Rolling window size
            n_clusters: Number of clusters to create

        Returns:
            List of CorrelationCluster
        """
        # Get correlation matrix
        corr_matrix = self.calculate_correlation_matrix(window_days=window_days)

        if corr_matrix.empty or len(corr_matrix) < 2:
            return []

        # Convert correlation to distance (1 - corr)
        distance_matrix = 1 - corr_matrix.abs()

        # Hierarchical clustering
        linkage_matrix = linkage(
            squareform(distance_matrix.values),
            method='average',
        )

        # Cut into clusters
        cluster_labels = fcluster(
            linkage_matrix,
            t=n_clusters,
            criterion='maxclust',
        )

        # Analyze clusters
        clusters = []
        for cluster_id in range(1, n_clusters + 1):
            # Get symbols in this cluster
            symbols_in_cluster = [
                corr_matrix.columns[i]
                for i, label in enumerate(cluster_labels)
                if label == cluster_id
            ]

            if not symbols_in_cluster:
                continue

            # Calculate average correlation within cluster
            if len(symbols_in_cluster) > 1:
                cluster_corr = corr_matrix.loc[symbols_in_cluster, symbols_in_cluster]
                avg_corr = cluster_corr.values[np.triu_indices_from(cluster_corr.values, k=1)].mean()
            else:
                avg_corr = 1.0  # Single symbol is perfectly correlated with itself

            clusters.append(
                CorrelationCluster(
                    cluster_id=cluster_id,
                    symbols=symbols_in_cluster,
                    avg_correlation=float(avg_corr),
                    size=len(symbols_in_cluster),
                )
            )

        logger.info(f"Clustered {len(corr_matrix)} symbols into {len(clusters)} clusters")

        return clusters

    def _load_price_data(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """
        Load price data from Delta Lake.

        Args:
            start_date: Start date
            end_date: End date

        Returns:
            DataFrame with price data (symbols as columns, dates as index)
        """
        # Check if table exists (market_data_daily may not exist yet)
        # Use option_snapshots as fallback
        table_path = self.delta_lake_path / "market_data_daily"

        if not DeltaTable.is_deltatable(str(table_path)):
            # Fallback to option_snapshots for underlying prices
            table_path = self.delta_lake_path / "option_snapshots"
            if not DeltaTable.is_deltatable(str(table_path)):
                logger.warning("No market data tables found for correlation calculation")
                return pd.DataFrame()

            # Load from option_snapshots (get underlying prices)
            try:
                dt = DeltaTable(str(table_path))
                df = dt.to_pandas(
                    filters=[
                        ('timestamp', '>=', start_date.isoformat()),
                        ('timestamp', '<=', end_date.isoformat()),
                    ],
                    columns=['timestamp', 'symbol', 'close'] if 'close' in dt.schema().field_names else ['timestamp', 'symbol'],
                )
            except Exception as e:
                logger.error(f"Failed to load from option_snapshots: {e}")
                return pd.DataFrame()

            # Note: option_snapshots may not have close price for underlying
            # This is a fallback - ideally market_data_daily exists
            logger.warning("Using option_snapshots (no underlying prices available)")
            return pd.DataFrame()

        # Load from market_data_daily
        try:
            dt = DeltaTable(str(table_path))
            df = dt.to_pandas(
                filters=[
                    ('date', '>=', start_date.date()),
                    ('date', '<=', end_date.date()),
                ],
            )
        except Exception as e:
            logger.error(f"Failed to load market data: {e}")
            return pd.DataFrame()

        if df.empty:
            return pd.DataFrame()

        # Pivot to have symbols as columns
        # Assuming schema: date, symbol, close (or similar)
        if 'close' not in df.columns:
            logger.warning("Price data missing 'close' column")
            return pd.DataFrame()

        # Pivot: index=date, columns=symbol, values=close
        price_data = df.pivot(index='date', columns='symbol', values='close')

        # Filter to symbols we're tracking
        available_symbols = [s for s in self.symbols if s in price_data.columns]
        price_data = price_data[available_symbols]

        # Drop symbols with too much missing data
        missing_pct = price_data.isnull().sum() / len(price_data)
        valid_symbols = missing_pct[missing_pct <= self.MAX_MISSING_PCT].index.tolist()
        price_data = price_data[valid_symbols]

        # Forward fill missing values
        price_data = price_data.ffill()

        return price_data

    def _calculate_returns(self, price_data: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate daily returns from price data.

        Args:
            price_data: DataFrame with prices

        Returns:
            DataFrame with daily returns
        """
        return price_data.pct_change().dropna()

    def save_correlation_history(self, corr_matrix: pd.DataFrame) -> None:
        """
        Save correlation matrix to history table.

        Args:
            corr_matrix: Correlation matrix to save
        """
        if corr_matrix.empty:
            return

        # Convert to long format
        records = []
        today = datetime.now().date()

        for i, sym1 in enumerate(corr_matrix.columns):
            for j, sym2 in enumerate(corr_matrix.columns):
                if i >= j:  # Only upper triangle
                    continue

                records.append({
                    'date': today,
                    'symbol1': sym1,
                    'symbol2': sym2,
                    'correlation': float(corr_matrix.loc[sym1, sym2]),
                    'z_score': 0.0,  # Would need historical data to calculate
                })

        if not records:
            return

        # Write to Delta Lake
        history_df = pd.DataFrame(records)

        # Check if table exists and upsert
        if DeltaTable.is_deltatable(str(self.correlation_history_path)):
            dt = DeltaTable(str(self.correlation_history_path))

            # Delete existing records for today
            dt.delete(
                f"date = '{today}'"
            )

            # Append new records
            write_deltalake(
                str(self.correlation_history_path),
                history_df,
                mode="append",
            )
        else:
            write_deltalake(
                str(self.correlation_history_path),
                history_df,
                mode="overwrite",
            )

        logger.info(f"Saved {len(records)} correlation records to history")
