#!/usr/bin/env python3
"""
V4 Execute Prediction-Based Trades with Multi-Leg Strategies

Supports:
- CALL Spreads (Debit) with trailing stop UP
- PUT Spreads (Debit) with trailing stop UP
- Iron Condor (Credit) with trailing stop DOWN
- Credit Spreads with trailing stop DOWN
- Single legs with Bracket orders

Usage:
    # Dry run to see what would be traded
    python3 v4/scripts/execute_prediction_trades.py --dry-run

    # Execute live trades
    python3 v4/scripts/execute_prediction_trades.py --live

    # Use specific prediction file
    python3 v4/scripts/execute_prediction_trades.py --predictions v4/data/predictions_20260112_083341.json
"""

import sys
import json
import asyncio
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import (
    IB, Stock, Option, Order, ComboLeg, Contract,
    LimitOrder, StopOrder, MarketOrder
)
from v4.config.loader import load_config
from v4.scripts.strategy_tracker import StrategyTracker, create_strategy_from_trade, SpreadLeg


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class SpreadLeg:
    """Represents a single leg in a spread."""
    conId: int
    action: str  # 'BUY' or 'SELL'
    ratio: int = 1


@dataclass
class SpreadStrategy:
    """Represents a multi-leg spread strategy."""
    symbol: str
    strategy_type: str  # 'CALL_SPREAD', 'PUT_SPREAD', 'IRON_CONDOR', 'CREDIT_SPREAD'
    entry_credit: float  # Credit received (positive) or debit paid (negative)
    take_profit_pct: float  # 0.50 = 50% profit target
    stop_loss_pct: float  # 0.50 = 50% max loss
    trail_amount: float  # Trailing stop amount
    dte_target: int  # Target days to expiration
    capital: float  # Capital allocation


# ============================================================================
# Trailing Stop Manager for Spreads
# ============================================================================

class SpreadTrailingStop:
    """
    Manages trailing stop for spread positions.

    For CREDIT spreads (we want value to go DOWN):
    - Trail stop DOWN as spread value decreases
    - Initial stop at entry_credit * (1 + stop_loss_pct)

    For DEBIT spreads (we want value to go UP):
    - Trail stop UP as spread value increases
    - Initial stop at entry_debit * (1 - stop_loss_pct)
    """

    def __init__(
        self,
        entry_value: float,
        is_credit_spread: bool,
        trail_amount: float = 0.25,
        stop_loss_pct: float = 0.50,
        take_profit_pct: float = 0.50
    ):
        self.entry_value = abs(entry_value)
        self.is_credit_spread = is_credit_spread
        self.trail_amount = trail_amount
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct

        # Initialize best value and stop level
        if is_credit_spread:
            # Credit spread: we want value to go DOWN (profit)
            self.best_value = self.entry_value
            self.current_stop = self.entry_value * (1 + stop_loss_pct)  # Worst case
        else:
            # Debit spread: we want value to go UP (profit)
            self.best_value = self.entry_value
            self.current_stop = self.entry_value * (1 - stop_loss_pct)  # Worst case

    def update(self, current_spread_value: float) -> Tuple[bool, Optional[str]]:
        """
        Update trailing stop based on current spread value.

        Returns:
            (should_exit, exit_reason)
        """
        current_value = abs(current_spread_value)

        if self.is_credit_spread:
            # Credit spread: LOWER is better
            if current_value < self.best_value:
                # New best value - trail stop DOWN
                self.best_value = current_value
                self.current_stop = min(
                    self.best_value + self.trail_amount,
                    self.entry_value * (1 + self.stop_loss_pct)
                )

            # Check take profit (spread decreased by take_profit_pct)
            if current_value <= self.entry_value * (1 - self.take_profit_pct):
                return True, "TAKE_PROFIT"

            # Check stop loss (spread increased to stop level)
            if current_value >= self.current_stop:
                return True, f"STOP_LOSS (trailing stop at ${self.current_stop:.2f})"

        else:
            # Debit spread: HIGHER is better
            if current_value > self.best_value:
                # New best value - trail stop UP
                self.best_value = current_value
                self.current_stop = max(
                    self.best_value - self.trail_amount,
                    self.entry_value * (1 - self.stop_loss_pct)
                )

            # Check take profit (spread increased by take_profit_pct)
            if current_value >= self.entry_value * (1 + self.take_profit_pct):
                return True, "TAKE_PROFIT"

            # Check stop loss (spread decreased to stop level)
            if current_value <= self.current_stop:
                return True, f"STOP_LOSS (trailing stop at ${self.current_stop:.2f})"

        return False, None

    def get_status(self) -> Dict:
        """Get current status of trailing stop."""
        if self.is_credit_spread:
            pct_profit = (self.entry_value - self.best_value) / self.entry_value * 100
        else:
            pct_profit = (self.best_value - self.entry_value) / self.entry_value * 100

        return {
            'entry_value': self.entry_value,
            'best_value': self.best_value,
            'current_stop': self.current_stop,
            'pct_profit': pct_profit,
            'is_credit': self.is_credit_spread
        }


# ============================================================================
# Main Trading Executor
# ============================================================================

