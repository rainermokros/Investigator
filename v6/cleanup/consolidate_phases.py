#!/usr/bin/env python3
"""
Phase consolidation script - detects and consolidates duplicate planning phase directories.

This script scans the .planning/phases/ directory for potential duplicate directories,
such as:
- 06-options-strategies vs 6-options-strategies
- v6-* vs V6-* vs 6-* patterns
- Phases with similar names but different numbering

Usage:
    python -m v6.cleanup.consolidate_phases --dry-run
    python -m v6.cleanup.consolidate_phases --execute
"""

import argparse
import json
import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class PhaseConsolidator:
    """Detects and consolidates duplicate planning phase directories."""

    def __init__(self, planning_dir: str = ".planning/phases/"):
        self.planning_dir = Path(planning_dir)
        self.archive_dir = self.planning_dir / "archive"
        self.duplicates_found = []
        self.operations_log = []

    def normalize_name(self, name: str) -> str:
        """Normalize directory name for comparison."""
        # Remove leading zeros from numbers
        name = re.sub(r'\b0+(\d)', r'\1', name)
        # Convert to lowercase for comparison
        name = name.lower()
        # Remove common separators
        name = name.replace('-', '').replace('_', '')
        return name

    def calculate_similarity(self, name1: str, name2: str) -> float:
        """Calculate similarity between two directory names (0-1)."""
        norm1 = self.normalize_name(name1)
        norm2 = self.normalize_name(name2)

        if norm1 == norm2:
            return 1.0

        # Simple character overlap ratio
        set1 = set(norm1)
        set2 = set(norm2)
        intersection = len(set1 & set2)
        union = len(set1 | set2)

        if union == 0:
            return 0.0

        return intersection / union

    def get_directory_stats(self, dir_path: Path) -> Dict:
        """Get statistics about a directory."""
        if not dir_path.exists():
            return {}

        file_count = 0
        total_size = 0
        last_modified = 0

        try:
            for root, dirs, files in os.walk(dir_path):
                file_count += len(files)
                for file in files:
                    file_path = Path(root) / file
                    try:
                        total_size += file_path.stat().st_size
                        file_mtime = file_path.stat().st_mtime
                        if file_mtime > last_modified:
                            last_modified = file_mtime
                    except OSError:
                        pass

            last_modified_dt = datetime.fromtimestamp(last_modified) if last_modified else None

            return {
                "file_count": file_count,
                "total_size": total_size,
                "last_modified": last_modified_dt.isoformat() if last_modified_dt else None,
                "exists": True
            }
        except OSError as e:
            logger.warning(f"Error getting stats for {dir_path}: {e}")
            return {"exists": False, "error": str(e)}

    def scan_planning_directory(self) -> List[Dict]:
        """Scan planning directory for potential duplicates."""
        logger.info(f"Scanning {self.planning_dir} for duplicates...")

        if not self.planning_dir.exists():
            logger.error(f"Planning directory {self.planning_dir} does not exist")
            return []

        # Get all immediate subdirectories
        try:
            all_dirs = [
                d for d in self.planning_dir.iterdir()
                if d.is_dir() and not d.name.startswith('.')
            ]
        except OSError as e:
            logger.error(f"Error reading planning directory: {e}")
            return []

        logger.info(f"Found {len(all_dirs)} directories")

        # Check for duplicates
        duplicates = []
        processed = set()

        for dir1 in all_dirs:
            if dir1.name in processed:
                continue

            stats1 = self.get_directory_stats(dir1)

            for dir2 in all_dirs:
                if dir1 == dir2 or dir2.name in processed:
                    continue

                stats2 = self.get_directory_stats(dir2)

                # Calculate similarity
                similarity = self.calculate_similarity(dir1.name, dir2.name)

                # Consider as duplicate if similarity > 0.8 or names are very similar
                is_duplicate = (
                    similarity == 1.0 or  # Exact match after normalization
                    (similarity > 0.8 and dir1.name.lower() == dir2.name.lower())  # Case difference
                )

                if is_duplicate:
                    duplicates.append({
                        "name1": dir1.name,
                        "name2": dir2.name,
                        "path1": str(dir1),
                        "path2": str(dir2),
                        "similarity": similarity,
                        "stats1": stats1,
                        "stats2": stats2
                    })
                    processed.add(dir2.name)

            processed.add(dir1.name)

        self.duplicates_found = duplicates
        return duplicates

    def determine_keep_directory(self, dup: Dict) -> Tuple[str, str]:
        """Determine which directory to keep and which to archive.

        Returns: (keep_path, archive_path)
        """
        stats1 = dup["stats1"]
        stats2 = dup["stats2"]

        # Prefer directory with more files
        if stats1.get("file_count", 0) > stats2.get("file_count", 0):
            return dup["path1"], dup["path2"]
        elif stats2.get("file_count", 0) > stats1.get("file_count", 0):
            return dup["path2"], dup["path1"]

        # If file counts equal, prefer more recently modified
        if stats1.get("last_modified") and stats2.get("last_modified"):
            if stats1["last_modified"] > stats2["last_modified"]:
                return dup["path1"], dup["path2"]
            else:
                return dup["path2"], dup["path1"]

        # Default to first directory
        return dup["path1"], dup["path2"]

    def get_unique_files(self, keep_dir: str, archive_dir: str) -> List[Dict]:
        """Find files in archive_dir that don't exist in keep_dir."""
        keep_path = Path(keep_dir)
        archive_path = Path(archive_dir)

        unique_files = []

        if not keep_path.exists() or not archive_path.exists():
            return unique_files

        try:
            for root, dirs, files in os.walk(archive_path):
                for file in files:
                    archive_file = Path(root) / file
                    rel_path = archive_file.relative_to(archive_path)
                    keep_file = keep_path / rel_path

                    if not keep_file.exists():
                        unique_files.append({
                            "source": str(archive_file),
                            "relative_path": str(rel_path)
                        })
        except OSError as e:
            logger.warning(f"Error finding unique files: {e}")

        return unique_files

    def merge_unique_files(self, keep_dir: str, archive_dir: str) -> int:
        """Merge unique files from archive_dir into keep_dir."""
        unique_files = self.get_unique_files(keep_dir, archive_dir)
        merged_count = 0

        keep_path = Path(keep_dir)

        for file_info in unique_files:
            source = Path(file_info["source"])
            dest = keep_path / file_info["relative_path"]

            try:
                # Create parent directories if needed
                dest.parent.mkdir(parents=True, exist_ok=True)

                # Copy file
                shutil.copy2(source, dest)
                merged_count += 1
                logger.info(f"Merged: {file_info['relative_path']}")
            except OSError as e:
                logger.warning(f"Error merging {source}: {e}")

        return merged_count

    def archive_directory(self, dir_path: str) -> Optional[str]:
        """Archive a directory with timestamp."""
        path = Path(dir_path)
        if not path.exists():
            return None

        # Ensure archive directory exists
        self.archive_dir.mkdir(parents=True, exist_ok=True)

        # Create archive name with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_name = f"{path.name}_archived_{timestamp}"
        archive_path = self.archive_dir / archive_name

        try:
            # Move directory to archive
            shutil.move(str(path), str(archive_path))
            self.operations_log.append({
                "operation": "archive",
                "source": str(path),
                "destination": str(archive_path),
                "timestamp": datetime.now().isoformat()
            })
            logger.info(f"Archived: {path.name} -> {archive_name}")
            return str(archive_path)
        except OSError as e:
            logger.error(f"Error archiving {path}: {e}")
            return None

    def consolidate(self, execute: bool = False) -> Dict:
        """Consolidate duplicate directories.

        Args:
            execute: If False, only report what would be done (dry run)

        Returns:
            Summary of consolidation results
        """
        duplicates = self.scan_planning_directory()

        if not duplicates:
            return {
                "status": "no_duplicates",
                "duplicates_found": 0,
                "directories_consolidated": 0,
                "files_archived": 0
            }

        results = {
            "status": "dry_run" if not execute else "executed",
            "duplicates_found": len(duplicates),
            "directories_consolidated": 0,
            "files_merged": 0,
            "directories_archived": 0,
            "operations": []
        }

        for dup in duplicates:
            keep_dir, archive_dir = self.determine_keep_directory(dup)

            unique_files = self.get_unique_files(keep_dir, archive_dir)

            operation = {
                "keep": keep_dir,
                "archive": archive_dir,
                "unique_files_to_merge": len(unique_files)
            }

            if execute:
                # Merge unique files
                merged = self.merge_unique_files(keep_dir, archive_dir)
                operation["files_merged"] = merged
                results["files_merged"] += merged

                # Archive directory
                archived_path = self.archive_directory(archive_dir)
                if archived_path:
                    operation["archived_to"] = archived_path
                    results["directories_archived"] += 1
                    results["directories_consolidated"] += 1
            else:
                operation["dry_run"] = "Would merge and archive"

            results["operations"].append(operation)

        return results

    def save_log(self, log_file: str = "consolidation_log.json"):
        """Save operations log to file."""
        log_path = Path(log_file)
        try:
            with open(log_path, 'w') as f:
                json.dump(self.operations_log, f, indent=2)
            logger.info(f"Saved log to {log_path}")
        except OSError as e:
            logger.error(f"Error saving log: {e}")


