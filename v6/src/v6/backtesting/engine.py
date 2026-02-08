"""
Options Backtesting Engine

Core backtesting engine for options trading strategies.
Replays historical option chain data and simulates strategy execution
with realistic slippage and commission.

Key features:
- Historical replay from Delta Lake option snapshots
- Realistic slippage and commission modeling
- Multiple exit conditions (stop loss, take profit, time, strategy signal)
- Performance metrics calculation (Sharpe, drawdown, win rate, etc.)
- Position tracking and equity curve generation
- Multi-leg spread support (iron condors, vertical spreads)

Reference: .planning/phases/11-backtesting-validation/11-RESEARCH.md Pattern 4
"""

from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from typing import Optional, Callable, Dict, List, Any, Union
from enum import Enum

import numpy as np
import polars as pl
from loguru import logger

from v6.backtesting.slippage import SlippageModel, SlippageConfig
from v6.backtesting.metrics import calculate_all_metrics


class ExitReason(str, Enum):
    """Reasons for position exit."""
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    TIME_EXIT = "time_exit"
    STRATEGY_EXIT = "strategy_exit"
    EXPIRATION = "expiration"
    MANUAL = "manual"


class StrategyType(str, Enum):
    """Strategy types for P&L calculation."""
    IRON_CONDOR = "iron_condor"  # Credit spread
    CREDIT_SPREAD = "credit_spread"  # Credit spread
    DEBIT_SPREAD = "debit_spread"  # Debit spread
    NAKED_PUT = "naked_put"  # Credit strategy
    NAKED_CALL = "naked_call"  # Credit strategy
    VERTICAL_CALL = "vertical_call"  # Debit spread
    VERTICAL_PUT = "vertical_put"  # Debit spread
    WHEEL = "wheel"  # Share selling strategy


@dataclass
class BacktestConfig:
    """Configuration for backtesting engine."""
    initial_capital: float = 100000.0
    slippage_config: Optional[SlippageConfig] = None
    commission_per_contract: float = 0.65
    min_commission: float = 1.0
    max_positions: int = 10
    max_position_size: float = 0.1  # Max 10% of capital per position
    allow_reuse_capital: bool = False  # Reuse capital after position closes
    track_greeks: bool = True
    calculate_regime: bool = False


