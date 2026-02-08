# Phase 02 Plan 03: Exogenous Feature Engineering Summary

**Implemented VIX and GLD exogenous features capturing volatility regimes, safe-haven demand, and cross-asset interactions.**

## Accomplishments

- Created exogenous.py module with VIX, GLD, and cross-asset features
- Implemented compute_vix_features() with dynamic regime detection (percentiles, not static levels)
- Implemented compute_gld_features() with GLD/SPY ratio for risk-off signals
- Implemented compute_cross_asset_features() for VIX-GLD correlation and interaction terms
- Updated src/features/__init__.py to export all exogenous functions
- All functions verified with comprehensive tests

## Files Created/Modified

- `src/features/exogenous.py` - All exogenous feature functions (NEW)
- `src/features/__init__.py` - Updated to export exogenous functions (MODIFIED)

## Decisions Made

- **VIX: Dynamic thresholds using 252-day rolling percentiles** (not static "VIX > 20")
  - Adapts to changing market conditions over time
  - vix_percentile: Rolling percentile rank (252-day window)
  - vix_high_vol_regime: Binary flag (percentile > 0.75 for top quartile)

- **VIX: High volatility regime = percentile > 0.75** (top quartile)
  - Captures periods when VIX is in top 25% of its historical distribution
  - More robust than static thresholds

- **GLD: GLD/SPY ratio captures risk-off vs risk-on sentiment**
  - Ratio > 1 suggests risk-off (gold outperforming equities)
  - Tracks relative strength of safe-haven asset vs equities
  - gld_spy_ratio_change: 5-day momentum of relative strength

- **GLD: Z-score normalization using 252-day rolling statistics**
  - gld_norm: (GLD - rolling_mean) / rolling_std
  - Enables comparison across different time periods
  - Prevents look-ahead bias

- **Cross-asset: 20-day rolling correlation for VIX-GLD relationship**
  - vix_gld_corr: Rolling correlation between VIX changes and GLD returns
  - risk_off_signal: Binary flag (high VIX percentile AND positive GLD z-score)
  - Correlation breakdowns signal unusual market conditions

## Features Implemented

### VIX Features (compute_vix_features)
- `vix_level`: Raw VIX close price
- `vix_change_5d`: VIX momentum over 5 days
- `vix_change_20d`: VIX momentum over 20 days
- `vix_volatility`: Volatility of VIX (20-day std of returns, "vol of vol")
- `vix_percentile`: Rolling percentile rank (252-day window)
- `vix_high_vol_regime`: Binary flag (1 if percentile > 0.75, else 0)

### GLD Features (compute_gld_features)
- `gld_return_5d`: GLD momentum over 5 days
- `gld_return_20d`: GLD momentum over 20 days
- `gld_spy_ratio`: GLD price / SPY price (risk-off signal)
- `gld_spy_ratio_change`: Change in ratio (5-day momentum)
- `gld_norm`: Z-score normalized GLD price (252-day rolling)

### Cross-Asset Features (compute_cross_asset_features)
- `vix_gld_corr`: Rolling correlation between VIX changes and GLD returns (20-day window)
- `risk_off_signal`: Binary flag (high VIX percentile AND strong GLD)

## Verification Results

All verification criteria met:
- ✅ compute_vix_features() creates vix_level, vix_change, vix_volatility, vix_percentile, vix_high_vol_regime
- ✅ compute_gld_features() creates gld_return, gld_spy_ratio, gld_norm features
- ✅ compute_cross_asset_features() creates vix_gld_corr and risk_off_signal features
- ✅ All features use rolling operations (no look-ahead bias)
- ✅ VIX uses dynamic thresholds (percentiles, not static levels)
- ✅ GLD/SPY ratio captures risk-off sentiment

## Issues Encountered

None - implementation proceeded smoothly following the plan specification.

## Next Step

Ready for Plan 04 (feature storage and versioning). This plan can run in parallel with Plan 02.

The exogenous features are now available for integration with rolling statistics features (Plan 01) and will be stored using the feature storage system in Plan 04.

## Subsystem

Feature Engineering - Exogenous Features Layer

## Research Basis

All features based on Section 3 of RESEARCH.md:
- VIX dynamic thresholds and regime detection
- GLD safe-haven properties and risk-off signals
- Cross-asset interaction effects
- All rolling operations use look-ahead-safe patterns (Section 1)
