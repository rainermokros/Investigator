"""
Market Bars (OHLCV) Delta Lake Table

Stores historical OHLCV (Open, High, Low, Close, Volume) data
for underlying assets (SPY, QQQ, IWM) permanently in Delta Lake.

This is critical for:
- Backtesting strategies
- Historical analysis
- ML model training
- Technical indicator calculation
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class MarketBar:
    """OHLCV bar data with volatility info."""
    symbol: str           # SPY, QQQ, IWM
    timestamp: datetime  # Bar timestamp
    open: float          # Open price
    high: float          # High price
    low: float           # Low price
    close: float         # Close price
    volume: int          # Volume
    interval: str        # Bar interval (1m, 5m, 1h, 1d)
    iv: Optional[float] = None  # Implied volatility (OPTION_IMPLIED_VOLATILITY)
    hv: Optional[float] = None  # Historical volatility (HISTORICAL_VOLATILITY)


class MarketBarsTable:
    """
    Delta Lake table for market OHLCV bars.

    Schema:
    - timestamp: Bar timestamp (primary key component)
    - symbol: Underlying symbol (SPY, QQQ, IWM)
    - open: Open price
    - high: High price
    - low: Low price
    - close: Close price
    - volume: Trading volume
    - interval: Bar interval (1m, 5m, 1h, 1d)
    - date: Date of bar for partitioning
    - yearmonth: Year-month for partitioning

    Partitioning:
    - symbol: Partition by underlying symbol
    - yearmonth: Partition by year-month
    """

    def __init__(self, table_path: str = "data/lake/market_bars"):
        """Initialize market bars table."""
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        schema = pl.Schema({
            'timestamp': pl.Datetime("us"),
            'symbol': pl.String,
            'open': pl.Float64,
            'high': pl.Float64,
            'low': pl.Float64,
            'close': pl.Float64,
            'volume': pl.Int64,
            'interval': pl.String,  # 1m, 5m, 1h, 1d
            'iv': pl.Float64,  # Implied volatility
            'hv': pl.Float64,  # Historical volatility
            'date': pl.Date,
            'yearmonth': pl.Int32,
        })

        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
            partition_by=["symbol", "yearmonth"]
        )

        logger.info(f"✓ Created Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    def write_bars(self, bars: List[MarketBar]) -> int:
        """
        Write OHLCV bars with idempotent deduplication.

        Deduplication key: timestamp + symbol + interval

        Args:
            bars: List of MarketBar objects

        Returns:
            int: Number of bars written
        """
        if not bars:
            return 0

        # Convert to Polars DataFrame
        data = []
        for bar in bars:
            # Normalize timestamp to naive datetime (remove timezone info)
            ts = bar.timestamp

            # Handle both date and datetime objects
            from datetime import date
            if isinstance(ts, date) and not isinstance(ts, datetime):
                # It's a date object, convert to datetime at midnight
                ts = datetime.combine(ts, datetime.min.time())
            elif hasattr(ts, 'tzinfo') and ts.tzinfo is not None:
                # It's a datetime with timezone, remove timezone
                ts = ts.replace(tzinfo=None)

            yearmonth = int(ts.strftime("%Y%m"))
            data.append({
                'timestamp': ts,
                'symbol': bar.symbol,
                'open': bar.open,
                'high': bar.high,
                'low': bar.low,
                'close': bar.close,
                'volume': bar.volume,
                'interval': bar.interval,
                'iv': bar.iv if bar.iv is not None else 0.0,  # Implied volatility
                'hv': bar.hv if bar.hv is not None else 0.0,  # Historical volatility
                'date': ts.date() if isinstance(ts, datetime) else ts,
                'yearmonth': yearmonth,
            })

        df = pl.DataFrame(data)

        # Deduplicate
        df_deduped = df.sort('timestamp', descending=True).unique(
            subset=['timestamp', 'symbol', 'interval'],
            keep='first'
        )

        # Anti-join with existing data
        dt = self.get_table()
        existing_df = pl.from_pandas(dt.to_pandas())

        # Ensure both dataframes have the same timestamp type
        # Cast timestamps to naive datetime if they have timezone info
        if existing_df['timestamp'].dtype == pl.Datetime("us", "America/New_York"):
            existing_df = existing_df.with_columns(
                pl.col('timestamp').dt.replace_time_zone(None)
            )

        batch_keys = df_deduped.select(['timestamp', 'symbol', 'interval']).unique()
        existing_filtered = existing_df.join(
            batch_keys,
            on=['timestamp', 'symbol', 'interval'],
            how='inner'
        )

        if len(existing_filtered) > 0:
            joined = df_deduped.join(
                existing_filtered.select(['timestamp', 'symbol', 'interval', 'open']),
                on=['timestamp', 'symbol', 'interval'],
                how='left'
            )
            new_bars = joined.filter(pl.col("open_right").is_null())
            new_bars = new_bars.drop('open_right')
        else:
            new_bars = df_deduped

        if len(new_bars) > 0:
            write_deltalake(
                str(self.table_path),
                new_bars,
                mode="append"
            )
            logger.info(
                f"✓ Wrote {len(new_bars)} market bars for {bars[0].symbol} "
                f"({bars[0].interval} interval)"
            )

        return len(new_bars)

    def read_latest_bars(
        self,
        symbol: str,
        interval: str = "1d",
        limit: int = 100
    ) -> pl.DataFrame:
        """Read latest bars for symbol."""
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        df_filtered = df.filter(
            (pl.col("symbol") == symbol) &
            (pl.col("interval") == interval)
        ).sort("timestamp", descending=True).limit(limit)

        return df_filtered

    def get_bars_summary(self) -> dict:
        """Get summary of market bars table."""
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        if len(df) == 0:
            return {
                "total_rows": 0,
                "symbols": [],
                "intervals": [],
                "date_range": None,
                "latest_timestamp": None,
            }

        return {
            "total_rows": len(df),
            "symbols": df.select(pl.col("symbol").unique()).to_series().to_list(),
            "intervals": df.select(pl.col("interval").unique()).to_series().to_list(),
            "date_range": {
                "start": df.select(pl.col("timestamp").min()).item(),
                "end": df.select(pl.col("timestamp").max()).item(),
            },
            "latest_timestamp": df.select(pl.col("timestamp").max()).item(),
        }
