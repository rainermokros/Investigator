"""
IBKR Data Ingestion Module

Collects historical market data from Interactive Brokers.
"""

from .ib_connection import IBConnection
from .contract_resolver import get_contract

__all__ = ["IBConnection", "get_contract"]
