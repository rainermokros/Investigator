"""
V4 Data Formatters

Pure functions for formatting and displaying trading data.
All formatters return formatted strings for display or logging.

Usage:
    from v4.utils.formatters import (
        format_price,
        format_pnl,
        format_position,
        format_greeks,
        format_probability_zone
    )

    print(format_price(1.50))  # "$1.50"
    print(format_pnl(75.50))   # "+$75.50"
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from v4.config.constants import Symbols


# ============================================================================
# Price Formatters
# ============================================================================

def format_price(
    price: float,
    decimals: int = 2,
    include_symbol: bool = True,
    currency: str = 'USD'
) -> str:
    """
    Format price with currency symbol.

    Args:
        price: Price value to format
        decimals: Number of decimal places
        include_symbol: Whether to include currency symbol
        currency: Currency code (for symbol selection)

    Returns:
        Formatted price string

    Example:
        >>> format_price(1.50)
        '$1.50'
        >>> format_price(123.456, decimals=3)
        '$123.456'
    """
    symbol = '$' if currency == 'USD' and include_symbol else ''
    return f"{symbol}{price:.{decimals}f}"


def format_price_change(
    old_price: float,
    new_price: float,
    decimals: int = 2
) -> str:
    """
    Format price change with sign and percentage.

    Args:
        old_price: Original price
        new_price: New price
        decimals: Number of decimal places

    Returns:
        Formatted change string

    Example:
        >>> format_price_change(100, 105)
        '+$5.00 (+5.00%)'
        >>> format_price_change(100, 95)
        '-$5.00 (-5.00%)'
    """
    change = new_price - old_price
    change_pct = (change / old_price * 100) if old_price != 0 else 0

    sign = '+' if change >= 0 else ''
    return f"{sign}${change:.{decimals}f} ({sign}{change_pct:.2f}%)"


# ============================================================================
# P&L Formatters
# ============================================================================

def format_pnl(
    pnl: float,
    decimals: int = 2,
    show_sign: bool = True
) -> str:
    """
    Format profit/loss with sign and color indicator.

    Args:
        pnl: Profit or loss amount
        decimals: Number of decimal places
        show_sign: Always show +/- sign

    Returns:
        Formatted P&L string

    Example:
        >>> format_pnl(75.50)
        '+$75.50'
        >>> format_pnl(-25.00)
        '-$25.00'
    """
    sign = '+' if pnl >= 0 else ''
    if show_sign or pnl < 0:
        return f"{sign}${abs(pnl):.{decimals}f}"
    return f"${pnl:.{decimals}f}"


def format_pnl_with_percent(
    pnl: float,
    pnl_percent: float,
    decimals: int = 2
) -> str:
    """
    Format P&L with both dollar amount and percentage.

    Args:
        pnl: Profit or loss amount
        pnl_percent: P&L as percentage
        decimals: Number of decimal places

    Returns:
        Formatted P&L string

    Example:
        >>> format_pnl_with_percent(75.50, 50.0)
        '+$75.50 (+50.0%)'
    """
    sign = '+' if pnl >= 0 else ''
    pnl_str = f"{abs(pnl):.{decimals}f}"
    pct_str = f"{pnl_percent:.1f}"
    # Build string in parts to avoid syntax issues with %)
    result = f"{sign}${pnl_str} ({sign}{pct_str}"
    result += "%)"
    return result


# ============================================================================
# Greeks Formatters
# ============================================================================

def format_greeks(
    greeks: Dict[str, float],
    decimals: int = 3
) -> str:
    """
    Format option Greeks for display.

    Args:
        greeks: Dictionary with delta, gamma, theta, vega
        decimals: Number of decimal places

    Returns:
        Formatted Greeks string

    Example:
        >>> greeks = {'delta': -0.301, 'gamma': 0.023, 'theta': 0.056, 'vega': 0.123}
        >>> format_greeks(greeks)
        'Δ: -0.301, Γ: 0.023, Θ: 0.056, ν: 0.123'
    """
    delta = greeks.get('delta', 0)
    gamma = greeks.get('gamma', 0)
    theta = greeks.get('theta', 0)
    vega = greeks.get('vega', 0)

    return f"Δ: {delta:.{decimals}f}, Γ: {gamma:.{decimals}f}, Θ: {theta:.{decimals}f}, ν: {vega:.{decimals}f}"


def format_delta(delta: float, decimals: int = 3) -> str:
    """
    Format delta value.

    Args:
        delta: Delta value
        decimals: Number of decimal places

    Returns:
        Formatted delta string

    Example:
        >>> format_delta(-0.301)
        '-0.301'
    """
    return f"{delta:.{decimals}f}"


def format_portfolio_greeks(
    portfolio_greeks: Dict[str, float]
) -> str:
    """
    Format portfolio-level Greeks summary.

    Args:
        portfolio_greeks: Dict with total delta, gamma, theta, vega

    Returns:
        Formatted portfolio Greeks string

    Example:
        >>> greeks = {'delta': -5.2, 'gamma': 0.5, 'theta': 0.3, 'vega': 2.1}
        >>> format_portfolio_greeks(greeks)
        'Portfolio: Δ=-5.2, Γ=0.5, Θ=0.3, ν=2.1'
    """
    delta = portfolio_greeks.get('delta', 0)
    gamma = portfolio_greeks.get('gamma', 0)
    theta = portfolio_greeks.get('theta', 0)
    vega = portfolio_greeks.get('vega', 0)

    return f"Portfolio: Δ={delta:.1f}, Γ={gamma:.2f}, Θ={theta:.2f}, ν={vega:.1f}"


# ============================================================================
# Position Formatters
# ============================================================================

def format_position(
    symbol: str,
    action: str,
    strike: float,
    expiry: str,
    dte: int,
    premium: float,
    current_price: Optional[float] = None
) -> str:
    """
    Format option position for display.

    Args:
        symbol: Underlying symbol
        action: Trade action (SELL_PUT, BUY_CALL, etc.)
        strike: Strike price
        expiry: Expiration date
        dte: Days to expiration
        premium: Premium received/paid
        current_price: Current option price (optional)

    Returns:
        Formatted position string

    Example:
        >>> format_position('SPY', 'SELL_PUT', 450, '20250228', 45, 1.50)
        'SPY 28Feb45 $450 PUT @ $1.50 (45 DTE)'
    """
    # Parse expiry date
    try:
        if len(expiry) == 8:  # YYYYMMDD format
            dt = datetime.strptime(expiry, '%Y%m%d')
            month_abbr = dt.strftime('%b')
            day = dt.day
            expiry_formatted = f"{day}{month_abbr}{dt.year % 100}"
        else:
            expiry_formatted = expiry
    except:
        expiry_formatted = expiry

    # Clean action name
    clean_action = action.replace('SELL_', '').replace('BUY_', '')

    return f"{symbol} {expiry_formatted} ${strike} {clean_action} @ ${premium:.2f} ({dte} DTE)"


def format_position_with_pnl(
    position: Dict[str, Any]
) -> str:
    """
    Format position with current P&L information.

    Args:
        position: Position dictionary with all details

    Returns:
        Formatted position with P&L

    Example:
        >>> pos = {
        ...     'symbol': 'SPY', 'action': 'SELL_PUT', 'strike': 450,
        ...     'dte': 45, 'entry_price': 1.50, 'current_price': 0.75
        ... }
        >>> format_position_with_pnl(pos)
    """
    symbol = position.get('symbol', 'N/A')
    action = position.get('action', 'N/A')
    strike = position.get('strike', 0)
    dte = position.get('dte', 0)
    entry_price = position.get('entry_price', 0)
    current_price = position.get('current_price', entry_price)

    # Calculate P&L
    pnl = calculate_position_pnl(position)

    base_str = format_position(symbol, action, strike, '', dte, entry_price)
    pnl_str = format_pnl(pnl)

    return f"{base_str} | P&L: {pnl_str}"


def calculate_position_pnl(position: Dict[str, Any]) -> float:
    """
    Calculate unrealized P&L for position.

    Args:
        position: Position dict with entry_price, current_price, quantity

    Returns:
        Unrealized P&L amount
    """
    entry = position.get('entry_price', 0)
    current = position.get('current_price', entry)
    quantity = position.get('quantity', 1)
    multiplier = position.get('multiplier', 100)
    action = position.get('action', '')

    if action.startswith('SELL'):
        return (entry - current) * quantity * multiplier
    else:
        return (current - entry) * quantity * multiplier


# ============================================================================
# Prediction and Signal Formatters
# ============================================================================

def format_probability(
    probability: float,
    decimals: int = 1
) -> str:
    """
    Format probability as percentage.

    Args:
        probability: Probability value (0-1)
        decimals: Number of decimal places

    Returns:
        Formatted probability string

    Example:
        >>> format_probability(0.753)
        '75.3%'
    """
    return f"{probability * 100:.{decimals}f}%"


def format_probability_zone(
    probability: float,
    zone: str,
    action: str,
    decimals: int = 1
) -> str:
    """
    Format prediction zone with action.

    Args:
        probability: Probability value
        zone: Zone name (STRONG_UP, WEAK_UP, etc.)
        action: Trading action (SELL_PUT, NO_TRADE, etc.)
        decimals: Number of decimal places

    Returns:
        Formatted zone string

    Example:
        >>> format_probability_zone(0.75, 'STRONG_UP', 'SELL_PUT')
        '75.0% - STRONG_UP → SELL_PUT'
    """
    prob_str = format_probability(probability, decimals)
    return f"{prob_str} - {zone} → {action}"


def format_prediction(
    symbol: str,
    prediction: int,
    probability: float,
    zone: str,
    action: str,
    confidence: str
) -> str:
    """
    Format complete model prediction.

    Args:
        symbol: Underlying symbol
        prediction: Prediction class (0 or 1)
        probability: Prediction probability
        zone: Zone name
        action: Trading action
        confidence: Confidence level

    Returns:
        Formatted prediction string

    Example:
        >>> format_prediction('SPY', 1, 0.75, 'STRONG_UP', 'SELL_PUT', 'HIGH')
        'SPY: 75.0% (UP) → STRONG_UP → SELL_PUT [HIGH]'
    """
    direction = "UP" if prediction == 1 else "DOWN"
    prob_str = format_probability(probability)

    return f"{symbol}: {prob_str} ({direction}) → {zone} → {action} [{confidence}]"


# ============================================================================
# Trade Formatters
# ============================================================================

def format_trade_summary(
    total_trades: int,
    wins: int,
    losses: int,
    win_rate: float,
    total_pnl: float
) -> str:
    """
    Format trade summary statistics.

    Args:
        total_trades: Total number of trades
        wins: Number of wins
        losses: Number of losses
        win_rate: Win rate percentage
        total_pnl: Total P&L

    Returns:
        Formatted summary string

    Example:
        >>> format_trade_summary(50, 35, 15, 70.0, 2500.00)
        '50 trades | 35W / 15L | 70.0% win rate | Total: +$2,500.00'
    """
    pnl_str = format_pnl(total_pnl, show_sign=True)
    return f"{total_trades} trades | {wins}W / {losses}L | {win_rate:.1f}% win rate | Total: {pnl_str}"


def format_trade_record(
    trade: Dict[str, Any]
) -> str:
    """
    Format individual trade record.

    Args:
        trade: Trade dictionary with all details

    Returns:
        Formatted trade string

    Example:
        >>> trade = {
        ...     'symbol': 'SPY', 'action': 'SELL_PUT', 'strike': 450,
        ...     'entry_date': '2025-01-01', 'exit_date': '2025-01-15',
        ...     'entry_price': 1.50, 'exit_price': 0.75, 'pnl': 75.00
        ... }
        >>> format_trade_record(trade)
    """
    symbol = trade.get('symbol', 'N/A')
    action = trade.get('action', 'N/A')
    strike = trade.get('strike', 0)
    entry_date = trade.get('entry_date', 'N/A')
    exit_date = trade.get('exit_date', 'OPEN')
    entry_price = trade.get('entry_price', 0)
    exit_price = trade.get('exit_price', entry_price)
    pnl = trade.get('pnl', 0)

    if exit_date == 'OPEN':
        status = "OPEN"
        pnl_str = format_pnl(calculate_position_pnl(trade))
    else:
        win_loss = "WIN" if pnl >= 0 else "LOSS"
        status = f"EXITED ({win_loss})"
        pnl_str = format_pnl(pnl)

    return (
        f"{symbol} {action} ${strike} | "
        f"{entry_date} → {exit_date} | "
        f"Entry: ${entry_price:.2f}, Exit: ${exit_price:.2f} | "
        f"{status} | {pnl_str}"
    )


# ============================================================================
# Date and Time Formatters
# ============================================================================

def format_date(
    date: datetime,
    format_str: str = '%Y-%m-%d'
) -> str:
    """
    Format date as string.

    Args:
        date: Date object
        format_str: strftime format string

    Returns:
        Formatted date string

    Example:
        >>> format_date(datetime(2025, 1, 15))
        '2025-01-15'
    """
    return date.strftime(format_str)


def format_datetime(
    dt: datetime,
    format_str: str = '%Y-%m-%d %H:%M:%S'
) -> str:
    """
    Format datetime as string.

    Args:
        dt: Datetime object
        format_str: strftime format string

    Returns:
        Formatted datetime string

    Example:
        >>> format_datetime(datetime(2025, 1, 15, 9, 30))
        '2025-01-15 09:30:00'
    """
    return dt.strftime(format_str)


def format_duration(
    start_date: datetime,
    end_date: Optional[datetime] = None
) -> str:
    """
    Format duration between two dates.

    Args:
        start_date: Start date
        end_date: End date (defaults to today)

    Returns:
        Formatted duration string

    Example:
        >>> format_duration(datetime(2025, 1, 1), datetime(2025, 1, 15))
        '14 days'
    """
    if end_date is None:
        end_date = datetime.now()

    delta = end_date - start_date
    days = delta.days

    if days == 0:
        hours = delta.seconds // 3600
        return f"{hours} hours"

    return f"{days} days"


# ============================================================================
# Table and List Formatters
# ============================================================================

def format_table(
    headers: List[str],
    rows: List[List[str]],
    padding: int = 2
) -> str:
    """
    Format data as aligned text table.

    Args:
        headers: Column headers
        rows: List of row data (each row is list of strings)
        padding: Padding between columns

    Returns:
        Formatted table string

    Example:
        >>> headers = ['Symbol', 'Strike', 'Premium']
        >>> rows = [['SPY', '450', '$1.50'], ['QQQ', '380', '$1.25']]
        >>> print(format_table(headers, rows))
    """
    # Calculate column widths
    num_cols = len(headers)
    col_widths = [len(h) for h in headers]

    for row in rows:
        for i, cell in enumerate(row):
            if i < num_cols:
                col_widths[i] = max(col_widths[i], len(str(cell)))

    # Build separator
    separator = '+' + '+'.join('-' * (w + padding * 2) for w in col_widths) + '+'

    # Build header row
    header_row = '|' + '|'.join(
        ' ' * padding + h.ljust(col_widths[i]) + ' ' * padding
        for i, h in enumerate(headers)
    ) + '|'

    # Build data rows
    data_rows = []
    for row in rows:
        data_row = '|' + '|'.join(
            ' ' * padding + str(row[i] if i < len(row) else '').ljust(col_widths[i]) + ' ' * padding
            for i in range(num_cols)
        ) + '|'
        data_rows.append(data_row)

    # Combine all parts
    table = separator + '\n' + header_row + '\n' + separator + '\n'
    table += '\n'.join(data_rows) + '\n' + separator

    return table


def format_list(
    items: List[Any],
    numbered: bool = False,
    indent: int = 0
) -> str:
    """
    Format list of items as text.

    Args:
        items: List of items to format
        numbered: Whether to use numbers instead of bullets
        indent: Indentation spaces

    Returns:
        Formatted list string

    Example:
        >>> format_list(['SPY', 'QQQ', 'IWM'], numbered=True)
        '1. SPY
        2. QQQ
        3. IWM'
    """
    prefix_str = ' ' * indent
    lines = []

    for i, item in enumerate(items):
        if numbered:
            lines.append(f"{prefix_str}{i + 1}. {item}")
        else:
            lines.append(f"{prefix_str}• {item}")

    return '\n'.join(lines)


# ============================================================================
# Status and Alert Formatters
# ============================================================================

def format_status(
    status: str,
    emoji: bool = True
) -> str:
    """
    Format status with visual indicator.

    Args:
        status: Status message
        emoji: Whether to add emoji

    Returns:
        Formatted status string

    Example:
        >>> format_status('SUCCESS')
        '✓ SUCCESS'
        >>> format_status('ERROR')
        '✗ ERROR'
    """
    status_upper = status.upper()

    if emoji:
        if status_upper in ['SUCCESS', 'OK', 'READY', 'HEALTHY']:
            return f"✓ {status_upper}"
        elif status_upper in ['ERROR', 'FAIL', 'UNHEALTHY']:
            return f"✗ {status_upper}"
        elif status_upper in ['WARNING', 'CAUTION']:
            return f"⚠ {status_upper}"
        elif status_upper in ['INFO', 'PENDING']:
            return f"ℹ {status_upper}"
        else:
            return f"• {status_upper}"
    else:
        return status_upper


def format_alert(
    message: str,
    level: str = 'INFO'
) -> str:
    """
    Format alert message with level indicator.

    Args:
        message: Alert message
        level: Alert level (INFO, WARNING, ERROR)

    Returns:
        Formatted alert string

    Example:
        >>> format_alert('Position opened', 'INFO')
        '[INFO] Position opened'
    """
    return f"[{level.upper()}] {message}"


# ============================================================================
# Performance Metrics Formatters
# ============================================================================

def format_performance_summary(
    metrics: Dict[str, float]
) -> str:
    """
    Format performance metrics summary.

    Args:
        metrics: Dict with win_rate, total_pnl, avg_pnl, sharpe_ratio, max_dd

    Returns:
        Formatted metrics string

    Example:
        >>> metrics = {
        ...     'win_rate': 70.0, 'total_pnl': 2500, 'avg_pnl': 50,
        ...     'sharpe_ratio': 1.5, 'max_drawdown': 10.0
        ... }
        >>> print(format_performance_summary(metrics))
    """
    lines = [
        "Performance Summary",
        "=" * 50,
        f"Win Rate: {metrics.get('win_rate', 0):.1f}%",
        f"Total P&L: {format_pnl(metrics.get('total_pnl', 0))}",
        f"Avg P&L: {format_pnl(metrics.get('avg_pnl', 0))}",
        f"Sharpe Ratio: {metrics.get('sharpe_ratio', 0):.2f}",
        f"Max Drawdown: {metrics.get('max_drawdown', 0):.2f}%",
    ]

    return '\n'.join(lines)
