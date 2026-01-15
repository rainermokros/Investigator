"""
KPI Calculator for V4 Dashboard

Calculate KPIs from loaded data:
- Net delta per strategy group
- Total P&L (realized + unrealized)
- Margin requirements
- TP/SL status
- Greeks exposure
"""

import pandas as pd
from typing import Dict, List, Optional


class KPICalculator:
    """
    Calculate KPIs from strategy and option leg data.

    All methods work with pandas DataFrames from data_loader.
    """

    @staticmethod
    def calculate_net_delta(option_legs_df: pd.DataFrame) -> float:
        """
        Calculate net delta for option legs.

        Formula: SUM(delta * quantity)

        Args:
            option_legs_df: DataFrame from get_option_legs()

        Returns:
            Net delta (float)
        """
        if option_legs_df.empty:
            return 0.0

        return (option_legs_df['delta'] * option_legs_df['quantity']).sum()

    @staticmethod
    def calculate_total_pnl(option_legs_df: pd.DataFrame) -> Dict[str, float]:
        """
        Calculate total P&L (realized + unrealized).

        Realized: SUM(profit_loss) for closed legs
        Unrealized: SUM((current_premium - entry_price) * quantity) for open legs

        Args:
            option_legs_df: DataFrame from get_option_legs()

        Returns:
            {'realized': float, 'unrealized': float, 'total': float}
        """
        if option_legs_df.empty:
            return {'realized': 0.0, 'unrealized': 0.0, 'total': 0.0}

        # Realized P&L (closed legs with exit_price)
        closed = option_legs_df[option_legs_df['status'] == 'CLOSED']
        realized = closed['profit_loss'].sum() if not closed.empty else 0.0

        # Unrealized P&L (open legs with current premium)
        open_legs = option_legs_df[option_legs_df['status'] == 'OPEN']
        if not open_legs.empty:
            # Use 'current_premium' as current price (updated by monitoring)
            unrealized = ((open_legs['current_premium'] - open_legs['entry_price'])
                          * open_legs['quantity'] * 100).sum()
        else:
            unrealized = 0.0

        return {
            'realized': float(realized),
            'unrealized': float(unrealized),
            'total': float(realized + unrealized)
        }

    @staticmethod
    def calculate_greeks_exposure(
        option_legs_df: pd.DataFrame
    ) -> Dict[str, float]:
        """
        Calculate total Greeks exposure.

        Args:
            option_legs_df: DataFrame from get_option_legs()

        Returns:
            {'delta': float, 'gamma': float, 'theta': float, 'vega': float}
        """
        if option_legs_df.empty:
            return {'delta': 0.0, 'gamma': 0.0, 'theta': 0.0, 'vega': 0.0}

        return {
            'delta': float((option_legs_df['delta'] * option_legs_df['quantity']).sum()),
            'gamma': float((option_legs_df['gamma'] * option_legs_df['quantity']).sum()),
            'theta': float((option_legs_df['theta'] * option_legs_df['quantity']).sum()),
            'vega': float((option_legs_df['vega'] * option_legs_df['quantity']).sum())
        }

    @staticmethod
    def check_tp_sl_status(option_legs_df: pd.DataFrame) -> Dict[str, int]:
        """
        Check if any legs have hit TP or SL.

        Args:
            option_legs_df: DataFrame from get_option_legs()

        Returns:
            {'tp_triggered': int, 'sl_triggered': int, 'dte_triggered': int}
        """
        if option_legs_df.empty:
            return {'tp_triggered': 0, 'sl_triggered': 0, 'dte_triggered': 0}

        closed = option_legs_df[option_legs_df['status'] == 'CLOSED']

        if closed.empty:
            return {'tp_triggered': 0, 'sl_triggered': 0, 'dte_triggered': 0}

        return {
            'tp_triggered': int((closed['exit_reason'] == 'TP').sum()),
            'sl_triggered': int(closed['exit_reason'].str.contains('SL_', na=False).sum()),
            'dte_triggered': int((closed['exit_reason'] == 'DTE').sum())
        }

    @staticmethod
    def group_strategies_by_date_and_type(
        strategies_df: pd.DataFrame,
        option_legs_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Group strategies by date and type with aggregated metrics.

        Args:
            strategies_df: DataFrame from get_open_strategies()
            option_legs_df: DataFrame from get_option_legs(strategy_ids)

        Returns:
            DataFrame with columns: strategy_id, execution_date, strategy_type, symbol, count,
                                   net_delta, realized_pnl, unrealized_pnl, total_pnl,
                                   tp_triggered, sl_triggered, dte_triggered
        """
        if strategies_df.empty:
            return pd.DataFrame()

        results = []

        for _, strategy in strategies_df.iterrows():
            strategy_id = strategy['id']

            # Get legs for this strategy
            legs = option_legs_df[
                option_legs_df['strategy_execution_id'] == strategy_id
            ]

            if legs.empty:
                continue

            # Calculate KPIs
            net_delta = KPICalculator.calculate_net_delta(legs)
            pnl = KPICalculator.calculate_total_pnl(legs)
            tp_sl = KPICalculator.check_tp_sl_status(legs)

            results.append({
                'strategy_id': strategy_id,
                'execution_date': strategy['execution_date'],
                'strategy_type': strategy['strategy_type'],
                'symbol': strategy['symbol'],
                'count': len(legs),
                'net_delta': net_delta,
                'realized_pnl': pnl['realized'],
                'unrealized_pnl': pnl['unrealized'],
                'total_pnl': pnl['total'],
                'tp_triggered': tp_sl['tp_triggered'],
                'sl_triggered': tp_sl['sl_triggered'],
                'dte_triggered': tp_sl['dte_triggered']
            })

        return pd.DataFrame(results)

    @staticmethod
    def calculate_margin_requirement(
        option_legs_df: pd.DataFrame,
        multiplier: float = 100.0
    ) -> float:
        """
        Estimate margin requirement for option positions.

        Simplified formula: MAX(abs(delta) * underlying_price * quantity * multiplier)

        Args:
            option_legs_df: DataFrame from get_option_legs()
            multiplier: Contract multiplier (default 100 for US options)

        Returns:
            Estimated margin requirement (float)
        """
        if option_legs_df.empty:
            return 0.0

        # This is a simplified calculation
        # In production, use IB margin requirement API
        abs_delta = (option_legs_df['delta']).abs()
        underlying_price = 500.0  # Placeholder: SPY ~$500
        quantity = option_legs_df['quantity']

        margin_per_contract = abs_delta * underlying_price * multiplier
        total_margin = (margin_per_contract * quantity).sum()

        return float(total_margin)
