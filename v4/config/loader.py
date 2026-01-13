"""
V4 Configuration Loader

Handles loading configuration from YAML files and environment variables.
Provides type-safe configuration access with fallback to constants.

Usage:
    from v4.config.loader import load_config
    config = load_config()
    print(config.ib.port)
"""

import os
import yaml
from pathlib import Path
from typing import Any, Dict, Optional, Type, TypeVar
from dataclasses import dataclass, field

from v4.config.constants import (
    IBConnection,
    TradingHours,
    Trading,
    RiskLimits,
    StrategyParams,
    DatabasePaths,
    ModelPaths,
    Symbols,
    PaperTradingModes,
    Logging,
    Environment,
)


T = TypeVar('T')


# ============================================================================
# Configuration Data Classes
# ============================================================================

@dataclass
class IBConfig:
    """IB connection configuration."""

    host: str = IBConnection.DEFAULT_HOST
    port: int = IBConnection.PAPER_PORT
    client_id: int = IBConnection.DEFAULT_CLIENT_ID
    connect_timeout: int = IBConnection.CONNECT_TIMEOUT
    reconnect_delay: int = IBConnection.RECONNECT_DELAY
    max_reconnect_attempts: int = IBConnection.MAX_RECONNECT_ATTEMPTS

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'IBConfig':
        """Create IBConfig from dictionary."""
        return cls(
            host=data.get('host', IBConnection.DEFAULT_HOST),
            port=data.get('port', IBConnection.PAPER_PORT),
            client_id=data.get('client_id', IBConnection.DEFAULT_CLIENT_ID),
            connect_timeout=data.get('connect_timeout', IBConnection.CONNECT_TIMEOUT),
            reconnect_delay=data.get('reconnect_delay', IBConnection.RECONNECT_DELAY),
            max_reconnect_attempts=data.get('max_reconnect_attempts', IBConnection.MAX_RECONNECT_ATTEMPTS),
        )


@dataclass
class RateLimitConfig:
    """Rate limiting configuration."""

    enabled: bool = IBConnection.RATE_LIMIT_ENABLED
    requests_per_second: float = IBConnection.RATE_LIMIT_REQUESTS_PER_SECOND
    burst_capacity: int = IBConnection.RATE_LIMIT_BURST_CAPACITY
    auto_adjust: bool = IBConnection.RATE_LIMIT_AUTO_ADJUST

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RateLimitConfig':
        """Create RateLimitConfig from dictionary."""
        return cls(
            enabled=data.get('enabled', IBConnection.RATE_LIMIT_ENABLED),
            requests_per_second=data.get('requests_per_second', IBConnection.RATE_LIMIT_REQUESTS_PER_SECOND),
            burst_capacity=data.get('burst_capacity', IBConnection.RATE_LIMIT_BURST_CAPACITY),
            auto_adjust=data.get('auto_adjust', IBConnection.RATE_LIMIT_AUTO_ADJUST),
        )


@dataclass
class TradingConfig:
    """Trading parameters configuration."""

    account: str = "DU3890167"  # Paper trading account
    capital_per_trade: float = Trading.CAPITAL_PER_TRADE
    max_positions: int = Trading.MAX_POSITIONS
    max_daily_trades: int = Trading.MAX_DAILY_TRADES
    order_timeout: int = Trading.ORDER_TIMEOUT
    update_timeout: int = Trading.UPDATE_TIMEOUT
    snapshot_timeout: int = Trading.SNAPSHOT_TIMEOUT
    max_order_retries: int = Trading.MAX_ORDER_RETRIES
    order_retry_delay: int = Trading.ORDER_RETRY_DELAY

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradingConfig':
        """Create TradingConfig from dictionary."""
        return cls(
            account=data.get('account', 'DU3890167'),
            capital_per_trade=data.get('capital_per_trade', Trading.CAPITAL_PER_TRADE),
            max_positions=data.get('max_positions', Trading.MAX_POSITIONS),
            max_daily_trades=data.get('max_daily_trades', Trading.MAX_DAILY_TRADES),
            order_timeout=data.get('order_timeout', Trading.ORDER_TIMEOUT),
            update_timeout=data.get('update_timeout', Trading.UPDATE_TIMEOUT),
            snapshot_timeout=data.get('snapshot_timeout', Trading.SNAPSHOT_TIMEOUT),
            max_order_retries=data.get('max_order_retries', Trading.MAX_ORDER_RETRIES),
            order_retry_delay=data.get('order_retry_delay', Trading.ORDER_RETRY_DELAY),
        )


