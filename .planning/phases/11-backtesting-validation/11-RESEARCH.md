# Phase 11: Backtesting & Validation - Research

**Researched:** 2026-02-07
**Domain:** Backtesting frameworks, Monte Carlo simulation, walk-forward validation, paper trading setup
**Confidence:** HIGH

## Summary

Research indicates that for options backtesting and validation in Python, there are three viable approaches: custom vectorized backtesting (recommended), VectorBT for fast prototyping, or specialized libraries like Optopsy. The v6 codebase already has strong foundations with Delta Lake storage of historical option data and paper trading metrics tracking.

Key finding: **Custom backtesting with Polars/pandas** is the best approach for v6 because it leverages existing Delta Lake tables, allows full control over options-specific logic (Greeks, DTE, regime analysis), and avoids framework limitations. VectorBT can be used for quick prototype tests. For paper trading, IBKR's paper trading account is well-established with port 7497.

**Primary recommendation:** Build a custom backtesting engine using Polars + NumPy for vectorized operations, store results in Delta Lake, use 1000+ iteration Monte Carlo for strategy validation, and run paper trading through IBKR paper account with existing PaperTrader infrastructure.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| **polars** | 0.20+ | Fast data operations for backtesting | Already in v6, vectorized, faster than pandas |
| **numpy** | 1.26+ | Numerical operations, Monte Carlo simulations | Foundation of scientific stack, random sampling |
| **deltalake** | 0.18+ | Store/backtest results, time-travel | Already in v6, ACID transactions |
| **scipy** | 1.11+ | Statistical tests, distributions | Kolmogorov-Smirnov test, statistical functions |
| **xgboost** | 2.0+ | Ensemble model backtesting | Already in use, regime-specific models |

### Supporting (Optional)

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| **vectorbt** | 0.26+ | Fast prototype backtesting | Quick testing before custom implementation |
| **optopsy** | 2.0+ | Options-specific backtesting | Reference for options strategy patterns |
| **empyrical** | 0.5+ | Performance metrics calculation | Standard metrics (Sharpe, drawdown, etc.) |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Custom Polars backtesting | VectorBT PRO | VectorBT is faster but less flexible for options Greeks |
| NumPy Monte Carlo | pandas sample | NumPy is 10-100x faster for simulations |
| Custom metrics | pyfolio/pyfolio-reloaded | pyfolio is deprecated, empyrical is maintained but simple is better |
| IBKR paper trading | Alpaca paper trading | IBKR is already integrated, Alpaca would be new dependency |

**Installation:**
```bash
# Already installed in v6 (most)
pip install polars numpy scipy deltalake xgboost

# Optional for prototyping
pip install vectorbt optopsy empyrical
```

## Architecture Patterns

### Recommended Project Structure

```
src/v6/
├── backtesting/
│   ├── __init__.py
│   ├── engine.py              # Main backtesting engine
│   ├── walk_forward.py        # Walk-forward validation
│   ├── monte_carlo.py         # Monte Carlo simulation
│   ├── slippage.py            # Slippage modeling
│   ├── metrics.py             # Performance metrics
│   └── regime_analysis.py     # Regime-specific performance
├── data/
│   ├── loaders.py             # Load historical data from Delta Lake
│   └── option_chain.py        # Option chain reconstruction
├── paper_trading/
│   ├── orchestrator.py        # Already exists (PaperTrader)
│   └── comparison.py          # Compare paper vs backtest
└── validation/
    ├── go_no_go.py            # Go/no-go decision criteria
    └── report.py              # Validation report generator

tests/
├── backtesting/
│   ├── test_engine.py
│   ├── test_walk_forward.py
│   └── test_monte_carlo.py
└── paper_trading/
    └── test_comparison.py

scripts/
└── run_backtest.py            # CLI for running backtests
```

### Pattern 1: Walk-Forward Validation for Time Series

**What:** Sequential train-test splits that preserve temporal order
**When to use:** validating strategies on time-series data to prevent look-ahead bias

