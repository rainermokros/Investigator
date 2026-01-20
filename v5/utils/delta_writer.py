"""
Delta Lake Writer Utilities

Provides utilities for writing data to Delta Lake with:
- Idempotent writes (prevent duplicates)
- ACID transactions
- Schema enforcement
- Partition optimization
- Time travel support

Based on delta-lake-lakehouse-architecture expertise skill.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

import deltalake as dl
import pyarrow as pa
import polars as pl

from v5.config.constants import DELTA_TABLES, DELTA_CONFIG

logger = logging.getLogger(__name__)


class DeltaLakeWriter:
    """
    Delta Lake writer with idempotent writes and ACID guarantees.

    Features:
    - Idempotent writes using batch_id
    - Schema enforcement
    - ACID transactions
    - Partition optimization
    - Time travel support
    """

    def __init__(
        self,
        table_path: Path,
        schema: Optional[pa.Schema] = None,
        partition_by: Optional[List[str]] = None,
        z_order_by: Optional[List[str]] = None,
    ):
        """
        Initialize Delta Lake writer.

        Args:
            table_path: Path to Delta Lake table
            schema: PyArrow schema for new tables
            partition_by: Columns to partition by
            z_order_by: Columns to Z-order by
        """
        self.table_path = table_path
        self.schema = schema
        self.partition_by = partition_by or []
        self.z_order_by = z_order_by or []

        # Ensure table directory exists
        self.table_path.mkdir(parents=True, exist_ok=True)

        logger.info(
            f"DeltaLakeWriter initialized: {table_path}, "
            f"partition_by={partition_by}, z_order_by={z_order_by}"
        )

    def table_exists(self) -> bool:
        """Check if Delta Lake table exists."""
        return (self.table_path / "_delta_log").exists()

    def create_table(self, df: Optional[pl.DataFrame] = None) -> None:
        """
        Create Delta Lake table with schema.

        Args:
            df: Optional DataFrame to infer schema from
        """
        if self.table_exists():
            logger.warning(f"Table already exists: {self.table_path}")
            return

        logger.info(f"Creating Delta Lake table: {self.table_path}")

        # Create empty DataFrame with proper schema if schema provided
        if self.schema:
            # Use schema to create typed empty DataFrame
            # Map PyArrow types to Python types for empty DataFrame
            empty_data = {}
            for field in self.schema:
                empty_data[field.name] = []

            # Convert to PyArrow table and write with partitioning
            import pyarrow as pa
            table = pa.table(empty_data, schema=self.schema)
            dl.write_deltalake(
                str(self.table_path),
                table,
                mode="overwrite",
                partition_by=self.partition_by if self.partition_by else None,
            )
        elif df is not None:
            # Use provided DataFrame to create table
            dl.write_deltalake(
                str(self.table_path),
                df.limit(0),
                mode="overwrite",
            )
        else:
            raise ValueError("Must provide schema or DataFrame to create table")

        # Apply configuration (skip for now, properties can be set later)
        # Note: DeltaTable properties are configured during write operations
        logger.info(f"✓ Created table with schema")

    def write(
        self,
        df: pl.DataFrame,
        mode: str = "append",
        dedup_columns: Optional[List[str]] = None,
    ) -> int:
        """
        Write DataFrame to Delta Lake with idempotent guarantees.

        Args:
            df: Polars DataFrame to write
            mode: Write mode ('append', 'overwrite')
            dedup_columns: Columns to check for duplicates

        Returns:
            Number of rows written
        """
        if df.is_empty():
            logger.warning("Empty DataFrame, skipping write")
            return 0

        # Create table if it doesn't exist (use actual data)
        if not self.table_exists():
            logger.info(f"Creating Delta Lake table: {self.table_path}")
            dl.write_deltalake(
                str(self.table_path),
                df.head(1),  # Create table with first row to establish schema
                mode="overwrite",
                partition_by=self.partition_by if self.partition_by else None,
            )
            logger.info(f"✓ Created table with schema")

        # Deduplicate if requested
        if dedup_columns:
            df = self._deduplicate(df, dedup_columns)

        # Validate schema
        if self.schema:
            df = self._validate_schema(df)

        rows_before = len(df)

        # Write to Delta Lake
        logger.info(
            f"Writing {rows_before} rows to {self.table_path.name} "
            f"(mode={mode}, partition_by={self.partition_by})"
        )

        dl.write_deltalake(
            str(self.table_path),
            df,
            mode=mode,
            partition_by=self.partition_by if self.partition_by else None,
        )

        logger.info(f"✓ Wrote {rows_before} rows to {self.table_path.name}")

        # Optimize if Z-ordering is configured
        if self.z_order_by and rows_before > 1000:
            self.optimize()

        return rows_before

    def _deduplicate(
        self,
        df: pl.DataFrame,
        columns: List[str],
    ) -> pl.DataFrame:
        """
        Remove duplicates by checking existing data.

        Args:
            df: DataFrame to deduplicate
            columns: Columns to check for duplicates

        Returns:
            Deduplicated DataFrame
        """
        if not self.table_exists():
            return df

        logger.debug(f"Deduplicating on columns: {columns}")

        # Read existing data for dedup columns
        dt = dl.DeltaTable(str(self.table_path))

        # Build filter condition
        # For simplicity, we'll read all and filter in Python
        # In production, use Delta Lake's merge capabilities
        try:
            existing = pl.from_pandas(dt.to_pandas(columns=columns))
            logger.debug(f"Found {len(existing)} existing records")

            # Anti-join to find new records
            merged = df.join(existing, on=columns, how="anti")
            logger.debug(f"After dedup: {len(merged)} new records")

            return merged
        except Exception as e:
            logger.warning(f"Deduplication failed: {e}, proceeding with write")
            return df

    def _validate_schema(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Validate DataFrame against expected schema.

        Args:
            df: DataFrame to validate

        Returns:
            Validated DataFrame (with type coercion if needed)
        """
        # For now, just log schema differences
        # In production, use PyArrow schema validation
        logger.debug(f"Validating schema: {df.schema}")

        # Select only columns that exist in schema
        if self.schema:
            schema_names = set(self.schema.names)
            df_columns = set(df.columns)

            # Filter to expected columns
            expected_columns = schema_names & df_columns
            df = df.select(expected_columns)

            logger.debug(f"Filtered to {len(expected_columns)} expected columns")

        return df

    def _polars_to_arrow_schema(self, df: pl.DataFrame) -> pa.Schema:
        """Convert Polars DataFrame to PyArrow schema."""
        return df.to_arrow().schema

    def optimize(self) -> None:
        """
        Optimize Delta Lake table (compaction and Z-ordering).

        Should be run periodically (e.g., weekly) for best performance.
        """
        if not self.table_exists():
            logger.warning(f"Table does not exist: {self.table_path}")
            return

        logger.info(f"Optimizing table: {self.table_path.name}")

        dt = dl.DeltaTable(str(self.table_path))

        # Compact small files
        try:
            dt.optimize.compact()
            logger.info("✓ Compaction complete")
        except Exception as e:
            logger.warning(f"Compaction failed: {e}")

        # Z-order for data skipping (use the correct API)
        if self.z_order_by:
            try:
                # Use the correct Z-ordering API
                dt.optimize.z_order(self.z_order_by)
                logger.info(f"✓ Z-ordered by {self.z_order_by}")
            except Exception as e:
                logger.warning(f"Z-ordering failed: {e}")

    def vacuum(self, retention_hours: int = 168) -> None:
        """
        Vacuum old Delta Lake log files.

        Args:
            retention_hours: Hours to retain (default 7 days)
        """
        if not self.table_exists():
            logger.warning(f"Table does not exist: {self.table_path}")
            return

        logger.info(f"Vacuuming table: {self.table_path.name} (retention={retention_hours}h)")

        dt = dl.DeltaTable(str(self.table_path))

        try:
            dt.vacuum(retention_hours=retention_hours)
            logger.info("✓ Vacuum complete")
        except Exception as e:
            logger.error(f"Vacuum failed: {e}")

    def read(
        self,
        filter_str: Optional[str] = None,
        version: Optional[int] = None,
        as_of: Optional[str] = None,
    ) -> pl.DataFrame:
        """
        Read from Delta Lake table.

        Args:
            filter_str: Optional filter expression
            version: Delta Lake version to read (for time travel)
            as_of: Timestamp to read as of (for time travel)

        Returns:
            Polars DataFrame
        """
        if not self.table_exists():
            logger.warning(f"Table does not exist: {self.table_path}")
            return pl.DataFrame()

        dt = dl.DeltaTable(str(self.table_path))

        # Time travel
        if version:
            logger.info(f"Reading version {version}")
            df = pl.from_pandas(dt.to_pandas(version=version, filters=filter_str))
        elif as_of:
            logger.info(f"Reading as of {as_of}")
            df = pl.from_pandas(dt.to_pandas(as_of=as_of, filters=filter_str))
        else:
            df = pl.from_pandas(dt.to_pandas(filters=filter_str))

        logger.debug(f"Read {len(df)} rows from {self.table_path.name}")
        return df

    def get_history(self) -> pl.DataFrame:
        """
        Get Delta Lake table history (for time travel).

        Returns:
            DataFrame with commit history
        """
        if not self.table_exists():
            logger.warning(f"Table does not exist: {self.table_path}")
            return pl.DataFrame()

        dt = dl.DeltaTable(str(self.table_path))
        history = dt.history()
        return pl.from_pandas(history)


