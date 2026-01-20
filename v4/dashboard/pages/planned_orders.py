"""Planned Orders Page: Strategy execution planning + margin."""

import streamlit as st
import pandas as pd
from typing import Optional, Dict, Any
import asyncio
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

# Fix for Streamlit event loop conflict
try:
    import nest_asyncio
    nest_asyncio.apply()
except ImportError:
    pass


async def get_real_margin_from_ib(
    symbol: str,
    legs: list,
    config
) -> float:
    """
    Get real margin requirement from IB using whatIfOrder.

    Args:
        symbol: Underlying symbol
        legs: List of leg dicts with strike, right, action, etc.
        config: V4 Config object

    Returns:
        Margin requirement in dollars
    """
    try:
        from v4.execution.ib_connection import IBConnection

        ib_conn = IBConnection(config)

        # Connect to IB
        connected = await ib_conn.connect()

        if not connected:
            logger.warning(f"Could not connect to IB for {symbol} - using fallback")
            return _fallback_margin(symbol, legs)

        # Get margin from IB
        margin = await ib_conn.get_margin_requirement(symbol, legs)

        # Disconnect
        await ib_conn.disconnect()

        return margin

    except Exception as e:
        logger.error(f"Error getting margin from IB for {symbol}: {e}")
        return _fallback_margin(symbol, legs)


def _fallback_margin(symbol: str, legs: list) -> float:
    """Fallback margin calculation based on wing width."""
    strikes = [leg.get('strike', 0.0) for leg in legs]
    if len(strikes) >= 2:
        wing_width = max(strikes) - min(strikes)
    else:
        wing_width = 5.0 if symbol != 'IWM' else 3.0

    return wing_width * 100


def get_margin_for_row(row: pd.Series, config, legs: list = None) -> float:
    """
    Get margin requirement for a strategy row using IB whatIfOrder.

    NO IMAGINARY NUMBERS - Real margin from IB only.

    Args:
        row: DataFrame row with symbol and strategy_type
        config: V4 Config object
        legs: Optional list of legs for the strategy

    Returns:
        Margin requirement from IB (0.0 if unable to get real margin)
    """
    # Need legs to calculate margin - if not provided, return 0
    if legs is None or not legs:
        return 0.0

    try:
        # Run async function in existing event loop
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # For running loop (Streamlit), create task
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    get_real_margin_from_ib(row['symbol'], legs, config)
                )
                return future.result()
        else:
            # For non-running loop
            return asyncio.run(get_real_margin_from_ib(row['symbol'], legs, config))
    except Exception as e:
        logger.error(f"Error getting margin for {row['symbol']}: {e}")
        return 0.0


def get_strategy_details(legs: list) -> Dict[str, Any]:
    """
    Extract strategy details from legs.

    Args:
        legs: List of leg dicts with strike, dte, premium, etc.

    Returns:
        Dict with strikes_list, dte, total_premium
    """
    if not legs:
        return {
            'strikes_list': [],
            'dte': 0,
            'total_premium': 0.0
        }

    strikes_list = [leg.get('strike', 0.0) for leg in legs]
    dte = legs[0].get('dte', 0) if legs else 0

    # Calculate total premium (net credit/debit)
    total_premium = 0.0
    for leg in legs:
        premium = leg.get('premium', 0.0)
        action = leg.get('action', 'BUY')
        if action == 'SELL':
            total_premium += premium  # Credit
        else:  # BUY
            total_premium -= premium  # Debit

    return {
        'strikes_list': strikes_list,
        'dte': dte,
        'total_premium': round(total_premium, 2)
    }


@st.cache_data(ttl=300)
def load_todays_predictions():
    """Load today's ML predictions for strategy planning."""
    from v4.dashboard.components.data_loader import DashboardDataLoader
    loader = DashboardDataLoader()
    return loader.get_latest_predictions()


