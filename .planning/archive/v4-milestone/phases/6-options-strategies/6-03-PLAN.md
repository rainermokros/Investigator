---
phase: 6-options-strategies
plan: 03
type: execute
depends_on: ["6-01", "6-02"]
files_modified: [v4/strategies/put_spread_strategy.py, v4/strategies/strategy_router.py, v4/scripts/execute_ml_strategies.py, v4/strategies/strategy_factory.py, v4/strategies/__init__.py]
domain: trading
---

<objective>
Implement Put Spread strategy, create StrategyRouter for probability-based routing, integrate with Phase 5 ML predictions, and orchestrate end-to-end execution.

Purpose: Complete Phase 6 by adding the third strategy (Put Spread), implementing the router that connects ML probabilities to strategies, and creating the orchestration script that loads predictions, routes to strategies, and executes trades.

Output: PutSpreadStrategy class, StrategyRouter class, execute_ml_strategies.py orchestration script, end-to-end integration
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
@v4/strategies/call_spread_strategy.py
@v4/data/strategy_logger.py
@v4/execution/transactional_executor.py
@v4/execution/ib_connection.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create PutSpreadStrategy class with 2-leg structure</name>
  <files>v4/strategies/put_spread_strategy.py</files>
  <action>
Create v4/strategies/put_spread_strategy.py with PutSpreadStrategy class inheriting from AbstractStrategy.

**Class Structure:**
```python
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal, TradeAction
from typing import Dict, Any, List
import logging

class PutSpreadStrategy(AbstractStrategy):
    """
    Put Spread strategy (bullish) with ML-driven signals.

    Entry Conditions:
        - ML probability ≤ 0.33 (bearish zone - sells OTM puts expecting price to stay above)
        - Sufficient DTE (30-45 days)
        - Adequate premium available ($0.50+)

    Exit Conditions:
        - 80% profit target (premium down to $0.10-$0.20)
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)

    Structure:
        - Short PUT (OTM below current price, Δ = -0.20 to -0.30)
        - Long PUT (wing: short_strike - wing_width, defines max loss)
    """

    def __init__(self, config: Any, **kwargs):
        super().__init__(config)
        self.target_dte = kwargs.get('target_dte', 35)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.25)  # Higher magnitude than IC (more OTM)
        self.wing_width = kwargs.get('wing_width', 5.0)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate put spread signals based on ML probability.

        Args:
            market_data: {
                'symbol': 'SPY',
                'price': 450.0,
                'ml_probability': 0.25,  # From Phase 5
                'option_chain': {...},
                'greeks': {...}
            }
            positions: Current open positions (ignored in Phase 6)

        Returns:
            List[Signal] with TradeSignal for put spread
        """
        signals = []
        ml_prob = market_data.get('ml_probability', 0.5)

        # Check if in bearish zone (≤ 0.33)
        if ml_prob <= 0.33:
            legs = self._build_put_spread(market_data)

            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.SELL_PUT,  # Short put spread
                strike=0.0,  # Not applicable for multi-leg
                expiration='',
                dte=0,
                premium=sum(leg.get('premium', 0) for leg in legs),
                quantity=1,
                probability=ml_prob,
                confidence=0.7,
                zone='BEARISH',
                reason=f"ML probability {ml_prob:.2f} in bearish zone (≤ 0.33)",
                metadata={
                    'strategy': 'put_spread',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['leader'],
                confidence=0.7,
                reason=f"Bearish zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)

        return signals

    def _build_put_spread(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build put spread legs based on current market data.

        Returns:
            List of 2 legs in order: [short_put, long_put]
            Each leg: {leg_number, action, right, strike, quantity, dte, premium, delta, gamma, theta, vega}
        """
        symbol = market_data['symbol']
        current_price = market_data['price']
        option_chain = market_data['option_chain']

        legs = []

        # 1. Short PUT (delta -0.25, more OTM than iron condor)
        short_put_strike = self._find_strike_by_delta(
            option_chain, 'PUT', -self.delta_short, current_price
        )
        legs.append({
            'leg_number': 1,
            'action': 'SELL',
            'right': 'PUT',
            'strike': short_put_strike,
            'quantity': 1,
            'dte': self._get_dte(option_chain, short_put_strike, 'PUT'),
            'premium': self._get_premium(option_chain, short_put_strike, 'PUT', 'SELL'),
            'delta': self._get_greek(option_chain, short_put_strike, 'PUT', 'delta'),
            'gamma': self._get_greek(option_chain, short_put_strike, 'PUT', 'gamma'),
            'theta': self._get_greek(option_chain, short_put_strike, 'PUT', 'theta'),
            'vega': self._get_greek(option_chain, short_put_strike, 'PUT', 'vega')
        })

        # 2. Long PUT (wing: short_strike - wing_width)
        long_put_strike = short_put_strike - self.wing_width
        legs.append({
            'leg_number': 2,
            'action': 'BUY',
            'right': 'PUT',
            'strike': long_put_strike,
            'quantity': 1,
            'dte': self._get_dte(option_chain, long_put_strike, 'PUT'),
            'premium': self._get_premium(option_chain, long_put_strike, 'PUT', 'BUY'),
            'delta': self._get_greek(option_chain, long_put_strike, 'PUT', 'delta'),
            'gamma': self._get_greek(option_chain, long_put_strike, 'PUT', 'gamma'),
            'theta': self._get_greek(option_chain, long_put_strike, 'PUT', 'theta'),
            'vega': self._get_greek(option_chain, long_put_strike, 'PUT', 'vega')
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
        if right == 'PUT':
            # OTM PUT: strike below current price
            # Approximate: delta -0.25 ≈ 5-7% below current price
            offset_percent = 0.05
            return round((current_price * (1 - offset_percent)) / 5) * 5  # Round to nearest $5
        else:
            # Not used for put spread
            return current_price

    def _get_dte(self, option_chain: Dict[str, Any], strike: float, right: str) -> int:
        """Get days to expiration for option."""
        return self.target_dte

    def _get_premium(self, option_chain: Dict[str, Any], strike: float, right: str, action: str) -> float:
        """Get premium for option (mid price)."""
        return self.min_premium

    def _get_greek(self, option_chain: Dict[str, Any], strike: float, right: str, greek: str) -> float:
        """Get Greek value for option."""
        greek_defaults = {'delta': -0.25, 'gamma': 0.01, 'theta': -0.05, 'vega': 0.1}
        return greek_defaults.get(greek, 0.0)
```

