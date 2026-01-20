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

        # Parse timestamps - handle mixed formats (date-only and datetime)
        df = self._execute_query(query)
        if not df.empty:
            df['last_update'] = pd.to_datetime(df['last_update'], format='mixed')

        return df

    def get_ml_predictions(
        self,
        symbols: List[str] = None,
        days_back: int = 7
    ) -> pd.DataFrame:
        """
        Get ML predictions with probabilities - ONLY LAST PREDICTION PER DAY.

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
            FROM daily_predictions dp
            WHERE id IN (
                -- Get the last prediction (highest id) for each date/symbol
                SELECT MAX(id)
                FROM daily_predictions
                WHERE symbol IN ({})
                GROUP BY date, symbol
            )
            ORDER BY date DESC, symbol
        """.format(','.join(['?' for _ in symbols]))

        df = self._execute_query(query, tuple(symbols))

        # Parse JSON probabilities
        if not df.empty:
            import json
            df['prob_DOWN'] = df['probabilities'].apply(
                lambda x: json.loads(x).get('class_0') if pd.notna(x) else None
            )
            df['prob_UP'] = df['probabilities'].apply(
                lambda x: json.loads(x).get('class_1') if pd.notna(x) else None
            )
            df['date'] = pd.to_datetime(df['date'])

        return df

    def get_latest_predictions(self) -> pd.DataFrame:
        """
        Get the most recent prediction for each symbol with IV, price, and volume from market_data.

        Returns:
            DataFrame with one row per symbol (most recent prediction + market data)
        """
        # First get the latest prediction per symbol
        query = """
            SELECT
                dp.id,
                dp.symbol,
                dp.date,
                dp.probabilities,
                dp.predicted_class,
                dp.confidence
            FROM daily_predictions dp
            INNER JOIN (
                SELECT symbol, MAX(id) as max_id
                FROM daily_predictions
                GROUP BY symbol
            ) latest ON dp.id = latest.max_id
            ORDER BY dp.symbol
        """

        df = self._execute_query(query)

        if not df.empty:
            import json
            df['prob_DOWN'] = df['probabilities'].apply(
                lambda x: json.loads(x).get('class_0') if pd.notna(x) else None
            )
            df['prob_UP'] = df['probabilities'].apply(
                lambda x: json.loads(x).get('class_1') if pd.notna(x) else None
            )
            df['date'] = pd.to_datetime(df['date'])

            # Now fetch latest market data for each symbol from market_data table
            for idx, row in df.iterrows():
                symbol = row['symbol']
                pred_date = row['date'].date()  # Get date part only

                # Get latest TRADES data for price and volume
                query_trades = f"""
                    SELECT close, volume
                    FROM market_data
                    WHERE symbol = ?
                      AND what_to_show = 'TRADES'
                      AND date <= ?
                    ORDER BY date DESC
                    LIMIT 1
                """
                trades_data = self._execute_query(query_trades, (symbol, pred_date))

                if not trades_data.empty:
                    df.at[idx, 'current_price'] = trades_data.iloc[0]['close']
                    df.at[idx, 'volume'] = trades_data.iloc[0]['volume']
                else:
                    df.at[idx, 'current_price'] = None
                    df.at[idx, 'volume'] = None

                # Get latest IV data
                query_iv = f"""
                    SELECT close
                    FROM market_data
                    WHERE symbol = ?
                      AND what_to_show = 'OPTION_IMPLIED_VOLATILITY'
                      AND date <= ?
                    ORDER BY date DESC
                    LIMIT 1
                """
                iv_data = self._execute_query(query_iv, (symbol, pred_date))

                if not iv_data.empty:
                    df.at[idx, 'iv_close'] = iv_data.iloc[0]['close']
                else:
                    df.at[idx, 'iv_close'] = 0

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

    def get_prediction_accuracy(
        self,
        symbols: List[str] = None,
        days_back: int = 30
    ) -> pd.DataFrame:
        """
        Get prediction accuracy by comparing predictions with actual market moves.

        For each prediction, check if the price moved in the predicted direction
        within 1, 3, and 5 days.

        Args:
            symbols: List of symbols (default: ['SPY', 'QQQ', 'IWM'])
            days_back: Number of days to look back

        Returns:
            DataFrame with prediction accuracy metrics
        """
        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        placeholders = ','.join(['?' for _ in symbols])

        # Get predictions that are at least 5 days old
        query = """
            SELECT
                dp.id,
                dp.symbol,
                dp.date as prediction_date,
                dp.predicted_class,
                dp.confidence
            FROM daily_predictions dp
            WHERE dp.symbol IN ({})
              AND dp.date <= date('now', '-5 days')
              AND dp.id IN (
                  SELECT MAX(id)
                  FROM daily_predictions
                  WHERE symbol IN ({})
                  GROUP BY date, symbol
              )
            ORDER BY dp.date DESC, dp.symbol
        """.format(placeholders, placeholders)

        df = self._execute_query(query, tuple(symbols + symbols))

        if df.empty:
            return df

        df['prediction_date'] = pd.to_datetime(df['prediction_date'])

        # For each prediction, check actual results
        results = []

        for _, row in df.iterrows():
            symbol = row['symbol']
            pred_date = row['prediction_date']
            pred_class = row['predicted_class']

            # Get prediction date closing price
            query_price = """
                SELECT close
                FROM market_data
                WHERE symbol = ?
                  AND what_to_show = 'TRADES'
                  AND date <= ?
                ORDER BY date DESC
                LIMIT 1
            """
            price_result = self._execute_query(query_price, (symbol, pred_date))

            if price_result.empty:
                continue

            pred_price = price_result.iloc[0]['close']

            # Check 1, 3, 5 day results
            for days in [1, 3, 5]:
                target_date = pred_date + pd.Timedelta(days=days)

                # Get price on target date (or closest available)
                query_target = """
                    SELECT close
                    FROM market_data
                    WHERE symbol = ?
                      AND what_to_show = 'TRADES'
                      AND date >= ?
                      AND date <= ?
                    ORDER BY date ASC
                    LIMIT 1
                """
                target_result = self._execute_query(query_target, (symbol, pred_date, target_date))

                if not target_result.empty:
                    target_price = target_result.iloc[0]['close']

                    # Calculate actual move
                    actual_move = (target_price - pred_price) / pred_price

                    # Determine if prediction was correct
                    # UP prediction (1) = price should go up
                    # DOWN prediction (0) = price should go down
                    if pred_class == 1:  # Predicted UP
                        is_correct = actual_move > 0
                    else:  # Predicted DOWN
                        is_correct = actual_move < 0

                    results.append({
                        'id': row['id'],
                        'symbol': symbol,
                        'prediction_date': pred_date,
                        'days_ahead': days,
                        'predicted_class': pred_class,
                        'predicted_direction': 'UP' if pred_class == 1 else 'DOWN',
                        'pred_price': pred_price,
                        'target_price': target_price,
                        'actual_move_pct': actual_move * 100,
                        'is_correct': int(is_correct),
                        'confidence': row['confidence']
                    })

        if results:
            accuracy_df = pd.DataFrame(results)
            accuracy_df['prediction_date'] = pd.to_datetime(accuracy_df['prediction_date'])
        else:
            accuracy_df = pd.DataFrame()

        return accuracy_df
