"""
Wheel Strategy Orchestrator - Complete Pipeline

This module orchestrates all four agents to execute the complete Wheel Strategy pipeline:
1. Universe Constructor (Agent 0)
2. Selection Engine (Agent 1)
3. Volatility Desk (Agent 2)
4. Math Core (Agent 3)
"""

from ib_async import IB
from typing import Dict, List, Optional
from datetime import datetime

from universe_constructor import UniverseConstructor
from selection_engine import SelectionEngine
from volatility_desk import VolatilityDesk
from math_core import MathCore


class WheelStrategy:
    """
    Complete Wheel Strategy orchestrator.

    Integrates all four agents:
    - Universe Constructor: Build tradeable universe
    - Selection Engine: Filter by quality and momentum
    - Volatility Desk: Quantify VRP and select strikes
    - Math Core: Calculate position sizes
    """

    def __init__(self, portfolio_value: float, tws_port: int = 7496,
                 db_path: str = '/home/bigballs/project/bot/db/ib_ulty.db'):
        """
        Initialize Wheel Strategy orchestrator.

        Args:
            portfolio_value: Total portfolio value in USD
            tws_port: TWS port for IB connection
            db_path: Path to SQLite database
        """
        self.portfolio_value = portfolio_value
        self.tws_port = tws_port
        self.db_path = db_path

        # Initialize IB connection
        self.ib = IB()
        self.ib.connect('127.0.0.1', tws_port, clientId=1)

        # Initialize all agents
        self.universe_constructor = UniverseConstructor(self.ib, db_path)
        self.selection_engine = SelectionEngine(db_path, tws_port)
        self.volatility_desk = VolatilityDesk(db_path, tws_port)
        self.math_core = MathCore(portfolio_value, db_path)

        print(f"✅ Wheel Strategy initialized")
        print(f"   Portfolio: ${portfolio_value:,.2f}")
        print(f"   IB Port: {tws_port}")

    def run_pipeline(self, existing_positions: List[Dict] = None) -> List[Dict]:
        """
        Execute complete Wheel Strategy pipeline.

        Returns:
            List of final trades to execute
        """
        print("\n" + "="*90)
        print("WHEEL STRATEGY PIPELINE - STARTING")
        print("="*90 + "\n")

        if existing_positions is None:
            existing_positions = []

        # ====================================================================
        # STEP 0: Universe Constructor
        # ====================================================================
        categorized_universe = self.universe_constructor.build_universe()

        total_symbols = sum(len(v) for v in categorized_universe.values())

        if total_symbols == 0:
            print("❌ No symbols in universe. Aborting pipeline.")
            return []

        # Combine all categories for screening
        full_universe = (
            categorized_universe['indices'] +
            categorized_universe['sector_etfs'] +
            categorized_universe['individual_stocks']
        )

        # ====================================================================
        # STEP 1: Selection Engine
        # ====================================================================
        qualified_stocks_df = self.selection_engine.screen_universe(
            full_universe,
            top_n=50
        )

        if qualified_stocks_df.empty:
            print("❌ No stocks passed selection. Aborting pipeline.")
            return []

        qualified_symbols = qualified_stocks_df['symbol'].tolist()

        # ====================================================================
        # STEP 2: Volatility Desk
        # ====================================================================
        trade_candidates = self.volatility_desk.analyze_trade_candidates(
            qualified_symbols
        )

        if not trade_candidates:
            print("❌ No trade candidates found. Aborting pipeline.")
            return []

        # Print Volatility Desk summary
        self.volatility_desk.print_summary(trade_candidates, top_n=10)

        # ====================================================================
        # STEP 3: Math Core
        # ====================================================================
        final_positions = self.math_core.calculate_position_sizes(
            trade_candidates,
            existing_positions
        )

        if not final_positions:
            print("❌ No positions sized. Aborting pipeline.")
            return []

        # Print Math Core summary
        self.math_core.print_summary(final_positions)

        # Save positions to database
        self.math_core.save_positions(final_positions)

        print("\n" + "="*90)
        print("WHEEL STRATEGY PIPELINE - COMPLETE")
        print("="*90 + "\n")

        return final_positions

    def execute_trades(self, positions: List[Dict], dry_run: bool = True):
        """
        Execute trades via IB API.

        Args:
            positions: List of positions to execute
            dry_run: If True, print orders but don't submit
        """
        print("\n" + "="*90)
        print("TRADE EXECUTION")
        print("="*90 + "\n")

        if not positions:
            print("No positions to execute")
            return

        for position in positions:
            symbol = position['symbol']
            strike = position['strike']
            quantity = position['quantity']
            dte = position['dte']

            # Calculate expiry date
            from datetime import timedelta
            expiry = (datetime.now() + timedelta(days=dte)).strftime('%Y%m%d')

            print(f"{'DRY RUN - ' if dry_run else ''}SELL TO OPEN:")
            print(f"   Symbol: {symbol}")
            print(f"   Strike: ${strike}")
            print(f"   Expiry: {expiry}")
            print(f"   Quantity: {quantity} contracts")
            print(f"   Premium: ${position['premium_collected']:,.2f}")
            print(f"   Position Size: ${position['position_size']:,.2f}")
            print(f"   Delta: {position['delta']:.2f}")
            print()

            if not dry_run:
                # Submit order via IB
                try:
                    from ib_async import Option, MarketOrder, LimitOrder

                    # Create option contract
                    option = Option(
                        symbol=symbol,
                        lastTradeDateOrContractMonth=expiry,
                        strike=strike,
                        right='P',  # Put
                        exchange='SMART'
                    )

                    # Qualify contract
                    qualified = self.ib.qualifyContracts(option)

                    if not qualified:
                        print(f"   ❌ Could not qualify contract for {symbol}")
                        continue

                    option = qualified[0]

                    # Create sell order (use limit order at bid)
                    # In production, you'd use a more sophisticated pricing approach
                    order = MarketOrder('SELL', quantity)

                    # Place order
                    trade = self.ib.placeOrder(option, order)
                    print(f"   ✅ Order placed: {trade}")

                except Exception as e:
                    print(f"   ❌ Error placing order: {e}")

        print("="*90 + "\n")

    def disconnect(self):
        """Disconnect from IB."""
        if self.ib.isConnected():
            self.ib.disconnect()
            print("Disconnected from IB")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()


def main():
    """
    Main execution function.
    """
    # Configuration
    PORTFOLIO_VALUE = 100_000  # $100,000 portfolio
    TWS_PORT = 7496

    # Run complete pipeline
    with WheelStrategy(PORTFOLIO_VALUE, TWS_PORT) as strategy:
        # Run pipeline
        positions = strategy.run_pipeline()

        if positions:
            # Execute trades (dry run by default)
            strategy.execute_trades(positions, dry_run=True)

            print(f"\n✅ Pipeline complete!")
            print(f"   Generated {len(positions)} trade(s)")
            print(f"   Total premium: ${sum(p['premium_collected'] for p in positions):,.2f}")
            print(f"   Total capital: ${sum(p['position_size'] for p in positions):,.2f}")
        else:
            print(f"\n⚠️  No trades generated")


if __name__ == '__main__':
    main()
