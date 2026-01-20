import asyncio
import random
import pandas as pd
import os
from datetime import datetime, timedelta, time
import pandas_market_calendars as mcal
from typing import List, Dict, Optional, Tuple
from ib_async import IB, Contract, Stock, Index, Crypto, BarData, ContFuture
import logging
import warnings
from database import DatabaseManager
import numpy as np
from sklearn.ensemble import RandomForestClassifier

logging.basicConfig(level=logging.ERROR)
logger = logging.getLogger(__name__)
warnings.filterwarnings('ignore')

class DataPrep:
    """
    A class to manage market data from IBKR TWS with local caching using Parquet files,
    and compute and manage Continuous Wavelet Transform (CWT) scalograms.
    """

    def __init__(self, host: str = '127.0.0.1', port: int = 7496, 
                 client_id: int = random.randint(4096, 8192)):
        """
        Initialize the data preparation manager.
        """
        # MarketDataManager part
        self.ib = IB()
        self.host = host
        self.port = port
        self.client_id = client_id
        self.connected = False
        
        self.db_manager = DatabaseManager()
        self.db_manager.initialize_default_configs()

        # Load configurations from database
        asset_configs = self.db_manager.load_asset_config()
        what_to_show_configs = self.db_manager.load_what_to_show_config()
        
        self.indicator_assets = {}
        self.trading_asset = ''
        self.trading_contract = None
        self.what_to_show_config = what_to_show_configs

        for symbol, config in asset_configs.items():
            contract = None
            if config['sec_type'] == 'STK':
                contract = Stock(symbol, config['exchange'], config['currency'])
            elif config['sec_type'] == 'IND':
                contract = Index(symbol, config['exchange'])
            elif config['sec_type'] == 'CRYPTO':
                contract = Crypto(symbol, config['exchange'], config['currency'])
            elif config['sec_type'] == 'FUT':
                contract = ContFuture(symbol, config['exchange'])
            
            if contract:
                if config['is_trading_asset']:
                    self.trading_asset = symbol
                    self.trading_contract = contract
                else:
                    self.indicator_assets[symbol] = contract
        
        self.bar_size_indicator = self.db_manager.load_global_config('bar_size_indicator')
        self.bar_size_trading = self.db_manager.load_global_config('bar_size_trading')

    # Methods from MarketDataManager
    async def connect(self) -> bool:
        """
        Connect to TWS/Gateway and qualify contracts.
        
        Returns:
            bool: True if connection successful, False otherwise
        """
        try:
            if not self.connected:
                await self.ib.connectAsync(self.host, self.port, self.client_id)
                self.connected = True
                logger.info("Successfully connected to TWS")

                logger.info("Qualifying contracts...")
                
                # Qualify trading contract
                try:
                    qualified = await self.ib.qualifyContractsAsync(self.trading_contract)
                    if qualified:
                        self.trading_contract = qualified[0]
                    else:
                        logger.warning(f"Could not qualify trading contract: {self.trading_contract}")
                except Exception as e:
                    logger.error(f"Error qualifying trading contract: {e}")

                # Qualify indicator assets
                for symbol, contract in self.indicator_assets.items():
                    try:
                        qualified = await self.ib.qualifyContractsAsync(contract)
                        if qualified:
                            self.indicator_assets[symbol] = qualified[0]
                        else:
                            logger.warning(f"Could not qualify indicator contract {symbol}: {contract}")
                    except Exception as e:
                        logger.error(f"Error qualifying indicator contract {symbol}: {e}")

                logger.info("Finished qualifying contracts.")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to TWS: {e}")
            self.connected = False
            return False

    def disconnect(self):
        """Disconnect from TWS/Gateway."""
        if self.connected:
            self.ib.disconnect()
            self.connected = False
            logger.info("Disconnected from TWS")

    def _bars_to_dataframe(self, bars: List[BarData]) -> pd.DataFrame:
        """
        Convert bars to pandas DataFrame.
        """
        if not bars:
            return pd.DataFrame()
            
        data = []
        for bar in bars:
            data.append({
                'date': bar.date,
                'open': bar.open,
                'high': bar.high,
                'low': bar.low,
                'close': bar.close,
                'volume': bar.volume,
                'average': bar.average,
                'barCount': bar.barCount
            })
        
        df = pd.DataFrame(data)
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
            df.set_index('date', inplace=True)
        return df

    async def get_iv_indicators(self, symbol: str, what_to_show: str, bar_size: str) -> pd.DataFrame:
        """
        Retrieves IV indicators for a given symbol and what_to_show type. 
        Loads from DB if available and up-to-date, otherwise calculates and saves.
        """
        # Try to load existing indicators from the database
        indicators_df = self.db_manager.load_iv_indicators(symbol, bar_type=what_to_show)
        
        # Get the last update time for the raw IV data
        last_iv_data_update = self.db_manager.get_last_update(symbol, what_to_show)

        needs_recalculation = False
        if indicators_df.empty:
            logger.info(f"No existing IV indicators found for {symbol} {what_to_show}. Recalculating.")
            needs_recalculation = True
        elif last_iv_data_update and (indicators_df.index.max() < last_iv_data_update):
            logger.info(f"Raw IV data for {symbol} {what_to_show} is newer than stored indicators. Recalculating.")
            needs_recalculation = True

        if needs_recalculation:
            # Fetch the raw IV data
            iv_data = await self.get_asset_data(symbol, what_to_show, bar_size, update=True)
            if not iv_data.empty:
                indicators_df = self.calculate_iv_indicators(iv_data, symbol, what_to_show)
            else:
                logger.warning(f"Could not fetch raw IV data for {symbol} {what_to_show} to calculate indicators.")
                return pd.DataFrame()
        else:
            logger.info(f"Using existing IV indicators for {symbol} {what_to_show} from database.")

        return indicators_df
    
     async def _fetch_historical_data(self, contract: Contract, what_to_show: str, 
                                   bar_size: str, duration: str = '1 Y') -> pd.DataFrame:
        """
        Fetch historical data from IBKR.
        """
        try:
            logger.info(f"Fetching {what_to_show} data for {contract.symbol} "
                       f"({bar_size}) for {duration})")
            
            bars = await self.ib.reqHistoricalDataAsync(
                contract,
                endDateTime='',
                durationStr=duration,
                barSizeSetting=bar_size,
                whatToShow=what_to_show,
                useRTH=False,
                timeout=600,
                formatDate=1
            )
            return self._bars_to_dataframe(bars)
        except Exception as e:
            logger.error(f"Error fetching historical data for {contract.symbol}: {e}")
            return pd.DataFrame()

    async def get_asset_data(self, symbol: str, what_to_show: str, 
                           bar_size: str, update: bool = True) -> pd.DataFrame:
        """
        Get data for an asset, using local data if available and updating from TWS if connected.
        """
        # Determine if we need to fetch new data based on the database manager
        needs_update = self.db_manager.should_fetch_data(symbol, what_to_show)

        if not update and not needs_update:
            logger.info(f"No update needed for {symbol} ({what_to_show}) and update is False. Returning empty DataFrame.")
            return pd.DataFrame()

        if not needs_update:
            logger.info(f"No update needed for {symbol} ({what_to_show}). Returning empty DataFrame.")
            return pd.DataFrame()
        
        if symbol == self.trading_asset:
            contract = self.trading_contract
        else:
            contract = self.indicator_assets.get(symbol)
        
        if contract is None:
            logger.error(f"Unknown symbol: {symbol}")
            return pd.DataFrame()
        
        if self.connected:
            try:
                logger.info(f"Fetching updated data for {symbol} ({what_to_show})")
                df_updated = await self._fetch_historical_data(contract, what_to_show, bar_size)
                
                if not df_updated.empty:
                    self.db_manager.set_last_update(symbol, what_to_show, datetime.now())
                    logger.info(f"Data fetched and last_update set for {symbol} ({what_to_show})")
                    return df_updated
                else:
                    logger.info(f"No new data fetched for {symbol} ({what_to_show}). Returning empty DataFrame.")
                    return pd.DataFrame()
                
            except Exception as e:
                logger.error(f"Error fetching data for {symbol}: {e}")
        
        logger.warning(f"No data available for {symbol} ({what_to_show}) and no update performed.")
        return pd.DataFrame()

    async def get_all_indicator_data(self, update: bool = True) -> Dict[str, Dict[str, pd.DataFrame]]:
        """
        Get data for all indicator assets.
        """
        data = {}
        
        for symbol in self.indicator_assets.keys():
            data[symbol] = {}
            what_to_show_list = self.what_to_show_config.get(symbol, [])
            for what_to_show in what_to_show_list:
                df = await self.get_asset_data(symbol, what_to_show, 
                                             self.bar_size_indicator, update)
                data[symbol][what_to_show] = df
        
        return data

    async def get_trading_asset_data(self, update: bool = True) -> Dict[str, pd.DataFrame]:
        """
        Get data for trading asset.
        """
        data = {}
        
        what_to_show_list = self.what_to_show_config.get(self.trading_asset, [])
        for what_to_show in what_to_show_list:
            df = await self.get_asset_data(self.trading_asset, what_to_show,
                                         self.bar_size_trading, update)
            data[what_to_show] = df
        
        return data

    async def update_all_data(self):
        """Update all data if connected to TWS."""
        if not self.connected:
            await self.connect()
        
        if self.connected:
            logger.info("Starting data update for all assets...")
            await self.get_all_indicator_data(update=True)
            await self.get_trading_asset_data(update=True)
            logger.info("Data update completed")
        else:
            logger.warning("Cannot update data: not connected to TWS")

    @staticmethod
    def _generate_trading_index_for_targets(df: pd.DataFrame) -> pd.DatetimeIndex:
        nyse = mcal.get_calendar('NYSE')
        start = df.index.min().tz_localize(None).normalize()
        end = df.index.max().tz_localize(None).normalize()
        schedule = nyse.schedule(start_date=start, end_date=end)
        schedule['market_open'] = schedule['market_open'].dt.tz_convert('US/Eastern')
        schedule['market_close'] = schedule['market_close'].dt.tz_convert('US/Eastern')
        trading_minutes_list = []
        for _, row in schedule.iterrows():
            open_time = row['market_open']
            close_time = row['market_close']
            day_minutes = pd.date_range(
                start=open_time,
                end=close_time,
                freq='30 min',
                inclusive='left'
            )
            trading_minutes_list.append(day_minutes)
        if trading_minutes_list:
            all_trading_minutes = pd.DatetimeIndex(
                pd.concat([pd.Series(idx) for idx in trading_minutes_list]),
                tz='US/Eastern'
            ).sort_values()
            all_trading_minutes = pd.DatetimeIndex(all_trading_minutes.to_series().apply(lambda x: x.replace(tzinfo=None)))
        else:
            all_trading_minutes = pd.DatetimeIndex([])
        return all_trading_minutes

    def generate_targets_and_features(self):
        logger.info("Generating targets and features...")
        df = self.db_manager.load_historical_data(self.trading_asset, 'TRADES')
        if df.empty:
            print(f"No data found for {self.trading_asset} TRADES.")
            return
        if df.index.tz is None:
            df.index = df.index.tz_localize('US/Eastern')
        df.sort_index(inplace=True)
        all_trading_minutes = self._generate_trading_index_for_targets(df)
        results = []
        for i in range(len(df) - 2):
            T = df.index[i]
            if T.tzinfo is None:
                raise ValueError("Index must be timezone-aware")
            if T.dst() != timedelta(0):
                time_to_subtract = pd.Timedelta(hours=9, minutes=30)
            else:
                time_to_subtract = pd.Timedelta(hours=13, minutes=30)
            T_adjusted = (T - time_to_subtract)
            day_of_week = T.dayofweek
            day_of_year = T.dayofyear
            hour = T.hour
            minute = T.minute
            window_end_T = df.index[i + 2]
            if T.date() != window_end_T.date():
                continue
            open_price_T = df['open'].iloc[i]
            window = df.iloc[i:i + 3]
            max_high_in_window = window['high'].max()
            min_low_in_window = window['low'].min()
            max_profit = max_high_in_window - open_price_T
            max_loss = min_low_in_window - open_price_T
            results.append({
                'symbol': self.trading_asset,
                'date': T.replace(tzinfo=None),
                'max_profit': max_profit,
                'max_loss': max_loss,
                'minutes_to_eod': T_adjusted.hour * 60 + T_adjusted.minute,
                'day_of_week': day_of_week,
                'day_of_year': day_of_year,
                'hour': hour,
                'minute': minute
            })
        if not results:
            print("No valid targets could be generated.")
            return
        target_df = pd.DataFrame(results)
        if target_df.empty:
            print("No valid targets found after filtering by trading hours.")
            return
        self.db_manager.create_target_table()
        self.db_manager.save_targets(target_df[target_df['date'].isin(all_trading_minutes)])
        print(f"Successfully generated and saved {len(target_df[target_df['date'].isin(all_trading_minutes)])} targets.")
        logger.info("Target generation and feature engineering completed.")

    def analyze_feature_importance(self):
        logger.info("Analyzing feature importance...")
        
        symbols_with_iv = self.db_manager.get_symbols_with_iv_indicators()
        
        for symbol in symbols_with_iv:
            logger.info(f"Analyzing features for {symbol}")
            iv_indicators = self.db_manager.load_iv_indicators(symbol, 'OPTION_IMPLIED_VOLATILITY')
            targets = self.db_manager.load_targets(self.trading_asset)

            if iv_indicators.empty or targets.empty:
                logger.warning(f"Not enough data for feature analysis for {symbol}.")
                continue

            iv_indicators.index = iv_indicators.index.tz_localize(None)
            
            df = pd.merge(iv_indicators, targets, left_index=True, right_index=True, how='inner')

            if df.empty:
                logger.warning(f"No matching data between IV indicators and targets for {symbol}.")
                continue

            latest_date = df.index.max()
            one_week_ago = latest_date - pd.Timedelta(days=7)
            df = df[df.index >= one_week_ago]

            df['reward_risk_ratio'] = df['max_profit'] / df['max_loss']
            df.replace([np.inf, -np.inf], np.nan, inplace=True)
            df.dropna(subset=['reward_risk_ratio'], inplace=True)
            df['target'] = df['reward_risk_ratio'] < -1.5

            features = [col for col in iv_indicators.columns if col not in ['symbol', 'bar_type', 'date']]
            X = df[features]
            y = df['target']
            
            X = X.fillna(X.mean())

            if len(X) < 50 or y.nunique() < 2:
                logger.warning(f"Not enough data or only one class for feature analysis for {symbol}.")
                continue

            model = RandomForestClassifier(n_estimators=100, random_state=42, class_weight='balanced')
            model.fit(X, y)

            importances = pd.DataFrame({
                'feature': features,
                'importance': model.feature_importances_
            }).sort_values(by='importance', ascending=False)

            self.db_manager.create_feature_importance_table()
            self.db_manager.save_feature_importance(symbol, 'OPTION_IMPLIED_VOLATILITY', importances)
            logger.info(f"Saved feature importances for {symbol}")

    def build_model_data(self):
        """
        Builds the feature matrix (X) and target variables (y) for the model.

        Returns:
            Tuple[np.ndarray, np.ndarray]: A tuple containing the feature matrix (X) and the target matrix (y).
        """
        logger.info("Building model data...")

        # 1. Load features from unified_spreads
        unified_spreads_df = self.db_manager.load_unified_spreads()
        if unified_spreads_df.empty:
            logger.error("Could not load data from unified_spreads view.")
            return np.array([]), np.array([])

        # 2. Load ULTY TRADES data to build targets
        ulty_trades_df = self.db_manager.load_historical_data('ULTY', 'TRADES')
        if ulty_trades_df.empty:
            logger.error("Could not load ULTY TRADES data.")
            return np.array([]), np.array([])

        # Ensure date columns are in the correct format for merging
        unified_spreads_df['date'] = pd.to_datetime(unified_spreads_df['date'])
        ulty_trades_df.index = pd.to_datetime(ulty_trades_df.index)

        # Set date as index for both dataframes
        unified_spreads_df.set_index('date', inplace=True)

        # 3. Calculate target variables
        # Interday return
        ulty_trades_df['interday_return'] = (ulty_trades_df['close'] - ulty_trades_df['open']) / ulty_trades_df['close']

        # Overnight return
        ulty_trades_df['overnight_return'] = (ulty_trades_df['open'].shift(-1) - ulty_trades_df['close']) / ulty_trades_df['close']

        # 4. Align features and targets
        # Merge the two dataframes on the date index
        model_data_df = pd.merge(unified_spreads_df, ulty_trades_df[['interday_return', 'overnight_return']], left_index=True, right_index=True, how='inner')

        # Drop rows with NaN values (especially the last row for overnight_return)
        model_data_df.dropna(inplace=True)

        # 5. Separate features (X) and targets (y)
        features = model_data_df.drop(columns=['interday_return', 'overnight_return'])
        targets = model_data_df[['interday_return', 'overnight_return']]

        X = features.to_numpy()
        y = targets.to_numpy()

        logger.info(f"Model data built successfully. X shape: {X.shape}, y shape: {y.shape}")

        return X, y

