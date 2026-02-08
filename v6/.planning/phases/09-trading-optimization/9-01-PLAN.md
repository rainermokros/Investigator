---
phase: 09-trading-optimization
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - src/v6/strategy_builder/decision_engine/protection_rules.py
  - src/v6/strategy_builder/decision_engine/enhanced_market_regime.py
  - config/trading_config.yaml
autonomous: true
user_setup: []

must_haves:
  truths:
    - "Take profit threshold adjusts based on market regime (crash=40%, high_vol=50%, normal=80%, low_vol=90%)"
    - "EnhancedMarketRegimeDetector provides derived_regime for TP calculation"
    - "YAML configuration allows TP threshold customization per regime"
    - "TakeProfit rule queries regime detector and returns appropriate TP threshold"
    - "Logging shows regime-based TP selection"
  artifacts:
    - path: "src/v6/strategy_builder/decision_engine/protection_rules.py"
      provides: "DynamicTakeProfit class with regime-based TP thresholds"
      contains: "class DynamicTakeProfit"
    - path: "src/v6/strategy_builder/decision_engine/enhanced_market_regime.py"
      provides: "Regime detection for TP adjustment"
      exports: ["EnhancedMarketRegimeDetector", "EnhancedMarketRegime"]
    - path: "config/trading_config.yaml"
      provides: "TP threshold configuration per regime"
      contains: "profit_targets"
  key_links:
    - from: "src/v6/strategy_builder/decision_engine/protection_rules.py"
      to: "src/v6/strategy_builder/decision_engine/enhanced_market_regime.py"
      via: "DynamicTakeProfit.__init__ receives EnhancedMarketRegimeDetector"
      pattern: "regime_detector|EnhancedMarketRegimeDetector"
    - from: "src/v6/strategy_builder/decision_engine/protection_rules.py"
      to: "config/trading_config.yaml"
      via: "load_trading_config() reads profit_targets section"
      pattern: "profit_targets|trading_config"
---

<objective>
Implement dynamic take profit thresholds that adjust based on market regime.

Current system uses fixed 80% TP threshold regardless of market conditions. This plan
adds regime-aware TP: lower thresholds (40-50%) in high volatility/crash regimes to
lock profits quickly, higher thresholds (90%) in low volatility to let winners run.

Purpose: Improve risk-adjusted returns by adapting exit behavior to market conditions.
Output: DynamicTakeProfit class with configurable regime-based thresholds.
</objective>

<execution_context>
@/home/bigballs/.claude/get-shit-done/workflows/execute-plan.md
@/home/bigballs/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/phases/09-trading-optimization/9-RESEARCH.md
@.planning/ROADMAP.md
@.planning/STATE.md

@src/v6/strategy_builder/decision_engine/protection_rules.py
@src/v6/strategy_builder/decision_engine/enhanced_market_regime.py
@src/v6/config/futures_config.py
</context>

<tasks>

