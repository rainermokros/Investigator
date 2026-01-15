"""Planned Orders Page: Strategy execution planning + margin."""

import streamlit as st
import pandas as pd
from typing import Optional
import asyncio
from datetime import datetime


@st.cache_data(ttl=300)
def load_todays_predictions():
    """Load today's ML predictions for strategy planning."""
    from v4.dashboard.components.data_loader import DashboardDataLoader
    loader = DashboardDataLoader()
    return loader.get_latest_predictions()


def execute_strategies(planned_df, predictions_df, paper_trading=True):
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

    results = {
        'executed': [],
        'failed': [],
        'skipped': []
    }

    config = Config()
    logger_db = StrategyLogger()
    router = StrategyRouter(config)

    for idx, row in planned_df.iterrows():
        symbol = row['symbol']

        try:
            # Get ML probability for this symbol
            pred_row = predictions_df[predictions_df['symbol'] == symbol].iloc[0]
            ml_probability = float(pred_row['confidence'])

            # Use the same load_market_data from execute_ml_strategies.py
            market_data = load_market_data(symbol, config)

            # Route to strategy - this creates the proper signal
            signal = router.route(symbol, ml_probability, market_data)

            if signal is None:
                results['skipped'].append({
                    'symbol': symbol,
                    'strategy': row['strategy_type'],
                    'error': 'No signal generated (probability too low?)'
                })
                continue

            # Execute the strategy
            from v4.execution.strategy_executor import StrategyExecutor
            executor = StrategyExecutor(config, logger_db)

            result = asyncio.run(executor.execute_strategy(
                signal=signal,
                symbol=symbol,
                ml_probability=ml_probability,
                execution_date=datetime.now().strftime('%Y-%m-%d'),
                dry_run=not paper_trading
            ))

            if result.success:
                results['executed'].append({
                    'symbol': symbol,
                    'strategy': row['strategy_type'],
                    'execution_id': result.strategy_execution_id
                })
            else:
                results['failed'].append({
                    'symbol': symbol,
                    'strategy': row['strategy_type'],
                    'error': result.error
                })

        except Exception as e:
            results['failed'].append({
                'symbol': symbol,
                'strategy': row['strategy_type'],
                'error': str(e)
            })

    return results


def load_market_data(symbol: str, config):
    """
    Load market data for symbol.

    This is the same function from execute_ml_strategies.py.
    It returns mock data for now - will be replaced with real IB data in Phase 6.
    """
    # Placeholder: Load from IB API or database
    # For Phase 6, return mock data
    logger = logging.getLogger(__name__)
    logger.warning(f"Using MOCK market data for {symbol} (not implemented yet)")

    mock_prices = {'SPY': 450.0, 'QQQ': 380.0, 'IWM': 190.0}

    return {
        'symbol': symbol,
        'price': mock_prices.get(symbol, 100.0),
        'option_chain': {},  # Empty (uses placeholder methods)
        'greeks': {}
    }

import logging


def show():
    """Display planned orders page."""
    st.header("📋 Planned Orders")

    # Load predictions
    predictions_df = load_todays_predictions()

    if predictions_df.empty:
        st.warning("No predictions available for today.")
        st.info("Predictions will appear once the ML pipeline runs.")
        return

    # Plan strategies
    from v4.dashboard.components.strategy_planner import StrategyPlanner
    planner = StrategyPlanner()
    planned_df = planner.plan_strategies(predictions_df)

    # Calculate margin for each strategy
    planned_df['margin_required'] = planned_df.apply(
        lambda row: planner.estimate_margin_requirement(
            row['strategy_type'],
            row['symbol']
        ),
        axis=1
    )

    # Filter out NONE strategies
    active_strategies = planned_df[planned_df['strategy_type'] != 'NONE'].copy()
    skipped_strategies = planned_df[planned_df['strategy_type'] == 'NONE'].copy()

    # Margin Summary Cards
    st.subheader("Margin Summary")
    col1, col2, col3, col4 = st.columns(4)

    total_margin = active_strategies['margin_required'].sum()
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

                # Detailed prediction info
                pred_row = predictions_df[predictions_df['symbol'] == row['symbol']].iloc[0]

                col4, col5, col6 = st.columns(3)

                with col4:
                    st.write("**Probability UP:**")
                    st.write(f"{pred_row.get('prob_UP', 0):.1%}")

                with col5:
                    st.write("**Probability DOWN:**")
                    st.write(f"{pred_row.get('prob_DOWN', 0):.1%}")

                with col6:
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

                # Strategy parameters (placeholder for future implementation)
                st.info("Strategy parameters (strike width, expiration) will be calculated during execution")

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
                    results = execute_strategies(active_strategies, predictions_df, paper_trading)

                # Show results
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
            st.write(f"**{row['symbol']}**: {row['reason']}")
