"""
V4 Option Chain Management

Manages and filters option chains for trading.
Provides utilities for finding strikes, expirations, and analyzing option data.

This module only handles data management - no trading logic.

Usage:
    from v4.data.option_chain import OptionChain
    from v4.config import load_config

    config = load_config()
    chain = OptionChain(config)
    puts = chain.get_puts('SPY', target_dte=45)
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import pandas as pd

from v4.utils.logging_setup import get_logger
from v4.utils.errors import DataError
from v4.utils.validators import validate_strike, validate_dte, validate_symbol
from v4.utils.calculations import calculate_dte
from v4.config import Config


@dataclass
class OptionContract:
    """
    Represents a single option contract.

    Attributes:
        symbol: Underlying symbol
        option_type: 'CALL' or 'PUT'
        strike: Strike price
        expiration: Expiration date (YYYYMMDD format)
        dte: Days to expiration
        bid: Bid price
        ask: Ask price
        last: Last trade price
        volume: Trading volume
        open_interest: Open interest
        implied_vol: Implied volatility
        delta: Delta value
        gamma: Gamma value
        theta: Theta value
        vega: Vega value
    """

    symbol: str
    option_type: str
    strike: float
    expiration: str
    dte: int
    bid: float = 0.0
    ask: float = 0.0
    last: float = 0.0
    volume: int = 0
    open_interest: int = 0
    implied_vol: float = 0.0
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0

    @property
    def mid_price(self) -> float:
        """Midpoint of bid and ask."""
        if self.bid > 0 and self.ask > 0:
            return (self.bid + self.ask) / 2
        return self.last if self.last > 0 else 0.0

    @property
    def liquidity_score(self) -> float:
        """
        Calculate liquidity score based on volume and open interest.

        Returns:
            Liquidity score (higher is more liquid)
        """
        return (self.volume * 1.0) + (self.open_interest * 0.5)

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            'symbol': self.symbol,
            'option_type': self.option_type,
            'strike': self.strike,
            'expiration': self.expiration,
            'dte': self.dte,
            'bid': self.bid,
            'ask': self.ask,
            'last': self.last,
            'mid_price': self.mid_price,
            'volume': self.volume,
            'open_interest': self.open_interest,
            'implied_vol': self.implied_vol,
            'delta': self.delta,
            'gamma': self.gamma,
            'theta': self.theta,
            'vega': self.vega,
            'liquidity_score': self.liquidity_score
        }


class OptionChain:
    """
    Manages option chain data for trading.

    Provides filtering and analysis capabilities for option chains.
    """

    def __init__(self, config: Config):
        """
        Initialize option chain manager.

        Args:
            config: V4 configuration object
        """
        self.config = config
        self.logger = get_logger(__name__)
        self.chains: Dict[str, List[OptionContract]] = {}

        self.logger.info("OptionChain initialized")

    def load_chain(
        self,
        symbol: str,
        contracts: List[Dict],
        force_refresh: bool = False
    ) -> List[OptionContract]:
        """
        Load option chain data.

        Args:
            symbol: Underlying symbol
            contracts: List of contract dictionaries
            force_refresh: Force refresh even if cached

        Returns:
            List of OptionContract objects

        Example:
            >>> contracts_data = fetch_option_chain_from_ib('SPY')
            >>> chain = option_chain.load_chain('SPY', contracts_data)
        """
        # Validate symbol
        is_valid, error = validate_symbol(symbol)
        if not is_valid:
            raise DataError(f"Invalid symbol: {error}")

        # Check cache
        if not force_refresh and symbol in self.chains:
            self.logger.debug(f"Using cached chain for {symbol}")
            return self.chains[symbol]

        # Parse contracts
        option_contracts = []
        for contract_data in contracts:
            try:
                contract = OptionContract(
                    symbol=symbol,
                    option_type=contract_data.get('option_type', 'PUT'),
                    strike=contract_data.get('strike', 0.0),
                    expiration=contract_data.get('expiration', ''),
                    dte=contract_data.get('dte', 0),
                    bid=contract_data.get('bid', 0.0),
                    ask=contract_data.get('ask', 0.0),
                    last=contract_data.get('last', 0.0),
                    volume=contract_data.get('volume', 0),
                    open_interest=contract_data.get('open_interest', 0),
                    implied_vol=contract_data.get('implied_vol', 0.0),
                    delta=contract_data.get('delta', 0.0),
                    gamma=contract_data.get('gamma', 0.0),
                    theta=contract_data.get('theta', 0.0),
                    vega=contract_data.get('vega', 0.0)
                )
                option_contracts.append(contract)
            except Exception as e:
                self.logger.warning(f"Error parsing contract: {e}")
                continue

        self.chains[symbol] = option_contracts
        self.logger.info(f"Loaded {len(option_contracts)} contracts for {symbol}")

        return option_contracts

    def get_puts(
        self,
        symbol: str,
        min_dte: Optional[int] = None,
        max_dte: Optional[int] = None,
        min_strike: Optional[float] = None,
        max_strike: Optional[float] = None
    ) -> List[OptionContract]:
        """
        Get put options matching criteria.

        Args:
            symbol: Underlying symbol
            min_dte: Minimum days to expiration
            max_dte: Maximum days to expiration
            min_strike: Minimum strike price
            max_strike: Maximum strike price

        Returns:
            List of put contracts

        Example:
            >>> puts = chain.get_puts('SPY', min_dte=40, max_dte=50)
            >>> print(len(puts))
            45
        """
        if symbol not in self.chains:
            self.logger.warning(f"No chain loaded for {symbol}")
            return []

        contracts = self.chains[symbol]

        # Use config defaults if not specified
        if min_dte is None:
            min_dte = self.config.strategy.dte_min
        if max_dte is None:
            max_dte = self.config.strategy.dte_max

        puts = []
        for contract in contracts:
            if contract.option_type != 'PUT':
                continue

            # Filter by DTE
            if contract.dte < min_dte or contract.dte > max_dte:
                continue

            # Filter by strike
            if min_strike and contract.strike < min_strike:
                continue
            if max_strike and contract.strike > max_strike:
                continue

            puts.append(contract)

        self.logger.debug(f"Found {len(puts)} puts matching criteria")
        return puts

    def get_calls(
        self,
        symbol: str,
        min_dte: Optional[int] = None,
        max_dte: Optional[int] = None,
        min_strike: Optional[float] = None,
        max_strike: Optional[float] = None
    ) -> List[OptionContract]:
        """
        Get call options matching criteria.

        Args:
            symbol: Underlying symbol
            min_dte: Minimum days to expiration
            max_dte: Maximum days to expiration
            min_strike: Minimum strike price
            max_strike: Maximum strike price

        Returns:
            List of call contracts
        """
        if symbol not in self.chains:
            self.logger.warning(f"No chain loaded for {symbol}")
            return []

        contracts = self.chains[symbol]

        calls = []
        for contract in contracts:
            if contract.option_type != 'CALL':
                continue

            # Filter by DTE
            if min_dte and contract.dte < min_dte:
                continue
            if max_dte and contract.dte > max_dte:
                continue

            # Filter by strike
            if min_strike and contract.strike < min_strike:
                continue
            if max_strike and contract.strike > max_strike:
                continue

            calls.append(contract)

        self.logger.debug(f"Found {len(calls)} calls matching criteria")
        return calls

    def find_strike_by_delta(
        self,
        symbol: str,
        target_delta: float,
        option_type: str = 'PUT',
        tolerance: float = 0.05
    ) -> Optional[OptionContract]:
        """
        Find option with delta closest to target.

        Args:
            symbol: Underlying symbol
            target_delta: Target delta value (absolute for puts)
            option_type: 'PUT' or 'CALL'
            tolerance: Acceptable delta tolerance

        Returns:
            OptionContract or None if not found

        Example:
            >>> contract = chain.find_strike_by_delta('SPY', -0.30, 'PUT')
            >>> print(contract.strike)
            450.0
        """
        if symbol not in self.chains:
            return None

        contracts = [c for c in self.chains[symbol] if c.option_type == option_type]

        if not contracts:
            return None

        # Find contract with closest delta
        best_contract = None
        best_delta_diff = float('inf')

        for contract in contracts:
            delta_diff = abs(contract.delta - target_delta)

            if delta_diff < best_delta_diff:
                best_delta_diff = delta_diff
                best_contract = contract

        # Check if within tolerance
        if best_delta_diff <= tolerance:
            self.logger.debug(
                f"Found strike {best_contract.strike} "
                f"with delta {best_contract.delta:.3f} "
                f"(target: {target_delta:.3f})"
            )
            return best_contract

        self.logger.warning(
            f"No strike found within delta tolerance. "
            f"Closest: {best_contract.delta:.3f} (target: {target_delta:.3f})"
        )
        return best_contract

    def get_available_expirations(self, symbol: str) -> List[Tuple[str, int]]:
        """
        Get list of available expiration dates.

        Args:
            symbol: Underlying symbol

        Returns:
            List of (expiration_date, dte) tuples, sorted by DTE

        Example:
            >>> expirations = chain.get_available_expirations('SPY')
            >>> print(expirations[:3])
            [('20250131', 20), ('20250207', 27), ('20250214', 34)]
        """
        if symbol not in self.chains:
            return []

        # Get unique expirations
        expirations = {}
        for contract in self.chains[symbol]:
            if contract.expiration not in expirations:
                expirations[contract.expiration] = contract.dte

        # Sort by DTE
        sorted_expirations = sorted(expirations.items(), key=lambda x: x[1])

        return sorted_expirations

    def find_expiration_by_dte(
        self,
        symbol: str,
        target_dte: int,
        tolerance: int = 5
    ) -> Optional[str]:
        """
        Find expiration date closest to target DTE.

        Args:
            symbol: Underlying symbol
            target_dte: Target days to expiration
            tolerance: Acceptable DTE tolerance

        Returns:
            Expiration date string (YYYYMMDD) or None

        Example:
            >>> expiry = chain.find_expiration_by_dte('SPY', 45)
            >>> print(expiry)
            '20250228'
        """
        expirations = self.get_available_expirations(symbol)

        if not expirations:
            return None

        # Find closest DTE
        best_expiry = None
        best_dte_diff = float('inf')

        for expiry, dte in expirations:
            dte_diff = abs(dte - target_dte)

            if dte_diff < best_dte_diff:
                best_dte_diff = dte_diff
                best_expiry = expiry

        # Check if within tolerance
        if best_dte_diff <= tolerance:
            self.logger.debug(
                f"Found expiration {best_expiry} "
                f"with DTE {expirations[best_expiry]} "
                f"(target: {target_dte}, diff: {best_dte_diff})"
            )
            return best_expiry

        self.logger.warning(
            f"No expiration found within DTE tolerance. "
            f"Closest: {expirations[best_expiry]} (target: {target_dte})"
        )
        return best_expiry

    def filter_by_liquidity(
        self,
        contracts: List[OptionContract],
        min_volume: int = 10,
        min_open_interest: int = 100
    ) -> List[OptionContract]:
        """
        Filter contracts by liquidity criteria.

        Args:
            contracts: List of option contracts
            min_volume: Minimum volume
            min_open_interest: Minimum open interest

        Returns:
            Filtered list of contracts

        Example:
            >>> liquid = chain.filter_by_liquidity(puts, min_volume=50)
            >>> print(len(liquid))
            12
        """
        filtered = [
            c for c in contracts
            if c.volume >= min_volume and c.open_interest >= min_open_interest
        ]

        self.logger.debug(
            f"Filtered {len(contracts)} contracts by liquidity -> {len(filtered)}"
        )

        return filtered

    def sort_by_liquidity(
        self,
        contracts: List[OptionContract],
        descending: bool = True
    ) -> List[OptionContract]:
        """
        Sort contracts by liquidity score.

        Args:
            contracts: List of option contracts
            descending: Sort order (True = most liquid first)

        Returns:
            Sorted list of contracts
        """
        return sorted(
            contracts,
            key=lambda c: c.liquidity_score,
            reverse=descending
        )

    def get_spread_width(self, contract: OptionContract) -> float:
        """
        Calculate bid-ask spread width.

        Args:
            contract: Option contract

        Returns:
            Spread width in dollars
        """
        if contract.bid > 0 and contract.ask > 0:
            return contract.ask - contract.bid
        return 0.0

    def get_spread_percent(
        self,
        contract: OptionContract
    ) -> float:
        """
        Calculate bid-ask spread as percentage of mid price.

        Args:
            contract: Option contract

        Returns:
            Spread percentage
        """
        mid = contract.mid_price
        if mid > 0:
            spread = self.get_spread_width(contract)
            return (spread / mid) * 100
        return 0.0

    def to_dataframe(self, symbol: str) -> Optional[pd.DataFrame]:
        """
        Convert option chain to pandas DataFrame.

        Args:
            symbol: Underlying symbol

        Returns:
            DataFrame with option chain data or None
        """
        if symbol not in self.chains:
            return None

        contracts = self.chains[symbol]
        data = [c.to_dict() for c in contracts]

        return pd.DataFrame(data)

    def clear_cache(self, symbol: Optional[str] = None) -> None:
        """
        Clear cached option chain data.

        Args:
            symbol: Specific symbol to clear, or None to clear all
        """
        if symbol:
            if symbol in self.chains:
                del self.chains[symbol]
                self.logger.info(f"Cleared chain cache for {symbol}")
        else:
            self.chains.clear()
            self.logger.info("Cleared all chain caches")