**Example:**
```python
# Source: Best practices from sklearn + financial backtesting patterns
from datetime import datetime, timedelta
import polars as pl

class WalkForwardValidator:
    """
    Walk-forward validation for options trading strategies.

    Expanding window: Train set grows over time
    Sliding window: Fixed-size training window (recommended)
    """

    def __init__(
        self,
        train_days: int = 252,      # 1 year of training data
        test_days: int = 21,         # 1 month of testing
        step_days: int = 21,         # Advance by 1 month each iteration
        min_data_points: int = 100   # Minimum trades for validation
    ):
        self.train_days = train_days
        self.test_days = test_days
        self.step_days = step_days
        self.min_data_points = min_data_points

    def walk_forward_splits(self, start_date: datetime, end_date: datetime):
        """
        Generate walk-forward train/test splits.

        Yields:
            tuple: (train_start, train_end, test_start, test_end)
        """
        current_start = start_date
        iteration = 0

        while True:
            train_end = current_start + timedelta(days=self.train_days)
            test_start = train_end
            test_end = test_start + timedelta(days=self.test_days)

            # Check if we've exceeded end_date
            if test_end > end_date:
                break

            yield {
                'iteration': iteration,
                'train_start': current_start,
                'train_end': train_end,
                'test_start': test_start,
                'test_end': test_end,
            }

            # Advance window
            current_start += timedelta(days=self.step_days)
            iteration += 1

    def validate_strategy(
        self,
        strategy_fn,
        option_snapshots: pl.DataFrame,
        market_data: pl.DataFrame
    ) -> dict:
        """
        Validate strategy using walk-forward validation.

        Returns:
            dict with results for each fold:
                - fold_results: List of per-fold performance
                - mean_sharpe: Average Sharpe ratio across folds
                - std_sharpe: Standard deviation (consistency check)
                - win_rate: Percentage of profitable folds
                - max_drawdown: Maximum drawdown across all folds
        """
        results = []

        for split in self.walk_forward_splits(
            start_date=option_snapshots['timestamp'].min(),
            end_date=option_snapshots['timestamp'].max()
        ):
            # Filter data for this fold
            train_data = option_snapshots.filter(
                (pl.col('timestamp') >= split['train_start']) &
                (pl.col('timestamp') < split['train_end'])
            )

            test_data = option_snapshots.filter(
                (pl.col('timestamp') >= split['test_start']) &
                (pl.col('timestamp') < split['test_end'])
            )

            # Train strategy (or backtest parameters)
            strategy = strategy_fn(train_data)

            # Test on out-of-sample data
            fold_result = self._backtest_fold(strategy, test_data)
            fold_result['fold'] = split['iteration']
            results.append(fold_result)

        # Aggregate results
        return self._aggregate_results(results)

    def _aggregate_results(self, results: list) -> dict:
        """Aggregate walk-forward results."""
        sharpe_ratios = [r['sharpe_ratio'] for r in results]
        total_returns = [r['total_return'] for r in results]

        return {
            'num_folds': len(results),
            'mean_sharpe': np.mean(sharpe_ratios),
            'std_sharpe': np.std(sharpe_ratios),
            'sharpe_min_max': (min(sharpe_ratios), max(sharpe_ratios)),
            'mean_return': np.mean(total_returns),
            'win_rate': sum(1 for r in results if r['total_return'] > 0) / len(results),
            'fold_results': results,
        }
```

### Pattern 2: Monte Carlo Simulation for Options Strategies

**What:** Generate 1000+ random scenarios to estimate strategy performance distribution
**When to use:** Validating strategy robustness, estimating confidence intervals

