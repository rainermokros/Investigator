import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
import pandas as pd

class DatabaseManager:
    def __init__(self, db_path: str = 'db/ib_ulty.db'):
        self.db_path = db_path
        self._create_tables()

    @staticmethod
    def _get_iv_indicator_column_names() -> List[str]:
        return [
            'IVPremiumShift', 'IVExpectationRange', 'IVRichness', 'IVCheapness', 'IVMomentum', 'IVSkewDirection',
            'OptionDemandPressure', 'IVBuyingInterest', 'IVSellingPressure', 'IVAccumulation', 'IVDistribution',
            'IVAbsorption', 'FearGaugeShift', 'ComplacencyGauge', 'IVPanicRatio', 'IVStressTest',
            'MarketAnxiety', 'IVRelaxation', 'IVEfficiency', 'IVMeanReversion', 'IVOscillation',
            'IVStabilization', 'IVConvergence', 'IVRegimeLevel', 'IVTrendStrength', 'IVBodyRatio',
            'IVWickRatio', 'IVUpperRejection', 'IVLowerSupport', 'IVCrushPotential', 'IVExpansionRoom',
            'IVAsymmetry', 'PremiumExhaustion', 'IVRecoveryStrength', 'IVPeakDecay', 'IVVolatility',
            'IVMidpointCross', 'IVBodyPosition', 'IVCenterGravity', 'IVPremiumGradient',
            'VolSellSignal', 'VolBuySignal', 'IVRankIntrabar', 'PremiumDecayRate', 'IVSpikeMagnitude'
        ]

    def _create_tables(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS last_updates (
                symbol TEXT NOT NULL,
                bar_type TEXT NOT NULL,
                last_update TEXT NOT NULL,
                PRIMARY KEY (symbol, bar_type)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS assets (
                symbol TEXT NOT NULL PRIMARY KEY,
                sec_type TEXT NOT NULL,
                exchange TEXT NOT NULL,
                currency TEXT NOT NULL,
                is_trading_asset INTEGER DEFAULT 0
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS what_to_show_configs (
                symbol TEXT NOT NULL,
                what_to_show TEXT NOT NULL,
                PRIMARY KEY (symbol, what_to_show),
                FOREIGN KEY (symbol) REFERENCES assets(symbol)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS global_configs (
                key TEXT NOT NULL PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        # Create iv_indicators_data table dynamically
        indicator_cols = ', '.join([f'{col} REAL' for col in self._get_iv_indicator_column_names()])
        cursor.execute(f"""
            CREATE TABLE IF NOT EXISTS iv_indicators_data (
                symbol TEXT NOT NULL,
                bar_type TEXT NOT NULL,
                date TEXT NOT NULL,
                {indicator_cols},
                PRIMARY KEY (symbol, bar_type, date)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS historical_data (
                symbol TEXT NOT NULL,
                what_to_show TEXT NOT NULL,
                date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                average REAL,
                barCount INTEGER,
                PRIMARY KEY (symbol, what_to_show, date)
            )
        """)
        conn.commit()
        conn.close()

    def get_last_update(self, symbol: str, bar_type: str) -> Optional[datetime]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT last_update FROM last_updates WHERE symbol = ? AND bar_type = ?",
            (symbol, bar_type)
        )
        result = cursor.fetchone()
        conn.close()
        if result:
            dt = datetime.fromisoformat(result[0])
            return dt.replace(tzinfo=None)
        return None

    def set_last_update(self, symbol: str, bar_type: str, last_update: datetime):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO last_updates (symbol, bar_type, last_update)
            VALUES (?, ?, ?)
            """,
            (symbol, bar_type, last_update.isoformat())
        )
        conn.commit()
        conn.close()

    def save_historical_data(self, symbol: str, what_to_show: str, data_df: pd.DataFrame):
        if data_df.empty:
            return

        conn = sqlite3.connect(self.db_path)
        
        # Prepare dataframe for SQL
        df_to_save = data_df.copy()
        df_to_save['date'] = df_to_save.index.strftime('%Y-%m-%d %H:%M:%S')
        df_to_save['symbol'] = symbol
        df_to_save['what_to_show'] = what_to_show

        # Ensure columns match the table schema, fill missing with None
        expected_cols = ['symbol', 'what_to_show', 'date', 'open', 'high', 'low', 'close', 'volume', 'average', 'barCount']
        for col in expected_cols:
            if col not in df_to_save.columns:
                df_to_save[col] = None
        
        df_to_save = df_to_save[expected_cols]

        df_to_save.to_sql('historical_data', conn, if_exists='append', index=False)
        conn.close()



    def save_asset_config(self, symbol: str, sec_type: str, exchange: str, currency: str, is_trading_asset: bool = False):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO assets (symbol, sec_type, exchange, currency, is_trading_asset)
            VALUES (?, ?, ?, ?, ?)
            """,
            (symbol, sec_type, exchange, currency, 1 if is_trading_asset else 0)
        )
        conn.commit()
        conn.close()

    def load_asset_config(self) -> Dict[str, Dict[str, str]]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT symbol, sec_type, exchange, currency, is_trading_asset FROM assets")
        rows = cursor.fetchall()
        conn.close()
        config = {}
        for row in rows:
            symbol, sec_type, exchange, currency, is_trading_asset = row
            config[symbol] = {
                'sec_type': sec_type,
                'exchange': exchange,
                'currency': currency,
                'is_trading_asset': bool(is_trading_asset)
            }
        return config

    def save_what_to_show_config(self, symbol: str, what_to_show_list: List[str]):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM what_to_show_configs WHERE symbol = ?", (symbol,))
        for what_to_show in what_to_show_list:
            cursor.execute(
                """
                INSERT OR REPLACE INTO what_to_show_configs (symbol, what_to_show)
                VALUES (?, ?)
                """,
                (symbol, what_to_show)
            )
        conn.commit()
        conn.close()

    def load_what_to_show_config(self) -> Dict[str, List[str]]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT symbol, what_to_show FROM what_to_show_configs")
        rows = cursor.fetchall()
        conn.close()
        config = {}
        for row in rows:
            symbol, what_to_show = row
            if symbol not in config:
                config[symbol] = []
            config[symbol].append(what_to_show)
        return config

    def save_global_config(self, key: str, value: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO global_configs (key, value)
            VALUES (?, ?)
            """,
            (key, value)
        )
        conn.commit()
        conn.close()

    def load_global_config(self, key: str) -> Optional[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM global_configs WHERE key = ?", (key,))
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else None

    def save_iv_indicators(self, symbol: str, bar_type: str, indicators_df: pd.DataFrame):
        if indicators_df.empty:
            return

        conn = sqlite3.connect(self.db_path)

        # Delete existing indicators for this symbol and bar_type to avoid unique constraint errors
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM iv_indicators_data WHERE symbol = ? AND bar_type = ?",
            (symbol, bar_type)
        )
        conn.commit()

        # Ensure 'date' column is in the correct format for SQLite
        indicators_df['date'] = indicators_df.index.strftime('%Y-%m-%d %H:%M:%S')
        indicators_df['symbol'] = symbol
        indicators_df['bar_type'] = bar_type

        # Define columns to save (symbol, bar_type, date, and all indicator columns)
        cols_to_save = ['symbol', 'bar_type', 'date'] + self._get_iv_indicator_column_names()
        
        # Filter DataFrame to only include columns that exist in the table schema
        # This prevents errors if the DataFrame has extra columns not defined in the DB
        indicators_df_filtered = indicators_df[cols_to_save]

        indicators_df_filtered.to_sql('iv_indicators_data', conn, if_exists='append', index=False)
        conn.close()

    def load_iv_indicators(self, symbol: str, bar_type: str, 
                           start_date: Optional[datetime] = None, 
                           end_date: Optional[datetime] = None) -> pd.DataFrame:
        conn = sqlite3.connect(self.db_path)
        query = f"SELECT * FROM iv_indicators_data WHERE symbol = '{symbol}' AND bar_type = '{bar_type}'"
        
        if start_date:
            query += f" AND date >= '{start_date.strftime('%Y-%m-%d %H:%M:%S')}'"
        if end_date:
            query += f" AND date <= '{end_date.strftime('%Y-%m-%d %H:%M:%S')}'"
        
        query += " ORDER BY date"

        df = pd.read_sql(query, conn, parse_dates=['date'])
        conn.close()
        
        if not df.empty:
            df.set_index('date', inplace=True)
            # Drop symbol and what_to_show columns as they are now part of the query context
            df.drop(columns=['symbol', 'bar_type'], inplace=True, errors='ignore')

        return df

    def load_historical_data(self, symbol: str, what_to_show: str,
                           start_date: Optional[datetime] = None,
                           end_date: Optional[datetime] = None) -> pd.DataFrame:
        conn = sqlite3.connect(self.db_path)
        query = "SELECT * FROM historical_data WHERE symbol = ? AND what_to_show = ?"
        params = [symbol, what_to_show]

        if start_date:
            query += " AND date >= ?"
            params.append(start_date.strftime('%Y-%m-%d %H:%M:%S'))
        if end_date:
            query += " AND date <= ?"
            params.append(end_date.strftime('%Y-%m-%d %H:%M:%S'))

        query += " ORDER BY date"

        df = pd.read_sql(query, conn, params=params, parse_dates=['date'])
        conn.close()

        if not df.empty:
            df.set_index('date', inplace=True)
            df.drop(columns=['symbol', 'what_to_show'], inplace=True, errors='ignore')

        return df

    def create_target_table(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS targets (
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                max_profit REAL,
                max_loss REAL,
                minutes_to_eod REAL,
                day_of_week INTEGER,
                day_of_year INTEGER,
                hour INTEGER,
                minute INTEGER,
                PRIMARY KEY (symbol, date)
            )
        """)
        conn.commit()
        conn.close()

    def save_targets(self, targets_df: pd.DataFrame):
        if targets_df.empty:
            return

        conn = sqlite3.connect(self.db_path)


        # Ensure 'date' is a column and in the correct format
        if not isinstance(targets_df.index, pd.DatetimeIndex):
            targets_df = targets_df.reset_index()

        expected_cols = ['symbol', 'date', 'max_profit', 'max_loss', 'minutes_to_eod', 'day_of_week', 'day_of_year', 'hour', 'minute']
        targets_df = targets_df[expected_cols]

        targets_df.to_sql('targets', conn, if_exists='replace', index=False)
        conn.close()

    def load_targets(self, symbol: str,
                   start_date: Optional[datetime] = None,
                   end_date: Optional[datetime] = None) -> pd.DataFrame:
        conn = sqlite3.connect(self.db_path)
        query = "SELECT * FROM targets WHERE symbol = ?"
        params = [symbol]

        if start_date:
            query += " AND date >= ?"
            params.append(start_date.strftime('%Y-%m-%d %H:%M:%S'))
        if end_date:
            query += " AND date <= ?"
            params.append(end_date.strftime('%Y-%m-%d %H:%M:%S'))

        query += " ORDER BY date"

        df = pd.read_sql(query, conn, params=params, parse_dates=['date'])
        conn.close()

        if not df.empty:
            df.set_index('date', inplace=True)
            df.drop(columns=['symbol'], inplace=True, errors='ignore')

        return df



    def initialize_default_configs(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Check if assets table is empty
        cursor.execute("SELECT COUNT(*) FROM assets")
        if cursor.fetchone()[0] == 0:
            # Default indicator assets
            self.save_asset_config('VIX', 'IND', 'CBOE', 'USD')
            self.save_asset_config('SPY', 'STK', 'ARCA', 'USD')
            self.save_asset_config('BTC', 'CRYPTO', 'PAXOS', 'USD')
            self.save_asset_config('TLT', 'STK', 'ARCA', 'USD')
            self.save_asset_config('GLD', 'STK', 'ARCA', 'USD')
            self.save_asset_config('GC', 'FUT', 'COMEX', 'USD')
            # Default trading asset
            self.save_asset_config('ULTY', 'STK', 'SMART', 'USD', is_trading_asset=True)

            # Default what_to_show configs
            self.save_what_to_show_config('VIX', ['TRADES', 'OPTION_IMPLIED_VOLATILITY'])
            self.save_what_to_show_config('SPY', ['TRADES', 'BID', 'ASK', 'HISTORICAL_VOLATILITY', 'OPTION_IMPLIED_VOLATILITY'])
            self.save_what_to_show_config('BTC', ['AGGTRADES', 'BID', 'ASK'])
            self.save_what_to_show_config('TLT', ['TRADES', 'BID', 'ASK', 'HISTORICAL_VOLATILITY', 'OPTION_IMPLIED_VOLATILITY'])
            self.save_what_to_show_config('GLD', ['TRADES', 'BID', 'ASK', 'HISTORICAL_VOLATILITY', 'OPTION_IMPLIED_VOLATILITY'])
            self.save_what_to_show_config('GC', ['MIDPOINT', 'BID', 'ASK'])
            self.save_what_to_show_config('ULTY', ['TRADES', 'BID', 'ASK', 'HISTORICAL_VOLATILITY', 'OPTION_IMPLIED_VOLATILITY'])

            # Default global configs
            self.save_global_config('trading_asset_symbol', 'ULTY')
            self.save_global_config('bar_size_indicator', '4 hours')
            self.save_global_config('bar_size_trading', '30 mins')
        conn.close()

    @staticmethod
    def get_intervals_config() -> Dict[str, Any]:
        """Determine if new data fetch is needed based on interval distribution."""
        intervals = {
            'ULTY': {'TRADES': timedelta(minutes=30)},
            'SPY': {'IV': timedelta(hours=4)},
            'VIX': {'IV': timedelta(hours=4)},
            'GC': {'IV': timedelta(hours=4)},
            'BTC': {'TRADES': timedelta(hours=4)},
            'GLD': {'IV': timedelta(hours=4)},
            'TLT': {'IV': timedelta(hours=4)},
            'ALL': {'HISTORICAL_VOLATILITY': timedelta(hours=24)}
        }
        return intervals

    def should_fetch_data(self, symbol: str, bar_type: str) -> bool:
        current_time = datetime.utcnow()
        last_update = self.get_last_update(symbol, bar_type)
        intervals = self.get_intervals_config()

        required_interval = None
        if symbol in intervals and bar_type in intervals[symbol]:
            required_interval = intervals[symbol][bar_type]
        elif 'ALL' in intervals and bar_type in intervals['ALL']:
            required_interval = intervals['ALL'][bar_type]

        if required_interval is None:
            # If no specific interval is defined, always fetch (or define a default)
            return True 
        
        if last_update is None:
            return True # No previous update, so fetch

        time_since_update = current_time - last_update
        return time_since_update >= required_interval

    def get_symbols_with_iv_indicators(self) -> List[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT symbol FROM iv_indicators_data WHERE bar_type = 'OPTION_IMPLIED_VOLATILITY'")
        symbols = [row[0] for row in cursor.fetchall()]
        conn.close()
        return symbols

    def create_feature_importance_table(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS feature_importance (
                symbol TEXT NOT NULL,
                bar_type TEXT NOT NULL,
                feature TEXT NOT NULL,
                importance REAL NOT NULL,
                PRIMARY KEY (symbol, bar_type, feature)
            )
        """)
        conn.commit()
        conn.close()

    def save_feature_importance(self, symbol: str, bar_type: str, importances_df: pd.DataFrame):
        if importances_df.empty:
            return

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Delete existing importances for this symbol and bar_type
        cursor.execute(
            "DELETE FROM feature_importance WHERE symbol = ? AND bar_type = ?",
            (symbol, bar_type)
        )
        conn.commit()

        # Prepare dataframe for SQL
        df_to_save = importances_df.copy()
        df_to_save['symbol'] = symbol
        df_to_save['bar_type'] = bar_type
        
        # Ensure columns match the table schema
        expected_cols = ['symbol', 'bar_type', 'feature', 'importance']
        df_to_save = df_to_save[expected_cols]

        df_to_save.to_sql('feature_importance', conn, if_exists='append', index=False)
        conn.close()

    def load_unified_spreads(self) -> pd.DataFrame:
        """
        Loads the unified_spreads view from the database.

        Returns:
            pd.DataFrame: A DataFrame containing the data from the unified_spreads view.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            df = pd.read_sql("SELECT * FROM unified_spreads", conn, parse_dates=['date'])
        except pd.io.sql.DatabaseError as e:
            print(f"Error loading unified_spreads view: {e}")
            df = pd.DataFrame()
        conn.close()
        return df