@dataclass
class RiskConfig:
    """Risk management configuration."""

    tp_percent: float = RiskLimits.TP_PERCENT
    sl_multiplier: float = RiskLimits.SL_MULTIPLIER
    sl_delta: float = RiskLimits.SL_DELTA
    max_total_delta: float = RiskLimits.MAX_TOTAL_DELTA
    max_total_theta: float = RiskLimits.MAX_TOTAL_THETA
    max_total_vega: float = RiskLimits.MAX_TOTAL_VEGA
    max_correlated_positions: int = RiskLimits.MAX_CORRELATED_POSITIONS
    correlation_threshold: float = RiskLimits.CORRELATION_THRESHOLD
    assignment_warning_days: int = RiskLimits.ASSIGNMENT_WARNING_DAYS

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RiskConfig':
        """Create RiskConfig from dictionary."""
        return cls(
            tp_percent=data.get('tp_percent', RiskLimits.TP_PERCENT),
            sl_multiplier=data.get('sl_multiplier', RiskLimits.SL_MULTIPLIER),
            sl_delta=data.get('sl_delta', RiskLimits.SL_DELTA),
            max_total_delta=data.get('max_total_delta', RiskLimits.MAX_TOTAL_DELTA),
            max_total_theta=data.get('max_total_theta', RiskLimits.MAX_TOTAL_THETA),
            max_total_vega=data.get('max_total_vega', RiskLimits.MAX_TOTAL_VEGA),
            max_correlated_positions=data.get('max_correlated_positions', RiskLimits.MAX_CORRELATED_POSITIONS),
            correlation_threshold=data.get('correlation_threshold', RiskLimits.CORRELATION_THRESHOLD),
            assignment_warning_days=data.get('assignment_warning_days', RiskLimits.ASSIGNMENT_WARNING_DAYS),
        )


@dataclass
class StrategyConfig:
    """Strategy parameters configuration."""

    dte_target: int = StrategyParams.DTE_TARGET
    dte_min: int = StrategyParams.DTE_MIN
    dte_max: int = StrategyParams.DTE_MAX
    dte_exit: int = StrategyParams.DTE_EXIT
    delta_target: float = StrategyParams.DELTA_TARGET
    delta_tolerance: float = StrategyParams.DELTA_TOLERANCE
    min_probability_threshold: float = StrategyParams.PROB_STRONG_UP

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StrategyConfig':
        """Create StrategyConfig from dictionary."""
        return cls(
            dte_target=data.get('dte_target', StrategyParams.DTE_TARGET),
            dte_min=data.get('dte_min', StrategyParams.DTE_MIN),
            dte_max=data.get('dte_max', StrategyParams.DTE_MAX),
            dte_exit=data.get('dte_exit', StrategyParams.DTE_EXIT),
            delta_target=data.get('delta_target', StrategyParams.DELTA_TARGET),
            delta_tolerance=data.get('delta_tolerance', StrategyParams.DELTA_TOLERANCE),
            min_probability_threshold=data.get('min_probability_threshold', StrategyParams.PROB_STRONG_UP),
        )


@dataclass
class PaperTradingConfig:
    """Paper trading mode configuration."""

    mode: str = PaperTradingModes.MODE_VALIDATION
    max_daily_trades: int = 1
    min_probability_threshold: float = StrategyParams.PROB_STRONG_UP
    trade_weak_zones: bool = False
    force_correlation_tests: bool = False
    allow_overloaded_positions: bool = False
    extended_dte_range: bool = False

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PaperTradingConfig':
        """Create PaperTradingConfig from dictionary."""
        mode = data.get('mode', PaperTradingModes.MODE_VALIDATION)
        is_learning = mode == PaperTradingModes.MODE_LEARNING

        return cls(
            mode=mode,
            max_daily_trades=data.get('max_daily_trades', 3 if is_learning else 1),
            min_probability_threshold=data.get('min_probability_threshold', 0.35 if is_learning else 0.70),
            trade_weak_zones=data.get('trade_weak_zones', is_learning),
            force_correlation_tests=data.get('force_correlation_tests', is_learning),
            allow_overloaded_positions=data.get('allow_overloaded_positions', is_learning),
            extended_dte_range=data.get('extended_dte_range', is_learning),
        )


