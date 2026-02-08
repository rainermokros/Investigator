"""
Ensemble methods for V6 trading system.

This module provides ensemble functionality for combining multiple ML models
to improve prediction accuracy through voting and averaging techniques.
"""

from v6.ensemble.voting_ensemble import VotingEnsemble
from v6.ensemble.performance_tracker import EnsemblePerformanceTracker

__all__ = [
    "VotingEnsemble",
    "EnsemblePerformanceTracker",
]
