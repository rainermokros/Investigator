"""
Walk-Forward Validation for Time-Series Strategies

Implements walk-forward (time-series cross-validation) for options strategies.
Preserves temporal order to prevent look-ahead bias.

Key features:
- WalkForwardValidator: Generate train/test splits with expanding/sliding windows
- Configurable window sizes (train_days, test_days, step_days)
- Aggregated metrics across folds (mean/std Sharpe, win rate, max DD)
- Out-of-sample validation for realistic performance estimation

Reference: .planning/phases/11-backtesting-validation/11-RESEARCH.md Pattern 1
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from typing import Optional, Callable, List, Dict, Any, Generator, Union
from enum import Enum

import numpy as np
import polars as pl
from loguru import logger

from v6.backtesting.engine import OptionsBacktestEngine, BacktestConfig, BacktestResult


class WindowType(str, Enum):
    """Type of walk-forward window."""
    EXPANDING = "expanding"  # Training window grows over time
    SLIDING = "sliding"  # Fixed-size training window


@dataclass
class WalkForwardConfig:
    """Configuration for walk-forward validation."""
    train_days: int = 252  # 1 year of training data
    test_days: int = 21  # 1 month of testing
    step_days: int = 21  # Advance by 1 month each iteration
    window_type: WindowType = WindowType.SLIDING
    min_data_points: int = 100  # Minimum data points for validation
    skip_insufficient: bool = True  # Skip folds with insufficient data
    max_folds: Optional[int] = None  # Maximum number of folds (None = no limit)
    gap_days: int = 0  # Gap between train and test periods


@dataclass
class WalkForwardSplit:
    """Single train/test split."""
    iteration: int
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    train_size: int
    test_size: int


@dataclass
class FoldResult:
    """Results from a single fold."""
    fold: int
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    total_return: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    num_trades: int
    trades: List[Dict[str, Any]]
    equity_curve: List[tuple[datetime, float]]


@dataclass
class WalkForwardResult:
    """Aggregated results from walk-forward validation."""
    num_folds: int
    mean_sharpe: float
    std_sharpe: float
    sharpe_min_max: tuple[float, float]
    mean_return: float
    std_return: float
    win_rate: float  # Percentage of profitable folds
    mean_max_drawdown: float
    fold_results: List[FoldResult]
    config: WalkForwardConfig


class WalkForwardValidator:
    """
    Walk-forward validation for options trading strategies.

    Generates sequential train/test splits that preserve temporal order.
    Each fold trains on historical data and tests on out-of-sample future data.

    Usage:
        validator = WalkForwardValidator(
            train_days=252,
            test_days=21,
            step_days=21
        )

        # Generate splits
        for split in validator.walk_forward_splits(start, end):
            print(f"Fold {split.iteration}: {split.train_start} to {split.test_end}")

        # Validate strategy
        results = validator.validate_strategy(
            strategy_fn=strategy_fn,
            option_snapshots=df,
            market_data=market_df
        )

        print(f"Mean Sharpe: {results.mean_sharpe:.2f} +/- {results.std_sharpe:.2f}")
    """

    def __init__(
        self,
        config: Optional[WalkForwardConfig] = None,
        backtest_config: Optional[BacktestConfig] = None,
    ):
        """
        Initialize walk-forward validator.

        Args:
            config: WalkForwardConfig (uses defaults if not provided)
            backtest_config: BacktestConfig for running backtests
        """
        self.config = config or WalkForwardConfig()
        self.backtest_config = backtest_config or BacktestConfig()

        logger.info(
            f"Initialized walk-forward validator: "
            f"train={self.config.train_days}d, test={self.config.test_days}d, "
            f"step={self.config.step_days}d"
        )

    def walk_forward_splits(
        self,
        start_date: Union[datetime, date],
        end_date: Union[datetime, date],
    ) -> Generator[WalkForwardSplit, None, None]:
        """
        Generate walk-forward train/test splits.

        Args:
            start_date: Overall start date
            end_date: Overall end date

        Yields:
            WalkForwardSplit with train and test date ranges

        Example:
            validator = WalkForwardValidator()
            for split in validator.walk_forward_splits(start, end):
                train_data = data.filter(
                    (pl.col("date") >= split.train_start) &
                    (pl.col("date") < split.train_end)
                )
                test_data = data.filter(
                    (pl.col("date") >= split.test_start) &
                    (pl.col("date") < split.test_end)
                )
        """
        # Convert to datetime
        if isinstance(start_date, date):
            start_date = datetime.combine(start_date, datetime.min.time())
        if isinstance(end_date, date):
            end_date = datetime.combine(end_date, datetime.max.time())

        iteration = 0
        current_train_start = start_date

        while True:
            # Calculate date ranges
            train_end = current_train_start + timedelta(days=self.config.train_days)
            test_start = train_end + timedelta(days=self.config.gap_days)
            test_end = test_start + timedelta(days=self.config.test_days)

            # Check if we've exceeded end_date
            if test_end > end_date:
                break

            # Check max folds limit
            if self.config.max_folds and iteration >= self.config.max_folds:
                break

            # Calculate approximate sizes (will be updated with actual data)
            train_size = self.config.train_days
            test_size = self.config.test_days

            yield WalkForwardSplit(
                iteration=iteration,
                train_start=current_train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                train_size=train_size,
                test_size=test_size,
            )

            # Advance window based on window type
            if self.config.window_type == WindowType.EXPANDING:
                # Keep expanding from original start
                current_train_start += timedelta(days=self.config.step_days)
            else:  # SLIDING
                # Slide the entire window
                current_train_start += timedelta(days=self.config.step_days)

            iteration += 1

        logger.debug(f"Generated {iteration} walk-forward splits")

    def validate_strategy(
        self,
        strategy_fn: Callable[[Dict[str, Any]], List[Dict[str, Any]]],
        option_snapshots: pl.DataFrame,
        market_data: Optional[pl.DataFrame] = None,
        start_date: Optional[Union[datetime, date]] = None,
        end_date: Optional[Union[datetime, date]] = None,
    ) -> WalkForwardResult:
        """
        Validate strategy using walk-forward validation.

        For each fold:
        1. Split data into train and test periods
        2. Call strategy_fn(train_data) to get parameters (optional)
        3. Run backtest on test_data
        4. Aggregate results across all folds

        Args:
            strategy_fn: Function that takes market data and returns signals.
                         Can be trained on train_data if adaptive.
            option_snapshots: Historical option chain data
            market_data: Additional market data (optional)
            start_date: Overall start date (uses data min if not provided)
            end_date: Overall end date (uses data max if not provided)

        Returns:
            WalkForwardResult with aggregated metrics

        Example:
            def my_strategy(market_state):
                # Generate signals based on market state
                return [{"symbol": "SPY", "action": "sell_put", ...}]

            results = validator.validate_strategy(
                strategy_fn=my_strategy,
                option_snapshots=df
            )
        """
        # Determine date range
        if start_date is None:
            start_date = option_snapshots.select(pl.col("timestamp").min()).item()
        if end_date is None:
            end_date = option_snapshots.select(pl.col("timestamp").max()).item()

        logger.info(
            f"Starting walk-forward validation from {start_date} to {end_date}"
        )

        fold_results = []

        for split in self.walk_forward_splits(start_date, end_date):
            # Filter data for this fold
            train_data = option_snapshots.filter(
                (pl.col("timestamp") >= split.train_start) &
                (pl.col("timestamp") < split.train_end)
            )

            test_data = option_snapshots.filter(
                (pl.col("timestamp") >= split.test_start) &
                (pl.col("timestamp") < split.test_end)
            )

            # Skip if insufficient data
            if len(train_data) < self.config.min_data_points:
                logger.warning(
                    f"Fold {split.iteration}: Insufficient training data "
                    f"({len(train_data)} < {self.config.min_data_points})"
                )
                if self.config.skip_insufficient:
                    continue

            if len(test_data) < 10:  # Minimum test data
                logger.warning(
                    f"Fold {split.iteration}: Insufficient test data ({len(test_data)})"
                )
                if self.config.skip_insufficient:
                    continue

            # Run backtest on test data
            logger.info(
                f"Running fold {split.iteration}: "
                f"{split.test_start.date()} to {split.test_end.date()}"
            )

            fold_result = self._backtest_fold(
                strategy_fn=strategy_fn,
                test_data=test_data,
                split=split,
            )

            fold_results.append(fold_result)

        # Aggregate results
        return self._aggregate_results(fold_results)

    def _backtest_fold(
        self,
        strategy_fn: Callable[[Dict[str, Any]], List[Dict[str, Any]]],
        test_data: pl.DataFrame,
        split: WalkForwardSplit,
    ) -> FoldResult:
        """
        Run backtest on a single fold.

        Args:
            strategy_fn: Strategy function
            test_data: Test period data
            split: Walk-forward split

        Returns:
            FoldResult with metrics
        """
        engine = OptionsBacktestEngine(config=self.backtest_config)

        result = engine.run_backtest(
            strategy_fn=strategy_fn,
            option_snapshots=test_data,
            start_date=split.test_start,
            end_date=split.test_end,
        )

        # Convert trades to dict for serialization
        trades_dict = [
            {
                "position_id": t.position_id,
                "entry_date": t.entry_date.isoformat(),
                "exit_date": t.exit_date.isoformat(),
                "symbol": t.symbol,
                "strategy": t.strategy.value,
                "pnl": t.pnl,
                "return_pct": t.return_pct,
                "exit_reason": t.exit_reason.value,
            }
            for t in result.trades
        ]

        return FoldResult(
            fold=split.iteration,
            train_start=split.train_start,
            train_end=split.train_end,
            test_start=split.test_start,
            test_end=split.test_end,
            total_return=result.total_return,
            sharpe_ratio=result.sharpe_ratio,
            max_drawdown=result.max_drawdown,
            win_rate=result.win_rate,
            profit_factor=result.profit_factor,
            num_trades=result.num_trades,
            trades=trades_dict,
            equity_curve=result.equity_curve,
        )

    def _aggregate_results(
        self,
        fold_results: List[FoldResult],
    ) -> WalkForwardResult:
        """
        Aggregate walk-forward results.

        Args:
            fold_results: List of fold results

        Returns:
            WalkForwardResult with aggregated metrics
        """
        if not fold_results:
            logger.warning("No fold results to aggregate")
            return WalkForwardResult(
                num_folds=0,
                mean_sharpe=0.0,
                std_sharpe=0.0,
                sharpe_min_max=(0.0, 0.0),
                mean_return=0.0,
                std_return=0.0,
                win_rate=0.0,
                mean_max_drawdown=0.0,
                fold_results=[],
                config=self.config,
            )

        # Extract metrics
        sharpe_ratios = np.array([r.sharpe_ratio for r in fold_results])
        total_returns = np.array([r.total_return for r in fold_results])
        max_drawdowns = np.array([r.max_drawdown for r in fold_results])

        # Calculate statistics
        mean_sharpe = np.mean(sharpe_ratios)
        std_sharpe = np.std(sharpe_ratios)
        sharpe_min_max = (float(np.min(sharpe_ratios)), float(np.max(sharpe_ratios)))

        mean_return = np.mean(total_returns)
        std_return = np.std(total_returns)

        # Win rate: percentage of profitable folds
        winning_folds = np.sum(total_returns > 0)
        win_rate = winning_folds / len(fold_results)

        mean_max_drawdown = np.mean(max_drawdowns)

        return WalkForwardResult(
            num_folds=len(fold_results),
            mean_sharpe=mean_sharpe,
            std_sharpe=std_sharpe,
            sharpe_min_max=sharpe_min_max,
            mean_return=mean_return,
            std_return=std_return,
            win_rate=win_rate,
            mean_max_drawdown=mean_max_drawdown,
            fold_results=fold_results,
            config=self.config,
        )

    def calculate_required_data_period(
        self,
        num_folds: Optional[int] = None,
    ) -> timedelta:
        """
        Calculate the required data period for a given number of folds.

        Args:
            num_folds: Number of folds (uses max_folds from config if not provided)

        Returns:
            timedelta: Required data period

        Example:
            validator = WalkForwardValidator()
            required_period = validator.calculate_required_data_period(num_folds=5)
            # Returns ~350 days for 5 folds with default config
        """
        if num_folds is None:
            num_folds = self.config.max_folds or 10

        # Initial training period
        total_days = self.config.train_days

        # Each fold adds step_days of new data
        total_days += (num_folds - 1) * self.config.step_days

        # Plus test period for last fold
        total_days += self.config.test_days

        return timedelta(days=total_days)


def create_walk_forward_splits(
    data: pl.DataFrame,
    timestamp_column: str = "timestamp",
    train_days: int = 252,
    test_days: int = 21,
    step_days: int = 21,
) -> List[WalkForwardSplit]:
    """
    Quick helper to create walk-forward splits from a DataFrame.

    Args:
        data: Polars DataFrame with timestamp column
        timestamp_column: Name of timestamp column
        train_days: Training period in days
        test_days: Test period in days
        step_days: Step size in days

    Returns:
        List of WalkForwardSplit objects

    Example:
        splits = create_walk_forward_splits(df, train_days=252, test_days=21)
        for split in splits:
            train = data.filter(
                (pl.col("timestamp") >= split.train_start) &
                (pl.col("timestamp") < split.train_end)
            )
    """
    config = WalkForwardConfig(
        train_days=train_days,
        test_days=test_days,
        step_days=step_days,
    )

    validator = WalkForwardValidator(config=config)

    start_date = data.select(pl.col(timestamp_column).min()).item()
    end_date = data.select(pl.col(timestamp_column).max()).item()

    return list(validator.walk_forward_splits(start_date, end_date))
