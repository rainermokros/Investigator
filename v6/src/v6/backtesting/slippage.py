"""
Slippage Modeling for Options Backtesting

Provides realistic slippage and commission modeling for options trading.
Implements multiple slippage models from half-spread to IV-adjusted realistic models.

Key features:
- SlippageConfig: Configuration for different slippage models
- SlippageModel: Calculate fill prices with realistic execution costs
- IBKR commission calculation: $0.65 per contract, minimum $1.00

Models:
- half_spread: Pay half the bid-ask spread (default)
- realistic: IV-adjusted slippage with liquidity multiplier
- fixed_bps: Fixed basis points slippage

Reference: .planning/phases/11-backtesting-validation/11-RESEARCH.md Pattern 3
"""

from dataclasses import dataclass
from typing import Literal, Optional
from enum import Enum

from loguru import logger


class SlippageModelType(str, Enum):
    """Available slippage models."""
    HALF_SPREAD = "half_spread"
    REALISTIC = "realistic"
    FIXED_BPS = "fixed_bps"


@dataclass
class SlippageConfig:
    """
    Configuration for slippage modeling.

    Attributes:
        model: Slippage model type (half_spread, realistic, fixed_bps)
        spread_multiplier: Multiplier for bid-ask spread (0.5 = pay half spread)
        volatility_adjustment: Apply IV-based adjustment to slippage
        min_tick: Minimum tick size for rounding ($0.01 for US options)
        fixed_bps: Fixed basis points for fixed_bps model (5 bps default)
        probability_partial_fill: Probability of partial fill (0-1)
        commission_per_contract: Commission per contract ($0.65 for IBKR)
        min_commission: Minimum commission per order ($1.00 for IBKR)
        iv_threshold: IV threshold for increased slippage (default 0.20)
        liquidity_threshold_volume: Volume below which slippage increases
        liquidity_threshold_oi: Open interest below which slippage increases
        liquidity_multiplier: Multiplier for illiquid options (default 1.5x)

    Example:
        config = SlippageConfig(
            model="realistic",
            spread_multiplier=0.5,
            volatility_adjustment=True
        )
        model = SlippageModel(config)
    """
    model: Literal["half_spread", "realistic", "fixed_bps"] = "half_spread"
    spread_multiplier: float = 0.5
    volatility_adjustment: bool = True
    min_tick: float = 0.01
    fixed_bps: float = 5.0
    probability_partial_fill: float = 0.05
    commission_per_contract: float = 0.65
    min_commission: float = 1.0
    iv_threshold: float = 0.20
    liquidity_threshold_volume: int = 100
    liquidity_threshold_oi: int = 1000
    liquidity_multiplier: float = 1.5

    def __post_init__(self):
        """Validate configuration."""
        if not 0 <= self.spread_multiplier <= 1:
            raise ValueError("spread_multiplier must be between 0 and 1")
        if not 0 <= self.probability_partial_fill <= 1:
            raise ValueError("probability_partial_fill must be between 0 and 1")
        if self.fixed_bps < 0:
            raise ValueError("fixed_bps must be non-negative")
        if self.commission_per_contract < 0:
            raise ValueError("commission_per_contract must be non-negative")
        if self.liquidity_multiplier < 1:
            raise ValueError("liquidity_multiplier must be >= 1")


