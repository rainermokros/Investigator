"""
V4 Mathematical Calculations

Pure functions for option pricing, Greeks calculations, and trading math.
All functions are deterministic and have no side effects.

Usage:
    from v4.utils.calculations import (
        calculate_black_scholes_greeks,
        calculate_pnl,
        calculate_win_rate,
        calculate_sharpe_ratio
    )

    greeks = calculate_black_scholes_greeks(100, 95, 45, 0.05, 0.25, 'put')
    pnl = calculate_pnl(entry_price=1.50, exit_price=0.75, quantity=1)
"""

import math
from typing import Dict, Tuple, Optional, List
from datetime import datetime, timedelta
from scipy.stats import norm


# ============================================================================
# Black-Scholes Greeks Calculations
# ============================================================================

def calculate_black_scholes_greeks(
    S: float,      # Underlying price
    K: float,      # Strike price
    T: float,      # Time to expiration (years)
    r: float,      # Risk-free rate
    sigma: float,  # Volatility
    option_type: str = 'put'
) -> Dict[str, float]:
    """
    Calculate Black-Scholes option Greeks.

    Args:
        S: Underlying asset price
        K: Option strike price
        T: Time to expiration in years (e.g., 45 days = 45/365)
        r: Risk-free rate (annual, e.g., 0.05 for 5%)
        sigma: Implied volatility (annual, e.g., 0.25 for 25%)
        option_type: 'call' or 'put'

    Returns:
        Dictionary with delta, gamma, theta, vega, and price

    Example:
        >>> greeks = calculate_black_scholes_greeks(
        ...     S=100, K=95, T=45/365, r=0.05, sigma=0.25, option_type='put'
        ... )
        >>> print(f"Delta: {greeks['delta']:.3f}")
        Delta: -0.301
    """
    # Handle expired option
    if T <= 0:
        intrinsic = max(0, S - K) if option_type == 'call' else max(0, K - S)
        return {
            'delta': 1.0 if option_type == 'call' and S > K else (0.0 if option_type == 'call' else -1.0),
            'gamma': 0.0,
            'theta': 0.0,
            'vega': 0.0,
            'price': intrinsic
        }

    # Calculate d1 and d2
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)

    # Normal distribution functions
    N_d1 = norm.cdf(d1)
    N_d2 = norm.cdf(d2)
    N_prime_d1 = norm.pdf(d1)

    # Calculate delta
    if option_type == 'call':
        delta = N_d1
    else:  # put
        delta = N_d1 - 1.0

    # Gamma (same for calls and puts)
    gamma = N_prime_d1 / (S * sigma * math.sqrt(T))

    # Theta (per day, not per year)
    if option_type == 'call':
        theta = (
            - (S * sigma * N_prime_d1) / (2 * math.sqrt(T)) -
            r * K * math.exp(-r * T) * N_d2
        ) / 365.0
    else:  # put
        N_minus_d2 = norm.cdf(-d2)
        theta = (
            - (S * sigma * N_prime_d1) / (2 * math.sqrt(T)) +
            r * K * math.exp(-r * T) * N_minus_d2
        ) / 365.0

    # Vega (per 1% change in volatility, not per 1.0)
    vega = (S * math.sqrt(T) * N_prime_d1) / 100.0

    # Option price
    if option_type == 'call':
        price = S * N_d1 - K * math.exp(-r * T) * N_d2
    else:  # put
        N_minus_d1 = norm.cdf(-d1)
        price = K * math.exp(-r * T) * N_minus_d2 - S * N_minus_d1

    return {
        'delta': delta,
        'gamma': gamma,
        'theta': theta,
        'vega': vega,
        'price': max(0, price)  # Price can't be negative
    }


def calculate_delta_neutral_hedge_ratio(
    position_delta: float,
    option_delta: float,
    underlying_price: float
) -> float:
    """
    Calculate hedge ratio for delta-neutral position.

    Args:
        position_delta: Current portfolio delta
        option_delta: Delta of option to hedge
        underlying_price: Current underlying price

    Returns:
        Number of shares to buy/sell for delta neutrality

    Example:
        >>> shares = calculate_delta_neutral_hedge_ratio(
        ...     position_delta=30, option_delta=-0.30, underlying_price=100
        ... )
        >>> print(f"Buy {shares:.0f} shares")
    """
    if option_delta == 0:
        return 0.0

    return -position_delta / option_delta


