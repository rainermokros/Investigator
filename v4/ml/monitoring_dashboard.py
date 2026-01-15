#!/usr/bin/env python3
"""
ML Monitoring Dashboard - Real-time system health monitoring

This script provides comprehensive monitoring of the ML prediction system:
1. DATA FRESHNESS: Time difference analysis (max(date) - min(date)) across all views
2. Model status and availability
3. Recent predictions summary
4. Feature quality checks
5. Performance metrics

CRITICAL: Data freshness is validated FIRST - if data is stale, all other alerts are secondary.

Usage:
    python v4/ml/monitoring_dashboard.py
    python v4/ml/monitoring_dashboard.py --symbols SPY,QQQ,IWM
    python v4/ml/monitoring_dashboard.py --output /tmp/dashboard_status.json
"""

import argparse
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v4.config import DB_PATHS

# Get database path
DB_PATH = DB_PATHS.SENTIMENT_DB

# Setup logging
log_file = f"/tmp/monitoring_dashboard_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# All critical views for data collection
ALL_VIEWS = [
    'ask_indicators',
    'ask_spy_vix_ask_strength_spread',
    'bid_indicators',
    'bid_spy_vix_bid_strength_spread',
    'iv_indicators',
    'iv_spy_gld_premium_shift_spread',
    'iv_spy_tlt_momentum_spread',
    'iv_spy_tlt_premium_shift_spread',
    'iv_spy_vix_efficiency_spread',
    'iv_spy_vix_momentum_spread',
    'iv_spy_vix_premium_shift_spread',
    'v_ask_spy_vix_strength',
    'v_bid_spy_vix_strength',
    'v_spy_gld_ps',
    'v_spy_tlt_mom',
    'v_spy_tlt_ps',
    'v_spy_vix_eff',
    'v_spy_vix_mom',
    'v_spy_vix_ps',
    'trades_indicators'
]

# Data freshness thresholds (in hours)
FRESHNESS_THRESHOLDS = {
    'critical': 48,      # Alert if data older than 48 hours
    'warning': 24,       # Warning if data older than 24 hours
    'good': 8,           # Good if data within 8 hours
}


def check_data_freshness(symbol, conn):
    """
    CRITICAL CHECK: Validate data freshness across all views.

    For each view, calculate:
    - max(date) - min(date): Time span of data collection
    - Time since last update: datetime.now() - max(date)

    Args:
        symbol: Symbol name
        conn: SQLite connection

    Returns:
        dict: Freshness status for all views
    """
    logger.info(f"{symbol}: Checking data freshness...")
    logger.info(f"{symbol}: Analyzing max(date) - min(date) time difference...")

    cursor = conn.cursor()
    freshness_status = {
        'symbol': symbol,
        'overall_status': 'unknown',
        'views': {},
        'summary': {
            'total_views': len(ALL_VIEWS),
            'critical_views': [],
            'warning_views': [],
            'good_views': [],
            'no_data_views': []
        }
    }

    critical_count = 0
    warning_count = 0
    good_count = 0
    no_data_count = 0

    now = datetime.now()

    for view in ALL_VIEWS:
        try:
            # Check if view has symbol column
            cursor.execute(f"PRAGMA table_info({view})")
            columns = [row[1] for row in cursor.fetchall()]
            has_symbol = 'symbol' in columns

            # Build query based on whether view has symbol column
            if has_symbol:
                query = f"""
                    SELECT
                        MIN(date) as min_date,
                        MAX(date) as max_date,
                        COUNT(*) as row_count
                    FROM {view}
                    WHERE symbol = ?
                """
                cursor.execute(query, (symbol,))
            else:
                # Spread views don't have symbol column
                query = f"""
                    SELECT
                        MIN(date) as min_date,
                        MAX(date) as max_date,
                        COUNT(*) as row_count
                    FROM {view}
                """
                cursor.execute(query)

            result = cursor.fetchone()

            if result is None or result[2] == 0:
                # No data in this view
                freshness_status['views'][view] = {
                    'status': 'no_data',
                    'row_count': 0,
                    'min_date': None,
                    'max_date': None,
                    'time_span_hours': None,
                    'hours_since_last': None
                }
                freshness_status['summary']['no_data_views'].append(view)
                no_data_count += 1
                continue

            min_date_str = result[0]
            max_date_str = result[1]
            row_count = result[2]

            # Parse dates (handle various formats)
            try:
                min_date = pd.to_datetime(min_date_str, utc=True)
                max_date = pd.to_datetime(max_date_str, utc=True)
            except:
                # Fallback for non-standard formats
                min_date = pd.to_datetime(str(min_date_str)[:19], utc=True)
                max_date = pd.to_datetime(str(max_date_str)[:19], utc=True)

            # Calculate time span: max(date) - min(date)
            time_span = max_date - min_date
            time_span_hours = time_span.total_seconds() / 3600

            # Calculate hours since last update
            hours_since_last = (now - max_date.replace(tzinfo=None)).total_seconds() / 3600

            # Determine status based on freshness
            if hours_since_last > FRESHNESS_THRESHOLDS['critical']:
                status = 'critical'
                critical_count += 1
                freshness_status['summary']['critical_views'].append(view)
            elif hours_since_last > FRESHNESS_THRESHOLDS['warning']:
                status = 'warning'
                warning_count += 1
                freshness_status['summary']['warning_views'].append(view)
            else:
                status = 'good'
                good_count += 1
                freshness_status['summary']['good_views'].append(view)

            freshness_status['views'][view] = {
                'status': status,
                'row_count': row_count,
                'min_date': min_date_str,
                'max_date': max_date_str,
                'time_span_hours': round(time_span_hours, 2),
                'hours_since_last': round(hours_since_last, 2),
                'time_span_days': round(time_span_hours / 24, 2)
            }

        except Exception as e:
            logger.error(f"{symbol}: Error checking view {view}: {e}")
            freshness_status['views'][view] = {
                'status': 'error',
                'error': str(e)
            }

    # Determine overall status
    if critical_count > 0:
        freshness_status['overall_status'] = 'critical'
    elif warning_count > 0:
        freshness_status['overall_status'] = 'warning'
    elif no_data_count > len(ALL_VIEWS) / 2:
        freshness_status['overall_status'] = 'critical'
    else:
        freshness_status['overall_status'] = 'good'

    # Log summary
    logger.info(f"{symbol}: Data Freshness Summary:")
    logger.info(f"  Overall Status: {freshness_status['overall_status'].upper()}")
    logger.info(f"  Good views (≤8h): {good_count}")
    logger.info(f"  Warning views (>8h, ≤24h): {warning_count}")
    logger.info(f"  Critical views (>24h): {critical_count}")
    logger.info(f"  No data views: {no_data_count}")

    # Critical views alert
    if freshness_status['overall_status'] == 'critical':
        logger.error(f"{symbol}: ⚠️  CRITICAL - Data is stale!")
        if freshness_status['summary']['critical_views']:
            logger.error(f"{symbol}: Critical views: {', '.join(freshness_status['summary']['critical_views'][:5])}")
    elif freshness_status['overall_status'] == 'warning':
        logger.warning(f"{symbol}: ⚠️  WARNING - Some data is aging")
        logger.warning(f"{symbol}: Warning views: {', '.join(freshness_status['summary']['warning_views'][:5])}")
    else:
        logger.info(f"{symbol}: ✅ All data is fresh")

    return freshness_status