@dataclass
class ScheduleConfig:
    """Trading schedule configuration."""

    data_update_hour: int = TradingHours.DATA_UPDATE_HOUR
    data_update_minute: int = TradingHours.DATA_UPDATE_MINUTE
    prediction_hour: int = TradingHours.PREDICTION_HOUR
    prediction_minute: int = TradingHours.PREDICTION_MINUTE

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ScheduleConfig':
        """Create ScheduleConfig from dictionary."""
        return cls(
            data_update_hour=data.get('data_update_hour', TradingHours.DATA_UPDATE_HOUR),
            data_update_minute=data.get('data_update_minute', TradingHours.DATA_UPDATE_MINUTE),
            prediction_hour=data.get('prediction_hour', TradingHours.PREDICTION_HOUR),
            prediction_minute=data.get('prediction_hour', TradingHours.PREDICTION_MINUTE),
        )


@dataclass
class DatabaseConfig:
    """Database paths configuration."""

    sentiment_db: str = DatabasePaths.SENTIMENT_DB
    features_db: str = DatabasePaths.V4_FEATURES_DB  # Deprecated, use sentiment_db
    trades_db: str = DatabasePaths.V4_TRADES_DB
    positions_db: str = DatabasePaths.V4_POSITIONS_DB
    backtest_db: str = DatabasePaths.V4_BACKTEST_DB

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DatabaseConfig':
        """Create DatabaseConfig from dictionary."""
        return cls(
            sentiment_db=data.get('sentiment_db', DatabasePaths.SENTIMENT_DB),
            features_db=data.get('features_db', DatabasePaths.V4_FEATURES_DB),
            trades_db=data.get('trades_db', DatabasePaths.V4_TRADES_DB),
            positions_db=data.get('positions_db', DatabasePaths.V4_POSITIONS_DB),
            backtest_db=data.get('backtest_db', DatabasePaths.V4_BACKTEST_DB),
        )


@dataclass
class LoggingConfig:
    """Logging configuration."""

    level: str = Logging.INFO
    log_dir: str = Logging.LOG_DIR
    main_log: str = Logging.MAIN_LOG
    error_log: str = Logging.ERROR_LOG
    trade_log: str = Logging.TRADE_LOG

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LoggingConfig':
        """Create LoggingConfig from dictionary."""
        return cls(
            level=data.get('level', Logging.INFO),
            log_dir=data.get('log_dir', Logging.LOG_DIR),
            main_log=data.get('main_log', Logging.MAIN_LOG),
            error_log=data.get('error_log', Logging.ERROR_LOG),
            trade_log=data.get('trade_log', Logging.TRADE_LOG),
        )


@dataclass
class ModelsConfig:
    """ML models configuration."""

    spy_model_path: str = ModelPaths.V4_SPY_MODEL
    qqq_model_path: str = ModelPaths.V4_QQQ_MODEL
    iwm_model_path: str = ModelPaths.V4_IWM_MODEL
    feature_metadata_path: str = ModelPaths.V4_FEATURE_METADATA

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ModelsConfig':
        """Create ModelsConfig from dictionary."""
        return cls(
            spy_model_path=data.get('spy_model_path', ModelPaths.V4_SPY_MODEL),
            qqq_model_path=data.get('qqq_model_path', ModelPaths.V4_QQQ_MODEL),
            iwm_model_path=data.get('iwm_model_path', ModelPaths.V4_IWM_MODEL),
            feature_metadata_path=data.get('feature_metadata_path', ModelPaths.V4_FEATURE_METADATA),
        )


