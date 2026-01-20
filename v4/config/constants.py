"""
V4 Configuration Constants

All hardcoded values extracted from V3, organized by category.
These constants provide a single source of truth for configuration values.

Usage:
    from v4.config.constants import IB, TRADING, RISK, STRATEGY
"""

# ============================================================================
# IB Connection Constants
# ============================================================================

class IBConnection:
    """Interactive Brokers connection parameters."""

    # Ports
    PAPER_PORT: int = 4002  # Paper trading port
    LIVE_PORT: int = 7497   # Live trading port

    # Connection
    DEFAULT_HOST: str = "127.0.0.1"
    DEFAULT_CLIENT_ID: int = 1
    CONNECT_TIMEOUT: int = 30  # seconds
    RECONNECT_DELAY: int = 5   # seconds
    MAX_RECONNECT_ATTEMPTS: int = 3

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_SECOND: float = 5.0  # For historical data
    RATE_LIMIT_BURST_CAPACITY: int = 10
    RATE_LIMIT_AUTO_ADJUST: bool = True


# ============================================================================
# Trading Hours
# ============================================================================

class TradingHours:
    """Market trading hours (Eastern Time)."""

    MARKET_OPEN_HOUR: int = 9
    MARKET_OPEN_MINUTE: int = 30
    MARKET_CLOSE_HOUR: int = 16
    MARKET_CLOSE_MINUTE: int = 0

    # Data update schedule
    DATA_UPDATE_HOUR: int = 8
    DATA_UPDATE_MINUTE: int = 30

    # Prediction schedule
    PREDICTION_HOUR: int = 8
    PREDICTION_MINUTE: int = 35


# ============================================================================
# Trading Constants
# ============================================================================

class Trading:
    """General trading parameters."""

    # Account
    CAPITAL_PER_TRADE: float = 1000.0
    MAX_POSITIONS: int = 3
    MAX_DAILY_TRADES: int = 1  # Learning mode: 3

    # Timeouts
    ORDER_TIMEOUT: int = 300   # seconds (5 minutes)
    UPDATE_TIMEOUT: int = 300  # seconds
    SNAPSHOT_TIMEOUT: int = 30  # seconds

    # Retry settings
    MAX_ORDER_RETRIES: int = 3
    ORDER_RETRY_DELAY: int = 5  # seconds


# ============================================================================
# Risk Management Constants
# ============================================================================

class RiskLimits:
    """Risk management limits."""

    # Take profit and stop loss
    TP_PERCENT: float = 85.0   # Take profit at 85% of max profit
    SL_MULTIPLIER: float = 1.8  # Stop loss at 1.8x credit received
    SL_DELTA: float = 0.25     # Stop loss if delta exceeds 0.25

    # Position limits
    MAX_TOTAL_DELTA: float = 15.0
    MAX_TOTAL_THETA: float = 5.0
    MAX_TOTAL_VEGA: float = 10.0

    # Correlation
    MAX_CORRELATED_POSITIONS: int = 2
    CORRELATION_THRESHOLD: float = 0.7

    # Assignment risk
    ASSIGNMENT_WARNING_DAYS: int = 5  # Warn on assignment within 5 days


# ============================================================================
# Strategy Constants
# ============================================================================

class StrategyParams:
    """Strategy-specific parameters."""

    # DTE (Days to Expiration) targets
    DTE_TARGET: int = 45
    DTE_MIN: int = 40
    DTE_MAX: int = 50
    DTE_EXIT: int = 21  # Exit when DTE <= 21

    # Learning mode DTE range (extended)
    DTE_LEARNING_MIN: int = 35
    DTE_LEARNING_MAX: int = 60

    # Strike selection
    DELTA_TARGET: float = 0.30  # Target 30 delta for short puts
    DELTA_TOLERANCE: float = 0.05

    # Probability thresholds
    PROB_STRONG_UP: float = 0.70
    PROB_WEAK_UP: float = 0.60
    PROB_SIDEWAYS_HIGH: float = 0.60
    PROB_SIDEWAYS_LOW: float = 0.40
    PROB_WEAK_DOWN: float = 0.40
    PROB_STRONG_DOWN: float = 0.30

    # Learning mode thresholds
    PROB_LEARNING_MIN: float = 0.35

    # Delta-based strike selection (Phase 6.2-01)
    USE_DELTA_SELECTION: bool = True
    DELTA_TARGET_IRON_CONDOR: float = 0.15  # 15 delta for IC short strikes
    DELTA_TARGET_VERTICALS: float = 0.20    # 20 delta for vertical spreads

    # IV rank filter (Phase 6.2-01)
    USE_IV_RANK_FILTER: bool = True
    IV_RANK_THRESHOLD: float = 20.0         # Minimum IV rank to trade (%)
    IV_RANK_MIN_HISTORY: int = 20           # Days of history required
    IV_RANK_LOOKBACK_DAYS: int = 252        # 1 year lookback for IV history


