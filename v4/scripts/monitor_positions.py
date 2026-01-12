#!/usr/bin/env python3
"""
V4 Position and Order Monitoring Script

Features:
- Display all account positions with details
- Show open orders with status
- Strategy monitoring (Iron Condor, Call Spread, Put Spread)
- Cancel individual orders
- Cancel all orders
- Real-time portfolio value
- P&L tracking with take profit/stop loss bands

Usage:
    # Monitor positions and orders
    python3 v4/scripts/monitor_positions.py

    # Auto-refresh every 5 seconds
    python3 v4/scripts/monitor_positions.py --refresh 5

    # Show only open orders
    python3 v4/scripts/monitor_positions.py --orders-only

    # Interactive mode with cancel capability
    python3 v4/scripts/monitor_positions.py --interactive
"""

import sys
import asyncio
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict
from dataclasses import dataclass
from decimal import Decimal

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, PortfolioItem, Order, OrderState
from v4.config.loader import load_config
from v4.scripts.strategy_tracker import StrategyTracker, SpreadStrategy


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class PositionDetail:
    """Detailed position information."""
    symbol: str
    quantity: float
    avg_cost: float
    market_price: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    realized_pnl: float
    position_type: str  # 'LONG', 'SHORT', 'OPTION'
    conId: int = 0  # Contract ID for matching with strategy legs


@dataclass
class OrderDetail:
    """Detailed order information."""
    order_id: int
    symbol: str
    action: str  # 'BUY', 'SELL'
    total_quantity: float
    filled_quantity: float
    remaining_quantity: float
    order_type: str
    limit_price: float
    stop_price: float
    status: str
    why_held: str
    create_time: str
    commission: float


# ============================================================================
# Position Monitor
# ============================================================================

