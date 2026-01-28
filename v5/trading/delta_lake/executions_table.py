"""Executions table manager for Delta Lake.

Audit log for order lifecycle events with CDF enabled.

Pattern reference: RESEARCH.md "Pattern 4: Comprehensive Decision Logging"
"""

import warnings
from typing import Dict, Optional, List
from datetime import datetime

try:
    from pyspark.sql import SparkSession
    from pyspark.sql.types import (
        StructType, StructField, StringType, TimestampType,
        FloatType
    )
    from delta import DeltaTable
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. ExecutionsTable will be limited.")


class ExecutionsTable:
    """
    Delta Lake executions table manager (audit log for order lifecycle).

    Schema:
    - execution_id (string, primary key)
    - strategy_id (string, foreign key → strategies.strategy_id)
    - order_id (string) - IB order ID
    - ib_status (string) - IB's status (Submitted, Filled, etc.)
    - fill_time (timestamp)
    - fill_prices (string) - JSON array of leg fill prices
    - slippage (float) - actual vs expected price difference
    - commission (float) - from whatIf
    - execution_timestamp (timestamp)
    - error_code (string, nullable)
    - error_message (string, nullable)

    Features:
    - Partitioned by execution_timestamp for time-series queries
    - CDF (Change Data Feed) enabled for complete audit trail
    - Append-only mode for new records

    Integration:
    - OrderTracker.on_fill() and on_status_update() write to this table
    - Provides complete audit trail for compliance and post-mortem

    Example:
        >>> table = ExecutionsTable(spark, '/data/lake/trading/executions')
        >>> table.create_table()
        >>> table.write_execution({
        ...     'strategy_id': 'strat_20260128_spy_ic_001',
        ...     'order_id': '12345',
        ...     'ib_status': 'Filled',
        ...     'fill_time': datetime.now(),
        ...     ...
        ... })
    """

    TABLE_PATH = '/data/lake/trading/executions'

    # Schema definition
    SCHEMA = StructType([
        StructField('execution_id', StringType(), nullable=False),
        StructField('strategy_id', StringType(), nullable=False),
        StructField('order_id', StringType(), nullable=True),
        StructField('ib_status', StringType(), nullable=True),
        StructField('fill_time', TimestampType(), nullable=True),
        StructField('fill_prices', StringType(), nullable=True),
        StructField('slippage', FloatType(), nullable=True),
        StructField('commission', FloatType(), nullable=True),
        StructField('execution_timestamp', TimestampType(), nullable=False),
        StructField('error_code', StringType(), nullable=True),
        StructField('error_message', StringType(), nullable=True),
    ])

    def __init__(
        self,
        spark: Optional[SparkSession] = None,
        table_path: Optional[str] = None
    ):
        """
        Initialize executions table manager.

        Args:
            spark: PySpark session (required for Delta Lake operations)
            table_path: Delta Lake table path (default: /data/lake/trading/executions)
        """
        if not SPARK_AVAILABLE:
            raise ImportError(
                "PySpark is required for ExecutionsTable. "
                "Install: pip install pyspark delta-spark"
            )

        self.spark = spark
        self.table_path = table_path or self.TABLE_PATH

    def create_table(self) -> None:
        """
        Create Delta Lake executions table with proper schema and configuration.

        Configuration:
        - Partitioned by execution_timestamp for time-series queries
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
            .partitionBy('execution_timestamp') \
            .save(self.table_path)

        # Enable Change Data Feed (CDF) for audit trail
        DeltaTable.forPath(self.spark, self.table_path) \
            .alter() \
            .setTableProperty('delta.enableChangeDataFeed', 'true')

        print(f"✓ Created executions table at {self.table_path}")
        print(f"  Partitioned by: execution_timestamp")
        print(f"  CDF enabled: true")

    def write_execution(self, execution_data: Dict) -> None:
        """
        Write execution record to Delta Lake.

        Args:
            execution_data: Dict with execution fields matching schema

        Required fields:
            - execution_id, strategy_id, execution_timestamp
        """
        if not self.spark:
            raise RuntimeError("Spark session required to write execution")

        # Validate required fields
        required = ['execution_id', 'strategy_id', 'execution_timestamp']
        missing = [field for field in required if field not in execution_data]
        if missing:
            raise ValueError(f"Missing required fields: {missing}")

        # Generate execution_id if not provided
        if 'execution_id' not in execution_data or not execution_data['execution_id']:
            execution_data['execution_id'] = self.generate_execution_id(
                execution_data.get('strategy_id', 'unknown')
            )

        # Convert dict to Spark Row and write
        from pyspark.sql import Row

        row = Row(**execution_data)
        df = self.spark.createDataFrame([row], schema=self.SCHEMA)

        df.write.format('delta').mode('append').save(self.table_path)

        print(f"✓ Wrote execution {execution_data['execution_id']} to executions table")

    def read_executions_by_strategy(self, strategy_id: str) -> List[Dict]:
        """
        Read all executions for a strategy.

        Args:
            strategy_id: Strategy ID to query

        Returns:
            List of dicts with execution data, ordered by timestamp
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read executions")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"strategy_id = '{strategy_id}'") \
            .orderBy('execution_timestamp')

        return [row.asDict() for row in df.collect()]

    def read_by_order_id(self, order_id: int) -> Optional[Dict]:
        """
        Read execution by IB order ID.

        Args:
            order_id: IB order ID

        Returns:
            Dict with execution data, or None if not found
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read execution")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"order_id = {order_id}")

        if df.count() == 0:
            return None

        # Get most recent execution
        row = df.orderBy('execution_timestamp', ascending=False).first()
        return row.asDict() if row else None

    def read_executions_by_date_range(
        self,
        start_timestamp: datetime,
        end_timestamp: datetime
    ) -> List[Dict]:
        """
        Read executions within time range.

        Args:
            start_timestamp: Start timestamp (inclusive)
            end_timestamp: End timestamp (inclusive)

        Returns:
            List of dicts with execution data
        """
        if not self.spark:
            raise RuntimeError("Spark session required to read executions")

        df = self.spark.read.format('delta') \
            .load(self.table_path) \
            .filter(f"execution_timestamp >= '{start_timestamp}'") \
            .filter(f"execution_timestamp <= '{end_timestamp}'") \
            .orderBy('execution_timestamp')

        return [row.asDict() for row in df.collect()]

    def get_fill_prices(self, strategy_id: str) -> List[float]:
        """
        Extract all fill prices for a strategy.

        Args:
            strategy_id: Strategy ID

        Returns:
            List of fill prices (from filled executions)
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        executions = self.read_executions_by_strategy(strategy_id)

        fill_prices = []
        for execution in executions:
            if execution.get('fill_prices'):
                try:
                    import json
                    prices = json.loads(execution['fill_prices'])
                    fill_prices.extend(prices)
                except:
                    pass

        return fill_prices

    def get_average_slippage(self, strategy_id: str) -> Optional[float]:
        """
        Calculate average slippage for a strategy.

        Args:
            strategy_id: Strategy ID

        Returns:
            Average slippage, or None if no fills
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        executions = self.read_executions_by_strategy(strategy_id)

        slippages = [e['slippage'] for e in executions if e.get('slippage') is not None]

        if not slippages:
            return None

        return sum(slippages) / len(slippages)

    def get_execution_count(self, strategy_id: Optional[str] = None) -> int:
        """
        Get total number of executions (optionally filtered by strategy).

        Args:
            strategy_id: Filter by strategy ID (optional)

        Returns:
            Count of executions
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        df = self.spark.read.format('delta').load(self.table_path)

        if strategy_id:
            df = df.filter(f"strategy_id = '{strategy_id}'")

        return df.count()

    def table_exists(self) -> bool:
        """
        Check if executions table exists.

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

    def generate_execution_id(self, strategy_id: str) -> str:
        """
        Generate unique execution ID.

        Format: exec_{strategy_id}_{timestamp}

        Args:
            strategy_id: Strategy ID

        Returns:
            Execution ID string
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]  # Milliseconds
        return f"exec_{strategy_id}_{timestamp}"

    def get_execution_summary(self, strategy_id: str) -> Dict:
        """
        Get summary of executions for a strategy.

        Args:
            strategy_id: Strategy ID

        Returns:
            Dict with execution summary:
                - total_executions (int)
                - fill_count (int)
                - reject_count (int)
                - avg_slippage (float or None)
                - total_commission (float)
                - first_fill_time (datetime or None)
                - last_fill_time (datetime or None)
        """
        if not self.spark:
            raise RuntimeError("Spark session required")

        executions = self.read_executions_by_strategy(strategy_id)

        fill_count = sum(1 for e in executions if e.get('ib_status') == 'Filled')
        reject_count = sum(1 for e in executions if e.get('ib_status') in ['Rejected', 'Cancelled'])

        fill_times = [e['fill_time'] for e in executions if e.get('fill_time')]

        commissions = [e['commission'] for e in executions if e.get('commission') is not None]

        return {
            'strategy_id': strategy_id,
            'total_executions': len(executions),
            'fill_count': fill_count,
            'reject_count': reject_count,
            'avg_slippage': self.get_average_slippage(strategy_id),
            'total_commission': sum(commissions) if commissions else 0.0,
            'first_fill_time': min(fill_times) if fill_times else None,
            'last_fill_time': max(fill_times) if fill_times else None
        }