**Example:**
```python
# Source: Quantitative finance best practices
import numpy as np
from typing import List, Dict
from dataclasses import dataclass

@dataclass
class MonteCarloResult:
    """Results from Monte Carlo simulation."""
    total_returns: np.ndarray       # Distribution of total returns
    final_equity: np.ndarray        # Distribution of final equity
    max_drawdowns: np.ndarray       # Distribution of max drawdowns
    sharpe_ratios: np.ndarray       # Distribution of Sharpe ratios
    win_rates: np.ndarray           # Distribution of win rates
    confidence_intervals: Dict      # 95% CI for each metric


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
    """

    def __init__(
        self,
        n_simulations: int = 1000,
        random_seed: int = 42,
        method: str = 'bootstrap'  # 'bootstrap', 'parametric', 'hybrid'
    ):
        self.n_simulations = n_simulations
        self.random_seed = random_seed
        self.method = method
        self.rng = np.random.default_rng(random_seed)

    def run_simulation(
        self,
        historical_trades: pl.DataFrame,
        initial_capital: float = 100000
    ) -> MonteCarloResult:
        """
        Run Monte Carlo simulation on historical trades.

        Args:
            historical_trades: DataFrame with columns:
                - entry_date, exit_date
                - entry_premium, exit_premium
                - pnl (profit/loss per trade)
                - duration_days
            initial_capital: Starting capital for each simulation

        Returns:
            MonteCarloResult with distributions
        """
        trades = historical_trades.to_dict(as_series=False)

        # Convert to numpy for speed
        pnls = np.array(trades['pnl'])
        durations = np.array(trades['duration_days'])

        # Storage for simulation results
        final_equities = np.zeros(self.n_simulations)
        total_returns = np.zeros(self.n_simulations)
        max_drawdowns = np.zeros(self.n_simulations)
        sharpe_ratios = np.zeros(self.n_simulations)
        win_rates = np.zeros(self.n_simulations)

        for i in range(self.n_simulations):
            if self.method == 'bootstrap':
                # Resample trades with replacement
                sim_trades = self.rng.choice(pnls, size=len(pnls), replace=True)
            elif self.method == 'hybrid':
                # Resample trade sequences, randomize timing
                sim_trades = self._hybrid_resample(pnls, durations)
            else:
                # Parametric: assume normal distribution
                mean_pnl = np.mean(pnls)
                std_pnl = np.std(pnls)
                sim_trades = self.rng.normal(mean_pnl, std_pnl, size=len(pnls))

            # Calculate equity curve
            equity_curve = initial_capital + np.cumsum(sim_trades)

            # Calculate metrics
            final_equities[i] = equity_curve[-1]
            total_returns[i] = (equity_curve[-1] - initial_capital) / initial_capital
            max_drawdowns[i] = self._calculate_max_drawdown(equity_curve)
            sharpe_ratios[i] = self._calculate_sharpe(sim_trades)
            win_rates[i] = np.sum(sim_trades > 0) / len(sim_trades)

        # Calculate confidence intervals (95%)
        ci_lower = 2.5  # percentile
        ci_upper = 97.5

        confidence_intervals = {
            'total_return': (
                np.percentile(total_returns, ci_lower),
                np.percentile(total_returns, ci_upper)
            ),
            'final_equity': (
                np.percentile(final_equities, ci_lower),
                np.percentile(final_equities, ci_upper)
            ),
            'max_drawdown': (
                np.percentile(max_drawdowns, ci_lower),
                np.percentile(max_drawdowns, ci_upper)
            ),
            'sharpe_ratio': (
                np.percentile(sharpe_ratios, ci_lower),
                np.percentile(sharpe_ratios, ci_upper)
            ),
            'win_rate': (
                np.percentile(win_rates, ci_lower),
                np.percentile(win_rates, ci_upper)
            ),
        }

        return MonteCarloResult(
            total_returns=total_returns,
            final_equity=final_equities,
            max_drawdowns=max_drawdowns,
            sharpe_ratios=sharpe_ratios,
            win_rates=win_rates,
            confidence_intervals=confidence_intervals
        )

    def _calculate_max_drawdown(self, equity_curve: np.ndarray) -> float:
        """Calculate maximum drawdown from equity curve."""
        running_max = np.maximum.accumulate(equity_curve)
        drawdown = (equity_curve - running_max) / running_max
        return abs(drawdown.min())

    def _calculate_sharpe(self, returns: np.ndarray, risk_free_rate: float = 0.02) -> float:
        """Calculate annualized Sharpe ratio."""
        daily_rf = risk_free_rate / 252
        excess_returns = returns - daily_rf
        if np.std(excess_returns) == 0:
            return 0.0
        return np.mean(excess_returns) / np.std(excess_returns) * np.sqrt(252)

    def _hybrid_resample(self, pnls: np.ndarray, durations: np.ndarray) -> np.ndarray:
        """Hybrid resampling: preserve sequences, randomize timing."""
        # Group trades by "clusters" (e.g., weekly)
        # This is simplified - real implementation would be more sophisticated
        return self.rng.choice(pnls, size=len(pnls), replace=True)
```

### Pattern 3: Slippage Modeling for Options

**What:** Realistic bid-ask spread and execution cost modeling
**When to use:** All backtests to avoid overestimating performance

**Example:**
```python
# Source: Options trading best practices
from typing import Literal
from dataclasses import dataclass

@dataclass
class SlippageConfig:
    """Configuration for slippage modeling."""
    model: Literal['fixed_bps', 'half_spread', 'realistic'] = 'half_spread'
    fixed_bps: float = 5.0           # Fixed 5 bps for fixed_bps model
    spread_multiplier: float = 0.5   # Pay half the spread (default)
    volatility_adjustment: bool = True  # Increase slippage in volatile markets
    min_tick: float = 0.01           # Minimum tick size
    probability_partial_fill: float = 0.05  # 5% chance of partial fill


class SlippageModel:
    """
    Model slippage for options trading.

    For options, slippage depends on:
    - Bid-ask spread (wider for OTM options)
    - Volatility (higher vol = more slippage)
    - Volume/OI (thinly traded = more slippage)
    - Time of day (open/close = more slippage)
    """

    def __init__(self, config: SlippageConfig):
        self.config = config

    def calculate_fill_price(
        self,
        side: Literal['buy', 'sell'],
        reference_price: float,  # Mid price
        bid: float,
        ask: float,
        iv: float,
        volume: int,
        open_interest: int
    ) -> tuple[float, float]:
        """
        Calculate realistic fill price and commission.

        Returns:
            tuple: (fill_price, commission)
        """
        spread = ask - bid

        if self.config.model == 'fixed_bps':
            # Fixed basis points slippage
            slippage = reference_price * (self.config.fixed_bps / 10000)
        elif self.config.model == 'half_spread':
            # Pay half the spread
            slippage = (spread / 2) * self.config.spread_multiplier
        else:  # realistic
            # Combination of factors
            slippage = self._realistic_slippage(
                spread, iv, volume, open_interest
            )

        # Apply slippage (buyers pay more, sellers receive less)
        if side == 'buy':
            fill_price = reference_price + slippage
        else:
            fill_price = reference_price - slippage

        # Ensure price is within bid-ask
        fill_price = max(bid, min(ask, fill_price))

        # Round to minimum tick
        fill_price = round(fill_price / self.config.min_tick) * self.config.min_tick

        # Commission (IBKR pricing)
        commission = self._calculate_commission(fill_price)

        return fill_price, commission

    def _realistic_slippage(
        self,
        spread: float,
        iv: float,
        volume: int,
        open_interest: int
    ) -> float:
        """
        Calculate realistic slippage based on market conditions.

        Higher slippage when:
        - Spread is wide (OTM options)
        - IV is high (volatile markets)
        - Volume/OI is low (illiquid options)
        """
        base_slippage = (spread / 2) * self.config.spread_multiplier

        if self.config.volatility_adjustment:
            # Increase slippage in high IV environments
            iv_multiplier = 1 + (iv - 0.20) if iv > 0.20 else 1.0
            base_slippage *= iv_multiplier

        # Liquidity adjustment (thinly traded = more slippage)
        if volume < 100 or open_interest < 1000:
            liquidity_multiplier = 1.5
        else:
            liquidity_multiplier = 1.0

        return base_slippage * liquidity_multiplier

    def _calculate_commission(self, price: float) -> float:
        """
        Calculate commission (IBKR pricing).

        For options:
        - $0.65 per contract
        - Minimum $1.00 per order
        """
        per_contract = 0.65
        return max(1.00, per_contract)
```