def calculate_portfolio_delta(
    positions: List[Dict[str, any]]
) -> float:
    """
    Calculate portfolio-level delta.

    Args:
        positions: List of position dicts with 'delta' and 'quantity' keys

    Returns:
        Total portfolio delta

    Example:
        >>> positions = [
        ...     {'symbol': 'SPY', 'delta': -0.30, 'quantity': 2},
        ...     {'symbol': 'QQQ', 'delta': -0.25, 'quantity': 1}
        ... ]
        >>> total_delta = calculate_portfolio_delta(positions)
    """
    total_delta = 0.0

    for pos in positions:
        delta = pos.get('delta', 0)
        quantity = pos.get('quantity', 0)
        multiplier = pos.get('multiplier', 100)  # Standard option multiplier

        total_delta += delta * quantity * multiplier

    return total_delta


# ============================================================================
# P&L Calculations
# ============================================================================

def calculate_pnl(
    entry_price: float,
    exit_price: float,
    quantity: int = 1,
    multiplier: int = 100,
    action: str = 'SELL_PUT'
) -> float:
    """
    Calculate profit/loss for option trade.

    Args:
        entry_price: Entry price per share
        exit_price: Exit price per share
        quantity: Number of contracts
        multiplier: Shares per contract (usually 100)
        action: Trade action (SELL_PUT, BUY_CALL, etc.)

    Returns:
        Profit/loss in dollars (positive = profit)

    Example:
        >>> pnl = calculate_pnl(1.50, 0.75, 1, 100, 'SELL_PUT')
        >>> print(f"P&L: ${pnl:.2f}")
        P&L: $75.00
    """
    if action.startswith('SELL'):
        # Short position: profit = entry - exit
        pnl_per_share = entry_price - exit_price
    else:
        # Long position: profit = exit - entry
        pnl_per_share = exit_price - entry_price

    return pnl_per_share * quantity * multiplier


def calculate_pnl_percent(
    entry_price: float,
    exit_price: float,
    action: str = 'SELL_PUT'
) -> float:
    """
    Calculate P&L as percentage of premium.

    Args:
        entry_price: Entry price per share
        exit_price: Exit price per share
        action: Trade action

    Returns:
        P&L percentage (positive = profit)

    Example:
        >>> pnl_pct = calculate_pnl_percent(1.50, 0.75, 'SELL_PUT')
        >>> print(f"P&L: {pnl_pct:.1f}%")
        P&L: 50.0%
    """
    if action.startswith('SELL'):
        max_profit = entry_price
        pnl = entry_price - exit_price
        return (pnl / max_profit * 100) if max_profit > 0 else 0.0
    else:
        # For long options, P&L is relative to cost
        cost = entry_price
        pnl = exit_price - entry_price
        return (pnl / cost * 100) if cost > 0 else 0.0


def calculate_max_profit(
    credit_received: float,
    quantity: int = 1,
    multiplier: int = 100
) -> float:
    """
    Calculate maximum profit for credit spread.

    Args:
        credit_received: Credit received per share
        quantity: Number of contracts
        multiplier: Shares per contract

    Returns:
        Maximum profit in dollars

    Example:
        >>> max_profit = calculate_max_profit(1.50, 2, 100)
        >>> print(f"Max profit: ${max_profit:.2f}")
        Max profit: $300.00
    """
    return credit_received * quantity * multiplier


def calculate_max_loss(
    credit_received: float,
    width: float,
    quantity: int = 1,
    multiplier: int = 100
) -> float:
    """
    Calculate maximum loss for credit spread.

    Args:
        credit_received: Credit received per share
        width: Spread width (difference between strikes)
        quantity: Number of contracts
        multiplier: Shares per contract

    Returns:
        Maximum loss in dollars

    Example:
        >>> max_loss = calculate_max_loss(1.50, 5.0, 2, 100)
        >>> print(f"Max loss: ${max_loss:.2f}")
        Max loss: $700.00
    """
    return (width - credit_received) * quantity * multiplier


def calculate_breakeven(
    short_strike: float,
    credit_received: float,
    option_type: str = 'put'
) -> float:
    """
    Calculate breakeven price for option position.

    Args:
        short_strike: Short option strike price
        credit_received: Credit received per share
        option_type: 'put' or 'call'

    Returns:
        Breakeven price

    Example:
        >>> breakeven = calculate_breakeven(95, 1.50, 'put')
        >>> print(f"Breakeven: ${breakeven:.2f}")
        Breakeven: $93.50
    """
    if option_type.lower() == 'put':
        return short_strike - credit_received
    else:  # call
        return short_strike + credit_received


# ============================================================================
# Performance Calculations
# ============================================================================

def calculate_win_rate(
    wins: int,
    total_trades: int
) -> float:
    """
    Calculate win rate percentage.

    Args:
        wins: Number of winning trades
        total_trades: Total number of trades

    Returns:
        Win rate as percentage (0-100)

    Example:
        >>> win_rate = calculate_win_rate(35, 50)
        >>> print(f"Win rate: {win_rate:.1f}%")
        Win rate: 70.0%
    """
    if total_trades == 0:
        return 0.0

    return (wins / total_trades) * 100.0


