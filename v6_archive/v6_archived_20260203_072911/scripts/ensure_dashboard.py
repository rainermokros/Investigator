#!/usr/bin/env python3
"""
Dashboard Keeper - Ensures dashboard is always running

This script checks if the Streamlit dashboard is running and starts it
if it's not. Designed to be run from cron every 5-10 minutes.

Usage:
    python scripts/ensure_dashboard.py

Crontab entry (run every 5 minutes):
    */5 * * * * cd /home/bigballs/project/bot/v6 && python scripts/ensure_dashboard.py >> logs/dashboard_keeper.log 2>&1
"""

import os
import subprocess
import sys
from pathlib import Path

import psutil
from loguru import logger


def is_dashboard_running(port: int = 8501) -> bool:
    """
    Check if Streamlit dashboard is running on the specified port.

    Args:
        port: Port number to check

    Returns:
        True if dashboard is running
    """
    try:
        # Check if any process is listening on the port
        for conn in psutil.net_connections():
            if conn.laddr.port == port and conn.status == 'LISTEN':
                # Check if it's a Python process (likely Streamlit)
                try:
                    process = psutil.Process(conn.pid)
                    cmd = " ".join(process.cmdline())
                    if "streamlit" in cmd.lower():
                        logger.info(f"✓ Dashboard is running (PID: {conn.pid}, Port: {port})")
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

        logger.warning(f"✗ Dashboard not found on port {port}")
        return False

    except Exception as e:
        logger.error(f"Error checking dashboard status: {e}")
        return False


def start_dashboard(port: int = 8501) -> bool:
    """
    Start the Streamlit dashboard in background.

    Args:
        port: Port to run dashboard on

    Returns:
        True if started successfully
    """
    try:
        project_root = Path(__file__).parent.parent
        app_path = project_root / "src" / "v6" / "dashboard" / "app.py"

        if not app_path.exists():
            logger.error(f"Dashboard app not found: {app_path}")
            return False

        # Create log directory
        log_dir = project_root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        # Log file for dashboard output
        log_file = log_dir / "dashboard_output.log"

        # Build Streamlit command
        cmd = [
            sys.executable, "-m", "streamlit", "run",
            str(app_path),
            "--server.port", str(port),
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
        ]

        # Set environment
        env = os.environ.copy()
        env["PYTHONPATH"] = str(project_root) + ":" + env.get("PYTHONPATH", "")

        # Start dashboard in background
        process = subprocess.Popen(
            cmd,
            stdout=open(log_file, "a"),
            stderr=subprocess.STDOUT,
            env=env,
            cwd=str(project_root),
            start_new_session=True,  # Detach from parent process
        )

        # Give it a moment to start
        import time
        time.sleep(3)

        # Check if process is still running
        if process.poll() is None:
            logger.info(f"✓ Dashboard started successfully (PID: {process.pid}, Port: {port})")
            logger.info(f"  Logs: {log_file}")
            logger.info(f"  URL: http://localhost:{port}")
            return True
        else:
            logger.error(f"✗ Dashboard process exited (code: {process.returncode})")
            return False

    except Exception as e:
        logger.error(f"✗ Failed to start dashboard: {e}")
        return False


def main():
    """Main entry point."""
    # Configure logging
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/dashboard_keeper.log",
        rotation="10 MB",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}"
    )

    logger.info("=" * 70)
    logger.info("DASHBOARD KEEPER - Checking dashboard status")
    logger.info("=" * 70)

    # Configuration
    port = 8501

    # Check if dashboard is running
    if is_dashboard_running(port):
        logger.info("✓ Dashboard is healthy - no action needed")
        return 0

    # Dashboard not running - start it
    logger.warning("Dashboard is not running - attempting to start...")

    if start_dashboard(port):
        logger.info("✓ Dashboard keeper cycle complete")
        return 0
    else:
        logger.error("✗ Failed to start dashboard")
        return 1


if __name__ == "__main__":
    sys.exit(main())
