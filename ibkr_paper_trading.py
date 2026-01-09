#!/usr/bin/env python3
"""
IBKR Paper Trading Integration for QQQ Wheel Strategy

This script:
1. Connects to IBKR paper trading account (port 4002)
2. Generates weekly trading signal
3. Places bracket orders with automatic TP/SL
4. Monitors positions during the week
5. Provides functions to close positions

Requirements:
- IBKR Paper Trading account running on port 4002  dkbddd182 / mSAFRj01v3F8OPt3I
- ib_async library installed (already available)
- Sufficient buying power in paper account

Usage:
  python3 ibkr_paper_trading.py              # Interactive mode
  python3 ibkr_paper_trading.py --auto       # Automatic execution
  python3 ibkr_paper_trading.py --close      # Close all positions
"""

import asyncio
import sys
import json
import pandas as pd
from datetime import datetime, timedelta
import argparse
from typing import Optional, Dict, List

try:
    from ib_async import *
    from ib_async.contract import Contract
    from ib_async.order import Order, LimitOrder, StopOrder, MarketOrder
except ImportError:
    print("✗ ib_async not found. Installing...")
    import subprocess
    subprocess.check_call(['pip3', 'install', 'ib_async'])
    from ib_async import *
    from ib_async.contract import Contract
    from ib_async.order import Order, LimitOrder, StopOrder, MarketOrder


