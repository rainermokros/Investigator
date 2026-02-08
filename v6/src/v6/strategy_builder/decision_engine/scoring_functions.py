"""
Scoring Functions for Strategy Ranking

This module provides individual scoring functions used by the ScoringEngine
to evaluate strategy candidates. Each function returns a score from 0-100.

Scoring Components:
- Expected Value (EV): Historical performance from backtest data
- Portfolio Fit: How well position fits within portfolio limits
- Regime Alignment: How well strategy matches current market regime
- Risk-Adjusted Return: Sharpe-like ratio accounting for risk

Each function is designed to be:
- Pure (no side effects)
- Async-compatible
- Cacheable for performance
- Well-documented for tuning
"""

from typing import Optional

from loguru import logger

from v6.strategy_builder.decision_engine.portfolio_risk import PortfolioRisk


# =============================================================================
# Expected Value Scoring
# =============================================================================


async def calculate_expected_value(
    strategy_type: str,
    regime: str,
    dte: int,
    iv_rank: float,
) -> float:
    """
    Calculate Expected Value score from historical backtest data.

    This function queries Delta Lake `strategy_performance` table for
    historical performance data and returns an EV score (0-100).

    **Scoring Logic:**
    - Score = 100 for strategies with avg_return_pct > 5%
    - Score = 0 for strategies with avg_return_pct < -2%
    - Linear interpolation between -2% and 5%
    - Win rate bonus: +10 points for win rate > 60%

    Args:
        strategy_type: Strategy type (iron_condor, vertical_spread, etc.)
        regime: Market regime (bullish, bearish, neutral)
        dte: Days to expiration
        iv_rank: IV rank (0-100)

    Returns:
        EV score from 0-100

    Note:
        Falls back to heuristic scoring if no backtest data available.
    """
    # Try to get backtest data first
    perf_data = await get_backtest_performance(
        strategy_type=strategy_type,
        regime=regime,
        dte=dte,
        iv_rank=iv_rank,
    )

    if perf_data:
        # Use backtest data for scoring
        avg_return = perf_data.get("avg_return_pct", 0.0)
        win_rate = perf_data.get("win_rate", 0.5)

        # Base score from return
        # avg_return_pct > 5% -> score 100
        # avg_return_pct < -2% -> score 0
        # Linear interpolation between -2% and 5%
        if avg_return >= 5.0:
            return_score = 100.0
        elif avg_return <= -2.0:
            return_score = 0.0
        else:
            # Linear interpolation: score = (return - (-2)) / (5 - (-2)) * 100
            return_score = ((avg_return + 2.0) / 7.0) * 100

        # Win rate bonus for high win rates
        if win_rate > 0.60:
            return_score += 10.0

        return max(0.0, min(100.0, return_score))

    # Fallback: Use heuristic scoring based on strategy-regime alignment
    # Base scores by strategy-regime fit (this will be replaced with backtest data)
    ev_lookup = {
        ("iron_condor", "neutral"): 75.0,
        ("iron_condor", "bullish"): 55.0,
        ("iron_condor", "bearish"): 55.0,
        ("vertical_spread", "bullish"): 70.0,
        ("vertical_spread", "bearish"): 70.0,
        ("vertical_spread", "neutral"): 50.0,
        ("long_call", "bullish"): 65.0,
        ("long_put", "bearish"): 65.0,
        ("short_call", "bearish"): 60.0,
        ("short_put", "bullish"): 60.0,
    }

    # Look up base score
    base_score = ev_lookup.get((strategy_type, regime), 50.0)

    # IV adjustment: High IV generally better for credit strategies
    if strategy_type in ("iron_condor", "short_call", "short_put"):
        if iv_rank > 60:
            base_score += 10  # High IV = more premium
        elif iv_rank < 30:
            base_score -= 15  # Low IV = less attractive for selling

    # DTE adjustment: 21-45 DTE optimal for most strategies
    if 21 <= dte <= 45:
        base_score += 5
    elif dte < 7 or dte > 60:
        base_score -= 10

    # Clamp to 0-100
    return max(0.0, min(100.0, base_score))


