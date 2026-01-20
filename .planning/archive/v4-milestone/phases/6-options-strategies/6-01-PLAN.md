---
phase: 6-options-strategies
plan: 01
type: execute
depends_on: []
files_modified: [db/sentiment_data.db, v4/strategies/iron_condor_strategy.py, v4/strategies/__init__.py]
domain: trading
---

<objective>
Implement Iron Condor strategy with delta-based strike selection and per-leg lifecycle logging.

Purpose: Create foundation strategy class that other strategies (Call/Put Spread) will inherit from. Establish database schema for tracking strategy executions and individual option legs with clear lineage from ML predictions.

Output: IronCondorStrategy class, database tables (strategy_executions, option_legs), per-leg logging system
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
@v4/strategies/strategy_factory.py
@v4/execution/transactional_executor.py
@v4/execution/types.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create database schema for strategy executions and option legs</name>
  <files>db/sentiment_data.db, v4/sql/init_strategy_tables.sql</files>
  <action>
Create SQL migration file v4/sql/init_strategy_tables.sql with two tables:

**strategy_executions (parent table):**
- id INTEGER PRIMARY KEY AUTOINCREMENT
- execution_date TEXT NOT NULL (YYYY-MM-DD)
- symbol TEXT NOT NULL (SPY, QQQ, IWM)
- ml_probability REAL NOT NULL (0.0-1.0, links to daily_predictions)
- strategy_type TEXT NOT NULL (IRON_CONDOR, CALL_SPREAD, PUT_SPREAD)
- oca_group TEXT (links to Phase 2 OCA execution)
- total_premium REAL (net credit received)
- status TEXT NOT NULL (OPEN, CLOSED)
- created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

**option_legs (child table):**
- id INTEGER PRIMARY KEY AUTOINCREMENT
- strategy_execution_id INTEGER NOT NULL (FK to strategy_executions.id)
- leg_number INTEGER NOT NULL (1, 2, 3, 4 for iron condor; 1, 2 for spreads)
- action TEXT NOT NULL (BUY, SELL)
- right TEXT NOT NULL (PUT, CALL)
- strike REAL NOT NULL
- expiration TEXT NOT NULL (YYYY-MM-DD)
- dte_entry INTEGER NOT NULL (days to expiration at entry)
- entry_price REAL NOT NULL
- premium REAL NOT NULL (premium received/paid)
- quantity INTEGER DEFAULT 1
- exit_price REAL (filled on close)
- exit_date TEXT (YYYY-MM-DD, filled on close)
- exit_reason TEXT (TP, SL, DTE, DELTA, MANUAL)
- profit_loss REAL (filled on close)
- delta REAL (Greeks at entry)
- vega REAL
- theta REAL
- gamma REAL
- status TEXT NOT NULL (OPEN, CLOSED)
- created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
- updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

Add foreign key: option_legs.strategy_execution_id → strategy_executions.id
Add indexes: (execution_date, symbol), (strategy_type, status), (status)

Run migration: sqlite3 db/sentiment_data.db < v4/sql/init_strategy_tables.sql
Verify tables created: .schema strategy_executions, .schema option_legs

Do NOT create strategy_configs table (out of scope for this plan - use YAML config or hardcoded defaults).
  </action>
  <verify>
sqlite3 db/sentiment_data.db ".schema strategy_executions" shows table with all columns
sqlite3 db/sentiment_data.db ".schema option_legs" shows table with all columns + FK constraint
sqlite3 db/sentiment_data.db "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='option_legs'" shows indexes
  </verify>
  <done>
Database schema created in db/sentiment_data.db with strategy_executions and option_legs tables. Foreign key constraint ensures lineage. Indexes created for common queries.
</done>
</task>

<task type="auto">
  <name>Task 2: Create IronCondorStrategy class with 4-leg structure</name>
  <files>v4/strategies/iron_condor_strategy.py</files>
  <action>
Create v4/strategies/iron_condor_strategy.py with IronCondorStrategy class inheriting from AbstractStrategy.