<task type="auto">
  <name>Create DynamicTakeProfit class in protection_rules.py</name>
  <files>src/v6/strategy_builder/decision_engine/protection_rules.py</files>
  <action>
    Add DynamicTakeProfit class after the existing TakeProfit class (around line 110).

    Class structure:
    ```python
    class DynamicTakeProfit:
        \"\"\"
        Dynamic take profit based on market regime.

        High volatility: 50% TP (lock profits quickly)
        Low volatility: 90% TP (let winners run)
        Crash regime: 40% TP (very defensive)

        Integrates with EnhancedMarketRegimeDetector for regime detection.
        \"\"\"

        priority = 2.1  # Slightly higher than fixed TP
        name = "dynamic_take_profit"

        # Default TP thresholds by regime (overridable via config)
        DEFAULT_TP_BY_REGIME = {
            "crash": 0.40,
            "high_volatility": 0.50,
            "normal": 0.80,
            "low_volatility": 0.90,
            "trending": 0.85,
            "range_bound": 0.80,
        }

        def __init__(self, regime_detector, config_path=None):
            self.regime_detector = regime_detector
            self.tp_by_regime = self._load_config(config_path)
            self.partial_tp_ratio = 0.50

        def _load_config(self, config_path):
            # Load from config/trading_config.yaml if exists
            # Fall back to DEFAULT_TP_BY_REGIME

        async def get_tp_threshold(self, symbol, iv_rank, vix, underlying_price):
            # Detect regime and return appropriate TP threshold

        async def evaluate(self, snapshot, market_data):
            # Similar to TakeProfit.evaluate() but uses dynamic threshold
            # Call get_tp_threshold() then check UPL against returned threshold
    ```

    Add configuration loading helper that reads profit_targets section from
    trading_config.yaml (create this file if it doesn't exist).
  </action>
  <verify>
    1. Class exists with __init__ taking regime_detector parameter
    2. DEFAULT_TP_BY_REGIME dict defined with all 6 regimes
    3. get_tp_threshold() method signature correct
    4. evaluate() method returns Decision with dynamic TP threshold
  </verify>
  <done>
    DynamicTakeProfit class exists with regime-based TP thresholds, integrates
    with EnhancedMarketRegimeDetector, and has configuration override support.
  </done>
</task>

<task type="auto">
  <name>Create trading_config.yaml with profit_targets section</name>
  <files>config/trading_config.yaml</files>
  <action>
    Create config/trading_config.yaml with profit_targets section:

    ```yaml
    # Trading Configuration
    # Dynamic profit targets by market regime

    profit_targets:
      # Regime-based take profit thresholds (percentage of max profit)
      # Lower = more defensive (lock profits earlier)
      crash: 0.40              # Very defensive - lock profits at 40%
      high_volatility: 0.50    # Defensive - lock profits at 50%
      normal: 0.80             # Default - let profits run to 80%
      low_volatility: 0.90     # Aggressive - let profits run to 90%
      trending: 0.85           # Trend following - allow more upside
      range_bound: 0.80        # Neutral - standard target

      # Partial profit taking
      partial_tp_enabled: true
      partial_tp_threshold: 0.50   # Take 50% of position at this threshold
      partial_tp_ratio: 0.50       # Close 50% of position

      # Override settings (optional)
      use_regime_tp: true      # Enable regime-based TP (false = use fixed 80%)
    ```

    Follow the same pattern as config/futures_config.yaml for consistency.
  </action>
  <verify>
    1. config/trading_config.yaml exists
    2. profit_targets section contains all 6 regimes
    3. Values match DEFAULT_TP_BY_REGIME in DynamicTakeProfit
    4. File is valid YAML (yaml.safe_load succeeds)
  </verify>
  <done>
    trading_config.yaml exists with profit_targets section, allows regime-based
    TP customization without code changes.
  </done>
</task>

<task type="auto">
  <name>Wire DynamicTakeProfit into DecisionEngine</name>
  <files>src/v6/strategy_builder/decision_engine/engine.py</files>
  <action>
    Update DecisionEngine to use DynamicTakeProfit instead of fixed TakeProfit.

    Changes needed:
    1. Import DynamicTakeProfit and EnhancedMarketRegimeDetector
    2. In __init__, replace TakeProfit instantiation with DynamicTakeProfit:
       - Pass EnhancedMarketRegimeDetector instance
       - Pass config path for trading_config.yaml
    3. Update rule priority (DynamicTakeProfit at 2.1, fixed TP at 2.0)
    4. Add logging to show which TP threshold is being used

    Pattern:
    ```python
    from v6.strategy_builder.decision_engine.protection_rules import (
        TakeProfit, StopLoss, DeltaRisk, DynamicTakeProfit
    )
    from v6.strategy_builder.decision_engine.enhanced_market_regime import (
        EnhancedMarketRegimeDetector
    )

    class DecisionEngine:
        def __init__(self, ...):
            # Existing code...
            self.regime_detector = EnhancedMarketRegimeDetector()
            self.take_profit_rule = DynamicTakeProfit(
                regime_detector=self.regime_detector,
                config_path="config/trading_config.yaml"
            )
            self.fixed_tp_rule = TakeProfit()  # Keep as fallback
    ```

    Ensure backward compatibility: fixed TP still available if regime detection fails.
  </action>
  <verify>
    1. DecisionEngine imports DynamicTakeProfit
    2. DecisionEngine.__init__ creates EnhancedMarketRegimeDetector
    3. DecisionEngine uses DynamicTakeProfit as primary TP rule
    4. Logging shows regime and TP threshold in decision output
  </verify>
  <done>
    DecisionEngine uses DynamicTakeProfit for regime-aware profit taking, logs
    show active regime and TP threshold, fallback to fixed TP on errors.
  </done>
</task>

</tasks>

<verification>
Overall phase checks:
1. Run Python syntax check: python -m py_compile src/v6/strategy_builder/decision_engine/protection_rules.py
2. Verify YAML valid: python -c "import yaml; yaml.safe_load(open('config/trading_config.yaml'))"
3. Test imports: python -c "from v6.strategy_builder.decision_engine.protection_rules import DynamicTakeProfit"
4. Check DecisionEngine instantiates with DynamicTakeProfit
5. Verify all 6 regimes have TP thresholds defined
</verification>

<success_criteria>
1. DynamicTakeProfit class returns correct TP threshold for each regime type
2. trading_config.yaml allows runtime customization of TP thresholds
3. DecisionEngine uses regime-aware TP in decision flow
4. Logging shows "Dynamic TP: regime=X, threshold=Y%" for each evaluation
5. No errors when EnhancedMarketRegimeDetector has no derived stats (uses defaults)
6. Backward compatible: falls back to 80% if regime detection fails
</success_criteria>

<output>
After completion, create `.planning/phases/09-trading-optimization/9-01-SUMMARY.md`
</output>
