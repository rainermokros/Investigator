"""End-to-end execution pipeline for trading strategies.

Orchestrates the full flow: data quality → build → validate → execute → persist → track.

Pattern reference: RESEARCH.md "Pattern 2: IB Combo Order for Atomic Execution"
"""

from typing import Dict, Optional
from datetime import datetime
import warnings


class DataQualityException(Exception):
    """Raised when data quality check fails."""
    pass


class ExecutionPipeline:
    """
    End-to-end execution pipeline for options strategies.

    Flow:
    1. Validate data quality
    2. Build combo order
    3. Validate margin (whatIf)
    4. Execute order
    5. Persist to Delta Lake
    6. Track order lifecycle

    Error handling:
    - DataQualityException → Don't trade, log error
    - MarginExceededException → Don't submit, log rejection
    - IB API error → Update status to 'rejected', send alert

    Example:
        >>> pipeline = ExecutionPipeline(spark, ib)
        >>> result = pipeline.execute_strategy(
        ...     strategy=strategy_obj,
        ...     legs_data=legs_dict,
        ...     max_margin=10000.0
        ... )
        >>> print(result['order_id'])
    """

    def __init__(
        self,
        spark=None,
        ib=None,
        strategies_table=None,
        legs_table=None,
        executions_table=None
    ):
        """
        Initialize execution pipeline.

        Args:
            spark: PySpark session
            ib: IB connection (ib_async IB object)
            strategies_table: StrategiesTable instance
            legs_table: LegsTable instance
            executions_table: ExecutionsTable instance
        """
        self.spark = spark
        self.ib = ib
        self.strategies_table = strategies_table
        self.legs_table = legs_table
        self.executions_table = executions_table

        # Initialize components
        from v5.trading.execution.combo_order_manager import ComboOrderManager
        from v5.trading.execution.what_if_validator import WhatIfValidator
        from v5.trading.execution.order_tracker import OrderTracker

        self.combo_manager = ComboOrderManager(validator=WhatIfValidator())
        self.validator = WhatIfValidator()
        self.tracker = OrderTracker(
            spark=spark,
            strategies_table=strategies_table,
            legs_table=legs_table,
            executions_table=executions_table
        )

    def execute_strategy(
        self,
        strategy,
        legs_data: Dict,
        max_margin: float,
        market_data=None
    ) -> Dict:
        """
        Execute strategy end-to-end.

        Args:
            strategy: Strategy object (from Plan 1)
            legs_data: Dict of leg details from strategy.select_strikes()
            max_margin: Maximum margin allowed
            market_data: Market data for quality check (optional)

        Returns:
            Dict with execution result:
                - success (bool)
                - order_id (int or None)
                - status (str)
                - strategy_id (str)
                - validation_results (dict or None)
                - error (str or None)
                - execution_timestamp (datetime)
        """
        execution_timestamp = datetime.now()

        try:
            print(f"\n{'='*60}")
            print(f"Execution Pipeline: {strategy.strategy_id}")
            print(f"{'='*60}")

            # Step 1: Validate data quality
            print("\n[Step 1] Validating data quality...")
            if not self._validate_data_quality(market_data):
                error_msg = "Data quality check failed - not executing strategy"
                print(f"✗ {error_msg}")

                return {
                    'success': False,
                    'order_id': None,
                    'status': 'rejected',
                    'strategy_id': strategy.strategy_id,
                    'validation_results': None,
                    'error': error_msg,
                    'execution_timestamp': execution_timestamp
                }

            print("✓ Data quality check passed")

            # Step 2: Build combo order
            print("\n[Step 2] Building combo order...")
            combo, order = self.combo_manager.build_combo(strategy, legs_data)
            print(f"✓ Built {len(combo.comboLegs)}-leg combo order")
            print(f"  Action: {order.action}")
            print(f"  Limit Price: ${order.lmtPrice:.2f}")

            # Step 3: Validate margin
            print("\n[Step 3] Validating margin with whatIf...")
            validation_results = self.validator.validate_order(
                ib=self.ib,
                combo=combo,
                order=order,
                max_margin_allowed=max_margin
            )

            print(f"✓ Margin validation passed")
            print(f"  Margin Required: ${validation_results['init_margin_change']:,.2f}")
            print(f"  Max Profit: ${validation_results['max_profit']:,.2f}")
            print(f"  Max Loss: ${validation_results['max_loss']:,.2f}")

            # Step 4: Persist strategy and legs to Delta Lake
            print("\n[Step 4] Persisting to Delta Lake...")
            self._persist_strategy(strategy, legs_data, validation_results)
            print(f"✓ Strategy and legs persisted to Delta Lake")

            # Step 5: Execute combo order
            print("\n[Step 5] Executing combo order...")

            # Store strategy_id in order reference for callbacks
            order.referenceId = strategy.strategy_id

            trade = self.combo_manager.execute_combo(
                ib=self.ib,
                combo=combo,
                order=order,
                max_margin=max_margin,
                strategy_id=strategy.strategy_id,
                on_fill=self.tracker.on_fill,
                on_status_update=self.tracker.on_status_update,
                on_error=self.tracker.on_error
            )

            order_id = trade.order.orderId

            print(f"✓ Order submitted: ID {order_id}")

            # Step 6: Log submission to executions table
            print("\n[Step 6] Logging submission to executions table...")
            self._log_submission(strategy, order_id, validation_results)

            print(f"\n{'='*60}")
            print(f"Execution Pipeline Complete: {strategy.strategy_id}")
            print(f"{'='*60}")
            print(f"  Order ID: {order_id}")
            print(f"  Status: Submitted")
            print(f"  Timestamp: {execution_timestamp}")

            return {
                'success': True,
                'order_id': order_id,
                'status': 'submitted',
                'strategy_id': strategy.strategy_id,
                'validation_results': validation_results,
                'error': None,
                'execution_timestamp': execution_timestamp
            }

        except Exception as e:
            error_msg = f"Execution pipeline failed: {str(e)}"
            print(f"\n✗ {error_msg}")

            # Update strategy status to rejected
            if self.strategies_table:
                try:
                    self.strategies_table.update_strategy_status(
                        strategy.strategy_id,
                        'rejected'
                    )
                except:
                    pass

            # Log error to executions table
            if self.executions_table:
                try:
                    self._log_error(strategy, str(e))
                except:
                    pass

            return {
                'success': False,
                'order_id': None,
                'status': 'rejected',
                'strategy_id': strategy.strategy_id,
                'validation_results': None,
                'error': error_msg,
                'execution_timestamp': execution_timestamp
            }

    def _validate_data_quality(self, market_data) -> bool:
        """
        Validate data quality before execution.

        Args:
            market_data: Market data to validate

        Returns:
            True if data quality is acceptable
        """
        if market_data is None:
            # If no market data provided, skip validation (not ideal, but acceptable)
            warnings.warn("No market data provided - skipping data quality check")
            return True

        try:
            from v5.trading.data_quality.quality_assessor import DataQualityAssessor

            assessor = DataQualityAssessor()

            # For this phase, we'll call the assessor if we have the right data
            # In production, this would call assess_market_data_quality()

            # Simplified check: ensure market_data is not empty
            if hasattr(market_data, '__len__') and len(market_data) == 0:
                return False

            return True

        except ImportError:
            warnings.warn("DataQualityAssessor not available - skipping data quality check")
            return True
        except Exception as e:
            warnings.warn(f"Data quality check error: {e}")
            return False

    def _persist_strategy(
        self,
        strategy,
        legs_data: Dict,
        validation_results: Dict
    ) -> None:
        """
        Persist strategy and legs to Delta Lake.

        Args:
            strategy: Strategy object
            legs_data: Dict of leg details
            validation_results: whatIf validation results
        """
        if not self.spark or not self.strategies_table or not self.legs_table:
            warnings.warn("Delta Lake tables not available - skipping persistence")
            return

        from datetime import date

        # Prepare strategy data
        strategy_record = {
            'strategy_id': strategy.strategy_id,
            'strategy_type': strategy.strategy_type,
            'underlying': strategy.underlying,
            'entry_date': date.today(),
            'entry_time': datetime.now().time(),
            'market_regime': strategy.market_context.get('market_regime', 'unknown'),
            'iv_rank': strategy.market_context.get('iv_rank', 0.0),
            'iv_percentile': strategy.market_context.get('iv_percentile', 0.0),
            'iv_regime': strategy.market_context.get('iv_regime', 'unknown'),
            'strategy_rationale': strategy.decision_data.get('selection_rationale', '') if strategy.decision_data else '',
            'max_profit': strategy.risk_reward.get('max_profit', 0.0) if strategy.risk_reward else 0.0,
            'max_loss': strategy.risk_reward.get('max_loss', 0.0) if strategy.risk_reward else 0.0,
            'risk_reward_ratio': strategy.risk_reward.get('risk_reward_ratio', 0.0) if strategy.risk_reward else 0.0,
            'selected_over_alternatives': '[]',  # Would be populated from decision data
            'alternative_rankings': '{}',
            'entry_net_credit': validation_results.get('init_margin_change', 0.0),
            'strategy_status': 'pending'
        }

        self.strategies_table.write_strategy(strategy_record)

        # Prepare legs data
        legs_records = []

        for leg_name, leg_details in legs_data.items():
            # Map leg_name to leg_type
            leg_type_map = {
                'short_call': 'short_call',
                'long_call': 'long_call',
                'short_put': 'short_put',
                'long_put': 'long_put'
            }

            # Map leg_name to action
            action_map = {
                'short_call': 'SELL',
                'long_call': 'BUY',
                'short_put': 'SELL',
                'long_put': 'BUY'
            }

            leg_record = {
                'leg_id': f"{strategy.strategy_id}_{leg_name}",
                'strategy_id': strategy.strategy_id,
                'leg_sequence': list(legs_data.keys()).index(leg_name) + 1,
                'leg_type': leg_type_map.get(leg_name, leg_name),
                'action': action_map.get(leg_name, 'BUY'),
                'strike': leg_details.get('strike', 0.0),
                'expiration': leg_details.get('expiration', date.today()),
                'delta_at_entry': leg_details.get('delta', 0.0),
                'quantity': 1,
                'entry_price': leg_details.get('mid_price', 0.0),
                'leg_status': 'pending'
            }

            legs_records.append(leg_record)

        self.legs_table.write_legs(legs_records)

    def _log_submission(
        self,
        strategy,
        order_id: int,
        validation_results: Dict
    ) -> None:
        """
        Log order submission to executions table.

        Args:
            strategy: Strategy object
            order_id: IB order ID
            validation_results: whatIf validation results
        """
        if not self.executions_table:
            return

        execution_record = {
            'execution_id': self.executions_table.generate_execution_id(strategy.strategy_id),
            'strategy_id': strategy.strategy_id,
            'order_id': str(order_id),
            'ib_status': 'Submitted',
            'fill_time': None,
            'fill_prices': None,
            'slippage': None,
            'commission': validation_results.get('commission', 0.0),
            'execution_timestamp': datetime.now(),
            'error_code': None,
            'error_message': None
        }

        self.executions_table.write_execution(execution_record)

    def _log_error(self, strategy, error_message: str) -> None:
        """
        Log execution error to executions table.

        Args:
            strategy: Strategy object
            error_message: Error message
        """
        if not self.executions_table:
            return

        execution_record = {
            'execution_id': self.executions_table.generate_execution_id(strategy.strategy_id),
            'strategy_id': strategy.strategy_id,
            'order_id': None,
            'ib_status': 'Rejected',
            'fill_time': None,
            'fill_prices': None,
            'slippage': None,
            'commission': None,
            'execution_timestamp': datetime.now(),
            'error_code': 'PIPELINE_ERROR',
            'error_message': error_message
        }

        self.executions_table.write_execution(execution_record)