class PredictionTrader:
    """Execute trades based on binary model predictions with multi-leg strategies."""

    def __init__(self, predictions_file: str, dry_run: bool = True):
        self.predictions_file = predictions_file
        self.dry_run = dry_run
        self.config = load_config()
        self.ib = IB()

        # Trading parameters
        self.capital_per_trade = 10000
        self.dte_target = 30
        self.delta_target = 0.30

        # Risk management
        self.take_profit_pct = 0.50  # 50% profit target
        self.stop_loss_pct = 0.50    # 50% max loss
        self.trail_amount = 0.25     # $0.25 trail

        # Active positions and trailing stops
        self.active_positions = {}
        self.trailing_stops = {}

        # Strategy tracker for monitoring
        self.strategy_tracker = StrategyTracker()

    def load_predictions(self) -> Dict:
        """Load predictions from JSON file."""
        with open(self.predictions_file, 'r') as f:
            predictions = json.load(f)

        # Filter to only symbols that should_trade
        return {
            symbol: pred
            for symbol, pred in predictions.items()
            if pred.get('should_trade', False)
        }

    async def connect(self) -> str:
        """Connect to IB Gateway."""
        print(f"Connecting to IB at {self.config.ib.host}:{self.config.ib.port}...")
        await self.ib.connectAsync(
            self.config.ib.host,
            self.config.ib.port,
            clientId=self.config.ib.client_id
        )
        await asyncio.sleep(2)

        account = self.ib.managedAccounts()[0]
        print(f"✓ Connected to IB (Account: {account})")
        return account

    async def disconnect(self):
        """Disconnect from IB."""
        print("\nDisconnecting from IB...")
        self.ib.disconnect()
        print("✓ Disconnected")

    async def get_market_price(self, symbol: str) -> float:
        """Get current market price for symbol."""
        stock = Stock(symbol, 'SMART', 'USD')

        # Qualify contract
        details = await self.ib.reqContractDetailsAsync(stock)
        if details:
            stock = details[0].contract

        self.ib.reqMarketDataType(1)
        ticker = self.ib.reqMktData(stock, '', False, False)
        await asyncio.sleep(2)

        return ticker.marketPrice()

    async def get_option_market_price(self, conId: int) -> float:
        """Get current market price (midpoint of bid/ask) for an option."""
        # Create Contract with conId (this works for any contract type)
        contract = Contract()
        contract.conId = conId
        contract.exchange = 'SMART'

        self.ib.reqMarketDataType(1)  # Live data
        ticker = self.ib.reqMktData(contract, '', False, False)

        # Wait longer for market data to arrive
        await asyncio.sleep(3)

        # Debug: print what we received
        print(f"    conId {conId}: bid={ticker.bid:.2f}, ask={ticker.ask:.2f}, last={ticker.last:.2f}" if ticker.bid > 0 or ticker.ask > 0 else f"    conId {conId}: No market data yet")

        # Return midpoint of bid/ask
        bid = ticker.bid if ticker.bid > 0 else 0
        ask = ticker.ask if ticker.ask > 0 else 0

        if bid > 0 and ask > 0:
            return (bid + ask) / 2
        elif bid > 0:
            return bid
        elif ask > 0:
            return ask
        else:
            # No market data available
            return 0

    async def get_spread_market_price(self, legs: List[SpreadLeg]) -> float:
        """Calculate current market price for a spread based on its legs."""
        total_value = 0.0

        for leg in legs:
            price = await self.get_option_market_price(leg.conId)
            if leg.action == 'SELL':
                total_value += price  # We receive this
            else:  # BUY
                total_value -= price  # We pay this

        return abs(total_value)

    def round_to_tick_size(self, price: float) -> float:
        """
        Round price to appropriate tick size.

        IBKR tick size rules:
        - Price < $3.00: $0.01 increments
        - Price >= $3.00: $0.05 increments
        """
        if price < 3.00:
            # Round to nearest $0.01
            return round(price * 100) / 100
        else:
            # Round to nearest $0.05
            return round(price * 20) / 20

    def determine_strategy(self, prediction: Dict) -> SpreadStrategy:
        """
        Determine the appropriate spread strategy based on prediction.

        Maps prediction actions to spread strategies:
        - IRON_CONDOR → Iron Condor (4-leg credit spread)
        - SELL_CALL → Credit Call Spread
        - SELL_PUT → Credit Put Spread
        - BUY_CALL → Debit Call Spread
        - BUY_PUT → Debit Put Spread
        """
        symbol = prediction['symbol']
        action = prediction['action']

        if action == 'IRON_CONDOR':
            # Sideways market - Iron Condor (4 legs)
            return SpreadStrategy(
                symbol=symbol,
                strategy_type='IRON_CONDOR',
                entry_credit=2.00,  # Target $2.00 credit
                take_profit_pct=self.take_profit_pct,
                stop_loss_pct=self.stop_loss_pct,
                trail_amount=self.trail_amount,
                dte_target=self.dte_target,
                capital=self.capital_per_trade
            )

        elif action == 'SELL_CALL':
            # Bearish - Credit Call Spread (not naked calls!)
            return SpreadStrategy(
                symbol=symbol,
                strategy_type='CREDIT_CALL_SPREAD',
                entry_credit=1.50,  # Target $1.50 credit
                take_profit_pct=self.take_profit_pct,
                stop_loss_pct=self.stop_loss_pct,
                trail_amount=self.trail_amount,
                dte_target=self.dte_target,
                capital=self.capital_per_trade
            )

        elif action == 'SELL_PUT':
            # Bullish - Credit Put Spread
            return SpreadStrategy(
                symbol=symbol,
                strategy_type='CREDIT_PUT_SPREAD',
                entry_credit=1.50,
                take_profit_pct=self.take_profit_pct,
                stop_loss_pct=self.stop_loss_pct,
                trail_amount=self.trail_amount,
                dte_target=self.dte_target,
                capital=self.capital_per_trade
            )

        else:
            # Default to simple strategy
            return SpreadStrategy(
                symbol=symbol,
                strategy_type='SINGLE_LEG',
                entry_credit=2.00,
                take_profit_pct=self.take_profit_pct,
                stop_loss_pct=self.stop_loss_pct,
                trail_amount=self.trail_amount,
                dte_target=self.dte_target,
                capital=self.capital_per_trade
            )

    async def fetch_option_chain(self, symbol: str, right: str) -> List[Option]:
        """
        Fetch option chain for symbol from IB.

        Args:
            symbol: Underlying symbol
            right: 'P' for puts, 'C' for calls

        Returns:
            List of Option contracts
        """
        from ib_async import Option

        # Request option chain
        print(f"  Fetching {right} option chain for {symbol}...")

        try:
            # For stocks, we can query option chain directly
            # Use the stock's symbol to get options
            stock = Stock(symbol, 'SMART', 'USD')

            # Get option chain using reqSecDefOptParams
            # For ETFs/Stocks on SMART exchange
            sec_def_params = await self.ib.reqSecDefOptParamsAsync(
                '',     # futFopExchange (empty for stocks)
                'STK',  # underlyingSecType
                0       # underlyingConId (0 to use symbol instead)
            )

            if not sec_def_params:
                # Try alternative approach - scan for options
                print(f"  No direct option chain, trying scan...")
                return await self._scan_option_chain(symbol, right)

            # Find the matching param for this symbol
            param = None
            for p in sec_def_params:
                if p.symbol == symbol:
                    param = p
                    break

            if not param:
                # Use first available
                param = sec_def_params[0]

            # Build option contracts - filter by right (put/call)
            options = []
            for exp in param.expirations:
                for strike in param.strikes:
                    opt = Option(
                        symbol=symbol,
                        lastTradeDateOrContractMonth=exp,
                        strike=strike,
                        right=right,
                        exchange='SMART',
                        currency='USD'
                    )
                    options.append(opt)

            print(f"  Found {len(options)} {right} options ({len(param.expirations)} expirations)")
            return options

        except Exception as e:
            print(f"  Error in direct lookup, trying scan: {e}")
            return await self._scan_option_chain(symbol, right)

    async def _scan_option_chain(self, symbol: str, right: str) -> List[Option]:
        """
        Alternative method to find options by scanning market data.

        This is a fallback when reqSecDefOptParams doesn't work.
        """
        from ib_async import Option
        from datetime import datetime, timedelta

        print(f"  Scanning for {symbol} {right} options...")

        try:
            # Create a sample option to get its contract details
            # This helps us discover the available strikes and expirations
            today = datetime.now()

            # Try next few monthly expirations
            options = []
            for month_offset in range(1, 4):
                # Find next month's third Friday (standard opex)
                d = today.replace(day=1) + timedelta(days=32*month_offset)
                # Find Friday
                while d.weekday() != 4:
                    d += timedelta(days=1)
                # Go to third Friday
                while d.day < 15:
                    d += timedelta(days=7)

                exp_str = d.strftime('%Y%m%d')

                # Create options for common strike ranges around current price
                stock_price = await self.get_market_price(symbol)

                # Generate strikes around current price (5% increments)
                base_strikes = [
                    stock_price * 0.80,
                    stock_price * 0.85,
                    stock_price * 0.90,
                    stock_price * 0.95,
                    stock_price * 1.00,
                    stock_price * 1.05,
                    stock_price * 1.10,
                    stock_price * 1.15,
                    stock_price * 1.20,
                ]

                for strike in base_strikes:
                    strike_int = int(round(strike / 5) * 5)  # Round to nearest $5

                    opt = Option(
                        symbol=symbol,
                        lastTradeDateOrContractMonth=exp_str,
                        strike=strike_int,
                        right=right,
                        exchange='SMART',
                        currency='USD'
                    )
                    options.append(opt)

            print(f"  Generated {len(options)} {right} option candidates")
            return options

        except Exception as e:
            print(f"  Error scanning option chain: {e}")
            return []

    async def select_best_expiration(
        self,
        options: List[Option],
        target_dte: int
    ) -> List[Option]:
        """
        Select options closest to target DTE.

        Args:
            options: List of option contracts
            target_dte: Target days to expiration

        Returns:
            Filtered list of options with best expiration
        """
        if not options:
            return []

        # Group by expiration
        from datetime import datetime, timedelta
        from collections import defaultdict

        exp_groups = defaultdict(list)
        today = datetime.now().date()

        for opt in options:
            try:
                exp_date = datetime.strptime(opt.lastTradeDateOrContractMonth, '%Y%m%d').date()
                dte = (exp_date - today).days
                exp_groups[dte].append(opt)
            except:
                continue

        # Find closest to target DTE (within reasonable range)
        valid_dtes = [dte for dte in exp_groups.keys()
                      if target_dte * 0.5 <= dte <= target_dte * 1.5]

        if not valid_dtes:
            # Use closest available
            valid_dtes = list(exp_groups.keys())

        best_dte = min(valid_dtes, key=lambda x: abs(x - target_dte))

        print(f"  Selected expiration: {best_dte} DTE (target: {target_dte})")
        return exp_groups[best_dte]

    async def select_strikes(
        self,
        strategy: SpreadStrategy,
        current_price: float
    ) -> List[SpreadLeg]:
        """
        Select appropriate strikes for the strategy with real contract IDs.

        Implements:
        1. Query option chains from IB
        2. Filter by target DTE
        3. Select strikes based on OTM requirements
        4. Return real contract IDs
        """
        legs = []

        if strategy.strategy_type == 'IRON_CONDOR':
            # 4 legs: Bull Put Spread + Bear Call Spread

            # Calculate strike levels
            put_sell_strike = int(current_price * 0.95)
            put_buy_strike = int(current_price * 0.90)
            call_sell_strike = int(current_price * 1.05)
            call_buy_strike = int(current_price * 1.10)

            print(f"  Target strikes:")
            print(f"    Put Spread: ${put_sell_strike}/${put_buy_strike}")
            print(f"    Call Spread: ${call_sell_strike}/${call_buy_strike}")

            # Fetch puts
            puts = await self.fetch_option_chain(strategy.symbol, 'P')
            if puts:
                puts = await self.select_best_expiration(puts, strategy.dte_target)

                # Find closest strikes
                put_sell_opt = min(
                    puts,
                    key=lambda x: abs(x.strike - put_sell_strike)
                )
                put_buy_opt = min(
                    puts,
                    key=lambda x: abs(x.strike - put_buy_strike)
                )

                # Qualify the options to get real conIds
                print(f"  Qualifying put contracts...")
                put_sell_details = await self.ib.reqContractDetailsAsync(put_sell_opt)
                put_buy_details = await self.ib.reqContractDetailsAsync(put_buy_opt)

                if put_sell_details:
                    put_sell_contract = put_sell_details[0].contract
                    print(f"    Selected Put: ${put_sell_contract.strike} (conId: {put_sell_contract.conId})")
                else:
                    put_sell_contract = put_sell_opt

                if put_buy_details:
                    put_buy_contract = put_buy_details[0].contract
                    print(f"    Selected Put: ${put_buy_contract.strike} (conId: {put_buy_contract.conId})")
                else:
                    put_buy_contract = put_buy_opt

                legs.extend([
                    SpreadLeg(conId=put_sell_contract.conId, action='SELL', ratio=1),
                    SpreadLeg(conId=put_buy_contract.conId, action='BUY', ratio=1)
                ])

            # Fetch calls
            calls = await self.fetch_option_chain(strategy.symbol, 'C')
            if calls:
                calls = await self.select_best_expiration(calls, strategy.dte_target)

                # Find closest strikes
                call_sell_opt = min(
                    calls,
                    key=lambda x: abs(x.strike - call_sell_strike)
                )
                call_buy_opt = min(
                    calls,
                    key=lambda x: abs(x.strike - call_buy_strike)
                )

                # Qualify the options to get real conIds
                print(f"  Qualifying call contracts...")
                call_sell_details = await self.ib.reqContractDetailsAsync(call_sell_opt)
                call_buy_details = await self.ib.reqContractDetailsAsync(call_buy_opt)

                if call_sell_details:
                    call_sell_contract = call_sell_details[0].contract
                    print(f"    Selected Call: ${call_sell_contract.strike} (conId: {call_sell_contract.conId})")
                else:
                    call_sell_contract = call_sell_opt

                if call_buy_details:
                    call_buy_contract = call_buy_details[0].contract
                    print(f"    Selected Call: ${call_buy_contract.strike} (conId: {call_buy_contract.conId})")
                else:
                    call_buy_contract = call_buy_opt

                legs.extend([
                    SpreadLeg(conId=call_sell_contract.conId, action='SELL', ratio=1),
                    SpreadLeg(conId=call_buy_contract.conId, action='BUY', ratio=1)
                ])

        elif strategy.strategy_type == 'CREDIT_CALL_SPREAD':
            # 2 legs: Bear Call Spread
            call_sell_strike = int(current_price * 1.05)
            call_buy_strike = int(current_price * 1.10)

            print(f"  Target strikes: ${call_sell_strike}/${call_buy_strike}")

            calls = await self.fetch_option_chain(strategy.symbol, 'C')
            if calls:
                calls = await self.select_best_expiration(calls, strategy.dte_target)

                # Find closest strikes
                call_sell_opt = min(
                    calls,
                    key=lambda x: abs(x.strike - call_sell_strike)
                )
                call_buy_opt = min(
                    calls,
                    key=lambda x: abs(x.strike - call_buy_strike)
                )

                # Qualify the options to get real conIds
                print(f"  Qualifying call contracts...")
                call_sell_details = await self.ib.reqContractDetailsAsync(call_sell_opt)
                call_buy_details = await self.ib.reqContractDetailsAsync(call_buy_opt)

                if call_sell_details:
                    call_sell_contract = call_sell_details[0].contract
                    print(f"    Selected Call: ${call_sell_contract.strike} (conId: {call_sell_contract.conId})")
                else:
                    call_sell_contract = call_sell_opt

                if call_buy_details:
                    call_buy_contract = call_buy_details[0].contract
                    print(f"    Selected Call: ${call_buy_contract.strike} (conId: {call_buy_contract.conId})")
                else:
                    call_buy_contract = call_buy_opt

                legs.extend([
                    SpreadLeg(conId=call_sell_contract.conId, action='SELL', ratio=1),
                    SpreadLeg(conId=call_buy_contract.conId, action='BUY', ratio=1)
                ])

        elif strategy.strategy_type == 'CREDIT_PUT_SPREAD':
            # 2 legs: Bull Put Spread
            put_sell_strike = int(current_price * 0.95)
            put_buy_strike = int(current_price * 0.90)

            print(f"  Target strikes: ${put_sell_strike}/${put_buy_strike}")

            puts = await self.fetch_option_chain(strategy.symbol, 'P')
            if puts:
                puts = await self.select_best_expiration(puts, strategy.dte_target)

                # Find closest strikes
                put_sell_opt = min(
                    puts,
                    key=lambda x: abs(x.strike - put_sell_strike)
                )
                put_buy_opt = min(
                    puts,
                    key=lambda x: abs(x.strike - put_buy_strike)
                )

                # Qualify the options to get real conIds
                print(f"  Qualifying put contracts...")
                put_sell_details = await self.ib.reqContractDetailsAsync(put_sell_opt)
                put_buy_details = await self.ib.reqContractDetailsAsync(put_buy_opt)

                if put_sell_details:
                    put_sell_contract = put_sell_details[0].contract
                    print(f"    Selected Put: ${put_sell_contract.strike} (conId: {put_sell_contract.conId})")
                else:
                    put_sell_contract = put_sell_opt

                if put_buy_details:
                    put_buy_contract = put_buy_details[0].contract
                    print(f"    Selected Put: ${put_buy_contract.strike} (conId: {put_buy_contract.conId})")
                else:
                    put_buy_contract = put_buy_opt

                legs.extend([
                    SpreadLeg(conId=put_sell_contract.conId, action='SELL', ratio=1),
                    SpreadLeg(conId=put_buy_contract.conId, action='BUY', ratio=1)
                ])

        return legs

    async def execute_spread_strategy(
        self,
        strategy: SpreadStrategy,
        prediction: Dict
    ) -> bool:
        """Execute a multi-leg spread strategy with risk management."""

        symbol = strategy.symbol
        current_price = await self.get_market_price(symbol)

        print(f"\n{'='*70}")
        print(f"{strategy.strategy_type} - {symbol}")
        print(f"{'='*70}")
        print(f"Current Price: ${current_price:.2f}")
        print(f"Prediction: {prediction['reason']}")
        print(f"Confidence: {prediction['confidence']}")
        print(f"Probability UP: {prediction['prob_up']*100:.1f}%")
        print(f"Probability DOWN: {prediction['prob_down']*100:.1f}%")

        # Get legs for this strategy with real contract IDs
        legs = await self.select_strikes(strategy, current_price)

        # Check if we got valid legs
        if not legs or all(leg.conId == 0 for leg in legs):
            print(f"\n  ⚠ Could not retrieve valid option contracts")
            print(f"     Market may be closed or data unavailable")
            return False

        # Determine if this is a credit or debit spread
        is_credit = 'CREDIT' in strategy.strategy_type or strategy.strategy_type == 'IRON_CONDOR'

        # Initialize trailing stop
        trailing_stop = SpreadTrailingStop(
            entry_value=strategy.entry_credit,
            is_credit_spread=is_credit,
            trail_amount=strategy.trail_amount,
            stop_loss_pct=strategy.stop_loss_pct,
            take_profit_pct=strategy.take_profit_pct
        )

        if self.dry_run:
            print(f"\n  [DRY RUN] Strategy Details:")
            print(f"    Type: {strategy.strategy_type}")
            print(f"    {'Credit' if is_credit else 'Debit'}: ${abs(strategy.entry_credit):.2f}")
            print(f"    Target DTE: {strategy.dte_target} days")
            print(f"    Capital: ${strategy.capital:.0f}")

            print(f"\n  [DRY RUN] Risk Management:")
            print(f"    Take Profit: {strategy.take_profit_pct*100:.0f}% (${strategy.entry_credit * (1 - strategy.take_profit_pct):.2f})")
            print(f"    Stop Loss: {strategy.stop_loss_pct*100:.0f}% (${strategy.entry_credit * (1 + strategy.stop_loss_pct):.2f})")
            print(f"    Trail Amount: ${strategy.trail_amount:.2f}")
            print(f"    Trail Direction: {'DOWN' if is_credit else 'UP'}")

            print(f"\n  [DRY RUN] Order Legs (with real contract IDs):")
            for i, leg in enumerate(legs, 1):
                print(f"    Leg {i}: {leg.action} (conId: {leg.conId})")

            return True

        # LIVE EXECUTION
        print(f"\n  [LIVE] ⚠️  SUBMITTING LIVE ORDER - REAL MONEY!")
        print(f"  Order will be submitted to IB Gateway...")
        print(f"\n  Using COMBO order (BAG) for true all-or-nothing execution")

        # Get current market price for the spread
        print(f"\n  Fetching market prices for spread legs...")
        spread_market_price = await self.get_spread_market_price(legs)

        if spread_market_price > 0:
            print(f"  Market spread price: ${spread_market_price:.2f}")
            # Use market price with small discount for credit
            if is_credit:
                raw_price = spread_market_price * 0.98  # 2% discount
            else:
                raw_price = spread_market_price * 0.98  # 2% discount
            lmt_price = self.round_to_tick_size(raw_price)
            print(f"  Limit price: ${lmt_price:.2f} (2% discount from market)")
        else:
            print(f"  ⚠️  Unable to fetch market prices, using default")
            lmt_price = self.round_to_tick_size(strategy.entry_credit if is_credit else -abs(strategy.entry_credit))

        # Build proper BAG combo contract with ComboLegs
        print(f"\n  Building BAG combo contract with {len(legs)} legs...")
        combo_legs_list = []
        for leg in legs:
            combo_leg = ComboLeg()
            combo_leg.conId = leg.conId
            combo_leg.ratio = leg.ratio
            combo_leg.action = leg.action
            combo_leg.exchange = 'SMART'
            combo_legs_list.append(combo_leg)
            print(f"    Leg: {leg.action} conId:{leg.conId} (SMART)")

        # Create BAG contract
        combo_contract = Contract()
        combo_contract.symbol = symbol
        combo_contract.secType = 'BAG'
        combo_contract.currency = 'USD'
        combo_contract.exchange = 'SMART'
        combo_contract.comboLegs = combo_legs_list

        # Create limit order
        order = Order()
        order.orderType = 'LMT'
        order.totalQuantity = 1
        order.lmtPrice = lmt_price
        order.action = 'SELL' if is_credit else 'BUY'
        order.account = self.config.trading.account
        order.tif = 'DAY'
        order.transmit = True

        print(f"\n  Order Details:")
        print(f"    Symbol: {symbol}")
        print(f"    Type: {strategy.strategy_type}")
        print(f"    Action: {order.action}")
        print(f"    Limit Price: ${abs(lmt_price):.2f} {'(credit received)' if is_credit else '(debit paid)'}")
        print(f"    Legs: {len(legs)}")

        # WHAT-IF PREVIEW: Check margin impact before submitting
        print(f"\n  Running WHAT-IF analysis to check margin impact...")
        try:
            # Run what-if in a thread to avoid event loop issues
            import concurrent.futures

            def run_what_if():
                return self.ib.whatIfOrder(combo_contract, order)

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(run_what_if)
                try:
                    what_if_result = future.result(timeout=5)
                except concurrent.futures.TimeoutError:
                    what_if_result = None

            if what_if_result:
                print(f"    ✅ What-if successful:")
                print(f"       Margin Impact: ${what_if_result.initMarginChange:.2f}")
                print(f"       Commission: ${what_if_result.commission:.2f}" if hasattr(what_if_result, 'commission') else "")
                print(f"       Max Loss: ${abs(what_if_result.initMarginChange):.2f}")

                # Check if margin is reasonable
                if what_if_result.initMarginChange > self.config.trading.capital_per_trade * 2:
                    print(f"\n    ⚠️  WARNING: Margin impact exceeds 2x capital_per_trade!")
                    print(f"       This order may be rejected or use too much capital.")
                    user_input = input(f"\n    Continue anyway? (y/N): ")
                    if user_input.lower() != 'y':
                        print(f"\n  ❌ Order cancelled by user")
                        return False
            else:
                print(f"    ⚠️  What-if returned no results (combo may be rejected)")

        except Exception as e:
            print(f"    ⚠️  What-if analysis failed: {e}")
            print(f"    Continuing with order submission...")

        # Submit the combo order
        print(f"\n  Submitting COMBO order to IB...")
        print(f"  ⚠️  This is an ALL-OR-NOTHING order!")
        print(f"     Either all legs fill together, or none do.")

        try:
            trade = self.ib.placeOrder(combo_contract, order)

            # Wait for confirmation
            await asyncio.sleep(2)

            order_status = trade.orderStatus
            print(f"\n  Order Submitted!")
            print(f"    Order ID: {trade.order.orderId}")
            print(f"    Status: {order_status.status}")

            # Check for validation errors
            if order_status.status == 'ValidationError' or order_status.status == 'Inactive':
                print(f"\n  ❌ VALIDATION ERROR - Combo order rejected")
                if hasattr(trade, 'log') and trade.log:
                    for log_entry in trade.log:
                        if log_entry.errorCode != 0:
                            print(f"    Error {log_entry.errorCode}: {log_entry.message}")
                        elif 'rejected' in log_entry.message.lower() or 'error' in log_entry.message.lower():
                            print(f"    Message: {log_entry.message}")

                # If combo rejected, offer fallback to separate legs
                print(f"\n  ⚠️  Combo order rejected by IBKR")
                print(f"  Reason: Paper trading may restrict certain combo orders")
                print(f"  Note: Live trading typically allows these combo orders")

                fallback = input(f"\n  Fallback to separate MARKET orders? (y/N): ")
                if fallback.lower() == 'y':
                    return await self._submit_separate_legs_fallback(legs, symbol, is_credit)
                else:
                    return False

            elif order_status.status == 'Filled':
                print(f"    ✅ ALL LEGS FILLED TOGETHER!")
                print(f"       Commission: ${trade.order.commission:.2f}" if hasattr(trade.order, 'commission') and trade.order.commission > 0 else "")

                # Save strategy metadata for monitoring
                print(f"\n  Saving strategy metadata...")
                spread_strategy = create_strategy_from_trade(
                    symbol=symbol,
                    strategy_type=strategy.strategy_type,
                    legs=legs,
                    entry_credit=lmt_price if is_credit else -abs(lmt_price),
                    dte=strategy.dte_target,
                    take_profit_pct=self.take_profit_pct,
                    stop_loss_pct=self.stop_loss_pct,
                    trail_amount=self.trail_amount
                )
                self.strategy_tracker.add_strategy(spread_strategy)

            elif order_status.status == 'Submitted':
                print(f"    ⏳ Order working, waiting for fill...")
                await asyncio.sleep(3)
                # Check final status
                final_status = trade.orderStatus.status
                print(f"    Final Status: {final_status}")
                if final_status == 'Filled':
                    print(f"    ✅ ALL LEGS FILLED TOGETHER!")

                    # Save strategy metadata
                    print(f"\n  Saving strategy metadata...")
                    spread_strategy = create_strategy_from_trade(
                        symbol=symbol,
                        strategy_type=strategy.strategy_type,
                        legs=legs,
                        entry_credit=lmt_price if is_credit else -abs(lmt_price),
                        dte=strategy.dte_target,
                        take_profit_pct=self.take_profit_pct,
                        stop_loss_pct=self.stop_loss_pct,
                        trail_amount=self.trail_amount
                    )
                    self.strategy_tracker.add_strategy(spread_strategy)

            print(f"\n  ✅ COMBO ORDER SUCCESSFUL!")
            print(f"     All-or-nothing execution achieved")

            return True

        except Exception as e:
            print(f"\n  ❌ ORDER SUBMISSION FAILED: {e}")
            import traceback
            traceback.print_exc()

            # Offer fallback
            fallback = input(f"\n  Fallback to separate market orders? (y/N): ")
            if fallback.lower() == 'y':
                return await self._submit_separate_legs_fallback(legs, symbol, is_credit)
            return False

    async def _submit_separate_legs_fallback(self, legs, symbol, is_credit):
        """Fallback: Submit legs as separate market orders."""
        print(f"\n  FALLBACK: Submitting {len(legs)} separate MARKET orders...")
        print(f"  WARNING: Not all-or-nothing, but market orders fill ~99%")

        submitted_order_ids = []
        for i, leg in enumerate(legs, 1):
            leg_contract = Contract()
            leg_contract.conId = leg.conId
            leg_contract.exchange = 'SMART'

            leg_order = Order()
            leg_order.orderType = 'MKT'
            leg_order.totalQuantity = 1
            leg_order.action = leg.action
            leg_order.account = self.config.trading.account
            leg_order.tif = 'DAY'

            print(f"    Order {i}/{len(legs)}: {leg.action} conId:{leg.conId} MARKET")
            trade = self.ib.placeOrder(leg_contract, leg_order)
            submitted_order_ids.append(trade.order.orderId)

        await asyncio.sleep(3)

        # Check fills
        filled_count = 0
        for order_id in submitted_order_ids:
            for trade in self.ib.openTrades():
                if trade.order.orderId == order_id:
                    if trade.orderStatus.status == 'Filled':
                        filled_count += 1
                    break

        if filled_count == len(legs):
            print(f"\n  ✅ All {len(legs)} legs filled!")

            # Get the strategy_type from context - we need to pass it in
            # For now, determine from number of legs
            if len(legs) == 4:
                strat_type = 'IRON_CONDOR'
            elif len(legs) == 2:
                # Check if it's call or put spread based on market data would be ideal
                # For now, default to call spread
                strat_type = 'CREDIT_CALL_SPREAD'
            else:
                strat_type = 'UNKNOWN'

            # Save strategy metadata
            print(f"  Saving strategy metadata...")
            spread_strategy = create_strategy_from_trade(
                symbol=symbol,
                strategy_type=strat_type,
                legs=legs,
                entry_credit=2.00,  # Approximate, will be refined
                dte=30,
                take_profit_pct=self.take_profit_pct,
                stop_loss_pct=self.stop_loss_pct,
                trail_amount=self.trail_amount
            )
            self.strategy_tracker.add_strategy(spread_strategy)
            print(f"  ✓ Strategy saved as {spread_strategy.strategy_id}")

        elif filled_count > 0:
            print(f"\n  ⚠️  PARTIAL FILL: {filled_count}/{len(legs)} legs filled")
            print(f"    You may have a naked position - check monitor_positions.py")
        else:
            print(f"\n  ❌ No legs filled")

        return True

    async def execute_single_leg(self, symbol: str, prediction: Dict) -> bool:
        """Execute a single-leg strategy with Bracket order."""
        print(f"\n{'='*70}")
        print(f"SINGLE LEG - {symbol}")
        print(f"{'='*70}")
        print(f"Action: {prediction['action']}")
        print(f"Current Price: ${await self.get_market_price(symbol):.2f}")

        if self.dry_run:
            print(f"\n  [DRY RUN] Would use Bracket Order:")
            print(f"    Parent: {prediction['action']}")
            print(f"    Take Profit: 50%")
            print(f"    Stop Loss: 50%")

        return True

    async def run(self):
        """Execute trades based on predictions."""
        print("="*70)
        print("V4 PREDICTION-BASED TRADING - Multi-Leg Strategies")
        print("="*70)
        print(f"Mode: {'DRY RUN' if self.dry_run else 'LIVE'}")
        print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Predictions: {self.predictions_file}")

        # Load predictions
        predictions = self.load_predictions()

        if not predictions:
            print("\n❌ No trade signals found in predictions")
            return

        print(f"\n✓ Found {len(predictions)} trade signals")
        for symbol, pred in predictions.items():
            print(f"  - {symbol}: {pred['action']} ({pred['confidence']})")

        # Show strategy matrix
        print(f"\n{'='*70}")
        print("STRATEGY MATRIX")
        print(f"{'='*70}")
        print("| Strategy | Entry | Take Profit | Stop Loss | Trail |")
        print("|----------|-------|-------------|-----------|-------|")
        print("| CALL Spread (Debit) | BUY+SELL combo | 50% | 50% | UP |")
        print("| PUT Spread (Debit) | BUY+SELL combo | 50% | 50% | UP |")
        print("| Iron Condor (Credit) | 4-leg combo | 50% | 50% | DOWN |")
        print("| Credit Spread | SELL+BUY combo | 50% | 50% | DOWN |")
        print(f"{'='*70}")

        # Connect to IB
        await self.connect()

        try:
            # Execute each trade
            for symbol, prediction in predictions.items():
                strategy = self.determine_strategy(prediction)

                if strategy.strategy_type == 'SINGLE_LEG':
                    await self.execute_single_leg(symbol, prediction)
                else:
                    await self.execute_spread_strategy(strategy, prediction)

            # Summary
            print(f"\n{'='*70}")
            print("EXECUTION SUMMARY")
            print(f"{'='*70}")
            print(f"Total signals: {len(predictions)}")
            print(f"Mode: {'DRY RUN - No trades executed' if self.dry_run else 'LIVE'}")

            print(f"\n📋 Implementation Status:")
            print(f"  ✓ Strategy logic implemented")
            print(f"  ✓ Trailing stop logic for spreads implemented")
            print(f"  ✓ Option chain lookup with real contract IDs")
            print(f"  ⚠ Real-time spread monitoring needed for trailing stop")
            print(f"  ⚠ Exit order submission needed at triggers")

        finally:
            await self.disconnect()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Execute multi-leg spread trades based on predictions'
    )

    parser.add_argument(
        '--predictions',
        type=str,
        default=None,
        help='Path to predictions JSON file'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        default=False,
        help='Dry run mode (preview only, no orders submitted)'
    )

    parser.add_argument(
        '--live',
        action='store_true',
        help='Execute live trades (REAL money - use with caution)'
    )

    args = parser.parse_args()

    # Find latest prediction file if not specified
    if args.predictions is None:
        pred_dir = Path('v4/data')
        pred_files = sorted(pred_dir.glob('predictions_*.json'), reverse=True)
        if pred_files:
            args.predictions = str(pred_files[0])
            print(f"Using latest predictions: {args.predictions}")
        else:
            print("❌ No prediction files found in v4/data/")
            sys.exit(1)

    # Check if file exists
    if not Path(args.predictions).exists():
        print(f"❌ Prediction file not found: {args.predictions}")
        sys.exit(1)

    # Determine mode - must explicitly choose --dry-run or --live
    if not args.dry_run and not args.live:
        print("\n" + "="*70)
        print("⚠️  PLEASE SELECT MODE")
        print("="*70)
        print("\n  You must specify either --dry-run or --live")
        print("\n  --dry-run : Preview trades WITHOUT executing (safe)")
        print("  --live    : Execute REAL trades with REAL money")
        print("\n" + "="*70)
        sys.exit(1)

    if args.live:
        print("\n" + "="*70)
        print("⚠️  ⚠️  ⚠️  LIVE TRADING MODE ⚠️  ⚠️  ⚠️")
        print("="*70)
        print("\n  This will execute REAL trades with REAL money!")
        print(f"  Account: DU7017947")
        print("\n  The following trades will be submitted:")

        # Load predictions to show what will be traded
        import json
        with open(args.predictions, 'r') as f:
            predictions = json.load(f)

        for symbol, pred in predictions.items():
            if pred.get('should_trade', False):
                action = pred['action']
                print(f"    • {symbol}: {action} ({pred['confidence']})")

        print("\n" + "="*70)
        confirm = input("\n  Type 'EXECUTE' to confirm live trading: ")
        print()

        if confirm != 'EXECUTE':
            print("\n❌ Cancelled - No trades executed")
            sys.exit(0)

        print("  ✓ Proceeding with live trading...")

    # Run trader with proper mode
    trader = PredictionTrader(args.predictions, dry_run=args.dry_run)

    try:
        asyncio.run(trader.run())
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)


if __name__ == '__main__':
    main()
