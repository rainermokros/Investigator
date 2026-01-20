"""
V5 Caretaker Bot - Configuration

Thresholds and rules for position monitoring and decision-making.

Decision Rules (Priority Order):
1. Catastrophe Protection - Market crash or IV explosion
2. Take Profit - UPL ≥ 80% (or 50% → close 50%)
3. Stop Loss - UPL ≤ -200% (or -50% if DTE<7)
4. Delta Risk - |net_delta| > 0.30 (IC) or >0.40 (spread)
5. IV Crush - IV drop >30% AND profit >20%
6. DTE Roll - 7-10 DTE (roll) or ≤5 DTE (force)
7. Gamma Risk - |gamma| >0.10 AND DTE<14
8. Time Exit - DTE ≤ 1

Usage:
    from v5.config.caretaker_config import CARETAKER_CONFIG
"""

# =============================================================================
# Caretaker Configuration
# =============================================================================

CARETAKER_CONFIG = {
    # -------------------------------------------------------------------------
    # Monitoring Intervals (seconds)
    # -------------------------------------------------------------------------
    # OPTIMIZED: Bracket orders handle fast market shocks (milliseconds)
    # Caretaker only needs to monitor gradual changes (delta creep, premium expansion, DTE)
    "check_interval_normal": 300,        # 5 minutes - Normal monitoring (was 30s)
    "check_interval_after_hours": 600,   # 10 minutes - Pre/after hours (was 5 min)

    # VIX monitoring (for logging/analysis only, not for interval adjustment)
    "log_vix": True,                     # Log VIX for analysis
    "vix_check_interval": 900,           # 15 minutes - Check VIX for logging only

    # -------------------------------------------------------------------------
    # Decision Rules
    # -------------------------------------------------------------------------
    "rules": {
        # Priority 1: Catastrophe Protection
        "catastrophe_protection": {
            "enabled": True,
            "underlying_1h_change_threshold": -0.03,  # -3% in 1 hour
            "iv_spike_threshold": 50,  # IV up 50%
            "action": "CLOSE",
            "urgency": "IMMEDIATE",
        },

        # Priority 2: Take Profit
        "take_profit": {
            "enabled": True,
            "target_percent": 80,  # Close 100% at 80% profit
            "partial_profit_percent": 50,  # Close 50% at 50% profit
            "partial_profit_close_ratio": 0.5,  # Close half of position
            "action": "CLOSE",
            "urgency": "NORMAL",
        },

        # Priority 3: Stop Loss
        "stop_loss": {
            "enabled": True,
            "max_loss_percent": -200,  # Close at -200% loss (2x premium)
            "accelerated_stop_dte": 7,  # Days to expiration
            "accelerated_stop_loss": -50,  # -50% loss if DTE < 7
            "action": "CLOSE",
            "urgency": "IMMEDIATE",
        },

        # Priority 4: Delta Risk
        "delta_risk": {
            "enabled": True,
            "iron_condor_delta_limit": 0.30,  # |net_delta| > 0.30 for IC
            "credit_spread_delta_limit": 0.40,  # |net_delta| > 0.40 for spreads
            "action": "CLOSE",
            "urgency": "HIGH",
        },

        # Priority 5: IV Crush
        "iv_crush": {
            "enabled": True,
            "iv_crush_threshold": -30,  # IV down >30%
            "min_profit_percent": 20,  # Only if profit >20%
            "action": "CLOSE",
            "urgency": "NORMAL",
        },

        # Priority 6: DTE Roll
        "dte_roll": {
            "enabled": True,
            "roll_window_start": 10,  # Start considering rolls at 10 DTE
            "roll_window_end": 7,  # Must roll by 7 DTE
            "force_roll_dte": 5,  # Force roll at 5 DTE
            "target_dte": 45,  # Target DTE for new position
            "action": "ROLL",
            "urgency": "HIGH",
        },

        # Priority 7: Gamma Risk
        "gamma_risk": {
            "enabled": True,
            "gamma_limit": 0.10,  # |gamma| > 0.10
            "dte_threshold": 14,  # Only if DTE < 14
            "action": "CLOSE",
            "urgency": "HIGH",
        },

        # Priority 8: Time Exit
        "time_exit": {
            "enabled": True,
            "force_exit_dte": 1,  # Close at 1 DTE
            "action": "CLOSE",
            "urgency": "IMMEDIATE",
        },
    },

    # -------------------------------------------------------------------------
    # Roll Parameters
    # -------------------------------------------------------------------------
    "roll": {
        "preserve_strategy": True,  # Keep same strategy type (IC -> IC)
        "target_dte": 45,  # Target DTE for new position
        "roll_credit_target": 0.10,  # Target $0.10 credit (minimum)
        "max_roll_debit": -0.20,  # Maximum debit allowed (-$0.20)
        "same_strikes": False,  # Adjust strikes based on current underlying price
        "strike_offset": 5,  # Strike offset from ATM (for IC wings)
    },

    # -------------------------------------------------------------------------
    # Order Execution
    # -------------------------------------------------------------------------
    "execution": {
        "order_type": "MKT",  # Market orders for closes
        "use_oca": True,  # Use OCA groups for rolls
        "retry_failed_orders": True,
        "max_order_retries": 3,
        "order_retry_delay": 5,  # Seconds between retries
    },

    # -------------------------------------------------------------------------
    # Risk Limits
    # -------------------------------------------------------------------------
    "risk_limits": {
        "max_positions": 10,  # Maximum open positions
        "max_total_delta": 5.0,  # Maximum portfolio delta
        "max_total_gamma": 2.0,  # Maximum portfolio gamma
        "max_daily_loss": -500,  # Stop trading if daily loss > -$500

        # Position-level delta limits (per strategy)
        "iron_condor_delta_limit": 0.30,  # |net_delta| > 0.30 for IC
        "credit_spread_delta_limit": 0.40,  # |net_delta| > 0.40 for spreads
    },

    # -------------------------------------------------------------------------
    # Logging and Monitoring
    # -------------------------------------------------------------------------
    "monitoring": {
        "log_all_snapshots": True,  # Log every snapshot to database
        "log_all_decisions": True,  # Log all decisions to database
        "alert_on_immediate": True,  # Alert on IMMEDIATE urgency decisions
        "log_ib_errors": True,
    },

    # -------------------------------------------------------------------------
    # Market Schedule (ET - Eastern Time)
    # -------------------------------------------------------------------------
    "schedule": {
        "market_open_hour": 9,
        "market_open_minute": 30,
        "market_close_hour": 16,
        "market_close_minute": 0,
        "startup_hour": 7,  # When crontab starts caretaker
        "startup_minute": 0,
    },

    # -------------------------------------------------------------------------
    # Underlying Monitoring (for catastrophe protection)
    # -------------------------------------------------------------------------
    "underlying": {
        "monitor_1h_change": True,  # Monitor 1-hour price change
        "monitor_iv_change": True,  # Monitor IV change
        "iv_window_minutes": 60,  # IV change lookback window
    },
}

