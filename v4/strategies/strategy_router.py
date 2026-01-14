"""
V4 Strategy Router

Routes ML predictions to appropriate options strategies based on probability bands.

Probability Bands:
    0.00 - 0.33 → Put Spread (bearish)
    0.33 - 0.66 → Iron Condor (neutral)
    0.66 - 1.00 → Call Spread (bullish)

Usage:
    from v4.strategies.strategy_router import StrategyRouter
    from v4.config import Config

    config = Config()
    router = StrategyRouter(config)
    signal = router.route(symbol='SPY', ml_probability=0.55, market_data={...})
"""

from v4.strategies.strategy_factory import get_factory
from v4.strategies.base_strategy import Signal
from typing import Dict, Any, Optional
from v4.utils.logging_setup import get_logger

logger = get_logger(__name__)


class StrategyRouter:
    """
    Routes ML predictions to appropriate options strategies.

    Probability Bands:
        0.00 - 0.33 → Put Spread (bearish)
        0.33 - 0.66 → Iron Condor (neutral)
        0.66 - 1.00 → Call Spread (bullish)

    Usage:
        router = StrategyRouter(config)
        signal = router.route(symbol='SPY', ml_probability=0.55, market_data={...})
    """

    def __init__(self, config: Any):
        """
        Initialize strategy router.

        Args:
            config: V4 configuration object

        Example:
            >>> router = StrategyRouter(config)
            >>> print(f"Has put_spread: {hasattr(router, 'put_spread')}")
            True
        """
        self.config = config
        self.factory = get_factory(config)

        # Create strategy instances
        self.put_spread = self.factory.create('put_spread')
        self.iron_condor = self.factory.create('iron_condor')
        self.call_spread = self.factory.create('call_spread')

        logger.info("StrategyRouter initialized with 3 strategies")

    def route(
        self,
        symbol: str,
        ml_probability: float,
        market_data: Dict[str, Any]
    ) -> Optional[Signal]:
        """
        Route ML probability to appropriate strategy.

        Args:
            symbol: Underlying symbol (SPY, QQQ, IWM)
            ml_probability: ML prediction probability (0.0-1.0)
            market_data: Market data for strategy analysis
                Required keys: symbol, price, option_chain, greeks
                Will add: ml_probability (automatically injected)

        Returns:
            Signal with TradeSignal from selected strategy, or None if no signal

        Routing Logic:
            probability < 0.33  → Put Spread (bearish)
            probability < 0.66  → Iron Condor (neutral)
            probability >= 0.66 → Call Spread (bullish)

        Example:
            >>> signal = router.route(
            ...     symbol='SPY',
            ...     ml_probability=0.55,
            ...     market_data={'price': 450.0, 'option_chain': {...}}
            ... )
            >>> if signal:
            ...     print(f"Strategy: {signal.trade_signal.metadata['strategy']}")
        """
        # Validate probability
        if not 0.0 <= ml_probability <= 1.0:
            logger.error(f"Invalid probability: {ml_probability}. Must be 0.0-1.0")
            return None

        # Add ML probability to market_data
        market_data['ml_probability'] = ml_probability
        market_data['symbol'] = symbol

        # Route to appropriate strategy
        if ml_probability < 0.33:
            # Bearish → Put Spread
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → PutSpreadStrategy")
            signals = self.put_spread.analyze(market_data)
        elif ml_probability < 0.66:
            # Neutral → Iron Condor
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → IronCondorStrategy")
            signals = self.iron_condor.analyze(market_data)
        else:
            # Bullish → Call Spread
            logger.info(f"Routing {symbol} (prob={ml_probability:.2f}) → CallSpreadStrategy")
            signals = self.call_spread.analyze(market_data)

        # Return first signal (or None)
        if signals:
            signal = signals[0]
            logger.info(f"Generated signal: {signal.trade_signal.action} for {symbol}")
            return signal
        else:
            logger.warning(f"No signal generated for {symbol} (prob={ml_probability:.2f})")
            return None

    def route_batch(
        self,
        predictions: Dict[str, float],
        market_data_loader: callable
    ) -> Dict[str, Optional[Signal]]:
        """
        Route multiple symbols in batch.

        Args:
            predictions: {symbol: ml_probability} dict
            market_data_loader: callable(symbol) → market_data dict

        Returns:
            {symbol: Signal} dict (None for symbols with no signal)

        Example:
            >>> predictions = {'SPY': 0.25, 'QQQ': 0.55, 'IWM': 0.75}
            >>> signals = router.route_batch(predictions, load_market_data)
            >>> print(f"SPY strategy: {signals['SPY'].trade_signal.metadata['strategy']}")
        """
        signals = {}

        for symbol, ml_probability in predictions.items():
            # Load market data for symbol
            market_data = market_data_loader(symbol)

            if market_data is None:
                logger.error(f"Failed to load market data for {symbol}")
                signals[symbol] = None
                continue

            # Route to strategy
            signal = self.route(symbol, ml_probability, market_data)
            signals[symbol] = signal

        return signals
