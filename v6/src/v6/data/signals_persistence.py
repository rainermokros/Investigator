"""
Signals Persistence Module

Provides Delta Lake persistence layer for pre-entry trading signals.
Implements idempotent writes, partitioning, and time-series queries for signal analysis.

Key patterns:
- SignalsTable: Delta Lake table with schema and timestamp partitioning
- SignalWriter: Batch writer for idempotent signal snapshots
- Anti-join deduplication: Simpler than MERGE, avoids DuckDB dependency
- Batch writes: Every 60s to avoid small files problem
- Time-series queries: Historical signal analysis support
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
class Signal:
    """Trading signal snapshot."""
    timestamp: datetime
    signal_id: str
    symbol: str
    signal_type: str  # 'entry_long', 'entry_short', 'exit', 'adjust'
    strategy_id: str
    confidence: float  # 0.0-1.0
    probability_score: float  # ML model output
    regime_context: str  # Market regime when signal generated
    futures_lead: Optional[Dict[str, Any]]  # ES, NQ, RTY leading indicators
    greeks_context: Optional[Dict[str, Any]]  # Current IV, delta, gamma for underlying
    price_action: Optional[Dict[str, Any]]  # Support, resistance, trend indicators
    metadata: Optional[Dict[str, Any]]  # Additional signal parameters


class SignalsTable:
    """Delta Lake table for signals with idempotent writes."""

    def __init__(self, table_path: str = "data/lake/signals"):
        """
        Initialize signals table.

        Args:
            table_path: Path to Delta Lake table (default: data/lake/signals)
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for signals (use Polars schema)
        schema = pl.Schema({
            'timestamp': pl.Datetime("us"),
            'signal_id': pl.String,
            'symbol': pl.String,
            'signal_type': pl.String,
            'strategy_id': pl.String,
            'confidence': pl.Float64,
            'probability_score': pl.Float64,
            'regime_context': pl.String,
            'futures_lead': pl.String,  # JSON string
            'greeks_context': pl.String,  # JSON string
            'price_action': pl.String,  # JSON string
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


class SignalWriter:
    """
    Write signals to Delta Lake with idempotent guarantees.

    Batches writes every 60 seconds to avoid small files problem.
    Uses anti-join deduplication for idempotency with Last-Write-Wins conflict resolution.
    """

    def __init__(self, table: SignalsTable, batch_interval: int = 60):
        """
        Initialize writer.

        Args:
            table: SignalsTable instance
            batch_interval: Seconds between batch writes (default: 60s)
        """
        self.table = table
        self.batch_interval = batch_interval
        self._buffer: List[Signal] = []
        self._write_task: Optional[asyncio.Task] = None
        self._is_writing = False

    async def on_signal(self, signal: Signal) -> None:
        """Handle trading signal - add to buffer."""
        self._buffer.append(signal)
        logger.debug(f"Buffered signal: {signal.signal_id} at {signal.timestamp} (buffer size: {len(self._buffer)})")

    async def start_batch_writing(self) -> None:
        """Start periodic batch writing loop."""
        if self._is_writing:
            return

        self._is_writing = True
        self._write_task = asyncio.create_task(self._batch_write_loop())
        logger.info(f"✓ Started signals batch writing (interval: {self.batch_interval}s)")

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
            await self._write_signals(self._buffer)
            self._buffer.clear()

        logger.info("✓ Stopped signals batch writing")

    async def _batch_write_loop(self) -> None:
        """Periodic batch writing loop."""
        while self._is_writing:
            try:
                await asyncio.sleep(self.batch_interval)

                if self._buffer and self._is_writing:
                    # Get buffered signals and clear
                    signals = self._buffer.copy()
                    self._buffer.clear()

                    # Write batch
                    await self._write_signals(signals)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Signals batch write error: {e}", exc_info=True)

    async def _write_signals(self, signals: List[Signal]) -> int:
        """
        Write signals with idempotent deduplication.

        Uses anti-join for idempotency:
        - Same signal_id: Skip (duplicate)
        - New signal_id: INSERT

        Args:
            signals: List of signals to write

        Returns:
            int: Number of signals written
        """
        if not signals:
            return 0

        # Convert to list of dicts
        data = []
        for s in signals:
            # Serialize dict fields to JSON
            futures_lead_json = json.dumps(s.futures_lead) if s.futures_lead else "{}"
            greeks_context_json = json.dumps(s.greeks_context) if s.greeks_context else "{}"
            price_action_json = json.dumps(s.price_action) if s.price_action else "{}"
            metadata_json = json.dumps(s.metadata) if s.metadata else "{}"

            data.append({
                'timestamp': s.timestamp,
                'signal_id': s.signal_id,
                'symbol': s.symbol,
                'signal_type': s.signal_type,
                'strategy_id': s.strategy_id,
                'confidence': s.confidence,
                'probability_score': s.probability_score,
                'regime_context': s.regime_context,
                'futures_lead': futures_lead_json,
                'greeks_context': greeks_context_json,
                'price_action': price_action_json,
                'metadata': metadata_json,
            })

        # Create DataFrame with explicit schema
        df = pl.DataFrame(
            data,
            schema={
                'timestamp': pl.Datetime("us"),
                'signal_id': pl.String,
                'symbol': pl.String,
                'signal_type': pl.String,
                'strategy_id': pl.String,
                'confidence': pl.Float64,
                'probability_score': pl.Float64,
                'regime_context': pl.String,
                'futures_lead': pl.String,
                'greeks_context': pl.String,
                'price_action': pl.String,
                'metadata': pl.String,
            }
        )

        # First, deduplicate within the batch (keep latest timestamp per signal_id)
        df_deduped = df.sort('timestamp', descending=True).unique(
            subset=['signal_id'],
            keep='first'
        )

        # Read existing data for these signal_ids
        dt = self.table.get_table()

        # Get existing signal_ids
        existing_df = dt.to_pandas()
        if len(existing_df) > 0:
            existing_df = pl.from_pandas(existing_df).select(['signal_id'])

            # Anti-join: find new signals that don't exist yet
            new_signals = df_deduped.join(
                existing_df,
                on=['signal_id'],
                how='anti'  # Anti-join: keep only non-matching rows
            )
        else:
            new_signals = df_deduped

        # Append only new signals
        if len(new_signals) > 0:
            write_deltalake(
                str(self.table.table_path),
                new_signals,
                mode="append"
            )
            logger.info(f"✓ Wrote {len(new_signals)} signals (deduped from {len(signals)})")
        else:
            logger.debug("No new signals to write (all duplicates)")

        return len(new_signals)


class SignalReader:
    """
    Read signals from Delta Lake for analysis.

    Provides filtering by symbol, strategy_id, signal_type, and time-series queries.
    """

    def __init__(self, table: SignalsTable):
        """
        Initialize reader.

        Args:
            table: SignalsTable instance
        """
        self.table = table

    def read_signal(self, signal_id: str) -> Optional[pl.DataFrame]:
        """
        Read a specific signal.

        Args:
            signal_id: Signal identifier

        Returns:
            pl.DataFrame: Signal data or None if not found
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by signal_id
        df = df.filter(pl.col("signal_id") == signal_id)

        if len(df) == 0:
            return None

        return df

    def read_symbol_signals(
        self,
        symbol: str,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        signal_type: Optional[str] = None
    ) -> pl.DataFrame:
        """
        Read signals for a specific symbol.

        Args:
            symbol: Ticker symbol
            start: Start datetime (optional)
            end: End datetime (optional)
            signal_type: Filter by signal type (optional)

        Returns:
            pl.DataFrame: Symbol signals
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by symbol
        df = df.filter(pl.col("symbol") == symbol)

        # Filter by time range if specified
        if start:
            df = df.filter(pl.col("timestamp") >= start)
        if end:
            df = df.filter(pl.col("timestamp") <= end)

        # Filter by signal type if specified
        if signal_type:
            df = df.filter(pl.col("signal_type") == signal_type)

        # Sort by timestamp
        df = df.sort("timestamp")

        return df

    def read_strategy_signals(
        self,
        strategy_id: str,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None
    ) -> pl.DataFrame:
        """
        Read signals for a specific strategy.

        Args:
            strategy_id: Strategy identifier
            start: Start datetime (optional)
            end: End datetime (optional)

        Returns:
            pl.DataFrame: Strategy signals
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by strategy_id
        df = df.filter(pl.col("strategy_id") == strategy_id)

        # Filter by time range if specified
        if start:
            df = df.filter(pl.col("timestamp") >= start)
        if end:
            df = df.filter(pl.col("timestamp") <= end)

        # Sort by timestamp
        df = df.sort("timestamp")

        return df

    def read_time_range(
        self,
        start: datetime,
        end: datetime,
        symbol: Optional[str] = None,
        signal_type: Optional[str] = None
    ) -> pl.DataFrame:
        """
        Read signals within a time range.

        Args:
            start: Start datetime
            end: End datetime
            symbol: Optional symbol filter
            signal_type: Optional signal type filter

        Returns:
            pl.DataFrame: Signals within time range
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by time range
        df = df.filter(
            (pl.col("timestamp") >= start) &
            (pl.col("timestamp") <= end)
        )

        # Filter by symbol if specified
        if symbol:
            df = df.filter(pl.col("symbol") == symbol)

        # Filter by signal type if specified
        if signal_type:
            df = df.filter(pl.col("signal_type") == signal_type)

        # Sort by timestamp
        df = df.sort("timestamp")

        return df

    def read_latest_signals(
        self,
        symbol: Optional[str] = None,
        limit: int = 100
    ) -> pl.DataFrame:
        """
        Read latest signals.

        Args:
            symbol: Optional symbol filter
            limit: Maximum number of signals to return

        Returns:
            pl.DataFrame: Latest signals
        """
        dt = self.table.get_table()

        # Read data
        df = pl.from_pandas(dt.to_pandas())

        # Filter by symbol if specified
        if symbol:
            df = df.filter(pl.col("symbol") == symbol)

        # Sort by timestamp descending and limit
        df = df.sort("timestamp", descending=True).head(limit)

        return df

    def calculate_signal_distribution(
        self,
        days: int = 30
    ) -> pl.DataFrame:
        """
        Calculate distribution of signal types over time period.

        Args:
            days: Number of days to analyze

        Returns:
            pl.DataFrame: Signal distribution counts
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

        # Group by signal_type and count
        distribution = df.group_by("signal_type").len().sort("len", descending=True)

        return distribution


# Import json for serialization
import json