class PositionMonitor:
    """Monitor IB positions and orders with cancellation capability."""

    def __init__(self, refresh_interval: int = 0):
        self.refresh_interval = refresh_interval
        self.config = load_config()
        self.ib = IB()
        self.positions = []
        self.orders = []

        # Initialize strategy tracker
        self.strategy_tracker = StrategyTracker()

    async def connect(self):
        """Connect to IB Gateway."""
        print(f"Connecting to IB at {self.config.ib.host}:{self.config.ib.port}...")
        await self.ib.connectAsync(
            self.config.ib.host,
            self.config.ib.port,
            clientId=self.config.ib.client_id
        )
        await asyncio.sleep(2)

        account = self.ib.managedAccounts()[0]
        print(f"✓ Connected (Account: {account})\n")

        return account

    async def disconnect(self):
        """Disconnect from IB."""
        self.ib.disconnect()
        print("✓ Disconnected")

    async def fetch_positions(self) -> List[PositionDetail]:
        """Fetch all positions from IB."""
        portfolio_items = self.ib.portfolio()

        positions = []
        for item in portfolio_items:
            if item.position == 0:
                continue  # Skip positions with zero quantity

            # Get market price
            self.ib.reqMarketDataType(1)  # Live data
            ticker = self.ib.reqMktData(item.contract, '', False, False)
            await asyncio.sleep(0.5)  # Wait for market data

            market_price = ticker.marketPrice()

            # If marketPrice is nan or 0, use the cached value from PortfolioItem
            import math
            if market_price == 0 or math.isnan(market_price):
                market_price = item.marketPrice

            market_value = item.marketValue
            avg_cost = item.averageCost
            quantity = item.position

            unrealized_pnl = market_value - (abs(quantity) * avg_cost)

            # Calculate percentage
            if quantity > 0:
                # Long position
                base_value = abs(quantity) * avg_cost
            else:
                # Short position
                base_value = abs(quantity) * avg_cost

            unrealized_pnl_pct = (unrealized_pnl / base_value * 100) if base_value != 0 else 0

            # Determine position type
            if 'Option' in str(type(item.contract)):
                position_type = 'OPTION'
            elif quantity > 0:
                position_type = 'LONG'
            else:
                position_type = 'SHORT'

            position = PositionDetail(
                symbol=item.contract.symbol,
                quantity=quantity,
                avg_cost=avg_cost,
                market_price=market_price,
                market_value=market_value,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_pct=unrealized_pnl_pct,
                realized_pnl=item.realizedPNL,
                position_type=position_type,
                conId=item.contract.conId  # Store conId for matching with strategies
            )

            positions.append(position)

        return positions

    async def fetch_orders(self) -> List[OrderDetail]:
        """Fetch all open orders from IB."""
        orders = []

        # Get all open trades (Trade objects have both order and contract)
        open_trades = self.ib.openTrades()

        for trade in open_trades:
            order = trade.order
            contract = trade.contract

            # Get order state
            order_state = order.orderStatus if hasattr(order, 'orderStatus') else None

            # Get symbol from contract
            symbol = contract.symbol if contract else 'UNKNOWN'

            order_detail = OrderDetail(
                order_id=order.orderId,
                symbol=symbol,
                action=order.action,
                total_quantity=order.totalQuantity,
                filled_quantity=order.filledQuantity,
                remaining_quantity=order.totalQuantity - order.filledQuantity,
                order_type=order.orderType,
                limit_price=order.lmtPrice if order.lmtPrice else 0,
                stop_price=order.auxPrice if order.auxPrice else 0,
                status=order_state.status if order_state else 'UNKNOWN',
                why_held=order.whyHeld if hasattr(order, 'whyHeld') else '',
                create_time=order.createTime if hasattr(order, 'createTime') else '',
                commission=order.commission if hasattr(order, 'commission') else 0
            )

            orders.append(order_detail)

        return orders

    def format_position(self, pos: PositionDetail) -> str:
        """Format position for display."""
        import math
        pnl_sign = "+" if pos.unrealized_pnl >= 0 else ""
        pnl_color = "\033[92m" if pos.unrealized_pnl >= 0 else "\033[91m"  # Green/Red
        reset = "\033[0m"

        symbol_color = "\033[96m"  # Cyan

        # Handle nan values in market price
        market_price_str = f"${pos.market_price:.2f}" if not math.isnan(pos.market_price) else "N/A"

        return f"""
{symbol_color}{pos.symbol}{reset} | {pos.position_type} | {pos.quantity:+.0f} shares
  ├─ Avg Cost: ${pos.avg_cost:.2f}
  ├─ Market Price: {market_price_str}
  ├─ Market Value: ${pos.market_value:,.2f}
  ├─ Unrealized P&L: {pnl_color}${pnl_sign}{pos.unrealized_pnl:,.2f} ({pos.unrealized_pnl_pct:+.2f}%){reset}
  └─ Realized P&L: ${pos.realized_pnl:,.2f}
"""

    def format_order(self, order: OrderDetail) -> str:
        """Format order for display."""
        status_colors = {
            'Submitted': '\033[93m',  # Yellow
            'Filled': '\033[92m',     # Green
            'Cancelled': '\033[91m',  # Red
            'Inactive': '\033[90m',   # Gray
            'PendingSubmit': '\033[93m',
            'PendingCancel': '\033[93m',
            'PreSubmitted': '\033[93m',
            'ApiCancelled': '\033[91m',
        }
        reset = "\033[0m"

        status_color = status_colors.get(order.status, '\033[97m')  # White default

        output = f"""
{status_color}Order {order.order_id}{reset} | {order.symbol} | {order.action} {order.remaining_quantity:.0f} ({order.filled_quantity:.0f} filled)
  ├─ Type: {order.order_type}
  ├─ Status: {status_color}{order.status}{reset}"""

        if order.limit_price > 0:
            output += f"\n  ├─ Limit Price: ${order.limit_price:.2f}"

        if order.stop_price > 0:
            output += f"\n  ├─ Stop Price: ${order.stop_price:.2f}"

        if order.why_held:
            output += f"\n  ├─ Why Held: {order.why_held}"

        output += f"\n  └─ Commission: ${order.commission:.2f}"

        return output

    def print_summary(self):
        """Print portfolio summary."""
        total_market_value = sum(p.market_value for p in self.positions)
        total_unrealized_pnl = sum(p.unrealized_pnl for p in self.positions)
        total_realized_pnl = sum(p.realized_pnl for p in self.positions)

        pnl_sign = "+" if total_unrealized_pnl >= 0 else ""
        pnl_color = "\033[92m" if total_unrealized_pnl >= 0 else "\033[91m"
        reset = "\033[0m"

        print(f"\n{'='*70}")
        print("PORTFOLIO SUMMARY")
        print(f"{'='*70}")
        print(f"Total Positions: {len(self.positions)}")
        print(f"Total Market Value: ${total_market_value:,.2f}")
        print(f"Total Unrealized P&L: {pnl_color}${pnl_sign}{total_unrealized_pnl:,.2f}{reset}")
        print(f"Total Realized P&L: ${total_realized_pnl:,.2f}")

        if self.orders:
            print(f"\nTotal Open Orders: {len(self.orders)}")
        else:
            print(f"\nNo Open Orders")

        print(f"{'='*70}\n")

    async def display_strategies(self):
        """Display active spread strategies with P&L and bands."""
        strategies = self.strategy_tracker.get_all_strategies()

        if not strategies:
            return

        print(f"\n{'='*70}")
        print("ACTIVE SPREAD STRATEGIES")
        print(f"{'='*70}\n")

        # Build a map of conId to current market price from positions we already fetched
        conId_to_price = {}
        for pos in self.positions:
            if pos.position_type == 'OPTION' and pos.conId != 0:
                conId_to_price[pos.conId] = pos.market_price

        for strategy in strategies:
            # Get current market prices for all legs
            current_leg_prices = {}

            print(f"Fetching market data for {len(strategy.legs)} legs...")

            for leg in strategy.legs:
                # Try to get price from position data first
                if leg.conId in conId_to_price:
                    current_leg_prices[leg.conId] = conId_to_price[leg.conId]
                    print(f"    ✓ Using position data for conId:{leg.conId} @ ${conId_to_price[leg.conId]:.2f}")
                else:
                    # Fallback: use entry price from strategy
                    current_leg_prices[leg.conId] = leg.entry_price if leg.entry_price > 0 else 0.0
                    if current_leg_prices[leg.conId] > 0:
                        print(f"    ⚠️  No position data for conId:{leg.conId}, using entry price ${current_leg_prices[leg.conId]:.2f}")
                    else:
                        print(f"    ⚠️  No data for conId:{leg.conId}, using $0.00")

            # Calculate current spread value and P&L
            current_spread_value = strategy.calculate_current_value(current_leg_prices)
            unrealized_pnl = strategy.get_unrealized_pnl(current_spread_value)

            # Format output
            strategy_color = "\033[96m"  # Cyan
            profit_color = "\033[92m" if unrealized_pnl >= 0 else "\033[91m"  # Green/Red
            reset = "\033[0m"

            # Determine if at take profit or stop loss
            at_take_profit = strategy.is_take_profit(current_spread_value)
            at_stop_loss = strategy.is_stop_loss(current_spread_value)

            status_color = "\033[92m" if at_take_profit else ("\033[91m" if at_stop_loss else "\033[93m")  # Green/Red/Yellow
            status_text = "🎯 TAKE PROFIT" if at_take_profit else ("⛔ STOP LOSS" if at_stop_loss else "▶️ WORKING")

            print(f"\n{strategy_color}{strategy.strategy_type}{reset} - {strategy.symbol}")
            print(f"  Entry: ${strategy.entry_credit:+.2f} | DTE: {strategy.dte}")
            print(f"  Current Value: ${current_spread_value:.2f}")
            print(f"  Unrealized P&L: {profit_color}${unrealized_pnl:+.2f}{reset}")

            # Show bands
            print(f"  ┌─ Bands:")
            print(f"  │  Take Profit: ${strategy.take_profit_level:.2f} (Target: 50% profit)")
            print(f"  │  Stop Loss:   ${strategy.stop_loss_level:.2f} (Max loss: 50%)")
            print(f"  │  Trail:       ${strategy.trail_amount:.2f}")

            # Show current position relative to bands
            if strategy.entry_credit >= 0:  # Credit spread
                profit_pct = (strategy.entry_credit - current_spread_value) / strategy.entry_credit * 100 if strategy.entry_credit > 0 else 0
            else:  # Debit spread
                profit_pct = (current_spread_value - abs(strategy.entry_credit)) / abs(strategy.entry_credit) * 100 if strategy.entry_credit != 0 else 0

            print(f"  └─ Status: {status_color}{status_text}{reset} ({profit_pct:+.1f}% vs target)")

            # Show legs
            print(f"  Legs ({len(strategy.legs)}):")
            for i, leg in enumerate(strategy.legs, 1):
                action_color = "\033[91m" if leg.action == 'SELL' else "\033[92m"  # Red/Green
                leg_price = current_leg_prices.get(leg.conId, 0)
                print(f"    {i}. {action_color}{leg.action}{reset} conId:{leg.conId} @ ${leg_price:.2f}")

            print()

        print(f"{'='*70}\n")

    async def cancel_order(self, order_id: int) -> bool:
        """Cancel a specific order by ID."""
        try:
            # Find the order in open trades
            order = None
            for trade in self.ib.openTrades():
                if trade.order.orderId == order_id:
                    order = trade.order
                    break

            if not order:
                print(f"❌ Order {order_id} not found")
                return False

            # Cancel the order
            print(f"Cancelling order {order_id}...")
            self.ib.cancelOrder(order)

            # Wait a moment for cancellation
            await asyncio.sleep(1)

            print(f"✓ Order {order_id} cancelled")
            return True

        except Exception as e:
            print(f"❌ Error cancelling order {order_id}: {e}")
            return False

    async def cancel_all_orders(self) -> int:
        """Cancel all open orders."""
        try:
            open_trades = self.ib.openTrades()

            if not open_trades:
                print("No open orders to cancel")
                return 0

            print(f"Cancelling {len(open_trades)} order(s)...")

            # Cancel all orders
            for trade in open_trades:
                self.ib.cancelOrder(trade.order)

            # Wait for cancellations
            await asyncio.sleep(2)

            print(f"✓ Cancelled {len(open_trades)} order(s)")
            return len(open_trades)

        except Exception as e:
            print(f"❌ Error cancelling orders: {e}")
            return 0

    async def run_once(self, orders_only: bool = False):
        """Run monitoring once."""
        print(f"\n{'='*70}")
        print(f"V4 POSITION MONITOR - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}\n")

        # Fetch and display positions
        if not orders_only:
            self.positions = await self.fetch_positions()

            if self.positions:
                print("\nPOSITIONS:")
                print("-" * 70)
                for pos in self.positions:
                    print(self.format_position(pos))
            else:
                print("\nNo open positions")

        # Fetch and display orders
        self.orders = await self.fetch_orders()

        if self.orders:
            print("\nOPEN ORDERS:")
            print("-" * 70)
            for order in self.orders:
                print(self.format_order(order))
        elif not orders_only:
            print("\nNo open orders")

        # Print summary
        self.print_summary()

        # Display strategies
        await self.display_strategies()

    async def run(self, orders_only: bool = False):
        """Run monitoring with optional auto-refresh."""
        await self.connect()

        try:
            if self.refresh_interval > 0:
                print(f"Auto-refreshing every {self.refresh_interval} seconds...")
                print("Press Ctrl+C to stop\n")

                while True:
                    await self.run_once(orders_only)
                    print(f"\nRefreshing in {self.refresh_interval} seconds...")
                    await asyncio.sleep(self.refresh_interval)
            else:
                await self.run_once(orders_only)

        except KeyboardInterrupt:
            print("\n\nStopped by user")

        finally:
            await self.disconnect()

    async def run_interactive(self):
        """Run interactive mode with cancellation capability."""
        await self.connect()

        try:
            while True:
                # Display current state
                await self.run_once(orders_only=False)

                # Interactive menu
                print("\n" + "="*70)
                print("OPTIONS:")
                print("  [r] Refresh")
                print("  [c] Cancel specific order")
                print("  [a] Cancel ALL orders")
                print("  [q] Quit")
                print("="*70)

                choice = input("\nSelect option: ").strip().lower()

                if choice == 'r':
                    continue  # Refresh loop

                elif choice == 'c':
                    # Cancel specific order
                    if not self.orders:
                        print("No open orders to cancel")
                        input("Press Enter to continue...")
                        continue

                    print("\nOpen Orders:")
                    for i, order in enumerate(self.orders, 1):
                        print(f"  [{i}] Order {order.order_id}: {order.symbol} {order.action} {order.remaining_quantity:.0f} ({order.status})")

                    order_choice = input("\nEnter order number to cancel (or 'back'): ").strip()

                    if order_choice.lower() == 'back':
                        continue

                    try:
                        order_idx = int(order_choice) - 1
                        if 0 <= order_idx < len(self.orders):
                            await self.cancel_order(self.orders[order_idx].order_id)
                            input("Press Enter to continue...")
                        else:
                            print("Invalid order number")
                            input("Press Enter to continue...")
                    except ValueError:
                        print("Invalid input")
                        input("Press Enter to continue...")

                elif choice == 'a':
                    # Cancel all orders
                    if not self.orders:
                        print("No open orders to cancel")
                        input("Press Enter to continue...")
                        continue

                    confirm = input(f"\nCancel ALL {len(self.orders)} orders? Type 'YES': ")
                    if confirm == 'YES':
                        await self.cancel_all_orders()
                    else:
                        print("Cancelled")

                    input("Press Enter to continue...")

                elif choice == 'q':
                    print("\nExiting...")
                    break

                else:
                    print("Invalid option")
                    input("Press Enter to continue...")

        finally:
            await self.disconnect()


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Monitor IB positions and orders'
    )

    parser.add_argument(
        '--refresh',
        type=int,
        default=0,
        help='Auto-refresh interval in seconds (0 = no refresh)'
    )

    parser.add_argument(
        '--orders-only',
        action='store_true',
        help='Show only open orders, not positions'
    )

    parser.add_argument(
        '--interactive',
        action='store_true',
        help='Interactive mode with order cancellation'
    )

    args = parser.parse_args()

    monitor = PositionMonitor(refresh_interval=args.refresh)

    try:
        if args.interactive:
            asyncio.run(monitor.run_interactive())
        else:
            asyncio.run(monitor.run(orders_only=args.orders_only))
    except KeyboardInterrupt:
        print("\n\nStopped")


if __name__ == '__main__':
    main()
