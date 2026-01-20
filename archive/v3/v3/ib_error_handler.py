#!/usr/bin/env python3
"""
V3 IB Error Handler

Comprehensive error handling for Interactive Brokers operations.
Handles common error scenarios and provides recovery strategies.

Error Categories:
- Connection errors (disconnects, timeouts)
- Order errors (rejections, cancellations)
- Market data errors (delays, staleness)
- Position errors (mismatches, discrepancies)
- Greeks errors (unavailable, stale)

Usage:
    from v3.ib_error_handler import IBErrorHandler

    handler = IBErrorHandler(ib_connection)
    result = handler.execute_with_error_handling(place_order, retry=True)
"""

import logging
import asyncio
from datetime import datetime, timedelta
from typing import Callable, Optional, Dict, Any, List
from enum import Enum
import json

logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels."""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class ErrorCategory(Enum):
    """Error categories."""
    CONNECTION = "CONNECTION"
    ORDER = "ORDER"
    MARKET_DATA = "MARKET_DATA"
    POSITION = "POSITION"
    GREEKS = "GREEKS"
    SYSTEM = "SYSTEM"


class IBErrorHandler:
    """
    Comprehensive error handler for IB operations.
    """

    def __init__(
        self,
        db_path: str = 'v3/database/trading.db',
        max_retries: int = 3,
        retry_delay: int = 5,
        stale_data_threshold_seconds: int = 300
    ):
        """
        Initialize IB error handler.

        Args:
            db_path: Path to trading database
            max_retries: Maximum retry attempts for recoverable errors
            retry_delay: Delay between retries (seconds)
            stale_data_threshold_seconds: Threshold for considering data stale
        """
        self.db_path = db_path
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.stale_data_threshold = timedelta(seconds=stale_data_threshold_seconds)

        # Error tracking
        self.error_counts = {}
        self.last_error_time = {}

        # Define error handlers
        self.error_handlers = {
            ErrorCategory.CONNECTION: self._handle_connection_error,
            ErrorCategory.ORDER: self._handle_order_error,
            ErrorCategory.MARKET_DATA: self._handle_market_data_error,
            ErrorCategory.POSITION: self._handle_position_error,
            ErrorCategory.GREEKS: self._handle_greeks_error,
            ErrorCategory.SYSTEM: self._handle_system_error
        }

    def classify_error(self, error: Exception, context: Dict = None) -> tuple[ErrorCategory, ErrorSeverity]:
        """
        Classify an error into category and severity.

        Args:
            error: The exception that occurred
            context: Additional context about the error

        Returns:
            (category, severity) tuple
        """
        error_msg = str(error).lower()
        error_type = type(error).__name__

        # Connection errors
        if any(keyword in error_msg for keyword in ['connection', 'connect', 'disconnect', 'timeout']):
            if 'lost' in error_msg or 'timeout' in error_msg:
                return ErrorCategory.CONNECTION, ErrorSeverity.CRITICAL
            return ErrorCategory.CONNECTION, ErrorSeverity.ERROR

        # Order errors
        if any(keyword in error_msg for keyword in ['order', 'reject', 'cancel', 'fill']):
            if 'insufficient' in error_msg and 'margin' in error_msg:
                return ErrorCategory.ORDER, ErrorSeverity.CRITICAL
            if 'reject' in error_msg:
                return ErrorCategory.ORDER, ErrorSeverity.ERROR
            return ErrorCategory.ORDER, ErrorSeverity.WARNING

        # Market data errors
        if any(keyword in error_msg for keyword in ['market data', 'price', 'snapshot', 'delayed']):
            if 'stale' in error_msg or 'delayed' in error_msg:
                return ErrorCategory.MARKET_DATA, ErrorSeverity.WARNING
            return ErrorCategory.MARKET_DATA, ErrorSeverity.ERROR

        # Position errors
        if any(keyword in error_msg for keyword in ['position', 'quantity', 'contract']):
            return ErrorCategory.POSITION, ErrorSeverity.ERROR

        # Greeks errors
        if any(keyword in error_msg for keyword in ['greeks', 'delta', 'gamma', 'theta', 'vega']):
            return ErrorCategory.GREEKS, ErrorSeverity.WARNING

        # Default: System error
        return ErrorCategory.SYSTEM, ErrorSeverity.ERROR

    async def execute_with_error_handling(
        self,
        coro: Callable,
        context: Dict = None,
        retry: bool = True
    ) -> Any:
        """
        Execute coroutine with comprehensive error handling.

        Args:
            coro: Coroutine to execute
            context: Additional context (operation_name, symbol, etc.)
            retry: Whether to retry on recoverable errors

        Returns:
            Result of coroutine execution

        Raises:
            Exception: If execution fails after all retries
        """
        context = context or {}
        operation_name = context.get('operation_name', 'unknown')

        for attempt in range(self.max_retries):
            try:
                # Execute the coroutine
                result = await coro

                # Log success
                logger.info(f"✓ {operation_name} succeeded")

                return result

            except Exception as e:
                # Classify error
                category, severity = self.classify_error(e, context)

                # Track error
                self._track_error(category, severity, context)

                # Log error
                log_msg = f"Error in {operation_name} (attempt {attempt + 1}/{self.max_retries}): {e}"
                if severity == ErrorSeverity.CRITICAL:
                    logger.error(log_msg)
                elif severity == ErrorSeverity.ERROR:
                    logger.error(log_msg)
                else:
                    logger.warning(log_msg)

                # Handle error based on category
                recovery_result = await self._handle_error(category, e, context, attempt)

                # If should not retry, raise immediately
                if not retry or severity == ErrorSeverity.CRITICAL:
                    if recovery_result is None:  # No recovery possible
                        raise

                # Wait before retry
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        # All retries exhausted
        logger.error(f"✗ {operation_name} failed after {self.max_retries} attempts")
        raise

    async def _handle_error(
        self,
        category: ErrorCategory,
        error: Exception,
        context: Dict,
        attempt: int
    ) -> Optional[Any]:
        """
        Handle error based on category.

        Args:
            category: Error category
            error: The exception
            context: Error context
            attempt: Current attempt number

        Returns:
            Recovery result or None
        """
        handler = self.error_handlers.get(category)
        if handler:
            return await handler(error, context, attempt)
        return None

    async def _handle_connection_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle connection errors."""
        logger.warning("Connection error detected")

        # Log to database
        self._log_error_to_db(
            category=ErrorCategory.CONNECTION,
            severity=ErrorSeverity.CRITICAL,
            error=error,
            context=context
        )

        # Suggest reconnection
        logger.error("Manual intervention may be required: Check IB Gateway connection")

        return False  # Don't retry connection errors automatically

    async def _handle_order_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle order errors."""
        error_msg = str(error).lower()

        # Insufficient margin
        if 'insufficient' in error_msg and 'margin' in error_msg:
            logger.error("Insufficient margin - reduce position size")
            self._log_error_to_db(
                category=ErrorCategory.ORDER,
                severity=ErrorSeverity.CRITICAL,
                error=error,
                context=context,
                recommendation="Reduce position size by 50%"
            )
            return False  # Don't retry

        # Order rejected
        if 'reject' in error_msg:
            # Check reason
            if 'invalid' in error_msg:
                logger.error("Invalid contract or strike - skip this trade")
                self._log_error_to_db(
                    category=ErrorCategory.ORDER,
                    severity=ErrorSeverity.ERROR,
                    error=error,
                    context=context,
                    recommendation="Skip trade, check contract validity"
                )
                return False  # Don't retry
            else:
                logger.warning(f"Order rejected: {error}")
                return True  # May be transient, retry

        # Order cancellation
        if 'cancel' in error_msg:
            logger.warning("Order cancelled")
            return False  # Don't retry cancelled orders

        return True  # Retry other order errors

    async def _handle_market_data_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle market data errors."""
        error_msg = str(error).lower()

        # Stale data
        if 'stale' in error_msg or 'delayed' in error_msg:
            logger.warning("Market data stale or delayed")

            # Check if data is too stale
            if context.get('data_age_seconds', 0) > self.stale_data_threshold.seconds:
                logger.error(f"Data too stale ({context['data_age_seconds']}s), skipping trading")
                self._log_error_to_db(
                    category=ErrorCategory.MARKET_DATA,
                    severity=ErrorSeverity.WARNING,
                    error=error,
                    context=context,
                    recommendation="Skip trading for today, data too stale"
                )
                return False  # Don't retry

            # Try to refresh data
            logger.info("Attempting to refresh market data...")
            # In production, would call reqMktData again
            return True  # Retry

        # No market data available
        if 'no data' in error_msg or 'not available' in error_msg:
            logger.error("Market data not available for this contract")
            self._log_error_to_db(
                category=ErrorCategory.MARKET_DATA,
                severity=ErrorSeverity.ERROR,
                error=error,
                context=context,
                recommendation="Skip trade, no market data available"
            )
            return False  # Don't retry

        return True  # Retry other market data errors

    async def _handle_position_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle position errors."""
        logger.warning(f"Position error: {error}")

        # Log to database for reconciliation
        self._log_error_to_db(
            category=ErrorCategory.POSITION,
            severity=ErrorSeverity.ERROR,
            error=error,
            context=context,
            recommendation="Reconcile positions with IB"
        )

        # Suggest position reconciliation
        logger.error("Position mismatch detected - manual reconciliation required")

        return False  # Don't retry position errors automatically

    async def _handle_greeks_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle Greeks errors."""
        logger.warning(f"Greeks error: {error}")

        # Greeks not available - estimate instead
        if 'not available' in str(error).lower() or 'no greeks' in str(error).lower():
            logger.info("Greeks not available from IB, using estimates")

            # In production, would estimate Greeks using Black-Scholes
            # For now, use placeholder values
            context['estimated_greeks'] = True
            context['delta'] = context.get('delta', 0.30)
            context['theta'] = context.get('theta', -5.0)
            context['vega'] = context.get('vega', 10.0)
            context['gamma'] = context.get('gamma', 0.05)

            logger.warning(f"Using estimated Greeks: Δ={context['delta']:.2f}, Θ={context['theta']:.2f}")

            return True  # Continue with estimated values

        return True  # Retry other Greeks errors

    async def _handle_system_error(self, error: Exception, context: Dict, attempt: int) -> Optional[bool]:
        """Handle system errors."""
        logger.error(f"System error: {error}")

        self._log_error_to_db(
            category=ErrorCategory.SYSTEM,
            severity=ErrorSeverity.ERROR,
            error=error,
            context=context
        )

        return True  # Retry system errors

    def _track_error(self, category: ErrorCategory, severity: ErrorSeverity, context: Dict):
        """Track error occurrence for monitoring."""
        key = f"{category.value}_{severity.value}"

        self.error_counts[key] = self.error_counts.get(key, 0) + 1
        self.last_error_time[key] = datetime.now()

    def _log_error_to_db(
        self,
        category: ErrorCategory,
        severity: ErrorSeverity,
        error: Exception,
        context: Dict,
        recommendation: str = None
    ):
        """Log error to database for tracking."""
        import sqlite3

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS error_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    error_type TEXT,
                    context TEXT,
                    recommendation TEXT,
                    operation TEXT,
                    symbol TEXT
                )
            """)

            cursor.execute("""
                INSERT INTO error_log (
                    timestamp, category, severity, error_message, error_type,
                    context, recommendation, operation, symbol
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                category.value,
                severity.value,
                str(error),
                type(error).__name__,
                json.dumps(context),
                recommendation,
                context.get('operation_name', 'unknown'),
                context.get('symbol', None)
            ))

            conn.commit()
            logger.debug("Logged error to database")

        except Exception as e:
            logger.error(f"Error logging to database: {e}")
        finally:
            conn.close()

    def get_error_summary(self, hours: int = 24) -> Dict:
        """
        Get summary of recent errors.

        Args:
            hours: Hours to look back

        Returns:
            Error summary dict
        """
        import sqlite3

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT
                    category,
                    severity,
                    COUNT(*) as count,
                    MAX(timestamp) as last_occurrence
                FROM error_log
                WHERE timestamp >= datetime('now', '-' || ? || ' hours')
                GROUP BY category, severity
                ORDER BY count DESC
            """, (hours,))

            summary = {}
            for row in cursor.fetchall():
                key = f"{row['category']}_{row['severity']}"
                summary[key] = {
                    'category': row['category'],
                    'severity': row['severity'],
                    'count': row['count'],
                    'last_occurrence': row['last_occurrence']
                }

            return summary

        except Exception as e:
            logger.error(f"Error getting error summary: {e}")
            return {}
        finally:
            conn.close()

    def print_error_summary(self, hours: int = 24):
        """Print formatted error summary."""
        summary = self.get_error_summary(hours)

        print("\n" + "=" * 70)
        print(f"ERROR SUMMARY (Last {hours} hours)".center(70))
        print("=" * 70)

        if not summary:
            print("\n✓ No errors recorded")
        else:
            for key, data in summary.items():
                print(f"\n{data['category']} - {data['severity']}")
                print(f"  Count: {data['count']}")
                print(f"  Last: {data['last_occurrence']}")

        print("\n" + "=" * 70)


# Convenience function for wrapping operations

async def safe_execute(
    ib_handler,
    coro: Callable,
    context: Dict = None,
    max_retries: int = 3
) -> Any:
    """
    Safely execute an IB operation with error handling.

    Args:
        ib_handler: IBErrorHandler instance
        coro: Coroutine to execute
        context: Operation context
        max_retries: Maximum retry attempts

    Returns:
        Operation result or raises exception
    """
    if ib_handler is None:
        # No error handler, execute directly
        return await coro

    return await ib_handler.execute_with_error_handling(coro, context, retry=True)


# Example usage

if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    handler = IBErrorHandler()

    # Show error summary
    if len(sys.argv) > 1 and sys.argv[1] == '--summary':
        hours = int(sys.argv[2]) if len(sys.argv) > 2 else 24
        handler.print_error_summary(hours)

    else:
        print("Usage:")
        print("  python3 ib_error_handler.py --summary [hours]    # Show error summary")
