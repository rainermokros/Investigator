#!/usr/bin/env python3
"""
Data Validation Utilities for Morning and Intraday Schedulers

Provides validation rules, anomaly detection, and data quality checks for:
- market_data table (historical data from morning scheduler)
- option_leg_features table (option legs data from intraday scheduler)

Purpose: Prevent "bad data = bad model" by validating data before insertion.
"""

import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional

import pytz


class ValidationError(Exception):
    """Raised when data validation fails."""
    pass


class Validator:
    """Validator for market data and option legs data."""

    def __init__(self, db_path: str):
        """
        Initialize Validator.

        Args:
            db_path: Path to SQLite database
        """
        self.db_path = db_path
        self.logger = self._setup_logging()

    def _setup_logging(self) -> logging.Logger:
        """Configure validation logging."""
        log_dir = Path("/tmp")
        timestamp = datetime.now().strftime("%Y%m%d")
        log_file = log_dir / f"validation_{timestamp}.log"

        logger = logging.getLogger("Validator")
        logger.setLevel(logging.INFO)

        # Clear existing handlers to avoid duplicates
        logger.handlers.clear()

        handler = logging.FileHandler(log_file)
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

        return logger

    # ==================== MARKET DATA VALIDATION ====================

    def validate_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> Tuple[bool, List[str]]:
        """
        Validate market data (historical bars).

        Args:
            data: List of tuples (symbol, what_to_show, date, open, high, low, close, volume, average, barCount, sec_type)
            symbol: Symbol being validated
            what_to_show: Type of data (MIDPOINT, OPTION_IMPLIED_VOLATILITY, etc.)

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        if not data:
            errors.append(f"No data provided for {symbol}-{what_to_show}")
            return False, errors

        # Check for missing values
        missing_errors = self._check_missing_values_market_data(data, symbol, what_to_show)
        errors.extend(missing_errors)

        # Check for invalid values
        invalid_errors = self._check_invalid_values_market_data(data, symbol, what_to_show)
        errors.extend(invalid_errors)

        # Check for stale data
        stale_errors = self._check_stale_data_market_data(data, symbol, what_to_show)
        errors.extend(stale_errors)

        # Check completeness (expected bar count)
        completeness_errors = self._check_completeness_market_data(data, symbol, what_to_show)
        errors.extend(completeness_errors)

        # Detect anomalies
        anomalies = self._detect_anomalies_market_data(data, symbol, what_to_show)
        if anomalies:
            for anomaly in anomalies:
                self.logger.warning(f"ANOMALY: {anomaly}")

        is_valid = len(errors) == 0

        if is_valid:
            self.logger.info(f"✓ Validation passed: {len(data)} bars for {symbol}-{what_to_show}")
        else:
            for error in errors:
                self.logger.error(f"✗ Validation failed: {error}")

        return is_valid, errors

    def _check_missing_values_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> List[str]:
        """Check for NaN/None values in market data."""
        errors = []

        for i, row in enumerate(data):
            # Unpack: (symbol, what_to_show, date, open, high, low, close, volume, average, barCount, sec_type)
            date_idx, open_idx, high_idx, low_idx, close_idx, volume_idx = 2, 3, 4, 5, 6, 7

            # Check price fields for NaN/None
            for field_name, field_idx in [("open", open_idx), ("high", high_idx),
                                          ("low", low_idx), ("close", close_idx)]:
                if row[field_idx] is None or (isinstance(row[field_idx], float) and
                                               str(row[field_idx]) == 'nan'):
                    errors.append(
                        f"{symbol}-{what_to_show}: Missing {field_name} value at bar {i+1}"
                    )

            # Volume can be 0 for some data types (e.g., IV), but not None/NaN
            if (row[volume_idx] is None or
                (isinstance(row[volume_idx], float) and str(row[volume_idx]) == 'nan')):
                errors.append(
                    f"{symbol}-{what_to_show}: Invalid volume (None/NaN) at bar {i+1}"
                )

        return errors

    def _check_invalid_values_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> List[str]:
        """Check for invalid values (negative, high < low, etc.)."""
        errors = []

        for i, row in enumerate(data):
            open_idx, high_idx, low_idx, close_idx, volume_idx = 3, 4, 5, 6, 7

            open_val = row[open_idx]
            high_val = row[high_idx]
            low_val = row[low_idx]
            close_val = row[close_idx]
            volume_val = row[volume_idx]

            # Check for negative prices (skip if None)
            for field_name, field_val in [("open", open_val), ("high", high_val),
                                          ("low", low_val), ("close", close_val)]:
                if field_val is not None and field_val < 0:
                    errors.append(
                        f"{symbol}-{what_to_show}: Negative {field_name} "
                        f"({field_val}) at bar {i+1}"
                    )

            # Check high >= low
            if (high_val is not None and low_val is not None and
                high_val < low_val):
                errors.append(
                    f"{symbol}-{what_to_show}: high ({high_val}) < low ({low_val}) "
                    f"at bar {i+1}"
                )

            # Check for negative volume
            if volume_val is not None and volume_val < 0:
                errors.append(
                    f"{symbol}-{what_to_show}: Negative volume ({volume_val}) "
                    f"at bar {i+1}"
                )

        return errors

    def _check_stale_data_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> List[str]:
        """Check if market data is stale (too old)."""
        errors = []

        # Get most recent bar date
        most_recent = max(row[2] for row in data)  # row[2] = date

        # Convert to datetime if needed
        if isinstance(most_recent, str):
            most_recent_dt = datetime.fromisoformat(most_recent)
        else:
            most_recent_dt = most_recent

        # Check if data is stale (older than 2 days)
        us_eastern = pytz.timezone('US/Eastern')
        now = datetime.now(us_eastern)
        max_age = timedelta(days=2)

        # Make most_recent_dt timezone-aware if naive
        if most_recent_dt.tzinfo is None:
            most_recent_dt = us_eastern.localize(most_recent_dt)

        age = now - most_recent_dt

        if age > max_age:
            errors.append(
                f"{symbol}-{what_to_show}: Stale data (most recent: {most_recent_dt.strftime('%Y-%m-%d')}, "
                f"age: {age.days} days, max allowed: {max_age.days} days)"
            )

        return errors

    def _check_completeness_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> List[str]:
        """Check if expected number of bars is present."""
        errors = []

        # Expected bar count depends on duration
        # This is a basic check - could be enhanced by reading from trading table
        actual_count = len(data)

        # Minimum sanity check: at least 1 bar
        if actual_count < 1:
            errors.append(
                f"{symbol}-{what_to_show}: No bars collected"
            )

        # If we have data but it's suspiciously small for a "1 day" duration
        # (should have ~24 bars for 1-hour bars, or ~6 for 4-hour bars)
        if actual_count < 2:
            errors.append(
                f"{symbol}-{what_to_show}: Suspiciously low bar count ({actual_count})"
            )

        return errors

    def _detect_anomalies_market_data(
        self,
        data: List[Tuple],
        symbol: str,
        what_to_show: str
    ) -> List[str]:
        """Detect anomalies in market data (price spikes, volume surges)."""
        anomalies = []

        if len(data) < 2:
            return anomalies

        # Only check price/volume anomalies for MIDPOINT data
        if what_to_show != "MIDPOINT":
            return anomalies

        # Sort by date to get consecutive bars
        sorted_data = sorted(data, key=lambda x: x[2])  # x[2] = date

        # Check for price spikes > 10% between consecutive bars
        for i in range(1, len(sorted_data)):
            prev_close = sorted_data[i-1][6]  # close
            curr_close = sorted_data[i][6]    # close

            if prev_close and curr_close and prev_close > 0:
                price_change = abs((curr_close - prev_close) / prev_close)

                if price_change > 0.10:  # 10% threshold
                    anomalies.append(
                        f"{symbol}-{what_to_show}: Price spike detected - "
                        f"change: {price_change*100:.1f}% "
                        f"({prev_close:.2f} -> {curr_close:.2f})"
                    )

        # Check for volume surges > 5x from previous collection
        # (Compare last bar's volume to previous bar's volume)
        last_bar = sorted_data[-1]
        prev_bar = sorted_data[-2] if len(sorted_data) > 1 else None

        if prev_bar:
            last_volume = last_bar[7]  # volume
            prev_volume = prev_bar[7]

            if (last_volume and prev_volume and
                prev_volume > 0 and
                last_volume > 0):

                volume_ratio = last_volume / prev_volume

                if volume_ratio > 5:  # 5x threshold
                    anomalies.append(
                        f"{symbol}-{what_to_show}: Volume surge detected - "
                        f"ratio: {volume_ratio:.1f}x "
                        f"({prev_volume} -> {last_volume})"
                    )

        return anomalies

    # ==================== OPTION LEGS VALIDATION ====================

    def validate_option_legs(
        self,
        data: List[Dict[str, Any]],
        symbol: str,
        strategy_name: str
    ) -> Tuple[bool, List[str]]:
        """
        Validate option legs data.

        Args:
            data: List of dictionaries containing option leg features
            symbol: Symbol being validated
            strategy_name: Strategy being validated

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        if not data:
            errors.append(f"No data provided for {symbol}-{strategy_name}")
            return False, errors

        # Check for missing values
        missing_errors = self._check_missing_values_option_legs(data, symbol, strategy_name)
        errors.extend(missing_errors)

        # Check for invalid values
        invalid_errors = self._check_invalid_values_option_legs(data, symbol, strategy_name)
        errors.extend(invalid_errors)

        # Check for stale data
        stale_errors = self._check_stale_data_option_legs(data, symbol, strategy_name)
        errors.extend(stale_errors)

        # Detect anomalies
        anomalies = self._detect_anomalies_option_legs(data, symbol, strategy_name)
        if anomalies:
            for anomaly in anomalies:
                self.logger.warning(f"ANOMALY: {anomaly}")

        is_valid = len(errors) == 0

        if is_valid:
            self.logger.info(f"✓ Validation passed: {len(data)} records for {symbol}-{strategy_name}")
        else:
            for error in errors:
                self.logger.error(f"✗ Validation failed: {error}")

        return is_valid, errors

    def _check_missing_values_option_legs(
        self,
        data: List[Dict[str, Any]],
        symbol: str,
        strategy_name: str
    ) -> List[str]:
        """Check for NaN/None values in option legs data."""
        errors = []

        for i, record in enumerate(data):
            # Check Greeks for NaN/None
            greek_fields = ['delta', 'gamma', 'theta', 'vega']

            for field in greek_fields:
                value = record.get(field)
                if value is None or (isinstance(value, float) and str(value) == 'nan'):
                    errors.append(
                        f"{symbol}-{strategy_name}: Missing {field} value at record {i+1}"
                    )

        return errors

    def _check_invalid_values_option_legs(
        self,
        data: List[Dict[str, Any]],
        symbol: str,
        strategy_name: str
    ) -> List[str]:
        """Check for invalid values in option legs data."""
        errors = []

        for i, record in enumerate(data):
            # Check bid/ask spread
            bid = record.get('bid')
            ask = record.get('ask')

            if bid and ask and bid > 0:
                mid_price = (bid + ask) / 2
                spread = ask - bid
                spread_pct = (spread / mid_price) * 100

                if spread_pct > 50:  # Spread > 50% of mid price
                    errors.append(
                        f"{symbol}-{strategy_name}: Excessive bid/ask spread "
                        f"({spread_pct:.1f}% of mid price) at record {i+1}"
                    )

            # Check IV range
            iv = record.get('implied_volatility')
            if iv is not None:
                # IV should be between 0.1 (10%) and 5.0 (500%)
                if iv < 0.1 or iv > 5.0:
                    errors.append(
                        f"{symbol}-{strategy_name}: IV out of valid range "
                        f"({iv:.2f}, expected 0.1-5.0) at record {i+1}"
                    )

            # Check Delta range
            delta = record.get('delta')
            if delta is not None:
                if delta < -1.0 or delta > 1.0:
                    errors.append(
                        f"{symbol}-{strategy_name}: Delta out of valid range "
                        f"({delta:.2f}, expected -1.0 to 1.0) at record {i+1}"
                    )

            # Check DTE > 0
            dte = record.get('days_to_expiration')
            if dte is not None and dte <= 0:
                errors.append(
                    f"{symbol}-{strategy_name}: DTE <= 0 ({dte} days) at record {i+1}"
                )

        return errors

    def _check_stale_data_option_legs(
        self,
        data: List[Dict[str, Any]],
        symbol: str,
        strategy_name: str
    ) -> List[str]:
        """Check if option legs data is stale (too old)."""
        errors = []

        if not data:
            return errors

        # Get most recent timestamp from data
        # Assuming records have a 'timestamp' or 'collected_at' field
        most_recent = None

        for record in data:
            timestamp = record.get('timestamp') or record.get('collected_at')
            if timestamp:
                if most_recent is None or timestamp > most_recent:
                    most_recent = timestamp

        if most_recent:
            # Convert to datetime if needed
            if isinstance(most_recent, str):
                most_recent_dt = datetime.fromisoformat(most_recent)
            else:
                most_recent_dt = most_recent

            # Make timezone-aware if naive
            us_eastern = pytz.timezone('US/Eastern')
            if most_recent_dt.tzinfo is None:
                most_recent_dt = us_eastern.localize(most_recent_dt)

            # Check if data is stale (older than 15 minutes for intraday)
            now = datetime.now(us_eastern)
            max_age = timedelta(minutes=15)
            age = now - most_recent_dt

            if age > max_age:
                errors.append(
                    f"{symbol}-{strategy_name}: Stale data "
                    f"(age: {age.seconds // 60} minutes, max allowed: {max_age.seconds // 60} minutes)"
                )

        return errors

    def _detect_anomalies_option_legs(
        self,
        data: List[Dict[str, Any]],
        symbol: str,
        strategy_name: str
    ) -> List[str]:
        """Detect anomalies in option legs data (IV spikes, missing symbols)."""
        anomalies = []

        # Check for missing expected symbols (SPY, QQQ, IWM)
        expected_symbols = {'SPY', 'QQQ', 'IWM'}
        collected_symbols = {record.get('symbol') for record in data}

        missing_symbols = expected_symbols - collected_symbols
        if missing_symbols:
            anomalies.append(
                f"{symbol}-{strategy_name}: Missing expected symbols: {missing_symbols}"
            )

        # Check for IV spikes > 50% from previous collection
        # This would require querying previous data from database
        # For now, skip this (can be added later if needed)

        return anomalies