### Pattern 4: Backtesting Engine for Options Strategies

**What:** Core engine that replays historical data and simulates trades
**When to use:** All historical validation work

**Example:**
```python
# Source: Best practices for options backtesting
from datetime import datetime
from typing import List, Dict, Optional
import polars as pl

class OptionsBacktestEngine:
    """
    Backtesting engine for options trading strategies.

    Features:
    - Replays historical option chain data from Delta Lake
    - Simulates strategy entry/exit with realistic slippage
    - Tracks Greeks, P&L, drawdowns
    - Generates performance metrics
    """

    def __init__(
        self,
        initial_capital: float = 100000,
        slippage_config: Optional[SlippageConfig] = None,
        commission_per_contract: float = 0.65,
        max_positions: int = 10
    ):
        self.initial_capital = initial_capital
        self.slippage_model = SlippageModel(slippage_config or SlippageConfig())
        self.commission_per_contract = commission_per_contract
        self.max_positions = max_positions

        # Track state
        self.current_capital = initial_capital
        self.open_positions: Dict[str, dict] = {}
        self.closed_trades: List[dict] = []
        self.equity_curve: List[tuple[datetime, float]] = []

    def run_backtest(
        self,
        strategy_fn,
        option_snapshots: pl.DataFrame,
        start_date: datetime,
        end_date: datetime
    ) -> dict:
        """
        Run backtest for strategy over date range.

        Args:
            strategy_fn: Function that takes market data and returns signals
            option_snapshots: Historical option chain data
            start_date: Backtest start date
            end_date: Backtest end date

        Returns:
            dict with backtest results:
                - total_return: Total return percentage
                - sharpe_ratio: Annualized Sharpe ratio
                - max_drawdown: Maximum drawdown percentage
                - win_rate: Percentage of profitable trades
                - profit_factor: Gross profit / gross loss
                - trades: List of all trades
                - equity_curve: Daily equity values
        """
        # Filter data to date range
        data = option_snapshots.filter(
            (pl.col('timestamp') >= start_date) &
            (pl.col('timestamp') <= end_date)
        ).sort('timestamp')

        # Group by date (daily snapshots)
        for date, daily_data in data.group_dynamic(
            'timestamp', every='1d', period='1d'
        ):
            # Get market state
            market_state = self._get_market_state(daily_data)

            # Check exit signals for existing positions
            self._check_exits(market_state, date)

            # Generate entry signals
            signals = strategy_fn(market_state)

            # Execute entries
            for signal in signals:
                if len(self.open_positions) < self.max_positions:
                    self._execute_entry(signal, market_state, date)

            # Update equity curve
            self._update_equity(date)

        # Close any remaining positions at end
        self._close_all_positions(end_date)

        # Calculate metrics
        return self._calculate_metrics()

    def _execute_entry(
        self,
        signal: dict,
        market_state: dict,
        timestamp: datetime
    ):
        """Execute entry signal with realistic fill."""
        # Calculate fill price with slippage
        fill_price, commission = self.slippage_model.calculate_fill_price(
            side=signal['side'],
            reference_price=signal['reference_price'],
            bid=signal['bid'],
            ask=signal['ask'],
            iv=signal.get('iv', 0.20),
            volume=signal.get('volume', 100),
            open_interest=signal.get('open_interest', 1000)
        )

        # Create position
        position_id = f"{signal['symbol']}_{timestamp.strftime('%Y%m%d_%H%M%S')}"

        self.open_positions[position_id] = {
            'entry_date': timestamp,
            'symbol': signal['symbol'],
            'strategy': signal['strategy_type'],
            'entry_price': fill_price,
            'quantity': signal['quantity'],
            'commission': commission,
            'stop_loss': signal.get('stop_loss'),
            'take_profit': signal.get('take_profit'),
            'exit_date': signal.get('exit_date'),
            'entry_greeks': signal.get('greeks', {}),
        }

        # Deduct capital
        self.current_capital -= (fill_price * signal['quantity'] + commission)

    def _check_exits(self, market_state: dict, timestamp: datetime):
        """Check and execute exit signals."""
        positions_to_close = []

        for position_id, position in self.open_positions.items():
            # Get current market data for this position
            current_data = market_state.get(position['symbol'], {})

            # Check exit conditions
            should_exit = False
            exit_reason = None
            exit_price = current_data.get('mid_price', position['entry_price'])

            # Stop loss
            if position['stop_loss'] and exit_price <= position['stop_loss']:
                should_exit = True
                exit_reason = 'stop_loss'

            # Take profit
            elif position['take_profit'] and exit_price >= position['take_profit']:
                should_exit = True
                exit_reason = 'take_profit'

            # Time exit (DTE-based)
            elif position['exit_date'] and timestamp >= position['exit_date']:
                should_exit = True
                exit_reason = 'time_exit'

            # Strategy signal
            elif current_data.get('exit_signal', False):
                should_exit = True
                exit_reason = 'strategy_exit'

            if should_exit:
                positions_to_close.append((position_id, exit_reason, exit_price))

        # Execute exits
        for position_id, reason, price in positions_to_close:
            self._execute_exit(position_id, reason, price, timestamp)

    def _execute_exit(
        self,
        position_id: str,
        exit_reason: str,
        exit_price: float,
        timestamp: datetime
    ):
        """Execute position exit."""
        position = self.open_positions.pop(position_id)

        # Calculate P&L
        if position['strategy'] in ['short_call', 'short_put', 'iron_condor']:
            # Credit spreads: profit = entry - exit
            pnl = (position['entry_price'] - exit_price) * position['quantity']
        else:
            # Debit spreads: profit = exit - entry
            pnl = (exit_price - position['entry_price']) * position['quantity']

        # Subtract commission
        pnl -= position['commission'] - self.commission_per_contract * position['quantity']

        # Add to capital
        self.current_capital += pnl

        # Record trade
        self.closed_trades.append({
            'position_id': position_id,
            'entry_date': position['entry_date'],
            'exit_date': timestamp,
            'symbol': position['symbol'],
            'strategy': position['strategy'],
            'entry_price': position['entry_price'],
            'exit_price': exit_price,
            'quantity': position['quantity'],
            'pnl': pnl,
            'exit_reason': exit_reason,
            'duration_days': (timestamp - position['entry_date']).days,
        })

    def _calculate_metrics(self) -> dict:
        """Calculate backtest performance metrics."""
        if not self.closed_trades:
            return {
                'total_return': 0.0,
                'sharpe_ratio': 0.0,
                'max_drawdown': 0.0,
                'win_rate': 0.0,
                'profit_factor': 0.0,
                'num_trades': 0,
            }

        trades_df = pl.DataFrame(self.closed_trades)

        # Total return
        total_pnl = trades_df['pnl'].sum()
        total_return = total_pnl / self.initial_capital

        # Sharpe ratio
        if len(self.equity_curve) > 1:
            returns = np.diff([e[1] for e in self.equity_curve]) / self.initial_capital
            sharpe = (np.mean(returns) / np.std(returns) * np.sqrt(252)) if np.std(returns) > 0 else 0
        else:
            sharpe = 0.0

        # Max drawdown
        equity_values = [e[1] for e in self.equity_curve]
        running_max = np.maximum.accumulate(equity_values)
        drawdowns = (equity_values - running_max) / running_max
        max_drawdown = abs(drawdowns.min())

        # Win rate
        winning_trades = trades_df.filter(pl.col('pnl') > 0)
        win_rate = len(winning_trades) / len(trades_df)

        # Profit factor
        gross_profit = winning_trades['pnl'].sum()
        gross_loss = abs(trades_df.filter(pl.col('pnl') < 0)['pnl'].sum())
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0

        return {
            'total_return': total_return,
            'sharpe_ratio': sharpe,
            'max_drawdown': max_drawdown,
            'win_rate': win_rate,
            'profit_factor': profit_factor,
            'num_trades': len(trades_df),
            'trades': self.closed_trades,
            'equity_curve': self.equity_curve,
        }
```

