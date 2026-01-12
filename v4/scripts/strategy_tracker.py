#!/usr/bin/env python3
"""
V4 Strategy Tracker

Tracks active spread strategies with metadata for monitoring.

Saves/loads strategy information including:
- Strategy type (Iron Condor, Call Spread, Put Spread)
- Entry credit/debit
- Legs (conIds, strikes, actions)
- Take profit level
- Stop loss level
- Trailing stop bands
"""

import json
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Optional


@dataclass
class StrategyLeg:
    """Single leg of a spread strategy."""
    conId: int
    symbol: str
    action: str  # 'BUY' or 'SELL'
    strike: float
    right: str  # 'CALL' or 'PUT'
    expiration: str
    entry_price: float


@dataclass
class SpreadStrategy:
    """A complete spread strategy."""
    strategy_id: str
    symbol: str
    strategy_type: str  # 'IRON_CONDOR', 'CREDIT_CALL_SPREAD', 'CREDIT_PUT_SPREAD'
    entry_credit: float  # Positive for credit, negative for debit
    entry_date: str
    take_profit_level: float  # Price where we take profit
    stop_loss_level: float  # Price where we cut losses
    trail_amount: float  # How much the trailing stop moves
    dte: int
    legs: List[StrategyLeg]

    def calculate_current_value(self, current_leg_prices: dict[int, float]) -> float:
        """Calculate current spread value from individual leg prices."""
        total = 0.0
        for leg in self.legs:
            if leg.conId in current_leg_prices:
                if leg.action == 'SELL':
                    total += current_leg_prices[leg.conId]  # Short leg: add to spread value
                else:  # BUY
                    total -= current_leg_prices[leg.conId]  # Long leg: subtract from spread value
        return total

    def get_unrealized_pnl(self, current_value: float) -> float:
        """Calculate unrealized P&L."""
        if self.entry_credit >= 0:  # Credit spread
            return self.entry_credit - current_value  # Profit = credit received - current value (cost to close)
        else:  # Debit spread
            return current_value - abs(self.entry_credit)  # Profit = current value - debit paid

    def is_take_profit(self, current_value: float) -> bool:
        """Check if take profit level hit."""
        if self.entry_credit >= 0:  # Credit spread: value goes DOWN for profit
            return current_value <= self.take_profit_level
        else:  # Debit spread: value goes UP for profit
            return current_value >= self.take_profit_level

    def is_stop_loss(self, current_value: float) -> bool:
        """Check if stop loss level hit."""
        if self.entry_credit >= 0:  # Credit spread: value goes UP for loss
            return current_value >= self.stop_loss_level
        else:  # Debit spread: value goes DOWN for loss
            return current_value <= self.stop_loss_level


class StrategyTracker:
    """Manages active spread strategies."""

    def __init__(self, data_dir: str = 'v4/data'):
        self.data_dir = Path(data_dir)
        self.strategies_file = self.data_dir / 'active_strategies.json'
        self.strategies: dict[str, SpreadStrategy] = {}
        self.load_strategies()

    def load_strategies(self):
        """Load strategies from JSON file."""
        if self.strategies_file.exists():
            with open(self.strategies_file, 'r') as f:
                data = json.load(f)
                for strat_id, strat_data in data.items():
                    legs = [StrategyLeg(**leg) for leg in strat_data['legs']]
                    strat_data['legs'] = legs
                    self.strategies[strat_id] = SpreadStrategy(**strat_data)

    def save_strategies(self):
        """Save strategies to JSON file."""
        data = {}
        for strat_id, strategy in self.strategies.items():
            strat_dict = asdict(strategy)
            strat_dict['legs'] = [asdict(leg) for leg in strategy.legs]
            data[strat_id] = strat_dict

        self.strategies_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.strategies_file, 'w') as f:
            json.dump(data, f, indent=2)

    def add_strategy(self, strategy: SpreadStrategy):
        """Add a new strategy."""
        self.strategies[strategy.strategy_id] = strategy
        self.save_strategies()
        print(f"✓ Strategy saved: {strategy.strategy_id}")

    def remove_strategy(self, strategy_id: str):
        """Remove a strategy (e.g., when closed)."""
        if strategy_id in self.strategies:
            del self.strategies[strategy_id]
            self.save_strategies()
            print(f"✓ Strategy removed: {strategy_id}")

    def get_strategy(self, strategy_id: str) -> Optional[SpreadStrategy]:
        """Get a strategy by ID."""
        return self.strategies.get(strategy_id)

    def get_all_strategies(self) -> List[SpreadStrategy]:
        """Get all active strategies."""
        return list(self.strategies.values())

    def find_strategies_by_symbol(self, symbol: str) -> List[SpreadStrategy]:
        """Find all strategies for a symbol."""
        return [s for s in self.strategies.values() if s.symbol == symbol]


