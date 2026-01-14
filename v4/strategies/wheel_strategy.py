"""
V4 Wheel Strategy

Classic Wheel Strategy: Sell cash-secured puts on quality stocks.

Strategy Logic:
1. Screen for quality stocks (fundamentals, technicals)
2. Select strikes below current price with adequate premium
3. Manage positions: hold until expiration or assignment
4. Reinvest profits into new positions

This strategy generates income from option premiums while aiming
to acquire quality stocks at lower prices.

Usage:
    from v4.strategies.wheel_strategy import WheelStrategy

    strategy = WheelStrategy(config)
    signals = strategy.analyze(market_data)
"""

from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import logging

from v4.strategies.base_strategy import (
    AbstractStrategy,
    Signal,
    SignalType,
    TradeSignal,
    TradeAction,
    StrategyError
)
from v4.utils.logging_setup import get_logger
from v4.utils.calculations import calculate_breakeven
from v4.utils.validators import validate_strike, validate_dte, validate_probability
from v4.config import Config


class WheelStrategy(AbstractStrategy):
    """
    Classic Wheel Strategy implementation.

    Sells cash-secured puts on quality underlying assets.

    Strategy Parameters:
        - target_delta: Target delta for strike selection (default: -0.30)
        - min_premium: Minimum premium to sell (default: $0.50)
        - max_dte: Maximum days to expiration (default: 45)
        - min_dte: Minimum days to expiration (default: 30)
        - quality_score_min: Minimum quality score (default: 70)

    Entry Conditions:
        - Underlying quality score ≥ threshold
        - Adequate premium available
        - Strike OTM with acceptable delta
        - Sufficient DTE

    Exit Conditions:
        - Expires worthless (keep full premium)
        - Close at 50% profit
        - Assignment (acquire shares)

    Risk Management:
        - Cash-secured (have capital to buy shares if assigned)
        - Position sizing based on account value
        - Maximum positions limit

    Attributes:
        config: V4 configuration object
        target_delta: Target delta for strike selection
        min_premium: Minimum premium to accept
        max_dte: Maximum DTE for options
        min_dte: Minimum DTE for options
    """

    def __init__(self, config: Config, **kwargs):
        """
        Initialize Wheel Strategy.

        Args:
            config: V4 configuration object
            **kwargs: Strategy-specific parameters:
                - target_delta: Target delta (default: -0.30)
                - min_premium: Minimum premium (default: 0.50)
                - max_dte: Maximum DTE (default: 45)
                - min_dte: Minimum DTE (default: 30)

        Example:
            >>> strategy = WheelStrategy(
            ...     config,
            ...     target_delta=-0.30,
            ...     min_premium=0.50,
            ...     max_dte=45
            ... )
        """
        super().__init__(config)

        # Strategy parameters
        self.target_delta = kwargs.get('target_delta', -0.30)
        self.min_premium = kwargs.get('min_premium', 0.50)
        self.max_dte = kwargs.get('max_dte', 45)
        self.min_dte = kwargs.get('min_dte', 30)

        # Metadata
        self.name = "WheelStrategy"
        self.description = "Classic wheel strategy selling cash-secured puts"
        self.parameters = {
            'target_delta': self.target_delta,
            'min_premium': self.min_premium,
            'max_dte': self.max_dte,
            'min_dte': self.min_dte,
            'max_positions': config.trading.max_positions,
            'capital_per_trade': config.trading.capital_per_trade
        }

        self.logger.info(
            f"WheelStrategy initialized: delta={self.target_delta}, "
            f"premium>${self.min_premium}, DTE={self.min_dte}-{self.max_dte}"
        )

    def analyze(
        self,
        market_data: Dict[str, Any],
        positions: List[Dict[str, Any]] = None
    ) -> List[Signal]:
        """
        Analyze market data and generate wheel strategy signals.

        Args:
            market_data: Dictionary with:
                - symbol: Underlying symbol
                - price: Current price
                - option_chain: Option chain data
                - quality_score: Fundamental quality score
                - technical_score: Technical strength score
            positions: Current positions

        Returns:
            List of Signal objects with trade signals

        Example:
            >>> signals = strategy.analyze({
            ...     'symbol': 'QQQ',
            ...     'price': 450.0,
            ...     'option_chain': {...},
            ...     'quality_score': 85
            ... })
        """
        signals = []

        try:
            # Extract market data
            symbol = market_data.get('symbol', 'QQQ')
            current_price = market_data.get('price', 0)
            option_chain = market_data.get('option_chain', {})
            quality_score = market_data.get('quality_score', 0)

            self.logger.debug(
                f"Analyzing {symbol} @ ${current_price:.2f}, "
                f"quality={quality_score:.1f}"
            )

            # Check entry conditions
            can_enter, reason = self._check_entry_conditions(
                symbol, current_price, quality_score, positions
            )

            if not can_enter:
                self.logger.debug(f"Entry blocked: {reason}")
                return signals

            # Select strike
            selected_strike = self._select_strike(
                symbol, current_price, option_chain
            )

            if not selected_strike:
                self.logger.debug("No suitable strike found")
                return signals

            # Calculate position size
            quantity = self.calculate_position_size(
                account_value=self.config.trading.capital_per_trade * self.config.trading.max_positions,
                risk_per_trade=0.01,
                entry_price=selected_strike.get('premium', 1.0)
            )

            # Generate trading signal
            trade_signal = TradeSignal(
                symbol=symbol,
                action=TradeAction.SELL_PUT,
                strike=selected_strike['strike'],
                expiration=selected_strike['expiration'],
                dte=selected_strike['dte'],
                premium=selected_strike['premium'],
                quantity=quantity,
                probability=selected_strike.get('probability'),
                confidence=selected_strike.get('confidence', 0.7),
                zone='WHEEL',
                reason=f"Wheel put on {symbol}: {reason}",
                metadata={
                    'delta': selected_strike.get('delta', 0),
                    'breakeven': calculate_breakeven(
                        selected_strike['strike'],
                        selected_strike['premium'],
                        'SELL_PUT'
                    ),
                    'quality_score': quality_score,
                    'strategy': 'wheel'
                }
            )

            # Validate signal
            signal = Signal(
                signal_type=SignalType.ENTRY,
                symbol=symbol,
                confidence=selected_strike.get('confidence', 0.7),
                reason=f"Wheel entry: {reason}",
                trade_signal=trade_signal,
                metadata={'strategy': 'wheel'}
            )

            signals.append(signal)

            self.logger.info(
                f"Generated wheel signal: {symbol} ${selected_strike['strike']} "
                f"@ ${selected_strike['premium']:.2f}"
            )

        except Exception as e:
            self.logger.error(f"Error analyzing market data: {e}")
            raise StrategyError(f"Analysis failed: {e}")

        return signals

    def _check_entry_conditions(
        self,
        symbol: str,
        current_price: float,
        quality_score: float,
        positions: List[Dict[str, Any]] = None
    ) -> Tuple[bool, str]:
        """
        Check if entry conditions are met.

        Args:
            symbol: Underlying symbol
            current_price: Current price
            quality_score: Fundamental quality score
            positions: Current positions

        Returns:
            (can_enter, reason) tuple
        """
        # Check quality score
        if quality_score < 70:
            return False, f"Quality score too low ({quality_score:.1f} < 70)"

        # Check max positions
        current_positions = len(positions) if positions else 0
        max_positions = self.config.trading.max_positions

        if current_positions >= max_positions:
            return False, f"Max positions reached ({current_positions}/{max_positions})"

        # Check if already have position in this symbol
        if positions:
            for pos in positions:
                # Position objects from IB have contract.symbol attribute
                pos_symbol = getattr(pos.contract, 'symbol', '') if hasattr(pos, 'contract') else ''
                if pos_symbol == symbol:
                    return False, f"Already have position in {symbol}"

        return True, "All conditions met"

    def _select_strike(
        self,
        symbol: str,
        current_price: float,
        option_chain: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Select optimal strike for wheel strategy.

        Args:
            symbol: Underlying symbol
            current_price: Current price
            option_chain: Option chain data

        Returns:
            Dictionary with strike details or None
        """
        if not option_chain:
            self.logger.warning("No option chain data available")
            return None

        # Get puts from option chain
        puts = option_chain.get('puts', [])

        if not puts:
            self.logger.warning("No puts available in option chain")
            return None

        # Filter by DTE
        valid_puts = [
            p for p in puts
            if self.min_dte <= p.get('dte', 0) <= self.max_dte
        ]

        if not valid_puts:
            self.logger.debug(
                f"No puts in DTE range {self.min_dte}-{self.max_dte}"
            )
            return None

        # Filter by premium
        valid_puts = [
            p for p in valid_puts
            if p.get('bid', 0) >= self.min_premium
        ]

        if not valid_puts:
            self.logger.debug(
                f"No puts with premium >= ${self.min_premium}"
            )
            return None

        # Filter by delta (target -0.30 ± 0.10)
        valid_puts = [
            p for p in valid_puts
            if -0.40 <= p.get('delta', 0) <= -0.20
        ]

        if not valid_puts:
            # Fall back to OTM puts only
            valid_puts = [p for p in puts if p.get('strike', 0) < current_price]

        if not valid_puts:
            self.logger.debug("No OTM puts available")
            return None

        # Select put closest to target delta
        best_put = min(
            valid_puts,
            key=lambda p: abs(p.get('delta', 0) - self.target_delta)
        )

        # Calculate confidence based on delta and premium
        delta = best_put.get('delta', 0)
        premium = best_put.get('bid', 0)

        # Higher confidence for closer delta and higher premium
        delta_score = 1 - abs(delta - self.target_delta)
        premium_score = min(premium / 2.0, 1.0)  # Normalize to 0-1
        confidence = (delta_score * 0.6 + premium_score * 0.4)

        return {
            'strike': best_put.get('strike'),
            'expiration': best_put.get('expiration'),
            'dte': best_put.get('dte'),
            'premium': best_put.get('bid'),
            'delta': delta,
            'confidence': confidence,
            'probability': abs(delta)  # Approximate
        }

    def calculate_position_size(
        self,
        account_value: float,
        risk_per_trade: float,
        entry_price: float,
        stop_loss: float = None
    ) -> int:
        """
        Calculate wheel strategy position size.

        For wheel strategy, uses capital_per_trade from config
        rather than risk-based calculation.

        Args:
            account_value: Total account value
            risk_per_trade: Risk per trade (not used for wheel)
            entry_price: Entry premium
            stop_loss: Stop loss (not used for wheel)

        Returns:
            Number of contracts
        """
        capital_per_trade = self.config.trading.capital_per_trade

        # Calculate contracts based on capital allocation
        # Wheel is cash-secured, so we need capital for potential assignment
        contracts = int(capital_per_trade / (entry_price * 100))

        # Ensure at least 1 contract if we have enough capital
        if capital_per_trade >= entry_price * 100:
            return max(1, contracts)

        return 0

    def generate_exit_signals(
        self,
        positions: List[Dict[str, Any]]
    ) -> List[Signal]:
        """
        Generate exit signals for existing positions.

        Args:
            positions: List of current positions

        Returns:
            List of exit signals

        Example:
            >>> exit_signals = strategy.generate_exit_signals(positions)
        """
        signals = []

        for position in positions:
            symbol = position.get('symbol')
            entry_price = position.get('entry_price', 0)
            current_price = position.get('current_price', 0)
            strike = position.get('strike', 0)
            dte = position.get('dte', 0)

            # Calculate P&L
            pnl_pct = (entry_price - current_price) / entry_price * 100 if entry_price > 0 else 0

            # Exit condition 1: 50% profit target
            if pnl_pct >= 50:
                signals.append(Signal(
                    signal_type=SignalType.EXIT,
                    symbol=symbol,
                    confidence=0.9,
                    reason=f"Profit target reached: {pnl_pct:.1f}%",
                    metadata={'exit_reason': 'profit_target', 'pnl_pct': pnl_pct}
                ))

            # Exit condition 2: Close to expiration
            elif dte <= self.config.strategy.dte_exit:
                signals.append(Signal(
                    signal_type=SignalType.EXIT,
                    symbol=symbol,
                    confidence=0.8,
                    reason=f"Near expiration: {dte} DTE",
                    metadata={'exit_reason': 'dte_exit', 'dte': dte}
                ))

        return signals
