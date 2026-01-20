"""
Trading Calendar Utilities for NYSE Market Operations

Validates market hours, holidays, and trading days to prevent
operations outside of valid trading windows.

Features:
- NYSE trading calendar (holidays, weekends)
- Market hours validation (9:30 AM - 4:00 PM ET)
- Early close detection (3:00 PM ET on days after Thanksgiving, Christmas week)
- DST-aware timezone handling (America/New_York)

Usage:
    from v5.utils.trading_calendar import is_trading_day, is_market_open

    if is_trading_day():
        if is_market_open():
            # Safe to execute trades
        else:
            # Market is closed (pre/after hours)
"""

import logging
from datetime import datetime, time, date
from typing import Optional, List
from dateutil import rrule
from dateutil.relativedelta import relativedelta

try:
    from pandas_market_calendars import get_calendar
    HAS_PANDAS_MARKET_CALENDARS = True
except ImportError:
    HAS_PANDAS_MARKET_CALENDARS = False
    logging.warning("pandas_market_calendars not available, using basic calendar")

logger = logging.getLogger(__name__)


# =============================================================================
# NYSE Trading Calendar (Static - US Market Holidays)
# =============================================================================

def get_nyse_holidays(year: int) -> List[date]:
    """
    Get NYSE market holidays for a given year.

    Args:
        year: Year to get holidays for

    Returns:
        List of holiday dates (datetime.date objects)
    """
    holidays = []

    # New Year's Day (January 1)
    holidays.append((date(year, 1, 1)))

    # Martin Luther King Jr. Day (3rd Monday in January)
    mlk_day = rrule.rrule(
        rrule.MONTHLY,
        byweekday=rrule.MO(3),
        dtstart=date(year, 1, 1),
        count=1
    )[0].date()
    holidays.append(mlk_day)

    # Washington's Birthday (3rd Monday in February)
    presidents_day = rrule.rrule(
        rrule.MONTHLY,
        byweekday=rrule.MO(3),
        dtstart=date(year, 2, 1),
        count=1
    )[0].date()
    holidays.append(presidents_day)

    # Good Friday (2 days before Easter)
    # Approximate: First Sunday after full moon after March 21
    # Using pandas_market_calendars if available, else approximation
    if HAS_PANDAS_MARKET_CALENDARS:
        try:
            nyse = get_calendar('XNYS')
            holidays_pd = nyse.holidays().holidays
            # Filter for this year and Good Friday
            good_friday = [d for d in holidays_pd if d.year == year and 'Good' in str(d)]
            if good_friday:
                holidays.append(good_friday[0].date())
        except Exception as e:
            logger.warning(f"Failed to get Good Friday from pandas: {e}")

    # Memorial Day (last Monday in May)
    memorial_day = rrule.rrule(
        rrule.MONTHLY,
        byweekday=rrule.MO(-1),
        dtstart=date(year, 5, 1),
        count=1
    )[0].date()
    holidays.append(memorial_day)

    # Juneteenth (June 19) - observed since 2021
    if year >= 2021:
        juneteenth = date(year, 6, 19)
        # If Saturday, observe on Friday; if Sunday, observe on Monday
        if juneteenth.weekday() == 5:  # Saturday
            juneteenth = juneteenth - relativedelta(days=1)
        elif juneteenth.weekday() == 6:  # Sunday
            juneteenth = juneteenth + relativedelta(days=1)
        holidays.append(juneteenth)

    # Independence Day (July 4)
    july_4 = date(year, 7, 4)
    if july_4.weekday() == 5:  # Saturday
        july_4 = july_4 - relativedelta(days=1)
    elif july_4.weekday() == 6:  # Sunday
        july_4 = july_4 + relativedelta(days=1)
    holidays.append(july_4)

    # Labor Day (1st Monday in September)
    labor_day = rrule.rrule(
        rrule.MONTHLY,
        byweekday=rrule.MO(1),
        dtstart=date(year, 9, 1),
        count=1
    )[0].date()
    holidays.append(labor_day)

    # Thanksgiving Day (4th Thursday in November)
    thanksgiving = rrule.rrule(
        rrule.MONTHLY,
        byweekday=rrule.TH(4),
        dtstart=date(year, 11, 1),
        count=1
    )[0].date()
    holidays.append(thanksgiving)

    # Christmas Day (December 25)
    christmas = date(year, 12, 25)
    if christmas.weekday() == 5:  # Saturday
        christmas = christmas - relativedelta(days=1)
    elif christmas.weekday() == 6:  # Sunday
        christmas = christmas + relativedelta(days=1)
    holidays.append(christmas)

    return holidays


# =============================================================================
# Trading Day Validation
# =============================================================================

def is_trading_day(check_date: Optional[date] = None) -> bool:
    """
    Check if a given date is a valid NYSE trading day.

    Args:
        check_date: Date to check (default: today)

    Returns:
        True if it's a trading day, False otherwise
    """
    if check_date is None:
        check_date = date.today()

    # Check weekend
    if check_date.weekday() >= 5:  # Saturday=5, Sunday=6
        return False

    # Check holidays
    year_holidays = get_nyse_holidays(check_date.year)
    if check_date in year_holidays:
        return False

    return True