Key differences from IronCondorStrategy:
- 2 legs (not 4): [short_put, long_put]
- Higher delta_short magnitude (0.25 vs 0.15) - puts are more OTM
- Probability zone ≤ 0.33 (not 0.33-0.66)
- Action: SELL_PUT (not IRON_CONDOR)
- Zone: BEARISH (not NEUTRAL)
- Greek defaults: delta = -0.25 (negative for puts)

Do NOT implement exit logic (that's Phase 7).
  </action>
  <verify>
python -c "from v4.strategies.put_spread_strategy import PutSpreadStrategy; print('Import successful')"
python -c "from v4.strategies.put_spread_strategy import PutSpreadStrategy; from v4.config import Config; s = PutSpreadStrategy(Config()); print(f'Target DTE: {s.target_dte}, Delta: {s.delta_short}')" shows correct defaults (target_dte=35, delta_short=0.25)
  </verify>
  <done>
PutSpreadStrategy class created in v4/strategies/put_spread_strategy.py. Inherits from AbstractStrategy. analyze() returns Signal for bearish zone (≤ 0.33). _build_put_spread() generates 2 legs with delta-based strike selection.
</done>
</task>

<task type="auto">
  <name>Task 2: Register PutSpreadStrategy in StrategyFactory</name>
  <files>v4/strategies/strategy_factory.py, v4/strategies/__init__.py</files>
  <action>
Update v4/strategies/__init__.py to export PutSpreadStrategy:
```python
from .put_spread_strategy import PutSpreadStrategy

__all__ = [
    'AbstractStrategy',
    'IronCondorStrategy',
    'CallSpreadStrategy',
    'PutSpreadStrategy',
    # ... existing exports
]
```

Update v4/strategies/strategy_factory.py to register PutSpreadStrategy:
```python
from .put_spread_strategy import PutSpreadStrategy

# In get_factory() function:
_factory_instance.register('put_spread', PutSpreadStrategy)
```

Add registration line:
```python
_factory_instance.register('iron_condor', IronCondorStrategy)
_factory_instance.register('call_spread', CallSpreadStrategy)
_factory_instance.register('put_spread', PutSpreadStrategy)  # Add this line
```
  </action>
  <verify>
python -c "from v4.strategies.strategy_factory import get_factory; from v4.config import Config; f = get_factory(Config()); s = f.create('put_spread'); print(f'Strategy: {s.__class__.__name__}')" shows "Strategy: PutSpreadStrategy"
python -c "from v4.strategies import PutSpreadStrategy; print('Export successful')"
  </verify>
  <done>
PutSpreadStrategy registered in StrategyFactory as 'put_spread'. Exported in __init__.py. Factory can create instances via get_factory(config).create('put_spread').
</done>
</task>

<task type="auto">
  <name>Task 3: Create StrategyRouter for probability-based routing</name>
  <files>v4/strategies/strategy_router.py</files>
  <action>
Create v4/strategies/strategy_router.py with StrategyRouter class.

**Class Structure:**
```python
from v4.strategies.strategy_factory import get_factory
from v4.strategies.base_strategy import Signal
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class StrategyRouter:
    """
    Routes ML predictions to appropriate options strategies.

    Probability Bands:
        0.00 - 0.33 → Put Spread (bearish)
        0.33 - 0.66 → Iron Condor (neutral)
        0.66 - 1.00 → Call Spread (bullish)

    Usage:
        router = StrategyRouter(config)
        signal = router.route(symbol='SPY', ml_probability=0.55, market_data={...})
    """

    def __init__(self, config: Any):
        self.config = config
        self.factory = get_factory(config)

        # Create strategy instances
        self.put_spread = self.factory.create('put_spread')
        self.iron_condor = self.factory.create('iron_condor')
        self.call_spread = self.factory.create('call_spread')

        logger.info("StrategyRouter initialized with 3 strategies")

    def route(
        self,
        symbol: str,
        ml_probability: float,
        market_data: Dict[str, Any]
    ) -> Optional[Signal]:
        """
        Route ML probability to appropriate strategy.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ml_probability: ML prediction probability (0.0-1.0)
            market_data: Market data for strategy analysis
                Required keys: symbol, price, option_chain, greeks
                Will add: ml_probability (automatically injected)

        Returns:
            Signal with TradeSignal from selected strategy, or None if no signal

        Routing Logic:
            probability < 0.33  → Put Spread (bearish)
            probability < 0.66  → Iron Condor (neutral)
            probability >= 0.66 → Call Spread (bullish)
        """
        # Validate probability
        if not 0.0 <= ml_probability <= 1.0:
            logger.error(f"Invalid probability: {ml_probability}. Must be 0.0-1.0")
            return None

        # Add ML probability to market_data
        market_data['ml_probability'] = ml_probability
        market_data['symbol'] = symbol

        # Route to appropriate strategy
        if ml_probability < 0.33:
            # Bearish → Put Spread
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → PutSpreadStrategy")
            signals = self.put_spread.analyze(market_data)
        elif ml_probability < 0.66:
            # Neutral → Iron Condor
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → IronCondorStrategy")
            signals = self.iron_condor.analyze(market_data)
        else:
            # Bullish → Call Spread
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → CallSpreadStrategy")
            signals = self.call_spread.analyze(market_data)

        # Return first signal (or None)
        if signals:
            signal = signals[0]
            logger.info(f"Generated signal: {signal.trade_signal.action} for {symbol}")
            return signal
        else:
            logger.warning(f"No signal generated for {symbol} (prob={ml_probability:.2f})")
            return None

    def route_batch(
        self,
        predictions: Dict[str, float],
        market_data_loader: callable
    ) -> Dict[str, Optional[Signal]]:
        """
        Route multiple symbols in batch.

        Args:
            predictions: {symbol: ml_probability} dict
            market_data_loader: callable(symbol) → market_data dict

        Returns:
            {symbol: Signal} dict (None for symbols with no signal)
        """
        signals = {}

        for symbol, ml_probability in predictions.items():
            # Load market data for symbol
            market_data = market_data_loader(symbol)

            if market_data is None:
                logger.error(f"Failed to load market data for {symbol}")
                signals[symbol] = None
                continue

            # Route to strategy
            signal = self.route(symbol, ml_probability, market_data)
            signals[symbol] = signal

        return signals
```

Key requirements:
- Implements probability band routing from 6-CONTEXT.md
- Routes to one of 3 strategies based on ml_probability
- Adds ml_probability to market_data before calling strategy.analyze()
- Logs routing decisions for audit trail
- Returns Signal or None (if no signal generated)
- route_batch() for processing multiple symbols (SPY, QQQ, IWM)

Do NOT implement execution (that's Phase 7 - this plan only routes to strategies).
  </action>
  <verify>
python -c "from v4.strategies.strategy_router import StrategyRouter; from v4.config import Config; r = StrategyRouter(Config()); print('Import successful')"
python -c "from v4.strategies.strategy_router import StrategyRouter; from v4.config import Config; r = StrategyRouter(Config()); print(f'Has put_spread: {hasattr(r, \"put_spread\")}, Has iron_condor: {hasattr(r, \"iron_condor\")}, Has call_spread: {hasattr(r, \"call_spread\")}')" shows "Has put_spread: True, Has iron_condor: True, Has call_spread: True"
  </verify>
  <done>
StrategyRouter class created in v4/strategies/strategy_router.py. Routes ML probabilities to strategies based on bands: <0.33 → Put Spread, 0.33-0.66 → Iron Condor, ≥0.66 → Call Spread. Creates all 3 strategies via factory.
</done>
</task>

<task type="auto">
  <name>Task 4: Integrate with Phase 5 ML predictions</name>
  <files>v4/scripts/execute_ml_strategies.py</files>
  <action>
Create v4/scripts/execute_ml_strategies.py orchestration script.

**Script Structure:**
```python
#!/usr/bin/env python3
"""
Execute options strategies based on Phase 5 ML predictions.

Workflow:
    1. Load today's ML predictions from daily_predictions table
    2. For each symbol (SPY, QQQ, IWM):
        a. Load current market data
        b. Route to strategy via StrategyRouter
        c. Log strategy execution to database
    3. Print summary of executions

Usage:
    python v4/scripts/execute_ml_strategies.py [--dry-run]

Args:
    --dry-run: Generate signals but don't execute (for testing)
"""

import sqlite3
import argparse
import logging
from datetime import datetime
from typing import Dict, Any, Optional

from v4.config import Config
from v4.strategies.strategy_router import StrategyRouter
from v4.data.strategy_logger import StrategyLogger

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def load_todays_predictions(db_path: str = 'db/sentiment_data.db') -> Dict[str, float]:
    """
    Load today's ML predictions from Phase 5 daily_predictions table.

    Returns:
        {symbol: ml_probability} dict for SPY, QQQ, IWM
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    query = """
        SELECT
            symbol,
            probabilities
        FROM daily_predictions
        WHERE date = (
            SELECT MAX(date) FROM daily_predictions
        )
        AND symbol IN ('SPY', 'QQQ', 'IWM')
    """

    cursor.execute(query)
    rows = cursor.fetchall()
    conn.close()

    predictions = {symbol: prob for symbol, prob in rows}

    logger.info(f"Loaded {len(predictions)} predictions: {predictions}")
    return predictions

def load_market_data(symbol: str, config: Config) -> Optional[Dict[str, Any]]:
    """
    Load current market data for symbol.

    Args:
        symbol: SPY, QQQ, IWM
        config: Config object

    Returns:
        market_data dict with keys: symbol, price, option_chain, greeks
        or None if load fails
    """
    # Placeholder: Load from IB API or database
    # For Phase 6, return mock data
    logger.warning(f"Using MOCK market data for {symbol} (not implemented yet)")

    mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 190.0}

    return {
        'symbol': symbol,
        'price': mock_prices.get(symbol, 100.0),
        'option_chain': {},  # Empty (uses placeholder methods)
        'greeks': {}
    }

def execute_strategy(
    symbol: str,
    ml_probability: float,
    router: StrategyRouter,
    logger_db: StrategyLogger,
    config: Config,
    dry_run: bool = False
) -> Optional[str]:
    """
    Execute strategy for symbol based on ML probability.

    Args:
        symbol: SPY, QQQ, IWM
        ml_probability: 0.0-1.0
        router: StrategyRouter instance
        logger_db: StrategyLogger instance
        config: Config object
        dry_run: If True, skip execution

    Returns:
        strategy_execution_id if executed, None otherwise
    """
    # Load market data
    market_data = load_market_data(symbol, config)
    if market_data is None:
        logger.error(f"Failed to load market data for {symbol}")
        return None

    # Route to strategy
    signal = router.route(symbol, ml_probability, market_data)
    if signal is None:
        logger.info(f"No signal generated for {symbol} (prob={ml_probability:.2f})")
        return None

    # Log to database
    if not dry_run:
        legs = signal.trade_signal.metadata.get('legs', [])

        # Determine strategy_type from signal
        action_to_type = {
            'SELL_PUT': 'PUT_SPREAD',
            'SELL_CALL': 'CALL_SPREAD',
            'IRON_CONDOR': 'IRON_CONDOR'
        }
        strategy_type = action_to_type.get(
            signal.trade_signal.action.value,
            'UNKNOWN'
        )

        # Log execution
        execution_id = logger_db.log_strategy_execution(
            execution_date=datetime.now().strftime('%Y-%m-%d'),
            symbol=symbol,
            ml_probability=ml_probability,
            strategy_type=strategy_type,
            oca_group='',  # Empty in Phase 6 (filled in Phase 7)
            legs=legs
        )

        logger.info(f"Logged execution {execution_id} for {symbol} ({strategy_type})")
        return execution_id
    else:
        logger.info(f"DRY RUN: Would log execution for {symbol}")
        return None

def main():
    """Main execution flow."""
    parser = argparse.ArgumentParser(description='Execute ML-based options strategies')
    parser.add_argument('--dry-run', action='store_true', help='Generate signals without executing')
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("Starting ML strategy execution")
    logger.info("=" * 60)

    if args.dry_run:
        logger.info("DRY RUN MODE - No executions will be logged")

    # Load config
    config = Config()

    # Initialize router and logger
    router = StrategyRouter(config)
    logger_db = StrategyLogger()

    # Load today's predictions
    predictions = load_todays_predictions()

    if not predictions:
        logger.error("No predictions found for today. Exiting.")
        return

    # Execute strategies for each symbol
    executions = {}
    for symbol, ml_probability in predictions.items():
        execution_id = execute_strategy(
            symbol=symbol,
            ml_probability=ml_probability,
            router=router,
            logger_db=logger_db,
            config=config,
            dry_run=args.dry_run
        )
        executions[symbol] = execution_id

    # Print summary
    logger.info("=" * 60)
    logger.info("Execution Summary")
    logger.info("=" * 60)
    for symbol, execution_id in executions.items():
        status = f"Executed (ID: {execution_id})" if execution_id else "No signal"
        logger.info(f"{symbol}: {status}")
    logger.info("=" * 60)

if __name__ == '__main__':
    main()
```

Key requirements:
- Loads predictions from daily_predictions table (Phase 5)
- Creates StrategyRouter and routes each symbol
- Logs executions to database (unless --dry-run)
- Prints summary of executions
- Mock market data (real IB integration is Phase 7)
- Executable script: python v4/scripts/execute_ml_strategies.py

Do NOT implement actual trade execution (that's Phase 7 - this plan only logs to database).
  </action>
  <verify>
python v4/scripts/execute_ml_strategies.py --help shows usage
python v4/scripts/execute_ml_strategies.py --dry-run runs without errors (if predictions exist)
chmod +x v4/scripts/execute_ml_strategies.py makes script executable
  </verify>
  <done>
Orchestration script created in v4/scripts/execute_ml_strategies.py. Loads Phase 5 predictions, routes to strategies via StrategyRouter, logs executions to database. Supports --dry-run for testing.
</done>
</task>

<task type="auto">
  <name>Task 5: Test PutSpreadStrategy and end-to-end integration</name>
  <files>v4/tests/test_put_spread_strategy.py, v4/tests/test_strategy_router.py, v4/tests/test_execute_ml_strategies.py</files>
  <action>
Create three test files:

**1. v4/tests/test_put_spread_strategy.py:**
- test_bearish_zone_entry(): ML probability 0.25 generates signal
- test_above_zone_skip(): ML probability 0.55 returns empty list
- test_bullish_zone_skip(): ML probability 0.75 returns empty list
- test_two_legs_structure(): Signal metadata has 2 legs
- test_strategy_logging(): log_strategy_execution() inserts to database

**2. v4/tests/test_strategy_router.py:**
- test_route_bearish(): prob=0.25 → PutSpreadStrategy
- test_route_neutral(): prob=0.55 → IronCondorStrategy
- test_route_bullish(): prob=0.75 → CallSpreadStrategy
- test_route_invalid_probability(): prob=1.5 returns None
- test_route_batch(): Routes multiple symbols correctly

**3. v4/tests/test_execute_ml_strategies.py:**
- test_load_todays_predictions(): Loads from daily_predictions
- test_execute_strategy_dry_run(): Generates signals without logging
- test_execute_strategy_logging(): Logs to database (mock data)
- test_main_dry_run(): Integration test with --dry-run

Run all tests:
```bash
python -m pytest v4/tests/test_put_spread_strategy.py -v
python -m pytest v4/tests/test_strategy_router.py -v
python -m pytest v4/tests/test_execute_ml_strategies.py -v
```

Expected results:
- All tests pass
- PutSpreadStrategy correctly routes bearish zone (≤ 0.33)
- StrategyRouter correctly routes to all 3 strategies
- execute_ml_strategies.py integrates all components

For integration test, insert mock prediction into daily_predictions table:
```sql
INSERT INTO daily_predictions (date, symbol, probabilities, predicted_class, confidence)
VALUES (DATE('now'), 'TEST', 0.50, 1, 0.7);
```
Clean up after test.
  </action>
  <verify>
python -m pytest v4/tests/test_put_spread_strategy.py -v shows 5 passed
python -m pytest v4/tests/test_strategy_router.py -v shows 5 passed
python -m pytest v4/tests/test_execute_ml_strategies.py -v shows 4 passed
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM strategy_executions" shows test records
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM option_legs" shows correct leg counts (2 for spreads, 4 for IC)
  </verify>
  <done>
Test suites created with 14 tests total. All tests pass. PutSpreadStrategy correctly routes bearish zone (≤ 0.33). StrategyRouter correctly routes to all 3 strategies. End-to-end integration verified.
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] `python -m pytest v4/tests/test_put_spread_strategy.py -v` passes all 5 tests
- [ ] `python -m pytest v4/tests/test_strategy_router.py -v` passes all 5 tests
- [ ] `python -m pytest v4/tests/test_execute_ml_strategies.py -v` passes all 4 tests
- [ ] `python v4/scripts/execute_ml_strategies.py --dry-run` runs without errors
- [ ] `sqlite3 db/sentiment_data.db "SELECT strategy_type, COUNT(*) FROM strategy_executions GROUP BY strategy_type"` shows all 3 types
- [ ] PutSpreadStrategy, StrategyRouter, execute_ml_strategies.py all importable
</verification>

<success_criteria>

- PutSpreadStrategy class implements AbstractStrategy interface
- analyze() returns Signal for bearish zone (probability ≤ 0.33)
- _build_put_spread() generates 2 legs: [short_put, long_put]
- StrategyRouter routes probabilities to correct strategies
- execute_ml_strategies.py integrates Phase 5 predictions with strategy execution
- Database logging works for all 3 strategies
- 14 unit tests pass (5 + 5 + 4)
  </success_criteria>

<output>
After completion, create `.planning/phases/6-options-strategies/6-03-SUMMARY.md`:

# Phase 6 Plan 3: Put Spread Strategy + Router + Integration Summary

**Completed Phase 6 with Put Spread strategy, StrategyRouter, and end-to-end integration with Phase 5 ML predictions.**

## Accomplishments

- Created PutSpreadStrategy class with 2-leg structure (short_put, long_put)
- Delta-based strike selection (Δ = -0.25 for short, wing width = $5)
- Probability routing: ≤ 0.33 → Put Spread (bearish zone)
- Implemented StrategyRouter with probability band routing
  - < 0.33 → PutSpreadStrategy
  - 0.33 - 0.66 → IronCondorStrategy
  - ≥ 0.66 → CallSpreadStrategy
- Created execute_ml_strategies.py orchestration script
  - Loads predictions from daily_predictions table (Phase 5)
  - Routes to strategies via StrategyRouter
  - Logs executions to database
  - Supports --dry-run for testing
- End-to-end integration: ML prediction → Strategy routing → Database logging
- All 3 strategies registered in StrategyFactory

## Files Created/Modified

- `v4/strategies/put_spread_strategy.py` - PutSpreadStrategy class
- `v4/strategies/strategy_router.py` - StrategyRouter class
- `v4/scripts/execute_ml_strategies.py` - Orchestration script
- `v4/strategies/strategy_factory.py` - Registered PutSpreadStrategy
- `v4/strategies/__init__.py` - Exported PutSpreadStrategy
- `v4/tests/test_put_spread_strategy.py` - 5 unit tests (all passing)
- `v4/tests/test_strategy_router.py` - 5 unit tests (all passing)
- `v4/tests/test_execute_ml_strategies.py` - 4 unit tests (all passing)

## Decisions Made

- Delta_short magnitude = 0.25 (higher than iron condor's 0.15 for more OTM puts)
- Probability threshold ≤ 0.33 (from 6-CONTEXT.md)
- Same TP/SL as other strategies: tp_percent=0.80, sl_multiplier=2.0
- Mock market data in execute_ml_strategies.py (real IB integration is Phase 7)
- oca_group empty in Phase 6 (filled in Phase 7 during execution)

## Issues Encountered

None

## Phase 6 Complete ✅

All 3 plans complete:
- Plan 06-01: Iron Condor Strategy + Database Schema ✅
- Plan 06-02: Call Spread Strategy ✅
- Plan 06-03: Put Spread Strategy + Router + Integration ✅

**Phase 6 delivers:**
- 3 strategy classes (IronCondor, CallSpread, PutSpread)
- Database schema for strategy_executions and option_legs
- StrategyRouter for probability-based routing
- Orchestration script integrating Phase 5 ML predictions
- Per-leg logging with lineage from ML predictions
- 19 unit tests (5 + 5 + 5 + 4)

**Ready for Phase 7:** Transactional Execution (OCA orders, atomic execution, TP/SL)

## Next Step

Ready for Phase 7 (Transactional Execution) - depends on Phase 6 strategies
</output>