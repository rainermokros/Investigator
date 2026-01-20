"""
Delta Lake Table Optimization

Provides utilities for optimizing Delta Lake tables:
- Z-ordering for better query performance
- Vacuum to remove old files
- Optimize file sizes

Z-ordering improves performance by co-locating data on frequently queried columns.
This reduces I/O for predicates and joins.

Usage:
    from v5.utils.delta_optimizer import optimize_table

    # Optimize with z-ordering on common query columns
    optimize_table(
        table_path="lake/strategy_executions",
        z_order_columns=["symbol", "status", "execution_date"]
    )
"""

import logging
from pathlib import Path
from typing import List, Optional

try:
    import deltalake as dl
    HAS_DELTALAKE = True
except ImportError:
    HAS_DELTALAKE = False
    logging.warning("deltalake not available")

logger = logging.getLogger(__name__)


# =============================================================================
# Z-Order Configuration
# =============================================================================

# Common z-order columns for each table
Z_ORDER_CONFIG = {
    "strategy_executions": ["symbol", "status", "execution_date"],
    "option_legs": ["strategy_execution_id", "status", "expiration"],
    "option_snapshots": ["symbol", "snapshot_date"],
    "market_data_daily": ["symbol", "date"],
    "features_normalized": ["symbol", "date"],
    "predictions": ["symbol", "date"],
    "rl_snapshots": ["episode_id", "timestamp"],
    "rl_entry_decisions": ["episode_id", "timestamp"],
}


# =============================================================================
# Delta Lake Optimization
# =============================================================================

def optimize_table(
    table_path: str,
    z_order_columns: Optional[List[str]] = None,
    vacuum: bool = True,
    retention_hours: Optional[int] = None,
    compact: bool = True,
    target_file_size: Optional[int] = None,
) -> dict:
    """
    Optimize a Delta Lake table.

    Args:
        table_path: Path to Delta Lake table
        z_order_columns: Columns to z-order (for better query performance)
        vacuum: Remove old files after optimization
        retention_hours: Hours to retain (default: 168 = 7 days)
        compact: Compact small files
        target_file_size: Target file size in bytes (default: 1GB)

    Returns:
        Dict with optimization statistics

    Example:
        optimize_table(
            "lake/strategy_executions",
            z_order_columns=["symbol", "status", "execution_date"],
            retention_hours=168
        )
    """
    if not HAS_DELTALAKE:
        logger.error("deltalake package not available")
        return {"success": False, "error": "deltalake not available"}

    logger.info(f"Optimizing Delta Lake table: {table_path}")

    try:
        dt = dl.DeltaTable(table_path)

        stats = {
            "table_path": table_path,
            "success": False,
        }

        # Get file stats before optimization
        before_files = dt.file_uris()
        stats["files_before"] = len(before_files)

        # Z-ordering
        if z_order_columns:
            logger.info(f"  Z-ordering on columns: {z_order_columns}")
            dt.optimize.z_order(columns=z_order_columns)
            stats["z_order_columns"] = z_order_columns

        # Compaction
        if compact:
            logger.info("  Compacting table...")
            dt.optimize.compact()
            stats["compacted"] = True

        # Vacuum (remove old files)
        if vacuum:
            retention_hours = retention_hours or 168  # 7 days default
            logger.info(f"  Vacuuming (retention={retention_hours}h)...")
            dt.vacuum(retention_hours=retention_hours)
            stats["vacuumed"] = True
            stats["retention_hours"] = retention_hours

        # Get file stats after optimization
        after_files = dt.file_uris()
        stats["files_after"] = len(after_files)
        stats["files_removed"] = stats["files_before"] - stats["files_after"]

        stats["success"] = True
        logger.info(
            f"  ✓ Optimization complete: "
            f"{stats['files_before']} → {stats['files_after']} files "
            f"({stats['files_removed']} removed)"
        )

        return stats

    except Exception as e:
        logger.error(f"Failed to optimize table {table_path}: {e}", exc_info=True)
        return {
            "table_path": table_path,
            "success": False,
            "error": str(e)
        }