**Class Structure:**
```python
from v4.strategies.base_strategy import AbstractStrategy, Signal, TradeSignal, TradeAction
from typing import Dict, Any, List
import logging

class IronCondorStrategy(AbstractStrategy):
    """
    Iron Condor strategy with ML-driven signals.

    Entry Conditions:
        - ML probability 0.33-0.66 (neutral zone)
        - Sufficient DTE (30-45 days)
        - Adequate premium available ($0.50+)

    Exit Conditions:
        - 80% profit target (premium down to $0.10-$0.20)
        - DTE ≤ 5 days
        - |delta| > 0.30 (assignment risk)

    Structure:
        - Short PUT (OTM below current price, Δ = -0.15)
        - Long PUT (wing: short_strike - wing_width)
        - Short CALL (OTM above current price, Δ = +0.15)
        - Long CALL (wing: short_strike + wing_width)
    """

    def __init__(self, config: Any, **kwargs):
        super().__init__(config)
        self.target_dte = kwargs.get('target_dte', 35)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.delta_short = kwargs.get('delta_short', 0.15)
        self.wing_width = kwargs.get('wing_width', 5.0)
        self.tp_percent = kwargs.get('tp_percent', 0.80)  # 80% profit
        self.sl_multiplier = kwargs.get('sl_multiplier', 2.0)  # 2x premium

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Generate iron condor signals based on ML probability.

        Args:
            market_data: {
                'symbol': 'SPY',
                'price': 450.0,
                'ml_probability': 0.55,  # From Phase 5
                'option_chain': {...},  # Chain data for strike selection
                'greeks': {...}
            }
            positions: Current open positions (ignored in Phase 6)

        Returns:
            List[Signal] with TradeSignal for iron condor
        """
        signals = []
        ml_prob = market_data.get('ml_probability', 0.5)

        # Check if in neutral zone
        if 0.33 <= ml_prob <= 0.66:
            legs = self._build_iron_condor(market_data)

            trade_signal = TradeSignal(
                symbol=market_data['symbol'],
                action=TradeAction.IRON_CONDOR,
                strike=0.0,  # Not applicable for multi-leg
                expiration='',
                dte=0,
                premium=sum(leg.get('premium', 0) for leg in legs),
                quantity=1,
                probability=ml_prob,
                confidence=0.7,
                zone='NEUTRAL',
                reason=f"ML probability {ml_prob:.2f} in neutral zone (0.33-0.66)",
                metadata={
                    'strategy': 'iron_condor',
                    'legs': legs,
                    'take_profit': self.tp_percent,
                    'stop_loss': self.sl_multiplier
                }
            )

            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=market_data['symbol'],
                confidence=0.7,
                reason=f"Neutral zone: ML prob {ml_prob:.2f}",
                trade_signal=trade_signal
            )

            signals.append(signal)

        return signals

    def _build_iron_condor(
        self,
        market_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build iron condor legs based on current market data.

        Returns:
            List of 4 legs in order: [short_put, long_put, short_call, long_call]
            Each leg: {action, right, strike, quantity, dte, premium, delta, gamma, theta, vega}
        """
        symbol = market_data['symbol']
        current_price = market_data['price']
        option_chain = market_data['option_chain']

        legs = []

        # 1. Short PUT (delta -0.15)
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

        # 3. Short CALL (delta +0.15)
        short_call_strike = self._find_strike_by_delta(
            option_chain, 'CALL', self.delta_short, current_price
        )
        legs.append({
            'leg_number': 3,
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

        # 4. Long CALL (wing: short_strike + wing_width)
        long_call_strike = short_call_strike + self.wing_width
        legs.append({
            'leg_number': 4,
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
        # Placeholder: In real implementation, scan option_chain for closest delta
        # For now, estimate strike based on delta and current price
        # PUT: target_delta negative (e.g., -0.15)
        # CALL: target_delta positive (e.g., +0.15)

        if right == 'PUT':
            # OTM PUT: strike below current price
            # Approximate: delta -0.15 ≈ 3-5% below current price
            offset_percent = 0.03
            return round((current_price * (1 - offset_percent)) / 5) * 5  # Round to nearest $5
        else:  # CALL
            # OTM CALL: strike above current price
            # Approximate: delta +0.15 ≈ 3-5% above current price
            offset_percent = 0.03
            return round((current_price * (1 + offset_percent)) / 5) * 5

    def _get_dte(self, option_chain: Dict[str, Any], strike: float, right: str) -> int:
        """Get days to expiration for option."""
        # Placeholder: Return target DTE
        return self.target_dte

    def _get_premium(self, option_chain: Dict[str, Any], strike: float, right: str, action: str) -> float:
        """Get premium for option (mid price)."""
        # Placeholder: Return minimum premium
        return self.min_premium

    def _get_greek(self, option_chain: Dict[str, Any], strike: float, right: str, greek: str) -> float:
        """Get Greek value for option."""
        # Placeholder: Return default values
        greek_defaults = {'delta': 0.15, 'gamma': 0.01, 'theta': -0.05, 'vega': 0.1}
        return greek_defaults.get(greek, 0.0)
```

