"""Order execution components for trading system.

This module provides:
- WhatIfValidator: Pre-execution margin/cost validation
- ComboOrderManager: BAG contract builder and executor
- OrderTracker: Order lifecycle tracking via callbacks
- ExecutionPipeline: End-to-end orchestration

Pattern reference: RESEARCH.md "Pattern 2: IB Combo Order for Atomic Execution"
"""

from v5.trading.execution.what_if_validator import WhatIfValidator, MarginExceededException
from v5.trading.execution.combo_order_manager import ComboOrderManager
from v5.trading.execution.order_tracker import OrderTracker
from v5.trading.execution.execution_pipeline import ExecutionPipeline

__all__ = [
    'WhatIfValidator',
    'MarginExceededException',
    'ComboOrderManager',
    'OrderTracker',
    'ExecutionPipeline'
]
