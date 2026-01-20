-- ============================================================================
-- Create Daily Feature Tables
-- This script creates materialized tables with deduplicated daily data
-- ============================================================================

-- 1. Create base deduplicated table
-- This is the foundation - one row per (symbol, what_to_show, date)
DROP TABLE IF EXISTS market_data_daily;
CREATE TABLE market_data_daily AS
WITH ranked_data AS (
    SELECT
        symbol,
        what_to_show,
        sec_type,
        date,
        open,
        high,
        low,
        close,
        volume,
        average,
        barCount,
        ROW_NUMBER() OVER (
            PARTITION BY symbol, what_to_show, strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
)
SELECT
    symbol,
    what_to_show,
    sec_type,
    date,
    open,
    high,
    low,
    close,
    volume,
    average,
    barCount
FROM ranked_data
WHERE rn = 1;

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_market_data_daily_symbol_date ON market_data_daily(symbol, date);
CREATE INDEX IF NOT EXISTS idx_market_data_daily_what_to_show ON market_data_daily(what_to_show);
CREATE INDEX IF NOT EXISTS idx_market_data_daily_symbol_what_date ON market_data_daily(symbol, what_to_show, date);

-- 2. Create TRADES features table
DROP TABLE IF EXISTS trades_features_daily;
CREATE TABLE trades_features_daily AS
SELECT
    symbol,
    strftime('%Y-%m-%d', date) as date,
    close,
    volume,
    open,
    high,
    low,
    average,
    barCount,
    (close - low) / (high - low + 1e-10) AS IntraBaStrength,
    (high - low) / (ABS(open - close) + 1e-10) AS WickBodyRatio,
    (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10) AS UpperWick,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS LowerWick,
    ABS(close - open) / (high - low + 1e-10) AS PriceEfficiencyRatio,
    (average - (open + close) / 2.0) / (high - low + 1e-10) AS AverageDeviation,
    volume / (high - low + 1e-10) AS VolumeConcentration,
    (average - low) / (high - low + 1e-10) AS AvgPositionStrength,
    volume / (barCount + 1e-10) AS TradeSize,
    (high - low) / (barCount + 1e-10) AS TradeImpact,
    ABS(average - (high + low) / 2.0) / (high - low + 1e-10) AS AvgDevNorm,
    (close - average) / (high - low + 1e-10) AS CloseVsAvg,
    (CASE WHEN open > close THEN open ELSE close END - open) / (high - low + 1e-10) AS OpenEfficiency,
    (close - (high + low) / 2.0) / (high - low + 1e-10) AS MidpointBias,
    (close - low) / (high - low + 1e-10) AS ClosePosition,
    (open - low) / (high - low + 1e-10) AS OpenPosition,
    ((open + close) / 2.0 - low) / (high - low + 1e-10) AS BodyMidpoint,
    volume / (average + 1e-10) AS VolumePerPrice,
    barCount / (high - low + 1e-10) AS TradeVelocity,
    (volume / (barCount + 1e-10)) / (average + 1e-10) AS VolumeIntensity,
    barCount / (volume + 1e-10) AS BarCountEfficiency,
    volume / ((high - low) * barCount + 1e-10) AS VolumeRangePressure,
    ((high - CASE WHEN open > close THEN open ELSE close END) + (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS TotalWickRatio,
    ((high - CASE WHEN open > close THEN open ELSE close END) - (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS WickImbalance,
    (CASE WHEN open > close THEN open ELSE close END - (high + low) / 2.0) / (high - low + 1e-10) AS BodySymmetry,
    barCount / (high - low + 1e-10) / (average + 1e-10) AS TradeDensity,
    ABS(average - close) / (ABS(average - open) + 1e-10) AS AverageReversion,
    (high - low) / (average + 1e-10) AS RangeUtilization,
    ABS(volume / (barCount + 1e-10) - average) / (average + 1e-10) AS VolumeAverageGap,
    ((CASE WHEN open < close THEN open ELSE close END) - low) / (high - CASE WHEN open > close THEN open ELSE close END + 1e-10) AS BodyPosition
FROM market_data_daily
WHERE what_to_show IN ('TRADES', 'AGGTRADES');

CREATE INDEX IF NOT EXISTS idx_trades_features_symbol_date ON trades_features_daily(symbol, date);

-- 3. Create IV features table
DROP TABLE IF EXISTS iv_features_daily;
CREATE TABLE iv_features_daily AS
SELECT
    symbol,
    strftime('%Y-%m-%d', date) as date,
    close AS iv_close,
    open AS iv_open,
    high AS iv_high,
    low AS iv_low,
    (close - open) / (open + 1e-10) AS IVPremiumShift,
    (high - low) / (open + 1e-10) AS IVExpectationRange,
    (close - low) / (high - low + 1e-10) AS IVRichness,
    (high - close) / (high - low + 1e-10) AS IVCheapness,
    (close - open) / (high - low + 1e-10) AS IVMomentum,
    CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END * (CASE WHEN open > close THEN open ELSE close END - low) / (high - low + 1e-10) AS IVSkewDirection,
    (close - (high + low) / 2.0) / (high - low + 1e-10) AS OptionDemandPressure,
    (high - open) / (high - low + 1e-10) AS IVBuyingInterest,
    (open - low) / (high - low + 1e-10) AS IVSellingPressure,
    CASE WHEN close > low THEN (close - open) / (close - low + 1e-10) ELSE 0.0 END AS IVAccumulation,
    CASE WHEN high > close THEN (open - close) / (high - close + 1e-10) ELSE 0.0 END AS IVDistribution,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS IVAbsorption,
    (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10) AS FearGaugeShift,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS ComplacencyGauge,
    high / (low + 1e-10) AS IVPanicRatio,
    (high - low) / (((open + close) / 2.0) + 1e-10) AS IVStressTest,
    (high - open) / (open + 1e-10) AS MarketAnxiety,
    (open - low) / (open + 1e-10) AS IVRelaxation,
    ABS(close - open) / (high - low + 1e-10) AS IVEfficiency,
    ABS(close - (high + low) / 2.0) / (high - low + 1e-10) AS IVMeanReversion,
    CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN (high - low) / ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS IVOscillation,
    1.0 - ABS(close - open) / (high - low + 1e-10) AS IVStabilization,
    CASE WHEN (CASE WHEN open > close THEN open ELSE close END) > 0 THEN (high - low) / ((CASE WHEN open > close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS IVConvergence,
    (close - low) / (high - low + 1e-10) AS IVRegimeLevel,
    (close - open) / (high - low + 1e-10) * CASE WHEN close > open THEN 1.0 WHEN close < open THEN -1.0 ELSE 0.0 END AS IVTrendStrength,
    ABS(close - open) / (high - low + 1e-10) AS IVBodyRatio,
    ((high - CASE WHEN open > close THEN open ELSE close END) + (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS IVWickRatio,
    (high - CASE WHEN open > close THEN open ELSE close END) / (high - low + 1e-10) AS IVUpperRejection,
    (CASE WHEN open < close THEN open ELSE close END - low) / (high - low + 1e-10) AS IVLowerSupport,
    (high - close) / (high + 1e-10) AS IVCrushPotential,
    CASE WHEN close > 0 THEN (close - low) / (close + 1e-10) ELSE 0.0 END AS IVExpansionRoom,
    ((high - CASE WHEN open > close THEN open ELSE close END) - (CASE WHEN open < close THEN open ELSE close END - low)) / (high - low + 1e-10) AS IVAsymmetry,
    CASE WHEN (CASE WHEN open > close THEN open ELSE close END) - low > 0 THEN (high - CASE WHEN open > close THEN open ELSE close END) / ((CASE WHEN open > close THEN open ELSE close END) - low + 1e-10) ELSE 0.0 END AS PremiumExhaustion,
    CASE WHEN open > low THEN (close - low) / (open - low + 1e-10) ELSE 1.0 END AS IVRecoveryStrength,
    CASE WHEN high > open THEN (high - close) / (high - open + 1e-10) ELSE 0.0 END AS IVPeakDecay,
    (high - low) / (((open + close) / 2.0) + 1e-10) AS IVVolatility,
    CASE WHEN open < (high + low) / 2.0 AND close > (high + low) / 2.0 THEN 1 WHEN open > (high + low) / 2.0 AND close < (high + low) / 2.0 THEN -1 ELSE 0 END AS IVMidpointCross,
    ((CASE WHEN open < close THEN open ELSE close END) - low) / (high - low + 1e-10) AS IVBodyPosition,
    (((open + close) / 2.0) - low) / (high - low + 1e-10) AS IVCenterGravity,
    CASE WHEN (high - low) > 0 THEN (close - open) / (ABS(high - low) + 1e-10) ELSE 0.0 END AS IVPremiumGradient,
    CASE WHEN close > (high + low) * 0.75 THEN 1.0 ELSE 0.0 END AS VolSellSignal,
    CASE WHEN close < (high + low) * 0.25 THEN 1.0 ELSE 0.0 END AS VolBuySignal,
    ((close - low) / (high - low + 1e-10)) * 100.0 AS IVRankIntrabar,
    CASE WHEN close < open THEN (high - close) / (high + 1e-10) ELSE 0.0 END AS PremiumDecayRate,
    CASE WHEN (CASE WHEN open < close THEN open ELSE close END) > 0 THEN (high - CASE WHEN open < close THEN open ELSE close END) / ((CASE WHEN open < close THEN open ELSE close END) + 1e-10) ELSE 0.0 END AS IVSpikeMagnitude
FROM market_data_daily
WHERE what_to_show = 'OPTION_IMPLIED_VOLATILITY';

CREATE INDEX IF NOT EXISTS idx_iv_features_symbol_date ON iv_features_daily(symbol, date);

-- 4. Create HV features table
DROP TABLE IF EXISTS hv_features_daily;
CREATE TABLE hv_features_daily AS
SELECT
    symbol,
    strftime('%Y-%m-%d', date) as date,
    low AS hv_low,
    high AS hv_high,
    close AS hv_close,
    open AS hv_open
FROM market_data_daily
WHERE what_to_show = 'HISTORICAL_VOLATILITY';

CREATE INDEX IF NOT EXISTS idx_hv_features_symbol_date ON hv_features_daily(symbol, date);

-- 5. Create SPREAD features table
DROP TABLE IF EXISTS spread_features_daily;
CREATE TABLE spread_features_daily AS
SELECT
    strftime('%Y-%m-%d', spy_iv.date) as date,
    ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((vix_iv.close - vix_iv.open) / (vix_iv.open + 1e-10)) AS iv_spy_vix_premium_shift,
    ((spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10)) - ((vix_iv.close - vix_iv.open) / (vix_iv.high - vix_iv.low + 1e-10)) AS iv_spy_vix_momentum,
    ABS(spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10) - ABS(vix_iv.close - vix_iv.open) / (vix_iv.high - vix_iv.low + 1e-10) AS iv_spy_vix_efficiency,
    ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((tlt_iv.close - tlt_iv.open) / (tlt_iv.open + 1e-10)) AS iv_spy_tlt_premium_shift,
    ((spy_iv.close - spy_iv.open) / (spy_iv.high - spy_iv.low + 1e-10)) - ((tlt_iv.close - tlt_iv.open) / (tlt_iv.high - tlt_iv.low + 1e-10)) AS iv_spy_tlt_momentum,
    ((spy_iv.close - spy_iv.open) / (spy_iv.open + 1e-10)) - ((gld_iv.close - gld_iv.open) / (gld_iv.open + 1e-10)) AS iv_spy_gld_premium_shift,
    ((spy_ask.close - spy_ask.open) / (spy_ask.high - spy_ask.low + 1e-10)) - ((vix_ask.close - vix_ask.open) / (vix_ask.high - vix_ask.low + 1e-10)) AS ask_spy_vix_strength,
    ((spy_bid.close - spy_bid.open) / (spy_bid.high - spy_bid.low + 1e-10)) - ((vix_bid.close - vix_bid.open) / (vix_bid.high - vix_bid.low + 1e-10)) AS bid_spy_vix_strength,
    ((ulty_trades.close - ulty_trades.low) / (ulty_trades.high - ulty_trades.low + 1e-10)) - ((spy_trades.close - spy_trades.low) / (spy_trades.high - spy_trades.low + 1e-10)) AS trades_ulty_spy_intrabar_strength,
    ABS(ulty_trades.close - ulty_trades.open) / (ulty_trades.high - ulty_trades.low + 1e-10) - ABS(spy_trades.close - spy_trades.open) / (spy_trades.high - spy_trades.low + 1e-10) AS trades_ulty_spy_efficiency
FROM market_data_daily spy_iv
LEFT JOIN market_data_daily vix_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_iv.date) AND vix_iv.symbol = 'VIX' AND vix_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
LEFT JOIN market_data_daily tlt_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', tlt_iv.date) AND tlt_iv.symbol = 'TLT' AND tlt_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
LEFT JOIN market_data_daily gld_iv ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', gld_iv.date) AND gld_iv.symbol = 'GLD' AND gld_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY'
LEFT JOIN market_data_daily spy_ask ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_ask.date) AND spy_ask.symbol = 'SPY' AND spy_ask.what_to_show = 'ASK'
LEFT JOIN market_data_daily vix_ask ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_ask.date) AND vix_ask.symbol = 'VIX' AND vix_ask.what_to_show = 'ASK'
LEFT JOIN market_data_daily spy_bid ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_bid.date) AND spy_bid.symbol = 'SPY' AND spy_bid.what_to_show = 'BID'
LEFT JOIN market_data_daily vix_bid ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', vix_bid.date) AND vix_bid.symbol = 'VIX' AND vix_bid.what_to_show = 'BID'
LEFT JOIN market_data_daily ulty_trades ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', ulty_trades.date) AND ulty_trades.symbol = 'ULTY' AND ulty_trades.what_to_show IN ('TRADES', 'AGGTRADES')
LEFT JOIN market_data_daily spy_trades ON strftime('%Y-%m-%d', spy_iv.date) = strftime('%Y-%m-%d', spy_trades.date) AND spy_trades.symbol = 'SPY' AND spy_trades.what_to_show IN ('TRADES', 'AGGTRADES')
WHERE spy_iv.symbol = 'SPY' AND spy_iv.what_to_show = 'OPTION_IMPLIED_VOLATILITY';

CREATE INDEX IF NOT EXISTS idx_spread_features_date ON spread_features_daily(date);
