"""
NYSE Trading Calendar Utility

Provides:
- Check if date is a trading day
- Get next/previous trading day
- Check for early close days
- Market hours (ET)
"""

import datetime
from datetime import time, date, timedelta, datetime
from typing import Optional

try:
    import holidays
    US_HOLIDAYS = holidays.US(years=range(2000, 2030))
except ImportError:
    # Fallback: hardcode major NYSE holidays
    US_HOLIDAYS = None


# NYSE Market Hours (Eastern Time)
MARKET_OPEN = time(9, 30)  # 9:30 AM ET
MARKET_CLOSE = time(16, 0)  # 4:00 PM ET
EARLY_CLOSE = time(13, 0)   # 1:00 PM ET (for early close days)

# Early close dates (day after Thanksgiving, Christmas Eve, July 4th)
# Format: (month, day)
EARLY_CLOSE_DATES = [
    (11, 28),  # Day after Thanksgiving (4th Friday in Nov - approximate)
    (12, 24),  # Christmas Eve (if weekday)
    (7, 3),    # July 3rd (if weekday)
]


def is_trading_day(dt: date) -> bool:
    """
    Check if a date is a NYSE trading day.

    Args:
        dt: Date to check

    Returns:
        True if it's a trading day, False otherwise
    """
    # Weekend check
    if dt.weekday() >= 5:  # Saturday=5, Sunday=6
        return False

    # Holiday check
    if US_HOLIDAYS and dt in US_HOLIDAYS:
        return False

    # Hardcoded major NYSE holidays (if holidays module not available)
    if not US_HOLIDAYS:
        # New Year's Day
        if dt.month == 1 and dt.day == 1:
            return False
        # July 4th
        if dt.month == 7 and dt.day == 4:
            return False
        # Christmas
        if dt.month == 12 and dt.day == 25:
            return False

        # Thanksgiving (4th Thursday in November)
        if dt.month == 11:
            # Find first Thursday
            first_thursday = 1 + (3 - date(dt.year, 11, 1).weekday()) % 7
            thanksgiving = first_thursday + 21  # 4th Thursday
            if dt.day == thanksgiving:
                return False

    return True


def is_early_close(dt: date) -> bool:
    """
    Check if a date has an early close (1:00 PM ET).

    Early closes happen on:
    - Day after Thanksgiving
    - Christmas Eve (if weekday)
    - July 3rd (if weekday)

    Args:
        dt: Date to check

    Returns:
        True if early close day, False otherwise
    """
    if not is_trading_day(dt):
        return False

    # Check if weekday
    if dt.weekday() >= 5:
        return False

    # Day after Thanksgiving (4th Friday in Nov)
    if dt.month == 11:
        first_thursday = 1 + (3 - date(dt.year, 11, 1).weekday()) % 7
        thanksgiving = first_thursday + 21
        day_after = thanksgiving + 1
        if dt.day == day_after:
            return True

    # Christmas Eve (Dec 24)
    if dt.month == 12 and dt.day == 24:
        return True

    # July 3rd
    if dt.month == 7 and dt.day == 3:
        return True

    return False


def get_market_close_time(dt: date) -> time:
    """
    Get market close time for a given date.

    Args:
        dt: Date to check

    Returns:
        Market close time (1:00 PM for early close, 4:00 PM otherwise)
    """
    if is_early_close(dt):
        return EARLY_CLOSE
    return MARKET_CLOSE


def get_next_trading_day(dt: date) -> date:
    """
    Get the next trading day.

    Args:
        dt: Starting date

    Returns:
        Next trading day
    """
    next_day = dt + timedelta(days=1)
    while not is_trading_day(next_day):
        next_day += timedelta(days=1)
    return next_day


def get_previous_trading_day(dt: date) -> date:
    """
    Get the previous trading day.

    Args:
        dt: Starting date

    Returns:
        Previous trading day
    """
    prev_day = dt - timedelta(days=1)
    while not is_trading_day(prev_day):
        prev_day -= timedelta(days=1)
    return prev_day


def wait_until_market_open(wait_until_hour: int, wait_until_minute: int) -> timedelta:
    """
    Calculate wait time until target hour/minute in ET.

    This is used when script starts before target time.
    For example: script starts at 8:00 AM, needs to wait until 9:40 AM.

    Args:
        wait_until_hour: Target hour in ET
        wait_until_minute: Target minute in ET

    Returns:
        Timedelta to wait (0 if already past target time)
    """
    now = datetime.now()
    target = now.replace(hour=wait_until_hour, minute=wait_until_minute, second=0, microsecond=0)

    if now >= target:
        return timedelta(0)

    return target - now


def should_skip_today() -> tuple[bool, str]:
    """
    Check if script should skip execution today (non-trading day).

    Returns:
        (should_skip, reason) tuple
    """
    today = date.today()

    if not is_trading_day(today):
        if today.weekday() >= 5:
            return True, "Weekend"
        else:
            return True, "Holiday"

    return False, ""


if __name__ == "__main__":
    # Test the calendar
    test_date = date.today()
    print(f"Today: {test_date}")
    print(f"Is trading day: {is_trading_day(test_date)}")
    print(f"Is early close: {is_early_close(test_date)}")
    print(f"Market close: {get_market_close_time(test_date)}")
    print(f"Next trading day: {get_next_trading_day(test_date)}")
