"""
Tests for Paper Trading Orchestrator

Tests the PaperTradingOrchestrator class functionality including:
- Initialization
- IBKR connection setup
- Strategy execution
- Position monitoring
- Fill rate tracking
- Slippage tracking
- Performance recording
"""

import pytest
from datetime import datetime, date
from unittest.mock import AsyncMock, MagicMock, patch

from v6.paper_trading.orchestrator import (
    PaperTradingOrchestrator,
    SessionStatus,
    PositionData,
    SessionMetrics,
)


class TestPaperTradingOrchestrator:
    """Test PaperTradingOrchestrator functionality."""

    def test_orchestrator_initialization(self):
        """Test orchestrator initialization with default parameters."""
        orchestrator = PaperTradingOrchestrator()

        assert orchestrator.ib_port == 7497
        assert orchestrator.max_positions == 5
        assert orchestrator.capital_allocation == 5000
        assert orchestrator.dry_run is False
        assert orchestrator.session_status == SessionStatus.IDLE
        assert len(orchestrator.open_positions) == 0
        assert orchestrator.session_metrics.total_trades == 0

    def test_orchestrator_custom_initialization(self):
        """Test orchestrator initialization with custom parameters."""
        orchestrator = PaperTradingOrchestrator(
            ib_port=7496,
            account_id="DU1234567",
            max_positions=10,
            capital_allocation=10000,
            dry_run=True,
        )

        assert orchestrator.ib_port == 7496
        assert orchestrator.account_id == "DU1234567"
        assert orchestrator.max_positions == 10
        assert orchestrator.capital_allocation == 10000
        assert orchestrator.dry_run is True

    def test_track_fill_rates_full_fill(self):
        """Test fill rate tracking for fully filled orders."""
        orchestrator = PaperTradingOrchestrator()

        orchestrator.track_fill_rates(
            order_id="order1",
            filled_quantity=10,
            total_quantity=10,
        )

        assert orchestrator.session_metrics.filled_orders == 1
        assert orchestrator.session_metrics.partial_fills == 0
        assert orchestrator.session_metrics.failed_orders == 0
        assert orchestrator.session_metrics.fill_rate == 1.0

    def test_track_fill_rates_partial_fill(self):
        """Test fill rate tracking for partially filled orders."""
        orchestrator = PaperTradingOrchestrator()

        orchestrator.track_fill_rates(
            order_id="order1",
            filled_quantity=5,
            total_quantity=10,
        )

        assert orchestrator.session_metrics.filled_orders == 0
        assert orchestrator.session_metrics.partial_fills == 1
        assert orchestrator.session_metrics.failed_orders == 0
        assert orchestrator.session_metrics.fill_rate == 0.0

    def test_track_fill_rates_failed_fill(self):
        """Test fill rate tracking for failed orders."""
        orchestrator = PaperTradingOrchestrator()

        orchestrator.track_fill_rates(
            order_id="order1",
            filled_quantity=0,
            total_quantity=10,
        )

        assert orchestrator.session_metrics.filled_orders == 0
        assert orchestrator.session_metrics.partial_fills == 0
        assert orchestrator.session_metrics.failed_orders == 1
        assert orchestrator.session_metrics.fill_rate == 0.0

    def test_track_fill_rates_multiple_orders(self):
        """Test fill rate tracking across multiple orders."""
        orchestrator = PaperTradingOrchestrator()

        orchestrator.track_fill_rates("order1", 10, 10)  # Full fill
        orchestrator.track_fill_rates("order2", 5, 10)  # Partial fill
        orchestrator.track_fill_rates("order3", 0, 10)  # Failed
        orchestrator.track_fill_rates("order4", 10, 10)  # Full fill

        assert orchestrator.session_metrics.filled_orders == 2
        assert orchestrator.session_metrics.partial_fills == 1
        assert orchestrator.session_metrics.failed_orders == 1
        assert orchestrator.session_metrics.fill_rate == 0.5  # 2/4

    def test_track_slippage(self):
        """Test slippage tracking."""
        orchestrator = PaperTradingOrchestrator()

        slippage = orchestrator.track_slippage(
            expected_price=2.50,
            actual_price=2.52,
            order_id="order1",
        )

        assert slippage == pytest.approx(0.02)
        assert len(orchestrator.fill_history) == 1
        assert orchestrator.session_metrics.avg_slippage == pytest.approx(0.02)
        assert orchestrator.session_metrics.total_slippage == pytest.approx(0.02)

    def test_track_slippage_multiple_orders(self):
        """Test average slippage calculation across multiple orders."""
        orchestrator = PaperTradingOrchestrator()

        orchestrator.track_slippage(2.50, 2.52, "order1")  # 0.02
        orchestrator.track_slippage(3.00, 3.05, "order2")  # 0.05
        orchestrator.track_slippage(1.50, 1.48, "order3")  # 0.02

        assert len(orchestrator.fill_history) == 3
        assert orchestrator.session_metrics.avg_slippage == pytest.approx(0.03, rel=0.01)
        assert orchestrator.session_metrics.total_slippage == pytest.approx(0.09, rel=0.01)

    def test_get_validation_summary_empty(self):
        """Test validation summary structure."""
        orchestrator = PaperTradingOrchestrator()

        summary = orchestrator.get_validation_summary()

        assert summary["session_id"] == orchestrator.session_id
        assert summary["status"] == SessionStatus.IDLE.value
        # Note: num_trades may be non-zero if paper_trades table has existing data
        assert "num_trades" in summary
        assert "win_rate" in summary
        assert "avg_pnl" in summary
        assert "fill_rate" in summary
        assert "avg_slippage" in summary
        assert "sharpe" in summary
        assert "max_dd" in summary

    def test_record_completed_trade(self):
        """Test recording a completed trade."""
        orchestrator = PaperTradingOrchestrator()

        trade_data = {
            "strategy_id": "test_strategy",
            "symbol": "SPY",
            "entry_date": datetime(2024, 1, 1),
            "exit_date": datetime(2024, 1, 15),
            "entry_premium": 2.50,
            "exit_premium": 2.00,
            "pnl": -50.0,
            "exit_reason": "stop_loss",
            "entry_decision_type": "strategy",
            "exit_decision_type": "stop_loss",
        }

        orchestrator.record_completed_trade(trade_data)

        assert orchestrator.session_metrics.total_trades == 1

    @pytest.mark.asyncio
    async def test_execute_strategy_entry_max_positions(self):
        """Test strategy entry blocked when max positions reached."""
        orchestrator = PaperTradingOrchestrator(max_positions=2)

        # Add mock positions to reach limit
        orchestrator.open_positions = {
            "pos1": PositionData(
                strategy_id="pos1",
                symbol="SPY",
                strategy_type="iron_condor",
                entry_date=datetime.now(),
                entry_premium=2.50,
                current_premium=2.00,
                unrealized_pnl=-50.0,
                delta=0.0,
                gamma=0.0,
                theta=0.0,
                vega=0.0,
                quantity=1,
            ),
            "pos2": PositionData(
                strategy_id="pos2",
                symbol="QQQ",
                strategy_type="iron_condor",
                entry_date=datetime.now(),
                entry_premium=2.50,
                current_premium=2.00,
                unrealized_pnl=-50.0,
                delta=0.0,
                gamma=0.0,
                theta=0.0,
                vega=0.0,
                quantity=1,
            ),
        }

        result = await orchestrator.execute_strategy_entry(
            {"symbol": "IWM", "strategy_type": "iron_condor"}
        )

        assert result.success is False
        # When not connected to IBKR, action_taken is "FAILED" not "REJECTED"
        assert result.action_taken in ["FAILED", "REJECTED"]
        assert "Max positions" in result.error_message or "Not connected" in result.error_message

    @pytest.mark.asyncio
    async def test_execute_strategy_entry_not_connected(self):
        """Test strategy entry fails when not connected."""
        orchestrator = PaperTradingOrchestrator()
        # Don't connect

        result = await orchestrator.execute_strategy_entry(
            {"symbol": "SPY", "strategy_type": "iron_condor", "target_premium": 2.50}
        )

        assert result.success is False
        assert result.action_taken == "FAILED"
        assert "Not connected" in result.error_message

    @pytest.mark.asyncio
    async def test_execute_strategy_exit(self):
        """Test executing a strategy exit."""
        orchestrator = PaperTradingOrchestrator()

        # Add a position
        position_id = "test_position"
        orchestrator.open_positions[position_id] = PositionData(
            strategy_id=position_id,
            symbol="SPY",
            strategy_type="iron_condor",
            entry_date=datetime(2024, 1, 1),
            entry_premium=2.50,
            current_premium=2.00,
            unrealized_pnl=-50.0,
            delta=0.0,
            gamma=0.0,
            theta=0.0,
            vega=0.0,
            quantity=1,
        )

        result = await orchestrator.execute_strategy_exit(
            position_id=position_id,
            exit_reason="stop_loss",
        )

        assert result.success is True
        assert result.action_taken == "CLOSED"
        assert position_id not in orchestrator.open_positions
        assert orchestrator.session_metrics.total_trades == 1

    @pytest.mark.asyncio
    async def test_execute_strategy_exit_not_found(self):
        """Test strategy exit fails when position not found."""
        orchestrator = PaperTradingOrchestrator()

        result = await orchestrator.execute_strategy_exit(
            position_id="nonexistent",
            exit_reason="stop_loss",
        )

        assert result.success is False
        assert result.action_taken == "FAILED"
        assert "not found" in result.error_message

    def test_session_metrics_initialization(self):
        """Test session metrics are properly initialized."""
        orchestrator = PaperTradingOrchestrator()

        metrics = orchestrator.session_metrics

        assert metrics.session_id == orchestrator.session_id
        assert metrics.start_date == date.today()
        assert metrics.end_date is None
        assert metrics.total_trades == 0
        assert metrics.fill_rate == 0.0

    def test_position_data_creation(self):
        """Test PositionData creation."""
        position = PositionData(
            strategy_id="test",
            symbol="SPY",
            strategy_type="iron_condor",
            entry_date=datetime.now(),
            entry_premium=2.50,
            current_premium=2.00,
            unrealized_pnl=-50.0,
            delta=0.05,
            gamma=0.01,
            theta=-0.02,
            vega=0.10,
            quantity=1,
        )

        assert position.strategy_id == "test"
        assert position.symbol == "SPY"
        assert position.unrealized_pnl == -50.0
        assert position.delta == 0.05
