#!/usr/bin/env python3
"""
V2 Price Fetcher Module

Fetches current QQQ price from multiple sources with fallback support.
Supports both free (yfinance) and premium (Interactive Brokers) data sources.
"""

import sys
import os
from typing import Optional

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_current_qqq_price_yfinance() -> Optional[float]:
    """
    Get current QQQ price using yfinance (free, real-time).

    Returns:
        Current QQQ price or None if fetch fails

    Notes:
        - During market hours: Returns real-time price
        - After hours: Returns last closing price
        - Weekends: Returns last closing price from Friday
    """
    try:
        import yfinance as yf

        ticker = yf.Ticker("QQQ")
        info = ticker.info

        # Try current price first (real-time during market hours)
        price = info.get('currentPrice')

        # Fallback to regularMarketPrice
        if price is None or price == 0:
            price = info.get('regularMarketPrice')

        # Fallback to previous close
        if price is None or price == 0:
            price = info.get('previousClose')

        if price and price > 0:
            return round(price, 2)
        else:
            return None

    except ImportError:
        print("⚠ Warning: yfinance not installed. Install with: pip install yfinance")
        return None
    except Exception as e:
        print(f"⚠ Warning: Error fetching price from yfinance: {e}")
        return None


def get_current_qqq_price_ib(tws_fetcher=None) -> Optional[float]:
    """
    Get current QQQ price using Interactive Brokers TWS API.

    Args:
        tws_fetcher: Optional TWSDataFetcher instance

    Returns:
        Current QQQ price or None if fetch fails

    Notes:
        Requires IB connection to be active
        More reliable than yfinance during market hours
    """
    try:
        if tws_fetcher is None:
            # Try to import and create fetcher
            from tws_data_fetcher import TWSDataFetcher
            tws_fetcher = TWSDataFetcher()

        # Fetch current price for QQQ
        ticker_data = tws_fetcher.fetch_market_data(['QQQ'])

        if 'QQQ' in ticker_data and 'marketPrice' in ticker_data['QQQ']:
            price = ticker_data['QQQ']['marketPrice']
            if price and price > 0:
                return round(price, 2)

        return None

    except ImportError:
        print("⚠ Warning: TWS data fetcher not available")
        return None
    except Exception as e:
        print(f"⚠ Warning: Error fetching price from IB: {e}")
        return None


def get_current_qqq_price(
    preferred_source: str = 'auto',
    tws_fetcher=None
) -> Optional[float]:
    """
    Get current QQQ price with automatic fallback.

    Args:
        preferred_source: 'yfinance', 'ib', or 'auto' (default)
        tws_fetcher: Optional TWSDataFetcher instance for IB

    Returns:
        Current QQQ price or None if all sources fail

    Examples:
        >>> price = get_current_qqq_price()
        >>> print(price)
        512.45

        >>> price = get_current_qqq_price(preferred_source='yfinance')
        >>> print(price)
        512.45
    """
    price = None

    if preferred_source == 'yfinance':
        # Try yfinance first
        price = get_current_qqq_price_yfinance()
        if price is None:
            print("⚠ yfinance failed, trying IB...")
            price = get_current_qqq_price_ib(tws_fetcher)

    elif preferred_source == 'ib':
        # Try IB first
        price = get_current_qqq_price_ib(tws_fetcher)
        if price is None:
            print("⚠ IB failed, trying yfinance...")
            price = get_current_qqq_price_yfinance()

    else:  # auto
        # Try IB first (more reliable during market hours)
        price = get_current_qqq_price_ib(tws_fetcher)
        if price is None:
            # Fallback to yfinance (always available)
            price = get_current_qqq_price_yfinance()

    return price


def get_price_with_retry(
    max_retries: int = 3,
    preferred_source: str = 'auto',
    tws_fetcher=None
) -> Optional[float]:
    """
    Get current QQQ price with retry logic.

    Args:
        max_retries: Maximum number of retry attempts
        preferred_source: Preferred data source
        tws_fetcher: Optional TWSDataFetcher instance

    Returns:
        Current QQQ price or None if all retries fail
    """
    import time

    for attempt in range(max_retries):
        price = get_current_qqq_price(preferred_source, tws_fetcher)

        if price is not None:
            return price

        if attempt < max_retries - 1:
            print(f"Retry {attempt + 1}/{max_retries} in 2 seconds...")
            time.sleep(2)

    print(f"✗ Failed to fetch QQQ price after {max_retries} attempts")
    return None


# CLI testing function
if __name__ == '__main__':
    print("="*70)
    print("V2 PRICE FETCHER - TESTING")
    print("="*70)

    print("\n1. Testing yfinance source...")
    price_yf = get_current_qqq_price(preferred_source='yfinance')
    if price_yf:
        print(f"   ✓ QQQ Price (yfinance): ${price_yf:.2f}")
    else:
        print("   ✗ Failed to fetch from yfinance")

    print("\n2. Testing IB source...")
    price_ib = get_current_qqq_price(preferred_source='ib')
    if price_ib:
        print(f"   ✓ QQQ Price (IB): ${price_ib:.2f}")
    else:
        print("   ✗ Failed to fetch from IB (expected if not connected)")

    print("\n3. Testing auto source (with fallback)...")
    price_auto = get_current_qqq_price(preferred_source='auto')
    if price_auto:
        print(f"   ✓ QQQ Price (auto): ${price_auto:.2f}")
    else:
        print("   ✗ All sources failed")

    print("\n" + "="*70)
    if price_auto:
        print(f"FINAL PRICE: ${price_auto:.2f}")
    else:
        print("FAILED: Could not fetch QQQ price")
    print("="*70)
