"""
Monte Carlo Simulation for Strategy Validation

Implements bootstrap Monte Carlo simulation for options strategies.
Generates 1000+ scenarios to estimate performance distribution and confidence intervals.

Key features:
- MonteCarloSimulator: Run 1000+ bootstrap resamples
- Confidence interval calculation (95% CI)
- Multiple methods: bootstrap, parametric, hybrid
- Reproducible results with random seed
- Performance metrics distribution (returns, drawdown, Sharpe)

Reference: .planning/phases/11-backtesting-validation/11-RESEARCH.md Pattern 2
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Literal, Union
from enum import Enum

import numpy as np
import polars as pl
from loguru import logger

from v6.backtesting.metrics import calculate_max_drawdown, calculate_sharpe_ratio


class MonteCarloMethod(str, Enum):
    """Monte Carlo simulation methods."""
    BOOTSTRAP = "bootstrap"  # Resample trades with replacement
    PARAMETRIC = "parametric"  # Assume normal distribution
    HYBRID = "hybrid"  # Resample sequences, randomize timing


@dataclass
class MonteCarloConfig:
    """Configuration for Monte Carlo simulation."""
    n_simulations: int = 1000  # Number of simulations to run
    random_seed: int = 42  # Random seed for reproducibility
    method: MonteCarloMethod = MonteCarloMethod.BOOTSTRAP
    confidence_level: float = 0.95  # Confidence interval level (0.95 = 95%)
    initial_capital: float = 100000.0  # Starting capital for each simulation
    block_size: int = 5  # Block size for hybrid method
    min_trades: int = 10  # Minimum trades required for simulation


@dataclass
class MonteCarloResult:
    """Results from Monte Carlo simulation."""
    total_returns: np.ndarray  # Distribution of total returns
    final_equities: np.ndarray  # Distribution of final equity
    max_drawdowns: np.ndarray  # Distribution of max drawdowns
    sharpe_ratios: np.ndarray  # Distribution of Sharpe ratios
    win_rates: np.ndarray  # Distribution of win rates
    profit_factors: np.ndarray  # Distribution of profit factors
    confidence_intervals: Dict[str, tuple[float, float]]  # 95% CI for each metric
    config: MonteCarloConfig

    def get_percentile(self, metric: str, percentile: float) -> float:
        """
        Get percentile value for a metric.

        Args:
            metric: Metric name (total_return, final_equity, etc.)
            percentile: Percentile (0-100)

        Returns:
            Value at percentile
        """
        if metric == "total_return":
            return float(np.percentile(self.total_returns, percentile))
        elif metric == "final_equity":
            return float(np.percentile(self.final_equities, percentile))
        elif metric == "max_drawdown":
            return float(np.percentile(self.max_drawdowns, percentile))
        elif metric == "sharpe_ratio":
            return float(np.percentile(self.sharpe_ratios, percentile))
        elif metric == "win_rate":
            return float(np.percentile(self.win_rates, percentile))
        elif metric == "profit_factor":
            return float(np.percentile(self.profit_factors, percentile))
        else:
            raise ValueError(f"Unknown metric: {metric}")

    def probability_of_profit(self) -> float:
        """Calculate probability of profitable final equity."""
        return float(np.mean(self.final_equities > self.config.initial_capital))

    def probability_of_loss(self, threshold_pct: float = 0.0) -> float:
        """
        Calculate probability of losing more than threshold.

        Args:
            threshold_pct: Loss threshold as percentage (0.05 = 5% loss)

        Returns:
            Probability of exceeding loss threshold
        """
        loss_threshold = self.config.initial_capital * (1 - threshold_pct)
        return float(np.mean(self.final_equities < loss_threshold))

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "n_simulations": self.config.n_simulations,
            "total_return_mean": float(np.mean(self.total_returns)),
            "total_return_std": float(np.std(self.total_returns)),
            "final_equity_mean": float(np.mean(self.final_equities)),
            "final_equity_std": float(np.std(self.final_equities)),
            "max_drawdown_mean": float(np.mean(self.max_drawdowns)),
            "max_drawdown_worst": float(np.max(self.max_drawdowns)),
            "sharpe_ratio_mean": float(np.mean(self.sharpe_ratios)),
            "sharpe_ratio_std": float(np.std(self.sharpe_ratios)),
            "win_rate_mean": float(np.mean(self.win_rates)),
            "win_rate_std": float(np.std(self.win_rates)),
            "probability_of_profit": self.probability_of_profit(),
            "confidence_intervals": self.confidence_intervals,
        }


class MonteCarloSimulator:
    """
    Monte Carlo simulation for options strategies.

    Approach:
    1. Bootstrapping: Resample historical trades with replacement
    2. Parametric: Assume returns distribution (e.g., normal, t-dist)
    3. Hybrid: Resample trade sequences, randomize entry timing

    For options strategies, bootstrapping is recommended because:
    - Preserves trade dependency structure
    - No assumptions about return distribution
    - Captures option-specific characteristics (theta decay, etc.)

    Usage:
        simulator = MonteCarloSimulator(n_simulations=1000, random_seed=42)

        # Run simulation on historical trades
        result = simulator.run_simulation(
            historical_trades=trades_df,
            initial_capital=100000
        )

        print(f"95% CI for returns: {result.confidence_intervals['total_return']}")
        print(f"Probability of profit: {result.probability_of_profit():.1%}")
    """

    def __init__(
        self,
        config: Optional[MonteCarloConfig] = None,
    ):
        """
        Initialize Monte Carlo simulator.

        Args:
            config: MonteCarloConfig (uses defaults if not provided)
        """
        self.config = config or MonteCarloConfig()
        self.rng = np.random.default_rng(self.config.random_seed)

        logger.info(
            f"Initialized Monte Carlo simulator: "
            f"{self.config.n_simulations} simulations, "
            f"method={self.config.method.value}, "
            f"seed={self.config.random_seed}"
        )

    def run_simulation(
        self,
        historical_trades: Union[pl.DataFrame, np.ndarray, List[float]],
        initial_capital: Optional[float] = None,
    ) -> MonteCarloResult:
        """
        Run Monte Carlo simulation on historical trades.

        Args:
            historical_trades: DataFrame with pnl column, or array of P&L values
            initial_capital: Starting capital (uses config default if not provided)

        Returns:
            MonteCarloResult with distributions and confidence intervals

        Example:
            trades_df = pl.DataFrame({
                "pnl": [100, -50, 75, -25, 50, 30, -40, 80]
            })

            result = simulator.run_simulation(trades_df)
            print(f"95% CI for returns: {result.confidence_intervals['total_return']}")
        """
        if initial_capital is None:
            initial_capital = self.config.initial_capital

        # Extract P&L values
        if isinstance(historical_trades, pl.DataFrame):
            if "pnl" not in historical_trades.columns:
                raise ValueError("DataFrame must contain 'pnl' column")
            pnls = historical_trades["pnl"].to_numpy()
        elif isinstance(historical_trades, list):
            pnls = np.array(historical_trades, dtype=np.float64)
        else:
            pnls = historical_trades

        # Validate minimum trades
        if len(pnls) < self.config.min_trades:
            logger.warning(
                f"Only {len(pnls)} trades, minimum is {self.config.min_trades}. "
                "Results may not be reliable."
            )

        logger.info(
            f"Running {self.config.n_simulations} simulations on {len(pnls)} historical trades"
        )

        # Storage for simulation results
        final_equities = np.zeros(self.config.n_simulations)
        total_returns = np.zeros(self.config.n_simulations)
        max_drawdowns = np.zeros(self.config.n_simulations)
        sharpe_ratios = np.zeros(self.config.n_simulations)
        win_rates = np.zeros(self.config.n_simulations)
        profit_factors = np.zeros(self.config.n_simulations)

        # Run simulations
        for i in range(self.config.n_simulations):
            # Resample based on method
            if self.config.method == MonteCarloMethod.BOOTSTRAP:
                sim_pnls = self._bootstrap_resample(pnls)
            elif self.config.method == MonteCarloMethod.HYBRID:
                sim_pnls = self._hybrid_resample(pnls)
            else:  # PARAMETRIC
                sim_pnls = self._parametric_sample(pnls)

            # Calculate equity curve (handle empty case)
            equity_curve = initial_capital + np.cumsum(sim_pnls) if len(sim_pnls) > 0 else np.array([initial_capital])

            # Calculate metrics
            final_equities[i] = equity_curve[-1] if len(equity_curve) > 0 else initial_capital
            total_returns[i] = (equity_curve[-1] - initial_capital) / initial_capital
            max_drawdowns[i] = self._calculate_max_drawdown(equity_curve)
            sharpe_ratios[i] = self._calculate_sharpe(sim_pnls, initial_capital)
            win_rates[i] = np.sum(sim_pnls > 0) / len(sim_pnls)
            profit_factors[i] = self._calculate_profit_factor(sim_pnls)

        # Calculate confidence intervals
        alpha = (1 - self.config.confidence_level) / 2
        ci_lower = alpha * 100
        ci_upper = (1 - alpha) * 100

        confidence_intervals = {
            "total_return": (
                float(np.percentile(total_returns, ci_lower)),
                float(np.percentile(total_returns, ci_upper)),
            ),
            "final_equity": (
                float(np.percentile(final_equities, ci_lower)),
                float(np.percentile(final_equities, ci_upper)),
            ),
            "max_drawdown": (
                float(np.percentile(max_drawdowns, ci_lower)),
                float(np.percentile(max_drawdowns, ci_upper)),
            ),
            "sharpe_ratio": (
                float(np.percentile(sharpe_ratios, ci_lower)),
                float(np.percentile(sharpe_ratios, ci_upper)),
            ),
            "win_rate": (
                float(np.percentile(win_rates, ci_lower)),
                float(np.percentile(win_rates, ci_upper)),
            ),
            "profit_factor": (
                float(np.percentile(profit_factors, ci_lower)),
                float(np.percentile(profit_factors, ci_upper)),
            ),
        }

        logger.info(
            f"Monte Carlo simulation complete. "
            f"Mean return: {np.mean(total_returns):.2%}, "
            f"95% CI: [{confidence_intervals['total_return'][0]:.2%}, "
            f"{confidence_intervals['total_return'][1]:.2%}]"
        )

        return MonteCarloResult(
            total_returns=total_returns,
            final_equities=final_equities,
            max_drawdowns=max_drawdowns,
            sharpe_ratios=sharpe_ratios,
            win_rates=win_rates,
            profit_factors=profit_factors,
            confidence_intervals=confidence_intervals,
            config=self.config,
        )

    def _bootstrap_resample(self, pnls: np.ndarray) -> np.ndarray:
        """
        Bootstrap resample: sample trades with replacement.

        Args:
            pnls: Historical P&L values

        Returns:
            Resampled P&L array
        """
        return self.rng.choice(pnls, size=len(pnls), replace=True)

    def _parametric_sample(self, pnls: np.ndarray) -> np.ndarray:
        """
        Parametric sampling: assume normal distribution.

        Args:
            pnls: Historical P&L values

        Returns:
            Sampled P&L array
        """
        mean_pnl = np.mean(pnls)
        std_pnl = np.std(pnls, ddof=1)

        # Use t-distribution for fatter tails if sample size is small
        if len(pnls) < 30:
            # Sample from normal for now (t-distribution requires df estimation)
            return self.rng.normal(mean_pnl, std_pnl, size=len(pnls))

        return self.rng.normal(mean_pnl, std_pnl, size=len(pnls))

    def _hybrid_resample(self, pnls: np.ndarray) -> np.ndarray:
        """
        Hybrid resampling: preserve sequences, randomize timing.

        Divides trades into blocks and resamples blocks to preserve
        short-term dependencies while randomizing longer-term patterns.

        Args:
            pnls: Historical P&L values

        Returns:
            Resampled P&L array
        """
        # Divide into blocks
        n_blocks = len(pnls) // self.config.block_size
        if n_blocks == 0:
            return self._bootstrap_resample(pnls)

        blocks = []
        for i in range(n_blocks):
            start = i * self.config.block_size
            end = start + self.config.block_size
            blocks.append(pnls[start:end])

        # Add remaining trades as a partial block
        if n_blocks * self.config.block_size < len(pnls):
            blocks.append(pnls[n_blocks * self.config.block_size:])

        # Resample blocks with replacement
        resampled_blocks = self.rng.choice(
            len(blocks),
            size=len(blocks),
            replace=True
        )

        # Reconstruct P&L sequence
        result = []
        for block_idx in resampled_blocks:
            result.extend(blocks[block_idx])

        # Handle size mismatch
        result = np.array(result[:len(pnls)])

        # If too short, pad with bootstrap samples
        if len(result) < len(pnls):
            padding = self.rng.choice(pnls, size=len(pnls) - len(result), replace=True)
            result = np.concatenate([result, padding])

        return result

    def _calculate_max_drawdown(self, equity_curve: np.ndarray) -> float:
        """
        Calculate maximum drawdown from equity curve.

        Args:
            equity_curve: Array of equity values

        Returns:
            Maximum drawdown as decimal (0.15 = 15%)
        """
        running_max = np.maximum.accumulate(equity_curve)
        drawdown = (equity_curve - running_max) / running_max
        return abs(drawdown.min())

    def _calculate_sharpe(
        self,
        returns: np.ndarray,
        initial_capital: float,
        risk_free_rate: float = 0.02,
    ) -> float:
        """
        Calculate annualized Sharpe ratio.

        Args:
            returns: Array of P&L values
            initial_capital: Starting capital
            risk_free_rate: Annual risk-free rate

        Returns:
            Annualized Sharpe ratio
        """
        if len(returns) == 0:
            return 0.0

        # Convert P&L to returns
        return_values = returns / initial_capital

        # Calculate daily risk-free rate
        daily_rf = risk_free_rate / 252

        # Calculate excess returns
        excess_returns = return_values - daily_rf

        # Calculate Sharpe
        mean_excess = np.mean(excess_returns)
        std_excess = np.std(excess_returns, ddof=1)

        if std_excess == 0:
            return 0.0

        return (mean_excess / std_excess) * np.sqrt(252)

    def _calculate_profit_factor(self, pnls: np.ndarray) -> float:
        """
        Calculate profit factor.

        Args:
            pnls: Array of P&L values

        Returns:
            Profit factor (gross profit / gross loss)
        """
        winning = pnls[pnls > 0]
        losing = pnls[pnls < 0]

        gross_profit = np.sum(winning) if len(winning) > 0 else 0
        gross_loss = abs(np.sum(losing)) if len(losing) > 0 else 0

        if gross_loss == 0:
            return float('inf') if gross_profit > 0 else 0.0

        return gross_profit / gross_loss


def run_monte_carlo(
    trades: Union[pl.DataFrame, np.ndarray, List[float]],
    n_simulations: int = 1000,
    initial_capital: float = 100000.0,
    random_seed: int = 42,
    confidence_level: float = 0.95,
) -> MonteCarloResult:
    """
    Quick helper to run Monte Carlo simulation.

    Args:
        trades: Historical trades (DataFrame with pnl, or array of P&L)
        n_simulations: Number of simulations
        initial_capital: Starting capital
        random_seed: Random seed
        confidence_level: Confidence level for intervals

    Returns:
        MonteCarloResult with distributions

    Example:
        result = run_monte_carlo(trades_df, n_simulations=1000)
        print(f"95% CI: {result.confidence_intervals['total_return']}")
    """
    config = MonteCarloConfig(
        n_simulations=n_simulations,
        random_seed=random_seed,
        confidence_level=confidence_level,
        initial_capital=initial_capital,
    )

    simulator = MonteCarloSimulator(config)
    return simulator.run_simulation(trades, initial_capital)


def compare_simulations(
    results: List[MonteCarloResult],
    labels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Compare multiple Monte Carlo simulation results.

    Args:
        results: List of MonteCarloResult objects
        labels: Optional labels for each result

    Returns:
        dict with comparison metrics

    Example:
        baseline = run_monte_carlo(baseline_trades)
        improved = run_monte_carlo(improved_trades)
        comparison = compare_simulations([baseline, improved], ["Baseline", "Improved"])
    """
    if labels is None:
        labels = [f"Simulation {i+1}" for i in range(len(results))]

    comparison = {
        "labels": labels,
        "mean_returns": [float(np.mean(r.total_returns)) for r in results],
        "std_returns": [float(np.std(r.total_returns)) for r in results],
        "mean_sharpe": [float(np.mean(r.sharpe_ratios)) for r in results],
        "mean_max_dd": [float(np.mean(r.max_drawdowns)) for r in results],
        "prob_profit": [r.probability_of_profit() for r in results],
        "ci_lower": [r.confidence_intervals["total_return"][0] for r in results],
        "ci_upper": [r.confidence_intervals["total_return"][1] for r in results],
    }

    # Calculate improvement of second over first if more than 1
    if len(results) == 2:
        comparison["improvement"] = {
            "return_diff": comparison["mean_returns"][1] - comparison["mean_returns"][0],
            "sharpe_diff": comparison["mean_sharpe"][1] - comparison["mean_sharpe"][0],
            "dd_diff": comparison["mean_max_dd"][1] - comparison["mean_max_dd"][0],
            "prob_profit_diff": comparison["prob_profit"][1] - comparison["prob_profit"][0],
        }

    return comparison
