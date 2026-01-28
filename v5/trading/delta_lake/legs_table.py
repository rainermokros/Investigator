"""Legs table manager for Delta Lake.

Child table storing strategy legs with foreign key to strategies table.

Pattern reference: RESEARCH.md "Pattern 3: Delta Lake Schema for Strategy-to-Legs Relationship"
"""

import warnings
from typing import Dict, Optional, List
from datetime import date

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.types import (
        StructType, StructField, StringType, DateType,
        IntegerType, FloatType
    )
    from delta import DeltaTable
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. LegsTable will be limited.")


class LegsTable:
    """
    Delta Lake legs table manager (child table with foreign key).

    Schema:
    - leg_id (string, primary key)
    - strategy_id (string, foreign key → strategies.strategy_id)
    - leg_sequence (int) - 1, 2, 3, 4 for ordering
    - leg_type (string) - short_call, long_call, short_put, long_put
    - action (string) - BUY, SELL
    - strike (float)
    - expiration (date)
    - delta_at_entry (float)
    - quantity (int)
    - entry_price (float)
    - leg_status (string) - pending, submitted, filled, rejected

    Foreign Key Relationship:
    - legs.strategy_id → strategies.strategy_id
    - Enables Risk Manager to query at strategy level

    Features:
    - Partitioned by entry_date for efficient date-range queries
    - CDF (Change Data Feed) enabled for complete audit trail
    - Append-only mode for new records

    Example:
        >>> table = LegsTable(spark, '/data/lake/trading/legs')
        >>> table.create_table()
        >>> table.write_legs([{
        ...     'leg_id': 'leg_001',
        ...     'strategy_id': 'strat_20260128_spy_ic_001',
        ...     'leg_sequence': 1,
        ...     'leg_type': 'short_call',
        ...     ...
        ... }])
    """

    TABLE_PATH = '/data/lake/trading/legs'

    # Schema definition
    SCHEMA = StructType([
        StructField('leg_id', StringType(), nullable=False),
        StructField('strategy_id', StringType(), nullable=False),
        StructField('leg_sequence', IntegerType(), nullable=False),
        StructField('leg_type', StringType(), nullable=False),
        StructField('action', StringType(), nullable=False),
        StructField('strike', FloatType(), nullable=False),
        StructField('expiration', DateType(), nullable=False),
        StructField('delta_at_entry', FloatType(), nullable=True),
        StructField('quantity', IntegerType(), nullable=False),
        StructField('entry_price', FloatType(), nullable=True),
        StructField('leg_status', StringType(), nullable=False),
    ])

    def __init__(
        self,
        spark: Optional[SparkSession] = None,
        table_path: Optional[str] = None
    ):
        """
        Initialize legs table manager.

        Args:
            spark: PySpark session (required for Delta Lake operations)
            table_path: Delta Lake table path (default: /data/lake/trading/legs)
        """
        if not SPARK_AVAILABLE:
            raise ImportError(
                "PySpark is required for LegsTable. "
                "Install: pip install pyspark delta-spark"
            )

        self.spark = spark
        self.table_path = table_path or self.TABLE_PATH

    def create_table(self) -> None:
        """
        Create Delta Lake legs table with proper schema and configuration.

        Configuration:
        - Partitioned by expiration for efficient date-range queries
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
            .partitionBy('expiration') \
            .save(self.table_path)

        # Enable Change Data Feed (CDF) for audit trail
        DeltaTable.forPath(self.spark, self.table_path) \
            .alter() \
            .setTableProperty('delta.enableChangeDataFeed', 'true')

        print(f"✓ Created legs table at {self.table_path}")
        print(f"  Partitioned by: expiration")
        print(f"  CDF enabled: true")

    def write_legs(self, legs_data: List[Dict]) -> None:
        """
        Write multiple leg records to Delta Lake.

        Args:
            legs_data: List of dicts with leg fields matching schema

        Required fields for each leg:
            - leg_id, strategy_id, leg_sequence, leg_type, action
            - strike, expiration, quantity, leg_status
        """
        if not self.spark:
            raise RuntimeError("Spark session required to write legs")

        # Validate required fields
        required = [
            'leg_id', 'strategy_id', 'leg_sequence', 'leg_type', 'action',
            'strike', 'expiration', 'quantity', 'leg_status'
        ]

        for leg in legs_data:
            missing = [field for field in required if field not in leg]
            if missing:
                raise ValueError(f"Leg {leg.get('leg_id', 'unknown')} missing required fields: {missing}")

        # Convert list of dicts to Spark DataFrame
        from pyspark.sql import Row

        rows = [Row(**leg) for leg in legs_data]
        df = self.spark.createDataFrame(rows, schema=self.SCHEMA)

        df.write.format('delta').mode('append').save(self.table_path)

        strategy_id = legs_data[0]['strategy_id'] if legs_data else 'unknown'
        print(f"✓ Wrote {len(legs_data)} legs for strategy {strategy_id} to legs table")

    def update_leg_status(
        self,
        leg_id: str,
        new_status: str,
        fill_price: Optional[float] = None
    ) -> None:
        """
        Update leg status and optionally fill price in Delta Lake.

        Args:
            leg_id: Leg ID to update
            new_status: New status (pending, submitted, filled, rejected)
            fill_price: Fill price (required if status is 'filled')

        Note: This update is tracked by CDF for audit trail.
        """
        if not self.spark:
            raise RuntimeError("Spark session required to update leg")

        delta_table = DeltaTable.forPath(self.spark, self.table_path)

        # Build update set
        update_set = {f"leg_status = '{new_status}'"}
        if fill_price is not None:
            update_set.add(f"entry_price = {fill_price}")

        # Update leg
        delta_table.update(
            condition=f"leg_id = '{leg_id}'",
            set=update_set
        )

        print(f"✓ Updated leg {leg_id} status to {new_status}")

    def update_strategy_legs_status(
        self,
        strategy_id: str,
        new_status: str
    ) -> None:
        """
        Update all legs for a strategy to new status.

        Args:
            strategy_id: Strategy ID
            new_status: New status for all legs

        Note: This update is tracked by CDF for audit trail.
        """
        if not self.spark:
            raise RuntimeError("Spark session required to update legs")

        delta_table = DeltaTable.forPath(self.spark, self.table_path)

        delta_table.update(
            condition=f"strategy_id = '{strategy_id}'",
            set={f"leg_status = '{new_status}'"}
        )

        print(f"✓ Updated all legs for strategy {strategy_id} to {new_status}")

    def read_legs_by_strategy(self, strategy_id: str) -> List[Dict]:
        """
        Read all legs for a strategy (foreign key query).

        Args:
            strategy_id: Strategy ID to query

        Returns:
            List of dicts with leg data, ordered by leg_sequence
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read legs")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"strategy_id = '{strategy_id}'") \
            .orderBy('leg_sequence')

        return [row.asDict() for row in df.collect()]

    def read_leg(self, leg_id: str) -> Optional[Dict]:
        """
        Read leg by ID.

        Args:
            leg_id: Leg ID to read

        Returns:
            Dict with leg data, or None if not found
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read leg")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"leg_id = '{leg_id}'")

        if df.count() == 0:
            return None

        row = df.first()
        return row.asDict()

    def get_leg_count(self, strategy_id: Optional[str] = None) -> int:
        """
        Get total number of legs (optionally filtered by strategy).

        Args:
            strategy_id: Filter by strategy ID (optional)

        Returns:
            Count of legs
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        df = self.spark.read.format('delta').load(self.table_path)

        if strategy_id:
            df = df.filter(f"strategy_id = '{strategy_id}'")

        return df.count()

    def table_exists(self) -> bool:
        """
        Check if legs table exists.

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