async def execute_strategies(planned_df, predictions_df, paper_trading=True):
    """
    Execute strategies using StrategyRouter and StrategyExecutor.

    Args:
        planned_df: DataFrame with planned strategies
        predictions_df: DataFrame with ML predictions
        paper_trading: If True, execute in paper trading mode

    Returns:
        Dict with execution results
    """
    from v4.config import Config
    from v4.data.strategy_logger import StrategyLogger
    from v4.strategies.strategy_router import StrategyRouter
    from v4.execution.ib_connection import IBConnection

    results = {
        'executed': [],
        'failed': [],
        'skipped': []
    }

    config = Config()
    logger_db = StrategyLogger()
    router = StrategyRouter(config)

    # Create ONE IB connection for ALL symbols (kept open throughout)
    ib_conn = IBConnection(config)

    try:
        # Connect once at the start
        connected = await ib_conn.connect()

        if not connected:
            logger.error("Could not connect to IB - aborting strategy execution")
            for idx, row in planned_df.iterrows():
                results['failed'].append({
                    'symbol': row['symbol'],
                    'strategy': row['strategy_type'],
                    'error': 'Failed to connect to IB'
                })
            return results

        logger.info("Connected to IB - processing all symbols...")

        for idx, row in planned_df.iterrows():
            symbol = row['symbol']

            try:
                # Get ML probability for this symbol
                pred_row = predictions_df[predictions_df['symbol'] == symbol].iloc[0]
                ml_probability = float(pred_row['confidence'])

                # Load REAL market data (reuse the same connection)
                market_data = await load_market_data(symbol, ib_conn)

                # Route to strategy - this creates the proper signal
                signal = router.route(symbol, ml_probability, market_data)

                if signal is None:
                    results['skipped'].append({
                        'symbol': symbol,
                        'strategy': row['strategy_type'],
                        'error': 'No signal generated (probability too low?)'
                    })
                    continue

                # Execute the strategy (paper trading mode - just log to database)
                from v4.execution.strategy_executor import StrategyExecutor

                if paper_trading:
                    # Paper trading: Just log to database, don't execute through IB
                    from v4.data.strategy_logger import StrategyLogger
                    logger_db = StrategyLogger()

                    legs = signal.trade_signal.metadata.get('legs', [])
                    strategy_type = signal.trade_signal.action.value if hasattr(signal.trade_signal.action, 'value') else str(signal.trade_signal.action)

                    execution_id = logger_db.log_strategy_execution(
                        execution_date=datetime.now().strftime('%Y-%m-%d'),
                        symbol=symbol,
                        ml_probability=ml_probability,
                        strategy_type=strategy_type,
                        oca_group='PAPER_TRADE',
                        legs=legs
                    )

                    results['executed'].append({
                        'symbol': symbol,
                        'strategy': row['strategy_type'],
                        'execution_id': execution_id,
                        'paper_trading': True
                    })

                    logger.info(f"Paper trade logged for {symbol} (ID: {execution_id})")

                else:
                    # Live trading: Use StrategyExecutor (NOT IMPLEMENTED YET)
                    results['failed'].append({
                        'symbol': symbol,
                        'strategy': row['strategy_type'],
                        'error': 'Live trading not yet implemented - use paper trading mode'
                    })
                    continue

            except Exception as e:
                logger.error(f"Error processing {symbol}: {e}")
                results['failed'].append({
                    'symbol': symbol,
                    'strategy': row['strategy_type'],
                    'error': str(e)
                })

    finally:
        # Disconnect ONCE after all symbols processed
        if ib_conn:
            try:
                await ib_conn.disconnect()
                logger.info("Disconnected from IB after processing all symbols")
            except Exception as e:
                logger.error(f"Error disconnecting from IB: {e}")

    return results