def check_model_status(symbol, conn):
    """Check if active models exist for symbol."""
    logger.info(f"{symbol}: Checking model status...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            model_type,
            is_active,
            trained_at,
            json_extract(metrics, '$.f1_macro') as f1_score,
            feature_count
        FROM hybrid_models
        WHERE model_name = ?
        ORDER BY trained_at DESC
    """, (f"{symbol}_binary_model",))

    models = cursor.fetchall()

    if len(models) == 0:
        logger.error(f"{symbol}: ❌ No models found")
        return {'status': 'missing', 'models': []}

    active_model = None
    for model in models:
        if model[1] == 1:  # is_active
            active_model = model
            break

    if active_model is None:
        logger.warning(f"{symbol}: ⚠️  No active model")
        return {'status': 'no_active', 'models': models}

    model_type, is_active, trained_at, f1_score, feature_count = active_model
    logger.info(f"{symbol}: ✅ Active {model_type} model (F1={f1_score:.4f}, trained {trained_at})")

    return {
        'status': 'ok',
        'active_model': {
            'type': model_type,
            'trained_at': trained_at,
            'f1_score': f1_score,
            'feature_count': feature_count
        },
        'all_models': models
    }


def check_recent_predictions(symbol, days=7, conn=None):
    """Check recent predictions."""
    logger.info(f"{symbol}: Checking recent predictions...")

    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_conn = True

    try:
        cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

        query = """
            SELECT
                COUNT(*) as count,
                MIN(date) as earliest,
                MAX(date) as latest,
                AVG(confidence) as avg_confidence,
                SUM(CASE WHEN predicted_class = 1 THEN 1 ELSE 0 END) as up_predictions,
                SUM(CASE WHEN predicted_class = 0 THEN 1 ELSE 0 END) as down_predictions
            FROM daily_predictions
            WHERE symbol = ?
            AND date >= ?
        """

        cursor = conn.cursor()
        cursor.execute(query, (symbol, cutoff_date))
        result = cursor.fetchone()

        if result[0] == 0:
            logger.warning(f"{symbol}: No predictions in last {days} days")
            return {'status': 'no_predictions', 'days': days}

        count, earliest, latest, avg_conf, up, down = result

        logger.info(f"{symbol}: ✅ {count} predictions (last {days} days)")
        logger.info(f"{symbol}:   UP: {up}, DOWN: {down}, Avg confidence: {avg_conf:.2%}")

        return {
            'status': 'ok',
            'count': count,
            'earliest': earliest,
            'latest': latest,
            'avg_confidence': avg_conf,
            'up_predictions': up,
            'down_predictions': down
        }

    finally:
        if close_conn:
            conn.close()


def check_woe_transformers(symbol, conn):
    """Check WoE transformer availability."""
    logger.info(f"{symbol}: Checking WoE transformers...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM woe_bins
        WHERE symbol = ?
    """, (symbol,))

    count = cursor.fetchone()[0]

    if count == 0:
        logger.error(f"{symbol}: ❌ No WoE transformers found")
        return {'status': 'missing', 'count': 0}

    logger.info(f"{symbol}: ✅ {count} WoE transformers")
    return {'status': 'ok', 'count': count}