async def get_backtest_performance(
    strategy_type: str,
    regime: str,
    dte: int,
    iv_rank: float,
) -> Optional[dict]:
    """
    Query Delta Lake for historical backtest performance.

    This function queries the `strategy_performance` table for
    historical performance data and returns performance metrics.

    Args:
        strategy_type: Strategy type
        regime: Market regime
        dte: Days to expiration
        iv_rank: IV rank

    Returns:
        Dict with avg_return_pct, win_rate, sharpe_ratio, sample_count
        or None if no data available
    """
    try:
        from v6.data.strategy_performance import StrategyPerformanceTable

        perf_table = StrategyPerformanceTable()
        record = await perf_table.get_performance(
            strategy_type=strategy_type,
            regime=regime,
            dte=dte,
            iv_rank=iv_rank,
        )

        if record is None:
            return None

        return {
            "avg_return_pct": record.avg_return_pct,
            "win_rate": record.win_rate,
            "sharpe_ratio": record.sharpe_ratio,
            "sample_count": record.sample_count,
        }

    except Exception as e:
        logger.warning(f"Failed to query backtest performance: {e}")
        return None


# =============================================================================
# Portfolio Fit Scoring
# =============================================================================


async def calculate_portfolio_fit(
    position_delta: float,
    position_gamma: float,
    portfolio_risk: Optional[PortfolioRisk],
) -> float:
    """
    Score how well position fits within portfolio limits (0-100).

    **Scoring Logic:**
    - Higher score when portfolio has more capacity
    - Penalizes positions that would exceed limits
    - Bonus for diversification (new symbols)

    Args:
        position_delta: Delta of new position
        position_gamma: Gamma of new position
        portfolio_risk: Current portfolio risk assessment

    Returns:
        Portfolio fit score from 0-100
    """
    if portfolio_risk is None:
        # No portfolio data, return neutral score
        return 60.0

    # Delta capacity check
    # Assume limits: +/- 30 delta total
    DELTA_LIMIT = 30.0
    current_delta = portfolio_risk.greeks.delta
    new_delta = current_delta + position_delta

    delta_utilization = abs(new_delta) / DELTA_LIMIT
    if delta_utilization > 1.0:
        delta_score = 0.0  # Would exceed limit
    elif delta_utilization > 0.8:
        delta_score = 20.0  # Near limit
    elif delta_utilization > 0.5:
        delta_score = 60.0
    else:
        delta_score = 100.0  # Plenty of capacity

    # Gamma capacity check
    # Assume limits: +/- 5 gamma total
    GAMMA_LIMIT = 5.0
    current_gamma = portfolio_risk.greeks.gamma
    new_gamma = current_gamma + position_gamma

    gamma_utilization = abs(new_gamma) / GAMMA_LIMIT
    if gamma_utilization > 1.0:
        gamma_score = 0.0
    elif gamma_utilization > 0.8:
        gamma_score = 20.0
    elif gamma_utilization > 0.5:
        gamma_score = 60.0
    else:
        gamma_score = 100.0

    # Diversification bonus
    # If portfolio has few positions, encourage diversification
    diversification_bonus = 0.0
    if portfolio_risk.symbol_count < 3:
        diversification_bonus = 10.0

    # Combine scores (weighted average)
    fit_score = (delta_score * 0.6 + gamma_score * 0.4) + diversification_bonus

    return max(0.0, min(100.0, fit_score))


# =============================================================================
# Regime Alignment Scoring
# =============================================================================