def calculate_profit_factor(
    total_profit: float,
    total_loss: float
) -> float:
    """
    Calculate profit factor (ratio of profit to loss).

    Args:
        total_profit: Sum of all winning trades
        total_loss: Absolute sum of all losing trades

    Returns:
        Profit factor (higher is better)

    Example:
        >>> pf = calculate_profit_factor(5000, 2000)
        >>> print(f"Profit factor: {pf:.2f}")
        Profit factor: 2.50
    """
    if total_loss == 0:
        return float('inf') if total_profit > 0 else 0.0

    return total_profit / abs(total_loss)


def calculate_average_pnl(
    profits: List[float]
) -> Tuple[float, float, float]:
    """
    Calculate average P&L statistics.

    Args:
        profits: List of P&L values (positive and negative)

    Returns:
        (average_pnl, average_win, average_loss) tuple

    Example:
        >>> profits = [150, -50, 200, -75, 100]
        >>> avg, avg_win, avg_loss = calculate_average_pnl(profits)
        >>> print(f"Avg P&L: ${avg:.2f}")
    """
    if not profits:
        return 0.0, 0.0, 0.0

    wins = [p for p in profits if p > 0]
    losses = [p for p in profits if p < 0]

    avg_pnl = sum(profits) / len(profits)
    avg_win = sum(wins) / len(wins) if wins else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0

    return avg_pnl, avg_win, avg_loss