def check_target_coverage(symbol, conn):
    """Check target data coverage."""
    logger.info(f"{symbol}: Checking target coverage...")

    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            COUNT(*) as count,
            MIN(date) as min_date,
            MAX(date) as max_date
        FROM model_targets
        WHERE symbol = ?
        AND target_type = 'binary_forward_5d_zscore'
    """, (symbol,))

    result = cursor.fetchone()

    if result[0] == 0:
        logger.error(f"{symbol}: ❌ No targets found")
        return {'status': 'missing', 'count': 0}

    count, min_date, max_date = result

    logger.info(f"{symbol}: ✅ {count} targets ({min_date} to {max_date})")

    return {
        'status': 'ok',
        'count': count,
        'min_date': min_date,
        'max_date': max_date
    }


def generate_dashboard_report(symbols, output_file=None):
    """Generate comprehensive dashboard report."""
    logger.info("")
    logger.info("=" * 80)
    logger.info("ML MONITORING DASHBOARD")
    logger.info("=" * 80)
    logger.info(f"Symbols: {symbols}")
    logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("")

    conn = sqlite3.connect(DB_PATH)

    try:
        dashboard_data = {
            'timestamp': datetime.now().isoformat(),
            'symbols': {},
            'overall_status': 'unknown'
        }

        critical_symbols = []
        warning_symbols = []
        good_symbols = []

        for symbol in symbols:
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"SYMBOL: {symbol}")
            logger.info("=" * 80)

            symbol_data = {}

            # 1. CRITICAL: Data freshness check
            freshness = check_data_freshness(symbol, conn)
            symbol_data['data_freshness'] = freshness

            if freshness['overall_status'] == 'critical':
                critical_symbols.append(symbol)
            elif freshness['overall_status'] == 'warning':
                warning_symbols.append(symbol)
            else:
                good_symbols.append(symbol)

            # 2. Model status
            model_status = check_model_status(symbol, conn)
            symbol_data['model_status'] = model_status

            # 3. WoE transformers
            woe_status = check_woe_transformers(symbol, conn)
            symbol_data['woe_status'] = woe_status

            # 4. Target coverage
            target_status = check_target_coverage(symbol, conn)
            symbol_data['target_status'] = target_status

            # 5. Recent predictions
            predictions = check_recent_predictions(symbol, days=7, conn=conn)
            symbol_data['recent_predictions'] = predictions

            dashboard_data['symbols'][symbol] = symbol_data

        # Determine overall status
        if len(critical_symbols) > 0:
            dashboard_data['overall_status'] = 'critical'
        elif len(warning_symbols) > 0:
            dashboard_data['overall_status'] = 'warning'
        else:
            dashboard_data['overall_status'] = 'good'

        dashboard_data['summary'] = {
            'critical_symbols': critical_symbols,
            'warning_symbols': warning_symbols,
            'good_symbols': good_symbols
        }

        # Print summary
        logger.info("")
        logger.info("=" * 80)
        logger.info("DASHBOARD SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Overall Status: {dashboard_data['overall_status'].upper()}")
        logger.info(f"Critical symbols: {critical_symbols if critical_symbols else 'None'}")
        logger.info(f"Warning symbols: {warning_symbols if warning_symbols else 'None'}")
        logger.info(f"Good symbols: {good_symbols if good_symbols else 'None'}")

        if dashboard_data['overall_status'] == 'critical':
            logger.error("")
            logger.error("⚠️  CRITICAL ISSUES DETECTED!")
            logger.error("Data is stale - predictions may be unreliable!")
            logger.error("Check data collection pipeline immediately.")
        elif dashboard_data['overall_status'] == 'warning':
            logger.warning("")
            logger.warning("⚠️  WARNINGS DETECTED!")
            logger.warning("Some data is aging - monitor closely.")

        # Save to file if requested
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(dashboard_data, indent=2, default=str))
            logger.info("")
            logger.info(f"Dashboard saved to: {output_file}")

        return dashboard_data

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='ML Monitoring Dashboard')
    parser.add_argument(
        '--symbols',
        type=str,
        default='SPY,QQQ,IWM',
        help='Comma-separated list of symbols to monitor'
    )
    parser.add_argument(
        '--output',
        type=str,
        help='Output JSON file path (optional)'
    )

    args = parser.parse_args()
    symbols = [s.strip().upper() for s in args.symbols.split(',')]

    # Generate dashboard
    generate_dashboard_report(symbols, args.output)

    logger.info("")
    logger.info(f"Log saved to: {log_file}")


if __name__ == '__main__':
    main()
