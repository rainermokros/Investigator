"""Base strategy abstract class.

Defines interface for all options strategies with delta-based strike selection
and comprehensive decision logging to Delta Lake.

Pattern reference: RESEARCH.md "Pattern 4: Comprehensive Decision Logging"
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional
from datetime import datetime
import json
import warnings

try:
    from pyspark.sql import SparkSession
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    warnings.warn("PySpark not available. Decision logging will be limited.")


class StrategyError(Exception):
    """Raised when strategy validation or execution fails."""
    pass


class AbstractBaseStrategy(ABC):
    """
    Abstract base class for all options strategies.

    All strategies must:
    1. Select strikes using delta-based approach (not fixed widths)
    2. Calculate risk/reward metrics (max_profit, max_loss, RR_ratio)
    3. Validate legs form a valid strategy structure
    4. Log complete decision context to Delta Lake

    Example:
        >>> strategy = IronCondorStrategy(underlying='SPY', market_context={...})
        >>> strikes = strategy.select_strikes(option_chain, iv_rank=45.2)
        >>> risk_reward = strategy.calculate_risk_reward(strikes, option_chain)
        >>> is_valid = strategy.validate_legs(strikes)
        >>> strategy.log_decision_context({...})
    """

    def __init__(
        self,
        underlying: str,
        strategy_type: str,
        market_context: Dict
    ):
        """
        Initialize base strategy.

        Args:
            underlying: Underlying symbol
            strategy_type: Strategy type (e.g., 'iron_condor', 'call_spread')
            market_context: Dict with market conditions at decision time
        """
        self.underlying = underlying
        self.strategy_type = strategy_type
        self.market_context = market_context
        self.strategy_id = self.generate_strategy_id()

        # Decision tracking
        self.decision_data = None
        self.strikes_selected = None
        self.risk_reward = None

    @abstractmethod
    def select_strikes(
        self,
        option_chain,
        iv_rank: float
    ) -> Dict:
        """
        Select strikes using delta-based approach.

        Args:
            option_chain: DataFrame with option chain data
            iv_rank: Current IV rank for regime detection

        Returns:
            Dict mapping leg names to strike details:
                {
                    'short_call': {'strike': 495, 'delta': 16, 'mid_price': 2.50, ...},
                    'long_call': {'strike': 490, 'delta': 10, 'mid_price': 1.25, ...},
                    ...
                }
        """
        pass

    @abstractmethod
    def calculate_risk_reward(
        self,
        strikes: Dict,
        option_chain
    ) -> Dict:
        """
        Calculate risk/reward metrics for selected strikes.

        Args:
            strikes: Dict of selected strikes from select_strikes()
            option_chain: DataFrame with option chain data

        Returns:
            Dict with keys:
                - max_profit (float): Maximum potential profit
                - max_loss (float): Maximum potential loss
                - risk_reward_ratio (float): max_profit / max_loss
                - break_evens (list): Break-even points
        """
        pass

    @abstractmethod
    def validate_legs(self, strikes: Dict) -> bool:
        """
        Validate that selected strikes form a valid strategy structure.

        Args:
            strikes: Dict of selected strikes

        Returns:
            True if valid structure

        Raises:
            StrategyError: If structure is invalid
        """
        pass

    def log_decision_context(
        self,
        decision_data: Dict,
        spark: Optional[SparkSession] = None,
        data_path: str = '/data/lake/trading/decisions'
    ) -> None:
        """
        Log complete decision context to Delta Lake.

        Pattern reference: RESEARCH.md "Pattern 4: Comprehensive Decision Logging"

        Required decision_data fields:
        - decision_timestamp, underlying, spot_price, iv_rank, iv_percentile
        - market_regime, iv_regime, trend
        - candidate_strategies, selected_strategy, selection_ranking, selection_rationale
        - target_delta_ranges, selected_strikes, deltas_at_entry
        - max_profit, max_loss, risk_reward_ratio
        - errors (list), warnings (list)

        Args:
            decision_data: Dict with complete decision context
            spark: PySpark session (optional, if None will skip logging)
            data_path: Delta Lake path for decisions table
        """
        # Store decision data
        self.decision_data = decision_data

        if not SPARK_AVAILABLE or spark is None:
            warnings.warn(
                "PySpark not available - decision not logged to Delta Lake. "
                "Install: pip install pyspark delta-spark"
            )
            return

        try:
            # Build decision log record
            log_record = {
                'strategy_id': self.strategy_id,
                'strategy_type': self.strategy_type,
                'underlying': self.underlying,

                # Timestamp
                'decision_timestamp': decision_data.get('decision_timestamp', datetime.now().isoformat()),

                # Market conditions
                'spot_price': decision_data.get('spot_price'),
                'iv_rank': decision_data.get('iv_rank'),
                'iv_percentile': decision_data.get('iv_percentile'),
                'market_regime': decision_data.get('market_regime'),
                'iv_regime': decision_data.get('iv_regime'),
                'trend': decision_data.get('trend'),

                # Strategy selection
                'candidate_strategies': json.dumps(decision_data.get('candidate_strategies', [])),
                'selected_strategy': decision_data.get('selected_strategy'),
                'selection_ranking': decision_data.get('selection_ranking'),
                'selection_rationale': decision_data.get('selection_rationale'),

                # Strike selection
                'target_delta_ranges': json.dumps(decision_data.get('target_delta_ranges', {})),
                'selected_strikes': json.dumps(decision_data.get('selected_strikes', {})),
                'deltas_at_entry': json.dumps(decision_data.get('deltas_at_entry', {})),

                # Risk/reward
                'max_profit': decision_data.get('max_profit'),
                'max_loss': decision_data.get('max_loss'),
                'risk_reward_ratio': decision_data.get('risk_reward_ratio'),

                # Validation
                'whatif_margin': decision_data.get('whatif_margin'),
                'whatif_commission': decision_data.get('whatif_commission'),
                'validation_passed': decision_data.get('validation_passed', True),

                # Execution
                'order_id': decision_data.get('order_id'),
                'execution_status': decision_data.get('execution_status'),

                # Errors and warnings
                'errors': json.dumps(decision_data.get('errors', [])),
                'warnings': json.dumps(decision_data.get('warnings', [])),

                # Metadata
                'logged_at': datetime.now().isoformat()
            }

            # Write to Delta Lake
            from pyspark.sql import Row
            df = spark.createDataFrame([Row(**log_record)])
            df.write.format('delta').mode('append').save(data_path)

        except Exception as e:
            warnings.warn(f"Failed to log decision to Delta Lake: {e}")

    def generate_strategy_id(self) -> str:
        """
        Generate unique strategy ID.

        Format: strat_{YYYYMMDD}_{symbol}_{type}_{sequence}

        Returns:
            Strategy ID string
        """
        today = datetime.now().strftime('%Y%m%d')
        # In production, would query database for next sequence number
        # For now, use timestamp
        sequence = datetime.now().strftime('%H%M%S')

        type_abbr = {
            'iron_condor': 'ic',
            'iron_butterfly': 'ib',
            'bull_call_spread': 'bcs',
            'bull_put_spread': 'bps',
            'bear_call_spread': 'bcs',  # Same structure, different delta
            'bear_put_spread': 'bps',   # Same structure, different delta
            'call_spread': 'cs',
            'put_spread': 'ps'
        }.get(self.strategy_type, 'strat')

        return f"strat_{today}_{self.underlying}_{type_abbr}_{sequence}"

    def get_strategy_summary(self) -> Dict:
        """
        Get summary of strategy with all key details.

        Returns:
            Dict with strategy summary
        """
        return {
            'strategy_id': self.strategy_id,
            'strategy_type': self.strategy_type,
            'underlying': self.underlying,
            'market_context': self.market_context,
            'strikes': self.strikes_selected,
            'risk_reward': self.risk_reward,
            'decision_data': self.decision_data
        }
