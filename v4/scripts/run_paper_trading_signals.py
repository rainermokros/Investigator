#!/usr/bin/env python3
"""
V4 Paper Trading Signal Generator

Generates aggressive trading signals for paper trading practice.
Lower thresholds to generate MORE trades for testing stop-loss, take-profit, trailing stops.

Changes from production:
- Lower decision thresholds (40-50% instead of 70%)
- Always generates a recommendation (no "wait" unless all very low)
- Clear entry/exit/stops for testing

Usage:
    python3 v4/scripts/run_paper_trading_signals.py
"""

import sys
import json
from pathlib import Path

# Reuse the existing predictor
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from v4.scripts.run_hierarchical_predictions import HierarchicalPredictor

class PaperTradingSignalGenerator(HierarchicalPredictor):
    """Generate aggressive signals for paper trading practice."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # AGGRESSIVE THRESHOLDS for paper trading
        # Lower = more trades for practice
        self.entry_thresholds = {
            'PUT Spread': 0.40,      # 40% (vs 70% prod)
            'CALL Spread': 0.40,     # 40% (vs 70% prod)
            'Iron Condor': 0.35,    # 35% (vs 70% prod)
        }

        self.min_confidence = 0.30  # Minimum 30% to trade at all

    def generate_signals(self, symbol):
        """Generate paper trading signals with entry/stops."""
        # Get base predictions
        result = super().predict(symbol)
        if result is None:
            return None

        # Determine best strategy
        strategy_probs = result['strategy']
        regime_probs = result['regime']

        # Find highest probability ACTUAL strategy (exclude Wait)
        actual_strategies = {k: v for k, v in strategy_probs.items() if k != 'Wait'}
        best_strategy = max(actual_strategies.items(), key=lambda x: x[1])
        best_name, best_prob = best_strategy

        # Check if meets threshold
        threshold = self.entry_thresholds.get(best_name, 0.40)

        if best_prob >= threshold:
            action = "ENTER"
            confidence = "HIGH" if best_prob >= 0.60 else "MODERATE"
        elif best_prob >= self.min_confidence:
            action = "CONSIDER"
            confidence = "LOW"
        else:
            # Still recommend something for practice (lowest threshold)
            action = "PRACTICE"  # Low confidence but still enter for learning
            confidence = "VERY LOW"
            # Use minimum threshold
            threshold = self.min_confidence

        # Calculate stops based on regime
        bear_volatile = regime_probs['Bear Volatile']

        if bear_volatile > 0.30:
            # Falling knife - tighter stops
            stop_loss_pct = 0.02  # 2%
            take_profit_pct = 0.04  # 4%
            trailing_stop = True
            warning = "⚠️  FALLING KNIFE - Tight stops!"
        elif bear_volatile > 0.15:
            # Cautious
            stop_loss_pct = 0.03  # 3%
            take_profit_pct = 0.05  # 5%
            trailing_stop = True
            warning = ""
        else:
            # Normal regime
            stop_loss_pct = 0.05  # 5%
            take_profit_pct = 0.08  # 8%
            trailing_stop = True
            warning = ""

        # Build signal output
        signal = {
            'symbol': symbol,
            'timestamp': result['timestamp'],
            'action': action,
            'strategy': best_name,
            'probability': float(best_prob),
            'confidence': confidence,
            'regime': result['regime'],
            'risk_management': {
                'stop_loss_percent': stop_loss_pct,
                'take_profit_percent': take_profit_pct,
                'trailing_stop': trailing_stop,
                'max_hold_days': 24
            },
            'warning': warning
        }

        # Display
        print(f"\n{'='*70}")
        print(f"PAPER TRADING SIGNAL - {symbol}")
        print(f"{'='*70}")
        print(f"Action:        {action}")
        print(f"Strategy:       {best_name}")
        print(f"Probability:    {best_prob:.1%}")
        print(f"Confidence:     {confidence}")

        if action != "WAIT":
            print(f"\nRisk Management:")
            print(f"  Stop Loss:     {stop_loss_pct*100:.1f}%")
            print(f"  Take Profit:   {take_profit_pct*100:.1f}%")
            print(f"  Trailing Stop: {'Yes' if trailing_stop else 'No'}")
            print(f"  Max Hold:      24 days")

            if warning:
                print(f"\n{warning}")

        # Show regime context
        print(f"\nRegime Context:")
        top_regime = max(regime_probs.items(), key=lambda x: x[1])
        print(f"  {top_regime[0]}: {top_regime[1]:.1%}")

        return signal

    def generate_all_signals(self, symbols=None):
        """Generate signals for all symbols."""
        from datetime import datetime
        print("="*70)
        print("V4 PAPER TRADING SIGNAL GENERATOR")
        print("="*70)
        print("Aggressive thresholds for paper trading practice")
        print(f"Entry thresholds: PUT/CALL≥40%, Iron Condor≥35%")
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if symbols is None:
            symbols = ['SPY', 'QQQ', 'IWM']

        signals = {}
        trade_count = 0

        for symbol in symbols:
            signal = self.generate_signals(symbol)
            if signal:
                signals[symbol] = signal
                if signal['action'] in ['ENTER', 'CONSIDER']:
                    trade_count += 1

        # Save to JSON
        if signals:
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_file = self.output_dir / f"paper_trading_signals_{timestamp}.json"

            output_data = {
                'timestamp': signal['timestamp'],
                'signals': signals,
                'summary': {
                    'total_signals': len(signals),
                    'trade_signals': trade_count,
                    'mode': 'PAPER_TRADING_PRACTICE'
                }
            }

            with open(output_file, 'w') as f:
                json.dump(output_data, f, indent=2)

            print(f"\n{'='*70}")
            print(f"✓ Saved: {output_file}")

        # Summary
        print(f"\n{'='*70}")
        print("SIGNAL SUMMARY")
        print(f"{'='*70}")
        print(f"Signals generated: {len(signals)}")
        print(f"Trade signals:   {trade_count}")

        if trade_count > 0:
            print(f"\nToday's Trades:")
            for symbol, sig in signals.items():
                if sig['action'] in ['ENTER', 'CONSIDER']:
                    print(f"  {symbol}: {sig['strategy']} ({sig['action']}, {sig['confidence']} confidence)")

        print(f"{'='*70}")

        return len(signals) == len(symbols)


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description='V4 Paper Trading Signals - Aggressive for practice'
    )

    parser.add_argument(
        '--symbols',
        nargs='+',
        default=['SPY', 'QQQ', 'IWM'],
        help='Symbols (default: SPY QQQ IWM)'
    )

    args = parser.parse_args()

    # Create generator
    generator = PaperTradingSignalGenerator()

    # Generate signals
    success = generator.generate_all_signals(symbols=args.symbols)

    if success:
        print("\n✓ All signals generated successfully!")
        print("\nUse these signals to practice:")
        print("  - Stop loss execution")
        print("  - Take profit orders")
        print("  - Trailing stop logic")
        print("  - Position management")
        sys.exit(0)
    else:
        print("\n✗ Some signals failed")
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(0)
