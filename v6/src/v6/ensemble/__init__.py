"""
Ensemble methods for V6 trading system.

This module provides ensemble functionality for combining multiple ML models
to improve prediction accuracy through voting and averaging techniques.
"""

from v6.ensemble.voting_ensemble import VotingEnsemble

# Import performance tracker when available
try:
    from v6.ensemble.performance_tracker import EnsemblePerformanceTracker
    __all__ = [
        "VotingEnsemble",
        "EnsemblePerformanceTracker",
    ]
except ImportError:
    __all__ = ["VotingEnsemble"]
