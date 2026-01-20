#!/usr/bin/env python3
"""
V5 Caretaker Bot - Main Entry Point

Started by crontab at 7:00 AM ET (DST-aware via run_at_et.py wrapper).
Synchronizes with IB server time, waits for market open,
monitors during market hours (9:30-16:00), exits at 16:01.

IMPORTANT: Timezone Handling
- Server: America/Bogota (GMT-5, no DST)
- NYSE: America/New_York (EST/EDT, observes DST)
- Solution: Use run_at_et.py wrapper for DST-aware scheduling

Usage:
    # Run manually (for testing)
    python v5/scripts/run_caretaker.py
    python v5/scripts/run_caretaker.py --dry-run

    # Crontab entry (DST-aware):
    0 7 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python -u /home/bigballs/project/bot/v5/scripts/run_at_et.py 7:0 /home/bigballs/project/bot/v5/scripts/run_caretaker.py >> /home/bigballs/project/bot/v5/logs/caretaker.log 2>&1

See: /home/bigballs/project/bot/v5/crontab.txt for complete schedule
"""

import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from v5.caretaker.caretaker_bot import CaretakerBot
from v5.config.caretaker_config import CARETAKER_CONFIG, validate_config


# =============================================================================
# Logging Configuration
# =============================================================================

def setup_logging():
    """Configure logging for caretaker bot."""
    log_dir = PROJECT_ROOT / "v5" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "caretaker.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )

    return logging.getLogger(__name__)


# =============================================================================
# Main Entry Point
# =============================================================================

async def main():
    """Main caretaker bot lifecycle with comprehensive error handling."""
    logger = setup_logging()

    logger.info("=" * 70)
    logger.info("CARETAKER BOT STARTING")
    logger.info("=" * 70)
    logger.info(f"Project root: {PROJECT_ROOT}")
    logger.info(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Parse command line arguments
    dry_run = "--dry-run" in sys.argv or "-d" in sys.argv

    if dry_run:
        logger.warning("DRY RUN MODE - No actual orders will be placed")

    bot = None

    try:
        # Validate configuration before starting
        logger.info("Validating caretaker configuration...")
        validate_config(CARETAKER_CONFIG)
        logger.info("✓ Configuration is valid")

        # Initialize caretaker bot with error handling
        # V5 uses Delta Lake for all data (strategy + RL logger)
        try:
            bot = CaretakerBot(
                config=CARETAKER_CONFIG,
                dry_run=dry_run,
                enable_rl_logger=True  # Enable V5 Delta Lake RL logger
            )
            logger.info("CaretakerBot initialized successfully (using Delta Lake for all data)")
        except Exception as e:
            logger.error(f"Failed to initialize CaretakerBot: {e}", exc_info=True)
            raise

        # Start caretaker bot with timeout handling
        # Add timeout to prevent indefinite hangs
        try:
            logger.info("Starting caretaker bot lifecycle...")
            await asyncio.wait_for(
                bot.start(),
                timeout=None  # No global timeout (bot manages its own lifecycle)
            )
        except asyncio.TimeoutError:
            logger.error("Bot start timed out")
            raise
        except ConnectionError as e:
            logger.error(f"IB connection failed: {e}", exc_info=True)
            logger.error("Ensure IB Gateway is running on port 4002")
            raise
        except Exception as e:
            logger.error(f"Error during bot execution: {e}", exc_info=True)
            raise

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt - shutting down...")

    except ConnectionError as e:
        logger.error(f"Connection error: {e}")
        logger.error("Check IB Gateway status and network connectivity")
        sys.exit(2)

    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)

    finally:
        # Cleanup
        if bot:
            try:
                # Give bot a chance to cleanup gracefully
                if hasattr(bot, 'cleanup'):
                    await bot.cleanup()
                    logger.info("Bot cleanup completed")
            except Exception as e:
                logger.warning(f"Error during cleanup: {e}")

    logger.info("Caretaker bot exited successfully")


if __name__ == "__main__":
    asyncio.run(main())
