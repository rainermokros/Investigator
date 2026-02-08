"""
Executions Table - Query historical execution data from Delta Lake.

This module provides the ExecutionsTable class for querying and analyzing
historical execution data stored in Delta Lake. Used by ParameterTuner
to calculate optimal execution parameters.

Key features:
- Query executions by symbol/strategy type
- Calculate slippage metrics (vs midpoint)
- Calculate fill times
- Filter by date range

Usage:
    from v6.system_monitor.data.executions import ExecutionsTable

    executions = ExecutionsTable()

    df = await executions.get_execution_stats(
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        start_date=datetime.now() - timedelta(days=30)
    )

    print(f"Average slippage: {df['slippage_pct'].mean():.2f}%")
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class ExecutionRecord:
    """
    Historical execution record.

    Attributes:
        execution_id: Unique execution identifier
        timestamp: Execution timestamp
        symbol: Underlying symbol
        strategy_type: Strategy type (IRON_CONDOR, etc.)

        Order details:
        - order_id: Order ID from broker
        - action: BUY or SELL
        - right: CALL or PUT
        - strike: Option strike price
        - expiration: Option expiration date
        - quantity: Number of contracts

        Price data at entry:
        - limit_price: Limit price for order
        - bid_at_entry: Bid price at order entry
        - ask_at_entry: Ask price at order entry
        - mid_at_entry: Midpoint at order entry

        Fill data:
        - status: FILLED, PARTIAL, CANCELLED
        - fill_price: Actual fill price
        - filled_at: Fill timestamp

        Calculated metrics:
        - slippage_pct: Slippage vs midpoint (%)
        - fill_time_sec: Time to fill (seconds)

        Context:
        - iv_rank: IV rank at entry
        - vix: VIX at entry
        - regime: Market regime at entry
    """
    execution_id: str
    timestamp: datetime
    symbol: str
    strategy_type: str

    # Order details
    order_id: str
    action: str              # BUY or SELL
    right: str               # CALL or PUT
    strike: float
    expiration: datetime
    quantity: int

    # Price data at entry
    limit_price: float
    bid_at_entry: float
    ask_at_entry: float
    mid_at_entry: float

    # Fill data
    status: str              # FILLED, PARTIAL, CANCELLED
    fill_price: Optional[float]
    filled_at: Optional[datetime]

    # Calculated metrics
    slippage_pct: float      # Calculated from mid
    fill_time_sec: float     # Time to fill

    # Context
    iv_rank: Optional[float]
    vix: Optional[float]
    regime: Optional[str]


class ExecutionsTable:
    """
    Query historical execution data from Delta Lake.

    Provides methods for querying execution data with calculated
    metrics like slippage and fill times.

    Attributes:
        table_path: Path to Delta Lake table
    """

    def __init__(self, table_path: str = "data/lake/executions"):
        """
        Initialize executions table.

        Args:
            table_path: Path to Delta Lake table (default: data/lake/executions)
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()
        self.logger = logger.bind(component="ExecutionsTable")

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for executions
        schema = pl.Schema({
            'execution_id': pl.String,
            'timestamp': pl.Datetime("us"),
            'symbol': pl.String,
            'strategy_type': pl.String,

            # Order details
            'order_id': pl.String,
            'action': pl.String,
            'right': pl.String,
            'strike': pl.Float64,
            'expiration': pl.Datetime("us"),
            'quantity': pl.Int64,

            # Price data at entry
            'limit_price': pl.Float64,
            'bid_at_entry': pl.Float64,
            'ask_at_entry': pl.Float64,
            'mid_at_entry': pl.Float64,

            # Fill data
            'status': pl.String,
            'fill_price': pl.Float64,
            'filled_at': pl.Datetime("us"),

            # Calculated metrics
            'slippage_pct': pl.Float64,
            'fill_time_sec': pl.Float64,

            # Context
            'iv_rank': pl.Float64,
            'vix': pl.Float64,
            'regime': pl.String,

            # Partitioning
            'date': pl.Date,
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
        )

        logger.info(f"Created executions Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    async def get_execution_stats(
        self,
        symbol: str,
        strategy_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> pl.DataFrame:
        """
        Get execution statistics with slippage analysis.

        Returns DataFrame with columns:
        - execution_id
        - symbol
        - strategy_type
        - filled (bool)
        - filled_at_limit (bool)
        - filled_at_or_better_mid (bool)
        - slippage_pct (float)
        - fill_time_sec (float)

        Args:
            symbol: Underlying symbol to query
            strategy_type: Optional strategy type filter
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            DataFrame with execution statistics
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return pl.DataFrame({
                'execution_id': pl.Series([], dtype=pl.String),
                'symbol': pl.Series([], dtype=pl.String),
                'strategy_type': pl.Series([], dtype=pl.String),
                'filled': pl.Series([], dtype=pl.Boolean),
                'filled_at_limit': pl.Series([], dtype=pl.Boolean),
                'filled_at_or_better_mid': pl.Series([], dtype=pl.Boolean),
                'slippage_pct': pl.Series([], dtype=pl.Float64),
                'fill_time_sec': pl.Series([], dtype=pl.Float64),
            })

        # Apply filters
        df = df.filter(pl.col("symbol") == symbol)

        if strategy_type:
            df = df.filter(pl.col("strategy_type") == strategy_type)
        if start_date:
            df = df.filter(pl.col("timestamp") >= start_date)
        if end_date:
            df = df.filter(pl.col("timestamp") <= end_date)

        if df.is_empty():
            return pl.DataFrame({
                'execution_id': pl.Series([], dtype=pl.String),
                'symbol': pl.Series([], dtype=pl.String),
                'strategy_type': pl.Series([], dtype=pl.String),
                'filled': pl.Series([], dtype=pl.Boolean),
                'filled_at_limit': pl.Series([], dtype=pl.Boolean),
                'filled_at_or_better_mid': pl.Series([], dtype=pl.Boolean),
                'slippage_pct': pl.Series([], dtype=pl.Float64),
                'fill_time_sec': pl.Series([], dtype=pl.Float64),
            })

        # Calculate derived metrics
        df = df.with_columns([
            # filled: status is FILLED
            pl.col("status").eq(pl.lit("FILLED")).alias("filled"),

            # filled_at_limit: fill_price <= limit_price
            (pl.col("fill_price") <= pl.col("limit_price")).alias("filled_at_limit"),

            # filled_at_or_better_mid: fill_price <= mid_at_entry
            (pl.col("fill_price") <= pl.col("mid_at_entry")).alias("filled_at_or_better_mid"),
        ])

        # Select relevant columns
        result = df.select([
            'execution_id',
            'symbol',
            'strategy_type',
            'filled',
            'filled_at_limit',
            'filled_at_or_better_mid',
            'slippage_pct',
            'fill_time_sec',
        ])

        return result

    def store_execution(
        self,
        execution_id: str,
        timestamp: datetime,
        symbol: str,
        strategy_type: str,
        order_id: str,
        action: str,
        right: str,
        strike: float,
        expiration: datetime,
        quantity: int,
        limit_price: float,
        bid_at_entry: float,
        ask_at_entry: float,
        mid_at_entry: float,
        status: str,
        fill_price: Optional[float],
        filled_at: Optional[datetime],
        iv_rank: Optional[float] = None,
        vix: Optional[float] = None,
        regime: Optional[str] = None,
    ) -> None:
        """
        Store execution record to Delta Lake.

        Args:
            execution_id: Unique execution identifier
            timestamp: Execution timestamp
            symbol: Underlying symbol
            strategy_type: Strategy type
            order_id: Order ID
            action: BUY or SELL
            right: CALL or PUT
            strike: Strike price
            expiration: Expiration date
            quantity: Number of contracts
            limit_price: Limit price
            bid_at_entry: Bid at entry
            ask_at_entry: Ask at entry
            mid_at_entry: Midpoint at entry
            status: Order status
            fill_price: Fill price (if filled)
            filled_at: Fill timestamp (if filled)
            iv_rank: IV rank at entry
            vix: VIX at entry
            regime: Market regime at entry
        """
        # Calculate slippage
        if fill_price and mid_at_entry > 0:
            slippage_pct = abs((fill_price - mid_at_entry) / mid_at_entry * 100)
        else:
            slippage_pct = 0.0

        # Calculate fill time
        if filled_at and timestamp:
            fill_time_sec = (filled_at - timestamp).total_seconds()
        else:
            fill_time_sec = 0.0

        df = pl.DataFrame([{
            "execution_id": execution_id,
            "timestamp": timestamp,
            "symbol": symbol,
            "strategy_type": strategy_type,

            # Order details
            "order_id": order_id,
            "action": action,
            "right": right,
            "strike": strike,
            "expiration": expiration,
            "quantity": quantity,

            # Price data at entry
            "limit_price": limit_price,
            "bid_at_entry": bid_at_entry,
            "ask_at_entry": ask_at_entry,
            "mid_at_entry": mid_at_entry,

            # Fill data
            "status": status,
            "fill_price": fill_price,
            "filled_at": filled_at,

            # Calculated metrics
            "slippage_pct": slippage_pct,
            "fill_time_sec": fill_time_sec,

            # Context
            "iv_rank": iv_rank,
            "vix": vix,
            "regime": regime,

            # Partitioning
            "date": timestamp.date(),
        }])

        write_deltalake(self.table_path, df, mode="append")
        logger.info(f"Stored execution: {execution_id[:8]}... (symbol={symbol}, status={status})")

    def get_summary_stats(
        self,
        symbol: Optional[str] = None,
        days: int = 30
    ) -> dict:
        """
        Get summary statistics for executions.

        Args:
            symbol: Optional symbol filter
            days: Number of days to look back

        Returns:
            Dict with summary statistics
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if df.is_empty():
            return {
                "total_executions": 0,
                "filled_executions": 0,
                "fill_rate": 0.0,
                "avg_slippage_pct": 0.0,
                "avg_fill_time_sec": 0.0,
            }

        # Filter by date
        cutoff_date = datetime.now().date() - __import__('datetime').timedelta(days=days)
        df = df.filter(pl.col("date") >= cutoff_date)

        if symbol:
            df = df.filter(pl.col("symbol") == symbol)

        if df.is_empty():
            return {
                "total_executions": 0,
                "filled_executions": 0,
                "fill_rate": 0.0,
                "avg_slippage_pct": 0.0,
                "avg_fill_time_sec": 0.0,
            }

        filled = df.filter(pl.col("status") == "FILLED")

        return {
            "total_executions": len(df),
            "filled_executions": len(filled),
            "fill_rate": len(filled) / len(df) if len(df) > 0 else 0.0,
            "avg_slippage_pct": float(filled["slippage_pct"].mean()) if len(filled) > 0 else 0.0,
            "avg_fill_time_sec": float(filled["fill_time_sec"].mean()) if len(filled) > 0 else 0.0,
        }
