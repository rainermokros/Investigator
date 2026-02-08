#!/usr/bin/env python
"""
Run UnifiedQueueWorker with proper logging.
This is THE ONLY component that connects to IB Gateway.
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from loguru import logger
from v6.core.unified_queue_worker import UnifiedQueueWorker


async def main():
    """Run the unified queue worker."""
    logger.info("=" * 70)
    logger.info("STARTING UNIFIED QUEUE WORKER")
    logger.info("=" * 70)
    logger.info("This is the ONLY component that connects to IB Gateway")
    logger.info("All IB requests come through the queue")

    worker = UnifiedQueueWorker(
        ib_host='127.0.0.1',
        ib_port=4002,
        client_id=998,  # Use 998 temporarily (999 is stuck)
        batch_size=50,
        poll_interval=10
    )

    try:
        await worker.start()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.error(f"Worker failed: {e}", exc_info=True)
        raise
    finally:
        await worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