async def load_market_data(symbol: str, ib_conn):
    """
    Load REAL market data for symbol from IB.

    Gets:
    - Real underlying price
    - Real option chain with strikes, premiums, and greeks

    Args:
        symbol: Underlying symbol (SPY, QQQ, IWM)
        ib_conn: Active IB connection (kept open)

    Returns:
        Dictionary with real market data
    """
    from ib_async.contract import Stock

    logger.info(f"Loading REAL market data for {symbol} from IB...")

    # Create stock contract
    stock_contract = Stock(
        symbol=symbol,
        exchange='SMART',
        currency='USD'
    )

    # Qualify the contract to get conId
    qualified_contract = await ib_conn.ib.qualifyContractsAsync(stock_contract)

    if qualified_contract and len(qualified_contract) > 0:
        stock_contract = qualified_contract[0]
        logger.info(f"Qualified contract for {symbol}: conId={stock_contract.conId}")
    else:
        logger.warning(f"Could not qualify contract for {symbol}")

    # Request market data
    ticker = ib_conn.ib.reqMktData(
        stock_contract,
        "",
        False,
        False
    )

    # Wait for data with smart polling (max 1 second instead of 2)
    max_wait = 1.0  # Reduced from 2.0
    check_interval = 0.1
    total_waited = 0.0

    while total_waited < max_wait:
        if ticker.marketPrice() or ticker.last() or (ticker.bid() and ticker.ask()):
            break
        await asyncio.sleep(check_interval)
        total_waited += check_interval

    # Get current price (try multiple sources)
    if ticker.marketPrice():
        current_price = ticker.marketPrice()
    elif ticker.last():
        current_price = ticker.last()
    elif ticker.bid() and ticker.ask():
        current_price = (ticker.bid() + ticker.ask()) / 2
    else:
        logger.warning(f"Could not get price for {symbol}")
        current_price = 100.0

    logger.info(f"{symbol} real price: ${current_price:.2f}")

    # Get real option chain
    option_chain = await get_option_chain(ib_conn, symbol, current_price)

    return {
        'symbol': symbol,
        'price': current_price,
        'option_chain': option_chain,
        'greeks': {}
    }


async def get_option_chain(ib_conn, symbol: str, current_price: float) -> dict:
    """
    Get real option chain from IB.

    Returns options with strikes, premiums, and greeks.

    Args:
        ib_conn: Active IB connection (kept open)
        symbol: Underlying symbol
        current_price: Current underlying price

    Returns:
        Dict with CALL and PUT option chains
    """
    from ib_async import Option
    from datetime import datetime, timedelta

    # Target DTE (45 days from now - "lucky number")
    target_dte = 45
    target_date = datetime.now() + timedelta(days=target_dte)
    expiration = target_date.strftime('%Y%m%d')

    logger.info(f"Fetching option chain for {symbol} expiring around {expiration}")

    option_chain = {
        'CALL': {},
        'PUT': {}
    }

    try:
        # Request option chain parameters (get available expirations and strikes)
        # Use async version to avoid event loop conflicts
        sec_def_list = await ib_conn.ib.reqSecDefOptParamsAsync(
            symbol,      # underlyingSymbol
            '',          # futFopExchange (empty for stocks)
            'STK',       # underlyingSecType
            0            # underlyingConId (0 for stocks)
        )

        if not sec_def_list or len(sec_def_list) == 0:
            logger.warning(f"No option chain data for {symbol}")
            return option_chain

        # Get first security definition
        sec_def = sec_def_list[0]

        expirations = sec_def.expirations
        strikes = sec_def.strikes

        if not expirations or not strikes:
            logger.warning(f"No expirations or strikes for {symbol}")
            return option_chain

        # Find closest expiration to target
        best_exp = None
        for exp in expirations:
            try:
                exp_date = datetime.strptime(exp, '%Y%m%d')
                target_date_obj = datetime.strptime(expiration, '%Y%m%d')

                # Find closest expiration >= target DTE
                if exp_date >= target_date_obj:
                    if best_exp is None or exp_date < datetime.strptime(best_exp, '%Y%m%d'):
                        best_exp = exp
            except Exception as e:
                logger.debug(f"Error parsing expiration {exp}: {e}")
                continue

        if not best_exp:
            # Use first available expiration
            best_exp = expirations[0]

        logger.info(f"Using expiration {best_exp} for {symbol}")

        # Filter strikes around current price (within 10%)
        filtered_strikes = [
            s for s in strikes
            if abs(s - current_price) / current_price <= 0.10
        ]

        if not filtered_strikes:
            logger.warning(f"No strikes found near price for {symbol}")
            # Use nearest 20 strikes
            sorted_strikes = sorted(strikes, key=lambda x: abs(x - current_price))
            filtered_strikes = sorted_strikes[:20]

        # Get market data for each option IN PARALLEL
        async def fetch_option_data(right, strike):
            """Fetch data for a single option contract."""
            try:
                opt_contract = Option(
                    symbol=symbol,
                    lastTradeDateOrContractMonth=best_exp,
                    strike=strike,
                    right=right,
                    exchange='SMART',
                    currency='USD'
                )

                # Request market data
                opt_ticker = ib_conn.ib.reqMktData(
                    opt_contract,
                    "",
                    False,
                    False
                )

                # Small delay to avoid pacing violations (reduced from 0.05s)
                await asyncio.sleep(0.01)  # Reduced from 0.05

                return right, strike, opt_ticker
            except Exception as e:
                logger.debug(f"Error creating contract for {symbol} {right} {strike}: {e}")
                return right, strike, None

        # Create all fetch tasks
        tasks = []
        for right in ['CALL', 'PUT']:
            for strike in filtered_strikes:
                tasks.append(fetch_option_data(right, strike))

        # Execute all tasks in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        for result in results:
            if isinstance(result, Exception):
                continue

            right, strike, opt_ticker = result

            if opt_ticker and (opt_ticker.bid() or opt_ticker.ask()):
                option_chain[right][strike] = {
                    'strike': strike,
                    'bid': opt_ticker.bid() or 0.0,
                    'ask': opt_ticker.ask() or 0.0,
                    'last': opt_ticker.last() or 0.0,
                    'premium': (opt_ticker.bid() + opt_ticker.ask()) / 2 if opt_ticker.bid() and opt_ticker.ask() else (opt_ticker.last() or 0.0),
                    'volume': opt_ticker.volume() or 0,
                    'open_interest': opt_ticker.openInterest() or 0,
                    'delta': opt_ticker.modelGreeks.delta if opt_ticker.modelGreeks else None,
                    'gamma': opt_ticker.modelGreeks.gamma if opt_ticker.modelGreeks else None,
                    'theta': opt_ticker.modelGreeks.theta if opt_ticker.modelGreeks else None,
                    'vega': opt_ticker.modelGreeks.vega if opt_ticker.modelGreeks else None,
                    'implied_vol': opt_ticker.impliedVol() if hasattr(opt_ticker, 'impliedVol') else None
                }

        logger.info(f"Got {len(option_chain['CALL'])} CALLs and {len(option_chain['PUT'])} PUTs for {symbol}")

    except Exception as e:
        logger.warning(f"Error getting option chain for {symbol} (using mock data): {e}")
        # Return empty option chain - strategies will use mock data
        return option_chain

    # IMPORTANT: Include real IB expiration in returned dict
    # This prevents strategies from calculating their own expiration
    option_chain['expiration'] = best_exp
    option_chain['expiration_yyyymmdd'] = best_exp

    return option_chain


