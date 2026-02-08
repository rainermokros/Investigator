"""
Performance Metrics Calculation for Backtesting

Provides standard financial performance metrics using NumPy for efficient calculation.
All metrics follow industry-standard formulas from quantitative finance.

Key features:
- calculate_sharpe_ratio: Risk-adjusted return using standard deviation
- calculate_sortino_ratio: Downside deviation only (penalizes only bad volatility)
- calculate_max_drawdown: Maximum peak-to-trough decline with duration
- calculate_profit_factor: Gross profit / gross loss
- calculate_calmar_ratio: Return / max_drawdown
- calculate_win_rate: Percentage of profitable trades

All functions use NumPy vectorized operations for performance.

Reference: Standard quantitative finance formulas (Sharpe, 1966; Sortino, 1991)
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Union

import numpy as np
import polars as pl


@dataclass
class DrawdownResult:
    """Result from maximum drawdown calculation."""
    max_drawdown: float  # Maximum drawdown as decimal (0.15 = 15%)
    max_drawdown_abs: float  # Maximum drawdown in currency units
    max_drawdown_date: Optional[datetime]  # Date of maximum drawdown
    max_drawdown_duration: int  # Duration in days/periods
    recovery_duration: Optional[int]  # Days to recover from max DD


@dataclass
class TradeMetrics:
    """Metrics calculated from trade results."""
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_profit: float
    avg_loss: float
    profit_factor: float
    avg_trade_pnl: float
    largest_win: float
    largest_loss: float


def calculate_sharpe_ratio(
    returns: Union[np.ndarray, list, pl.Series],
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252,
    annualize: bool = True,
) -> float:
    """
    Calculate Sharpe ratio (risk-adjusted return).

    The Sharpe ratio measures excess return per unit of risk (standard deviation).
    Higher is better. >1 is good, >2 is excellent, >3 is outstanding.

    Formula:
        Sharpe = (mean(returns) - risk_free) / std(returns) * sqrt(periods_per_year)

    Args:
        returns: Array of returns (daily returns for 252 periods/year)
        risk_free_rate: Annual risk-free rate (default: 2%)
        periods_per_year: Number of periods per year (252 for daily, 12 for monthly)
        annualize: Whether to annualize the ratio

    Returns:
        Annualized Sharpe ratio

    Example:
        returns = [0.01, 0.02, -0.01, 0.015, 0.005]
        sharpe = calculate_sharpe_ratio(returns)
        # Returns ~1.5 for daily returns
    """
    # Convert to numpy array
    if isinstance(returns, pl.Series):
        returns = returns.to_numpy()
    returns = np.asarray(returns, dtype=np.float64)

    if len(returns) == 0:
        return 0.0

    # Convert annual risk-free rate to period rate
    period_rf = risk_free_rate / periods_per_year

    # Calculate excess returns
    excess_returns = returns - period_rf

    # Calculate Sharpe
    mean_excess = np.mean(excess_returns)
    std_excess = np.std(excess_returns, ddof=1)

    if std_excess == 0:
        return 0.0

    sharpe_period = mean_excess / std_excess

    if annualize:
        return sharpe_period * np.sqrt(periods_per_year)
    return sharpe_period


def calculate_sortino_ratio(
    returns: Union[np.ndarray, list, pl.Series],
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252,
    target_return: float = 0.0,
    annualize: bool = True,
) -> float:
    """
    Calculate Sortino ratio (downside deviation only).

    The Sortino ratio is similar to Sharpe but only penalizes downside volatility.
    Better for strategies with asymmetric returns (like options selling).

    Formula:
        Sortino = (mean(returns) - risk_free) / downside_deviation * sqrt(periods)

    Args:
        returns: Array of returns
        risk_free_rate: Annual risk-free rate (default: 2%)
        periods_per_year: Number of periods per year (252 for daily)
        target_return: Minimum acceptable return (default: 0)
        annualize: Whether to annualize the ratio

    Returns:
        Annualized Sortino ratio

    Example:
        returns = [0.01, 0.02, -0.01, 0.015, 0.005]
        sortino = calculate_sortino_ratio(returns)
        # Returns higher than Sharpe for strategies with few large losses
    """
    # Convert to numpy array
    if isinstance(returns, pl.Series):
        returns = returns.to_numpy()
    returns = np.asarray(returns, dtype=np.float64)

    if len(returns) == 0:
        return 0.0

    # Convert annual risk-free rate to period rate
    period_rf = risk_free_rate / periods_per_year

    # Calculate excess returns over target
    excess_returns = returns - period_rf - target_return

    # Calculate downside deviation (only negative returns)
    downside_returns = excess_returns[excess_returns < 0]
    if len(downside_returns) == 0:
        # No downside volatility
        return float('inf') if np.mean(excess_returns) > 0 else 0.0

    downside_deviation = np.sqrt(np.mean(downside_returns ** 2))

    if downside_deviation == 0:
        return 0.0

    sortino_period = np.mean(excess_returns) / downside_deviation

    if annualize:
        return sortino_period * np.sqrt(periods_per_year)
    return sortino_period


def calculate_max_drawdown(
    equity_curve: Union[np.ndarray, list, pl.Series],
) -> DrawdownResult:
    """
    Calculate maximum drawdown from equity curve.

    Drawdown is the peak-to-trough decline. Maximum drawdown is the largest
    decline from a historical peak.

    Formula:
        drawdown[i] = (equity[i] - max_equity_to_date[i]) / max_equity_to_date[i]
        max_drawdown = min(drawdown)

    Args:
        equity_curve: Array of equity values over time

    Returns:
        DrawdownResult with max_drawdown, duration, and recovery time

    Example:
        equity = [100000, 102000, 101000, 98000, 103000]
        result = calculate_max_drawdown(equity)
        # Max DD ~3.9% from 102000 to 98000
    """
    # Convert to numpy array
    if isinstance(equity_curve, pl.Series):
        equity_curve = equity_curve.to_numpy()
    equity_curve = np.asarray(equity_curve, dtype=np.float64)

    if len(equity_curve) == 0:
        return DrawdownResult(
            max_drawdown=0.0,
            max_drawdown_abs=0.0,
            max_drawdown_date=None,
            max_drawdown_duration=0,
            recovery_duration=None,
        )

    # Calculate running maximum (peak to date)
    running_max = np.maximum.accumulate(equity_curve)

    # Calculate drawdown at each point
    drawdown = (equity_curve - running_max) / running_max

    # Find maximum drawdown (most negative)
    max_dd_idx = np.argmin(drawdown)
    max_dd = abs(drawdown[max_dd_idx])

    # Find the peak before max drawdown
    peak_idx = np.argmax(equity_curve[:max_dd_idx + 1])

    # Calculate duration from peak to trough
    drawdown_duration = max_dd_idx - peak_idx

    # Calculate recovery duration (time to get back to peak)
    recovery_duration = None
    if max_dd_idx < len(equity_curve) - 1:
        # Find first point after max DD where we recover to previous peak
        for i in range(max_dd_idx, len(equity_curve)):
            if equity_curve[i] >= running_max[max_dd_idx]:
                recovery_duration = i - max_dd_idx
                break

    return DrawdownResult(
        max_drawdown=max_dd,
        max_drawdown_abs=abs(equity_curve[max_dd_idx] - running_max[max_dd_idx]),
        max_drawdown_date=None,  # Caller can add if dates provided
        max_drawdown_duration=drawdown_duration,
        recovery_duration=recovery_duration,
    )


def calculate_profit_factor(
    trades: Union[np.ndarray, list, pl.Series, pl.DataFrame],
    pnl_column: str = "pnl",
) -> float:
    """
    Calculate profit factor (gross profit / gross loss).

    Profit factor measures the ratio of winning trades to losing trades.
    >1 is profitable, >2 is excellent, >3 is outstanding.

    Formula:
        profit_factor = sum(winning_trades) / abs(sum(losing_trades))

    Args:
        trades: Array of trade P&L values or DataFrame with pnl_column
        pnl_column: Column name if trades is a DataFrame

    Returns:
        Profit factor (0 if no losses, infinity if all wins)

    Example:
        trades = [100, -50, 75, -25, 50]
        pf = calculate_profit_factor(trades)
        # Returns 2.25 (225 / 100)
    """
    # Extract P&L values
    if isinstance(trades, pl.DataFrame):
        pnl = trades[pnl_column].to_numpy()
    elif isinstance(trades, pl.Series):
        pnl = trades.to_numpy()
    else:
        pnl = np.asarray(trades, dtype=np.float64)

    if len(pnl) == 0:
        return 0.0

    # Separate winning and losing trades
    winning_trades = pnl[pnl > 0]
    losing_trades = pnl[pnl < 0]

    gross_profit = np.sum(winning_trades) if len(winning_trades) > 0 else 0
    gross_loss = abs(np.sum(losing_trades)) if len(losing_trades) > 0 else 0

    if gross_loss == 0:
        return float('inf') if gross_profit > 0 else 0.0

    return gross_profit / gross_loss


def calculate_calmar_ratio(
    total_return: float,
    max_drawdown: float,
    annualize: bool = True,
    years: float = 1.0,
) -> float:
    """
    Calculate Calmar ratio (return / max_drawdown).

    The Calmar ratio measures return relative to maximum drawdown risk.
    Higher is better. >3 is excellent.

    Formula:
        Calmar = annualized_return / abs(max_drawdown)

    Args:
        total_return: Total return as decimal (0.15 = 15%)
        max_drawdown: Maximum drawdown as decimal (0.10 = 10%)
        annualize: Whether to annualize the return
        years: Number of years in the backtest (for annualization)

    Returns:
        Calmar ratio

    Example:
        calmar = calculate_calmar_ratio(0.20, 0.08)
        # Returns 2.5 (20% return / 8% max DD)
    """
    if max_drawdown == 0:
        return float('inf') if total_return > 0 else 0.0

    if annualize and years > 0:
        annualized_return = (1 + total_return) ** (1 / years) - 1
    else:
        annualized_return = total_return

    return annualized_return / abs(max_drawdown)


def calculate_win_rate(
    trades: Union[np.ndarray, list, pl.Series, pl.DataFrame],
    pnl_column: str = "pnl",
) -> float:
    """
    Calculate win rate (percentage of profitable trades).

    Formula:
        win_rate = count(winning_trades) / count(all_trades)

    Args:
        trades: Array of trade P&L values or DataFrame with pnl_column
        pnl_column: Column name if trades is a DataFrame

    Returns:
        Win rate as decimal (0.60 = 60%)

    Example:
        trades = [100, -50, 75, -25, 50]
        win_rate = calculate_win_rate(trades)
        # Returns 0.60 (60%)
    """
    # Extract P&L values
    if isinstance(trades, pl.DataFrame):
        pnl = trades[pnl_column].to_numpy()
    elif isinstance(trades, pl.Series):
        pnl = trades.to_numpy()
    else:
        pnl = np.asarray(trades, dtype=np.float64)

    if len(pnl) == 0:
        return 0.0

    winning_trades = np.sum(pnl > 0)
    return winning_trades / len(pnl)


def calculate_trade_metrics(
    trades: Union[np.ndarray, list, pl.Series, pl.DataFrame],
    pnl_column: str = "pnl",
) -> TradeMetrics:
    """
    Calculate comprehensive trade statistics.

    Args:
        trades: Array of trade P&L values or DataFrame with pnl_column
        pnl_column: Column name if trades is a DataFrame

    Returns:
        TradeMetrics with comprehensive statistics

    Example:
        trades = [100, -50, 75, -25, 50]
        metrics = calculate_trade_metrics(trades)
        # Returns TradeMetrics with total_trades=5, win_rate=0.60, etc.
    """
    # Extract P&L values
    if isinstance(trades, pl.DataFrame):
        pnl = trades[pnl_column].to_numpy()
    elif isinstance(trades, pl.Series):
        pnl = trades.to_numpy()
    else:
        pnl = np.asarray(trades, dtype=np.float64)

    if len(pnl) == 0:
        return TradeMetrics(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_profit=0.0,
            avg_loss=0.0,
            profit_factor=0.0,
            avg_trade_pnl=0.0,
            largest_win=0.0,
            largest_loss=0.0,
        )

    winning_trades = pnl[pnl > 0]
    losing_trades = pnl[pnl < 0]

    total_trades = len(pnl)
    winning_count = len(winning_trades)
    losing_count = len(losing_trades)

    win_rate = winning_count / total_trades if total_trades > 0 else 0.0
    avg_profit = np.mean(winning_trades) if winning_count > 0 else 0.0
    avg_loss = np.mean(losing_trades) if losing_count > 0 else 0.0
    avg_trade = np.mean(pnl)

    gross_profit = np.sum(winning_trades) if winning_count > 0 else 0.0
    gross_loss = abs(np.sum(losing_trades)) if losing_count > 0 else 0.0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf') if gross_profit > 0 else 0.0

    return TradeMetrics(
        total_trades=total_trades,
        winning_trades=winning_count,
        losing_trades=losing_count,
        win_rate=win_rate,
        avg_profit=avg_profit,
        avg_loss=avg_loss,
        profit_factor=profit_factor,
        avg_trade_pnl=avg_trade,
        largest_win=np.max(pnl) if total_trades > 0 else 0.0,
        largest_loss=np.min(pnl) if total_trades > 0 else 0.0,
    )


def calculate_all_metrics(
    equity_curve: Union[np.ndarray, list, pl.Series],
    trades: Optional[Union[np.ndarray, list, pl.Series, pl.DataFrame]] = None,
    initial_capital: float = 100000.0,
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252,
) -> dict:
    """
    Calculate all performance metrics in one call.

    Args:
        equity_curve: Array of equity values over time
        trades: Optional array of trade P&L values
        initial_capital: Starting capital
        risk_free_rate: Annual risk-free rate
        periods_per_year: Number of periods per year

    Returns:
        dict with all metrics

    Example:
        equity = [100000, 102000, 101000, 103000]
        trades = [100, -50, 75]
        metrics = calculate_all_metrics(equity, trades)
        # Returns dict with sharpe, sortino, max_dd, win_rate, etc.
    """
    # Convert equity curve
    if isinstance(equity_curve, pl.Series):
        equity_curve = equity_curve.to_numpy()
    equity_curve = np.asarray(equity_curve, dtype=np.float64)

    # Calculate returns
    if len(equity_curve) > 1:
        returns = np.diff(equity_curve) / equity_curve[:-1]
    else:
        returns = np.array([])

    # Calculate return metrics
    final_equity = equity_curve[-1] if len(equity_curve) > 0 else initial_capital
    total_return = (final_equity - initial_capital) / initial_capital

    # Calculate drawdown
    dd_result = calculate_max_drawdown(equity_curve)

    # Calculate ratios
    sharpe = calculate_sharpe_ratio(returns, risk_free_rate, periods_per_year)
    sortino = calculate_sortino_ratio(returns, risk_free_rate, periods_per_year)
    calmar = calculate_calmar_ratio(total_return, dd_result.max_drawdown)

    # Calculate trade metrics if provided
    trade_metrics = None
    win_rate = 0.0
    profit_factor = 0.0

    if trades is not None:
        trade_metrics = calculate_trade_metrics(trades)
        win_rate = trade_metrics.win_rate
        profit_factor = trade_metrics.profit_factor

    return {
        "total_return": total_return,
        "final_equity": final_equity,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "calmar_ratio": calmar,
        "max_drawdown": dd_result.max_drawdown,
        "max_drawdown_abs": dd_result.max_drawdown_abs,
        "max_drawdown_duration": dd_result.max_drawdown_duration,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "trade_metrics": trade_metrics,
    }
