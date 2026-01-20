-- ============================================================================
-- Add HV (Historical Volatility) Features to hv_features_daily
-- Calculates 47 HV indicators from raw HV OHLCV data
-- ============================================================================

-- Drop and recreate hv_features_daily with features
DROP TABLE IF EXISTS hv_features_daily;
CREATE TABLE hv_features_daily AS
SELECT
    symbol,
    strftime('%Y-%m-%d', date) as date,
    close AS hv_close,
    open AS hv_open,
    high AS hv_high,
    low AS hv_low,
    -- HV Price Momentum Features (similar to IV)
    (close - open) / (open + 1e-10) AS HVPremiumShift,
    (high - low) / (open + 1e-10) AS HVExpectationRange,
    (close - low) / (high - low + 1e-10) AS HVRichness,
    (high - close) / (high - low + 1e-10) AS HVCheapness,
    (close - open) / (high - low + 1e-10) AS HVMomentum,
    CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END *
        (CASE WHEN open > close THEN open ELSE close END - low) / (high - low + 1e-10) AS HVSkewDirection,
    (close - (high + low) / 2.0) / (high - low + 1e-10) AS HVPressure,
    (high - open) / (high - low + 1e-10) AS HVStrength,
    (open - low) / (high - low + 1e-10) AS HVWeakness,
    CASE WHEN close > low THEN (close - open) / (close - low + 1e-10) ELSE 0.0 END AS HVAccumulation,
    CASE WHEN high > close THEN (open - close) / (high - close + 1e-10) ELSE 0.0 END AS HVDistribution,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS HVAbsorption,
    (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10) AS HVSurge,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS HVSUPPORT,
    high / (low + 1e-10) AS HVPanicRatio,
    (high - low) / (((open + close) / 2.0) + 1e-10) AS HVStressTest,
    (high - open) / (open + 1e-10) AS HVAnxiety,
    (open - low) / (open + 1e-10) AS HVRelaxation,
    ABS(close - open) / (high - low + 1e-10) AS HVEfficiency,
    ABS(close - (high + low) / 2.0) / (high - low + 1e-10) AS HVMeanReversion,
    CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN
        (high - low) / ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS HVOscillation,
    1.0 - ABS(close - open) / (high - low + 1e-10) AS HVStabilization,
    CASE WHEN (CASE WHEN open > close THEN open ELSE close END) > 0 THEN
        (high - low) / ((CASE WHEN open > close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS HVConvergence,
    (close - low) / (high - low + 1e-10) AS HVRegimeLevel,
    (close - open) / (high - low + 1e-10) *
        CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END AS HVTrendStrength,
    ABS(close - open) / (high - low + 1e-10) AS HVBodyRatio,
    ((high - CASE WHEN open > close THEN open ELSE close END) +
     (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS HVWickRatio,
    (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10) AS HVUpperRejection,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS HVLowerSupport,
    (high - close) / (high + 1e-10) AS HVDecayPotential,
    CASE WHEN close > 0 THEN (close - low) / (close + 1e-10) ELSE 0.0 END AS HVExpansionRoom,
    ((high - CASE WHEN open > close THEN open ELSE close END) -
     (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS HVAsymmetry,
    CASE WHEN (CASE WHEN open > close THEN open ELSE close END) - low > 0 THEN
        (high - CASE WHEN open > close THEN open ELSE close END) /
        ((CASE WHEN open > close THEN open ELSE close END) - low + 1e-10) ELSE 0.0 END AS HVPremiumExhaustion,
    CASE WHEN open > low THEN (close - low) / (open - low + 1e-10) ELSE 1.0 END AS HVRecoveryStrength,
    CASE WHEN high > open THEN (high - close) / (high - open + 1e-10) ELSE 0.0 END AS HVPeakDecay,
    (high - low) / (((open + close) / 2.0) + 1e-10) AS HVVolatility,
    CASE WHEN open < (high + low) / 2.0 AND close > (high + low) / 2.0 THEN 1
         WHEN open > (high + low) / 2.0 AND close < (high + low) / 2.0 THEN -1 ELSE 0 END AS HVMidpointCross,
    ((CASE WHEN open < close THEN open ELSE close END) - low) / (high - low + 1e-10) AS HVBodyPosition,
    (((open + close) / 2.0) - low) / (high - low + 1e-10) AS HVCenterGravity,
    CASE WHEN (high - low) > 0 THEN (close - open) / (ABS(high - low) + 1e-10) ELSE 0.0 END AS HVPremiumGradient,
    CASE WHEN close > (high + low) * 0.75 THEN 1.0 ELSE 0.0 END AS HVHighSignal,
    CASE WHEN close < (high + low) * 0.25 THEN 1.0 ELSE 0.0 END AS HVLowSignal,
    ((close - low) / (high - low + 1e-10)) * 100.0 AS HVRankIntrabar,
    CASE WHEN close < open THEN (high - close) / (high + 1e-10) ELSE 0.0 END AS HVDecayRate,
    CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN
        (high - CASE WHEN open < close THEN open ELSE close END) /
        ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS HVSpikeMagnitude
FROM market_data_daily
WHERE what_to_show = 'HISTORICAL_VOLATILITY';

-- Create index
CREATE INDEX IF NOT EXISTS idx_hv_features_symbol_date ON hv_features_daily(symbol, date);