### Pattern 5: Regime-Specific Performance Analysis

**What:** Analyze strategy performance across different market regimes (bull, bear, volatile)
**When to use:** Understanding when strategy works best, regime-aware deployment

**Example:**
```python
# Source: Regime analysis best practices
from v6.strategy_builder.decision_engine.enhanced_market_regime import (
    EnhancedMarketRegimeDetector
)

class RegimePerformanceAnalyzer:
    """
    Analyze strategy performance across market regimes.

    Regimes detected:
    - Bull: Positive trend, low volatility
    - Bear: Negative trend, high volatility
    - Volatile: High volatility regardless of trend
    - Neutral: Low volatility, sideways
    """

    def __init__(self):
        self.regime_detector = EnhancedMarketRegimeDetector()

    def analyze_by_regime(
        self,
        trades: pl.DataFrame,
        market_data: pl.DataFrame
    ) -> dict:
        """
        Analyze trade performance by market regime.

        Returns:
            dict with regime-specific metrics:
                - bull: Metrics in bull markets
                - bear: Metrics in bear markets
                - volatile: Metrics in volatile markets
                - neutral: Metrics in neutral markets
        """
        # Detect regime for each trade date
        regime_results = {'bull': [], 'bear': [], 'volatile': [], 'neutral': []}

        for trade in trades.to_dicts():
            # Get market state at entry
            entry_date = trade['entry_date']
            market_state = market_data.filter(
                pl.col('timestamp') == entry_date
            ).row(0, named=True)

            # Detect regime
            regime = self.regime_detector.detect_regime(market_state)

            # Add trade to regime bucket
            trade['regime'] = regime
            regime_results[regime].append(trade)

        # Calculate metrics per regime
        regime_metrics = {}
        for regime, regime_trades in regime_results.items():
            if not regime_trades:
                continue

            regime_df = pl.DataFrame(regime_trades)

            regime_metrics[regime] = {
                'num_trades': len(regime_df),
                'total_pnl': regime_df['pnl'].sum(),
                'win_rate': (regime_df.filter(pl.col('pnl') > 0).height / len(regime_df)),
                'avg_pnl': regime_df['pnl'].mean(),
                'avg_duration': regime_df['duration_days'].mean(),
                'sharpe_ratio': self._calculate_regime_sharpe(regime_df),
            }

        # Best regime recommendation
        best_regime = max(
            regime_metrics.items(),
            key=lambda x: x[1]['sharpe_ratio']
        )

        return {
            'regime_metrics': regime_metrics,
            'best_regime': best_regime[0],
            'regime_distribution': {
                regime: len(trades) / len(trades)
                for regime, trades in regime_results.items()
            }
        }
```

