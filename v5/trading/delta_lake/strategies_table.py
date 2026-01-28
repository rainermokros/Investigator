"""Strategies table manager for Delta Lake.

Parent table storing strategy metadata with CDF enabled for audit trail.

Pattern reference: RESEARCH.md "Pattern 3: Delta Lake Schema for Strategy-to-Legs Relationship"
"""

import warnings
from typing import Dict, Optional, List
from datetime import datetime, date

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.types import (
        StructType, StructField, StringType, DateType, TimeType,
        FloatType, BooleanType
    )
    from delta import DeltaTable
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. StrategiesTable will be limited.")


class StrategiesTable:
    """
    Delta Lake strategies table manager (parent table).

    Schema:
    - strategy_id (string, primary key) - format: strat_{YYYYMMDD}_{symbol}_{type}_{sequence}
    - strategy_type (string) - iron_condor, call_spread, put_spread
    - underlying (string) - SPY, QQQ, IWM
    - entry_date (date)
    - entry_time (time)
    - market_regime (string) - bullish, bearish, neutral
    - iv_rank (float)
    - iv_percentile (float)
    - iv_regime (string) - high, low
    - strategy_rationale (string) - why this strategy was chosen
    - max_profit (float)
    - max_loss (float)
    - risk_reward_ratio (float)
    - selected_over_alternatives (string) - JSON array of alternatives
    - alternative_rankings (string) - JSON object with rankings
    - entry_net_credit (float) - credit received (positive) or debit paid (negative)
    - strategy_status (string) - pending, submitted, filled, rejected, cancelled

    Features:
    - Partitioned by entry_date for efficient date-range queries
    - CDF (Change Data Feed) enabled for complete audit trail
    - Append-only mode for new records

    Example:
        >>> table = StrategiesTable(spark, '/data/lake/trading/strategies')
        >>> table.create_table()
        >>> table.write_strategy({
        ...     'strategy_id': 'strat_20260128_spy_ic_001',
        ...     'strategy_type': 'iron_condor',
        ...     'underlying': 'SPY',
        ...     'entry_date': date(2026, 1, 28),
        ...     ...
        ... })
    """

    TABLE_PATH = '/data/lake/trading/strategies'

    # Schema definition
    SCHEMA = StructType([
        StructField('strategy_id', StringType(), nullable=False),
        StructField('strategy_type', StringType(), nullable=False),
        StructField('underlying', StringType(), nullable=False),
        StructField('entry_date', DateType(), nullable=False),
        StructField('entry_time', TimeType(), nullable=True),
        StructField('market_regime', StringType(), nullable=True),
        StructField('iv_rank', FloatType(), nullable=True),
        StructField('iv_percentile', FloatType(), nullable=True),
        StructField('iv_regime', StringType(), nullable=True),
        StructField('strategy_rationale', StringType(), nullable=True),
        StructField('max_profit', FloatType(), nullable=True),
        StructField('max_loss', FloatType(), nullable=True),
        StructField('risk_reward_ratio', FloatType(), nullable=True),
        StructField('selected_over_alternatives', StringType(), nullable=True),
        StructField('alternative_rankings', StringType(), nullable=True),
        StructField('entry_net_credit', FloatType(), nullable=True),
        StructField('strategy_status', StringType(), nullable=False),
    ])

    def __init__(
        self,
        spark: Optional[SparkSession] = None,
        table_path: Optional[str] = None
    ):
        """
        Initialize strategies table manager.

        Args:
            spark: PySpark session (required for Delta Lake operations)
            table_path: Delta Lake table path (default: /data/lake/trading/strategies)
        """
        if not SPARK_AVAILABLE:
            raise ImportError(
                "PySpark is required for StrategiesTable. "
                "Install: pip install pyspark delta-spark"
            )

        self.spark = spark
        self.table_path = table_path or self.TABLE_PATH

    def create_table(self) -> None:
        """
        Create Delta Lake strategies table with proper schema and configuration.

        Configuration:
        - Partitioned by entry_date for efficient date-range queries
        - CDF enabled for complete audit trail
        """
        if not self.spark:
            raise RuntimeError("Spark session required to create table")

        # Create empty DataFrame with schema
        empty_df = self.spark.createDataFrame([], self.SCHEMA)

        # Write as Delta Lake table
        empty_df.write \
            .format('delta') \
            .mode('overwrite') \
            .partitionBy('entry_date') \
            .save(self.table_path)

        # Enable Change Data Feed (CDF) for audit trail
        DeltaTable.forPath(self.spark, self.table_path) \
            .alter() \
            .setTableProperty('delta.enableChangeDataFeed', 'true')

        print(f"✓ Created strategies table at {self.table_path}")
        print(f"  Partitioned by: entry_date")
        print(f"  CDF enabled: true")

    def write_strategy(self, strategy_data: Dict) -> None:
        """
        Write strategy record to Delta Lake.

        Args:
            strategy_data: Dict with strategy fields matching schema

        Required fields:
            - strategy_id, strategy_type, underlying, entry_date, strategy_status
        """
        if not self.spark:
            raise RuntimeError("Spark session required to write strategy")

        # Validate required fields
        required = ['strategy_id', 'strategy_type', 'underlying', 'entry_date', 'strategy_status']
        missing = [field for field in required if field not in strategy_data]
        if missing:
            raise ValueError(f"Missing required fields: {missing}")

        # Set default entry_time if not provided
        if 'entry_time' not in strategy_data or strategy_data['entry_time'] is None:
            strategy_data['entry_time'] = datetime.now().time()

        # Convert dict to Spark Row and write
        from pyspark.sql import Row

        row = Row(**strategy_data)
        df = self.spark.createDataFrame([row], schema=self.SCHEMA)

        df.write.format('delta').mode('append').save(self.table_path)

        print(f"✓ Wrote strategy {strategy_data['strategy_id']} to strategies table")

    def update_strategy_status(
        self,
        strategy_id: str,
        new_status: str
    ) -> None:
        """
        Update strategy status in Delta Lake.

        Args:
            strategy_id: Strategy ID to update
            new_status: New status (pending, submitted, filled, rejected, cancelled)

        Note: This update is tracked by CDF for audit trail.
        """
        if not self.spark:
            raise RuntimeError("Spark session required to update strategy")

        # Read existing table
        delta_table = DeltaTable.forPath(self.spark, self.table_path)

        # Update status
        delta_table.update(
            condition=f"strategy_id = '{strategy_id}'",
            set={f"strategy_status = '{new_status}'"}
        )

        print(f"✓ Updated strategy {strategy_id} status to {new_status}")

    def read_strategy(self, strategy_id: str) -> Optional[Dict]:
        """
        Read strategy by ID.

        Args:
            strategy_id: Strategy ID to read

        Returns:
            Dict with strategy data, or None if not found
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read strategy")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"strategy_id = '{strategy_id}'")

        if df.count() == 0:
            return None

        row = df.first()
        return row.asDict()

    def read_strategies_by_date(
        self,
        start_date: date,
        end_date: date
    ) -> List[Dict]:
        """
        Read strategies within date range.

        Args:
            start_date: Start date (inclusive)
            end_date: End date (inclusive)

        Returns:
            List of dicts with strategy data
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read strategies")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"entry_date >= '{start_date}'") \
            .filter(f"entry_date <= '{end_date}'") \
            .orderBy('entry_date', 'entry_time')

        return [row.asDict() for row in df.collect()]

    def read_active_strategies(self) -> List[Dict]:
        """
        Read all active strategies (status = 'filled' or 'submitted').

        Returns:
            List of dicts with active strategy data
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read strategies")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter("strategy_status IN ('filled', 'submitted')") \
            .orderBy('entry_date', 'entry_time')

        return [row.asDict() for row in df.collect()]

    def get_strategy_count(self) -> int:
        """
        Get total number of strategies in table.

        Returns:
            Count of strategies
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        df = self.spark.read.format('delta').load(self.table_path)
        return df.count()

    def table_exists(self) -> bool:
        """
        Check if strategies table exists.

        Returns:
            True if table exists
        """
        if not self.spark:
            return False

        try:
            self.spark.read.format('delta').load(self.table_path)
            return True
        except Exception:
            return False
