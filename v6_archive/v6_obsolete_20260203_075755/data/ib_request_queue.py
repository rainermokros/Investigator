"""
Unified IB Request Queue - Single Channel for All IB Gateway Requests

This is THE ONLY queue system for V6. All IB Gateway requests go through this queue:
- Option chain collection
- Futures snapshot collection
- Historical market bars
- Position updates

Benefits:
- ONE IB connection point (UnifiedQueueWorker)
- ONE monitoring point (all requests visible)
- Batch processing (conserve streaming slots)
- Simple architecture (no more V5 complexity!)

Usage:
    from v6.data.ib_request_queue import IBRequestQueue

    queue = IBRequestQueue()

    # Queue option chain request
    request_id = await queue.insert(
        request_type="option_chain",
        symbol="SPY",
        priority=2,
        parameters={"dte": 45},
        result_table="option_snapshots"
    )

    # Queue futures request
    request_id = await queue.insert(
        request_type="futures_snapshot",
        symbol="ES",
        priority=2,
        parameters={},
        result_table="futures_snapshots"
    )
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Any

import polars as pl
from loguru import logger


class RequestType(str, Enum):
    """Types of IB requests."""
    OPTION_CHAIN = "option_chain"           # Fetch option chain
    FUTURES_SNAPSHOT = "futures_snapshot"   # Fetch futures data
    MARKET_BARS = "market_bars"             # Fetch historical bars
    POSITION_UPDATE = "position_update"     # Update position data


class QueueStatus(str, Enum):
    """Status of queued request."""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class Priority(str, Enum):
    """Request priority levels."""
    IMMEDIATE = 1      # Process immediately (active positions)
    NORMAL = 2         # Normal priority (routine data collection)
    BACKGROUND = 3     # Background (historical data, low priority)


@dataclass(slots=True)
class IBRequest:
    """
    Unified IB request via queue.

    All IB Gateway requests use this format:
    - Data collection (options, futures, market bars)
    - Position updates
    - Everything!
    """
    request_id: str
    request_type: str          # RequestType enum value
    symbol: str
    priority: int              # Priority enum value (1=immediate, 2=normal, 3=background)
    status: str                # QueueStatus enum value
    parameters: dict           # Request-specific parameters
    result_table: str          # Where to save result (Delta Lake table name)
    created_at: datetime
    updated_at: datetime
    result_data: Optional[dict] = None
    error_message: Optional[str] = None


class IBRequestQueue:
    """
    Unified queue for ALL IB Gateway requests.

    This replaces:
    - PositionQueue (merged)
    - DataCollector (use queue instead)
    - Direct IB connections (use queue instead)

    **Schema:**
    - request_id: UUID (unique identifier)
    - request_type: option_chain, futures_snapshot, market_bars, position_update
    - symbol: Underlying symbol (SPY, QQQ, IWM, ES, NQ, RTY)
    - priority: 1 (immediate), 2 (normal), 3 (background)
    - status: PENDING, PROCESSING, SUCCESS, FAILED
    - parameters: JSON with request params (strike, expiry, interval, etc.)
    - result_table: Target Delta Lake table for results
    - created_at, updated_at: Timestamps
    - result_data: Cached result data (when SUCCESS)
    - error_message: Error details (when FAILED)
    """

    def __init__(self, delta_lake_path: str = "data/lake/ib_request_queue"):
        """
        Initialize unified IB request queue.

        Args:
            delta_lake_path: Path to Delta Lake table
        """
        self.delta_lake_path = Path(delta_lake_path)
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize queue (create table if not exists)."""
        if self._initialized:
            return

        if not self.delta_lake_path.exists():
            self._create_table()
            logger.info(f"✓ Created ib_request_queue table: {self.delta_lake_path}")

        self._initialized = True

    async def insert(
        self,
        request_type: str,
        symbol: str,
        parameters: dict,
        result_table: str,
        priority: int = Priority.NORMAL.value
    ) -> str:
        """
        Insert IB request into queue.

        Args:
            request_type: Type of request (RequestType enum)
            symbol: Underlying symbol
            parameters: Request parameters (JSON-serializable dict)
            result_table: Target Delta Lake table name
            priority: Priority level (default: NORMAL)

        Returns:
            request_id: UUID of queued request
        """
        # Ensure queue exists
        await self.initialize()

        # Generate request ID
        request_id = str(uuid.uuid4())
        now = datetime.now()

        # Create record
        record = {
            'request_id': request_id,
            'request_type': request_type,
            'symbol': symbol,
            'priority': int(priority),  # Ensure int type
            'status': QueueStatus.PENDING.value,
            'parameters': str(parameters),  # Store as string for Delta Lake
            'result_table': result_table,
            'created_at': now.isoformat(),
            'updated_at': now.isoformat(),
            'result_data': None,
            'error_message': None
        }

        # Insert into Delta Lake
        try:
            import deltalake as dl

            # Use explicit schema
            df = pl.DataFrame({
                'request_id': [record['request_id']],
                'request_type': [record['request_type']],
                'symbol': [record['symbol']],
                'priority': [record['priority']],
                'status': [record['status']],
                'parameters': [record['parameters']],
                'result_table': [record['result_table']],
                'created_at': [record['created_at']],
                'updated_at': [record['updated_at']],
                'result_data': [None],
                'error_message': [None]
            }, schema={
                'request_id': pl.String,
                'request_type': pl.String,
                'symbol': pl.String,
                'priority': pl.Int64,
                'status': pl.String,
                'parameters': pl.String,
                'result_table': pl.String,
                'created_at': pl.String,
                'updated_at': pl.String,
                'result_data': pl.String,
                'error_message': pl.String
            })

            dl.write_deltalake(
                str(self.delta_lake_path),
                df,
                mode='append'
            )

            logger.info(f"✓ Queued {request_type} request: {symbol} (priority: {priority}, id: {request_id[:8]})")
            return request_id

        except Exception as e:
            logger.error(f"Failed to insert into queue: {e}")
            raise

    async def get_batch(
        self,
        limit: int = 50,
        priority: Optional[int] = None
    ) -> List[IBRequest]:
        """
        Get batch of pending requests for processing.

        Args:
            limit: Max requests to return (default: 50)
            priority: Filter by priority (None = all priorities)

        Returns:
            List of IBRequest objects (sorted by priority, then created_at)
        """
        try:
            import deltalake as dl

            dt = dl.DeltaTable(str(self.delta_lake_path))
            df = pl.from_pandas(dt.to_pandas())

            # Filter PENDING requests
            batch_df = df.filter(pl.col("status") == QueueStatus.PENDING.value)

            # Filter by priority if specified
            if priority is not None:
                batch_df = batch_df.filter(pl.col("priority") == priority)

            # Sort by priority (1 first), then created_at (oldest first)
            batch_df = batch_df.sort(["priority", "created_at"])

            # Take limit
            batch_df = batch_df.head(limit)

            # Update status to PROCESSING
            request_ids = batch_df["request_id"].to_list()
            if request_ids:
                await self._update_status(request_ids, QueueStatus.PROCESSING)

            # Convert to IBRequest objects
            result = []
            for row in batch_df.to_dicts():
                # Parse parameters back to dict
                try:
                    import json
                    params = json.loads(row["parameters"])
                except:
                    params = {}

                result.append(IBRequest(
                    request_id=row["request_id"],
                    request_type=row["request_type"],
                    symbol=row["symbol"],
                    priority=row["priority"],
                    status=QueueStatus(row["status"]),
                    parameters=params,
                    result_table=row["result_table"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                    result_data=row.get("result_data"),
                    error_message=row.get("error_message")
                ))

            logger.info(f"✓ Retrieved {len(result)} requests from queue (priority: {priority})")
            return result

        except Exception as e:
            logger.error(f"Failed to get batch from queue: {e}")
            return []

    async def mark_success(
        self,
        request_id: str,
        result_data: Optional[dict] = None
    ) -> None:
        """
        Mark request as successfully processed.

        Args:
            request_id: Request ID to mark successful
            result_data: Optional result data to cache
        """
        await self._update_status(
            [request_id],
            QueueStatus.SUCCESS,
            result_data=result_data
        )
        logger.info(f"✓ Marked {request_id[:8]} as SUCCESS")

    async def mark_failed(
        self,
        request_id: str,
        error_message: str
    ) -> None:
        """
        Mark request as failed.

        Args:
            request_id: Request ID that failed
            error_message: Human-readable error message
        """
        await self._update_status(
            [request_id],
            QueueStatus.FAILED,
            error_message=error_message
        )
        logger.warning(f"✗ Marked {request_id[:8]} as FAILED: {error_message}")

    async def mark_success_batch(
        self,
        updates: List[tuple[str, Optional[dict]]]
    ) -> None:
        """
        Mark multiple requests as successful (batch update).

        Args:
            updates: List of (request_id, result_data) tuples
        """
        for request_id, result_data in updates:
            await self.mark_success(request_id, result_data)

    async def mark_failed_batch(
        self,
        updates: List[tuple[str, str]]
    ) -> None:
        """
        Mark multiple requests as failed (batch update).

        Args:
            updates: List of (request_id, error_message) tuples
        """
        for request_id, error_message in updates:
            await self.mark_failed(request_id, error_message)

    async def get_queue_stats(self) -> dict:
        """
        Get queue statistics.

        Returns:
            Dict with queue stats: pending, processing, success, failed counts
        """
        try:
            import deltalake as dl

            dt = dl.DeltaTable(str(self.delta_lake_path))
            df = pl.from_pandas(dt.to_pandas())

            if len(df) == 0:
                return {"pending": 0, "processing": 0, "success": 0, "failed": 0}

            stats = df.group_by("status").agg(
                pl.len().alias("count")
            ).to_dict(as_dict=False)

            result = {
                "pending": 0,
                "processing": 0,
                "success": 0,
                "failed": 0
            }

            for row in stats:
                result[row["status"]] = row["count"]

            return result

        except Exception as e:
            logger.error(f"Failed to get queue stats: {e}")
            return {"pending": 0, "processing": 0, "success": 0, "failed": 0}

    async def _update_status(
        self,
        request_ids: List[str],
        status: QueueStatus,
        result_data: Optional[dict] = None,
        error_message: Optional[str] = None
    ) -> None:
        """
        Update status of queued requests.

        Uses delete + insert pattern (Delta Lake doesn't support MERGE).

        Args:
            request_ids: List of request IDs to update
            status: New status
            result_data: Optional result data
            error_message: Optional error message
        """
        try:
            import deltalake as dl
            import json

            dt = dl.DeltaTable(str(self.delta_lake_path))

            # Read current data
            df = pl.from_pandas(dt.to_pandas())

            # Filter records to update
            to_update = df.filter(pl.col("request_id").is_in(request_ids))

            # Delete old records
            for request_id in request_ids:
                dt.delete(predicate=f"request_id = '{request_id}'")

            # Update status and re-insert
            now = datetime.now().isoformat()

            updated = to_update.with_columns(
                status=pl.lit(status.value),
                updated_at=pl.lit(now)
            )

            if result_data is not None:
                updated = updated.with_columns(
                    result_data=pl.lit(json.dumps(result_data))
                )

            if error_message is not None:
                updated = updated.with_columns(
                    error_message=pl.lit(error_message)
                )

            # Append updated records
            if len(updated) > 0:
                dl.write_deltalake(
                    str(self.delta_lake_path),
                    updated,
                    mode='append'
                )

        except Exception as e:
            logger.error(f"Failed to update queue status: {e}")

    def _create_table(self) -> None:
        """Create ib_request_queue Delta Lake table."""
        import deltalake as dl

        # Create empty table with proper schema
        df = pl.DataFrame({
            'request_id': pl.Series([], dtype=pl.String),
            'request_type': pl.Series([], dtype=pl.String),
            'symbol': pl.Series([], dtype=pl.String),
            'priority': pl.Series([], dtype=pl.Int64),
            'status': pl.Series([], dtype=pl.String),
            'parameters': pl.Series([], dtype=pl.String),
            'result_table': pl.Series([], dtype=pl.String),
            'created_at': pl.Series([], dtype=pl.String),
            'updated_at': pl.Series([], dtype=pl.String),
            'result_data': pl.Series([], dtype=pl.String),
            'error_message': pl.Series([], dtype=pl.String)
        })

        dl.write_deltalake(
            str(self.delta_lake_path),
            df,
            mode='overwrite'
        )

        logger.info(f"✓ Created ib_request_queue table: {self.delta_lake_path}")