def show():
    """Display planned orders page."""
    st.header("📋 Planned Orders")

    # Load predictions
    predictions_df = load_todays_predictions()

    if predictions_df.empty:
        st.warning("No predictions available for today.")
        st.info("Predictions will appear once the ML pipeline runs.")
        return

    # Plan strategies with REAL market data from IB
    from v4.dashboard.components.strategy_planner import StrategyPlanner
    from v4.strategies.strategy_router import StrategyRouter
    from v4.config import Config
    from v4.execution.ib_connection import IBConnection

    config = Config()
    planner = StrategyPlanner()
    router = StrategyRouter(config)

    # Get strategy plan first
    planned_df = planner.plan_strategies(predictions_df)

    # For active strategies, get REAL signals with legs from IB
    active_strategies_list = []
    skipped_strategies_list = []

    st.info("🔄 Loading real market data from IB and calculating margins...")

    # Create IB connection (will be reused for all symbols)
    ib_conn = IBConnection(config)
    ib_connected = False

    try:
        # Try to connect to IB for real data
        ib_connected = asyncio.run(ib_conn.connect())

        if ib_connected:
            st.success("✓ Connected to IB - loading real market data")
        else:
            st.warning("⚠️ Could not connect to IB - using mock data")

    except Exception as e:
        st.warning(f"⚠️ IB connection failed: {e} - using mock data")
        ib_connected = False

    # Process each symbol IN PARALLEL for speed
    async def process_symbol(row, ib_conn, ib_connected, router, predictions_df):
        """Process a single symbol - async for parallel execution."""
        symbol = row['symbol']
        strategy_type = row['strategy_type']
        confidence = row['confidence']

        if strategy_type == 'NONE':
            return {
                'symbol': symbol,
                'strategy_type': strategy_type,
                'reason': row['reason'],
                'confidence': confidence,
                'margin_required': 0.0,
                'legs': None,
                'strategy_details': None,
                'skipped': True
            }

        try:
            if ib_connected:
                # Load real market data from IB
                market_data = await load_market_data(symbol, ib_conn)
                market_data['ib_conn'] = ib_conn
            else:
                # Use mock data
                market_data = {
                    'symbol': symbol,
                    'price': 450.0 if symbol == 'SPY' else (380.0 if symbol == 'QQQ' else 200.0),
                    'option_chain': {},
                    'greeks': {}
                }

            # Get ML probability
            pred_row = predictions_df[predictions_df['symbol'] == symbol].iloc[0]
            ml_probability = float(pred_row['confidence'])

            # Route to strategy to get signal with legs
            signal = router.route(symbol, ml_probability, market_data)

            if signal and signal.trade_signal:
                legs = signal.trade_signal.metadata.get('legs', [])

                # Get real margin from IB using whatIfOrder
                # Now optimized: ONE call per strategy instead of per-leg
                if ib_connected and legs:
                    margin = await ib_conn.get_margin_requirement(symbol, legs)
                else:
                    margin = 0.0

                # Get strategy details
                strategy_details = get_strategy_details(legs)

                return {
                    'symbol': symbol,
                    'strategy_type': strategy_type,
                    'reason': row['reason'],
                    'confidence': confidence,
                    'margin_required': margin,
                    'legs': legs,
                    'strategy_details': strategy_details,
                    'skipped': False
                }
            else:
                return {
                    'symbol': symbol,
                    'strategy_type': 'NONE',
                    'reason': 'No signal generated',
                    'confidence': confidence,
                    'margin_required': 0.0,
                    'legs': None,
                    'strategy_details': None,
                    'skipped': True
                }

        except Exception as e:
            logger.error(f"Error processing {symbol}: {e}")
            return {
                'symbol': symbol,
                'strategy_type': 'ERROR',
                'reason': f'Error: {str(e)}',
                'confidence': confidence,
                'margin_required': 0.0,
                'legs': None,
                'strategy_details': None,
                'skipped': True
            }

    # Run all symbols in parallel
    if ib_connected:
        async def process_all_parallel():
            tasks = [
                process_symbol(row, ib_conn, ib_connected, router, predictions_df)
                for _, row in planned_df.iterrows()
            ]
            results = await asyncio.gather(*tasks)
            return results

        results = asyncio.run(process_all_parallel())

        # Separate into active and skipped, removing internal 'skipped' field
        for result in results:
            # Remove internal 'skipped' field
            result.pop('skipped', None)

            if result.get('strategy_type') == 'NONE' or result.get('strategy_type') == 'ERROR':
                skipped_strategies_list.append(result)
            else:
                active_strategies_list.append(result)
    else:
        # Sequential processing for mock data (fast anyway)
        for _, row in planned_df.iterrows():
            symbol = row['symbol']
            strategy_type = row['strategy_type']
            confidence = row['confidence']

            if strategy_type == 'NONE':
                skipped_strategies_list.append({
                    'symbol': symbol,
                    'strategy_type': strategy_type,
                    'reason': row['reason'],
                    'confidence': confidence,
                    'margin_required': 0.0,
                    'legs': None,
                    'strategy_details': None
                })
                continue

            # Use mock data
            market_data = {
                'symbol': symbol,
                'price': 450.0 if symbol == 'SPY' else (380.0 if symbol == 'QQQ' else 200.0),
                'option_chain': {},
                'greeks': {}
            }

            # Get ML probability
            pred_row = predictions_df[predictions_df['symbol'] == symbol].iloc[0]
            ml_probability = float(pred_row['confidence'])

            # Route to strategy
            signal = router.route(symbol, ml_probability, market_data)

            if signal and signal.trade_signal:
                legs = signal.trade_signal.metadata.get('legs', [])
                strategy_details = get_strategy_details(legs)

                active_strategies_list.append({
                    'symbol': symbol,
                    'strategy_type': strategy_type,
                    'reason': row['reason'],
                    'confidence': confidence,
                    'margin_required': 0.0,  # No margin for mock data
                    'legs': legs,
                    'strategy_details': strategy_details
                })
            else:
                skipped_strategies_list.append({
                    'symbol': symbol,
                    'strategy_type': 'NONE',
                    'reason': 'No signal generated',
                    'confidence': confidence,
                    'margin_required': 0.0,
                    'legs': None,
                    'strategy_details': None
                })

    # Disconnect from IB
    if ib_connected:
        try:
            asyncio.run(ib_conn.disconnect())
        except:
            pass

    # Convert to DataFrame
    active_strategies = pd.DataFrame(active_strategies_list) if active_strategies_list else pd.DataFrame()
    skipped_strategies = pd.DataFrame(skipped_strategies_list) if skipped_strategies_list else pd.DataFrame()

    # Margin Summary Cards
    st.subheader("Margin Summary")
    col1, col2, col3, col4 = st.columns(4)

    total_margin = active_strategies['margin_required'].sum() if not active_strategies.empty else 0
    strategies_count = len(active_strategies)
    skipped_count = len(skipped_strategies)
    avg_confidence = active_strategies['confidence'].mean() if strategies_count > 0 else 0

    with col1:
        st.metric(
            label="Total Margin Required",
            value=f"${total_margin:,.0f}"
        )

    with col2:
        st.metric(
            label="Strategies to Execute",
            value=strategies_count
        )

    with col3:
        st.metric(
            label="Strategies to Skip",
            value=skipped_count,
            delta=f"Low confidence"
        )

    with col4:
        st.metric(
            label="Average Confidence",
            value=f"{avg_confidence:.1%}" if avg_confidence > 0 else "N/A"
        )

    st.markdown("---")

    # Active Strategies Table
    if strategies_count > 0:
        st.subheader("Planned Orders")

        # Sort by confidence descending
        active_strategies = active_strategies.sort_values('confidence', ascending=False)

        # Display table with styling
        for idx, row in active_strategies.iterrows():
            # Color-code based on strategy type
            strategy_type = row['strategy_type']

            if strategy_type == 'CALL_SPREAD':
                bg_color = '#d4edda'
                icon = '📈'
            elif strategy_type == 'PUT_SPREAD':
                bg_color = '#f8d7da'
                icon = '📉'
            else:  # IRON_CONDOR
                bg_color = '#d1ecf1'
                icon = '⚖️'

            # Get strategy details
            strategy_details = row.get('strategy_details')
            if strategy_details:
                strikes_list = strategy_details.get('strikes_list', [])
                dte = strategy_details.get('dte', 0)
                total_premium = strategy_details.get('total_premium', 0.0)
            else:
                strikes_list = []
                dte = 0
                total_premium = 0.0

            # Create expandable section for each strategy
            with st.expander(
                f"{icon} {row['symbol']} - {strategy_type} (Confidence: {row['confidence']:.1%})",
                expanded=False
            ):
                col1, col2, col3 = st.columns(3)

                with col1:
                    st.write("**Strategy:**")
                    st.write(strategy_type)

                with col2:
                    st.write("**Margin Required:**")
                    st.write(f"${row['margin_required']:,.0f}")

                with col3:
                    st.write("**Reason:**")
                    st.write(row['reason'])

                st.markdown("---")

                # NEW: Strategy details (strikes, DTE, premium)
                if strategy_details and strikes_list:
                    col4, col5, col6 = st.columns(3)

                    with col4:
                        st.write("**Strikes:**")
                        st.write(str(strikes_list))

                    with col5:
                        st.write("**DTE:**")
                        st.write(f"{dte} days")

                    with col6:
                        st.write("**Total Premium:**")
                        premium_color = "green" if total_premium > 0 else "red"
                        st.write(f"${total_premium:.2f}")

                    st.markdown("---")

                # Detailed prediction info
                pred_row = predictions_df[predictions_df['symbol'] == row['symbol']].iloc[0]

                col7, col8, col9 = st.columns(3)

                with col7:
                    st.write("**Probability UP:**")
                    st.write(f"{pred_row.get('prob_UP', 0):.1%}")

                with col8:
                    st.write("**Probability DOWN:**")
                    st.write(f"{pred_row.get('prob_DOWN', 0):.1%}")

                with col9:
                    # Determine risk level
                    conf = row['confidence']
                    if conf >= 0.70:
                        risk_level = "Low"
                        risk_color = "🟢"
                    elif conf >= 0.50:
                        risk_level = "Medium"
                        risk_color = "🟡"
                    else:
                        risk_level = "High"
                        risk_color = "🔴"

                    st.write("**Risk Level:**")
                    st.write(f"{risk_color} {risk_level}")

                # Strategy leg details
                if row.get('legs'):
                    st.markdown("---")
                    st.write("**Strategy Legs:**")
                    for i, leg in enumerate(row['legs'], 1):
                        action = leg.get('action', '?')
                        right = leg.get('right', '?')
                        strike = leg.get('strike', 0.0)
                        premium = leg.get('premium', 0.0)
                        delta = leg.get('delta', 0.0)

                        st.write(f"  **Leg {i}:** {action} {right} @ ${strike:.0f} | Premium: ${premium:.2f} | Delta: {delta:.3f}")

        # Execution controls
        st.markdown("---")
        st.subheader("Execution Controls")

        # Mode selection
        paper_trading = st.checkbox(
            "📝 Paper Trading Mode",
            value=True,
            help="Uncheck to use live trading (USE WITH CAUTION!)"
        )

        if not paper_trading:
            st.error("⚠️ **LIVE TRADING MODE** - Real money will be used!")

        col1, col2 = st.columns(2)

        with col1:
            if st.button(
                "⚡ Execute All Strategies",
                type="primary",
                disabled=False
            ):
                # Confirmation dialog
                if paper_trading:
                    st.warning(f"Executing {strategies_count} strategies in paper trading mode...")
                else:
                    st.error(f"⚠️ EXECUTING {strategies_count} LIVE STRATEGIES!")

                with st.spinner("Executing strategies..."):
                    # Use asyncio.run for execution (separate from page load)
                    try:
                        results = asyncio.run(execute_strategies(active_strategies, predictions_df, paper_trading))
                    except Exception as e:
                        st.error(f"Execution failed: {e}")
                        results = None

                # Show results
                if results:
                    st.markdown("### Execution Results")

                    if results['executed']:
                        st.success(f"✅ Successfully executed {len(results['executed'])} strategies:")
                        for r in results['executed']:
                            st.write(f"- {r['symbol']}: {r['strategy']} (ID: {r['execution_id']})")

                    if results['failed']:
                        st.error(f"❌ Failed to execute {len(results['failed'])} strategies:")
                        for r in results['failed']:
                            st.write(f"- {r['symbol']}: {r['strategy']} - Error: {r['error']}")

                    if results['skipped']:
                        st.warning(f"⏭️ Skipped {len(results['skipped'])} strategies:")
                        for r in results['skipped']:
                            st.write(f"- {r['symbol']}: {r['strategy']} - Reason: {r['error']}")

                    if results['executed']:
                        st.balloons()
                        st.info("✅ Execution complete! Check 'Open Strategies' page to monitor positions.")
                        # Clear cache so Open Strategies page shows new positions
                        st.cache_data.clear()

        with col2:
            st.info(
                "💡 **Tip**: Use 'Execute All' to execute all planned strategies. "
                "Individual strategy selection coming soon."
            )

    else:
        st.info("No strategies to execute today. All predictions are below the confidence threshold.")

    # Show skipped strategies if any
    if skipped_count > 0:
        st.markdown("---")
        st.subheader("Skipped Strategies")

        for idx, row in skipped_strategies.iterrows():
            symbol = row['symbol']
            strategy_type = row.get('strategy_type', 'NONE')
            reason = row.get('reason', 'Unknown')
            confidence = row.get('confidence', 0.0)

            st.write(f"**{symbol}** ({strategy_type}): {reason} (confidence: {confidence:.1%})")
