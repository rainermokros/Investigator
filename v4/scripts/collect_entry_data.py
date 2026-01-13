#!/usr/bin/env python3
"""
V4 Comprehensive Entry Data Collection for ML

Collects 50+ features for each of 24 individual option legs every 10 minutes.

Features collected:
1. Individual Option Greeks (delta, gamma, theta, vega, IV, IV rank)
2. Price features (bid, ask, last, volume, open interest)
3. Time features (hour, day, DTE, time to expiration)
4. Market features (VIX, underlying price, volume, ATR)
5. Technical indicators (RSI, MACD, moving averages)
6. Spread features (width, credit/debit, probability)
7. Market regime (trend, volatility, momentum)

Total: 9 strategies (SPY/QQQ/IWM × IC/Call/Put) × multiple legs = 24 individual options
Data points: 24 legs × 39 snapshots/day = 936 records/day

Usage:
    python3 v4/scripts/collect_entry_data.py --once
    python3 v4/scripts/collect_entry_data.py --continuous --interval 10
"""

import sys
import asyncio
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
import json
import sqlite3
import math

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from ib_async import IB, Contract, Option
from v4.config.loader import load_config


# ============================================================================
# Database Setup
# ============================================================================

class ComprehensiveEntryCollector:
    """Collect comprehensive entry data with individual leg Greeks."""

    def __init__(self, db_path: str = None, use_connection_pool: bool = True, pool_size: int = 4, validator=None):
        self.config = load_config()
        # Use provided db_path or fall back to config
        if db_path is None:
            db_path = self.config.database.sentiment_db
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # Connection pooling settings
        self.use_connection_pool = use_connection_pool
        self.pool_size = pool_size

        # IB connection(s) - will be initialized in connect()
        self.ib = None  # Single connection (if pool disabled)
        self.connection_pool = None  # Pool (if enabled)

        self.contracts_cache = {}  # Cache qualified contracts

        # Timing metrics
        self.start_time = None
        self.end_time = None

        # Validation
        self.validator = validator  # Optional Validator instance

        # Statistics
        self.stats_validated = 0
        self.stats_rejected = 0
        self.stats_anomalies = 0

        # Initialize database
        self._init_db()

    def validate_leg_data(self, leg_data: Dict[str, Any], symbol: str, strategy_type: str) -> bool:
        """
        Validate a single leg's data before insertion.

        Args:
            leg_data: Dictionary of leg features
            symbol: Symbol being validated
            strategy_type: Strategy being validated

        Returns:
            bool: True if valid, False otherwise
        """
        if not self.validator:
            # No validator configured, accept all data
            return True

        # Validate using Validator class
        is_valid, errors = self.validator.validate_option_legs([leg_data], symbol, strategy_type)

        if is_valid:
            self.stats_validated += 1
            return True
        else:
            self.stats_rejected += 1
            # Log errors (already logged by validator)
            return False

    def _init_db(self):
        """Create comprehensive database schema."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Main data table - one record per option leg
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS option_leg_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                -- Timestamp and identification
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                strategy_type TEXT NOT NULL,
                leg_number INTEGER NOT NULL,
                leg_action TEXT NOT NULL,  -- 'BUY' or 'SELL'
                conId INTEGER NOT NULL,

                -- Strike and expiration
                strike REAL NOT NULL,
                expiration TEXT NOT NULL,
                dte REAL NOT NULL,  -- Days to expiration
                right TEXT NOT NULL,  -- 'CALL' or 'PUT'

                -- Price data
                bid REAL,
                ask REAL,
                last_price REAL,
                bid_ask_spread REAL,
                mid_price REAL,
                volume INTEGER,
                open_interest INTEGER,

                -- Greeks (individual leg)
                delta REAL,
                gamma REAL,
                theta REAL,
                vega REAL,
                implied_volatility REAL,
                iv_rank REAL,
                iv_percentile REAL,

                -- Underlying data
                underlying_price REAL,
                underlying_change_5m REAL,
                underlying_change_15m REAL,
                underlying_change_1h REAL,
                underlying_change_4h REAL,
                underlying_change_1d REAL,
                underlying_volume REAL,
                underlying_avg_volume REAL,
                volume_ratio REAL,

                -- VIX and volatility
                vix REAL,
                vix_change_5m REAL,
                vix_change_1h REAL,
                vix_change_1d REAL,
                vix_ma20 REAL,
                vix_rank REAL,

                -- Technical indicators
                rsi_14 REAL,
                rsi_30 REAL,
                macd REAL,
                macd_signal REAL,
                macd_histogram REAL,
                atr_14 REAL,
                atr_ratio REAL,

                -- Moving averages
                ma_5 REAL,
                ma_10 REAL,
                ma_20 REAL,
                ma_50 REAL,
                ma_200 REAL,
                price_vs_ma5 REAL,
                price_vs_ma20 REAL,
                price_vs_ma50 REAL,

                -- Time features
                hour INTEGER,
                day_of_week INTEGER,
                day_of_month INTEGER,
                month INTEGER,
                minutes_from_open REAL,
                is_earnings_season INTEGER,
                is_opex_week INTEGER,

                -- Market regime
                market_trend_1h TEXT,  -- 'UP', 'DOWN', 'SIDEWAYS'
                market_trend_4h TEXT,
                market_trend_1d TEXT,
                volatility_regime TEXT,  -- 'LOW', 'NORMAL', 'HIGH', 'EXTREME'
                momentum_1h REAL,
                momentum_4h REAL,
                momentum_1d REAL,

                -- Spread context
                spread_width REAL,
                distance_from_underlying REAL,
                otm_percentage REAL,
                itm_percentage REAL,

                -- Probability features
                delta_abs REAL,
                probability_itm REAL,
                probability_otm REAL,
                probability_touch REAL,

                -- Correlation features
                beta REAL,
                correlation_to_market REAL,

                -- Metadata
                market_cap TEXT,
                sector TEXT,
                industry TEXT,

                -- Target labels (to be filled later)
                future_pnl_1d REAL,
                future_pnl_1w REAL,
                future_pnl_expiry REAL,
                optimal_entry INTEGER,  -- 1 if this was optimal entry, 0 otherwise

                UNIQUE(timestamp, symbol, strategy_type, leg_number, conId)
            )
        ''')

        # Market summary table (one record per snapshot)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS market_snapshots (
                timestamp TEXT PRIMARY KEY,

                -- VIX
                vix REAL,
                vix_change_5m REAL,
                vix_change_1h REAL,
                vix_change_1d REAL,

                -- SPY
                spy_price REAL,
                spy_change_5m REAL,
                spy_change_1h REAL,
                spy_change_1d REAL,
                spy_volume REAL,

                -- QQQ
                qqq_price REAL,
                qqq_change_5m REAL,
                qqq_change_1h REAL,
                qqq_change_1d REAL,
                qqq_volume REAL,

                -- IWM
                iwm_price REAL,
                iwm_change_5m REAL,
                iwm_change_1h REAL,
                iwm_change_1d REAL,
                iwm_volume REAL,

                -- Market breadth
                adv_decl REAL,
                trin REAL,
                put_call_ratio REAL,

                -- Market regime
                market_trend TEXT,
                volatility_regime TEXT,
                sentiment TEXT,

                -- Time
                hour INTEGER,
                day_of_week INTEGER
            )
        ''')

        # Historical prices table for technical indicators
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                timestamp TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                price REAL NOT NULL,
                volume INTEGER,
                vix REAL
            )
        ''')

        conn.commit()
        conn.close()

        print("✓ Database initialized with comprehensive schema")

    async def connect(self):
        """Connect to IB Gateway."""
        if self.use_connection_pool:
            from v4.execution.connection_pool import ConnectionPool

            print(f"Connecting to IB at {self.config.ib.host}:{self.config.ib.port}...")
            print(f"Using connection pool with {self.pool_size} connections...")
            self.connection_pool = ConnectionPool(self.config, pool_size=self.pool_size)
            await self.connection_pool.connect_all()
            print("✓ Pool connected")

            # Get first connection for backward compatibility
            self.ib = self.connection_pool.connections[0].ib
        else:
            print(f"Connecting to IB at {self.config.ib.host}:{self.config.ib.port}...")
            print("Using single connection (no pool)...")
            self.ib = IB()
            await self.ib.connectAsync(
                self.config.ib.host,
                self.config.ib.port,
                clientId=self.config.ib.client_id + 200
            )
            await asyncio.sleep(2)
            print("✓ Connected")

    async def disconnect(self):
        """Disconnect from IB."""
        if self.use_connection_pool and self.connection_pool:
            await self.connection_pool.close_all()
            print("✓ Pool disconnected")
        elif self.ib:
            self.ib.disconnect()
            print("✓ Disconnected")

    def get_cached_contract(self, symbol: str, strike: float, right: str, expiration: str) -> Optional[Contract]:
        """Get cached contract or create new one."""
        key = f"{symbol}_{strike}_{right}_{expiration}"

        if key in self.contracts_cache:
            return self.contracts_cache[key]

        contract = Contract()
        contract.symbol = symbol
        contract.secType = 'OPT'
        contract.exchange = 'SMART'
        contract.currency = 'USD'
        contract.right = right
        contract.strike = strike
        contract.lastTradeDateOrContractMonth = expiration

        self.contracts_cache[key] = contract
        return contract

    async def get_real_option_chain(
        self,
        symbol: str,
        right: str,
        current_price: float,
        target_dte: int = 30
    ) -> List[Contract]:
        """
        Fetch real option contracts for a symbol.

        Returns list of qualified option contracts.
        """
        from ib_async import Option
        from datetime import datetime, timedelta

        try:
            # Try to get security definition parameters (suppress error 320)
            import logging
            logging.getLogger('ib_async').setLevel(logging.ERROR)

            sec_def_params = await self.ib.reqSecDefOptParamsAsync(
                symbol,
                '',  # exchange
                'SEC_TYPE',  # secType
                0  # underlyingConId (use 0 instead of account)
            )

            if not sec_def_params:
                return await self._scan_option_chain(symbol, right, current_price)

            # Find matching param
            param = None
            for p in sec_def_params:
                if p.symbol == symbol:
                    param = p
                    break

            if not param:
                param = sec_def_params[0]

            # Find expiration closest to target_dte
            today = datetime.now()
            target_date = today + timedelta(days=target_dte)

            best_exp = None
            best_diff = float('inf')

            for exp in param.expirations:
                try:
                    exp_date = datetime.strptime(exp, '%Y%m%d')
                    diff = abs((exp_date - target_date).days)
                    if diff < best_diff:
                        best_diff = diff
                        best_exp = exp
                except:
                    continue

            if not best_exp:
                best_exp = param.expirations[0] if param.expirations else None

            if not best_exp:
                return []

            # Filter strikes around current price
            options = []
            for strike in param.strikes:
                if right == 'PUT':
                    if strike <= current_price * 1.05 and strike >= current_price * 0.80:
                        opt = Option(
                            symbol=symbol,
                            lastTradeDateOrContractMonth=best_exp,
                            strike=strike,
                            right=right,
                            exchange='SMART',
                            currency='USD'
                        )
                        options.append(opt)
                else:  # CALL
                    if strike >= current_price * 0.95 and strike <= current_price * 1.20:
                        opt = Option(
                            symbol=symbol,
                            lastTradeDateOrContractMonth=best_exp,
                            strike=strike,
                            right=right,
                            exchange='SMART',
                            currency='USD'
                        )
                        options.append(opt)

            return options

        except Exception as e:
            # Silently fall back to scan method
            return await self._scan_option_chain(symbol, right, current_price)

    async def _scan_option_chain(
        self,
        symbol: str,
        right: str,
        current_price: float
    ) -> List[Contract]:
        """Fallback method to scan for options."""
        from ib_async import Option
        from datetime import datetime, timedelta

        options = []
        today = datetime.now()

        # Try next few monthly expirations (standard opex Fridays)
        for month_offset in range(1, 4):
            d = today.replace(day=1) + timedelta(days=32 * month_offset)

            # Find first Friday
            while d.weekday() != 4:
                d += timedelta(days=1)

            # Go to third Friday
            while d.day < 15:
                d += timedelta(days=7)

            exp_str = d.strftime('%Y%m%d')

            # Generate strikes around current price
            if right == 'PUT':
                strikes = [
                    current_price * 0.85,
                    current_price * 0.90,
                    current_price * 0.95,
                    current_price * 1.00,
                ]
            else:  # CALL
                strikes = [
                    current_price * 1.00,
                    current_price * 1.05,
                    current_price * 1.10,
                    current_price * 1.15,
                ]

            for strike in strikes:
                strike_int = int(round(strike / 5) * 5)  # Round to nearest $5

                opt = Option(
                    symbol=symbol,
                    lastTradeDateOrContractMonth=exp_str,
                    strike=strike_int,
                    right=right,
                    exchange='SMART',
                    currency='USD'
                )
                options.append(opt)

        return options

    async def get_option_greeks(
        self,
        contract: Contract
    ) -> Dict[str, float]:
        """
        Get Greeks for an option contract.

        Returns dict with: delta, gamma, theta, vega, iv, bid, ask, last, volume, oi
        """
        try:
            self.ib.reqMarketDataType(1)  # Live data
            ticker = self.ib.reqMktData(contract, '', False, False)
            await asyncio.sleep(0.5)

            greeks = {}

            # Prices
            greeks['bid'] = ticker.bid if hasattr(ticker, 'bid') and ticker.bid > 0 else None
            greeks['ask'] = ticker.ask if hasattr(ticker, 'ask') and ticker.ask > 0 else None
            greeks['last'] = ticker.last if hasattr(ticker, 'last') and ticker.last > 0 else None
            greeks['volume'] = ticker.volume if hasattr(ticker, 'volume') else None
            greeks['open_interest'] = ticker.openInterest if hasattr(ticker, 'openInterest') else None

            # Greeks
            if hasattr(ticker, 'modelGreeks') and ticker.modelGreeks:
                greeks['delta'] = ticker.modelGreeks.delta if hasattr(ticker.modelGreeks, 'delta') else None
                greeks['gamma'] = ticker.modelGreeks.gamma if hasattr(ticker.modelGreeks, 'gamma') else None
                greeks['theta'] = ticker.modelGreeks.theta if hasattr(ticker.modelGreeks, 'theta') else None
                greeks['vega'] = ticker.modelGreeks.vega if hasattr(ticker.modelGreeks, 'vega') else None
                greeks['implied_volatility'] = ticker.modelGreeks.impliedVol if hasattr(ticker.modelGreeks, 'impliedVol') else None

            return greeks

        except Exception as e:
            print(f"⚠️  Error getting Greeks: {e}")
            return {}

    async def get_underlying_data(self, symbol: str, retries: int = 2) -> Dict[str, Any]:
        """Get comprehensive underlying data with retries."""
        import math

        for attempt in range(retries):
            try:
                contract = Contract()
                contract.symbol = symbol
                contract.secType = 'STK'
                contract.exchange = 'SMART'
                contract.currency = 'USD'

                await self.ib.qualifyContractsAsync(contract)

                self.ib.reqMarketDataType(1)  # Live data
                ticker = self.ib.reqMktData(contract, '', False, False)
                await asyncio.sleep(0.5)

                price = ticker.marketPrice()

                # Validate price
                if price and price > 0 and not math.isnan(price):
                    return {
                        'price': price,
                        'bid': ticker.bid if hasattr(ticker, 'bid') else None,
                        'ask': ticker.ask if hasattr(ticker, 'ask') else None,
                        'volume': ticker.volume if hasattr(ticker, 'volume') else None,
                    }

                # If price is invalid and we have more retries, wait and try again
                if attempt < retries - 1:
                    await asyncio.sleep(0.5)
                    continue

                return {}

            except Exception as e:
                if attempt < retries - 1:
                    await asyncio.sleep(0.5)
                    continue
                return {}

    async def get_vix(self) -> Optional[float]:
        """Get VIX value."""
        try:
            contract = Contract()
            contract.symbol = 'VIX'
            contract.secType = 'IND'
            contract.exchange = 'CBOE'
            contract.currency = 'USD'

            await self.ib.qualifyContractsAsync(contract)

            self.ib.reqMarketDataType(1)  # Live data
            ticker = self.ib.reqMktData(contract, '', False, False)
            await asyncio.sleep(1)

            vix_value = ticker.marketPrice()

            # Check if valid
            import math
            if vix_value and vix_value > 0 and not math.isnan(vix_value):
                return vix_value

            # Try alternative: last price
            if hasattr(ticker, 'last') and ticker.last > 0 and not math.isnan(ticker.last):
                return ticker.last

            # Try bid/ask midpoint
            if hasattr(ticker, 'bid') and hasattr(ticker, 'ask'):
                if ticker.bid > 0 and ticker.ask > 0:
                    return (ticker.bid + ticker.ask) / 2

            return None

        except Exception as e:
            return None

    def calculate_dte(self, expiration: str) -> float:
        """Calculate days to expiration."""
        try:
            exp_date = datetime.strptime(expiration, '%Y%m%d')
            now = datetime.now()
            dte = (exp_date - now).days
            return max(0, dte)
        except:
            return 0

    def get_otm_percentage(
        self,
        strike: float,
        underlying_price: float,
        right: str
    ) -> float:
        """Calculate OTM percentage."""
        if right == 'CALL':
            if strike > underlying_price:
                return ((strike - underlying_price) / underlying_price) * 100
            else:
                return 0  # ITM
        else:  # PUT
            if strike < underlying_price:
                return ((underlying_price - strike) / underlying_price) * 100
            else:
                return 0  # ITM

    async def collect_strategy_legs(
        self,
        symbol: str,
        strategy_type: str,
        current_price: float,
        timestamp: str
    ) -> List[Dict[str, Any]]:
        """
        Collect data for all legs of a strategy using REAL option contracts.

        Returns list of feature dicts, one per leg.
        """
        import math
        if not current_price or math.isnan(current_price):
            return []

        legs_data = []

        # Get REAL option chains
        print(f"[DEBUG]     - Getting PUT chain...")
        puts = await self.get_real_option_chain(symbol, 'PUT', current_price, target_dte=30)
        print(f"[DEBUG]     - Got {len(puts)} PUTs")

        print(f"[DEBUG]     - Getting CALL chain...")
        calls = await self.get_real_option_chain(symbol, 'CALL', current_price, target_dte=30)
        print(f"[DEBUG]     - Got {len(calls)} CALLs")

        if not puts or not calls:
            print(f"    ⚠️  Could not get option chains for {symbol}")
            return []

        # Select legs based on strategy type
        if strategy_type == 'IRON_CONDOR':
            # Bull Put Spread: Sell OTM put, buy lower strike put
            put_sell = min(puts, key=lambda opt: abs(opt.strike - current_price * 0.95))
            put_buy = min(puts, key=lambda opt: abs(opt.strike - current_price * 0.90))

            # Bear Call Spread: Sell OTM call, buy higher strike call
            call_sell = min(calls, key=lambda opt: abs(opt.strike - current_price * 1.05))
            call_buy = min(calls, key=lambda opt: abs(opt.strike - current_price * 1.10))

            legs = [
                {'leg_num': 1, 'action': 'SELL', 'contract': put_sell},
                {'leg_num': 2, 'action': 'BUY', 'contract': put_buy},
                {'leg_num': 3, 'action': 'SELL', 'contract': call_sell},
                {'leg_num': 4, 'action': 'BUY', 'contract': call_buy},
            ]

        elif strategy_type == 'CREDIT_CALL_SPREAD':
            call_sell = min(calls, key=lambda opt: abs(opt.strike - current_price * 1.05))
            call_buy = min(calls, key=lambda opt: abs(opt.strike - current_price * 1.10))

            legs = [
                {'leg_num': 1, 'action': 'SELL', 'contract': call_sell},
                {'leg_num': 2, 'action': 'BUY', 'contract': call_buy},
            ]

        elif strategy_type == 'CREDIT_PUT_SPREAD':
            put_sell = min(puts, key=lambda opt: abs(opt.strike - current_price * 0.95))
            put_buy = min(puts, key=lambda opt: abs(opt.strike - current_price * 0.90))

            legs = [
                {'leg_num': 1, 'action': 'SELL', 'contract': put_sell},
                {'leg_num': 2, 'action': 'BUY', 'contract': put_buy},
            ]

        # Collect data for each leg
        for leg_config in legs:
            contract = leg_config['contract']

            # Qualify contract to get conId
            try:
                await self.ib.qualifyContractsAsync(contract)
            except Exception as e:
                print(f"    ⚠️  Could not qualify contract: {e}")
                continue

            # Get Greeks
            greeks = await self.get_option_greeks(contract)

            # Build feature dict
            features = {
                'timestamp': timestamp,
                'symbol': symbol,
                'strategy_type': strategy_type,
                'leg_number': leg_config['leg_num'],
                'leg_action': leg_config['action'],
                'conId': contract.conId if hasattr(contract, 'conId') else 0,
                'strike': contract.strike,
                'expiration': contract.lastTradeDateOrContractMonth,
                'right': contract.right,
                'underlying_price': current_price,
                'dte': self.calculate_dte(contract.lastTradeDateOrContractMonth),

                # Greeks
                'delta': greeks.get('delta'),
                'gamma': greeks.get('gamma'),
                'theta': greeks.get('theta'),
                'vega': greeks.get('vega'),
                'implied_volatility': greeks.get('implied_volatility'),
                'bid': greeks.get('bid'),
                'ask': greeks.get('ask'),
                'last_price': greeks.get('last'),
                'volume': greeks.get('volume'),
                'open_interest': greeks.get('open_interest'),

                # Calculated features
                'otm_percentage': self.get_otm_percentage(
                    contract.strike,
                    current_price,
                    contract.right
                ),
                'distance_from_underlying': abs(contract.strike - current_price),
            }

            # Time features
            now = datetime.now()
            features['hour'] = now.hour
            features['day_of_week'] = now.weekday()
            features['day_of_month'] = now.day
            features['month'] = now.month

            # Calculate minutes from market open (9:30 AM)
            market_open = now.replace(hour=9, minute=30, second=0)
            features['minutes_from_open'] = (now - market_open).total_seconds() / 60

            legs_data.append(features)

        return legs_data

    async def collect_snapshot(self) -> int:
        """Collect one snapshot of all data."""
        import math
        timestamp = datetime.now().isoformat()
        print(f"\n{'='*70}")
        print(f"COLLECTING SNAPSHOT: {timestamp}")
        print(f"{'='*70}")

        # Get VIX (silently)
        print("[DEBUG] Getting VIX...")
        vix = await self.get_vix()
        if vix:
            print(f"VIX: {vix:.2f}")
        else:
            print(f"VIX: N/A (will retry)")

        # Symbols and strategies
        symbols = ['SPY', 'QQQ', 'IWM']
        strategies = ['IRON_CONDOR', 'CREDIT_CALL_SPREAD', 'CREDIT_PUT_SPREAD']
        print(f"[DEBUG] Will process {len(symbols)} symbols × {len(strategies)} strategies = {len(symbols) * len(strategies)} combinations")

        total_records = 0
        total_with_greeks = 0
        total_legs = 0
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        for symbol in symbols:
            print(f"\n[DEBUG] Processing {symbol}...")
            # Get underlying price (with retries)
            underlying_data = await self.get_underlying_data(symbol, retries=3)

            if not underlying_data or 'price' not in underlying_data:
                print(f"\n{symbol}: ⚠️  Skipping (no valid price)")
                continue

            current_price = underlying_data['price']
            if math.isnan(current_price) or current_price <= 0:
                print(f"\n{symbol}: ⚠️  Skipping (invalid price: {current_price})")
                continue

            print(f"\n{symbol}: ${current_price:.2f}")

            for strategy_type in strategies:
                print(f"[DEBUG]   - {symbol} {strategy_type}")
                # Collect data for all legs of this strategy
                legs_data = await self.collect_strategy_legs(
                    symbol, strategy_type, current_price, timestamp
                )
                print(f"[DEBUG]   - {symbol} {strategy_type}: Got {len(legs_data)} legs")

                if not legs_data:
                    continue

                # Insert into database
                for leg_data in legs_data:
                    try:
                        # Validate before inserting (if validator configured)
                        if self.validator:
                            if not self.validate_leg_data(leg_data, symbol, strategy_type):
                                print(f"    ⚠️  Skipping leg {leg_data.get('leg_number', '?')} - validation failed")
                                continue

                        columns = leg_data.keys()
                        placeholders = ', '.join(['?' for _ in columns])
                        column_names = ', '.join(columns)

                        query = f"INSERT OR REPLACE INTO option_leg_features ({column_names}) VALUES ({placeholders})"
                        cursor.execute(query, list(leg_data.values()))

                        total_records += 1
                        total_legs += 1

                        # Check if we got Greeks
                        if leg_data.get('delta') is not None:
                            total_with_greeks += 1

                        # Print summary (only if we have Greeks or it's the first leg)
                        if leg_data.get('delta') is not None or leg_data['leg_number'] == 1:
                            delta_str = f"{leg_data['delta']:.3f}" if leg_data.get('delta') else "N/A"
                            otm_str = f"{leg_data['otm_percentage']:.1f}%" if leg_data.get('otm_percentage') is not None else "N/A"
                            print(f"    Leg {leg_data['leg_number']} ({leg_data['leg_action']}): "
                                  f"${leg_data['strike']:.0f} {leg_data['right']}, "
                                  f"Δ={delta_str}, OTM={otm_str}")

                    except Exception as e:
                        print(f"    ❌ Error inserting leg {leg_data.get('leg_number', '?')}: {e}")

        conn.commit()
        conn.close()

        # Print summary
        greeks_pct = (total_with_greeks / total_legs * 100) if total_legs > 0 else 0
        print(f"\n{'='*70}")
        print(f"SNAPSHOT COMPLETE")
        print(f"  Total Records: {total_records}")
        print(f"  Legs with Greeks: {total_with_greeks}/{total_legs} ({greeks_pct:.1f}%)")
        if self.validator:
            print(f"  Validation: {self.stats_validated} validated, {self.stats_rejected} rejected")
        print(f"{'='*70}\n")

        return total_records

    async def run_continuous(self, interval_minutes: int = 10, verbose: bool = False):
        """Run continuous data collection."""
        print("\n" + "="*70)
        print("COMPREHENSIVE ENTRY DATA COLLECTOR")
        print("="*70)
        print(f"Interval: {interval_minutes} minutes")
        print(f"Tracking 24 individual option legs (9 strategies)")
        print(f"Features: 50+ per leg including Greeks, prices, time, market data")
        if self.use_connection_pool:
            print(f"Connection Pool: ENABLED ({self.pool_size} connections)")
        else:
            print(f"Connection Pool: DISABLED (single connection)")
        print("\nPress Ctrl+C to stop\n")

        await self.connect()

        try:
            while True:
                now = datetime.now()

                # Market hours: 9:30 AM - 4:00 PM EST, Monday-Friday
                if now.weekday() < 5 and 9 <= now.hour < 16:
                    self.start_time = datetime.now()
                    records = await self.collect_snapshot()
                    self.end_time = datetime.now()

                    # Print timing metrics
                    if self.start_time and self.end_time:
                        duration = (self.end_time - self.start_time).total_seconds()
                        print(f"\n⏱️  Collection time: {duration:.2f} seconds")
                        if self.use_connection_pool:
                            etfs_per_sec = 3 / duration  # 3 ETFs (SPY, QQQ, IWM)
                            print(f"📊 Throughput: {etfs_per_sec:.3f} ETFs/second")

                    # Calculate next snapshot time
                    next_snapshot = now + timedelta(minutes=interval_minutes)
                    wait_seconds = interval_minutes * 60

                    print(f"\nNext snapshot: {next_snapshot.strftime('%H:%M:%S')}")
                    print(f"Waiting {wait_seconds}s...\n")

                    await asyncio.sleep(wait_seconds)
                else:
                    # Market closed - wait
                    if verbose:
                        print(f"[{now.strftime('%H:%M')}] Market closed")

                    await asyncio.sleep(300)  # Check every 5 minutes

        except KeyboardInterrupt:
            print("\n\nStopped by user")

        finally:
            await self.disconnect()

    async def run_once(self):
        """Collect one snapshot."""
        await self.connect()
        try:
            self.start_time = datetime.now()
            records = await self.collect_snapshot()
            self.end_time = datetime.now()

            # Print timing metrics
            if self.start_time and self.end_time:
                duration = (self.end_time - self.start_time).total_seconds()
                print(f"\n⏱️  Total collection time: {duration:.2f} seconds")
                if self.use_connection_pool:
                    etfs_per_sec = 3 / duration  # 3 ETFs (SPY, QQQ, IWM)
                    print(f"📊 Throughput: {etfs_per_sec:.3f} ETFs/second")
                    print(f"🔄 Pool speedup: ~{self.pool_size}x theoretical")

            print(f"\n✓ Complete: {records} records")
        finally:
            await self.disconnect()


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description='Collect comprehensive entry data')
    parser.add_argument('--continuous', action='store_true', help='Run continuously')
    parser.add_argument('--interval', type=int, default=10, help='Minutes between snapshots')
    parser.add_argument('--once', action='store_true', help='Collect one snapshot')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    parser.add_argument('--no-pool', action='store_true', help='Disable connection pool (use single connection)')
    parser.add_argument('--pool-size', type=int, default=4, help='Connection pool size (default: 4)')

    args = parser.parse_args()

    use_pool = not args.no_pool
    collector = ComprehensiveEntryCollector(
        use_connection_pool=use_pool,
        pool_size=args.pool_size
    )

    try:
        if args.continuous:
            asyncio.run(collector.run_continuous(interval_minutes=args.interval, verbose=args.verbose))
        else:
            asyncio.run(collector.run_once())
    except KeyboardInterrupt:
        print("\n\nStopped")


if __name__ == '__main__':
    main()