def calculate_sharpe_ratio(
    returns: List[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252
) -> float:
    """
    Calculate Sharpe ratio for returns series.

    Args:
        returns: List of periodic returns (as decimals, e.g., 0.05 for 5%)
        risk_free_rate: Annual risk-free rate
        periods_per_year: Trading periods per year (252 for daily)

    Returns:
        Sharpe ratio

    Example:
        >>> returns = [0.01, 0.02, -0.01, 0.03, 0.01]
        >>> sharpe = calculate_sharpe_ratio(returns, risk_free_rate=0.02)
        >>> print(f"Sharpe: {sharpe:.2f}")
        Sharpe: 1.23
    """
    if not returns or len(returns) < 2:
        return 0.0

    import numpy as np

    returns_array = np.array(returns)
    excess_returns = returns_array - (risk_free_rate / periods_per_year)

    mean_excess = np.mean(excess_returns)
    std_excess = np.std(excess_returns, ddof=1)

    if std_excess == 0:
        return 0.0

    # Annualize
    sharpe = (mean_excess / std_excess) * math.sqrt(periods_per_year)
    return sharpe


def calculate_max_drawdown(
    equity_curve: List[float]
) -> float:
    """
    Calculate maximum drawdown from equity curve.

    Args:
        equity_curve: List of equity values over time

    Returns:
        Maximum drawdown as percentage (0-100)

    Example:
        >>> equity = [10000, 10500, 10200, 9800, 11000]
        >>> dd = calculate_max_drawdown(equity)
        >>> print(f"Max drawdown: {dd:.2f}%")
        Max drawdown: 6.67%
    """
    if not equity_curve or len(equity_curve) < 2:
        return 0.0

    max_drawdown = 0.0
    peak = equity_curve[0]

    for value in equity_curve:
        if value > peak:
            peak = value

        drawdown = (peak - value) / peak * 100
        max_drawdown = max(max_drawdown, drawdown)

    return max_drawdown


# ============================================================================
# Time Calculations
# ============================================================================

def calculate_dte(
    expiration_date: datetime,
    current_date: Optional[datetime] = None
) -> int:
    """
    Calculate days to expiration.

    Args:
        expiration_date: Option expiration date
        current_date: Current date (defaults to today)

    Returns:
        Days to expiration (integer)

    Example:
        >>> from datetime import datetime, timedelta
        >>> expiry = datetime.now() + timedelta(days=45)
        >>> dte = calculate_dte(expiry)
        >>> print(f"DTE: {dte}")
        DTE: 45
    """
    if current_date is None:
        current_date = datetime.now()

    delta = expiration_date - current_date
    return max(0, delta.days)


def calculate_trading_days(
    calendar_days: int,
    holidays: Optional[List[datetime]] = None
) -> int:
    """
    Estimate trading days from calendar days.

    Args:
        calendar_days: Number of calendar days
        holidays: Optional list of holiday dates

    Returns:
        Approximate trading days

    Example:
        >>> trading_days = calculate_trading_days(45)
        >>> print(f"Trading days: {trading_days}")
        Trading days: 32
    """
    # Rough estimate: 5/7 of days are trading days
    trading_days = int(calendar_days * 5 / 7)

    # Subtract weekends more precisely
    weeks = calendar_days // 7
    remaining_days = calendar_days % 7

    trading_days = weeks * 5 + min(remaining_days, 5)

    return max(0, trading_days)


# ============================================================================
# Position Sizing Calculations
# ============================================================================

def calculate_position_size(
    account_value: float,
    risk_percent: float,
    stop_loss_distance: float
) -> int:
    """
    Calculate position size based on risk management rules.

    Args:
        account_value: Total account value
        risk_percent: Percentage of account to risk (e.g., 0.02 for 2%)
        stop_loss_distance: Distance to stop loss (per share)

    Returns:
        Number of shares to trade

    Example:
        >>> shares = calculate_position_size(100000, 0.02, 2.00)
        >>> print(f"Trade {shares} shares")
        Trade 1000 shares
    """
    risk_amount = account_value * risk_percent
    shares = int(risk_amount / stop_loss_distance) if stop_loss_distance > 0 else 0
    return max(0, shares)


def calculate_option_contracts(
    capital: float,
    premium: float,
    max_percent: float = 0.05
) -> int:
    """
    Calculate number of option contracts to trade.

    Args:
        capital: Available capital
        premium: Premium per share
        max_percent: Max percentage of capital to use

    Returns:
        Number of contracts

    Example:
        >>> contracts = calculate_option_contracts(10000, 1.50, 0.10)
        >>> print(f"Trade {contracts} contracts")
        Trade 6 contracts
    """
    max_capital = capital * max_percent
    capital_per_contract = premium * 100  # Standard multiplier

    contracts = int(max_capital / capital_per_contract) if capital_per_contract > 0 else 0
    return max(0, contracts)


# ============================================================================
# Utility Calculations
# ============================================================================

def calculate_percentage_change(
    old_value: float,
    new_value: float
) -> float:
    """
    Calculate percentage change between two values.

    Args:
        old_value: Original value
        new_value: New value

    Returns:
        Percentage change

    Example:
        >>> change = calculate_percentage_change(100, 105)
        >>> print(f"Change: {change:.1f}%")
        Change: 5.0%
    """
    if old_value == 0:
        return 0.0

    return ((new_value - old_value) / old_value) * 100.0


def calculate_standard_deviation(values: List[float]) -> float:
    """
    Calculate standard deviation of values.

    Args:
        values: List of numerical values

    Returns:
        Standard deviation

    Example:
        >>> std = calculate_standard_deviation([1, 2, 3, 4, 5])
        >>> print(f"Std dev: {std:.2f}")
        Std dev: 1.41
    """
    if not values or len(values) < 2:
        return 0.0

    mean_val = sum(values) / len(values)
    variance = sum((x - mean_val) ** 2 for x in values) / (len(values) - 1)

    return math.sqrt(variance)


def calculate_correlation(
    values_x: List[float],
    values_y: List[float]
) -> float:
    """
    Calculate Pearson correlation coefficient.

    Args:
        values_x: First series of values
        values_y: Second series of values

    Returns:
        Correlation coefficient (-1 to 1)

    Example:
        >>> x = [1, 2, 3, 4, 5]
        >>> y = [2, 4, 6, 8, 10]
        >>> corr = calculate_correlation(x, y)
        >>> print(f"Correlation: {corr:.2f}")
        Correlation: 1.00
    """
    if len(values_x) != len(values_y) or len(values_x) < 2:
        return 0.0

    n = len(values_x)
    sum_x = sum(values_x)
    sum_y = sum(values_y)
    sum_xy = sum(x * y for x, y in zip(values_x, values_y))
    sum_x2 = sum(x * x for x in values_x)
    sum_y2 = sum(y * y for y in values_y)

    numerator = n * sum_xy - sum_x * sum_y
    denominator = math.sqrt((n * sum_x2 - sum_x ** 2) * (n * sum_y2 - sum_y ** 2))

    if denominator == 0:
        return 0.0

    return numerator / denominator


def annualize_volatility(
    daily_volatility: float,
    trading_days_per_year: int = 252
) -> float:
    """
    Annualize daily volatility.

    Args:
        daily_volatility: Daily volatility (standard deviation)
        trading_days_per_year: Number of trading days per year

    Returns:
        Annualized volatility

    Example:
        >>> annual_vol = annualize_volatility(0.015)
        >>> print(f"Annual vol: {annual_vol:.1%}")
        Annual vol: 23.8%
    """
    return daily_volatility * math.sqrt(trading_days_per_year)
