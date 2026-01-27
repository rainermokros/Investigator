# Archived Code

**Archive Date:** 2026-01-19
**Last Updated:** 2026-01-27 (Archived v4 and v5 after v6 completion)

## What's Archived Here

This directory contains deprecated and legacy code that is no longer maintained or used in production. These files are kept for historical reference but should not be used in active development.

---

## v2/ - Legacy Trading Bot (Deprecated)

**Status:** ❌ DO NOT USE - Superseded by v3, then v4

**Description:** Second iteration of the trading bot with basic paper trading and binary option strategies.

**Key Files:**
- `analyze_paper_trades.py` - Paper trading analysis
- `backtest_dte_impact.py` - DTE backtesting
- `create_binary_targets.py` - Target generation
- `daily_monitor*.py` - Daily monitoring scripts
- `train_xgboost_*.py` - XGBoost model training

**Reason for Deprecation:**
- Limited feature set compared to v3/v4
- No clean architecture
- Superseded by v3 (which was later superseded by v4)

**Migration Path:** Use v4 for all trading operations

---

## v3/ - Intermediate Version (Deprecated)

**Status:** ❌ DO NOT USE - Superseded by v4

**Description:** Third iteration with basic ML integration and improved monitoring.

**Key Files:**
- `assignment_risk_monitor.py` - Assignment risk monitoring
- `backtester.py` - Backtesting engine
- `combo_executor.py` - Combo strategy execution
- `correlation_manager.py` - Correlation analysis
- `dashboard.py` - Basic monitoring dashboard
- `src/` - Core v3 source code

**Reason for Deprecation:**
- Improved architecture but still not clean separation
- ML integration not production-ready
- Superseded by v4's clean architecture

**Migration Path:** Use v4 for all trading operations

---

## v4/ - ML-Enhanced Trading System (Deprecated)

**Status:** ❌ DO NOT USE - Superseded by v6

**Description:** Fourth iteration with comprehensive ML pipeline, dashboard, strategy execution, and risk management. The most complex and feature-rich version before v6 clean slate.

**Key Components:**
- **ML Pipeline:** Feature engineering, model training, production inference
- **Strategies:** Iron Condors, vertical spreads, wheel strategy with custom builders
- **Execution:** IB order manager with OCA groups, bracket orders, retry logic
- **Dashboard:** Streamlit-based monitoring with real-time updates
- **Risk:** Portfolio limits, circuit breakers, trailing stops
- **Data:** Delta Lake integration for positions and market data

**Architecture Highlights:**
- `caretaker/` - Main decision engine and orchestration
- `execution/` - IB order execution with advanced patterns
- `strategies/` - Strategy builders and routing
- `ml/` - Complete ML pipeline (training → inference → monitoring)
- `dashboard/` - Multi-page monitoring dashboard
- `data/` - Market data, option chains, portfolio tracking
- `scripts/` - Daily operations and utilities

**Key Files:**
- `run_trading_bot.py` - Main entry point
- `caretaker/decision_engine.py` - Priority-based rule evaluation
- `execution/order_manager.py` - IB order execution
- `ml/run_production_pipeline.py` - End-to-end ML pipeline
- `dashboard/app.py` - Monitoring dashboard

**Reason for Deprecation:**
- Complex architecture with tight coupling
- ML features not fully validated in production
- Mix of patterns from different evolution phases
- v6 provides clean slate with proven v5 patterns

**Migration Path:** Use v6 for all trading operations

**Preserved Patterns:**
- Delta Lake persistence (adopted in v6)
- Hybrid position streaming (adopted in v6)
- Decision engine rules (refined in v6)
- Risk management controls (enhanced in v6)

---

## v5/ - Caretaker System (Deprecated)

**Status:** ❌ DO NOT USE - Superseded by v6

**Description:** Fifth iteration focused on simplicity and reliability. Caretaker-based system with Delta Lake data lakehouse, hybrid position synchronization, and proven production patterns.

**Key Components:**
- **Caretaker Bot:** Autonomous decision engine with 12 priority-based rules
- **Position Sync:** Hybrid streaming (active positions) + queue (non-active)
- **Data Lake:** Delta Lake for ACID transactions and time-travel analytics
- **IB Integration:** Proven ib_async patterns with auto-reconnect
- **Monitoring:** VIX streaming, portfolio fetching, position synchronization

**Architecture Highlights:**
- `caretaker/` - Core decision engine and orchestration
- `data/lake/` - Delta Lake tables (positions, legs, snapshots, executions)
- `scripts/` - Daily snapshots, rule-based entry, caretaker runner
- `strategies/` - Strategy builders with Iron Condor support
- `.planning/` - Complete project documentation

**Key Files:**
- `scripts/run_caretaker.py` - Main caretaker orchestration
- `caretaker/decision_engine.py` - 12 priority-based rules
- `caretaker/ib_data_fetcher.py` - Market data and option chain fetching
- `scripts/fetch_daily_option_snapshots.py` - Daily data collection
- `scripts/daily_rule_based_entry.py` - Strategy entry logic

**Reason for Deprecation:**
- Incomplete feature set (no ML integration yet)
- Dashboard improvements needed (addressed in v6)
- Want comprehensive testing framework (added in v6)
- v6 incorporates all v5 patterns with full production readiness

