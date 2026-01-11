#!/usr/bin/env python3
"""
V3 Combo Order Executor

Executes multi-leg option spreads as atomic combo orders.
Ensures all legs fill together or none at all.

Features:
- Iron Condor combo execution
- Vertical spread combo execution
- Atomic fill (all-or-nothing)
- Partial fill handling
- Net credit/debit calculation

Usage:
    from v3.combo_executor import ComboOrderExecutor

    executor = ComboOrderExecutor(ib)
    success, fill_price = await executor.execute_iron_condor(legs_data)
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Optional, Tuple

try:
    from ib_async import IB, Order, ComboLeg, Contract
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False
    logging.warning("ib_async not available")

logger = logging.getLogger(__name__)


class ComboOrderExecutor:
    """
    Executes multi-leg combo orders atomically.

    Ensures all legs fill together or none at all.
    """

    def __init__(
        self,
        ib,
        max_wait_seconds: int = 60,
        min_fill_pct: float = 1.0,  # Require 100% fill by default
        use_market_order: bool = False  # Use limit orders by default
    ):
        """
        Initialize combo order executor.

        Args:
            ib: IB connection object
            max_wait_seconds: Maximum time to wait for fill
            min_fill_pct: Minimum fill % to accept (1.0 = all-or-nothing)
            use_market_order: Whether to use market orders (faster, more slippage)
        """
        if not IB_AVAILABLE:
            raise ImportError("ib_async required")

        self.ib = ib
        self.max_wait_seconds = max_wait_seconds
        self.min_fill_pct = min_fill_pct
        self.use_market_order = use_market_order

        # Execution stats
        self.execution_stats = {
            'total_combos': 0,
            'successful_fills': 0,
            'partial_fills': 0,
            'no_fills': 0,
            'avg_fill_time_seconds': 0.0
        }

    def create_iron_condor_legs(
        self,
        put_short_contract,
        put_long_contract,
        call_short_contract,
        call_long_contract,
        quantity: int = 1
    ) -> List[ComboLeg]:
        """
        Create combo legs for iron condor.

        Args:
            put_short_contract: Short put contract
            put_long_contract: Long put contract
            call_short_contract: Short call contract
            call_long_contract: Long call contract
            quantity: Number of spreads

        Returns:
            List of ComboLeg objects
        """
        legs = [
            ComboLeg(
                conId=put_short_contract.conId,
                ratio=quantity,
                action='SELL',
                exchange=put_short_contract.exchange
            ),
            ComboLeg(
                conId=put_long_contract.conId,
                ratio=quantity,
                action='BUY',
                exchange=put_long_contract.exchange
            ),
            ComboLeg(
                conId=call_short_contract.conId,
                ratio=quantity,
                action='SELL',
                exchange=call_short_contract.exchange
            ),
            ComboLeg(
                conId=call_long_contract.conId,
                ratio=quantity,
                action='BUY',
                exchange=call_long_contract.exchange
            )
        ]

        return legs

    def create_vertical_spread_legs(
        self,
        short_contract,
        long_contract,
        quantity: int = 1,
        spread_type: str = 'credit'  # 'credit' or 'debit'
    ) -> List[ComboLeg]:
        """
        Create combo legs for vertical spread.

        Args:
            short_contract: Short option contract
            long_contract: Long option contract
            quantity: Number of spreads
            spread_type: 'credit' or 'debit'

        Returns:
            List of ComboLeg objects
        """
        if spread_type == 'credit':
            # Credit spread: sell OTM, buy further OTM
            legs = [
                ComboLeg(
                    conId=short_contract.conId,
                    ratio=quantity,
                    action='SELL',
                    exchange=short_contract.exchange
                ),
                ComboLeg(
                    conId=long_contract.conId,
                    ratio=quantity,
                    action='BUY',
                    exchange=long_contract.exchange
                )
            ]
        else:
            # Debit spread: buy ITM, sell further ITM
            legs = [
                ComboLeg(
                    conId=long_contract.conId,
                    ratio=quantity,
                    action='BUY',
                    exchange=long_contract.exchange
                ),
                ComboLeg(
                    conId=short_contract.conId,
                    ratio=quantity,
                    action='SELL',
                    exchange=short_contract.exchange
                )
            ]

        return legs

    def create_combo_contract(
        self,
        symbol: str,
        legs: List[ComboLeg]
    ) -> Contract:
        """
        Create combo contract object.

        Args:
            symbol: Underlying symbol
            legs: List of ComboLeg objects

        Returns:
            Contract object for combo
        """
        contract = Contract()
        contract.symbol = symbol
        contract.secType = 'BAG'
        contract.exchange = 'SMART'
        contract.currency = 'USD'
        contract.comboLegs = legs

        return contract

    async def execute_combo_order(
        self,
        combo_contract: Contract,
        action: str,
        quantity: int,
        limit_price: float = None,
        net_credit: bool = True
    ) -> Tuple[bool, float, str]:
        """
        Execute combo order atomically.

        Args:
            combo_contract: Combo contract object
            action: 'BUY' or 'SELL'
            quantity: Number of combos
            limit_price: Limit price (None for market order)
            net_credit: True for credit spread, False for debit

        Returns:
            (filled, fill_price, status_message) tuple
        """
        start_time = datetime.now()
        self.execution_stats['total_combos'] += 1

        try:
            # Create order
            if self.use_market_order or limit_price is None:
                order = Order()
                order.orderType = 'MKT'
                order.action = action
                order.totalQuantity = quantity
            else:
                from ib_async import LimitOrder
                order = LimitOrder(action, quantity, limit_price)

            logger.info(
                f"Placing combo order: {action} {quantity} {combo_contract.symbol} "
                f"@ ${limit_price if limit_price else 'MKT'}"
            )

            # Place order
            trade = self.ib.placeOrder(combo_contract, order)

            # Wait for fill
            elapsed = 0
            while elapsed < self.max_wait_seconds:
                await asyncio.sleep(1)
                elapsed = (datetime.now() - start_time).total_seconds()

                # Check order status
                status = trade.orderStatus.status

                if status == 'Filled':
                    fill_price = self._get_combo_fill_price(trade)
                    fill_time = (datetime.now() - start_time).total_seconds()

                    logger.info(f"✓ Combo order filled at ${fill_price:.2f} in {fill_time:.1f}s")

                    # Update stats
                    self.execution_stats['successful_fills'] += 1
                    self.execution_stats['avg_fill_time_seconds'] = (
                        (self.execution_stats['avg_fill_time_seconds'] *
                         (self.execution_stats['successful_fills'] - 1) + fill_time) /
                        self.execution_stats['successful_fills']
                    )

                    return True, fill_price, f"Filled at ${fill_price:.2f}"

                elif status == 'Cancelled':
                    logger.warning("Combo order cancelled")
                    self.execution_stats['no_fills'] += 1
                    return False, 0.0, "Order cancelled"

                # Check partial fill
                filled_qty = trade.orderStatus.filled
                if filled_qty > 0 and filled_qty < quantity:
                    fill_pct = filled_qty / quantity

                    if fill_pct >= self.min_fill_pct:
                        fill_price = self._get_combo_fill_price(trade)
                        logger.info(
                            f"✓ Partial fill accepted: {filled_qty}/{quantity} ({fill_pct:.1%}) "
                            f"at ${fill_price:.2f}"
                        )

                        self.execution_stats['partial_fills'] += 1

                        return True, fill_price, f"Partial fill {filled_qty}/{quantity} at ${fill_price:.2f}"

            # Timeout
            logger.warning(f"✗ Combo order timeout after {elapsed:.1f}s")

            # Cancel order
            self.ib.cancelOrder(order)
            self.execution_stats['no_fills'] += 1

            return False, 0.0, f"Timeout after {elapsed:.1f}s"

        except Exception as e:
            logger.error(f"Error executing combo order: {e}")
            self.execution_stats['no_fills'] += 1
            return False, 0.0, f"Error: {str(e)}"

    async def execute_iron_condor(
        self,
        symbol: str,
        put_strike: float,
        put_long_strike: float,
        call_strike: float,
        call_long_strike: float,
        expiry: str,
        quantity: int = 1,
        target_credit: float = None
    ) -> Tuple[bool, float, str]:
        """
        Execute iron condor as combo order.

        Args:
            symbol: Underlying symbol
            put_strike: Short put strike
            put_long_strike: Long put strike (further OTM)
            call_strike: Short call strike
            call_long_strike: Long call strike (further OTM)
            expiry: Expiration date (YYYYMMDD)
            quantity: Number of iron condors
            target_credit: Target credit received (optional)

        Returns:
            (filled, fill_credit, message) tuple
        """
        from ib_async import Option

        # Create contracts
        put_short = Option(symbol, expiry, put_strike, 'P', 'SMART')
        put_long = Option(symbol, expiry, put_long_strike, 'P', 'SMART')
        call_short = Option(symbol, expiry, call_strike, 'C', 'SMART')
        call_long = Option(symbol, expiry, call_long_strike, 'C', 'SMART')

        # Qualify contracts
        await self.ib.qualifyContractsAsync(put_short, put_long, call_short, call_long)

        # Create legs
        legs = self.create_iron_condor_legs(
            put_short, put_long, call_short, call_long, quantity
        )

        # Create combo contract
        combo_contract = self.create_combo_contract(symbol, legs)

        # Execute
        return await self.execute_combo_order(
            combo_contract,
            'SELL',
            quantity,
            limit_price=target_credit,
            net_credit=True
        )

    async def execute_vertical_spread(
        self,
        symbol: str,
        short_strike: float,
        long_strike: float,
        expiry: str,
        option_type: str,  # 'P' or 'C'
        quantity: int = 1,
        spread_type: str = 'credit',
        target_price: float = None
    ) -> Tuple[bool, float, str]:
        """
        Execute vertical spread as combo order.

        Args:
            symbol: Underlying symbol
            short_strike: Short option strike
            long_strike: Long option strike
            expiry: Expiration date (YYYYMMDD)
            option_type: 'P' (put) or 'C' (call)
            quantity: Number of spreads
            spread_type: 'credit' or 'debit'
            target_price: Target price (optional)

        Returns:
            (filled, fill_price, message) tuple
        """
        from ib_async import Option

        # Create contracts
        short_contract = Option(symbol, expiry, short_strike, option_type, 'SMART')
        long_contract = Option(symbol, expiry, long_strike, option_type, 'SMART')

        # Qualify contracts
        await self.ib.qualifyContractsAsync(short_contract, long_contract)

        # Create legs
        legs = self.create_vertical_spread_legs(
            short_contract, long_contract, quantity, spread_type
        )

        # Create combo contract
        combo_contract = self.create_combo_contract(symbol, legs)

        # Determine action based on spread type
        action = 'SELL' if spread_type == 'credit' else 'BUY'

        # Execute
        return await self.execute_combo_order(
            combo_contract,
            action,
            quantity,
            limit_price=target_price,
            net_credit=(spread_type == 'credit')
        )

    def _get_combo_fill_price(self, trade) -> float:
        """Get fill price from combo trade."""
        if trade.log and len(trade.log) > 0:
            # Average fill price from executions
            total_price = sum(execution.price for execution in trade.log)
            return total_price / len(trade.log)
        return 0.0

    def print_execution_stats(self):
        """Print execution statistics."""
        print("\n" + "=" * 70)
        print("COMBO ORDER EXECUTION STATISTICS".center(70))
        print("=" * 70)

        total = self.execution_stats['total_combos']

        if total == 0:
            print("\nNo combo orders executed yet")
            print("=" * 70)
            return

        print(f"\nTotal Orders: {total}")
        print(f"Successful Fills: {self.execution_stats['successful_fills']} ({self.execution_stats['successful_fills']/total:.1%})")
        print(f"Partial Fills: {self.execution_stats['partial_fills']} ({self.execution_stats['partial_fills']/total:.1%})")
        print(f"No Fills: {self.execution_stats['no_fills']} ({self.execution_stats['no_fills']/total:.1%})")

        if self.execution_stats['successful_fills'] > 0:
            print(f"\nAvg Fill Time: {self.execution_stats['avg_fill_time_seconds']:.1f}s")

        print("\n" + "=" * 70)


# Convenience functions

async def execute_iron_condor_combo(
    ib,
    symbol: str,
    put_strike: float,
    put_long_strike: float,
    call_strike: float,
    call_long_strike: float,
    expiry: str,
    quantity: int = 1,
    target_credit: float = None
) -> Tuple[bool, float, str]:
    """
    Execute iron condor as atomic combo order.

    Args:
        ib: IB connection
        symbol: Underlying symbol
        put_strike: Short put strike
        put_long_strike: Long put strike
        call_strike: Short call strike
        call_long_strike: Long call strike
        expiry: Expiration (YYYYMMDD)
        quantity: Number of iron condors
        target_credit: Target credit

    Returns:
        (filled, fill_credit, message) tuple
    """
    executor = ComboOrderExecutor(ib)
    return await executor.execute_iron_condor(
        symbol, put_strike, put_long_strike, call_strike, call_long_strike,
        expiry, quantity, target_credit
    )


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    print("Combo Order Executor")
    print("=" * 70)
    print("\nThis module requires an active IB connection to execute combo orders.")
    print("\nUsage Example:")
    print("""
    from ib_async import IB
    from v3.combo_executor import ComboOrderExecutor

    # Connect to IB
    ib = IB()
    await ib.connectAsync('127.0.0.1', 4002, clientId=1)

    # Create executor
    executor = ComboOrderExecutor(ib)

    # Execute iron condor
    filled, fill_credit, message = await executor.execute_iron_condor(
        symbol='SPY',
        put_strike=450,
        put_long_strike=445,
        call_strike=480,
        call_long_strike=485,
        expiry='20251220',
        quantity=1,
        target_credit=2.00
    )

    if filled:
        print(f"✓ Iron condor filled for ${fill_credit:.2f} credit")
    else:
        print(f"✗ {message}")

    # View stats
    executor.print_execution_stats()
    """)

    print("\nSupported Combo Types:")
    print("  - Iron Condor: Sell PUT spread + Sell CALL spread")
    print("  - Vertical Spread: Bull Put or Bear Call spread")
    print("  - Custom combos: Any multi-leg spread")

    print("\nFeatures:")
    print("  ✓ Atomic execution (all-or-nothing)")
    print("  ✓ Partial fill handling")
    print("  ✓ Limit or market orders")
    print("  ✓ Execution statistics")

    print("\n" + "=" * 70)