# =============================================================================
# Strategy Type Constants
# =============================================================================

STRATEGY_TYPES = {
    "IRON_CONDOR": "IRON_CONDOR",
    "CALL_SPREAD": "CALL_SPREAD",
    "PUT_SPREAD": "PUT_SPREAD",
}

# =============================================================================
# Decision Types
# =============================================================================

DECISION_TYPES = {
    "HOLD": "HOLD",
    "CLOSE": "CLOSE",
    "ROLL": "ROLL",
}

# =============================================================================
# Decision Reasons
# =============================================================================

DECISION_REASONS = {
    # Catastrophe
    "MARKET_CRASH": "Underlying down >3% in 1hr",
    "IV_EXPLOSION": "IV spike >50%",

    # Take Profit
    "TP_HIT_80PCT": "Take profit at 80%",
    "TP_PARTIAL_50PCT": "Partial profit at 50% (close 50%)",

    # Stop Loss
    "SL_HIT_2X": "Stop loss at -200% (2x premium)",
    "SL_ACCELERATED": "Accelerated stop loss at -50% (DTE<7)",

    # Delta Risk
    "DELTA_RISK_IC": "Delta risk (|net_delta| > 0.30 for IC)",
    "DELTA_RISK_SPREAD": "Delta risk (|net_delta| > 0.40 for spread)",

    # IV Crush
    "IV_CRUSH": "IV crush (>30% drop, profit >20%)",

    # DTE Roll
    "DTE_ROLL_WINDOW": "DTE roll window (7-10 DTE)",
    "DTE_FORCE_ROLL": "Force roll (≤5 DTE)",

    # Gamma Risk
    "GAMMA_RISK": "Gamma risk (|gamma| > 0.10, DTE<14)",

    # Time Exit
    "TIME_EXIT": "Time exit (DTE ≤ 1)",
}