**Migration Path:** Use v6 for all trading operations

**Proven Patterns Adopted by v6:**
- Delta Lake data lakehouse architecture
- Hybrid position synchronization (streaming + queue)
- Strategy Registry for slot management
- Caretaker decision engine patterns
- IB connection management with auto-reconnect

---

## legacy_scripts/ - Orphaned Root Scripts (Deprecated)

**Status:** ❌ DO NOT USE - Experimental or superseded

**Count:** 62 Python scripts

**Description:** Collection of experimental, one-off, and development scripts from various phases of project development. These were created at the project root and never properly organized.

### Categories

**Feature Engineering:**
- `calculate_targets.py`
- `create_pca_features*.py`
- `create_wheel_targets.py`
- `analyze_features.py`
- `analyze_column_completeness.py`

**Model Training:**
- `train_cnn_attention.py`
- `train_fnn_with_autoencoder.py`
- `train_fnn_with_pca.py`
- `train_lgbm_with_pca.py`
- `train_multi_branch*.py`
- `tune_lgbm_full_features.py`
- `tune_lgbm_with_pca.py`

**Data Processing:**
- `dataprep.py`
- `database.py`
- `prepare_model_data.py`
- `pipeline.py`
- `merge_wheel_targets.py`
- `target_generation.py`

**Strategy Development:**
- `wheel_strategy.py`
- `wheel_cluster_strategy.py`
- `paper_trading_wheel.py`
- `ibkr_paper_trading.py`

**Clustering/Analysis:**
- `hdbscan_clustering.py`
- `hdbscan_wheel_clustering.py`
- `find_optimal_pca_components.py`
- `feature_analyzer.py`

**Utility/Testing:**
- `test.py`
- `example.py`
- `predict.py`
- `load.py`

**Daily Operations (Legacy):**
- `monday_paper_trade.py`
- `monday_startup_ibkr.py`
- `monday_startup_v2.py`
- `monday_complete_routine.py`
- `daily_monitoring.py`

**Reason for Deprecation:**
- Scripts run from project root (no organization)
- No clear purpose or documentation
- Superseded by organized v4/scripts/ and v5/scripts/
- Many were experimental or one-off scripts

**Migration Path:**
- **Data collection:** Use `v4/scripts/fetch_daily_option_snapshots.py`
- **Model training:** Use `v4/scripts/train_production_models.py`
- **Trading:** Use `v5/scripts/daily_rule_based_entry.py`
- **Monitoring:** Use `v5/scripts/run_caretaker.py`

---

## How to Use Archived Code

**For Historical Reference:**
- Browse to understand evolution of the system
- Learn from past approaches (what worked, what didn't)
- Reference old implementations if needed

**For Testing:**
- Can be run manually but NOT in production
- May require old dependencies that are no longer installed
- No guarantee they will work with current IB API

**NOT For:**
- ❌ Production use
- ❌ Integration into active trading
- ❌ Cron jobs or automation
- ❌ Copying patterns into v4/v5 (they've already evolved past these)

---

## Cleaning Up Archive

**When can archived code be deleted?**

1. **v2/** - Can be deleted after confirming v6 has all needed functionality (6+ months stable)
2. **v3/** - Can be deleted after confirming v6 has all ML features (6+ months stable)
3. **v4/** - Can be deleted after confirming v6 production stability (12+ months stable)
4. **v5/** - Can be deleted after confirming v6 has all caretaker patterns (6+ months stable)
5. **legacy_scripts/** - Can be deleted after:
   - Documenting what each script did
   - Confirming no patterns need to be preserved
   - 1 year of no access/modifications

**Recommendation:** Keep archived code indefinitely for now. Disk space is cheap, and historical code can be valuable for understanding system evolution.

**Archive Review Schedule:** Quarterly (every 3 months)

---

## Restoration

**If you need to restore archived code:**

```bash
# Restore v2
mv archive/v2 v2

# Restore v3
mv archive/v3 v3

# Restore v4
mv archive/v4 v4

# Restore v5
mv archive/v5 v5

# Restore legacy scripts
mv archive/legacy_scripts/*.py .
```

**Note:** Restored code may not work without:
- Installing old dependencies
- Updating database schemas
- Fixing IB API changes
- Resolving import paths
- Migrating data formats

---

## See Also

- `../v6/README.md` - Current production system (v6) documentation
- `../v6/.planning/PROJECT.md` - V6 project reference and design decisions
- `../v6/docs/` - Comprehensive setup and operation guides

---

## Archive Index

**All Versions:**
- **v2/** - Legacy trading bot (binary options, basic paper trading)
- **v3/** - Intermediate version (ML integration, improved monitoring)
- **v4/** - ML-enhanced system (comprehensive features, complex architecture)
- **v5/** - Caretaker system (simplified, Delta Lake, proven patterns)
- **v6/** - **CURRENT** - Clean slate with all proven patterns (v6/ directory)
- **legacy_scripts/** - Orphaned root scripts from various phases

**Current Production:** v6/ (not in archive)

---

---

*Archived by: Version migration cleanup*
*Archive date: 2026-01-19 (v2, v3, legacy_scripts)*
*Archive date: 2026-01-27 (v4, v5 after v6 completion)*
*Review quarterly to determine if deletion is safe*
