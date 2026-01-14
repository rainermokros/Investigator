import sqlite3
import datetime
import pytz
from ib_async import IB, Contract, Stock, Option, util
from dateutil.parser import parse
from typing import List, Dict, Optional, Tuple

class TWSDataFetcher:
    def __init__(self, db_path: str, tws_port: int = 4002):
        self.db_path = db_path
        self.tws_port = tws_port
        self.us_east_tz = pytz.timezone('US/Eastern')
        self.ib = IB()

    def _connect_tws(self):
        if not self.ib.isConnected():
            self.ib.connect('127.0.0.1', self.tws_port, clientId=1)
            print(f"Connected to TWS on port {self.tws_port}")

    def _disconnect_tws(self):
        if self.ib.isConnected():
            self.ib.disconnect()
            print("Disconnected from TWS")

    def _get_db_connection(self):
        return sqlite3.connect(self.db_path)

    def get_vix_suffix(self):

        """
        Generate VIX futures ticker suffix from month and year.
        
        Args:
            month: int (1-12) or string ('01'-'12')
            year: int (2025, 2026, etc.) or string ('2025', '2026', etc.)
        
        Returns:
            str: Two-character suffix (e.g., 'Z5' for Dec 2025, 'F6' for Jan 2026)
        
        Examples:
            >>> get_vix_suffix(12, 2025)
            'Z5'
            >>> get_vix_suffix(1, 2026)
            'F6'
            >>> 'VX' + get_vix_suffix(12, 2025)
            'VXZ5'
        """

        month_codes = {
            1: 'F', 2: 'G', 3: 'H', 4: 'J', 5: 'K', 6: 'M',
            7: 'N', 8: 'Q', 9: 'U', 10: 'V', 11: 'X', 12: 'Z'
        }
        now = datetime.datetime.now()
        month = now.month % 12 + 1  # Next month (wraps 12 to 1)
        year = now.year if now.month < 12 else now.year + 1  # Increment year if December
        
        month_code = month_codes[month]
        year_digit = str(year)[-1]
        
        return f'VX{month_code}{year_digit}'


    def get_contracts_to_fetch(self):
        contracts_to_fetch = []
        current_time_us_east = datetime.datetime.now(self.us_east_tz)

        # Calculate next month for futures contracts
        next_month = current_time_us_east.month + 1
        next_year = current_time_us_east.year
        if next_month > 12:
            next_month = 1
            next_year += 1
        contract_month = f"{next_year}{next_month:02d}"

        with self._get_db_connection() as conn:
            cursor = conn.cursor()

            # Fetch all trading configurations
            cursor.execute("SELECT symbol, what_to_show, interval, sec_type, exchange, currency, runtime FROM trading")
            trading_configs = cursor.fetchall()

            for config in trading_configs:
                symbol, what_to_show, interval, sec_type, exchange, currency, runtime_str = config

                # Create Contract object
                if sec_type == 'FUT':
                    contract = Contract(
                        symbol=symbol,
                        secType=sec_type,
                        currency=currency,
                        exchange=exchange,
                        lastTradeDateOrContractMonth=contract_month
                    )
                    if symbol == 'VIX':
                        contract = Contract(
                            symbol=symbol,
                            secType=sec_type,
                            currency=currency,
                            exchange=exchange,
                            localSymbol=self.get_vix_suffix()
                        )

                elif sec_type == 'IND':
                    contract = Contract(
                        symbol=symbol,
                        secType=sec_type,
                        currency=currency,
                        exchange=exchange 
                    )
                else:
                    contract = Contract(
                        symbol=symbol,
                        secType=sec_type,
                        primaryExchange=exchange,
                        currency=currency
                    )

                # Parse runtime string (e.g., "12:00, 12:30")
                runtime_times = []
                for t in runtime_str.split(','):
                    try:
                        runtime_times.append(datetime.datetime.strptime(t.strip(), '%H:%M').time())
                    except ValueError:
                        print(f"Warning: Could not parse runtime '{t.strip()}' for {symbol}. Skipping.")
                        continue

                if not runtime_times:
                    print(f"Warning: No valid runtime times found for {symbol}. Skipping contract.")
                    continue

                # Get last update time for this symbol and what_to_show
                cursor.execute(
                    "SELECT last_update FROM last_updates WHERE symbol = ? AND what_to_show = ?",
                    (symbol, what_to_show)
                )
                last_update_row = cursor.fetchone()
                last_update_dt_utc = None
                if last_update_row and last_update_row[0]:
                    try:
                        last_update_dt_naive = parse(last_update_row[0])
                        if last_update_dt_naive.tzinfo is None:
                            last_update_dt_utc = pytz.utc.localize(last_update_dt_naive)
                        else:
                            last_update_dt_utc = last_update_dt_naive.astimezone(pytz.utc)
                    except ValueError:
                        print(f"Warning: Could not parse last_update '{last_update_row[0]}' for {symbol}-{what_to_show}. Treating as no last update.")
                        last_update_dt_utc = None

                should_fetch = False
                duration_days = 0

                if last_update_dt_utc:
                    # Convert last_update_dt_utc to US/Eastern for comparison
                    last_update_dt_us_east = last_update_dt_utc.astimezone(self.us_east_tz)
                    time_since_last_update = current_time_us_east - last_update_dt_us_east
                    duration_days = max(1, (time_since_last_update.days + 1)) # Ensure at least 1 day
                else:
                    # If no last_update, fetch for a reasonable default, e.g., 30 days
                    duration_days = 30

                if duration_days > 2:
                    should_fetch = True
                else:
                    for rt_time in runtime_times:
                        # Combine current date with runtime_time in US/Eastern
                        runtime_dt_us_east = self.us_east_tz.localize(
                            datetime.datetime.combine(current_time_us_east.date(), rt_time)
                        )

                        # Check if current time is shortly after runtime_dt_us_east
                        # Example: update time 12:00, current time < 12:45
                        time_diff = current_time_us_east - runtime_dt_us_east

                        if datetime.timedelta(minutes=0) <= time_diff < datetime.timedelta(minutes=45):
                            should_fetch = True
                            break # Found a valid runtime window
                
                if should_fetch:
                    duration_str = f"{duration_days} D"

                    contracts_to_fetch.append({
                        'contract': contract,
                        'endDateTime': '', # User specified empty, implies current time
                        'durationStr': duration_str,
                        'barSizeSetting': interval,
                        'whatToShow': what_to_show,
                        'useRTH': False,
                        'timeout': 600, # Increased timeout
                        'formatDate': 1
                    })
        return contracts_to_fetch

    def fetch_historical_data(self, contracts_params: list):
        qualified_contracts_params = []
        for params in contracts_params:
            contract = params['contract']
            try:
                print(f"Qualifying contract: {contract}")
                qualified_contracts = self.ib.qualifyContracts(contract)
                if qualified_contracts and qualified_contracts[0] is not None:
                    params['contract'] = qualified_contracts[0]
                    qualified_contracts_params.append(params)
                else:
                    print(f"Warning: Could not qualify contract {contract}")
            except Exception as e:
                print(f"Error qualifying contract {contract}: {e}")
                continue

        if not qualified_contracts_params:
            print("No contracts could be qualified.")
            return

        for params in qualified_contracts_params:
            contract = params['contract']
            if contract is None:
                print(f"Warning: Skipping None contract")
                continue
            print(f"Requesting historical data for {contract.symbol} - {params['whatToShow']} with duration {params['durationStr']}")
            try:
                bars = self.ib.reqHistoricalData(
                    contract,
                    endDateTime=params['endDateTime'],
                    durationStr=params['durationStr'],
                    barSizeSetting=params['barSizeSetting'],
                    whatToShow=params['whatToShow'],
                    useRTH=params['useRTH'],
                    timeout=params['timeout'],
                    formatDate=params['formatDate']
                )
                if bars:
                    print(f"Received {len(bars)} bars for {contract.symbol} - {params['whatToShow']}")
                    # Insert data into market_data table
                    try:
                        with self._get_db_connection() as conn:
                            cursor = conn.cursor()
                            symbol = contract.symbol
                            what_to_show = params['whatToShow']

                            # Get sec_type from trading table
                            cursor.execute(
                                "SELECT sec_type FROM trading WHERE symbol = ? AND what_to_show = ? LIMIT 1",
                                (symbol, what_to_show)
                            )
                            result = cursor.fetchone()
                            sec_type = result[0] if result else 'STK'

                            data_to_insert = [
                                (symbol, what_to_show, bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume, bar.average, bar.barCount, sec_type)
                                for bar in bars
                            ]

                            cursor.executemany(
                                "INSERT OR REPLACE INTO market_data (symbol, what_to_show, date, open, high, low, close, volume, average, barCount, sec_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                data_to_insert
                            )
                            conn.commit()
                            print(f"Inserted {len(data_to_insert)} bars into market_data for {symbol} - {what_to_show} ({sec_type})")

                    except Exception as e:
                        print(f"Error inserting data for {contract.symbol}: {e}")
                else:
                    print(f"No bars received for {contract.symbol} - {params['whatToShow']}")
            except Exception as e:
                print(f"Error fetching data for {contract}: {e}")

    def run(self):
        util.logToConsole()
        util.startLoop() # Start event loop in background
        self._connect_tws()
        try:
            contracts_params = self.get_contracts_to_fetch()
            if contracts_params:
                self.fetch_historical_data(contracts_params)
            else:
                print("No contracts to fetch historical data for at this time.")
        except Exception as e:
            print(f"An error occurred: {e}")
        finally:
            self._disconnect_tws()

    # ========================================================================
    # NEW: Wheel Strategy Support Methods
    # ========================================================================

    def fetch_options_chain(self, symbol: str, expiry: str, min_iv: float = 0.0) -> List[Dict]:
        """
        Fetch complete options chain for a symbol and expiry.

        Args:
            symbol: Stock symbol (e.g., 'SPY')
            expiry: Expiration date (e.g., '20250131' or '202501')
            min_iv: Minimum implied volatility filter

        Returns:
            List of dictionaries with option data:
            [
                {
                    'strike': 400.0,
                    'right': 'P' (put) or 'C' (call),
                    'bid': 2.50,
                    'ask': 2.55,
                    'last': 2.52,
                    'volume': 1000,
                    'open_interest': 5000,
                    'iv': 0.25,
                    'delta': -0.35,
                    'gamma': 0.01,
                    'theta': -0.05,
                    'vega': 0.15
                },
                ...
            ]
        """
        self._connect_tws()

        try:
            # Create stock contract to get chain info
            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.ib.qualifyContracts(stock)

            if not qualified_stocks:
                print(f"Warning: Could not qualify stock contract for {symbol}")
                return []

            stock_contract = qualified_stocks[0]

            # Get option chain for the expiry
            # Format expiry properly (YYYYMM or YYYYMMDD)
            if len(expiry) == 6:  # YYYYMM format
                expiry = expiry + '01'  # Add day

            # Request option chain
            chains = self.ib.reqSecDefOptParams(
                stock_contract.symbol,
                '',
                stock_contract.secType,
                stock_contract.conId
            )

            if not chains:
                print(f"Warning: No option chains found for {symbol}")
                return []

            # Find the chain with matching expiry
            relevant_chain = None
            for chain in chains:
                if chain.expirations:
                    # Check if our expiry is in this chain's expirations
                    if expiry in [exp.replace('-', '') for exp in chain.expirations]:
                        relevant_chain = chain
                        break

            if not relevant_chain:
                print(f"Warning: Expiry {expiry} not found for {symbol}")
                return []

            # Fetch all option contracts for this expiry
            option_contracts = []
            for strike in relevant_chain.strikes:
                for right in ['P', 'C']:  # Put and Call
                    option = Option(
                        symbol=symbol,
                        lastTradeDateOrContractMonth=expiry,
                        strike=strike,
                        right=right,
                        exchange='SMART'
                    )
                    option_contracts.append(option)

            # Qualify contracts and get market data
            qualified_options = []
            for opt in option_contracts:
                try:
                    qualified = self.ib.qualifyContracts(opt)
                    if qualified:
                        qualified_options.append(qualified[0])
                except Exception as e:
                    continue  # Skip contracts that can't be qualified

            if not qualified_options:
                print(f"Warning: Could not qualify any option contracts for {symbol} {expiry}")
                return []

            # Request market data for all qualified options
            tickers = self.ib.reqTickers(*qualified_options)

            # Extract option data
            options_data = []
            for ticker in tickers:
                if ticker.modelGreeks and ticker.marketPrice() > 0:
                    iv = ticker.modelGreeks.impliedVol if ticker.modelGreeks.impliedVol else 0

                    # Filter by IV if specified
                    if min_iv > 0 and iv < min_iv:
                        continue

                    options_data.append({
                        'strike': ticker.contract.strike,
                        'right': ticker.contract.right,
                        'bid': ticker.bid,
                        'ask': ticker.ask,
                        'last': ticker.last,
                        'volume': ticker.volume,
                        'open_interest': ticker.openInterest,
                        'iv': iv,
                        'delta': ticker.modelGreeks.delta,
                        'gamma': ticker.modelGreeks.gamma,
                        'theta': ticker.modelGreeks.theta,
                        'vega': ticker.modelGreeks.vega
                    })

            return options_data

        except Exception as e:
            print(f"Error fetching options chain for {symbol} {expiry}: {e}")
            return []
        finally:
            # Don't disconnect - caller may want to make more requests
            pass

    def fetch_fundamentals(self, symbol: str) -> Optional[Dict]:
        """
        Fetch fundamental data for a symbol via IB API.

        Args:
            symbol: Stock symbol (e.g., 'AAPL')

        Returns:
            Dictionary with fundamental data:
            {
                'roe': 0.25,  # Return on Equity
                'profit_margin': 0.30,  # Profit margin
                'debt_to_equity': 0.5,  # Debt-to-equity ratio
                'earnings_growth': 0.15,  # Earnings growth (YoY)
                'revenue_growth': 0.10,  # Revenue growth (YoY)
                'beta': 1.2,  # Beta
                'market_cap': 2500000000000,  # Market cap in USD
                'price_to_book': 30.0,  # Price-to-book ratio
                'pe_ratio': 25.0  # P/E ratio
            }
            Or None if data not available
        """
        self._connect_tws()

        try:
            # Create stock contract
            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.ib.qualifyContracts(stock)

            if not qualified_stocks:
                print(f"Warning: Could not qualify stock contract for {symbol}")
                return None

            stock_contract = qualified_stocks[0]

            # Request fundamental data
            # ReportType can be: 'ReportsFinSummary', 'ReportsOwnership', etc.
            fundamental_data = self.ib.reqFundamentalData(stock_contract, 'ReportsFinSummary')

            if not fundamental_data:
                print(f"Warning: No fundamental data available for {symbol}")
                return None

            # Parse the XML data (IB returns XML format)
            # This is a simplified parser - you may need to adjust based on actual format
            import xml.etree.ElementTree as ET

            root = ET.fromstring(fundamental_data)

            # Extract common fields
            data = {}

            # These field names are examples - adjust based on IB's actual XML structure
            fields_to_extract = {
                'ROE': 'roe',
                'ProfitMargin': 'profit_margin',
                'DebtToEquity': 'debt_to_equity',
                'EarningsGrowth': 'earnings_growth',
                'RevenueGrowth': 'revenue_growth',
                'Beta': 'beta',
                'MarketCapitalization': 'market_cap',
                'PriceToBook': 'price_to_book',
                'PE_RATIO': 'pe_ratio'
            }

            for xml_field, dict_key in fields_to_extract.items():
                # Try to find the field in the XML
                for child in root.iter():
                    if xml_field in child.attrib.values():
                        value = child.text
                        if value:
                            try:
                                data[dict_key] = float(value)
                            except ValueError:
                                data[dict_key] = value
                        break

            # If parsing failed, return empty dict
            if not data:
                print(f"Warning: Could not parse fundamental data for {symbol}")
                return None

            return data

        except Exception as e:
            print(f"Error fetching fundamentals for {symbol}: {e}")
            return None
        finally:
            pass  # Don't disconnect

    def fetch_vix_data(self, lookback_days: int = 252) -> Optional[List[Tuple]]:
        """
        Fetch VIX index historical data for VIX Rank calculation.

        Args:
            lookback_days: Number of days of history to fetch

        Returns:
            List of (date, close) tuples, or None if error
        """
        self._connect_tws()

        try:
            # Create VIX index contract
            vix_contract = Contract(
                symbol='VIX',
                secType='IND',
                exchange='CBOE',
                currency='USD'
            )

            qualified = self.ib.qualifyContracts(vix_contract)

            if not qualified:
                print("Warning: Could not qualify VIX contract")
                return None

            vix_contract = qualified[0]

            # Request historical data
            bars = self.ib.reqHistoricalData(
                vix_contract,
                endDateTime='',
                durationStr=f'{lookback_days} D',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
                formatDate=1
            )

            if not bars:
                print("Warning: No VIX historical data received")
                return None

            # Convert to list of (date, close) tuples
            vix_data = [(bar.date, bar.close) for bar in bars]

            return vix_data

        except Exception as e:
            print(f"Error fetching VIX data: {e}")
            return None
        finally:
            pass  # Don't disconnect

    def calculate_realized_volatility(self, symbol: str, lookback_days: int = 30) -> Optional[float]:
        """
        Calculate realized (historical) volatility for a symbol.

        Args:
            symbol: Stock symbol
            lookback_days: Number of days to use for calculation

        Returns:
            Realized volatility as a decimal (e.g., 0.25 for 25%), or None if error
        """
        self._connect_tws()

        try:
            # Create stock contract
            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.ib.qualifyContracts(stock)

            if not qualified_stocks:
                return None

            stock_contract = qualified_stocks[0]

            # Request historical data
            bars = self.ib.reqHistoricalData(
                stock_contract,
                endDateTime='',
                durationStr=f'{lookback_days} D',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
                formatDate=1
            )

            if not bars or len(bars) < 2:
                return None

            # Calculate daily returns
            import numpy as np

            closes = [bar.close for bar in bars]
            returns = []

            for i in range(1, len(closes)):
                daily_return = (closes[i] - closes[i-1]) / closes[i-1]
                returns.append(daily_return)

            # Calculate annualized volatility
            # RV = std(returns) * sqrt(252)
            rv = np.std(returns) * np.sqrt(252)

            return rv

        except Exception as e:
            print(f"Error calculating realized volatility for {symbol}: {e}")
            return None
        finally:
            pass  # Don't disconnect

    def get_implied_volatility(self, symbol: str, dte: int) -> Optional[float]:
        """
        Get current implied volatility for a symbol's options.

        Args:
            symbol: Stock symbol
            dte: Days to expiration

        Returns:
            Implied volatility as a decimal (e.g., 0.25 for 25%), or None if error
        """
        self._connect_tws()

        try:
            # Create stock contract
            stock = Stock(symbol, 'SMART', 'USD')
            qualified_stocks = self.ib.qualifyContracts(stock)

            if not qualified_stocks:
                return None

            stock_contract = qualified_stocks[0]

            # Get option chain to find nearest expiry
            chains = self.ib.reqSecDefOptParams(
                stock_contract.symbol,
                '',
                stock_contract.secType,
                stock_contract.conId
            )

            if not chains or not chains[0].expirations:
                return None

            # Find expiry closest to target DTE
            from datetime import datetime, timedelta

            target_date = datetime.now() + timedelta(days=dte)
            target_expiry_str = target_date.strftime('%Y%m%d')

            # Find closest expiry
            closest_expiry = None
            min_diff = float('inf')

            for exp in chains[0].expirations:
                exp_date = datetime.strptime(exp.replace('-', ''), '%Y%m%d')
                diff = abs((exp_date - target_date).days)

                if diff < min_diff:
                    min_diff = diff
                    closest_expiry = exp.replace('-', '')

            if not closest_expiry:
                return None

            # Fetch ATM option IV
            # Get current stock price
            ticker = self.ib.reqTickers(stock_contract)[0]
            current_price = ticker.marketPrice()

            if not current_price:
                return None

            # Find nearest strike
            strikes = chains[0].strikes
            atm_strike = min(strikes, key=lambda x: abs(x - current_price))

            # Create put option contract
            option = Option(
                symbol=symbol,
                lastTradeDateOrContractMonth=closest_expiry,
                strike=atm_strike,
                right='P',
                exchange='SMART'
            )

            qualified_options = self.ib.qualifyContracts(option)

            if not qualified_options:
                return None

            # Get option ticker with greeks
            ticker = self.ib.reqTickers(qualified_options[0])[0]

            if ticker.modelGreeks and ticker.modelGreeks.impliedVol:
                return ticker.modelGreeks.impliedVol

            return None

        except Exception as e:
            print(f"Error getting implied volatility for {symbol}: {e}")
            return None
        finally:
            pass  # Don't disconnect


if __name__ == '__main__':
    db_path = "/home/bigballs/project/bot/db/sentiment_data.db"
    tws_port = 4002

    fetcher = TWSDataFetcher(db_path, tws_port)
    fetcher.run()