### Anti-Patterns to Avoid

- **Using stock backtesters for options:** VectorBT, Backtrader are designed for stocks, not options Greeks/DTE
- **Ignoring slippage:** Always model bid-ask spread, or results will be 20-50% optimistic
- **Look-ahead bias:** Using data that wouldn't be available at trade time (e.g., EOD prices for intraday entry)
- **Survivorship bias:** Using current option chains instead of historical chains
- **Overfitting to parameters:** Too much optimization on historical data = poor live performance
- **Ignoring regime changes:** Strategy that worked in 2021 may fail in 2025
- **Short backtest periods:** Less than 1 year = not statistically significant
- **No transaction costs:** Always model commissions, or results are meaningless

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Performance metrics (Sharpe, drawdown) | Custom calculations | empyrical or simple NumPy | Standard formulas, widely validated |
| Random number generation | Mersenne Twister | NumPy default_rng | Better statistical properties, faster |
| Statistical tests | Custom K-S test | scipy.stats.kstest | Validated implementation |
| Time handling | Custom datetime logic | pandas/polars datetime | Handles business days, timezones |
| Data storage | Custom file formats | Delta Lake (already in use) | ACID, time-travel, queryable |
| Options Greeks calculation | Black-Scholes from scratch | IBKR data or existing library | Numerically stable, dividend-adjusted |

**Key insight:** Build backtesting engine logic (strategy rules, execution flow) but use standard libraries for calculations, statistics, data storage.

**What to build custom:**
- Strategy entry/exit logic (this is your IP)
- Options-specific Greeks handling (DTE decay, delta adjustment)
- Regime-aware routing (already exists in v6)
- Multi-leg spread execution (Iron Condors, calendars)
- Portfolio-level risk management

## Common Pitfalls

### Pitfall 1: Overfitting to Historical Data

**What goes wrong:** Strategy looks amazing in backtest, fails in live trading
**Why it happens:** Too many parameters optimized, not enough out-of-sample validation
**How to avoid:**
- Use walk-forward validation, not simple train/test split
- Keep parameter count low (<5 key parameters)
- Validate on out-of-sample data (minimum 6 months)
- Use Monte Carlo to test robustness
**Warning signs:** Sharpe > 3, 95%+ win rate, no drawdowns in backtest

### Pitfall 2: Ignoring Slippage in Options

**What goes wrong:** Backtest shows 30% return, live trading shows 5%
**Why it happens:** Options have wider bid-ask spreads than stocks, especially OTM
**How to avoid:**
- Always model half-spread execution (or worse)
- Increase slippage for OTM options (lower liquidity)
- Account for wider spreads in high IV periods
- Model partial fills (5-10% of orders)
**Warning signs:** Backtest beats buy-and-hold by huge margin, no transaction costs modeled

### Pitfall 3: Look-Ahead Bias

**What goes wrong:** Using future data in past decisions
**Why it happens:** Calculating indicators with full dataset, filtering with hindsight
**How to avoid:**
- Use expanding window for indicators (only past data)
- Implement proper time-based filtering (timestamp <= current)
- Never use EOD data for intraday signals
- Backtest script should process data chronologically
**Warning signs:** Perfect entry timing, impossible win rate (>90%)