def create_strategy_from_trade(
    symbol: str,
    strategy_type: str,
    legs: List,  # SpreadLeg objects with conId
    entry_credit: float,
    dte: int,
    take_profit_pct: float = 0.50,
    stop_loss_pct: float = 0.50,
    trail_amount: float = 0.25
) -> SpreadStrategy:
    """
    Create a SpreadStrategy from trade execution data.

    Args:
        symbol: Underlying symbol
        strategy_type: IRON_CONDOR, CREDIT_CALL_SPREAD, etc.
        legs: List of SpreadLeg objects
        entry_credit: Premium received (positive) or paid (negative)
        dte: Days to expiration
        take_profit_pct: Take profit as % of entry (default 0.50 = 50%)
        stop_loss_pct: Stop loss as % of entry (default 0.50 = 50%)
        trail_amount: Trailing stop amount
    """
    strategy_id = f"{symbol}_{strategy_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    # Calculate take profit and stop loss levels
    if entry_credit >= 0:  # Credit spread
        take_profit_level = entry_credit * (1 - take_profit_pct)  # Target: 50% of credit
        stop_loss_level = entry_credit * (1 + stop_loss_pct)  # Max loss: 1.5x credit
    else:  # Debit spread
        take_profit_level = abs(entry_credit) * (1 + take_profit_pct)  # Target: 1.5x debit
        stop_loss_level = abs(entry_credit) * (1 - stop_loss_pct)  # Max loss: 50% of debit

    # Convert SpreadLeg to StrategyLeg
    strategy_legs = []
    for leg in legs:
        strategy_leg = StrategyLeg(
            conId=leg.conId,
            symbol=symbol,
            action=leg.action,
            strike=0.0,  # Will be filled from contract details
            right='CALL',  # Default
            expiration='',
            entry_price=0.0  # Will be filled from execution
        )
        strategy_legs.append(strategy_leg)

    strategy = SpreadStrategy(
        strategy_id=strategy_id,
        symbol=symbol,
        strategy_type=strategy_type,
        entry_credit=entry_credit,
        entry_date=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        take_profit_level=take_profit_level,
        stop_loss_level=stop_loss_level,
        trail_amount=trail_amount,
        dte=dte,
        legs=strategy_legs
    )

    return strategy


if __name__ == '__main__':
    # Test the tracker
    tracker = StrategyTracker()

    # Create a test strategy
    from v4.scripts.execute_prediction_trades import SpreadLeg

    test_strategy = create_strategy_from_trade(
        symbol='SPY',
        strategy_type='IRON_CONDOR',
        legs=[
            SpreadLeg(conId=807444804, action='SELL', ratio=1),
            SpreadLeg(conId=807444724, action='BUY', ratio=1),
            SpreadLeg(conId=807443868, action='SELL', ratio=1),
            SpreadLeg(conId=807443971, action='BUY', ratio=1),
        ],
        entry_credit=2.78,
        dte=39
    )

    print(f"Test Strategy:")
    print(f"  ID: {test_strategy.strategy_id}")
    print(f"  Type: {test_strategy.strategy_type}")
    print(f"  Entry Credit: ${test_strategy.entry_credit:.2f}")
    print(f"  Take Profit: ${test_strategy.take_profit_level:.2f}")
    print(f"  Stop Loss: ${test_strategy.stop_loss_level:.2f}")
    print(f"  Legs: {len(test_strategy.legs)}")