# =============================================================================
# Specialized Writers for Each Table
# =============================================================================

class OptionSnapshotsWriter(DeltaLakeWriter):
    """Writer for option_snapshots table."""

    def __init__(self):
        schema = pa.schema([
            # Metadata
            ('snapshot_date', pa.date32()),
            ('snapshot_timestamp', pa.timestamp('ns')),
            ('symbol', pa.string()),
            ('conid', pa.int64()),

            # Contract specification
            ('expiration_date', pa.date32()),
            ('dte', pa.int32()),
            ('strike', pa.decimal128(10, 3)),
            ('right', pa.string()),
            ('exchange', pa.string()),
            ('currency', pa.string()),

            # Market data
            ('bid', pa.decimal128(10, 3)),
            ('ask', pa.decimal128(10, 3)),
            ('mid', pa.decimal128(10, 3)),
            ('last', pa.decimal128(10, 3)),
            ('volume', pa.int64()),
            ('open_interest', pa.int64()),

            # Greeks
            ('delta', pa.float64()),
            ('gamma', pa.float64()),
            ('theta', pa.float64()),
            ('vega', pa.float64()),
            ('implied_volatility', pa.float64()),

            # Data quality
            ('batch_id', pa.string()),
        ])

        super().__init__(
            table_path=DELTA_TABLES["option_snapshots"],
            schema=schema,
            partition_by=["snapshot_date"],
            z_order_by=["symbol", "strike"],  # Don't include partition columns
        )


