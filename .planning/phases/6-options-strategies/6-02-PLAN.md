---
phase: 6-options-strategies
plan: 02
type: execute
depends_on: []
files_modified: [v4/strategies/call_spread_strategy.py, v4/strategies/strategy_factory.py, v4/strategies/__init__.py]
domain: trading
---

<objective>
Implement Call Spread strategy for bullish predictions (probability ≥ 0.66).

Purpose: Create 2-leg call spread strategy (bearish) that sells OTM calls and buys further OTM calls as protection. Reuse patterns from IronCondorStrategy (database logging, delta-based selection).

Output: CallSpreadStrategy class with 2-leg structure, database logging, factory registration
</objective>

<execution_context>
~/.claude/get-shit-done/workflows/execute-plan.md
./summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/6-options-strategies/6-CONTEXT.md
@.planning/phases/6-options-strategies/6-RESEARCH.md
@v4/strategies/base_strategy.py
@v4/strategies/iron_condor_strategy.py
@v4/data/strategy_logger.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create CallSpreadStrategy class with 2-leg structure</name>
  <files>v4/strategies/call_spread_strategy.py</files>
  <action>
Create v4/strategies/call_spread_strategy.py with CallSpreadStrategy class inheriting from AbstractStrategy.

**Class Structure:**
```python
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal, TradeAction
from typing import Dict, Any, List
import logging

class CallSpreadStrategy(AbstractStrategy):
    """
    Call Spread strategy (bearish) with ML-driven signals.

    Entry Conditions:
        - ML probability ≥ 0.66 (bullish zone - sells OTM calls expecting price to stay below)
        - Sufficient DTE (30-45 days)
        - Adequate premium available ($0.50+)

    Exit Conditions:
        - 80% profit target (premium down to $0.10-$0.20)
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)

    Structure:
        - Short CALL (OTM above current price, Δ = +0.20 to +0.30)
        - Long CALL (wing: short_strike + wing_width, defines max loss)
    """

    def __init__(self, config: Any, **kwargs):
        super().__init__(config)
        self.target_dte = kwargs.get('target_dte', 35)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.25)  # Higher than IC (more OTM)
        self.wing_width = kwargs.get('wing_width', 5.0)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate call spread signals based on ML probability.

        Args:
            market_data: {
                'symbol': 'SPY',
                'price': 450.0,
                'ml_probability': 0.75,  # From Phase 5
                'option_chain': {...},
                'greeks': {...}
            }
            positions: Current open positions (ignored in Phase 6)

        Returns:
            List[Signal] with TradeSignal for call spread
        """
        signals = []
        ml_prob = market_data.get('ml_probability', 0.5)

        # Check if in bullish zone (≥ 0.66)
        if ml_prob >= 0.66:
            legs = self._build_call_spread(market_data)

            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.SELL_CALL,  # Short call spread
                strike=0.0,  # Not applicable for multi-leg
                expiration='',
                dte=0,
                premium=sum(leg.get('premium', 0) for leg in legs),
                quantity=1,
                probability=ml_prob,
                confidence=0.7,
                zone='BULLISH',
                reason=f"ML probability {ml_prob:.2f} in bullish zone (≥ 0.66)",
                metadata={
                    'strategy': 'call_spread',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['symbol'],
                confidence=0.7,
                reason=f"Bullish zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)

        return signals

    def _build_call_spread(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build call spread legs based on current market data.

        Returns:
            List of 2 legs in order: [short_call, long_call]
            Each leg: {leg_number, action, right, strike, quantity, dte, premium, delta, gamma, theta, vega}
        """
        symbol = market_data['symbol']
        current_price = market_data['price']
        option_chain = market_data['option_chain']

        legs = []

        # 1. Short CALL (delta +0.25, more OTM than iron condor)
        short_call_strike = self._find_strike_by_delta(
            option_chain, 'CALL', self.delta_short, current_price
        )
        legs.append({
            'leg_number': 1,
            'action': 'SELL',
            'right': 'CALL',
            'strike': short_call_strike,
            'quantity': 1,
            'dte': self._get_dte(option_chain, short_call_strike, 'CALL'),
            'premium': self._get_premium(option_chain, short_call_strike, 'CALL', 'SELL'),
            'delta': self._get_greek(option_chain, short_call_strike, 'CALL', 'delta'),
            'gamma': self._get_greek(option_chain, short_call_strike, 'CALL', 'gamma'),
            'theta': self._get_greek(option_chain, short_call_strike, 'CALL', 'theta'),
            'vega': self._get_greek(option_chain, short_call_strike, 'CALL', 'vega')
        })

        # 2. Long CALL (wing: short_strike + wing_width)
        long_call_strike = short_call_strike + self.wing_width
        legs.append({
            'leg_number': 2,
            'action': 'BUY',
            'right': 'CALL',
            'strike': long_call_strike,
            'quantity': 1,
            'dte': self._get_dte(option_chain, long_call_strike, 'CALL'),
            'premium': self._get_premium(option_chain, long_call_strike, 'CALL', 'BUY'),
            'delta': self._get_greek(option_chain, long_call_strike, 'CALL', 'delta'),
            'gamma': self._get_greek(option_chain, long_call_strike, 'CALL', 'gamma'),
            'theta': self._get_greek(option_chain, long_call_strike, 'CALL', 'theta'),
            'vega': self._get_greek(option_chain, long_call_strike, 'CALL', 'vega')
        })

        return legs

    def _find_strike_by_delta(
        self,
        option_chain: Dict[str, Any],
        right: str,
        target_delta: float,
        current_price: float
    ) -> float:
        """Find strike with closest delta to target."""
        if right == 'CALL':
            # OTM CALL: strike above current price
            # Approximate: delta +0.25 ≈ 5-7% above current price
            offset_percent = 0.05
            return round((current_price * (1 + offset_percent)) / 5) * 5  # Round to nearest $5
        else:
            # Not used for call spread, but keep for symmetry
            return current_price

    def _get_dte(self, option_chain: Dict[str, Any], strike: float, right: str) -> int:
        """Get days to expiration for option."""
        return self.target_dte

    def _get_premium(self, option_chain: Dict[str, Any], strike: float, right: str, action: str) -> float:
        """Get premium for option (mid price)."""
        return self.min_premium

    def _get_greek(self, option_chain: Dict[str, Any], strike: float, right: str, greek: str) -> float:
        """Get Greek value for option."""
        greek_defaults = {'delta': 0.25, 'gamma': 0.01, 'theta': -0.05, 'vega': 0.1}
        return greek_defaults.get(greek, 0.0)
```

