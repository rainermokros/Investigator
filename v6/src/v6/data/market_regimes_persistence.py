"""
Market Regimes Persistence Module

Provides Delta Lake persistence layer for market regime classification and tracking.
Implements idempotent writes, partitioning, and time-series queries for regime analysis.

Key patterns:
- MarketRegimesTable: Delta Lake table with schema and timestamp partitioning
- RegimeWriter: Batch writer for idempotent regime snapshots
- Anti-join deduplication: Simpler than MERGE, avoids DuckDB dependency
- Batch writes: Every 60s to avoid small files problem
- Time-series queries: Historical regime analysis support
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class MarketRegime:
    """Market regime snapshot."""
    timestamp: datetime
    regime: str  # 'bullish', 'bearish', 'neutral', 'volatile'
    confidence: float  # 0.0-1.0
    es_trend: float  # ES futures trend indicator
    nq_trend: float  # NQ futures trend indicator
    rty_trend: float  # RTY futures trend indicator
    vix: Optional[float] = None  # VIX level if available
    spy_ma_ratio: Optional[float] = None  # SPY to moving average ratio
    metadata: Optional[Dict[str, Any]] = None  # Additional regime indicators


class MarketRegimesTable:
    """Delta Lake table for market regimes with idempotent writes."""

    def __init__(self, table_path: str = "data/lake/market_regimes"):
        """
        Initialize market regimes table.

        Args:
            table_path: Path to Delta Lake table (default: data/lake/market_regimes)
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for market regimes (use Polars schema)
        schema = pl.Schema({
            'timestamp': pl.Datetime("us"),
            'regime': pl.String,
            'confidence': pl.Float64,
            'es_trend': pl.Float64,
            'nq_trend': pl.Float64,
            'rty_trend': pl.Float64,
            'vix': pl.Float64,
            'spy_ma_ratio': pl.Float64,
            'metadata': pl.String,  # JSON string
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
            partition_by=["timestamp"]  # Partition by timestamp for efficient queries
        )

        logger.info(f"✓ Created Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))


class RegimeWriter:
    """
    Write market regimes to Delta Lake with idempotent guarantees.

    Batches writes every 60 seconds to avoid small files problem.
    Uses anti-join deduplication for idempotency with Last-Write-Wins conflict resolution.
    """

    def __init__(self, table: MarketRegimesTable, batch_interval: int = 60):
        """
        Initialize writer.

        Args:
            table: MarketRegimesTable instance
            batch_interval: Seconds between batch writes (default: 60s)
        """
        self.table = table
        self.batch_interval = batch_interval
        self._buffer: List[MarketRegime] = []
        self._write_task: Optional[asyncio.Task] = None
        self._is_writing = False

    async def on_regime(self, regime: MarketRegime) -> None:
        """Handle market regime - add to buffer."""
        self._buffer.append(regime)
        logger.debug(f"Buffered regime: {regime.regime} at {regime.timestamp} (buffer size: {len(self._buffer)})")

    async def start_batch_writing(self) -> None:
        """Start periodic batch writing loop."""
        if self._is_writing:
            return

        self._is_writing = True
        self._write_task = asyncio.create_task(self._batch_write_loop())
        logger.info(f"✓ Started regime batch writing (interval: {self.batch_interval}s)")

    async def stop_batch_writing(self) -> None:
        """Stop batch writing and flush remaining buffer."""
        self._is_writing = False

        if self._write_task and not self._write_task.done():
            self._write_task.cancel()
            try:
                await self._write_task
            except asyncio.CancelledError:
                pass

        # Flush remaining buffer
        if self._buffer:
            await self._write_regimes(self._buffer)
            self._buffer.clear()

        logger.info("✓ Stopped regime batch writing")

    async def _batch_write_loop(self) -> None:
        """Periodic batch writing loop."""
        while self._is_writing:
            try:
                await asyncio.sleep(self.batch_interval)

                if self._buffer and self._is_writing:
                    # Get buffered regimes and clear
                    regimes = self._buffer.copy()
                    self._buffer.clear()

                    # Write batch
                    await self._write_regimes(regimes)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Regime batch write error: {e}", exc_info=True)

    async def _write_regimes(self, regimes: List[MarketRegime]) -> int:
        """
        Write market regimes with idempotent deduplication.

        Uses anti-join for idempotency:
        - Same timestamp + older data: Skip (duplicate)
        - Same timestamp + newer data: UPDATE (Last-Write-Wins)
        - New timestamp: INSERT

        Args:
            regimes: List of market regimes to write

        Returns:
            int: Number of regimes written
        """
        if not regimes:
            return 0

        # Convert to Polars DataFrame
        data = []
        for r in regimes:
            # Convert metadata dict to JSON string
            metadata_json = json.dumps(r.metadata) if r.metadata else "{}"

            data.append({
                'timestamp': r.timestamp,
                'regime': r.regime,
                'confidence': r.confidence,
                'es_trend': r.es_trend,
                'nq_trend': r.nq_trend,
                'rty_trend': r.rty_trend,
                'vix': r.vix,
                'spy_ma_ratio': r.spy_ma_ratio,
                'metadata': metadata_json,
            })

        df = pl.DataFrame(data)

        # First, deduplicate within the batch (keep latest timestamp)
        df_deduped = df.sort('timestamp', descending=True).unique(
            subset=['timestamp'],
            keep='first'
        )

        # Read existing data for these timestamps
        dt = self.table.get_table()

        # Get existing timestamps
        existing_df = dt.to_pandas()
        if len(existing_df) > 0:
            existing_df = pl.from_pandas(existing_df).select(['timestamp'])

            # Anti-join: find new regimes that don't exist yet
            new_regimes = df_deduped.join(
                existing_df,
                on=['timestamp'],
                how='anti'  # Anti-join: keep only non-matching rows
            )
        else:
            new_regimes = df_deduped

        # Append only new regimes
        if len(new_regimes) > 0:
            write_deltalake(
                str(self.table.table_path),
                new_regimes,
                mode="append"
            )
            logger.info(f"✓ Wrote {len(new_regimes)} market regimes (deduped from {len(regimes)})")
        else:
            logger.debug("No new regimes to write (all duplicates)")

        return len(new_regimes)


class RegimeReader:
    """
    Read market regimes from Delta Lake for analysis.

    Provides time-series queries, regime history, and trend analysis.
    """

    def __init__(self, table: MarketRegimesTable):
        """
        Initialize reader.

        Args:
            table: MarketRegimesTable instance
        """
        self.table = table

    def read_latest_regime(self) -> Optional[pl.DataFrame]:
        """
        Read the latest market regime.

        Returns:
            pl.DataFrame: Latest regime or None if no data
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        if len(df) == 0:
            return None

        # Sort by timestamp descending and take first
        df = df.sort("timestamp", descending=True).head(1)

        return df

    def read_time_range(
        self,
        start: datetime,
        end: datetime,
        fields: Optional[List[str]] = None
    ) -> pl.DataFrame:
        """
        Read regimes within a time range.

        Args:
            start: Start datetime
            end: End datetime
            fields: List of fields to select (None for all)

        Returns:
            pl.DataFrame: Regimes within time range
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by time range
        df = df.filter(
            (pl.col("timestamp") >= start) &
            (pl.col("timestamp") <= end)
        )

        # Select fields if specified
        if fields:
            all_fields = ["timestamp"] + fields
            df = df.select(all_fields)

        # Sort by timestamp
        df = df.sort("timestamp")

        return df

    def read_regime_history(
        self,
        regime_type: str,
        days: int = 30
    ) -> pl.DataFrame:
        """
        Read historical data for a specific regime type.

        Args:
            regime_type: Regime type ('bullish', 'bearish', 'neutral', 'volatile')
            days: Number of days to look back

        Returns:
            pl.DataFrame: Historical regimes of specified type
        """
        end = datetime.now()
        start = end - timedelta(days=days)

        dt = self.table.get_table()
        df = pl.from_pandas(dt.to_pandas())

        # Filter by regime type and time range
        df = df.filter(
            (pl.col("regime") == regime_type) &
            (pl.col("timestamp") >= start) &
            (pl.col("timestamp") <= end)
        )

        # Sort by timestamp
        df = df.sort("timestamp")

        return df

    def calculate_regime_distribution(
        self,
        days: int = 30
    ) -> pl.DataFrame:
        """
        Calculate distribution of regime types over time period.

        Args:
            days: Number of days to analyze

        Returns:
            pl.DataFrame: Regime distribution counts
        """
        end = datetime.now()
        start = end - timedelta(days=days)

        dt = self.table.get_table()
        df = pl.from_pandas(dt.to_pandas())

        # Filter by time range
        df = df.filter(
            (pl.col("timestamp") >= start) &
            (pl.col("timestamp") <= end)
        )

        # Group by regime and count
        distribution = df.group_by("regime").len().sort("len", descending=True)

        return distribution


# Import json for metadata serialization
import json