# =============================================================================
# Urgency Levels
# =============================================================================

URGENCY_LEVELS = {
    "IMMEDIATE": 1,  # Execute immediately (catastrophe, stop loss, time exit)
    "HIGH": 2,  # Execute soon (delta risk, DTE roll, gamma risk)
    "NORMAL": 3,  # Execute at next opportunity (take profit, IV crush)
}

# =============================================================================
# Leg Actions
# =============================================================================

LEG_ACTIONS = {
    "BUY": "BUY",
    "SELL": "SELL",
}

# =============================================================================
# Option Rights
# =============================================================================

OPTION_RIGHTS = {
    "CALL": "CALL",
    "PUT": "PUT",
}

# =============================================================================
# Validation Functions
# =============================================================================

def validate_config(config: dict = None) -> bool:
    """
    Validate caretaker configuration.

    Args:
        config: Configuration dict (default: CARETAKER_CONFIG)

    Returns:
        True if valid

    Raises:
        ValueError: If configuration is invalid
    """
    if config is None:
        config = CARETAKER_CONFIG

    # Validate decision rules
    for rule_name, rule_config in config["rules"].items():
        if not rule_config.get("enabled", True):
            continue

        if "action" not in rule_config:
            raise ValueError(f"Rule {rule_name} missing action")

        if rule_config["action"] not in DECISION_TYPES.values():
            raise ValueError(f"Rule {rule_name} has invalid action: {rule_config['action']}")

        if "urgency" not in rule_config:
            raise ValueError(f"Rule {rule_name} missing urgency")

        if rule_config["urgency"] not in URGENCY_LEVELS:
            raise ValueError(f"Rule {rule_name} has invalid urgency: {rule_config['urgency']}")

    return True


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("V5 Caretaker Configuration")
    print("=" * 70)

    # Validate configuration
    try:
        validate_config()
        print("✓ Configuration is valid")
    except ValueError as e:
        print(f"✗ Configuration error: {e}")

    # Print decision rules
    print("\n--- Decision Rules ---")
    for rule_name, rule_config in CARETAKER_CONFIG["rules"].items():
        enabled = "✓" if rule_config["enabled"] else "✗"
        print(f"{enabled} {rule_name}: {rule_config['action']} (urgency={rule_config['urgency']})")

    print("\n--- Roll Parameters ---")
    for key, value in CARETAKER_CONFIG["roll"].items():
        print(f"  {key}: {value}")

    print("\n--- Monitoring Intervals ---")
    print(f"  Normal: {CARETAKER_CONFIG['check_interval_normal']}s")
    print(f"  High Vol: {CARETAKER_CONFIG['check_interval_high_vol']}s")
    print(f"  After Hours: {CARETAKER_CONFIG['check_interval_after_hours']}s")