async def main():
    """Example usage of the DataPrep class."""
    
    data_manager = DataPrep()
    
    try:
        await data_manager.connect()
        
        print("Fetching indicator data...")
        indicator_data = await data_manager.get_all_indicator_data()
        
        print("Fetching trading asset data...")
        trading_data = await data_manager.get_trading_asset_data()

        print("\nIndicator Data (first 5 rows of SPY TRADES):")
        if 'SPY' in indicator_data and 'TRADES' in indicator_data['SPY']:
            print(indicator_data['SPY']['TRADES'].head())
        
        print("Trading Asset Data (first 5 rows of ULTY TRADES):")
        if 'TRADES' in trading_data:
            print(trading_data['TRADES'].head())

        # Demonstrate IV indicator calculation
        if 'SPY' in indicator_data and 'OPTION_IMPLIED_VOLATILITY' in indicator_data['SPY']:
            print("\nRetrieving IV Indicators for SPY OPTION_IMPLIED_VOLATILITY...")
            iv_indicators = await data_manager.get_iv_indicators(
                'SPY', 'OPTION_IMPLIED_VOLATILITY', data_manager.bar_size_indicator
            )
            if not iv_indicators.empty:
                print("\nIV Indicators for SPY (first 5 rows):")
                print(iv_indicators.head())
        
        print("\nGenerating targets and features...")
        data_manager.generate_targets_and_features()
        print("Target generation completed.")
        
        print("\nAnalyzing feature importance...")
        data_manager.analyze_feature_importance()
        print("Feature importance analysis completed.")
        
    except Exception as e:
        logger.error(f"Error in main: {e}")
    
    finally:
        data_manager.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
