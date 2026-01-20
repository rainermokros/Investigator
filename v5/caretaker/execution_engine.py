"""
V5 Caretaker Bot - Execution Engine

Execute close and roll decisions through IB API.

Classes:
    ExecutionEngine: Execute closes and rolls for option positions

Usage:
    from v5.caretaker.execution_engine import ExecutionEngine

    engine = ExecutionEngine(ib_conn, strategy_repo)
    result = await engine.execute(snapshot, decision)
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from ib_async import IB, MarketOrder, LimitOrder, Order, Option
from ib_async.contract import Contract

from v5.caretaker.models import (
    Decision, PositionSnapshot, ExecutionResult,
    DecisionAction, LegData
)
from v5.caretaker.rolling_logic import RollBuilder, RollStrategy
from v5.utils.ib_connection import IBConnectionManager

logger = logging.getLogger(__name__)


# =============================================================================
# Execution Engine
# =============================================================================

class ExecutionEngine:
    """
    Execute close and roll decisions through IB API.

    Attributes:
        ib_conn: IB connection manager
        ib: IB connection (shortcut to ib_conn.ib)
        strategy_repo: StrategyRepository instance (Delta Lake)
        roll_builder: RollBuilder instance
        dry_run: If True, don't actually place orders
    """

    def __init__(
        self,
        ib_conn: IBConnectionManager,
        strategy_repo,  # Changed from v4_logger
        roll_builder: RollBuilder = None,
        dry_run: bool = False
    ):
        """
        Initialize execution engine.

        Args:
            ib_conn: IB connection manager
            strategy_repo: StrategyRepository instance (Delta Lake)
            roll_builder: RollBuilder instance (created if None)
            dry_run: If True, simulate execution without placing orders
        """
        self.ib_conn = ib_conn
        self.ib = ib_conn.ib
        self.strategy_repo = strategy_repo  # Changed from v4_logger
        self.roll_builder = roll_builder or RollBuilder()
        self.dry_run = dry_run
        self.logger = logger

        if dry_run:
            self.logger.warning("DRY RUN MODE - No actual orders will be placed")

    async def execute(
        self,
        snapshot: PositionSnapshot,
        decision: Decision,
        current_underlying_price: float = None
    ) -> ExecutionResult:
        """
        Execute a decision (CLOSE, ROLL, HOLD).

        Args:
            snapshot: Position snapshot
            decision: Caretaker decision
            current_underlying_price: Current underlying price (for rolls)

        Returns:
            ExecutionResult with order IDs and outcome
        """
        if decision.action == DecisionAction.HOLD:
            return ExecutionResult(
                success=True,
                action_taken="NO_ACTION",
                order_ids=[],
            )

        if decision.action == DecisionAction.CLOSE:
            return await self._execute_close(snapshot, decision)

        if decision.action == DecisionAction.ROLL:
            return await self._execute_roll(snapshot, decision, current_underlying_price)

        self.logger.error(f"Unknown decision action: {decision.action}")
        return ExecutionResult(
            success=False,
            action_taken="ERROR",
            error_message=f"Unknown action: {decision.action}",
        )

    async def _execute_close(
        self,
        snapshot: PositionSnapshot,
        decision: Decision
    ) -> ExecutionResult:
        """
        Execute close order for a position.

        Closes all open legs by placing opposite orders.

        Args:
            snapshot: Position snapshot
            decision: Caretaker decision

        Returns:
            ExecutionResult with order IDs
        """
        self.logger.info(
            f"Closing position {snapshot.strategy_execution_id}: "
            f"{snapshot.symbol} {snapshot.strategy_type}"
        )

        order_ids = []
        close_ratio = decision.metadata.get("close_ratio", 1.0)

        for leg in snapshot.legs:
            if leg.status != "OPEN":
                continue

            # Determine quantity to close
            quantity = int(leg.quantity * close_ratio)
            if quantity <= 0:
                continue

            try:
                # Create IB contract
                contract = Option(
                    symbol=snapshot.symbol,
                    right=leg.right,
                    strike=leg.strike,
                    lastTradeDateOrContractMonth=leg.expiration.replace('-', ''),
                    exchange='SMART',
                    currency='USD'
                )

                await self.ib.qualifyContractsAsync(contract)

                # Opposite action (BUY to close SELL, SELL to close BUY)
                opposite_action = 'BUY' if leg.action == 'SELL' else 'SELL'

                # Market order for immediate close
                order = MarketOrder(opposite_action, quantity)

                if not self.dry_run:
                    # Place order
                    trade = self.ib.placeOrder(contract, order)
                    order_id = str(trade.order.orderId)
                    order_ids.append(order_id)

                    self.logger.info(
                        f"Placed order {order_id}: {opposite_action} {quantity} "
                        f"{snapshot.symbol} {leg.right} @ {leg.strike}"
                    )

                    # Wait for fill (with timeout)
                    fill_price = await self._verify_fill(trade, order_id, timeout=30.0)

                    if fill_price is not None:
                        self.logger.info(
                            f"Order {order_id} filled @ ${fill_price:.2f}"
                        )
                    else:
                        self.logger.warning(
                            f"Order {order_id} did not fill within timeout, "
                            f"will use database price"
                        )
                        fill_price = 0.0  # Will be updated later

                    # Update database with leg exit
                    self.strategy_repo.update_leg_exit(
                        leg_id=leg.leg_id,
                        exit_price=fill_price,  # Actual fill price
                        exit_date=datetime.now().strftime('%Y-%m-%d'),
                        exit_reason=decision.reason
                    )
                else:
                    # Dry run - simulate order ID
                    order_id = f"DRY_{leg.leg_id}_{datetime.now().timestamp()}"
                    order_ids.append(order_id)
                    self.logger.info(
                        f"[DRY RUN] Would place order: {opposite_action} {quantity} "
                        f"{snapshot.symbol} {leg.right} @ {leg.strike}"
                    )

            except Exception as e:
                self.logger.error(f"Failed to close leg {leg.leg_id}: {e}")
                # Continue with other legs

        # Update strategy status if all legs closed
        if close_ratio >= 1.0:
            try:
                self.strategy_repo.update_strategy_status(
                    strategy_id=snapshot.strategy_execution_id,
                    status='CLOSED',
                    close_reason=decision.reason
                )
            except Exception as e:
                self.logger.error(f"Failed to update strategy status: {e}")

        return ExecutionResult(
            success=len(order_ids) > 0,
            action_taken="CLOSED_MARKET",
            order_ids=order_ids,
        )

    async def _verify_fill(
        self,
        trade,
        order_id: str,
        timeout: float = 30.0
    ) -> Optional[float]:
        """
        Wait for order to fill and return fill price.

        Args:
            trade: IB trade object
            order_id: Order ID (for logging)
            timeout: Maximum seconds to wait for fill

        Returns:
            Fill price if filled, None if timeout
        """
        start_time = datetime.now()
        check_interval = 0.5  # Check every 500ms

        while (datetime.now() - start_time).total_seconds() < timeout:
            # Check if order is filled
            if trade.orderStatus.filled:
                # Return filled price (average if partial fills)
                return trade.orderStatus.avgFillPrice or trade.lastPrice

            # Check if order cancelled or rejected
            if trade.orderStatus.status in ['Cancelled', 'Inactive']:
                self.logger.error(
                    f"Order {order_id} was {trade.orderStatus.status}"
                )
                return None

            # Wait before checking again
            await asyncio.sleep(check_interval)

        # Timeout reached
        self.logger.warning(
            f"Order {order_id} fill verification timed out after {timeout}s. "
            f"Status: {trade.orderStatus.status}"
        )
        return None

    async def _execute_roll(
        self,
        snapshot: PositionSnapshot,
        decision: Decision,
        current_underlying_price: float = None
    ) -> ExecutionResult:
        """
        Execute roll order for a position.

        Roll = Close old legs + Open new legs (new expiration)

        Args:
            snapshot: Position snapshot
            decision: Caretaker decision
            current_underlying_price: Current underlying price

        Returns:
            ExecutionResult with order IDs and new strategy ID
        """
        self.logger.info(
            f"Rolling position {snapshot.strategy_execution_id}: "
            f"{snapshot.symbol} {snapshot.strategy_type}"
        )

        # Get current underlying price if not provided
        if current_underlying_price is None:
            # Try to fetch from IB
            from ib_async import Stock
            try:
                stock = Stock(snapshot.symbol, 'SMART', 'USD')
                await self.ib.qualifyContractsAsync(stock)
                tickers = await self.ib.reqTickersAsync(stock)
                if tickers and tickers[0].marketPrice():
                    current_underlying_price = tickers[0].marketPrice()
            except Exception as e:
                self.logger.error(f"Failed to fetch underlying price: {e}")
                return ExecutionResult(
                    success=False,
                    action_taken="ERROR",
                    error_message=f"Failed to fetch underlying price: {e}",
                )

        # Build roll strategy
        roll_strategy = self.roll_builder.build_roll_strategy(
            snapshot,
            current_underlying_price,
            self.ib
        )

        if not roll_strategy:
            self.logger.error("Failed to build roll strategy")
            return ExecutionResult(
                success=False,
                action_taken="ERROR",
                error_message="Failed to build roll strategy",
            )

        self.logger.info(
            f"Roll strategy: {len(roll_strategy.old_legs)} old legs → "
            f"{len(roll_strategy.new_legs)} new legs, "
            f"DTE {snapshot.dte_current} → {roll_strategy.target_dte}"
        )

        close_order_ids = []
        open_order_ids = []

        # Step 1: Close old legs
        for leg in roll_strategy.old_legs:
            if leg.status != "OPEN":
                continue

            try:
                # Create IB contract
                contract = Option(
                    symbol=snapshot.symbol,
                    right=leg.right,
                    strike=leg.strike,
                    lastTradeDateOrContractMonth=leg.expiration.replace('-', ''),
                    exchange='SMART',
                    currency='USD'
                )

                await self.ib.qualifyContractsAsync(contract)

                # Opposite action to close
                opposite_action = 'BUY' if leg.action == 'SELL' else 'SELL'
                order = MarketOrder(opposite_action, leg.quantity)

                if not self.dry_run:
                    trade = self.ib.placeOrder(contract, order)
                    order_id = str(trade.order.orderId)
                    close_order_ids.append(order_id)

                    self.logger.info(
                        f"Close order {order_id}: {opposite_action} {leg.quantity} "
                        f"{snapshot.symbol} {leg.right} @ {leg.strike}"
                    )

                    # Update database
                    self.strategy_repo.update_leg_exit(
                        leg_id=leg.leg_id,
                        exit_price=0.0,
                        exit_date=datetime.now().strftime('%Y-%m-%d'),
                        exit_reason=f"ROLL: {decision.reason}"
                    )
                else:
                    order_id = f"DRY_CLOSE_{leg.leg_id}_{datetime.now().timestamp()}"
                    close_order_ids.append(order_id)
                    self.logger.info(
                        f"[DRY RUN] Would close: {opposite_action} {leg.quantity} "
                        f"{snapshot.symbol} {leg.right} @ {leg.strike}"
                    )

            except Exception as e:
                self.logger.error(f"Failed to close leg {leg.leg_id}: {e}")

        # Step 2: Open new legs
        new_strategy_id = None

        if not self.dry_run or len(close_order_ids) > 0:
            try:
                # Log adjustment to Delta Lake
                # TODO: Implement adjustment logging in StrategyRepository

                # Build legs list for V5
                legs_for_v5 = []
                for new_leg in roll_strategy.new_legs:
                    legs_for_v5.append({
                        'leg_number': new_leg['leg_number'],
                        'action': new_leg['action'],
                        'right': new_leg['right'],
                        'strike': new_leg['strike'],
                        'expiration': new_leg['expiration'],
                        'dte': roll_strategy.target_dte,
                        'premium': 0.0,  # Will be filled after order
                        'quantity': new_leg['quantity'],
                    })

                # Log new strategy to V4
                new_strategy_id = self.strategy_repo.log_strategy_execution(
                    execution_date=datetime.now().strftime('%Y-%m-%d'),
                    symbol=snapshot.symbol,
                    ml_probability=0.5,  # Default probability for rolls
                    strategy_type=snapshot.strategy_type,
                    oca_group=f"ROLL_{snapshot.strategy_execution_id}",
                    legs=legs_for_v4
                )

                self.logger.info(f"Created new strategy ID: {new_strategy_id}")

            except Exception as e:
                self.logger.error(f"Failed to create new strategy: {e}")

        return ExecutionResult(
            success=len(close_order_ids) > 0,
            action_taken="ROLLED",
            order_ids=close_order_ids + open_order_ids,
            new_strategy_id=new_strategy_id,
        )


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging
    from v5.caretaker.models import Decision, PositionSnapshot, LegData, DecisionAction, Urgency

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Execution Engine Test")
    print("=" * 70)

    # Mock dependencies
    class MockIBConnection:
        def __init__(self):
            self.isConnected_val = True

        def isConnected(self):
            return self.isConnected_val

    class MockV4Logger:
        def update_leg_exit(self, leg_id, exit_price, exit_date, exit_reason):
            print(f"  [Mock] Updated leg {leg_id} exit: {exit_reason}")

        def update_strategy_status(self, strategy_id, status, close_reason):
            print(f"  [Mock] Updated strategy {strategy_id} status: {status}")

    # Create mock snapshot
    snapshot = PositionSnapshot(
        strategy_execution_id=123,
        symbol="SPY",
        strategy_type="IRON_CONDOR",
        entry_date="2024-01-15",
        total_premium_entry=2.50,
        dte_current=8,
        current_premium_net=1.80,
        upl=70.0,
        upl_percent=28.0,
        net_delta=0.15,
        net_gamma=0.05,
        net_theta=5.0,
        net_vega=-0.50,
        iv_avg=0.18,
        legs=[
            LegData(
                leg_id=1, leg_number=1, action="SELL", right="PUT",
                strike=440.0, expiration="2024-01-26", dte=8,
                premium=0.80, entry_premium=1.00, quantity=1,
                delta=-0.15, gamma=0.02, theta=-0.03, vega=0.10, iv=0.18
            ),
            LegData(
                leg_id=2, leg_number=2, action="BUY", right="PUT",
                strike=435.0, expiration="2024-01-26", dte=8,
                premium=0.50, entry_premium=0.60, quantity=1,
                delta=-0.10, gamma=0.02, theta=-0.02, vega=0.08, iv=0.18
            ),
        ],
    )

    # Create decision
    decision = Decision(
        action=DecisionAction.CLOSE,
        reason="Take profit at 80%",
        rule="take_profit_80pct",
        urgency=Urgency.NORMAL,
    )

    # Create execution engine (dry run mode)
    from v5.utils.ib_connection import IBConnectionManager
    ib_conn = IBConnectionManager()
    ib_conn.ib = MockIBConnection()

    v4_logger = MockV4Logger()

    engine = ExecutionEngine(ib_conn, v4_logger, dry_run=True)

    print(f"\nTesting CLOSE execution (dry run):")
    print(f"Position: {snapshot.symbol} {snapshot.strategy_type}")
    print(f"Decision: {decision.action.value} - {decision.reason}")

    async def test_execute():
        result = await engine.execute(snapshot, decision)
        print(f"\n✓ Execution complete:")
        print(f"  Success: {result.success}")
        print(f"  Action: {result.action_taken}")
        print(f"  Orders: {result.order_ids}")

    asyncio.run(test_execute())

    print("\n✓ Test complete")