# ============================================================================
# Database Constants
# ============================================================================

class DatabasePaths:
    """Database file paths (relative to project root)."""

    # Central database (new consolidated location)
    SENTIMENT_DB: str = "db/sentiment_data.db"

    # V3 databases (for migration, deprecated)
    V3_FEATURES_DB: str = "data/option_features.db"
    V3_TRADES_DB: str = "data/trades.db"
    V3_POSITIONS_DB: str = "data/positions.db"

    # V4 databases (deprecated - use SENTIMENT_DB instead)
    V4_FEATURES_DB: str = "v4/data/features.db"
    V4_TRADES_DB: str = "v4/data/trades.db"
    V4_POSITIONS_DB: str = "v4/data/positions.db"
    V4_BACKTEST_DB: str = "v4/data/backtest.db"
    V4_ENTRY_DATA_DB: str = "v4/data/entry_data.db"  # Migrated to SENTIMENT_DB


# ============================================================================
# Model Paths
# ============================================================================

class ModelPaths:
    """ML model file paths (relative to project root)."""

    # V3 models
    V3_SPY_MODEL: str = "models/binary_model_spy_final.pkl"
    V3_QQQ_MODEL: str = "models/binary_model_qqq_final.pkl"
    V3_IWM_MODEL: str = "models/binary_model_iwm_final.pkl"

    # V4 models
    V4_MODELS_DIR: str = "v4/models"
    V4_SPY_MODEL: str = "v4/models/spy_binary_model.pkl"
    V4_QQQ_MODEL: str = "v4/models/qqq_binary_model.pkl"
    V4_IWM_MODEL: str = "v4/models/iwm_binary_model.pkl"

    # Feature metadata
    V4_FEATURE_METADATA: str = "v4/models/feature_metadata.json"


# ============================================================================
# Symbol Constants
# ============================================================================

class Symbols:
    """Trading symbols and contracts."""

    # Underlying assets
    SPY: str = "SPY"
    QQQ: str = "QQQ"
    IWM: str = "IWM"

    # Exchanges
    EXCHANGE: str = "SMART"
    CURRENCY: str = "USD"

    # Contract types
    CALL: str = "C"
    PUT: str = "P"

    # Right values (IB API)
    RIGHT_CALL: str = "CALL"
    RIGHT_PUT: str = "PUT"


# ============================================================================
# Paper Trading Modes
# ============================================================================

class PaperTradingModes:
    """Paper trading mode constants."""

    MODE_LEARNING: str = "learning"
    MODE_VALIDATION: str = "validation"

    # Learning mode overrides
    LEARNING_MAX_TRADES: int = 3
    LEARNING_MIN_PROB: float = 0.35
    LEARNING_EXTENDED_DTE: bool = True
    LEARNING_TRADE_WEAK_ZONES: bool = True
    LEARNING_FORCE_CORRELATION: bool = True
    LEARNING_ALLOW_OVERLOAD: bool = True


# ============================================================================
# Logging Constants
# ============================================================================

class Logging:
    """Logging configuration."""

    # Log levels
    DEBUG: str = "DEBUG"
    INFO: str = "INFO"
    WARNING: str = "WARNING"
    ERROR: str = "ERROR"
    CRITICAL: str = "CRITICAL"

    # Log format
    FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"

    # Log paths
    LOG_DIR: str = "v4/logs"
    MAIN_LOG: str = "v4/logs/trading_bot.log"
    ERROR_LOG: str = "v4/logs/errors.log"
    TRADE_LOG: str = "v4/logs/trades.log"


# ============================================================================
# Environment Constants
# ============================================================================

class Environment:
    """Environment configuration."""

    DEV: str = "development"
    PROD: str = "production"
    TEST: str = "testing"

    # Environment variable names
    ENV_VAR: str = "TRADING_BOT_ENV"
    IB_HOST_VAR: str = "IB_GATEWAY_HOST"
    IB_PORT_VAR: str = "IB_GATEWAY_PORT"
    IB_CLIENT_ID_VAR: str = "IB_CLIENT_ID"


# ============================================================================
# API Constants
# ============================================================================

class API:
    """External API parameters."""

    # Request timeouts
    REQUEST_TIMEOUT: int = 30  # seconds
    MAX_RETRIES: int = 3
    RETRY_DELAY: float = 1.0  # seconds

    # Rate limiting
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD: int = 60  # seconds


# ============================================================================
# Convenience exports
# ============================================================================

# Backwards compatibility aliases
IB = IBConnection
HOURS = TradingHours
RISK = RiskLimits
STRATEGY = StrategyParams
DB_PATHS = DatabasePaths
MODEL_PATHS = ModelPaths
SYMBOLS = Symbols
MODES = PaperTradingModes
LOGGING = Logging
ENV = Environment