class SlippageModel:
    """
    Model slippage for options trading backtesting.

    For options, slippage depends on:
    - Bid-ask spread (wider for OTM options)
    - Volatility (higher vol = more slippage)
    - Volume/OI (thinly traded = more slippage)
    - Time of day (open/close = more slippage) - not implemented

    Models:
    1. half_spread: Pay half the spread (default, most conservative)
    2. realistic: IV-adjusted + liquidity multiplier
    3. fixed_bps: Fixed basis points slippage

    Commission: IBKR pricing ($0.65/contract, $1.00 minimum)

    Attributes:
        config: SlippageConfig instance

    Example:
        model = SlippageModel()
        fill_price, commission = model.calculate_fill_price(
            side="buy",
            reference_price=2.50,
            bid=2.48,
            ask=2.52,
            iv=0.25,
            volume=500,
            open_interest=2000
        )
        # fill_price = 2.51 (mid + half spread)
        # commission = 1.00 (minimum)
    """

    def __init__(self, config: Optional[SlippageConfig] = None):
        """
        Initialize slippage model.

        Args:
            config: Optional SlippageConfig (uses defaults if not provided)
        """
        self.config = config or SlippageConfig()

    def calculate_fill_price(
        self,
        side: Literal["buy", "sell"],
        reference_price: float,
        bid: float,
        ask: float,
        iv: float = 0.20,
        volume: int = 100,
        open_interest: int = 1000,
        quantity: int = 1,
    ) -> tuple[float, float]:
        """
        Calculate realistic fill price and commission.

        Args:
            side: "buy" or "sell"
            reference_price: Mid price or reference price
            bid: Best bid price
            ask: Best ask price
            iv: Implied volatility (0-1)
            volume: Trading volume
            open_interest: Open interest
            quantity: Number of contracts

        Returns:
            tuple: (fill_price, total_commission)

        Raises:
            ValueError: If side is not "buy" or "sell"
        """
        if side not in ("buy", "sell"):
            raise ValueError(f"Invalid side: {side}. Must be 'buy' or 'sell'")

        spread = ask - bid

        # Calculate base slippage based on model
        if self.config.model == "fixed_bps":
            slippage = self._fixed_bps_slippage(reference_price)
        elif self.config.model == "realistic":
            slippage = self._realistic_slippage(spread, iv, volume, open_interest)
        else:  # half_spread (default)
            slippage = self._half_spread_slippage(spread)

        # Apply slippage (buyers pay more, sellers receive less)
        if side == "buy":
            fill_price = reference_price + slippage
        else:
            fill_price = reference_price - slippage

        # Ensure price is within bid-ask (except realistic model which can exceed)
        if self.config.model != "realistic":
            fill_price = max(bid, min(ask, fill_price))

        # Round to minimum tick
        fill_price = round(fill_price / self.config.min_tick) * self.config.min_tick

        # Calculate commission
        total_commission = self._calculate_commission(quantity)

        logger.debug(
            f"Fill: {side} {quantity} @ {fill_price:.2f} "
            f"(slippage: {slippage:.2f}, commission: ${total_commission:.2f})"
        )

        return fill_price, total_commission

    def _half_spread_slippage(self, spread: float) -> float:
        """Calculate half-spread slippage."""
        return (spread / 2) * self.config.spread_multiplier

    def _fixed_bps_slippage(self, reference_price: float) -> float:
        """Calculate fixed basis points slippage."""
        return reference_price * (self.config.fixed_bps / 10000)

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

        Formula:
            base_slippage = (spread / 2) * spread_multiplier
            iv_multiplier = 1 + max(0, iv - iv_threshold)
            liquidity_multiplier = 1.5 if volume < 100 or oi < 1000 else 1.0
            total_slippage = base_slippage * iv_multiplier * liquidity_multiplier
        """
        base_slippage = (spread / 2) * self.config.spread_multiplier

        # IV adjustment (higher IV = more slippage)
        iv_multiplier = 1.0
        if self.config.volatility_adjustment and iv > self.config.iv_threshold:
            iv_multiplier = 1 + (iv - self.config.iv_threshold)

        # Liquidity adjustment (thinly traded = more slippage)
        liquidity_multiplier = 1.0
        if (volume < self.config.liquidity_threshold_volume or
            open_interest < self.config.liquidity_threshold_oi):
            liquidity_multiplier = self.config.liquidity_multiplier

        return base_slippage * iv_multiplier * liquidity_multiplier

    def _calculate_commission(self, quantity: int) -> float:
        """
        Calculate commission (IBKR pricing).

        For options:
        - $0.65 per contract
        - Minimum $1.00 per order

        Args:
            quantity: Number of contracts

        Returns:
            Total commission
        """
        per_contract = self.config.commission_per_contract
        total = per_contract * quantity
        return max(self.config.min_commission, total)

    def estimate_total_cost(
        self,
        entry_price: float,
        exit_price: float,
        quantity: int,
        bid: float,
        ask: float,
        iv: float = 0.20,
        volume: int = 100,
        open_interest: int = 1000,
    ) -> dict:
        """
        Estimate total trading cost for a round trip.

        Args:
            entry_price: Expected entry price (mid)
            exit_price: Expected exit price (mid)
            quantity: Number of contracts
            bid: Current bid (for entry)
            ask: Current ask (for entry)
            iv: Implied volatility
            volume: Trading volume
            open_interest: Open interest

        Returns:
            dict with:
                - entry_fill: Expected entry fill price
                - exit_fill: Expected exit fill price
                - entry_slippage: Entry slippage
                - exit_slippage: Exit slippage
                - total_commission: Round-trip commission
                - total_cost: Total cost (slippage + commission)
        """
        # Entry (buy to open)
        entry_fill, entry_comm = self.calculate_fill_price(
            side="buy",
            reference_price=entry_price,
            bid=bid,
            ask=ask,
            iv=iv,
            volume=volume,
            open_interest=open_interest,
            quantity=quantity,
        )
        entry_slippage = entry_fill - entry_price

        # Exit (sell to close) - assume same spread for estimation
        exit_fill, exit_comm = self.calculate_fill_price(
            side="sell",
            reference_price=exit_price,
            bid=bid,
            ask=ask,
            iv=iv,
            volume=volume,
            open_interest=open_interest,
            quantity=quantity,
        )
        exit_slippage = exit_price - exit_fill

        total_commission = entry_comm + exit_comm
        total_slippage = entry_slippage + exit_slippage
        total_cost = total_slippage * quantity + total_commission

        return {
            "entry_fill": entry_fill,
            "exit_fill": exit_fill,
            "entry_slippage": entry_slippage,
            "exit_slippage": exit_slippage,
            "total_commission": total_commission,
            "total_cost": total_cost,
            "cost_per_contract": total_cost / quantity,
        }


def calculate_expected_slippage(
    bid: float,
    ask: float,
    iv: float = 0.20,
    model: SlippageModelType = SlippageModelType.HALF_SPREAD,
) -> float:
    """
    Quick helper to calculate expected slippage for an option.

    Args:
        bid: Best bid
        ask: Best ask
        iv: Implied volatility
        model: Slippage model to use

    Returns:
        Expected slippage amount (half spread for default model)

    Example:
        slippage = calculate_expected_slippage(bid=2.48, ask=2.52, iv=0.25)
        # Returns 0.02 (half of 0.04 spread)
    """
    config = SlippageConfig(model=model.value)
    slippage_model = SlippageModel(config)

    spread = ask - bid
    if model == SlippageModelType.REALISTIC:
        return slippage_model._realistic_slippage(spread, iv, 100, 1000)
    elif model == SlippageModelType.FIXED_BPS:
        mid = (bid + ask) / 2
        return slippage_model._fixed_bps_slippage(mid)
    else:  # HALF_SPREAD
        return slippage_model._half_spread_slippage(spread)
