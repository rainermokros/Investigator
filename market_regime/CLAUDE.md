# Regime Classifier (market_regime)

> **ON HOLD** - Development paused. All work is currently in the Options Trading System (`../v6/`).

## Project Identity
- **Name:** Regime Classifier
- **Folder:** `market_regime/`
- **Type:** Machine Learning model for market regime prediction
- **Status:** ON HOLD - Not currently active

## Quick Summary
6-class market regime classification system that predicts directional (Bullish/Bearish/Neutral) and volatility (High/Low) states for SPY, QQQ, and IWM. Uses ticker-agnostic features to generate predictions and regime transition probabilities.

## Regime Classes
1. **Bullish-Low** - Grind Higher
2. **Bullish-High** - Volatile Recovery
3. **Neutral-Low** - Mean Reversion
4. **Neutral-High** - Whiplash
5. **Bearish-Low** - Slow Bleed
6. **Bearish-High** - Panic

## Key Directories
- `data/` - Raw data storage and processing
- `features/` - Feature engineering pipeline
- `models/` - Model training and inference
- `inference/` - Prediction generation
- `utils/` - Shared utilities

## Context Notes
- **Tech Stack:** Python 3.11+, XGBoost/Random Forest, IBKR data ingestion
- **Target:** 21-45 DTE options trading window
- **Related Projects:** `../v6/` (Options Trading System) consumes regime predictions for strategy decisions
- **Planning:** See `.planning/PROJECT.md` for full requirements and roadmap

## Working in This Project
- Always operate from `market_regime/` directory context
- Reference sibling project as `../v6/` or "the Options Trading System"
- Integration point: Provides regime signals for optimized options positioning

---
*This file provides immediate project context. See `.planning/PROJECT.md` for complete documentation.*
