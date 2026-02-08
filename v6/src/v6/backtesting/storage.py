"""
Backtest Results Storage (Delta Lake)

Persists backtest results to Delta Lake for historical tracking
and dashboard visualization.

Key features:
- BacktestResultsTable: Delta Lake table with proper schema
- Persist backtest results with Monte Carlo and walk-forward data
- Load historical backtests for comparison
- Query by strategy, symbol, date range
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List, Dict, Any

import polars as pl
from deltalake import DeltaTable, write_deltalake
from loguru import logger


@dataclass
class BacktestRecord:
    """Single backtest result record."""
    backtest_id: str
    timestamp: datetime
    strategy_type: str
    symbol: str
    start_date: date
    end_date: date
    initial_capital: float
    final_capital: float
    total_return: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    num_trades: int
    monte_carlo_results: Optional[str]  # JSON string
    walk_forward_results: Optional[str]  # JSON string
    config: Optional[str]  # JSON string


class BacktestResultsTable:
    """
    Delta Lake table for backtest results.

    Schema:
    - backtest_id: Unique identifier for the backtest
    - timestamp: When backtest was run
    - strategy_type: Strategy type (iron_condor, credit_spread, etc.)
    - symbol: Underlying symbol
    - start_date: Backtest start date
    - end_date: Backtest end date
    - initial_capital: Starting capital
    - final_capital: Ending capital
    - total_return: Total return percentage
    - sharpe_ratio: Sharpe ratio
    - sortino_ratio: Sortino ratio
    - max_drawdown: Maximum drawdown
    - win_rate: Win rate
    - profit_factor: Profit factor
    - num_trades: Number of trades
    - monte_carlo_results: JSON string of Monte Carlo results
    - walk_forward_results: JSON string of walk-forward results
    - config: JSON string of backtest configuration

    Partitioned by: strategy_type, symbol
    """

    def __init__(self, table_path: str = "data/lake/backtest_results"):
        """
        Initialize backtest results table.

        Args:
            table_path: Path to Delta Lake table
        """
        self.table_path = Path(table_path)
        self._ensure_table_exists()

    def _ensure_table_exists(self) -> None:
        """Create table if it doesn't exist."""
        if DeltaTable.is_deltatable(str(self.table_path)):
            return

        # Schema for backtest results
        schema = pl.Schema({
            'backtest_id': pl.String,
            'timestamp': pl.Datetime("us"),
            'strategy_type': pl.String,
            'symbol': pl.String,
            'start_date': pl.Date,
            'end_date': pl.Date,
            'initial_capital': pl.Float64,
            'final_capital': pl.Float64,
            'total_return': pl.Float64,
            'sharpe_ratio': pl.Float64,
            'sortino_ratio': pl.Float64,
            'max_drawdown': pl.Float64,
            'win_rate': pl.Float64,
            'profit_factor': pl.Float64,
            'num_trades': pl.Int32,
            'monte_carlo_results': pl.String,  # JSON
            'walk_forward_results': pl.String,  # JSON
            'config': pl.String,  # JSON
        })

        # Create empty table
        empty_df = pl.DataFrame(schema=schema)
        write_deltalake(
            str(self.table_path),
            empty_df.limit(0),
            mode="overwrite",
            partition_by=["strategy_type", "symbol"],
        )

        logger.info(f"Created Delta Lake table: {self.table_path}")

    def get_table(self) -> DeltaTable:
        """Get DeltaTable instance."""
        return DeltaTable(str(self.table_path))

    def persist_backtest(
        self,
        results: Dict[str, Any],
        strategy_type: str,
        symbol: str,
    ) -> str:
        """
        Persist backtest results to Delta Lake.

        Args:
            results: Backtest results dict (from run_backtest.py)
            strategy_type: Strategy type
            symbol: Primary symbol

        Returns:
            backtest_id: Unique identifier for the backtest
        """
        # Generate backtest ID
        backtest_id = f"{strategy_type}_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Extract backtest data
        bt = results.get("backtest", {})
        mc = results.get("monte_carlo")
        wf = results.get("walk_forward")
        config = results.get("config", {})

        # Convert to JSON strings
        mc_json = json.dumps(mc) if mc else None
        wf_json = json.dumps(wf) if wf else None
        config_json = json.dumps(config) if config else None

        # Parse dates
        start_date = datetime.fromisoformat(config.get("start_date", "")).date() if config.get("start_date") else date.today()
        end_date = datetime.fromisoformat(config.get("end_date", "")).date() if config.get("end_date") else date.today()

        # Create record
        record = {
            "backtest_id": backtest_id,
            "timestamp": datetime.now(),
            "strategy_type": strategy_type,
            "symbol": symbol,
            "start_date": start_date,
            "end_date": end_date,
            "initial_capital": config.get("initial_capital", 100000.0),
            "final_capital": bt.get("final_equity", 0.0),
            "total_return": bt.get("total_return", 0.0),
            "sharpe_ratio": bt.get("sharpe_ratio", 0.0),
            "sortino_ratio": bt.get("sortino_ratio", 0.0),
            "max_drawdown": bt.get("max_drawdown", 0.0),
            "win_rate": bt.get("win_rate", 0.0),
            "profit_factor": bt.get("profit_factor", 0.0),
            "num_trades": bt.get("num_trades", 0),
            "monte_carlo_results": mc_json,
            "walk_forward_results": wf_json,
            "config": config_json,
        }

        # Write to Delta Lake
        df = pl.DataFrame([record])
        write_deltalake(
            str(self.table_path),
            df,
            mode="append",
        )

        logger.info(f"Persisted backtest {backtest_id}")

        return backtest_id

    def load_backtest_history(
        self,
        strategy_type: Optional[str] = None,
        symbol: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> pl.DataFrame:
        """
        Load historical backtest results.

        Args:
            strategy_type: Filter by strategy type
            symbol: Filter by symbol
            start_date: Filter by backtest start date
            end_date: Filter by backtest end date

        Returns:
            DataFrame with backtest results
        """
        dt = self.get_table()
        df = pl.from_pandas(dt.to_pandas())

        # Apply filters
        if strategy_type:
            df = df.filter(pl.col("strategy_type") == strategy_type)
        if symbol:
            df = df.filter(pl.col("symbol") == symbol)
        if start_date:
            df = df.filter(pl.col("start_date") >= start_date)
        if end_date:
            df = df.filter(pl.col("end_date") <= end_date)

        return df.sort("timestamp", descending=True)

    def load_backtest(self, backtest_id: str) -> Optional[Dict[str, Any]]:
        """
        Load a specific backtest by ID.

        Args:
            backtest_id: Backtest identifier

        Returns:
            Dict with backtest results or None if not found
        """
        df = self.load_backtest_history()
        result = df.filter(pl.col("backtest_id") == backtest_id)

        if len(result) == 0:
            return None

        row = result.row(0, named=True)

        # Parse JSON strings
        mc_results = json.loads(row["monte_carlo_results"]) if row["monte_carlo_results"] else None
        wf_results = json.loads(row["walk_forward_results"]) if row["walk_forward_results"] else None
        config = json.loads(row["config"]) if row["config"] else {}

        return {
            "backtest": {
                "total_return": row["total_return"],
                "final_equity": row["final_capital"],
                "sharpe_ratio": row["sharpe_ratio"],
                "sortino_ratio": row["sortino_ratio"],
                "max_drawdown": row["max_drawdown"],
                "win_rate": row["win_rate"],
                "profit_factor": row["profit_factor"],
                "num_trades": row["num_trades"],
            },
            "monte_carlo": mc_results,
            "walk_forward": wf_results,
            "config": config,
        }

    def get_summary_statistics(self) -> Dict[str, Any]:
        """
        Get summary statistics of all backtests.

        Returns:
            Dict with summary stats
        """
        df = self.load_backtest_history()

        if len(df) == 0:
            return {
                "total_backtests": 0,
                "strategy_types": [],
                "symbols": [],
            }

        return {
            "total_backtests": len(df),
            "strategy_types": df.select("strategy_type").unique().to_series().to_list(),
            "symbols": df.select("symbol").unique().to_series().to_list(),
            "date_range": {
                "earliest": df.select("start_date").min().item(),
                "latest": df.select("end_date").max().item(),
            },
            "avg_return": df.select("total_return").mean().item(),
            "avg_sharpe": df.select("sharpe_ratio").mean().item(),
            "avg_win_rate": df.select("win_rate").mean().item(),
        }

    def compare_strategies(
        self,
        backtest_ids: List[str],
    ) -> pl.DataFrame:
        """
        Compare multiple backtests side-by-side.

        Args:
            backtest_ids: List of backtest IDs to compare

        Returns:
            DataFrame with comparison
        """
        df = self.load_backtest_history()
        filtered = df.filter(pl.col("backtest_id").is_in(backtest_ids))

        # Select key metrics for comparison
        comparison = filtered.select([
            "backtest_id",
            "strategy_type",
            "symbol",
            "start_date",
            "end_date",
            "total_return",
            "sharpe_ratio",
            "max_drawdown",
            "win_rate",
            "profit_factor",
            "num_trades",
        ])

        return comparison