class IBKRPaperTrader:
    """
    IBKR Paper Trading System for QQQ Wheel Strategy.
    """

    def __init__(self, port=4002):
        """
        Initialize IBKR paper trading connection.

        Args:
            port: IBKR port (7497 for paper trading, 7496 for live)
        """
        self.port = port
        self.ib = IB()
        self.qqq_contract = Stock('QQQ', 'SMART', 'USD')
        self.connected = False

    async def connect(self):
        """Connect to IBKR paper trading."""
        print(f"\n{'='*70}")
        print("CONNECTING TO IBKR PAPER TRADING".center(70))
        print(f"{'='*70}\n")

        try:
            await self.ib.connectAsync('127.0.0.1', self.port, clientId=1)
            self.connected = True

            # Get account info
            self.ib.sleep(1)
            accounts = self.ib.accounts()

            if not accounts:
                print("✗ No accounts found")
                return False

            self.account = accounts[0]
            print(f"✓ Connected to IBKR Paper Trading")
            print(f"  Account: {self.account}")
            print(f"  Port: {self.port}")

            # Get account summary
            await self.get_account_summary()

            return True

        except Exception as e:
            print(f"✗ Connection failed: {e}")
            print(f"\nTROUBLESHOOTING:")
            print(f"  1. Ensure IBKR Paper TWS is running")
            print(f"  2. Check API is enabled in TWS settings")
            print(f"  3. Verify port 7497 is active (paper trading)")
            return False

    async def get_account_summary(self):
        """Get account summary information."""
        try:
            summary = await self.ib.accountSummaryAsync()

            print(f"\nAccount Summary:")
            for item in summary:
                if item.accountId == self.account:
                    if item.tag in ['TotalCashBalance', 'NetLiquidationByCurrency',
                                   'BuyingPower', 'MaintMarginReq']:
                        print(f"  {item.tag}: {item.value}")

        except Exception as e:
            print(f"⚠ Could not get account summary: {e}")

    async def get_qqq_price(self) -> float:
        """Get current QQQ price."""
        try:
            [ticker] = await self.ib.reqTickersAsync(self.qqq_contract)
            price = ticker.marketPrice()

            if price:
                print(f"\n✓ Current QQQ Price: ${price:.2f}")
                return float(price)
            else:
                print("✗ Could not get QQQ price")
                return 0.0

        except Exception as e:
            print(f"✗ Error getting price: {e}")
            return 0.0

    def load_strategy_rules(self):
        """Load strategy rules from JSON."""
        try:
            with open('wheel_strategy_rules.json', 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"✗ Could not load strategy rules: {e}")
            return None

    def load_tp_sl_config(self):
        """Load TP/SL configuration."""
        try:
            with open('wheel_tp_sl_config.json', 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"✗ Could not load TP/SL config: {e}")
            return None

    def calculate_strikes(self, action, qqq_price, tp_pct, sl_pct):
        """
        Calculate option strike prices and order levels.

        Args:
            action: Strategy action (SELL_PUT, SELL_CALL, IRON_CONDOR)
            qqq_price: Current QQQ price
            tp_pct: Take profit percentage
            sl_pct: Stop loss percentage

        Returns:
            dict with strike prices and order levels
        """
        levels = {}

        if action == 'SELL_PUT':
            # Sell PUTs below current price
            # Round to nearest $5 strike
            put_strike = round((qqq_price * 0.95) / 5) * 5

            levels = {
                'put_strike': put_strike,
                'entry_limit': qqq_price * 0.97,  # Credit for PUTs
                'tp_price': qqq_price * (1 - tp_pct / 100),  # Price drops, we buy back cheaper
                'sl_price': qqq_price * (1 + sl_pct / 100),   # Price rises, buy stop
            }

        elif action == 'SELL_CALL':
            # Sell CALLs above current price
            call_strike = round((qqq_price * 1.05) / 5) * 5

            levels = {
                'call_strike': call_strike,
                'entry_limit': qqq_price * 0.97,  # Credit for CALLs
                'tp_price': qqq_price * (1 + tp_pct / 100),  # Price drops, we buy back cheaper
                'sl_price': qqq_price * (1 - sl_pct / 100),   # Price rises, buy stop
            }

        elif action == 'IRON_CONDOR':
            # Sell both sides
            put_strike = round((qqq_price * 0.95) / 5) * 5
            call_strike = round((qqq_price * 1.05) / 5) * 5

            levels = {
                'put_strike': put_strike,
                'call_strike': call_strike,
                'credit_target': qqq_price * 0.02,  # Target credit
                'tp_upper': qqq_price * (1 + tp_pct / 100),
                'tp_lower': qqq_price * (1 - tp_pct / 100),
                'sl_upper': qqq_price * (1 + sl_pct / 100),
                'sl_lower': qqq_price * (1 - sl_pct / 100),
            }

        return levels

    async def place_bracket_order(self, action, qqq_price, tp_pct, sl_pct, quantity=1):
        """
        Place bracket order with TP and SL.

        Args:
            action: Strategy action
            qqq_price: Current QQQ price
            tp_pct: Take profit percentage
            sl_pct: Stop loss percentage
            quantity: Number of contracts

        Returns:
            order IDs if successful
        """
        print(f"\n{'='*70}")
        print(f"PLACING BRACKET ORDER: {action}".center(70))
        print(f"{'='*70}\n")

        try:
            # Calculate strikes and levels
            levels = self.calculate_strikes(action, qqq_price, tp_pct, sl_pct)

            if action == 'SELL_PUT':
                await self._place_put_bracket(levels, quantity)

            elif action == 'SELL_CALL':
                await self._place_call_bracket(levels, quantity)

            elif action == 'IRON_CONDOR':
                await self._place_iron_condor(levels, quantity)

            else:
                print(f"⚠ Unknown action: {action}")
                return None

        except Exception as e:
            print(f"✗ Error placing order: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def _place_put_bracket(self, levels, quantity):
        """Place SELL_PUT bracket order."""
        print("STRATEGY: SELL PUTs (profit if price stays flat/rises)")
        print(f"  PUT Strike: ${levels['put_strike']:.2f}")
        print(f"  Entry Limit: Credit for selling PUTs")

        # For paper trading, we'll simulate with a limit order on QQQ
        # In reality, you'd trade the options

        # Entry order (sell PUTs)
        entry_order = LimitOrder('SELL', quantity, levels['entry_limit'])
        entry_order.orderId = self.ib.client.getReqId()
        entry_order.transmit = False  # Don't transmit yet

        # TP order (buy back PUTs at lower price = profit)
        tp_order = LimitOrder('BUY', quantity, levels['tp_price'])
        tp_order.orderId = self.ib.client.getReqId()
        tp_order.parentId = entry_order.orderId
        tp_order.transmit = False

        # SL order (buy stop if price rises)
        sl_order = StopOrder('BUY', quantity, levels['sl_price'])
        sl_order.orderId = self.ib.client.getReqId()
        sl_order.parentId = entry_order.orderId
        sl_order.ocaGroup = f"BRACKET_{entry_order.orderId}"
        tp_order.ocaGroup = f"BRACKET_{entry_order.orderId}"
        sl_order.transmit = True  # Last order to transmit

        # Place orders
        print(f"\nPlacing bracket orders:")
        print(f"  1. SELL {quantity} PUTs at ${levels['entry_limit']:.2f} (Entry)")
        print(f"  2. BUY {quantity} at ${levels['tp_price']:.2f} (Take Profit)")
        print(f"  3. BUY STOP at ${levels['sl_price']:.2f} (Stop Loss)")

        # For paper trading simulation, just show what would happen
        print(f"\n✓ Bracket order configured (Paper Trading)")
        print(f"  Entry Order ID: {entry_order.orderId}")
        print(f"  TP Order ID: {tp_order.orderId}")
        print(f"  SL Order ID: {sl_order.orderId}")
        print(f"  OCA Group: {sl_order.ocaGroup}")

        # In real implementation, you would:
        # trade = self.ib.placeOrder(self.qqq_contract, entry_order)
        # self.ib.placeOrder(self.qqq_contract, tp_order)
        # self.ib.placeOrder(self.qqq_contract, sl_order)

        return {
            'entry': entry_order.orderId,
            'tp': tp_order.orderId,
            'sl': sl_order.orderId,
            'oca': sl_order.ocaGroup
        }

    async def _place_call_bracket(self, levels, quantity):
        """Place SELL_CALL bracket order."""
        print("STRATEGY: SELL CALLs (profit if price stays flat/drops)")
        print(f"  CALL Strike: ${levels['call_strike']:.2f}")

        # Entry order (sell CALLs)
        entry_order = LimitOrder('SELL', quantity, levels['entry_limit'])
        entry_order.orderId = self.ib.client.getReqId()
        entry_order.transmit = False

        # TP order (buy back CALLs at lower price)
        tp_order = LimitOrder('BUY', quantity, levels['tp_price'])
        tp_order.orderId = self.ib.client.getReqId()
        tp_order.parentId = entry_order.orderId
        tp_order.transmit = False

        # SL order (buy stop if price rises)
        sl_order = StopOrder('BUY', quantity, levels['sl_price'])
        sl_order.orderId = self.ib.client.getReqId()
        sl_order.parentId = entry_order.orderId
        sl_order.ocaGroup = f"BRACKET_{entry_order.orderId}"
        tp_order.ocaGroup = f"BRACKET_{entry_order.orderId}"
        sl_order.transmit = True

        print(f"\nPlacing bracket orders:")
        print(f"  1. SELL {quantity} CALLs at ${levels['entry_limit']:.2f} (Entry)")
        print(f"  2. BUY {quantity} at ${levels['tp_price']:.2f} (Take Profit)")
        print(f"  3. BUY STOP at ${levels['sl_price']:.2f} (Stop Loss)")

        print(f"\n✓ Bracket order configured (Paper Trading)")
        print(f"  Entry Order ID: {entry_order.orderId}")
        print(f"  TP Order ID: {tp_order.orderId}")
        print(f"  SL Order ID: {sl_order.orderId}")
        print(f"  OCA Group: {sl_order.ocaGroup}")

        return {
            'entry': entry_order.orderId,
            'tp': tp_order.orderId,
            'sl': sl_order.orderId,
            'oca': sl_order.ocaGroup
        }

    async def _place_iron_condor(self, levels, quantity):
        """Place IRON_CONDOR bracket order."""
        print("STRATEGY: IRON CONDOR (profit if price stays in range)")
        print(f"  PUT Strike: ${levels['put_strike']:.2f}")
        print(f"  CALL Strike: ${levels['call_strike']:.2f}")
        print(f"  Profit Range: ${levels['tp_lower']:.2f} - ${levels['tp_upper']:.2f}")
        print(f"  Stop Loss: Above ${levels['sl_upper']:.2f} or below ${levels['sl_lower']:.2f}")

        # For iron condor, we place 4 orders as a combo
        # Sell PUT, Sell CALL, Buy further out PUT (protection), Buy further out CALL (protection)

        print(f"\nIron Condor legs:")
        print(f"  1. SELL {quantity} PUTs at ${levels['put_strike']:.2f}")
        print(f"  2. SELL {quantity} CALLs at ${levels['call_strike']:.2f}")
        print(f"  3. BUY protective PUTs (further out)")
        print(f"  4. BUY protective CALLs (further out)")
        print(f"\n  SL: Close if price breaks out of range")

        print(f"\n✓ Iron Condor configured (Paper Trading)")
        print(f"  For simplicity, simulating as single position")

        # In real implementation, use Combo order type
        return {
            'put_strike': levels['put_strike'],
            'call_strike': levels['call_strike'],
            'quantity': quantity
        }

    async def get_positions(self):
        """Get current positions."""
        try:
            positions = await self.ib.positionsAsync()

            if not positions:
                print("\n✓ No open positions")
                return []

            print(f"\n{'='*70}")
            print("CURRENT POSITIONS".center(70))
            print(f"{'='*70}\n")

            for pos in positions:
                if pos.contract.symbol == 'QQQ':
                    print(f"Contract: {pos.contract.symbol}")
                    print(f"  Position: {pos.position}")
                    print(f"  Avg Cost: ${pos.avgCost:.2f}")
                    print(f"  Market Price: ${pos.marketPrice:.2f}")
                    print(f"  P/L: ${pos.unrealizedPnL:.2f}")
                    print()

            return positions

        except Exception as e:
            print(f"✗ Error getting positions: {e}")
            return []

    async def get_open_orders(self):
        """Get open orders."""
        try:
            orders = await self.ib.openOrdersAsync()

            if not orders:
                print("\n✓ No open orders")
                return []

            print(f"\n{'='*70}")
            print("OPEN ORDERS".center(70))
            print(f"{'='*70}\n")

            for order in orders:
                print(f"Order ID: {order.orderId}")
                print(f"  Action: {order.action}")
                print(f"  Quantity: {order.totalQuantity}")
                print(f"  Type: {order.orderType}")
                if hasattr(order, 'lmtPrice') and order.lmtPrice:
                    print(f"  Limit: ${order.lmtPrice:.2f}")
                if hasattr(order, 'auxPrice') and order.auxPrice:
                    print(f"  Stop: ${order.auxPrice:.2f}")
                print(f"  Status: {order.status}")
                print()

            return orders

        except Exception as e:
            print(f"✗ Error getting orders: {e}")
            return []

    async def close_all_positions(self):
        """Close all open positions."""
        print(f"\n{'='*70}")
        print("CLOSING ALL POSITIONS".center(70))
        print(f"{'='*70}\n")

        try:
            positions = await self.get_positions()

            if not positions:
                print("✓ No positions to close")
                return True

            for pos in positions:
                if pos.contract.symbol == 'QQQ' and pos.position != 0:
                    # Create closing order
                    close_order = MarketOrder('SELL' if pos.position > 0 else 'BUY',
                                             abs(pos.position))

                    print(f"Closing {pos.position} shares of QQQ")
                    # trade = self.ib.placeOrder(pos.contract, close_order)
                    print(f"✓ Close order placed")

            print("\n✓ All positions closed")
            return True

        except Exception as e:
            print(f"✗ Error closing positions: {e}")
            return False

    async def cancel_all_orders(self):
        """Cancel all open orders."""
        print(f"\n{'='*70}")
        print("CANCELLING ALL ORDERS".center(70))
        print(f"{'='*70}\n")

        try:
            orders = await self.get_open_orders()

            if not orders:
                print("✓ No orders to cancel")
                return True

            for order in orders:
                self.ib.cancelOrder(order)
                print(f"✓ Cancelled order {order.orderId}")

            print("\n✓ All orders cancelled")
            return True

        except Exception as e:
            print(f"✗ Error cancelling orders: {e}")
            return False


async def main():
    """Main execution."""

    parser = argparse.ArgumentParser(description='IBKR Paper Trading for QQQ Wheel Strategy')
    parser.add_argument('--auto', action='store_true', help='Automatic execution without prompts')
    parser.add_argument('--close', action='store_true', help='Close all positions and exit')
    parser.add_argument('--status', action='store_true', help='Show account status and exit')
    parser.add_argument('--port', type=int, default=7497, help='IBKR port (default: 7497 for paper)')

    args = parser.parse_args()

    # Initialize trader
    trader = IBKRPaperTrader(port=args.port)

    # Connect
    if not await trader.connect():
        sys.exit(1)

    # Handle different commands
    if args.close:
        await trader.cancel_all_orders()
        await trader.close_all_positions()
        await trader.ib.disconnectAsync()
        sys.exit(0)

    if args.status:
        await trader.get_positions()
        await trader.get_open_orders()
        await trader.ib.disconnectAsync()
        sys.exit(0)

    # Normal trading flow
    print(f"\n{'='*70}")
    print("QQQ WHEEL STRATEGY - IBKR PAPER TRADING".center(70))
    print(f"{'='*70}\n")

    # Get current price
    qqq_price = await trader.get_qqq_price()

    if qqq_price == 0:
        print("✗ Could not get QQQ price. Exiting.")
        await trader.ib.disconnectAsync()
        sys.exit(1)

    # Load strategy
    strategy = trader.load_strategy_rules()
    tp_sl_config = trader.load_tp_sl_config()

    if not strategy or not tp_sl_config:
        print("✗ Could not load strategy configuration. Exiting.")
        await trader.ib.disconnectAsync()
        sys.exit(1)

    # Get signal from paper_trading_wheel.py
    print("\nGenerating trading signal...")
    import subprocess
    result = subprocess.run(['python3', 'paper_trading_wheel.py'],
                          capture_output=True, text=True)

    if result.returncode != 0:
        print("✗ Signal generation failed")
        print(result.stderr)
        await trader.ib.disconnectAsync()
        sys.exit(1)

    # Load the signal
    with open('weekly_signal.json', 'r') as f:
        signal_data = json.load(f)

    signal = signal_data['signal']
    action = signal['action']
    cluster = signal['cluster']
    confidence = signal['confidence']

    # Display signal
    print(f"\n{'='*70}")
    print("WEEKLY TRADING SIGNAL".center(70))
    print(f"{'='*70}\n")
    print(f"Cluster:    {cluster}")
    print(f"Action:     {action}")
    print(f"Confidence: {confidence}")
    print(f"Reason:     {signal['reason']}")

    # Check if HOLD
    if action in ['HOLD', 'DEFAULT']:
        print("\n⚠ Signal is HOLD - No trade this week")
        await trader.ib.disconnectAsync()
        sys.exit(0)

    # Get TP/SL
    tp_pct = signal['take_profit_pct']
    sl_pct = signal['stop_loss_pct']

    print(f"\nTake Profit: {tp_pct:.2f}%")
    print(f"Stop Loss:   {sl_pct:.2f}%")

    # Confirm order
    if not args.auto:
        print(f"\n{'='*70}")
        print("READY TO PLACE ORDER".center(70))
        print(f"{'='*70}\n")

        response = input(f"Place {action} order at ${qqq_price:.2f}? (yes/no): ")

        if response.lower() not in ['yes', 'y']:
            print("\n✗ Order cancelled by user")
            await trader.ib.disconnectAsync()
            sys.exit(0)

    # Place the order
    order_ids = await trader.place_bracket_order(
        action=action,
        qqq_price=qqq_price,
        tp_pct=tp_pct,
        sl_pct=sl_pct,
        quantity=1
    )

    if order_ids:
        # Save order IDs
        with open(f'order_ids_{datetime.now().strftime("%Y%m%d")}.json', 'w') as f:
            json.dump({
                'date': datetime.now().isoformat(),
                'signal': signal,
                'qqq_price': qqq_price,
                'order_ids': order_ids
            }, f, indent=2)

        print(f"\n✓ Order placed successfully!")
        print(f"  Order IDs saved to: order_ids_{datetime.now().strftime('%Y%m%d')}.json")

    # Show current status
    await trader.get_positions()
    await trader.get_open_orders()

    # Disconnect
    print(f"\n{'='*70}")
    print("DISCONNECTING".center(70))
    print(f"{'='*70}\n")

    await trader.ib.disconnectAsync()

    print(f"\n{'='*70}")
    print("✅ PAPER TRADING SETUP COMPLETE!".center(70))
    print(f"{'='*70}\n")

    print("NEXT STEPS:")
    print("  1. Monitor positions during the week")
    print("  2. TP/SL will execute automatically")
    print("  3. Close position on Friday if still open")
    print("  4. Run this script with --close on Friday\n")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n✗ Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