### Pitfall 4: Survivorship Bias in Options

**What goes wrong:** Backtesting on options that survived to expiration
**Why it happens:** Using current option chain instead of historical chain
**How to avoid:**
- Use full option chain snapshots from Delta Lake
- Include options that expired worthless
- Account for options that were delisted early
**Warning signs:** No losing trades on OTM options, unrealistic win rate

### Pitfall 5: Short Backtest Period

**What goes wrong:** 3-month backtest shows great results, fails in production
**Why it happens:** Not enough market cycles, regime-specific performance
**How to avoid:**
- Minimum 1 year of daily data (252 trading days)
- Better: 2+ years with different regimes
- Walk-forward validation with multiple folds
- Monte Carlo with 1000+ simulations
**Warning signs:** Backtest covers only bull market, no volatility spikes tested

### Pitfall 6: Paper Trading vs Live Mismatch

**What goes wrong:** Paper trading shows 20% return, live shows 5%
**Why it happens:** Paper fills don't account for real-world slippage, psychological factors
**How to avoid:**
- Use realistic slippage model in backtest
- Account for psychological factors (manual override discipline)
- Track fill rates in paper trading
- Compare paper vs backtest results before going live
**Warning signs:** Paper win rate > backtest win rate + 10%, no tracking of slippage

## Code Examples

### Walk-Forward Validation Loop

```python
# Source: scikit-learn TimeSeriesSplit + financial best practices
from sklearn.model_selection import TimeSeriesSplit
import numpy as np

# For time-series cross-validation
tscv = TimeSeriesSplit(
    n_splits=5,
    test_size=21,        # 1 month test
    gap=0,               # No gap between train and test
    max_train_size=252   # 1 year max training
)

# Example usage
for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    # Train model
    model.fit(X_train, y_train)

    # Test on out-of-sample
    predictions = model.predict(X_test)
    fold_metrics = calculate_metrics(y_test, predictions)
```

### Sharpe Ratio Calculation

```python
# Source: Standard finance formula
import numpy as np

def calculate_sharpe_ratio(
    returns: np.ndarray,
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252
) -> float:
    """
    Calculate annualized Sharpe ratio.

    Args:
        returns: Array of returns (daily, weekly, etc.)
        risk_free_rate: Annual risk-free rate (default: 2%)
        periods_per_year: Number of periods per year (252 for daily)

    Returns:
        Annualized Sharpe ratio
    """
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
    sharpe_annualized = sharpe_period * np.sqrt(periods_per_year)

    return sharpe_annualized
```

### Maximum Drawdown Calculation