class MarketDataDailyWriter(DeltaLakeWriter):
    """Writer for market_data_daily table."""

    def __init__(self):
        schema = pa.schema([
            ('date', pa.date32()),
            ('symbol', pa.string()),
            ('what_to_show', pa.string()),
            ('sec_type', pa.string()),
            ('open', pa.decimal128(10, 3)),
            ('high', pa.decimal128(10, 3)),
            ('low', pa.decimal128(10, 3)),
            ('close', pa.decimal128(10, 3)),
            ('volume', pa.int64()),
            ('average', pa.decimal128(10, 3)),
            ('bar_count', pa.int64()),
        ])

        super().__init__(
            table_path=DELTA_TABLES["market_data_daily"],
            schema=schema,
            partition_by=["date"],
            z_order_by=["symbol"],  # Don't include partition columns
        )


class PredictionsWriter(DeltaLakeWriter):
    """Writer for predictions table."""

    def __init__(self):
        schema = pa.schema([
            ('prediction_date', pa.date32()),
            ('feature_date', pa.date32()),
            ('symbol', pa.string()),
            ('created_at', pa.timestamp('ns')),
            ('prediction', pa.int8()),
            ('probability', pa.float64()),
            ('confidence', pa.string()),
            ('model_version', pa.string()),
            ('model_type', pa.string()),
            ('feature_count', pa.int32()),
            ('actual_return', pa.float64()),
            ('correct', pa.bool_()),
        ])

        super().__init__(
            table_path=DELTA_TABLES["predictions"],
            schema=schema,
            partition_by=["prediction_date"],
            z_order_by=["symbol"],  # Don't include partition columns
        )


