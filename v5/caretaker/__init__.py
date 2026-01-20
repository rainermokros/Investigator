"""
V5 Caretaker Bot - Position Monitoring & Management System

This package provides automated position monitoring and decision-making
for option strategies based on Greeks, IV, and UPL.

Main Components:
    CaretakerBot: Main orchestration class
    IBDataFetcher: Real-time Greeks from IB
    DecisionEngine: 8 priority decision rules
    ExecutionEngine: Close/roll execution
    RollBuilder: Roll strategy builder
    models: Data models (Decision, PositionSnapshot, etc.)

Usage:
    from v5.caretaker.caretaker_bot import CaretakerBot

    bot = CaretakerBot(v4_db_path='db/sentiment_data.db')
    await bot.start()
"""

from v5.caretaker.models import (
    Decision,
    PositionSnapshot,
    LegData,
    ExecutionResult,
    AdjustmentLog,
    DecisionAction,
    Urgency,
    AdjustmentType,
    Outcome,
)

from v5.caretaker.ib_data_fetcher import IBDataFetcher
from v5.caretaker.decision_engine import DecisionEngine
from v5.caretaker.execution_engine import ExecutionEngine
from v5.caretaker.rolling_logic import RollBuilder, RollStrategy
from v5.caretaker.caretaker_bot import CaretakerBot

__all__ = [
    # Models
    "Decision",
    "PositionSnapshot",
    "LegData",
    "ExecutionResult",
    "AdjustmentLog",
    "DecisionAction",
    "Urgency",
    "AdjustmentType",
    "Outcome",
    # Components
    "CaretakerBot",
    "IBDataFetcher",
    "DecisionEngine",
    "ExecutionEngine",
    "RollBuilder",
    # Note: RollStrategy is from rolling_logic, not models
    "RollStrategy",
]

__version__ = "5.0.0"
__author__ = "V5 Caretaker Team"