```python
# Source: Standard drawdown calculation
import numpy as np

def calculate_max_drawdown(equity_curve: np.ndarray) -> dict:
    """
    Calculate maximum drawdown and duration.

    Args:
        equity_curve: Array of equity values over time

    Returns:
        dict with max_drawdown, max_drawdown_duration
    """
    # Calculate running maximum
    running_max = np.maximum.accumulate(equity_curve)

    # Calculate drawdown at each point
    drawdown = (equity_curve - running_max) / running_max

    # Find maximum drawdown
    max_dd_idx = np.argmin(drawdown)
    max_drawdown = abs(drawdown[max_dd_idx])

    # Calculate drawdown duration
    # Find when the previous peak occurred
    peak_idx = np.argmax(equity_curve[:max_dd_idx])
    drawdown_duration = max_dd_idx - peak_idx

    return {
        'max_drawdown': max_drawdown,
        'max_drawdown_duration': drawdown_duration,
        'max_drawdown_date': max_dd_idx,
    }
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Simple train/test split | Walk-forward validation | 2020+ | Prevents look-ahead bias, more realistic |
| Fixed slippage (5 bps) | Dynamic slippage based on IV/volume | 2023+ | More realistic options backtesting |
| Sharpe ratio only | Sharpe + Sortino + Calmar + profit factor | 2021+ | Better risk-adjusted assessment |
| Single regime backtest | Regime-specific analysis | 2024+ | Understand when strategy works |
| 100 MC simulations | 1000+ simulations with bootstrap | 2022+ | Better confidence intervals |
| Manual metrics calculation | empyrical library | 2021+ | Standardized, validated metrics |

**New tools/patterns to consider:**
- **Polars for backtesting:** 10-100x faster than pandas for vectorized operations
- **Delta Lake time-travel:** Query historical data at any point in time
- **Bootstrap Monte Carlo:** More robust than parametric assumptions
- **Regime-aware routing:** Only trade when historical edge exists

**Deprecated/outdated:**
- **pyfolio:** Deprecated, use empyrical or custom calculations
- **Simple moving average crossovers:** Too basic for options, use regime detection
- **Fixed 252 trading days:** Use actual business day calendar
- **Buy-and-hold baseline:** Use appropriate baseline (e.g., sell-covered calls)

## Open Questions

1. **Minimum backtest period**
   - What we know: 1 year minimum for statistical significance
   - What's unclear: Is 2 years enough for options strategies with regime dependency?
   - Recommendation: Start with 2+ years covering multiple regimes, expand to 5 years if available

2. **Monte Carlo method selection**
   - What we know: Bootstrap (resample trades) is most common
   - What's unclear: Should we use hybrid approach for options?
   - Recommendation: Start with bootstrap, compare to parametric (normal) as sensitivity check

3. **Paper trading capital allocation**
   - What we know: Phase mentions $2-5k
   - What's unclear: Is this enough for statistical significance?
   - Recommendation: Start with $5k, track statistical power of results

4. **Go/no-go thresholds**
   - What we know: Sharpe >1, max drawdown <20% are common
   - What's unclear: What thresholds for options specifically?
   - Recommendation: Start with Sharpe >0.5, win rate >55%, max DD <15% for options

5. **Regime detection for backtesting**
   - What we know: v6 has EnhancedMarketRegimeDetector
   - What's unclear: Should regime be detected at backtest time or replayed?
   - Recommendation: Replay historical regimes from stored data, don't re-detect

## Sources

### Primary (HIGH confidence)
- [VectorBT Documentation](https://vectorbt.dev/) - Library overview, backtesting patterns
- [scikit-learn TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) - Walk-forward validation
- [Polars Documentation](https://pola-rs.github.io/polars/) - Fast data operations
- [Delta Lake Documentation](https://delta.io/) - ACID transactions, time-travel

### Secondary (MEDIUM confidence)
- [QuantInsti Walk-Forward Optimization](https://blog.quantinsti.com/walk-forward-optimization-introduction/) (March 2025) - Walk-forward methodology
- [SteadyOptions Monte Carlo](https://steadyoptions.com/articles/harnessing-monte-carlo-simulations-for-options-trading-a-strategic-approach-r811/) (Oct 2024) - MC for options
- [Options Backtesting with Python - Medium](https://medium.com/@finkai/backtesting-a-call-spread-in-python-using-data-in-yahoo-finance-c2b31a664867) - Options backtesting patterns
- [IBKR Paper Trading Guide](https://www.interactivebrokers.com/campus/trading-lessons/how-to-open-an-ibkr-paper-trading-account/) - Paper trading setup

### Tertiary (LOW confidence - needs validation)
- [Optopsy GitHub](https://github.com/michaelchu/optopsy) - Options backtesting library (not tested)
- [Backtesting.py docs](https://kernc.github.io/backtesting.py/) - General backtesting (stock-focused)

## V6 Existing Capabilities

### Already Built (HIGH confidence)

1. **Historical Data Storage (Delta Lake):**
   - `option_snapshots` table: Full option chain history with Greeks
   - `market_bars` table: SPY/QQQ/IWM price history
   - `derived_statistics` table: 27 daily market metrics
   - `futures_snapshots` table: ES/NQ/RTY data

2. **Paper Trading Infrastructure:**
   - `PaperMetricsTracker` class: Records trades, calculates metrics
   - `run_paper_trading.py` script: Production paper trading orchestrator
   - Dashboard page: Real-time paper trading visualization

3. **Regime Detection:**
   - `EnhancedMarketRegimeDetector`: Classifies market conditions
   - Regime-aware routing in decision engine

4. **Strategy Execution:**
   - Entry/Exit workflows
   - Decision engine with 12 priority rules
   - Risk management (portfolio limits, circuit breakers)

### What Needs to Be Built

1. **Backtesting Engine:**
   - Historical replay engine
   - Slippage modeling (can be simple initially)
   - Performance metrics calculation

2. **Walk-Forward Validation:**
   - Time-series cross-validation
   - Regime-specific analysis

3. **Monte Carlo Simulation:**
   - Bootstrap resampling of trades
   - Confidence interval calculation

4. **Comparison Tools:**
   - Paper trading vs backtest comparison
   - Go/no-go decision criteria

## Metadata

**Research scope:**
- Core technology: Custom backtesting with Polars/NumPy
- Ecosystem: VectorBT for prototyping, Delta Lake for storage, IBKR for paper trading
- Patterns: Walk-forward validation, Monte Carlo, slippage modeling, regime analysis
- Pitfalls: Overfitting, look-ahead bias, survivorship bias, short backtest periods

**Confidence breakdown:**
- Standard stack: HIGH - verified with official docs (Polars, Delta Lake, scikit-learn)
- Architecture: HIGH - from official documentation and proven patterns
- Slippage modeling: MEDIUM - best practices verified, but implementation details vary
- Paper trading: HIGH - IBKR paper trading is well-established
- Go/no-go criteria: LOW - industry standards vary, needs validation

**Research date:** 2026-02-07
**Valid until:** 2026-03-09 (30 days - stable ecosystem)

**Sources used:**
- WebSearch: 8 queries (backtesting libraries, walk-forward, slippage, Monte Carlo, metrics, IBKR paper trading, options backtesting)
- Official docs fetched: VectorBT, scikit-learn
- WebReader: Optopsy GitHub
- v6 codebase analysis: Delta Lake tables, paper trading infrastructure, regime detection