Key requirements:
- Inherit from AbstractStrategy (use existing base class)
- Return List[Signal] with TradeSignal for IRON_CONDOR action
- Build 4 legs in correct order: [short_put, long_put, short_call, long_call]
- Each leg has: leg_number, action, right, strike, quantity, dte, premium, delta, gamma, theta, vega
- Use probability band 0.33-0.66 for entry (from 6-CONTEXT.md)
- TP/SL in metadata (tp_percent=0.80, sl_multiplier=2.0 from v2/OPTIMIZED_STRATEGY.md)
- Do NOT implement exit logic (that's Phase 7 - Transactional Execution)
- Placeholder methods for strike/Greek selection (will be refined in testing)
  </action>
  <verify>
python -c "from v4.strategies.iron_condor_strategy import IronCondorStrategy; print('Import successful')"
python -c "from v4.strategies.iron_condor_strategy import IronCondorStrategy; from v4.config import Config; s = IronCondorStrategy(Config()); print(f'Target DTE: {s.target_dte}, Delta: {s.delta_short}')" shows correct defaults
  </verify>
  <done>
IronCondorStrategy class created in v4/strategies/iron_condor_strategy.py. Inherits from AbstractStrategy. analyze() method returns Signal for neutral zone (0.33-0.66). _build_iron_condor() generates 4 legs with delta-based strike selection.
</done>
</task>

<task type="auto">
  <name>Task 3: Implement per-leg logging to database</name>
  <files>v4/strategies/iron_condor_strategy.py, v4/data/strategy_logger.py</files>
  <action>
Create v4/data/strategy_logger.py with StrategyLogger class for database persistence.

**Class Structure:**
```python
import sqlite3
import sqlite3
from typing import Dict, Any, List
from datetime import datetime

class StrategyLogger:
    """
    Log strategy executions and option legs to database with lineage tracking.

    Lineage:
        strategy_executions.ml_probability → daily_predictions table
        option_legs.strategy_execution_id → parent strategy
    """

    def __init__(self, db_path: str = 'db/sentiment_data.db'):
        self.db_path = db_path

    def log_strategy_execution(
        self,
        execution_date: str,
        symbol: str,
        ml_probability: float,
        strategy_type: str,
        oca_group: str,
        legs: List[Dict[str, Any]]
    ) -> int:
        """
        Log strategy execution and its legs to database.

        Args:
            execution_date: YYYY-MM-DD format
            symbol: SPY, QQQ, IWM
            ml_probability: 0.0-1.0 (from Phase 5 daily_predictions)
            strategy_type: IRON_CONDOR, CALL_SPREAD, PUT_SPREAD
            oca_group: OCA group ID from Phase 2 execution
            legs: List of leg dictionaries with:
                - leg_number, action, right, strike, expiration, dte_entry
                - entry_price, premium, quantity
                - delta, vega, theta, gamma

        Returns:
            strategy_execution_id (primary key)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Insert strategy execution (parent)
            total_premium = sum(
                leg['premium'] * leg['quantity'] if leg['action'] == 'SELL' else -leg['premium'] * leg['quantity']
                for leg in legs
            )

            cursor.execute('''
                INSERT INTO strategy_executions
                (execution_date, symbol, ml_probability, strategy_type, oca_group, total_premium, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                execution_date,
                symbol,
                ml_probability,
                strategy_type,
                oca_group,
                total_premium,
                'OPEN'
            ))

            strategy_execution_id = cursor.lastrowid

            # Insert option legs (children)
            for leg in legs:
                cursor.execute('''
                    INSERT INTO option_legs
                    (strategy_execution_id, leg_number, action, right, strike, expiration,
                     dte_entry, entry_price, premium, quantity, delta, vega, theta, gamma, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    strategy_execution_id,
                    leg['leg_number'],
                    leg['action'],
                    leg['right'],
                    leg['strike'],
                    leg.get('expiration', ''),
                    leg['dte'],
                    leg['premium'],  # entry_price = premium for new legs
                    leg['premium'],
                    leg.get('quantity', 1),
                    leg.get('delta', 0.0),
                    leg.get('vega', 0.0),
                    leg.get('theta', 0.0),
                    leg.get('gamma', 0.0),
                    'OPEN'
                ))

            conn.commit()
            return strategy_execution_id

        except Exception as e:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_legs_by_execution(self, strategy_execution_id: int) -> List[Dict[str, Any]]:
        """Retrieve all legs for a strategy execution."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                leg_number, action, right, strike, expiration, dte_entry,
                entry_price, premium, quantity, exit_price, exit_date,
                exit_reason, profit_loss, delta, vega, theta, gamma, status
            FROM option_legs
            WHERE strategy_execution_id = ?
            ORDER BY leg_number
        ''', (strategy_execution_id,))

        rows = cursor.fetchall()
        conn.close()

        columns = [
            'leg_number', 'action', 'right', 'strike', 'expiration', 'dte_entry',
            'entry_price', 'premium', 'quantity', 'exit_price', 'exit_date',
            'exit_reason', 'profit_loss', 'delta', 'vega', 'theta', 'gamma', 'status'
        ]

        return [dict(zip(columns, row)) for row in rows]

    def get_executions_by_date(self, execution_date: str) -> List[Dict[str, Any]]:
        """Retrieve all strategy executions for a date."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT
                id, execution_date, symbol, ml_probability, strategy_type,
                oca_group, total_premium, status, created_at
            FROM strategy_executions
            WHERE execution_date = ?
            ORDER BY id
        ''', (execution_date,))

        rows = cursor.fetchall()
        conn.close()

        columns = [
            'id', 'execution_date', 'symbol', 'ml_probability', 'strategy_type',
            'oca_group', 'total_premium', 'status', 'created_at'
        ]

        return [dict(zip(columns, row)) for row in rows]
```

Integration with IronCondorStrategy:
- Add method log_execution() to IronCondorStrategy
- Call StrategyLogger.log_strategy_execution() after building legs
- Return strategy_execution_id in Signal metadata

Do NOT implement exit logging (exit_price, exit_date, exit_reason, profit_loss) - that's Phase 7.
  </action>
  <verify>
python -c "from v4.data.strategy_logger import StrategyLogger; logger = StrategyLogger(); print('Import successful')"
python -c "from v4.data.strategy_logger import StrategyLogger; import sqlite3; conn = sqlite3.connect('db/sentiment_data.db'); cursor = conn.cursor(); cursor.execute('SELECT COUNT(*) FROM strategy_executions'); print(f'Rows: {cursor.fetchone()[0]}')" works without error
  </verify>
  <done>
StrategyLogger class created in v4/data/strategy_logger.py. log_strategy_execution() inserts parent + children in transaction. get_legs_by_execution() retrieves legs with lineage. get_executions_by_date() retrieves executions by date.
</done>
</task>

<task type="auto">
  <name>Task 4: Register IronCondorStrategy in StrategyFactory</name>
  <files>v4/strategies/strategy_factory.py, v4/strategies/__init__.py</files>
  <action>
Update v4/strategies/__init__.py to export IronCondorStrategy:
```python
from .iron_condor_strategy import IronCondorStrategy

__all__ = [
    'AbstractStrategy',
    'IronCondorStrategy',
    # ... existing exports
]
```

Update v4/strategies/strategy_factory.py to register IronCondorStrategy:
```python
from .iron_condor_strategy import IronCondorStrategy

class StrategyFactory:
    def __init__(self, config):
        self.config = config
        self._strategies = {}

    def register(self, name: str, strategy_class):
        """Register a strategy class."""
        self._strategies[name] = strategy_class

    def create(self, name: str, **kwargs):
        """Create strategy instance by name."""
        if name not in self._strategies:
            raise ValueError(f"Unknown strategy: {name}")
        return self._strategies[name](self.config, **kwargs)

# Auto-register on import
_factory_instance = None

def get_factory(config):
    global _factory_instance
    if _factory_instance is None:
        _factory_instance = StrategyFactory(config)
        _factory_instance.register('iron_condor', IronCondorStrategy)
    return _factory_instance
```

Do NOT register call_spread or put_spread (those are Plans 06-02 and 06-03).
  </action>
  <verify>
python -c "from v4.strategies.strategy_factory import get_factory; from v4.config import Config; f = get_factory(Config()); s = f.create('iron_condor'); print(f'Strategy: {s.__class__.__name__}')" shows "Strategy: IronCondorStrategy"
python -c "from v4.strategies import IronCondorStrategy; print('Export successful')"
  </verify>
  <done>
IronCondorStrategy registered in StrategyFactory as 'iron_condor'. Exported in __init__.py. Factory can create instances via get_factory(config).create('iron_condor').
</done>
</task>

<task type="auto">
  <name>Task 5: Test IronCondorStrategy with mock market data</name>
  <files>v4/tests/test_iron_condor_strategy.py</files>
  <action>
Create v4/tests/test_iron_condor_strategy.py with unit tests.

**Test Cases:**
1. test_neutral_zone_entry(): ML probability 0.55 generates signal
2. test_below_zone_skip(): ML probability 0.25 returns empty list
3. test_above_zone_skip(): ML probability 0.75 returns empty list
4. test_four_legs_structure(): Signal metadata has 4 legs with correct structure
5. test_strategy_logging(): log_strategy_execution() inserts to database

**Mock Data:**
```python
mock_market_data = {
    'symbol': 'SPY',
    'price': 450.0,
    'ml_probability': 0.55,  # Neutral zone
    'option_chain': {},  # Empty (uses placeholder methods)
    'greeks': {}
}
```

Run tests: python -m pytest v4/tests/test_iron_condor_strategy.py -v

Expected results:
- 5 tests pass
- Signal generated for neutral zone (0.33-0.66)
- No signal for bearish (< 0.33) or bullish (> 0.66)
- 4 legs with actions: [SELL, BUY, SELL, BUY] and rights: [PUT, PUT, CALL, CALL]
- Database has 1 strategy_execution + 4 option_legs records
  </action>
  <verify>
python -m pytest v4/tests/test_iron_condor_strategy.py -v shows 5 passed
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM strategy_executions" returns test record count
sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM option_legs" returns 4x strategy count
  </verify>
  <done>
Test suite created with 5 tests. All tests pass. IronCondorStrategy correctly routes neutral zone (0.33-0.66) to IRON_CONDOR action. Database logging verified with parent-child lineage.
</done>
</task>

</tasks>

<verification>
Before declaring plan complete:
- [ ] `python -m pytest v4/tests/test_iron_condor_strategy.py -v` passes all 5 tests
- [ ] `sqlite3 db/sentiment_data.db .schema` shows strategy_executions and option_legs tables
- [ ] `sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM strategy_executions"` shows test data
- [ ] `sqlite3 db/sentiment_data.db "SELECT COUNT(*) FROM option_legs"` shows 4x strategy count
- [ ] IronCondorStrategy importable from v4.strategies
- [ ] StrategyFactory creates IronCondorStrategy via 'iron_condor' key
</verification>

<success_criteria>

- Database schema created with strategy_executions (parent) and option_legs (child)
- Foreign key constraint ensures lineage (legs.strategy_execution_id → executions.id)
- IronCondorStrategy class implements AbstractStrategy interface
- analyze() returns Signal for neutral zone (0.33 ≤ probability ≤ 0.66)
- _build_iron_condor() generates 4 legs: [short_put, long_put, short_call, long_call]
- StrategyLogger logs executions and legs to database
- StrategyFactory registered with 'iron_condor' key
- 5 unit tests pass
  </success_criteria>

<output>
After completion, create `.planning/phases/6-options-strategies/6-01-SUMMARY.md`:

# Phase 6 Plan 1: Iron Condor Strategy + Database Schema Summary

**Implemented Iron Condor strategy with delta-based strike selection and per-leg lifecycle logging.**

## Accomplishments

- Created database schema with strategy_executions (parent) and option_legs (child) tables
- Foreign key lineage: option_legs.strategy_execution_id → strategy_executions.id
- Implemented IronCondorStrategy class with 4-leg structure (short_put, long_put, short_call, long_call)
- Delta-based strike selection (Δ = ±0.15 for shorts, wing width = $5)
- Per-leg logging system via StrategyLogger class
- Probability routing: 0.33-0.66 → Iron Condor (neutral zone)
- Registered in StrategyFactory as 'iron_condor'

## Files Created/Modified

- `v4/sql/init_strategy_tables.sql` - Database migration script
- `db/sentiment_data.db` - Added strategy_executions and option_legs tables
- `v4/strategies/iron_condor_strategy.py` - IronCondorStrategy class
- `v4/data/strategy_logger.py` - StrategyLogger for database persistence
- `v4/strategies/strategy_factory.py` - Registered IronCondorStrategy
- `v4/strategies/__init__.py` - Exported IronCondorStrategy
- `v4/tests/test_iron_condor_strategy.py` - 5 unit tests (all passing)

## Decisions Made

- Database schema uses parent-child structure (one strategy_execution → many option_legs)
- Probability band 0.33-0.66 triggers Iron Condor (from 6-CONTEXT.md)
- Delta-based strike selection with placeholder methods (refined during testing)
- TP/SL from metadata: tp_percent=0.80, sl_multiplier=2.0 (from v2/OPTIMIZED_STRATEGY.md)
- Exit logging deferred to Phase 7 (only entry logging in this plan)

## Issues Encountered

None

## Next Step

Ready for Plan 06-02 (Call Spread Strategy) - can run in parallel since independent
</output>