@dataclass
class Config:
    """Main configuration class."""

    # Environment
    environment: str = Environment.DEV

    # Sub-configurations
    ib: IBConfig = field(default_factory=IBConfig)
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    paper_trading: PaperTradingConfig = field(default_factory=PaperTradingConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    models: ModelsConfig = field(default_factory=ModelsConfig)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Config':
        """Create Config from dictionary."""
        return cls(
            environment=data.get('environment', Environment.DEV),
            ib=IBConfig.from_dict(data.get('ib', {})),
            rate_limit=RateLimitConfig.from_dict(data.get('rate_limit', {})),
            trading=TradingConfig.from_dict(data.get('trading', {})),
            risk=RiskConfig.from_dict(data.get('risk', {})),
            strategy=StrategyConfig.from_dict(data.get('strategy', {})),
            paper_trading=PaperTradingConfig.from_dict(data.get('paper_trading', {})),
            schedule=ScheduleConfig.from_dict(data.get('schedule', {})),
            database=DatabaseConfig.from_dict(data.get('database', {})),
            logging=LoggingConfig.from_dict(data.get('logging', {})),
            models=ModelsConfig.from_dict(data.get('models', {})),
        )


# ============================================================================
# Configuration Loader Functions
# ============================================================================

def find_config_file() -> Optional[Path]:
    """
    Find configuration file in standard locations.

    Searches in order:
    1. v4/config/config.yaml (current directory)
    2. v4/config.yaml (current directory)
    3. ~/.trading_bot/config.yaml (home directory)
    4. /etc/trading_bot/config.yaml (system-wide)

    Returns:
        Path to config file if found, None otherwise
    """
    possible_paths = [
        Path("v4/config/config.yaml"),
        Path("v4/config.yaml"),
        Path.home() / ".trading_bot" / "config.yaml",
        Path("/etc/trading_bot/config.yaml"),
    ]

    for path in possible_paths:
        if path.exists():
            return path

    return None


def load_yaml_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Load configuration from YAML file.

    Args:
        config_path: Path to YAML config file. If None, searches standard locations.

    Returns:
        Dictionary containing configuration data

    Raises:
        FileNotFoundError: If config file not found
        yaml.YAMLError: If YAML parsing fails
    """
    if config_path is None:
        config_path = find_config_file()

    if config_path is None or not config_path.exists():
        # Return empty config if no file found
        return {}

    with open(config_path, 'r') as f:
        return yaml.safe_load(f) or {}


def load_env_config() -> Dict[str, Any]:
    """
    Load configuration from environment variables.

    Environment variables:
        TRADING_BOT_ENV: Environment (dev/prod/test)
        IB_GATEWAY_HOST: IB gateway host
        IB_GATEWAY_PORT: IB gateway port
        IB_CLIENT_ID: IB client ID

    Returns:
        Dictionary containing configuration data from environment
    """
    config = {}

    # Environment
    if env := os.getenv(Environment.ENV_VAR):
        config['environment'] = env

    # IB connection
    ib_config = {}
    if host := os.getenv(Environment.IB_HOST_VAR):
        ib_config['host'] = host
    if port := os.getenv(Environment.IB_PORT_VAR):
        ib_config['port'] = int(port)
    if client_id := os.getenv(Environment.IB_CLIENT_ID_VAR):
        ib_config['client_id'] = int(client_id)

    if ib_config:
        config['ib'] = ib_config

    return config


def merge_configs(*configs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge multiple configuration dictionaries.

    Later configs override earlier ones. Deep merges nested dictionaries.

    Args:
        *configs: Variable number of config dictionaries to merge

    Returns:
        Merged configuration dictionary
    """
    result = {}

    for config in configs:
        for key, value in config.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                # Deep merge nested dictionaries
                result[key] = merge_configs(result[key], value)
            else:
                # Override with new value
                result[key] = value

    return result


def load_config(
    config_path: Optional[Path] = None,
    *,
    use_env: bool = True,
    use_defaults: bool = True,
) -> Config:
    """
    Load complete configuration from multiple sources.

    Loading priority (later sources override earlier ones):
    1. Default constants (if use_defaults=True)
    2. YAML config file
    3. Environment variables (if use_env=True)

    Args:
        config_path: Path to YAML config file. If None, searches standard locations.
        use_env: Whether to load configuration from environment variables
        use_defaults: Whether to use default constants as fallback

    Returns:
        Config object with all configuration merged
    """
    # Start with empty config or defaults
    config_dict: Dict[str, Any] = {}

    # Load from YAML file
    yaml_config = load_yaml_config(config_path)
    config_dict = merge_configs(config_dict, yaml_config)

    # Load from environment variables
    if use_env:
        env_config = load_env_config()
        config_dict = merge_configs(config_dict, env_config)

    # Create Config object
    config = Config.from_dict(config_dict)

    # Override IB port based on environment if not explicitly set
    if config.environment == Environment.PROD and config.ib.port == IBConnection.PAPER_PORT:
        config.ib.port = IBConnection.LIVE_PORT

    return config


# ============================================================================
# Convenience Functions
# ============================================================================

def reload_config() -> Config:
    """
    Reload configuration from file.

    Useful for long-running processes that need to pick up config changes.

    Returns:
        New Config object
    """
    return load_config()


def get_config() -> Config:
    """
    Get singleton configuration instance.

    Loads config on first call, returns cached instance on subsequent calls.

    Returns:
        Config object
    """
    if not hasattr(get_config, '_instance'):
        get_config._instance = load_config()
    return get_config._instance
