"""
V4 Logging Setup

Provides structured logging configuration for the trading bot.
Supports multiple log levels, file handlers, and formatters.

Usage:
    from v4.utils.logging_setup import setup_logging, get_logger

    # Setup logging
    setup_logging(log_level='INFO')

    # Get logger
    logger = get_logger(__name__)
    logger.info("Application started")
"""

import logging
import sys
from pathlib import Path
from typing import Optional
from datetime import datetime
from v4.config.constants import Logging


def setup_logging(
    log_level: str = Logging.INFO,
    log_dir: str = Logging.LOG_DIR,
    log_file: Optional[str] = None,
    console_output: bool = True,
    format_string: Optional[str] = None,
) -> logging.Logger:
    """
    Setup structured logging for the application.

    Creates log directory if it doesn't exist.
    Configures file and console handlers with appropriate formatters.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files
        log_file: Specific log file name (defaults to timestamped file)
        console_output: Whether to output logs to console
        format_string: Custom format string for log messages

    Returns:
        Root logger instance

    Example:
        >>> setup_logging(log_level='DEBUG', log_dir='v4/logs')
        <RootLogger ...>
    """
    # Create log directory
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Default log file if not specified
    if log_file is None:
        timestamp = datetime.now().strftime('%Y%m%d')
        log_file = log_path / f"trading_bot_{timestamp}.log"
    else:
        log_file = log_path / log_file

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Clear existing handlers
    root_logger.handlers.clear()

    # Create formatter
    if format_string is None:
        format_string = Logging.FORMAT
    formatter = logging.Formatter(
        fmt=format_string,
        datefmt=Logging.DATE_FORMAT
    )

    # File handler
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # Error file handler
    error_log_file = log_path / "errors.log"
    error_handler = logging.FileHandler(error_log_file)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    root_logger.addHandler(error_handler)

    # Console handler
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    # Log startup message
    root_logger.info("="*70)
    root_logger.info("V4 Trading Bot Logging Started")
    root_logger.info(f"Log level: {log_level}")
    root_logger.info(f"Log file: {log_file}")
    root_logger.info("="*70)

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the specified name.

    Args:
        name: Logger name (typically __name__ of the module)

    Returns:
        Logger instance

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Module initialized")
    """
    return logging.getLogger(name)


def set_log_level(logger: logging.Logger, level: str) -> None:
    """
    Change the log level for a specific logger.

    Args:
        logger: Logger instance
        level: New log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)

    Example:
        >>> logger = get_logger(__name__)
        >>> set_log_level(logger, 'DEBUG')
    """
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))


class LoggingContext:
    """
    Context manager for temporary log level changes.

    Useful for suppressing verbose logging in specific blocks.

    Example:
        >>> logger = get_logger(__name__)
        >>> with LoggingContext(logger, 'ERROR'):
        ...     verbose_function()  # Only errors will be logged
    """

    def __init__(self, logger: logging.Logger, level: str):
        """
        Initialize logging context.

        Args:
            logger: Logger instance
            level: Temporary log level
        """
        self.logger = logger
        self.new_level = getattr(logging, level.upper(), logging.INFO)
        self.old_level = None

    def __enter__(self):
        """Save old level and set new level."""
        self.old_level = self.logger.level
        self.logger.setLevel(self.new_level)
        return self.logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Restore old level."""
        self.logger.setLevel(self.old_level)
        return False


def log_trade(logger: logging.Logger, trade_data: dict) -> None:
    """
    Log trade execution with structured format.

    Args:
        logger: Logger instance
        trade_data: Dictionary containing trade information

    Example:
        >>> trade = {'symbol': 'SPY', 'action': 'SELL_PUT', 'premium': 1.50}
        >>> log_trade(logger, trade)
    """
    logger.info(
        "TRADE: %(symbol)s %(action)s - "
        "Strike: %(strike)s, DTE: %(dte)s, "
        "Premium: $%(premium).2f",
        trade_data
    )


def log_error_with_context(
    logger: logging.Logger,
    error: Exception,
    context: dict,
    level: str = 'ERROR'
) -> None:
    """
    Log error with additional context information.

    Args:
        logger: Logger instance
        error: Exception that occurred
        context: Dictionary with context information
        level: Log level (default: ERROR)

    Example:
        >>> try:
        ...     risky_operation()
        ... except Exception as e:
        ...     log_error_with_context(logger, e, {'symbol': 'SPY', 'attempt': 1})
    """
    log_func = getattr(logger, level.lower(), logger.error)
    log_func(
        "Error: %(error_type)s - %(error_message)s | Context: %(context)s",
        {
            'error_type': type(error).__name__,
            'error_message': str(error),
            'context': str(context)
        },
        exc_info=True
    )