def optimize_all_tables(
    lake_dir: str,
    z_order_config: dict = None,
    vacuum: bool = True,
) -> dict:
    """
    Optimize all Delta Lake tables in a directory.

    Args:
        lake_dir: Path to Delta Lake directory
        z_order_config: Z-order column config (default: Z_ORDER_CONFIG)
        vacuum: Remove old files

    Returns:
        Dict with optimization results for each table
    """
    if z_order_config is None:
        z_order_config = Z_ORDER_CONFIG

    logger.info(f"Optimizing all Delta Lake tables in: {lake_dir}")

    results = {}

    for table_name, z_order_cols in z_order_config.items():
        table_path = str(Path(lake_dir) / table_name)

        if not Path(table_path).exists():
            logger.warning(f"  Table not found: {table_name}")
            continue

        logger.info(f"\n{'='*60}")
        logger.info(f"Optimizing: {table_name}")
        logger.info(f"{'='*60}")

        results[table_name] = optimize_table(
            table_path=table_path,
            z_order_columns=z_order_cols,
            vacuum=vacuum,
        )

    return results


def get_table_stats(table_path: str) -> dict:
    """
    Get statistics about a Delta Lake table.

    Args:
        table_path: Path to Delta Lake table

    Returns:
        Dict with table statistics
    """
    try:
        dt = dl.DeltaTable(table_path)

        # Get file information
        files = list(dt.file_uris())
        file_sizes = []

        for file in files:
            try:
                file_path = Path(file.replace("file://", ""))
                if file_path.exists():
                    file_sizes.append(file_path.stat().st_size)
            except Exception:
                pass

        stats = {
            "table_path": table_path,
            "num_files": len(files),
            "total_size_mb": sum(file_sizes) / (1024 * 1024) if file_sizes else 0,
            "avg_file_size_mb": (sum(file_sizes) / len(file_sizes)) / (1024 * 1024) if file_sizes else 0,
            "version": dt.version(),
        }

        return stats

    except Exception as e:
        logger.error(f"Failed to get table stats {table_path}: {e}")
        return {
            "table_path": table_path,
            "error": str(e)
        }


# =============================================================================
# Scheduled Optimization
# =============================================================================

def should_optimize(table_path: str, threshold_files: int = 100) -> bool:
    """
    Check if a table needs optimization.

    Args:
        table_path: Path to Delta Lake table
        threshold_files: Minimum file count to trigger optimization

    Returns:
        True if optimization recommended
    """
    stats = get_table_stats(table_path)

    if "error" in stats:
        return False

    # Optimize if too many small files
    if stats["num_files"] >= threshold_files:
        return True

    # Optimize if average file size is too small (<100MB)
    if stats["avg_file_size_mb"] < 100:
        return True

    return False


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import sys
    from v5.config.constants import V5_LAKE_DIR

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    print("=" * 70)
    print("Delta Lake Table Optimization")
    print("=" * 70)

    lake_dir = str(V5_LAKE_DIR)

    # Test 1: Get table stats
    print(f"\n1. Table Statistics ({lake_dir}):")
    print(f"   Scanning for tables...")

    for table_name in Z_ORDER_CONFIG.keys():
        table_path = str(Path(lake_dir) / table_name)
        if Path(table_path).exists():
            stats = get_table_stats(table_path)
            print(f"\n   {table_name}:")
            print(f"     Files: {stats.get('num_files', 'N/A')}")
            print(f"     Size: {stats.get('total_size_mb', 0):.1f} MB")
            print(f"     Avg file: {stats.get('avg_file_size_mb', 0):.1f} MB")
            print(f"     Version: {stats.get('version', 'N/A')}")

            # Check if optimization needed
            if should_optimize(table_path):
                print(f"     ⚠ Optimization recommended")
            else:
                print(f"     ✓ Table is optimized")
        else:
            print(f"\n   {table_name}: Not found")

    # Test 2: Optimize tables (if requested)
    if len(sys.argv) > 1 and sys.argv[1] == "--optimize":
        print(f"\n2. Running optimization...")
        results = optimize_all_tables(lake_dir, vacuum=True)

        print(f"\n3. Optimization Results:")
        for table_name, result in results.items():
            if result["success"]:
                print(f"   ✓ {table_name}: {result['files_before']} → {result['files_after']} files")
            else:
                print(f"   ✗ {table_name}: {result.get('error', 'Unknown error')}")

    print("\n✓ Complete")
    print("\nUsage: python delta_optimizer.py --optimize")
