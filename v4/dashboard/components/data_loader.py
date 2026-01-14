"""
Data Loader for V4 Dashboard

Provides reusable functions to query database for KPI calculations.
All functions return pandas DataFrames for easy Streamlit display.
"""

import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, List

from v4.config import Config


class DashboardDataLoader:
    """
    Load data from database for KPI dashboard.

    All queries return pandas DataFrames for Streamlit display.
    Caches data during object lifetime for performance.
    """

    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize data loader.

        Args:
            db_path: Path to SQLite database (default: from Config)
        """
        if db_path is None:
            config = Config()
            db_path = config.database.sentiment_db

        self.db_path = db_path
        self._cache = {}

    def _execute_query(self, query: str, params: tuple = None) -> pd.DataFrame:
        """Execute SQL query and return DataFrame."""
        conn = sqlite3.connect(self.db_path)
        try:
            df = pd.read_sql_query(query, conn, params=params)
            return df
        finally:
            conn.close()

    def get_last_updates(self) -> pd.DataFrame:
        """
        Get last update timestamps for all data views.

        Returns:
            DataFrame with columns: symbol, what_to_show, sec_type, last_update
        """
        query = """
            SELECT
                symbol,
                what_to_show,
                sec_type,
                last_update
            FROM last_updates
            ORDER BY symbol, what_to_show
        """

        # Parse timestamps
        df = self._execute_query(query)
        if not df.empty:
            df['last_update'] = pd.to_datetime(df['last_update'])

        return df

    def get_ml_predictions(
        self,
        symbols: List[str] = None,
        days_back: int = 7
    ) -> pd.DataFrame:
        """
        Get ML predictions with probabilities.

        Args:
            symbols: List of symbols (default: ['SPY', 'QQQ', 'IWM'])
            days_back: Number of days to look back

        Returns:
            DataFrame with columns: date, symbol, probabilities, predicted_class, confidence
        """
        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        query = """
            SELECT
                date,
                symbol,
                probabilities,
                predicted_class,
                confidence
            FROM daily_predictions
            WHERE symbol IN ({})
                AND date >= date('now', '-{} days')
            ORDER BY date DESC, symbol
        """.format(','.join(['?' for _ in symbols]), days_back)

        df = self._execute_query(query, tuple(symbols))

        # Parse JSON probabilities
        if not df.empty:
            df['prob_DOWN'] = df['probabilities'].apply(
                lambda x: eval(x)[0] if pd.notna(x) else None
            )
            df['prob_UP'] = df['probabilities'].apply(
                lambda x: eval(x)[1] if pd.notna(x) else None
            )
            df['date'] = pd.to_datetime(df['date'])

        return df

    def get_latest_predictions(self) -> pd.DataFrame:
        """
        Get the most recent prediction for each symbol.

        Returns:
            DataFrame with one row per symbol (most recent prediction)
        """
        query = """
            SELECT
                dp.*
            FROM daily_predictions dp
            INNER JOIN (
                SELECT symbol, MAX(date) as max_date
                FROM daily_predictions
                GROUP BY symbol
            ) latest ON dp.symbol = latest.symbol
                AND dp.date = latest.max_date
            ORDER BY dp.symbol
        """

        df = self._execute_query(query)

        if not df.empty:
            df['prob_DOWN'] = df['probabilities'].apply(
                lambda x: eval(x)[0] if pd.notna(x) else None
            )
            df['prob_UP'] = df['probabilities'].apply(
                lambda x: eval(x)[1] if pd.notna(x) else None
            )
            df['date'] = pd.to_datetime(df['date'])

        return df

    def get_open_strategies(self) -> pd.DataFrame:
        """
        Get all open strategy executions.

        Returns:
            DataFrame with strategy_executions details
        """
        query = """
            SELECT
                id,
                execution_date,
                symbol,
                ml_probability,
                strategy_type,
                oca_group,
                total_premium,
                status
            FROM strategy_executions
            WHERE status = 'OPEN'
            ORDER BY execution_date DESC, symbol
        """

        df = self._execute_query(query)
        if not df.empty:
            df['execution_date'] = pd.to_datetime(df['execution_date'])

        return df

    def get_option_legs(
        self,
        strategy_ids: List[int] = None,
        status: str = 'OPEN'
    ) -> pd.DataFrame:
        """
        Get option legs with Greeks and P&L.

        Args:
            strategy_ids: Filter by strategy IDs (None = all)
            status: Filter by status (OPEN, CLOSED)

        Returns:
            DataFrame with option_legs details including Greeks
        """
        if strategy_ids is None:
            query = """
                SELECT
                    ol.*
                FROM option_legs ol
                WHERE ol.status = ?
                ORDER BY ol.strategy_execution_id, ol.leg_number
            """
            df = self._execute_query(query, (status,))
        else:
            placeholders = ','.join(['?' for _ in strategy_ids])
            query = f"""
                SELECT
                    ol.*
                FROM option_legs ol
                WHERE ol.strategy_execution_id IN ({placeholders})
                    AND ol.status = ?
                ORDER BY ol.strategy_execution_id, ol.leg_number
            """
            df = self._execute_query(query, tuple(strategy_ids + [status]))

        if not df.empty:
            df['expiration'] = pd.to_datetime(df['expiration'])
            if 'exit_date' in df.columns:
                df['exit_date'] = pd.to_datetime(df['exit_date'], errors='coerce')

        return df

    def get_strategy_summary(self) -> pd.DataFrame:
        """
        Get summary of all strategies grouped by date and type.

        Returns:
            DataFrame with aggregated metrics per group
        """
        query = """
            SELECT
                se.execution_date,
                se.strategy_type,
                se.symbol,
                COUNT(DISTINCT se.id) as strategy_count,
                COUNT(DISTINCT CASE WHEN ol.status = 'OPEN' THEN se.id END) as open_count,
                COUNT(DISTINCT CASE WHEN ol.status = 'CLOSED' THEN se.id END) as closed_count
            FROM strategy_executions se
            LEFT JOIN option_legs ol ON se.id = ol.strategy_execution_id
            GROUP BY se.execution_date, se.strategy_type, se.symbol
            ORDER BY se.execution_date DESC, se.strategy_type
        """

        df = self._execute_query(query)
        if not df.empty:
            df['execution_date'] = pd.to_datetime(df['execution_date'])

        return df
