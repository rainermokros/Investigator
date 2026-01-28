"""Delta Lake table managers for trading system.

This module provides DeltaTableManager classes for:
- Strategies table (parent): Strategy metadata
- Legs table (child): Strategy legs with foreign key to strategies
- Executions table: Order execution audit log

Pattern reference: RESEARCH.md "Pattern 3: Delta Lake Schema for Strategy-to-Legs Relationship"
"""

from v5.trading.delta_lake.strategies_table import StrategiesTable
from v5.trading.delta_lake.legs_table import LegsTable
from v5.trading.delta_lake.executions_table import ExecutionsTable

__all__ = [
    'StrategiesTable',
    'LegsTable',
    'ExecutionsTable'
]
