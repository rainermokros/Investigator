#!/usr/bin/env python3
"""
V3 Limit Order Walker

Implements smart limit order walking to improve fill rates.
Gradually moves limit price toward mid/market if initial order doesn't fill.

Features:
- Start at bid/ask (conservative)
- Walk toward mid if no fill
- Configurable walk intervals and max attempts
- Cancellation on timeout
- Fill rate tracking

Usage:
    from v3.limit_order_walker import LimitOrderWalker

    walker = LimitOrderWalker(ib)
    fill_price = await walker.walk_order(
        contract=option_contract,
        action='SELL',
        quantity=1,
        initial_price=bid_price,
        target_price=mid_price
    )
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Dict, Tuple
from enum import Enum

try:
    from ib_async import IB, Order, LimitOrder
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False
    logging.warning("ib_async not available")

logger = logging.getLogger(__name__)


class WalkStrategy(Enum):
    """Order walking strategies."""
    CONSERVATIVE = "conservative"  # Start at bid, walk slowly
    MODERATE = "moderate"         # Start near bid, walk steadily
    AGGRESSIVE = "aggressive"     # Start near mid, quick fills


class LimitOrderWalker:
    """
    Walks limit orders to improve fill rates.

    Strategy: Start conservatively, move toward market if no fill.
    """

    def __init__(
        self,
        ib,
        strategy: WalkStrategy = WalkStrategy.MODERATE,
        max_wait_seconds: int = 300,          # 5 minutes total
        walk_interval_seconds: int = 30,       # Check every 30 seconds
        max_walks: int = 5,                   # Maximum price adjustments
        walk_increment_pct: float = 0.20,     # Move 20% toward mid each walk
        min_fill_pct: float = 0.50,           # Minimum fill % to accept
        allow_partial_fills: bool = False     # Accept partial fills?
    ):
        """
        Initialize limit order walker.

        Args:
            ib: IB connection object
            strategy: Walking strategy (conservative/moderate/aggressive)
            max_wait_seconds: Maximum time to wait for fill
            walk_interval_seconds: Time between walk attempts
            max_walks: Maximum number of price adjustments
            walk_increment_pct: Percentage to move toward mid each walk
            min_fill_pct: Minimum fill % to accept (if partial fills allowed)
            allow_partial_fills: Whether to accept partial fills
        """
        if not IB_AVAILABLE:
            raise ImportError("ib_async required")

        self.ib = ib
        self.strategy = strategy
        self.max_wait_seconds = max_wait_seconds
        self.walk_interval_seconds = walk_interval_seconds
        self.max_walks = max_walks
        self.walk_increment_pct = walk_increment_pct
        self.min_fill_pct = min_fill_pct
        self.allow_partial_fills = allow_partial_fills

        # Fill rate tracking
        self.fill_stats = {
            'total_attempts': 0,
            'successful_fills': 0,
            'partial_fills': 0,
            'no_fills': 0,
            'avg_walks_to_fill': 0.0,
            'avg_fill_price_pct': 0.0  # Of mid
        }

    def calculate_initial_price(
        self,
        bid: float,
        ask: float,
        action: str
    ) -> float:
        """
        Calculate initial limit price based on strategy.

        Args:
            bid: Bid price
            ask: Ask price
            action: 'BUY' or 'SELL'

        Returns:
            Initial limit price
        """
        mid = (bid + ask) / 2.0
        spread = ask - bid

        if action == 'SELL':
            # Selling: Start at bid or slightly above
            if self.strategy == WalkStrategy.CONSERVATIVE:
                return bid  # Most conservative
            elif self.strategy == WalkStrategy.MODERATE:
                return bid + (spread * 0.25)  # 25% into spread
            else:  # AGGRESSIVE
                return bid + (spread * 0.50)  # 50% into spread
        else:  # BUY
            # Buying: Start at ask or slightly below
            if self.strategy == WalkStrategy.CONSERVATIVE:
                return ask  # Most conservative
            elif self.strategy == WalkStrategy.MODERATE:
                return ask - (spread * 0.25)  # 25% into spread
            else:  # AGGRESSIVE
                return ask - (spread * 0.50)  # 50% into spread

    def calculate_walk_price(
        self,
        current_price: float,
        target_price: float,
        action: str,
        walk_number: int
    ) -> float:
        """
        Calculate next price to walk to.

        Args:
            current_price: Current limit price
            target_price: Target price (usually mid)
            action: 'BUY' or 'SELL'
            walk_number: Which walk number (1-based)

        Returns:
            New limit price
        """
        # Calculate distance to target
        if action == 'SELL':
            distance = target_price - current_price
        else:  # BUY
            distance = current_price - target_price

        # Walk increment (increases with each walk)
        increment = distance * self.walk_increment_pct * (1 + walk_number * 0.2)

        # Move toward target
        if action == 'SELL':
            new_price = current_price + min(increment, distance)
        else:  # BUY
            new_price = current_price - min(increment, distance)

        return new_price

    async def walk_order(
        self,
        contract,
        action: str,
        quantity: int,
        bid: float,
        ask: float,
        timeout: int = None
    ) -> Tuple[bool, float, str]:
        """
        Walk limit order to achieve fill.

        Args:
            contract: IB contract object
            action: 'BUY' or 'SELL'
            quantity: Number of contracts
            bid: Current bid price
            ask: Current ask price
            timeout: Override max wait seconds

        Returns:
            (filled, fill_price, status_message) tuple
        """
        timeout = timeout or self.max_wait_seconds
        mid = (bid + ask) / 2.0

        # Calculate initial price
        initial_price = self.calculate_initial_price(bid, ask, action)

        logger.info(
            f"Starting order walk: {action} {quantity} {contract.symbol} @ ${initial_price:.2f} "
            f"(bid: ${bid:.2f}, ask: ${ask:.2f}, mid: ${mid:.2f})"
        )

        self.fill_stats['total_attempts'] += 1

        # Place initial order
        order = LimitOrder(action, quantity, initial_price)
        trade = self.ib.placeOrder(contract, order)

        walk_count = 0
        start_time = datetime.now()

        try:
            while walk_count <= self.max_walks:
                # Wait for fill or timeout
                elapsed = (datetime.now() - start_time).total_seconds()
                remaining_time = min(self.walk_interval_seconds, timeout - elapsed)

                if remaining_time <= 0:
                    logger.warning(f"Order walk timeout after {elapsed:.0f}s")
                    break

                # Wait for next check
                await asyncio.sleep(remaining_time)

                # Check order status
                if self._is_order_filled(trade):
                    fill_price = self._get_fill_price(trade)
                    logger.info(f"✓ Order filled at ${fill_price:.2f} after {walk_count} walks")
                    self.fill_stats['successful_fills'] += 1
                    self.fill_stats['avg_walks_to_fill'] = (
                        (self.fill_stats['avg_walks_to_fill'] * (self.fill_stats['successful_fills'] - 1) + walk_count) /
                        self.fill_stats['successful_fills']
                    )
                    self.fill_stats['avg_fill_price_pct'] = (
                        self.fill_stats['avg_fill_price_pct'] * (self.fill_stats['successful_fills'] - 1) +
                        (fill_price / mid)
                    ) / self.fill_stats['successful_fills']
                    return True, fill_price, f"Filled after {walk_count} walks at ${fill_price:.2f}"

                # Check for partial fill
                if self.allow_partial_fills and self._has_partial_fill(trade):
                    fill_price = self._get_fill_price(trade)
                    filled_qty = self._get_filled_quantity(trade)
                    fill_pct = filled_qty / quantity

                    if fill_pct >= self.min_fill_pct:
                        logger.info(
                            f"✓ Partial fill accepted: {filled_qty}/{quantity} ({fill_pct:.1%}) "
                            f"at ${fill_price:.2f}"
                        )
                        self.fill_stats['partial_fills'] += 1
                        return True, fill_price, f"Partial fill {filled_qty}/{quantity} at ${fill_price:.2f}"

                # Not filled - walk price
                if walk_count < self.max_walks:
                    # Cancel current order
                    self.ib.cancelOrder(order)
                    await asyncio.sleep(1)  # Wait for cancellation

                    # Calculate new price
                    walk_count += 1
                    new_price = self.calculate_walk_price(initial_price, mid, action, walk_count)

                    logger.info(
                        f"Walk #{walk_count}: Moving ${initial_price:.2f} → ${new_price:.2f} "
                        f"(target: ${mid:.2f})"
                    )

                    # Place new order
                    order = LimitOrder(action, quantity, new_price)
                    trade = self.ib.placeOrder(contract, order)

                    initial_price = new_price

            # No fill after all attempts
            logger.warning(f"✗ Order not filled after {walk_count} walks")
            self.fill_stats['no_fills'] += 1

            # Cancel final order
            self.ib.cancelOrder(order)

            return False, 0.0, f"No fill after {walk_count} walks"

        except Exception as e:
            logger.error(f"Error during order walk: {e}")
            # Try to cancel order
            try:
                self.ib.cancelOrder(order)
            except:
                pass

            return False, 0.0, f"Error: {str(e)}"

    def _is_order_filled(self, trade) -> bool:
        """Check if order is completely filled."""
        return trade.orderStatus.status == 'Filled'

    def _has_partial_fill(self, trade) -> bool:
        """Check if order has partial fill."""
        return (
            trade.orderStatus.status == 'Submitted' and
            trade.orderStatus.filled > 0
        )

    def _get_fill_price(self, trade) -> float:
        """Get fill price from trade."""
        if trade.orderStatus.filled > 0 and trade.log:
            # Get last fill price
            return float(trade.log[-1].execution.price)
        return 0.0

    def _get_filled_quantity(self, trade) -> int:
        """Get filled quantity from trade."""
        return trade.orderStatus.filled

    def get_fill_rate(self) -> float:
        """Calculate overall fill rate."""
        total = self.fill_stats['total_attempts']
        if total == 0:
            return 0.0

        return (self.fill_stats['successful_fills'] + self.fill_stats['partial_fills']) / total

    def print_fill_stats(self):
        """Print fill statistics."""
        print("\n" + "=" * 70)
        print("LIMIT ORDER WALK STATISTICS".center(70))
        print("=" * 70)

        total = self.fill_stats['total_attempts']

        if total == 0:
            print("\nNo order walk attempts yet")
            print("=" * 70)
            return

        print(f"\nTotal Attempts: {total}")
        print(f"Successful Fills: {self.fill_stats['successful_fills']} ({self.fill_stats['successful_fills']/total:.1%})")
        print(f"Partial Fills: {self.fill_stats['partial_fills']} ({self.fill_stats['partial_fills']/total:.1%})")
        print(f"No Fills: {self.fill_stats['no_fills']} ({self.fill_stats['no_fills']/total:.1%})")

        if self.fill_stats['successful_fills'] > 0:
            print(f"\nAvg Walks to Fill: {self.fill_stats['avg_walks_to_fill']:.1f}")
            print(f"Avg Fill Price vs Mid: {self.fill_stats['avg_fill_price_pct']:.1%}")

        print("\n" + "=" * 70)


# Convenience functions

async def walk_limit_order(
    ib,
    contract,
    action: str,
    quantity: int,
    bid: float,
    ask: float,
    strategy: str = 'moderate'
) -> Tuple[bool, float, str]:
    """
    Walk limit order to achieve fill.

    Args:
        ib: IB connection
        contract: Option contract
        action: 'BUY' or 'SELL'
        quantity: Number of contracts
        bid: Bid price
        ask: Ask price
        strategy: 'conservative', 'moderate', or 'aggressive'

    Returns:
        (filled, fill_price, message) tuple
    """
    strategy_enum = WalkStrategy(strategy.lower())
    walker = LimitOrderWalker(ib, strategy=strategy_enum)
    return await walker.walk_order(contract, action, quantity, bid, ask)


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # Since we can't actually test without IB connection, show usage
    print("Limit Order Walker")
    print("=" * 70)
    print("\nThis module requires an active IB connection to test.")
    print("\nUsage Example:")
    print("""
    from ib_async import IB, Stock
    from v3.limit_order_walker import LimitOrderWalker

    # Connect to IB
    ib = IB()
    await ib.connectAsync('127.0.0.1', 4002, clientId=1)

    # Create walker
    walker = LimitOrderWalker(ib, strategy='moderate')

    # Walk order
    contract = Option('SPY', '20251220', 450, 'P', 'SMART')
    filled, fill_price, message = await walker.walk_order(
        contract=contract,
        action='SELL',
        quantity=1,
        bid=1.50,
        ask=1.60
    )

    if filled:
        print(f"✓ Filled at ${fill_price:.2f}")
    else:
        print(f"✗ {message}")

    # View statistics
    walker.print_fill_stats()
    """)

    print("\nStrategies:")
    print("  - conservative: Start at bid/ask, walk slowly (best price, lower fill rate)")
    print("  - moderate:     Start near bid/ask, walk steadily (balanced)")
    print("  - aggressive:   Start near mid, quick fills (higher price, high fill rate)")

    print("\nConfiguration:")
    print("  max_wait_seconds: 300       # Total time to wait")
    print("  walk_interval_seconds: 30   # Time between walks")
    print("  max_walks: 5                # Maximum price adjustments")
    print("  walk_increment_pct: 0.20    # Move 20% toward mid each walk")

    print("\n" + "=" * 70)