async def calculate_regime_alignment(
    strategy_type: str,
    current_regime: str,
    iv_rank: float,
    vix: float,
) -> float:
    """
    Score strategy-regime alignment (0-100).

    **Regime-Strategy Mapping:**
    - Bull regime: Bull Put Spread (100), Iron Condor (60), Bear Call (20)
    - Bear regime: Bear Call Spread (100), Iron Condor (60), Bull Put (20)
    - Neutral regime: Iron Condor (100), Vertical spreads (50)

    Args:
        strategy_type: Strategy type to evaluate
        current_regime: Current market regime (bullish, bearish, neutral)
        iv_rank: Current IV rank
        vix: VIX level

    Returns:
        Regime alignment score from 0-100
    """
    # Base alignment scores
    alignment_matrix = {
        "bullish": {
            "vertical_spread": 100.0,  # Bull put spread
            "iron_condor": 60.0,
            "long_call": 85.0,
            "long_put": 20.0,
            "short_call": 20.0,
            "short_put": 90.0,
        },
        "bearish": {
            "vertical_spread": 100.0,  # Bear call spread
            "iron_condor": 60.0,
            "long_call": 20.0,
            "long_put": 85.0,
            "short_call": 90.0,
            "short_put": 20.0,
        },
        "neutral": {
            "iron_condor": 100.0,
            "vertical_spread": 50.0,
            "long_call": 30.0,
            "long_put": 30.0,
            "short_call": 40.0,
            "short_put": 40.0,
        },
    }

    # Get base alignment score
    regime_scores = alignment_matrix.get(current_regime, {})
    base_score = regime_scores.get(strategy_type, 50.0)

    # VIX adjustment
    if vix > 30:
        # High VIX: Credit strategies favored
        if strategy_type in ("iron_condor", "short_call", "short_put"):
            base_score += 10
    elif vix < 15:
        # Low VIX: Debit strategies may be better
        if strategy_type in ("long_call", "long_put"):
            base_score += 10

    return max(0.0, min(100.0, base_score))


# =============================================================================
# Risk-Adjusted Return Scoring
# =============================================================================


async def calculate_risk_adjusted_return(
    strategy_type: str,
    confidence: float,
    iv_rank: float,
) -> float:
    """
    Calculate risk-adjusted return score (Sharpe-like ratio).

    **Scoring Logic:**
    - Higher confidence = higher score
    - Lower IV (for debit strategies) = higher score
    - Higher IV (for credit strategies) = higher score

    Args:
        strategy_type: Strategy type
        confidence: Confidence score (0.0-1.0) from regime detector
        iv_rank: Current IV rank

    Returns:
        Risk-adjusted score from 0-100
    """
    # Base score from confidence
    confidence_score = confidence * 100.0

    # IV adjustment based on strategy type
    credit_strategies = ("iron_condor", "short_call", "short_put")
    debit_strategies = ("long_call", "long_put")

    if strategy_type in credit_strategies:
        # Credit strategies benefit from high IV
        iv_adjustment = (iv_rank - 50) * 0.5  # +25 points at IV rank 100
    elif strategy_type in debit_strategies:
        # Debit strategies benefit from low IV
        iv_adjustment = (50 - iv_rank) * 0.5  # +25 points at IV rank 0
    else:
        # Vertical spreads: neutral to IV
        iv_adjustment = 0.0

    # Combine scores
    total_score = confidence_score + iv_adjustment

    return max(0.0, min(100.0, total_score))


# =============================================================================
# Composite Scoring Helper
# =============================================================================


async def calculate_composite_score(
    ev_score: float,
    fit_score: float,
    regime_score: float,
    risk_score: float,
    weights: Optional[dict[str, float]] = None,
) -> float:
    """
    Calculate composite score from component scores.

    Args:
        ev_score: Expected value score (0-100)
        fit_score: Portfolio fit score (0-100)
        regime_score: Regime alignment score (0-100)
        risk_score: Risk-adjusted return score (0-100)
        weights: Optional custom weights (default: EV=40%, Fit=25%, Regime=20%, Risk=15%)

    Returns:
        Composite score from 0-100
    """
    if weights is None:
        weights = {
            "expected_value": 0.40,
            "portfolio_fit": 0.25,
            "regime_alignment": 0.20,
            "risk_adjusted": 0.15,
        }

    composite = (
        ev_score * weights["expected_value"]
        + fit_score * weights["portfolio_fit"]
        + regime_score * weights["regime_alignment"]
        + risk_score * weights["risk_adjusted"]
    )

    return max(0.0, min(100.0, composite))