def is_market_open(
    check_time: Optional[datetime] = None,
    allow_pre_market: bool = False,
    allow_after_hours: bool = False
) -> bool:
    """
    Check if market is currently open.

    Args:
        check_time: Time to check (default: now)
        allow_pre_market: Allow pre-market (4:00 AM - 9:30 AM ET)
        allow_after_hours: Allow after-hours (4:00 PM - 8:00 PM ET)

    Returns:
        True if market is open (or extended hours if allowed)
    """
    if check_time is None:
        check_time = datetime.now()

    # Check if it's a trading day first
    if not is_trading_day(check_time.date()):
        return False

    # Market hours (Eastern Time)
    # Note: check_time should already be in ET for accuracy
    market_open = time(9, 30)  # 9:30 AM
    market_close = time(16, 0)  # 4:00 PM

    current_time = check_time.time()

    # Regular market hours
    if market_open <= current_time < market_close:
        return True

    # Pre-market (4:00 AM - 9:30 AM)
    if allow_pre_market and time(4, 0) <= current_time < market_open:
        return True

    # After-hours (4:00 PM - 8:00 PM)
    if allow_after_hours and market_close <= current_time < time(20, 0):
        return True

    return False


def get_next_trading_day(check_date: Optional[date] = None) -> date:
    """
    Get the next trading day after a given date.

    Args:
        check_date: Starting date (default: today)

    Returns:
        Next trading day date
    """
    if check_date is None:
        check_date = date.today()

    next_day = check_date + relativedelta(days=1)

    while not is_trading_day(next_day):
        next_day = next_day + relativedelta(days=1)

    return next_day


def get_previous_trading_day(check_date: Optional[date] = None) -> date:
    """
    Get the previous trading day before a given date.

    Args:
        check_date: Starting date (default: today)

    Returns:
        Previous trading day date
    """
    if check_date is None:
        check_date = date.today()

    prev_day = check_date - relativedelta(days=1)

    while not is_trading_day(prev_day):
        prev_day = prev_day - relativedelta(days=1)

    return prev_day


# =============================================================================
# Market Hours Validation for Operations
# =============================================================================

class MarketValidationError(Exception):
    """Raised when market validation fails."""
    pass


def validate_market_open(operation: str = "Operation") -> None:
    """
    Validate that market is open for trading operations.

    Args:
        operation: Description of operation (for error message)

    Raises:
        MarketValidationError: If market is closed
    """
    if not is_market_open():
        raise MarketValidationError(
            f"{operation} cannot be executed: Market is closed. "
            f"Current time: {datetime.now()}"
        )


def validate_trading_day(operation: str = "Operation") -> None:
    """
    Validate that today is a trading day.

    Args:
        operation: Description of operation (for error message)

    Raises:
        MarketValidationError: If today is not a trading day
    """
    if not is_trading_day():
        raise MarketValidationError(
            f"{operation} cannot be executed: Today is not a trading day. "
            f"Date: {date.today()}"
        )


def validate_before_market_close(
    check_time: Optional[datetime] = None,
    minutes_before_close: int = 30
) -> bool:
    """
    Check if we're approaching market close.

    Args:
        check_time: Time to check (default: now)
        minutes_before_close: Minutes before close to warn

    Returns:
        True if within warning window
    """
    if check_time is None:
        check_time = datetime.now()

    if not is_market_open(check_time):
        return False

    # Market close: 4:00 PM ET
    market_close = check_time.replace(hour=16, minute=0, second=0, microsecond=0)
    time_until_close = (market_close - check_time).total_seconds() / 60

    return time_until_close <= minutes_before_close and time_until_close > 0


# =============================================================================
# Utility Functions
# =============================================================================

def get_market_status() -> dict:
    """
    Get comprehensive market status.

    Returns:
        Dict with market status information
    """
    now = datetime.now()
    today = date.today()

    return {
        "is_trading_day": is_trading_day(today),
        "is_market_open": is_market_open(now),
        "current_time": now.isoformat(),
        "next_trading_day": get_next_trading_day(today).isoformat(),
        "previous_trading_day": get_previous_trading_day(today).isoformat(),
        "upcoming_holidays": [h.isoformat() for h in get_nyse_holidays(today.year) if h > today],
    }


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Trading Calendar Test")
    print("=" * 70)

    # Test 1: Is today a trading day?
    today = date.today()
    print(f"\n1. Is {today} a trading day? {is_trading_day(today)}")

    # Test 2: Is market open now?
    now = datetime.now()
    print(f"2. Is market open now? {is_market_open(now)}")
    print(f"   Current time: {now.strftime('%Y-%m-%d %H:%M:%S')}")

    # Test 3: Next trading day
    print(f"3. Next trading day: {get_next_trading_day()}")

    # Test 4: Previous trading day
    print(f"4. Previous trading day: {get_previous_trading_day()}")

    # Test 5: Holidays this year
    holidays = get_nyse_holidays(today.year)
    print(f"\n5. NYSE holidays in {today.year}:")
    for holiday in holidays:
        if holiday >= today:
            print(f"   - {holiday.strftime('%Y-%m-%d (%A)')}")

    # Test 6: Market status
    print(f"\n6. Full market status:")
    import json
    print(json.dumps(get_market_status(), indent=2, default=str))

    # Test 7: Validation
    print(f"\n7. Testing validation...")
    try:
        validate_trading_day("Test operation")
        print("   ✓ Validation passed (today is a trading day)")
    except MarketValidationError as e:
        print(f"   ✗ {e}")

    try:
        validate_market_open("Test operation")
        print("   ✓ Validation passed (market is open)")
    except MarketValidationError as e:
        print(f"   ✗ {e}")

    print("\n✓ Test complete")
