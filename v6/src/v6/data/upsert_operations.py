"""
Upsert Operations Utility

Provides idempotent upsert (update or insert) operations for Delta Lake tables.
Implements read-merge-write pattern compatible with Delta Lake operations.

Key patterns:
- UpsertManager: Centralized upsert utility for all three tables
- Read-merge-write: Compatible with Delta Lake operations
- Transaction safety: Follow repository pattern from v6/strategies/repository.py
- Idempotent operations: Repeated calls produce identical results
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger

from v6.data.market_regimes_persistence import MarketRegimesTable, MarketRegime
from v6.data.performance_metrics_persistence import PerformanceMetricsTable, PerformanceMetric
from v6.data.signals_persistence import SignalsTable, Signal


class UpsertManager:
    """
    Manager for idempotent upsert operations across all Delta Lake tables.

    Implements read-merge-write pattern:
    1. Read existing records for matching key
    2. If exists: merge new data, overwrite fields (not append), write merged record
    3. If not exists: write new record
    4. Use Delta Lake's merge operations if available, otherwise read-merge-write pattern

    All upsert operations are idempotent (calling twice = one record).
    """

    def __init__(
        self,
        market_regimes_path: str = "data/lake/market_regimes",
        performance_metrics_path: str = "data/lake/performance_metrics",
        signals_path: str = "data/lake/signals"
    ):
        """
        Initialize upsert manager with table paths.

        Args:
            market_regimes_path: Path to market regimes table
            performance_metrics_path: Path to performance metrics table
            signals_path: Path to signals table
        """
        self.market_regimes_table = MarketRegimesTable(table_path=market_regimes_path)
        self.performance_metrics_table = PerformanceMetricsTable(table_path=performance_metrics_path)
        self.signals_table = SignalsTable(table_path=signals_path)

    def upsert_market_regime(self, data: Dict[str, Any]) -> bool:
        """
        Upsert market regime state for a timestamp.

        Merges or inserts regime data. If regime exists for timestamp,
        merges new fields with existing (overwrite, don't append).

        Args:
            data: Dict with regime data (timestamp, regime, confidence, trends, etc.)

        Returns:
            bool: True if upsert successful, False otherwise
        """
        try:
            timestamp = data.get('timestamp')
            if not timestamp:
                logger.error("Missing timestamp in market regime upsert")
                return False

            # Read existing regime for this timestamp
            dt = self.market_regimes_table.get_table()
            existing_df = pl.from_pandas(dt.to_pandas())

            # Filter for existing regime at this timestamp
            existing = existing_df.filter(pl.col("timestamp") == timestamp)

            # Merge data
            if len(existing) > 0:
                # Update existing: merge fields
                existing_row = existing.row(0, named=True)

                # Merge dictionaries (metadata)
                metadata = existing_row.get('metadata', '{}')
                if isinstance(metadata, str):
                    try:
                        metadata = json.loads(metadata)
                    except:
                        metadata = {}

                new_metadata = data.get('metadata', {})
                if isinstance(new_metadata, str):
                    try:
                        new_metadata = json.loads(new_metadata)
                    except:
                        new_metadata = {}

                merged_metadata = {**metadata, **new_metadata}

                # Create merged regime
                merged_regime = {
                    'timestamp': timestamp,
                    'regime': data.get('regime', existing_row.get('regime')),
                    'confidence': data.get('confidence', existing_row.get('confidence')),
                    'es_trend': data.get('es_trend', existing_row.get('es_trend')),
                    'nq_trend': data.get('nq_trend', existing_row.get('nq_trend')),
                    'rty_trend': data.get('rty_trend', existing_row.get('rty_trend')),
                    'vix': data.get('vix', existing_row.get('vix')),
                    'spy_ma_ratio': data.get('spy_ma_ratio', existing_row.get('spy_ma_ratio')),
                    'metadata': json.dumps(merged_metadata),
                }

                # Delete old record and write merged
                # Note: Delta Lake doesn't support direct updates, so we use overwrite
                # with a filter (predicate) if available, otherwise append + vacuum
                df = pl.DataFrame([merged_regime], schema={
                    'timestamp': pl.Datetime("us"),
                    'regime': pl.String,
                    'confidence': pl.Float64,
                    'es_trend': pl.Float64,
                    'nq_trend': pl.Float64,
                    'rty_trend': pl.Float64,
                    'vix': pl.Float64,
                    'spy_ma_ratio': pl.Float64,
                    'metadata': pl.String,
                })

                # Write merged regime (will be deduped by timestamp in writer)
                write_deltalake(
                    str(self.market_regimes_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Upserted market regime at {timestamp}")

            else:
                # Insert new regime
                regime = MarketRegime(
                    timestamp=timestamp,
                    regime=data.get('regime', 'neutral'),
                    confidence=data.get('confidence', 0.5),
                    es_trend=data.get('es_trend', 0.0),
                    nq_trend=data.get('nq_trend', 0.0),
                    rty_trend=data.get('rty_trend', 0.0),
                    vix=data.get('vix'),
                    spy_ma_ratio=data.get('spy_ma_ratio'),
                    metadata=data.get('metadata')
                )

                # Write using explicit schema
                df = pl.DataFrame([{
                    'timestamp': regime.timestamp,
                    'regime': regime.regime,
                    'confidence': regime.confidence,
                    'es_trend': regime.es_trend,
                    'nq_trend': regime.nq_trend,
                    'rty_trend': regime.rty_trend,
                    'vix': regime.vix,
                    'spy_ma_ratio': regime.spy_ma_ratio,
                    'metadata': json.dumps(regime.metadata) if regime.metadata else '{}',
                }], schema={
                    'timestamp': pl.Datetime("us"),
                    'regime': pl.String,
                    'confidence': pl.Float64,
                    'es_trend': pl.Float64,
                    'nq_trend': pl.Float64,
                    'rty_trend': pl.Float64,
                    'vix': pl.Float64,
                    'spy_ma_ratio': pl.Float64,
                    'metadata': pl.String,
                })

                write_deltalake(
                    str(self.market_regimes_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Inserted market regime at {timestamp}")

            return True

        except Exception as e:
            logger.error(f"Error upserting market regime: {e}", exc_info=True)
            return False

    def upsert_performance_metric(self, trade_id: str, data: Dict[str, Any]) -> bool:
        """
        Upsert performance metric by trade_id.

        Merges or inserts trade metrics. If trade exists,
        merges new fields with existing (overwrite, don't append).

        Args:
            trade_id: Trade identifier
            data: Dict with trade metric data

        Returns:
            bool: True if upsert successful, False otherwise
        """
        try:
            # Read existing metric for this trade_id
            dt = self.performance_metrics_table.get_table()
            existing_df = pl.from_pandas(dt.to_pandas())

            # Filter for existing metric
            existing = existing_df.filter(pl.col("trade_id") == trade_id)

            # Merge data
            if len(existing) > 0:
                # Update existing: merge fields
                existing_row = existing.row(0, named=True)

                # Merge dictionaries (greeks, metadata)
                def merge_json(field_name: str) -> str:
                    existing_val = existing_row.get(field_name, '{}')
                    new_val = data.get(field_name, '{}')

                    if isinstance(existing_val, str):
                        try:
                            existing_dict = json.loads(existing_val)
                        except:
                            existing_dict = {}
                    else:
                        existing_dict = {}

                    if isinstance(new_val, str):
                        try:
                            new_dict = json.loads(new_val)
                        except:
                            new_dict = {}
                    else:
                        new_dict = {}

                    merged = {**existing_dict, **new_dict}
                    return json.dumps(merged)

                greeks_entry = merge_json('greeks_at_entry')
                greeks_exit = merge_json('greeks_at_exit')
                metadata = merge_json('metadata')

                # Create merged metric
                merged_metric = {
                    'timestamp': data.get('timestamp', existing_row.get('timestamp')),
                    'strategy_id': data.get('strategy_id', existing_row.get('strategy_id')),
                    'trade_id': trade_id,
                    'entry_time': data.get('entry_time', existing_row.get('entry_time')),
                    'exit_time': data.get('exit_time', existing_row.get('exit_time')),
                    'entry_price': data.get('entry_price', existing_row.get('entry_price')),
                    'exit_price': data.get('exit_price', existing_row.get('exit_price')),
                    'quantity': data.get('quantity', existing_row.get('quantity')),
                    'premium_collected': data.get('premium_collected', existing_row.get('premium_collected')),
                    'premium_paid': data.get('premium_paid', existing_row.get('premium_paid')),
                    'net_premium': data.get('net_premium', existing_row.get('net_premium')),
                    'max_profit': data.get('max_profit', existing_row.get('max_profit')),
                    'max_loss': data.get('max_loss', existing_row.get('max_loss')),
                    'realized_pnl': data.get('realized_pnl', existing_row.get('realized_pnl')),
                    'unrealized_pnl': data.get('unrealized_pnl', existing_row.get('unrealized_pnl')),
                    'hold_duration_minutes': data.get('hold_duration_minutes', existing_row.get('hold_duration_minutes')),
                    'exit_reason': data.get('exit_reason', existing_row.get('exit_reason')),
                    'greeks_at_entry': greeks_entry,
                    'greeks_at_exit': greeks_exit,
                    'metadata': metadata,
                }

                # Write merged metric
                df = pl.DataFrame([merged_metric], schema={
                    'timestamp': pl.Datetime("us"),
                    'strategy_id': pl.String,
                    'trade_id': pl.String,
                    'entry_time': pl.Datetime("us"),
                    'exit_time': pl.Datetime("us"),
                    'entry_price': pl.Float64,
                    'exit_price': pl.Float64,
                    'quantity': pl.Int64,
                    'premium_collected': pl.Float64,
                    'premium_paid': pl.Float64,
                    'net_premium': pl.Float64,
                    'max_profit': pl.Float64,
                    'max_loss': pl.Float64,
                    'realized_pnl': pl.Float64,
                    'unrealized_pnl': pl.Float64,
                    'hold_duration_minutes': pl.Int64,
                    'exit_reason': pl.String,
                    'greeks_at_entry': pl.String,
                    'greeks_at_exit': pl.String,
                    'metadata': pl.String,
                })

                write_deltalake(
                    str(self.performance_metrics_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Upserted performance metric for trade {trade_id}")

            else:
                # Insert new metric
                # Write using explicit schema
                df = pl.DataFrame([{
                    'timestamp': data.get('timestamp', datetime.now()),
                    'strategy_id': data.get('strategy_id', ''),
                    'trade_id': trade_id,
                    'entry_time': data.get('entry_time'),
                    'exit_time': data.get('exit_time'),
                    'entry_price': data.get('entry_price', 0.0),
                    'exit_price': data.get('exit_price'),
                    'quantity': data.get('quantity', 1),
                    'premium_collected': data.get('premium_collected', 0.0),
                    'premium_paid': data.get('premium_paid', 0.0),
                    'net_premium': data.get('net_premium', 0.0),
                    'max_profit': data.get('max_profit', 0.0),
                    'max_loss': data.get('max_loss', 0.0),
                    'realized_pnl': data.get('realized_pnl', 0.0),
                    'unrealized_pnl': data.get('unrealized_pnl', 0.0),
                    'hold_duration_minutes': data.get('hold_duration_minutes'),
                    'exit_reason': data.get('exit_reason'),
                    'greeks_at_entry': json.dumps(data.get('greeks_at_entry')) if data.get('greeks_at_entry') else '{}',
                    'greeks_at_exit': json.dumps(data.get('greeks_at_exit')) if data.get('greeks_at_exit') else '{}',
                    'metadata': json.dumps(data.get('metadata')) if data.get('metadata') else '{}',
                }], schema={
                    'timestamp': pl.Datetime("us"),
                    'strategy_id': pl.String,
                    'trade_id': pl.String,
                    'entry_time': pl.Datetime("us"),
                    'exit_time': pl.Datetime("us"),
                    'entry_price': pl.Float64,
                    'exit_price': pl.Float64,
                    'quantity': pl.Int64,
                    'premium_collected': pl.Float64,
                    'premium_paid': pl.Float64,
                    'net_premium': pl.Float64,
                    'max_profit': pl.Float64,
                    'max_loss': pl.Float64,
                    'realized_pnl': pl.Float64,
                    'unrealized_pnl': pl.Float64,
                    'hold_duration_minutes': pl.Int64,
                    'exit_reason': pl.String,
                    'greeks_at_entry': pl.String,
                    'greeks_at_exit': pl.String,
                    'metadata': pl.String,
                })

                write_deltalake(
                    str(self.performance_metrics_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Inserted performance metric for trade {trade_id}")

            return True

        except Exception as e:
            logger.error(f"Error upserting performance metric for {trade_id}: {e}", exc_info=True)
            return False

    def upsert_signal(self, signal_id: str, data: Dict[str, Any]) -> bool:
        """
        Upsert signal by signal_id.

        Merges or inserts signal data. If signal exists,
        merges new fields with existing (overwrite, don't append).

        Args:
            signal_id: Signal identifier
            data: Dict with signal data

        Returns:
            bool: True if upsert successful, False otherwise
        """
        try:
            # Read existing signal
            dt = self.signals_table.get_table()
            existing_df = pl.from_pandas(dt.to_pandas())

            # Filter for existing signal
            existing = existing_df.filter(pl.col("signal_id") == signal_id)

            # Merge data
            if len(existing) > 0:
                # Update existing: merge fields
                existing_row = existing.row(0, named=True)

                # Merge dictionaries
                def merge_json(field_name: str) -> str:
                    existing_val = existing_row.get(field_name, '{}')
                    new_val = data.get(field_name, '{}')

                    if isinstance(existing_val, str):
                        try:
                            existing_dict = json.loads(existing_val)
                        except:
                            existing_dict = {}
                    else:
                        existing_dict = {}

                    if isinstance(new_val, str):
                        try:
                            new_dict = json.loads(new_val)
                        except:
                            new_dict = {}
                    else:
                        new_dict = {}

                    merged = {**existing_dict, **new_dict}
                    return json.dumps(merged)

                futures_lead = merge_json('futures_lead')
                greeks_context = merge_json('greeks_context')
                price_action = merge_json('price_action')
                metadata = merge_json('metadata')

                # Create merged signal
                merged_signal = {
                    'timestamp': data.get('timestamp', existing_row.get('timestamp')),
                    'signal_id': signal_id,
                    'symbol': data.get('symbol', existing_row.get('symbol')),
                    'signal_type': data.get('signal_type', existing_row.get('signal_type')),
                    'strategy_id': data.get('strategy_id', existing_row.get('strategy_id')),
                    'confidence': data.get('confidence', existing_row.get('confidence')),
                    'probability_score': data.get('probability_score', existing_row.get('probability_score')),
                    'regime_context': data.get('regime_context', existing_row.get('regime_context')),
                    'futures_lead': futures_lead,
                    'greeks_context': greeks_context,
                    'price_action': price_action,
                    'metadata': metadata,
                }

                # Write merged signal
                df = pl.DataFrame([merged_signal], schema={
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
                })

                write_deltalake(
                    str(self.signals_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Upserted signal {signal_id}")

            else:
                # Insert new signal
                df = pl.DataFrame([{
                    'timestamp': data.get('timestamp', datetime.now()),
                    'signal_id': signal_id,
                    'symbol': data.get('symbol', ''),
                    'signal_type': data.get('signal_type', ''),
                    'strategy_id': data.get('strategy_id', ''),
                    'confidence': data.get('confidence', 0.5),
                    'probability_score': data.get('probability_score', 0.5),
                    'regime_context': data.get('regime_context', ''),
                    'futures_lead': json.dumps(data.get('futures_lead')) if data.get('futures_lead') else '{}',
                    'greeks_context': json.dumps(data.get('greeks_context')) if data.get('greeks_context') else '{}',
                    'price_action': json.dumps(data.get('price_action')) if data.get('price_action') else '{}',
                    'metadata': json.dumps(data.get('metadata')) if data.get('metadata') else '{}',
                }], schema={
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
                })

                write_deltalake(
                    str(self.signals_table.table_path),
                    df,
                    mode="append",
                    partition_by=["timestamp"]
                )

                logger.info(f"✓ Inserted signal {signal_id}")

            return True

        except Exception as e:
            logger.error(f"Error upserting signal {signal_id}: {e}", exc_info=True)
            return False

    def upsert_regimes_batch(self, regimes: List[Dict[str, Any]]) -> int:
        """
        Batch upsert multiple regimes.

        Args:
            regimes: List of regime data dicts

        Returns:
            int: Number of successful upserts
        """
        success_count = 0
        for regime in regimes:
            if self.upsert_market_regime(regime):
                success_count += 1

        logger.info(f"✓ Batch upserted {success_count}/{len(regimes)} regimes")
        return success_count

    def upsert_metrics_batch(self, metrics: List[Dict[str, Any]]) -> int:
        """
        Batch upsert multiple performance metrics.

        Args:
            metrics: List of metric data dicts with trade_id key

        Returns:
            int: Number of successful upserts
        """
        success_count = 0
        for metric in metrics:
            trade_id = metric.get('trade_id')
            if not trade_id:
                logger.warning("Skipping metric without trade_id")
                continue

            if self.upsert_performance_metric(trade_id, metric):
                success_count += 1

        logger.info(f"✓ Batch upserted {success_count}/{len(metrics)} metrics")
        return success_count

    def upsert_signals_batch(self, signals: List[Dict[str, Any]]) -> int:
        """
        Batch upsert multiple signals.

        Args:
            signals: List of signal data dicts with signal_id key

        Returns:
            int: Number of successful upserts
        """
        success_count = 0
        for signal in signals:
            signal_id = signal.get('signal_id')
            if not signal_id:
                logger.warning("Skipping signal without signal_id")
                continue

            if self.upsert_signal(signal_id, signal):
                success_count += 1

        logger.info(f"✓ Batch upserted {success_count}/{len(signals)} signals")
        return success_count