@dataclass
class Position:
    """Open position in backtest."""
    position_id: str
    entry_date: datetime
    symbol: str
    strategy: StrategyType
    entry_price: float
    quantity: int
    commission: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    exit_date: Optional[datetime] = None
    entry_greeks: Dict[str, float] = field(default_factory=dict)
    current_greeks: Dict[str, float] = field(default_factory=dict)
    legs: List[Dict[str, Any]] = field(default_factory=list)  # For multi-leg
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ClosedTrade:
    """Closed trade from backtest."""
    position_id: str
    entry_date: datetime
    exit_date: datetime
    symbol: str
    strategy: StrategyType
    entry_price: float
    exit_price: float
    quantity: int
    pnl: float
    return_pct: float
    commission: float
    exit_reason: ExitReason
    duration_days: int
    entry_greeks: Dict[str, float] = field(default_factory=dict)
    exit_greeks: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BacktestResult:
    """Results from backtesting run."""
    total_return: float
    final_equity: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    max_drawdown_abs: float
    win_rate: float
    profit_factor: float
    num_trades: int
    num_winning_trades: int
    num_losing_trades: int
    avg_profit: float
    avg_loss: float
    avg_trade_pnl: float
    largest_win: float
    largest_loss: float
    trades: List[ClosedTrade]
    equity_curve: List[tuple[datetime, float]]
    config: BacktestConfig
    start_date: datetime
    end_date: datetime
    monte_carlo_results: Optional[Dict[str, Any]] = None
    walk_forward_results: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "total_return": self.total_return,
            "final_equity": self.final_equity,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "max_drawdown": self.max_drawdown,
            "max_drawdown_abs": self.max_drawdown_abs,
            "win_rate": self.win_rate,
            "profit_factor": self.profit_factor,
            "num_trades": self.num_trades,
            "num_winning_trades": self.num_winning_trades,
            "num_losing_trades": self.num_losing_trades,
            "avg_profit": self.avg_profit,
            "avg_loss": self.avg_loss,
            "avg_trade_pnl": self.avg_trade_pnl,
            "largest_win": self.largest_win,
            "largest_loss": self.largest_loss,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
        }

    def to_dataframe(self) -> pl.DataFrame:
        """Convert trades to Polars DataFrame."""
        if not self.trades:
            return pl.DataFrame(schema={
                "position_id": pl.String,
                "entry_date": pl.Datetime,
                "exit_date": pl.Datetime,
                "symbol": pl.String,
                "strategy": pl.String,
                "entry_price": pl.Float64,
                "exit_price": pl.Float64,
                "quantity": pl.Int32,
                "pnl": pl.Float64,
                "return_pct": pl.Float64,
                "commission": pl.Float64,
                "exit_reason": pl.String,
                "duration_days": pl.Int32,
            })

        data = []
        for trade in self.trades:
            data.append({
                "position_id": trade.position_id,
                "entry_date": trade.entry_date,
                "exit_date": trade.exit_date,
                "symbol": trade.symbol,
                "strategy": trade.strategy.value,
                "entry_price": trade.entry_price,
                "exit_price": trade.exit_price,
                "quantity": trade.quantity,
                "pnl": trade.pnl,
                "return_pct": trade.return_pct,
                "commission": trade.commission,
                "exit_reason": trade.exit_reason.value,
                "duration_days": trade.duration_days,
            })

        return pl.DataFrame(data)


