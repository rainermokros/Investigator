# Predict Market Regime

## What This Is

A 6-class market regime classification system that predicts directional (Bullish/Bearish/Neutral) and volatility (High/Low) states for SPY, QQQ, and IWM. The model uses ticker-agnostic features to generate predictions and regime transition probabilities that feed into v6 trading strategies for optimized options positioning (21-45 DTE).

## Core Value

Accurate 6-class regime predictions with zero look-ahead bias, seamlessly integrated into v6 strategies. All three aspects—prediction accuracy, data integrity, and clean integration—are equally critical.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] IBKR data ingestion for SPY, QQQ, IWM (STK) + VIX (IND), GLD (STK) with 10 years daily bars
- [ ] Ticker-agnostic feature engineering pipeline with rolling statistics to prevent look-ahead bias
- [ ] 6-class target labeling based on 21-day forward returns and historical volatility percentiles
- [ ] Multiclass classifier (XGBoost or Random Forest) trained on pooled SPY/QQQ/IWM dataset
- [ ] Regime transition probability modeling (e.g., probability of moving from Bullish-Low to Bearish-High)
- [ ] Integration interface that v6 strategies can consume for regime-aware trading decisions
- [ ] Feature normalization module storing rolling μ/σ per ticker for proper inference

### Out of Scope

- Dashboard/visualizations — Focus on model accuracy and integration; analysis tools can be added later
- Additional tickers beyond SPY/QQQ/IWM — Prove the concept on core ETFs before expanding
- Options-specific features — Regime classification is price/volatility driven, not options-specific

## Context

**Technical Environment:**
- This is a greenfield project in the `./market_regime` directory
- Will integrate with existing v6 trading strategies as a regime signal provider
- Reference specification: v6/MARKER_REGIME.md (detailed technical spec)

**Market Domain:**
- Regimes optimized for 21-45 DTE options trading strategies
- 6 regime classes guide positioning: Bullish-Low (Grind Higher), Bullish-High (Volatile Recovery), Neutral-Low (Mean Reversion), Neutral-High (Whiplash), Bearish-Low (Slow Bleed), Bearish-High (Panic)
- Uses exogenous features (VIX, GLD) to capture sentiment and risk-off behavior

**Data Architecture:**
- Daily bar frequency, 10+ years history (2015-2025)
- Regular Trading Hours only to avoid gap noise
- Features must be ticker-agnostic (normalized) to enable pooled training
- Rolling statistics prevent look-ahead bias during training/inference

## Constraints

None specified.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Ticker-agnostic features | Enables pooling SPY/QQQ/IWM into single training dataset for better generalization | — Pending |
| 21-day forward look | Matches 21-45 DTE options window; ~1 calendar month prediction horizon | — Pending |
| 6-class classification | Captures both direction and volatility dimensions required for options strategy selection | — Pending |
| Regime transition modeling | Provides v6 strategies with probabilistic view of market state changes | — Pending |

---
*Last updated: 2026-01-29 after initialization*