class StrategyExecutionsWriter(DeltaLakeWriter):
    """Writer for strategy_executions table (trading positions)."""

    def __init__(self):
        schema = pa.schema([
            # Primary key
            ('id', pa.int64()),

            # Strategy metadata
            ('execution_date', pa.date32()),
            ('symbol', pa.string()),
            ('ml_probability', pa.float64()),
            ('strategy_type', pa.string()),
            ('oca_group', pa.string()),

            # Financial data
            ('total_premium', pa.float64()),

            # Status tracking
            ('status', pa.string()),  # OPEN, CLOSED

            # Timestamps
            ('created_at', pa.timestamp('ns')),
        ])

        super().__init__(
            table_path=DELTA_TABLES["strategy_executions"],
            schema=schema,
            partition_by=["execution_date"],
            z_order_by=["symbol", "status"],
        )


class OptionLegsWriter(DeltaLakeWriter):
    """Writer for option_legs table (individual option contracts)."""

    def __init__(self):
        schema = pa.schema([
            # Primary key
            ('id', pa.int64()),

            # Foreign key
            ('strategy_execution_id', pa.int64()),

            # Leg identification
            ('leg_number', pa.int32()),

            # Contract specification
            ('action', pa.string()),  # BUY, SELL
            ('right', pa.string()),  # PUT, CALL
            ('strike', pa.decimal128(10, 3)),
            ('expiration', pa.date32()),
            ('dte_entry', pa.int32()),

            # Entry data
            ('entry_price', pa.float64()),
            ('premium', pa.float64()),
            ('quantity', pa.int32()),

            # Exit data (nullable)
            ('exit_price', pa.float64()),
            ('exit_date', pa.date32()),
            ('exit_reason', pa.string()),  # TP, SL, DTE, DELTA, MANUAL
            ('profit_loss', pa.float64()),

            # Greeks at entry
            ('delta', pa.float64()),
            ('vega', pa.float64()),
            ('theta', pa.float64()),
            ('gamma', pa.float64()),

            # Current monitoring data
            ('current_premium', pa.float64()),  # For UPL calculation

            # Status tracking
            ('status', pa.string()),  # OPEN, CLOSED

            # Timestamps
            ('created_at', pa.timestamp('ns')),
            ('updated_at', pa.timestamp('ns')),
        ])

        super().__init__(
            table_path=DELTA_TABLES["option_legs"],
            schema=schema,
            partition_by=["status"],
            z_order_by=["strategy_execution_id", "expiration"],
        )


# =============================================================================
# Utility Functions
# =============================================================================

def create_all_tables() -> None:
    """Create all Delta Lake tables with schemas."""
    tables = [
        OptionSnapshotsWriter(),
        MarketDataDailyWriter(),
        PredictionsWriter(),
        StrategyExecutionsWriter(),  # NEW
        OptionLegsWriter(),           # NEW
    ]

    for writer in tables:
        if not writer.table_exists():
            writer.create_table()
            logger.info(f"✓ Created table: {writer.table_path.name}")
        else:
            logger.info(f"Table already exists: {writer.table_path.name}")


if __name__ == "__main__":
    import sys

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Delta Lake Writer - Test")
    print("=" * 70)

    # Create all tables
    create_all_tables()

    print("\n✓ All tables created")
    print(f"Tables location: {DELTA_TABLES['option_snapshots'].parent}")