class OptionsBacktestEngine:
    """
    Backtesting engine for options trading strategies.

    Features:
    - Replays historical option chain data chronologically
    - Simulates strategy entry/exit with realistic slippage
    - Tracks Greeks, P&L, drawdowns
    - Generates performance metrics
    - Supports multi-leg spreads

    Usage:
        engine = OptionsBacktestEngine(initial_capital=100000)

        def strategy_fn(market_state):
            # Generate entry signals
            return [{"symbol": "SPY", "side": "sell", ...}]

        results = engine.run_backtest(
            strategy_fn=strategy_fn,
            option_snapshots=df,
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31)
        )
    """

    def __init__(
        self,
        config: Optional[BacktestConfig] = None,
        slippage_config: Optional[SlippageConfig] = None,
    ):
        """
        Initialize backtesting engine.

        Args:
            config: BacktestConfig (uses defaults if not provided)
            slippage_config: SlippageConfig (uses defaults if not provided)
        """
        self.config = config or BacktestConfig()
        self.slippage_model = SlippageModel(
            slippage_config or self.config.slippage_config
        )

        # State tracking
        self.initial_capital = self.config.initial_capital
        self.current_capital = self.initial_capital
        self.open_positions: Dict[str, Position] = {}
        self.closed_trades: List[ClosedTrade] = []
        self.equity_curve: List[tuple[datetime, float]] = []
        self._position_counter = 0

        # Statistics
        self.total_commission_paid = 0.0
        self.total_slippage_paid = 0.0

        logger.info(
            f"Initialized backtest engine with "
            f"${self.initial_capital:,.0f} initial capital"
        )

    def run_backtest(
        self,
        strategy_fn: Callable[[Dict[str, Any]], List[Dict[str, Any]]],
        option_snapshots: pl.DataFrame,
        start_date: Union[datetime, date],
        end_date: Union[datetime, date],
    ) -> BacktestResult:
        """
        Run backtest for strategy over date range.

        Args:
            strategy_fn: Function that takes market state and returns signals
            option_snapshots: Historical option chain data with columns:
                - timestamp: Snapshot time
                - symbol: Underlying symbol
                - strike: Strike price
                - expiry: Expiration date
                - right: Put or Call
                - bid, ask: Best bid/ask
                - iv: Implied volatility
                - delta, gamma, theta, vega: Greeks
            start_date: Backtest start date
            end_date: Backtest end date

        Returns:
            BacktestResult with performance metrics and trade list

        Example:
            def strategy_fn(market_state):
                # Generate signals based on market state
                return [{"symbol": "SPY", "action": "sell_put", ...}]

            results = engine.run_backtest(strategy_fn, df, start, end)
        """
        logger.info(
            f"Starting backtest from {start_date} to {end_date} "
            f"with {len(option_snapshots)} data points"
        )

        # Convert dates to datetime
        if isinstance(start_date, date):
            start_date = datetime.combine(start_date, datetime.min.time())
        if isinstance(end_date, date):
            end_date = datetime.combine(end_date, datetime.max.time())

        # Filter data to date range
        data = option_snapshots.filter(
            (pl.col("timestamp") >= start_date) &
            (pl.col("timestamp") <= end_date)
        ).sort("timestamp")

        if len(data) == 0:
            logger.warning("No data in specified date range")
            return self._create_empty_result(start_date, end_date)

        # Process chronologically by day
        unique_dates = data.select(pl.col("timestamp").dt.truncate("1d").alias("date")).unique()
        logger.info(f"Processing {len(unique_dates)} unique dates")

        for date_row in unique_dates.iter_rows(named=True):
            snapshot_date = date_row["date"]

            # Get data for this date
            daily_data = data.filter(
                pl.col("timestamp").dt.truncate("1d") == snapshot_date
            )

            # Build market state
            market_state = self._get_market_state(daily_data, snapshot_date)

            # Check exit signals for existing positions
            self._check_exits(market_state, snapshot_date)

            # Generate entry signals
            try:
                signals = strategy_fn(market_state)
            except Exception as e:
                logger.warning(f"Strategy function error: {e}")
                signals = []

            # Execute entries
            for signal in signals:
                if len(self.open_positions) < self.config.max_positions:
                    self._execute_entry(signal, market_state, snapshot_date)
                else:
                    logger.debug(f"Max positions reached, skipping entry signal")

            # Update equity curve
            self._update_equity(snapshot_date)

        # Close any remaining positions at end
        self._close_all_positions(end_date)

        # Calculate metrics
        return self._calculate_metrics(start_date, end_date)

    def _get_market_state(
        self,
        daily_data: pl.DataFrame,
        snapshot_date: datetime,
    ) -> Dict[str, Any]:
        """
        Build market state dict from daily snapshot data.

        Args:
            daily_data: Option chain data for this date
            snapshot_date: Current snapshot date

        Returns:
            dict with market state for strategy function
        """
        # Get unique symbols
        symbols = daily_data.select("symbol").unique().to_series().to_list()

        market_state = {
            "date": snapshot_date,
            "symbols": {},
            "underlying_prices": {},
        }

        for symbol in symbols:
            symbol_data = daily_data.filter(pl.col("symbol") == symbol)

            # Get underlying price (use ATM strike as proxy)
            if len(symbol_data) > 0:
                # Get near-ATM option to estimate underlying
                atm = symbol_data.filter(
                    pl.col("delta").is_between(-0.5, 0.5)
                ).sort(pl.col("delta").abs())

                if len(atm) > 0:
                    # Estimate underlying from strike and delta
                    underlying_price = atm.row(0, named=True)["strike"]
                    market_state["underlying_prices"][symbol] = underlying_price

                # Get ATM options
                calls = symbol_data.filter(pl.col("right") == "C")
                puts = symbol_data.filter(pl.col("right") == "P")

                # Calculate IV rank
                iv_data = symbol_data.filter(
                    pl.col("iv").is_not_null() & (pl.col("iv") > 0)
                )
                if len(iv_data) > 0:
                    iv_mean = iv_data.select(pl.col("iv").mean()).item()
                    iv_rank = iv_data.select(pl.col("iv").quantile(0.5)).item()
                else:
                    iv_mean = 0.20
                    iv_rank = 50.0

                market_state["symbols"][symbol] = {
                    "calls": calls,
                    "puts": puts,
                    "iv_mean": iv_mean,
                    "iv_rank": iv_rank,
                    "option_data": symbol_data,
                }

        return market_state

    def _execute_entry(
        self,
        signal: Dict[str, Any],
        market_state: Dict[str, Any],
        timestamp: datetime,
    ) -> Optional[str]:
        """
        Execute entry signal with realistic fill.

        Args:
            signal: Signal dict with keys:
                - symbol: Underlying symbol
                - strategy: Strategy type
                - side: "buy" or "sell"
                - quantity: Number of contracts
                - strike: Strike price (optional, for specific strike)
                - expiry: Expiration (optional)
                - reference_price: Mid price
                - bid: Best bid
                - ask: Best ask
                - stop_loss: Stop loss level (optional)
                - take_profit: Take profit level (optional)
                - exit_date: Time-based exit (optional)
            market_state: Current market state
            timestamp: Entry timestamp

        Returns:
            position_id if executed, None otherwise
        """
        # Validate signal
        required_keys = ["symbol", "strategy", "side", "quantity", "reference_price"]
        if not all(key in signal for key in required_keys):
            logger.warning(f"Invalid signal, missing required keys: {signal}")
            return None

        # Extract signal data
        symbol = signal["symbol"]
        strategy = StrategyType(signal.get("strategy", "credit_spread"))
        side = signal["side"]
        quantity = int(signal["quantity"])
        reference_price = float(signal["reference_price"])
        bid = float(signal.get("bid", reference_price - 0.01))
        ask = float(signal.get("ask", reference_price + 0.01))

        # Get IV from market state or signal
        iv = signal.get("iv", 0.20)
        if symbol in market_state.get("symbols", {}):
            iv = market_state["symbols"][symbol].get("iv_mean", iv)

        # Get volume/OI
        volume = signal.get("volume", 100)
        open_interest = signal.get("open_interest", 1000)

        # Calculate fill price with slippage
        fill_price, commission = self.slippage_model.calculate_fill_price(
            side=side,
            reference_price=reference_price,
            bid=bid,
            ask=ask,
            iv=iv,
            volume=volume,
            open_interest=open_interest,
            quantity=quantity,
        )

        # Check position size limit
        position_cost = fill_price * quantity * 100  # Options are $100 per point
        max_cost = self.current_capital * self.config.max_position_size

        if position_cost > max_cost:
            logger.warning(
                f"Position size ${position_cost:,.0f} exceeds limit "
                f"${max_cost:,.0f}, reducing quantity"
            )
            quantity = int(max_cost / (fill_price * 100))
            if quantity == 0:
                return None

        # Create position
        self._position_counter += 1
        position_id = f"{symbol}_{strategy.value}_{timestamp.strftime('%Y%m%d_%H%M%S')}_{self._position_counter}"

        position = Position(
            position_id=position_id,
            entry_date=timestamp,
            symbol=symbol,
            strategy=strategy,
            entry_price=fill_price,
            quantity=quantity,
            commission=commission,
            stop_loss=signal.get("stop_loss"),
            take_profit=signal.get("take_profit"),
            exit_date=signal.get("exit_date"),
            entry_greeks=signal.get("greeks", {}),
            metadata=signal.get("metadata", {}),
        )

        # Deduct capital
        if side == "buy" or strategy in [StrategyType.DEBIT_SPREAD, StrategyType.VERTICAL_CALL, StrategyType.VERTICAL_PUT]:
            # Debit strategies: pay to enter
            self.current_capital -= (position_cost + commission)
        else:
            # Credit strategies: receive premium (margin held separately)
            self.current_capital -= commission

        self.open_positions[position_id] = position
        self.total_commission_paid += commission

        logger.debug(
            f"Entered {position_id}: {strategy.value} {quantity}x {symbol} "
            f"@ ${fill_price:.2f}"
        )

        return position_id

    def _check_exits(
        self,
        market_state: Dict[str, Any],
        timestamp: datetime,
    ) -> None:
        """
        Check and execute exit signals for all open positions.

        Checks:
        - Stop loss
        - Take profit
        - Time-based exit
        - Strategy exit signal
        - Expiration

        Args:
            market_state: Current market state
            timestamp: Current timestamp
        """
        positions_to_close = []

        for position_id, position in self.open_positions.items():
            # Get current market data for this position
            current_price = self._get_current_price(position, market_state)

            # Check exit conditions
            should_exit = False
            exit_reason = None
            exit_price = current_price

            # Stop loss
            if position.stop_loss and current_price <= position.stop_loss:
                should_exit = True
                exit_reason = ExitReason.STOP_LOSS
                exit_price = position.stop_loss

            # Take profit
            elif position.take_profit and current_price >= position.take_profit:
                should_exit = True
                exit_reason = ExitReason.TAKE_PROFIT
                exit_price = position.take_profit

            # Time exit
            elif position.exit_date and timestamp >= position.exit_date:
                should_exit = True
                exit_reason = ExitReason.TIME_EXIT

            # Check for strategy exit signal from market state
            elif "exit_signals" in market_state:
                if position.symbol in market_state["exit_signals"]:
                    should_exit = True
                    exit_reason = ExitReason.STRATEGY_EXIT

            if should_exit:
                positions_to_close.append((position_id, exit_reason, exit_price))

        # Execute exits
        for position_id, reason, price in positions_to_close:
            self._execute_exit(position_id, reason, price, timestamp, market_state)

    def _get_current_price(
        self,
        position: Position,
        market_state: Dict[str, Any],
    ) -> float:
        """
        Get current market price for position.

        Args:
            position: Open position
            market_state: Current market state

        Returns:
            Current mid price for position
        """
        # For now, use entry price as placeholder
        # In production, would look up current option price from market_state
        return position.entry_price

    def _execute_exit(
        self,
        position_id: str,
        exit_reason: ExitReason,
        exit_price: float,
        timestamp: datetime,
        market_state: Dict[str, Any],
    ) -> None:
        """
        Execute position exit.

        Args:
            position_id: Position identifier
            exit_reason: Reason for exit
            exit_price: Exit price
            timestamp: Exit timestamp
            market_state: Current market state
        """
        if position_id not in self.open_positions:
            logger.warning(f"Position {position_id} not found")
            return

        position = self.open_positions.pop(position_id)

        # Calculate P&L based on strategy type
        if position.strategy in [
            StrategyType.IRON_CONDOR,
            StrategyType.CREDIT_SPREAD,
            StrategyType.NAKED_PUT,
            StrategyType.NAKED_CALL,
        ]:
            # Credit spreads: profit = entry - exit
            pnl = (position.entry_price - exit_price) * position.quantity * 100
        else:
            # Debit spreads: profit = exit - entry
            pnl = (exit_price - position.entry_price) * position.quantity * 100

        # Subtract exit commission
        exit_commission = max(
            self.config.min_commission,
            self.config.commission_per_contract * position.quantity
        )
        pnl -= exit_commission

        # Add to capital (credit strategies keep premium, debit get it back)
        if position.strategy in [
            StrategyType.IRON_CONDOR,
            StrategyType.CREDIT_SPREAD,
            StrategyType.NAKED_PUT,
            StrategyType.NAKED_CALL,
        ]:
            # Credit: return premium + P&L
            self.current_capital += (position.entry_price * position.quantity * 100) + pnl
        else:
            # Debit: get sale proceeds + P&L
            self.current_capital += exit_price * position.quantity * 100

        total_commission = position.commission + exit_commission
        return_pct = pnl / (position.entry_price * position.quantity * 100)

        # Record trade
        trade = ClosedTrade(
            position_id=position_id,
            entry_date=position.entry_date,
            exit_date=timestamp,
            symbol=position.symbol,
            strategy=position.strategy,
            entry_price=position.entry_price,
            exit_price=exit_price,
            quantity=position.quantity,
            pnl=pnl,
            return_pct=return_pct,
            commission=total_commission,
            exit_reason=exit_reason,
            duration_days=(timestamp - position.entry_date).days,
            entry_greeks=position.entry_greeks,
            metadata=position.metadata,
        )

        self.closed_trades.append(trade)
        self.total_commission_paid += exit_commission

        logger.debug(
            f"Exited {position_id}: {exit_reason.value} "
            f"P&L: ${pnl:,.2f} ({return_pct:+.2%})"
        )

    def _update_equity(self, timestamp: datetime) -> None:
        """
        Update equity curve with current capital.

        Args:
            timestamp: Current timestamp
        """
        self.equity_curve.append((timestamp, self.current_capital))

    def _close_all_positions(self, end_date: datetime) -> None:
        """
        Close all remaining positions at end of backtest.

        Args:
            end_date: End date of backtest
        """
        for position_id in list(self.open_positions.keys()):
            position = self.open_positions[position_id]
            # Close at entry price (no profit/loss) for simplicity
            self._execute_exit(
                position_id,
                ExitReason.TIME_EXIT,
                position.entry_price,
                end_date,
                {},
            )

    def _calculate_metrics(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> BacktestResult:
        """
        Calculate backtest performance metrics.

        Args:
            start_date: Backtest start date
            end_date: Backtest end date

        Returns:
            BacktestResult with all metrics
        """
        if not self.closed_trades and not self.equity_curve:
            return self._create_empty_result(start_date, end_date)

        # Extract P&L from trades
        if self.closed_trades:
            trades_df = pl.DataFrame([
                {
                    "pnl": trade.pnl,
                    "return_pct": trade.return_pct,
                    "exit_reason": trade.exit_reason.value,
                    "duration_days": trade.duration_days,
                }
                for trade in self.closed_trades
            ])
        else:
            trades_df = None

        # Calculate metrics using metrics module
        equity_values = np.array([e[1] for e in self.equity_curve])

        all_metrics = calculate_all_metrics(
            equity_curve=equity_values,
            trades=trades_df,
            initial_capital=self.initial_capital,
        )

        # Calculate trade-specific metrics
        winning_trades = [t for t in self.closed_trades if t.pnl > 0]
        losing_trades = [t for t in self.closed_trades if t.pnl < 0]

        avg_profit = np.mean([t.pnl for t in winning_trades]) if winning_trades else 0.0
        avg_loss = np.mean([t.pnl for t in losing_trades]) if losing_trades else 0.0
        largest_win = max([t.pnl for t in self.closed_trades]) if self.closed_trades else 0.0
        largest_loss = min([t.pnl for t in self.closed_trades]) if self.closed_trades else 0.0

        return BacktestResult(
            total_return=all_metrics["total_return"],
            final_equity=all_metrics["final_equity"],
            sharpe_ratio=all_metrics["sharpe_ratio"],
            sortino_ratio=all_metrics["sortino_ratio"],
            max_drawdown=all_metrics["max_drawdown"],
            max_drawdown_abs=all_metrics["max_drawdown_abs"],
            win_rate=all_metrics["win_rate"],
            profit_factor=all_metrics["profit_factor"],
            num_trades=len(self.closed_trades),
            num_winning_trades=len(winning_trades),
            num_losing_trades=len(losing_trades),
            avg_profit=avg_profit,
            avg_loss=avg_loss,
            avg_trade_pnl=all_metrics.get("trade_metrics", type("", (object,), {"avg_trade_pnl": 0.0})).avg_trade_pnl if all_metrics.get("trade_metrics") else 0.0,
            largest_win=largest_win,
            largest_loss=largest_loss,
            trades=self.closed_trades,
            equity_curve=self.equity_curve,
            config=self.config,
            start_date=start_date,
            end_date=end_date,
        )

    def _create_empty_result(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> BacktestResult:
        """Create empty result for backtests with no trades."""
        return BacktestResult(
            total_return=0.0,
            final_equity=self.initial_capital,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            max_drawdown=0.0,
            max_drawdown_abs=0.0,
            win_rate=0.0,
            profit_factor=0.0,
            num_trades=0,
            num_winning_trades=0,
            num_losing_trades=0,
            avg_profit=0.0,
            avg_loss=0.0,
            avg_trade_pnl=0.0,
            largest_win=0.0,
            largest_loss=0.0,
            trades=[],
            equity_curve=[(start_date, self.initial_capital)],
            config=self.config,
            start_date=start_date,
            end_date=end_date,
        )

    def reset(self) -> None:
        """Reset engine state for new backtest."""
        self.current_capital = self.initial_capital
        self.open_positions = {}
        self.closed_trades = []
        self.equity_curve = []
        self._position_counter = 0
        self.total_commission_paid = 0.0
        self.total_slippage_paid = 0.0

        logger.info("Backtest engine reset")


def run_simple_backtest(
    signals: List[Dict[str, Any]],
    initial_capital: float = 100000.0,
    commission: float = 0.65,
) -> Dict[str, Any]:
    """
    Run a simple backtest from a list of signals.

    Args:
        signals: List of signal dicts with:
            - entry_date: Entry date
            - exit_date: Exit date
            - entry_price: Entry price
            - exit_price: Exit price
            - quantity: Number of contracts
            - strategy: Strategy type (for P&L calculation)
        initial_capital: Starting capital
        commission: Commission per contract

    Returns:
        dict with backtest results

    Example:
        signals = [
            {
                "entry_date": datetime(2024, 1, 1),
                "exit_date": datetime(2024, 1, 15),
                "entry_price": 2.50,
                "exit_price": 1.00,
                "quantity": 1,
                "strategy": "credit_spread"
            }
        ]
        results = run_simple_backtest(signals)
    """
    capital = initial_capital
    trades = []

    for signal in signals:
        strategy = StrategyType(signal.get("strategy", "credit_spread"))

        if strategy in [
            StrategyType.IRON_CONDOR,
            StrategyType.CREDIT_SPREAD,
            StrategyType.NAKED_PUT,
            StrategyType.NAKED_CALL,
        ]:
            pnl = (signal["entry_price"] - signal["exit_price"]) * signal["quantity"] * 100
        else:
            pnl = (signal["exit_price"] - signal["entry_price"]) * signal["quantity"] * 100

        total_comm = commission * signal["quantity"] * 2  # Entry + exit
        pnl -= total_comm

        capital += pnl

        trades.append({
            "pnl": pnl,
            "return_pct": pnl / (signal["entry_price"] * signal["quantity"] * 100),
        })

    # Calculate metrics
    trades_df = pl.DataFrame(trades)

    total_return = (capital - initial_capital) / initial_capital
    win_rate = len(trades_df.filter(pl.col("pnl") > 0)) / len(trades_df) if len(trades_df) > 0 else 0

    winning = trades_df.filter(pl.col("pnl") > 0)
    losing = trades_df.filter(pl.col("pnl") < 0)

    gross_profit = winning["pnl"].sum() if len(winning) > 0 else 0
    gross_loss = abs(losing["pnl"].sum()) if len(losing) > 0 else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf') if gross_profit > 0 else 0

    returns = trades_df["pnl"].to_numpy() / initial_capital
    sharpe = calculate_all_metrics(
        np.cumsum(np.concatenate([[initial_capital], returns])) if len(returns) > 0 else [initial_capital],
    )["sharpe_ratio"]

    return {
        "total_return": total_return,
        "final_equity": capital,
        "sharpe_ratio": sharpe,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "num_trades": len(trades),
        "trades": trades,
    }
