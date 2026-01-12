"""
V4 Configuration Package

Provides centralized configuration management for the trading bot.

Usage:
    from v4.config import load_config, get_config, Config

    # Load configuration
    config = load_config()

    # Or use singleton
    config = get_config()

    # Access configuration values
    ib_port = config.ib.port
    max_positions = config.trading.max_positions
"""

from v4.config.loader import (
    # Configuration classes
    Config,
    IBConfig,
    TradingConfig,
    RiskConfig,
    StrategyConfig,
    PaperTradingConfig,
    ScheduleConfig,
    DatabaseConfig,
    LoggingConfig,
    ModelsConfig,
    # Loader functions
    load_config,
    get_config,
    reload_config,
    find_config_file,
    load_yaml_config,
    load_env_config,
    merge_configs,
)

from v4.config.constants import (
    # Connection constants
    IBConnection,
    # Trading hours
    TradingHours,
    # Trading parameters
    Trading,
    # Risk limits
    RiskLimits,
    # Strategy parameters
    StrategyParams,
    # Database paths
    DatabasePaths,
    # Model paths
    ModelPaths,
    # Symbols
    Symbols,
    # Paper trading modes
    PaperTradingModes,
    # Logging
    Logging,
    # Environment
    Environment,
    # API
    API,
    # Backwards compatibility aliases
    IB,
    HOURS,
    RISK,
    STRATEGY,
    DB_PATHS,
    MODEL_PATHS,
    SYMBOLS,
    MODES,
    LOGGING,
    ENV,
)

__all__ = [
    # Main exports
    "Config",
    "load_config",
    "get_config",
    "reload_config",
    "find_config_file",
    # Sub-config classes
    "IBConfig",
    "TradingConfig",
    "RiskConfig",
    "StrategyConfig",
    "PaperTradingConfig",
    "ScheduleConfig",
    "DatabaseConfig",
    "LoggingConfig",
    "ModelsConfig",
    # Constants - Connection
    "IBConnection",
    "IB",
    # Constants - Trading hours
    "TradingHours",
    "HOURS",
    # Constants - Trading
    "Trading",
    # Constants - Risk
    "RiskLimits",
    "RISK",
    # Constants - Strategy
    "StrategyParams",
    "STRATEGY",
    # Constants - Paths
    "DatabasePaths",
    "DB_PATHS",
    "ModelPaths",
    "MODEL_PATHS",
    # Constants - Symbols
    "Symbols",
    "SYMBOLS",
    # Constants - Modes
    "PaperTradingModes",
    "MODES",
    # Constants - Logging
    "Logging",
    "LOGGING",
    # Constants - Environment
    "Environment",
    "ENV",
    # Constants - API
    "API",
]

# Version
__version__ = "4.0.0"