Key differences from IronCondorStrategy:
- 2 legs (not 4): [short_call, long_call]
- Higher delta_short (0.25 vs 0.15) - calls are more OTM
- Probability zone ≥ 0.66 (not 0.33-0.66)
- Action: SELL_CALL (not IRON_CONDOR)
- Zone: BULLISH (not NEUTRAL)
- Reuse same placeholder methods (_get_dte, _get_premium, _get_greek) as IronCondorStrategy

Do NOT implement exit logic (that's Phase 7).
  </action>
  <verify>
python -c "from v4.strategies.call_spread_strategy import CallSpreadStrategy; print('Import successful')"
python -c "from v4.strategies.call_spread_strategy import CallSpreadStrategy; from v4.config import Config; s = CallSpreadStrategy(Config()); print(f'Target DTE: {s.target_dte}, Delta: {s.delta_short}')" shows correct defaults (target_dte=35, delta_short=0.25)
  </verify>
  <done>
CallSpreadStrategy class created in v4/strategies/call_spread_strategy.py. Inherits from AbstractStrategy. analyze() returns Signal for bullish zone (≥ 0.66). _build_call_spread() generates 2 legs with delta-based strike selection.
</done>
</task>

<task type="auto">
  <name>Task 2: Register CallSpreadStrategy in StrategyFactory</name>
  <files>v4/strategies/strategy_factory.py, v4/strategies/__init__.py</files>
  <action>
Update v4/strategies/__init__.py to export CallSpreadStrategy:
```python
from .call_spread_strategy import CallSpreadStrategy

__all__ = [
    'AbstractStrategy',
    'IronCondorStrategy',
    'CallSpreadStrategy',
    # ... existing exports
]
```

Update v4/strategies/strategy_factory.py to register CallSpreadStrategy:
```python
from .call_spread_strategy import CallSpreadStrategy

# In get_factory() function:
_factory_instance.register('call_spread', CallSpreadStrategy)
```

Add registration after iron_condor line:
```python
_factory_instance.register('iron_condor', IronCondorStrategy)
_factory_instance.register('call_spread', CallSpreadStrategy)  # Add this line
```

Do NOT register put_spread (that's Plan 06-03).
  </action>
  <verify>
python -c "from v4.strategies.strategy_factory import get_factory; from v4.config import Config; f = get_factory(Config()); s = f.create('call_spread'); print(f'Strategy: {s.__class__.__name__}')" shows "Strategy: CallSpreadStrategy"
python -c "from v4.strategies import CallSpreadStrategy; print('Export successful')"
  </verify>
  <done>
CallSpreadStrategy registered in StrategyFactory as 'call_spread'. Exported in __init__.py. Factory can create instances via get_factory(config).create('call_spread').
</done>
</task>

<task type="auto">
  <name>Task 3: Test CallSpreadStrategy with mock market data</name>
  <files>v4/tests/test_call_spread_strategy.py</files>
  <action>
Create v4/tests/test_call_spread_strategy.py with unit tests.

**Test Cases:**
1. test_bullish_zone_entry(): ML probability 0.75 generates signal
2. test_below_zone_skip(): ML probability 0.55 returns empty list
3. test_bearish_zone_skip(): ML probability 0.25 returns empty list
4. test_two_legs_structure(): Signal metadata has 2 legs with correct structure
5. test_strategy_logging(): log_strategy_execution() inserts to database (reuse StrategyLogger)

**Mock Data:**
```python
mock_market_data = {
    'symbol': 'SPY',
    'price': 450.0,
    'ml_probability': 0.75,  # Bullish zone
    'option_chain': {},
    'greeks': {}
}
```

Run tests: python -m pytest v4/tests/test_call_spread_strategy.py -v

Expected results:
- 5 tests pass
- Signal generated for bullish zone (≥ 0.66)
- No signal for neutral (0.33-0.66) or bearish (< 0.33)
- 2 legs with actions: [SELL, BUY] and rights: [CALL, CALL]
- Database has 1 strategy_execution + 2 option_legs records

Reuse StrategyLogger from Plan 06-01 (no changes needed).
  </action>
  <verify>
python -m pytest v4/tests/test_call_spread_strategy.py -v shows 5 passed
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM strategy_executions WHERE strategy_type='CALL_SPREAD'" returns test record count
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM option_legs" returns 2x CALL_SPREAD count
  </verify>
  <done>
Test suite created with 5 tests. All tests pass. CallSpreadStrategy correctly routes bullish zone (≥ 0.66) to SELL_CALL action. Database logging verified with parent-child lineage.
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] `python -m pytest v4/tests/test_call_spread_strategy.py -v` passes all 5 tests
- [ ] `sqlite3 db/sentiment_data.db "SELECT * FROM strategy_executions WHERE strategy_type='CALL_SPREAD'"` shows test data
- [ ] `sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM option_legs WHERE strategy_execution_id IN (SELECT id FROM strategy_executions WHERE strategy_type='CALL_SPREAD')"` returns 2x strategy count
- [ ] CallSpreadStrategy importable from v4.strategies
- [ ] StrategyFactory creates CallSpreadStrategy via 'call_spread' key
</verification>

<success_criteria>

- CallSpreadStrategy class implements AbstractStrategy interface
- analyze() returns Signal for bullish zone (probability ≥ 0.66)
- _build_call_spread() generates 2 legs: [short_call, long_call]
- Delta selection uses 0.25 (higher than iron condor's 0.15)
- StrategyLogger logs executions to database (reuse from 06-01)
- StrategyFactory registered with 'call_spread' key
- 5 unit tests pass
  </success_criteria>

<output>
After completion, create `.planning/phases/6-options-strategies/6-02-SUMMARY.md`:

# Phase 6 Plan 2: Call Spread Strategy Summary

**Implemented Call Spread strategy for bullish predictions (probability ≥ 0.66).**

## Accomplishments

- Created CallSpreadStrategy class with 2-leg structure (short_call, long_call)
- Delta-based strike selection (Δ = +0.25 for short, wing width = $5)
- Probability routing: ≥ 0.66 → Call Spread (bullish zone)
- Reused StrategyLogger from Plan 06-01 for database logging
- Registered in StrategyFactory as 'call_spread'

## Files Created/Modified

- `v4/strategies/call_spread_strategy.py` - CallSpreadStrategy class
- `v4/strategies/strategy_factory.py` - Registered CallSpreadStrategy
- `v4/strategies/__init__.py` - Exported CallSpreadStrategy
- `v4/tests/test_call_spread_strategy.py` - 5 unit tests (all passing)

## Decisions Made

- Delta_short = 0.25 (higher than iron condor's 0.15 for more OTM calls)
- Probability threshold ≥ 0.66 (from 6-CONTEXT.md)
- Same TP/SL as iron condor: tp_percent=0.80, sl_multiplier=2.0
- Reused StrategyLogger (no changes to database schema)

## Issues Encountered

None

## Next Step

Ready for Plan 06-03 (Put Spread Strategy + Router + Integration) - depends on having all strategies
</output>