def scan_planning_directory(planning_dir: str = ".planning/phases/") -> List[Dict]:
    """Standalone function to scan planning directory for duplicates.

    Args:
        planning_dir: Path to planning phases directory

    Returns:
        List of duplicate dictionaries with metadata
    """
    consolidator = PhaseConsolidator(planning_dir)
    return consolidator.scan_planning_directory()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Consolidate duplicate planning phase directories"
    )
    parser.add_argument(
        "--planning-dir",
        default=".planning/phases/",
        help="Path to planning phases directory"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without executing"
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute consolidation operations"
    )
    parser.add_argument(
        "--log-file",
        default="consolidation_log.json",
        help="Path to save operations log"
    )

    args = parser.parse_args()

    # Validate arguments
    if args.dry_run and args.execute:
        logger.error("Cannot specify both --dry-run and --execute")
        return 1

    if not args.dry_run and not args.execute:
        # Default to dry-run for safety
        args.dry_run = True
        logger.info("Defaulting to dry-run mode. Use --execute to perform operations.")

    # Run consolidation
    consolidator = PhaseConsolidator(args.planning_dir)
    results = consolidator.consolidate(execute=args.execute)

    # Print summary
    print("\n" + "="*60)
    print("CONSOLIDATION SUMMARY")
    print("="*60)
    print(f"Status: {results['status']}")
    print(f"Duplicates found: {results['duplicates_found']}")
    print(f"Directories consolidated: {results['directories_consolidated']}")
    print(f"Files merged: {results.get('files_merged', 0)}")
    print(f"Directories archived: {results.get('directories_archived', 0)}")

    if results.get('operations'):
        print("\nOperations:")
        for i, op in enumerate(results['operations'], 1):
            print(f"\n{i}. Keep: {op['keep']}")
            print(f"   Archive: {op['archive']}")
            print(f"   Unique files to merge: {op['unique_files_to_merge']}")
            if 'files_merged' in op:
                print(f"   Files merged: {op['files_merged']}")
            if 'archived_to' in op:
                print(f"   Archived to: {op['archived_to']}")
            if 'dry_run' in op:
                print(f"   {op['dry_run']}")

    print("="*60 + "\n")

    # Save log if execution occurred
    if args.execute:
        consolidator.save_log(args.log_file)

    return 0


if __name__ == "__main__":
    exit(main())
