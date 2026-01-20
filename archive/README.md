# Archived Code

**Archive Date:** 2026-01-19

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

1. **v2/** - Can be deleted after confirming v4/v5 has all needed functionality (6+ months stable)
2. **v3/** - Can be deleted after confirming v4 has all ML features (6+ months stable)
3. **legacy_scripts/** - Can be deleted after:
   - Documenting what each script did
   - Confirming no patterns need to be preserved
   - 1 year of no access/modifications

**Recommendation:** Keep archived code indefinitely for now. Disk space is cheap, and historical code can be valuable for understanding system evolution.

---

## Restoration

**If you need to restore archived code:**

```bash
# Restore v2
mv archive/v2 v2

# Restore v3
mv archive/v3 v3

# Restore legacy scripts
mv archive/legacy_scripts/*.py .
```

**Note:** Restored code may not work without:
- Installing old dependencies
- Updating database schemas
- Fixing IB API changes
- Resolving import paths

---

## See Also

- `../v4/README.md` - Current production system documentation
- `../v5/CARETAKER_IMPLEMENTATION_SUMMARY.md` - Caretaker documentation
- `.planning/codebase/CONCERNS.md` - Technical debt and cleanup priorities

---

*Archived by: Automated cleanup script*
*Archive date: 2026-01-19*
*Review quarterly to determine if deletion is safe*
