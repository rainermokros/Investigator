"""
Smart Strike Lookup Service

Provides efficient strike selection using Quicksort-style binary search.
Dramatically reduces API calls compared to brute force option chain retrieval.

This service works with:
1. Delta Lake option snapshots (backtesting/historical analysis)
2. IB API (production real-time data)

Architecture:
- SmartStrikeSelector: Implements binary search algorithm
- SmartStrikeLookup: Service layer that integrates with data sources
"""

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple
from datetime import datetime, date

import polars as pl
import pandas as pd
from deltalake import DeltaTable
from loguru import logger

from v6.strategies.smart_strike_selector import SmartStrikeSelector


@dataclass
class SmartStrikeLookup:
    """
    Smart strike lookup service.

    Provides efficient strike lookup using Quicksort-style binary search
    instead of loading entire option chains.

    Usage:
        lookup = SmartStrikeLookup()

        # From Delta Lake (backtesting)
        strike, delta = lookup.find_strike_from_deltalake(
            symbol='SPY',
            right='PUT',
            target_delta=0.18,
            dte=45
        )

        # From IB API (production)
        strike, delta = lookup.find_strike_from_ib_api(
            symbol='SPY',
            right='PUT',
            target_delta=0.18,
            dte=45,
            ib_connection=ib_conn
        )
    """

    def __init__(self):
        """Initialize smart strike lookup service."""
        self.selector = SmartStrikeSelector()

    def find_strike_from_deltalake(
        self,
        symbol: str,
        right: str,
        target_delta: float,
        dte: int,
        date_filter: Optional[date] = None
    ) -> Tuple[float, float, dict]:
        """
        Find strike with target delta from Delta Lake option snapshots.

        This is for backtesting and historical analysis.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            right: 'PUT' or 'CALL'
            target_delta: Target delta (positive, e.g., 0.18)
            dte: Days to expiration
            date_filter: Optional date filter (default: most recent)

        Returns:
            Tuple of (strike_price, delta_value, metadata)

        Raises:
            ValueError: If no suitable strike found
        """
        logger.info(f"Delta Lake lookup: {symbol} {right} δ={target_delta:.2f} DTE={dte}")

        # Load option snapshots from Delta Lake
        dt = DeltaTable('data/lake/option_snapshots')

        # Build filters (PyArrow format)
        filters = [
            ('symbol', '=', symbol)
        ]

        if date_filter:
            filters.append(('date', '=', date_filter))

        # Get all data for symbol first
        df = dt.to_pandas(filters=filters)

        if len(df) == 0:
            raise ValueError(f"No option data found for {symbol}")

        # Calculate DTE if not present
        if 'dte' not in df.columns:
            # Parse expiry from string format (YYYYMMDD) to date
            df['expiry_date'] = pd.to_datetime(df['expiry'], format='%Y%m%d')
            df['date_dt'] = pd.to_datetime(df['date'])
            df['dte'] = (df['expiry_date'] - df['date_dt']).dt.days

        # If no date_filter, get most recent date
        if not date_filter:
            latest_date = df['date'].max()
            df = df[df['date'] == latest_date]
            logger.info(f"Using latest date: {latest_date}")

        # Filter by DTE (closest match) - get ALL contracts for that DTE
        # Find the actual DTE available
        dte_diff = (df['dte'] - dte).abs()
        closest_dte = df.loc[dte_diff.idxmin(), 'dte']

        if closest_dte != dte:
            logger.info(f"Using closest DTE: {closest_dte} (target: {dte})")

        # Keep ALL contracts for that DTE (not just 1 row!)
        df = df[df['dte'] == closest_dte].copy()

        if len(df) == 0:
            raise ValueError(f"No option data found for {symbol} DTE={dte}")

        # Convert to option chain format
        option_chain = []
        for _, row in df.iterrows():
            option_chain.append({
                'strike': row['strike'],
                'right': row['right'],
                'delta': row['delta'],
                'gamma': row['gamma'],
                'theta': row['theta'],
                'vega': row['vega'],
                'iv': row['iv'],
                'bid': row['bid'],
                'ask': row['ask'],
            })

        logger.info(f"Loaded {len(option_chain)} options from Delta Lake")

        # Create delta lookup function
        def get_delta_func(strike: float, right: str) -> float:
            """Get delta from loaded option chain."""
            right_code = 'P' if right.upper() == 'PUT' else 'C'

            for opt in option_chain:
                if opt['strike'] == strike and opt['right'] == right_code:
                    delta = opt['delta']
                    logger.debug(f"Delta lookup: ${strike:.0f} {right} → {delta:.3f}")
                    return delta

            raise ValueError(f"Strike ${strike:.0f} {right} not found in data")

        # Update selector with DTE
        self.selector.days_to_expiration = dte

        # Get average IV for std dev calculation
        avg_iv = df['iv'].mean()
        self.selector.iv = avg_iv if not None else 0.20

        # Get underlying price estimate
        if right.upper() == 'PUT':
            underlying = df[df['right'] == 'P']['strike'].mean()
        else:
            underlying = df[df['right'] == 'C']['strike'].mean()

        # Use binary search to find strike
        strike, delta = self.selector.find_strike_with_delta_binary_search(
            symbol=symbol,
            right=right,
            target_delta=target_delta,
            underlying_price=underlying,
            get_delta_func=get_delta_func
        )

        # Return with metadata
        metadata = {
            'source': 'deltalake',
            'records_scanned': len(option_chain),
            'iterations': self.selector.strike_interval,  # Approximate
            'avg_iv': avg_iv,
            'dte': dte,
        }

        logger.info(f"✓ Found strike ${strike:.0f} with delta {abs(delta):.3f}")

        return strike, delta, metadata

    def find_strike_from_ib_api(
        self,
        symbol: str,
        right: str,
        target_delta: float,
        dte: int,
        ib_connection,
        max_iterations: int = 10
    ) -> Tuple[float, float, dict]:
        """
        Find strike with target delta from IB API (Production).

        This makes targeted API calls to IB instead of fetching entire chain.

        Args:
            symbol: Underlying symbol
            right: 'PUT' or 'CALL'
            target_delta: Target delta
            dte: Days to expiration
            ib_connection: IB connection object
            max_iterations: Maximum search iterations

        Returns:
            Tuple of (strike_price, delta_value, metadata)
        """
        logger.info(f"IB API lookup: {symbol} {right} δ={target_delta:.2f} DTE={dte}")

        # Get underlying price from IB
        # stock = ib_connection.get_stock(symbol)
        # underlying_price = stock.marketPrice()
        underlying_price = 500.0  # TODO: Get from IB

        # Find expiration date
        # expirations = ib_connection.get_expirations(symbol, dte)
        # target_exp = find_best_expiration(expirations, dte)
        target_exp = "20260320"  # TODO: Get from IB

        # Create delta lookup function that queries IB
        def get_delta_func(strike: float, right: str) -> float:
            """Get delta from IB API for specific strike."""
            # This would make a targeted IB API call
            # contract = create_option_contract(symbol, strike, right, target_exp)
            # ticker = ib_connection.reqMktData(contract, '', False)
            # delta = ticker.modelGreeks.delta
            # return delta

            # Placeholder for now
            logger.debug(f"IB API call: ${strike:.0f} {right} (not implemented yet)")
            return 0.25  # Placeholder

        # Use binary search
        strike, delta = self.selector.find_strike_with_delta_binary_search(
            symbol=symbol,
            right=right,
            target_delta=target_delta,
            underlying_price=underlying_price,
            get_delta_func=get_delta_func,
            max_iterations=max_iterations
        )

        metadata = {
            'source': 'ib_api',
            'api_calls': max_iterations,
            'dte': dte,
            'target_exp': target_exp,
        }

        logger.info(f"✓ Found strike ${strike:.0f} with delta {abs(delta):.3f}")

        return strike, delta, metadata


# Convenience function for builders
def find_strike_with_delta(
    source: str = 'deltalake',  # or 'ib_api'
    **kwargs
) -> Tuple[float, float, dict]:
    """
    Convenience function to find strike with target delta.

    Args:
        source: 'deltalake' or 'ib_api'
        **kwargs: Arguments for find_strike_from_deltalake or find_strike_from_ib_api

    Returns:
        Tuple of (strike_price, delta_value, metadata)
    """
    lookup = SmartStrikeLookup()

    if source == 'deltalake':
        return lookup.find_strike_from_deltalake(**kwargs)
    elif source == 'ib_api':
        return lookup.find_strike_from_ib_api(**kwargs)
    else:
        raise ValueError(f"Unknown source: {source}")
