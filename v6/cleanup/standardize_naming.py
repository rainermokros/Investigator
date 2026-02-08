#!/usr/bin/env python3
"""
Naming convention standardization script - detects and fixes naming inconsistencies.

This script scans the codebase for naming convention violations:
- Files: snake_case (lowercase_with_underscores)
- Classes: CapWords (PascalCase)
- Functions/variables: snake_case
- Constants: UPPER_CASE_WITH_UNDERSCORES
- Private: _leading_underscore

Usage:
    python -m v6.cleanup.standardize_naming --scan
    python -m v6.cleanup.standardize_naming --fix
"""

import argparse
import ast
import json
import logging
import os
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NamingAnalyzer:
    """Analyze and fix naming convention violations in Python code."""

    # Conventions
    FILE_PATTERN = re.compile(r'^[a-z][a-z0-9_]*\.py$')  # snake_case.py
    CLASS_PATTERN = re.compile(r'^[A-Z][a-zA-Z0-9]*$')  # CapWords
    FUNCTION_PATTERN = re.compile(r'^[a-z][a-z0-9_]*$')  # snake_case
    CONSTANT_PATTERN = re.compile(r'^[A-Z][A-Z0-9_]*$')  # UPPER_CASE

    # Exclude patterns
    EXCLUDE_FILES = {'__init__.py', 'test_*.py', '*_test.py', 'conftest.py'}
    EXCLUDE_DIRS = {'.git', '__pycache__', '.pytest_cache', '.mypy_cache', 'node_modules', '.venv', 'venv', 'env'}

    def __init__(self, codebase_path: str = "v6/src"):
        self.codebase_path = Path(codebase_path)
        self.violations = {
            'files': [],
            'classes': [],
            'functions': [],
            'variables': [],
            'constants': []
        }
        self.rename_map = {}

    def is_excluded_file(self, file_path: Path) -> bool:
        """Check if file should be excluded from analysis."""
        file_name = file_path.name

        # Check exact matches
        if file_name in self.EXCLUDE_FILES:
            return True

        # Check patterns
        for pattern in self.EXCLUDE_FILES:
            if '*' in pattern:
                base_pattern = pattern.replace('*', '.*')
                if re.match(base_pattern, file_name):
                    return True

        return False

    def scan_file_naming(self, root_dir: Path) -> List[Dict]:
        """Scan for file naming violations."""
        violations = []

        if not root_dir.exists():
            logger.warning(f"Directory {root_dir} does not exist")
            return violations

        for py_file in root_dir.rglob("*.py"):
            # Skip excluded files
            if self.is_excluded_file(py_file):
                continue

            # Skip excluded directories
            if any(excluded in py_file.parts for excluded in self.EXCLUDE_DIRS):
                continue

            # Check file name
            if not self.FILE_PATTERN.match(py_file.name):
                violations.append({
                    'path': str(py_file),
                    'name': py_file.name,
                    'issue': 'File name not snake_case',
                    'suggested': self.suggest_file_name(py_file.name)
                })

        return violations

    def suggest_file_name(self, name: str) -> str:
        """Suggest snake_case name for a file."""
        # Remove .py extension
        base = name.replace('.py', '')

        # Convert CamelCase to snake_case
        suggested = re.sub(r'(?<!^)(?=[A-Z])', '_', base).lower()

        # Remove multiple underscores
        suggested = re.sub(r'_+', '_', suggested)

        return suggested + '.py'

    def scan_python_code(self, file_path: Path) -> Dict:
        """Scan Python file for naming violations using AST."""
        violations = {
            'classes': [],
            'functions': [],
            'variables': [],
            'constants': []
        }

        if not file_path.exists():
            return violations

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()

            tree = ast.parse(source, filename=str(file_path))

            for node in ast.walk(tree):
                # Check class names
                if isinstance(node, ast.ClassDef):
                    if not self.CLASS_PATTERN.match(node.name):
                        violations['classes'].append({
                            'line': node.lineno,
                            'name': node.name,
                            'issue': 'Class name not CapWords',
                            'type': 'class'
                        })

                # Check function names
                elif isinstance(node, ast.FunctionDef):
                    # Skip dunder methods
                    if node.name.startswith('__') and node.name.endswith('__'):
                        continue

                    # Check if it's a constant-like name (all uppercase)
                    if self.CONSTANT_PATTERN.match(node.name):
                        violations['constants'].append({
                            'line': node.lineno,
                            'name': node.name,
                            'issue': 'Function name uses constant style',
                            'type': 'function_constant'
                        })
                    # Check if it's snake_case
                    elif not self.FUNCTION_PATTERN.match(node.name):
                        violations['functions'].append({
                            'line': node.lineno,
                            'name': node.name,
                            'issue': 'Function name not snake_case',
                            'type': 'function'
                        })

                # Check variable names in assignments
                elif isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            var_name = target.id

                            # Skip if it's likely a constant (all uppercase)
                            if self.CONSTANT_PATTERN.match(var_name):
                                continue

                            # Skip private variables (starts with _)
                            if var_name.startswith('_'):
                                continue

                            # Check for non-snake_case
                            if not self.FUNCTION_PATTERN.match(var_name):
                                violations['variables'].append({
                                    'line': node.lineno,
                                    'name': var_name,
                                    'issue': 'Variable name not snake_case',
                                    'type': 'variable'
                                })

        except SyntaxError as e:
            logger.warning(f"Syntax error in {file_path}: {e}")
        except UnicodeDecodeError:
            logger.warning(f"Unicode decode error in {file_path}")
        except Exception as e:
            logger.warning(f"Error parsing {file_path}: {e}")

        return violations

    def scan_codebase(self, path: str = None) -> Dict[str, List]:
        """Scan entire codebase for naming violations.

        Args:
            path: Path to scan (default: self.codebase_path)

        Returns:
            Dictionary of violations by category
        """
        scan_path = Path(path) if path else self.codebase_path

        logger.info(f"Scanning {scan_path} for naming violations...")

        # Scan file names
        file_violations = self.scan_file_naming(scan_path)
        self.violations['files'] = file_violations

        # Scan Python code for class/function/variable violations
        for py_file in scan_path.rglob("*.py"):
            if self.is_excluded_file(py_file):
                continue

            if any(excluded in py_file.parts for excluded in self.EXCLUDE_DIRS):
                continue

            code_violations = self.scan_python_code(py_file)

            for category, items in code_violations.items():
                for item in items:
                    item['file'] = str(py_file)
                    self.violations[category].append(item)

        # Print summary
        total_violations = sum(len(v) for v in self.violations.values())
        logger.info(f"Found {total_violations} total violations")

        for category, items in self.violations.items():
            if items:
                logger.info(f"  {category}: {len(items)} violations")

        return self.violations

    def generate_rename_map(self) -> Dict[str, str]:
        """Generate map of old paths to new paths for renaming files."""
        rename_map = {}

        for violation in self.violations['files']:
            old_path = Path(violation['path'])
            suggested_name = violation['suggested']
            new_path = old_path.parent / suggested_name

            rename_map[str(old_path)] = str(new_path)

        self.rename_map = rename_map
        return rename_map

    def update_imports(self, file_path: Path, rename_map: Dict[str, str]) -> int:
        """Update import statements in a file after renaming.

        Returns number of imports updated.
        """
        if not file_path.exists():
            return 0

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            original_content = content
            updates = 0

            # Update import statements
            for old_path, new_path in rename_map.items():
                old_module = old_path.replace('/', '.').replace('.py', '')
                new_module = new_path.replace('/', '.').replace('.py', '')

                # Update 'from X import Y' statements
                pattern = re.compile(rf'from\s+{re.escape(old_module)}\s+import')
                if pattern.search(content):
                    content = pattern.sub(f'from {new_module} import', content)
                    updates += 1

                # Update 'import X' statements
                pattern = re.compile(rf'import\s+{re.escape(old_module)}')
                if pattern.search(content):
                    content = pattern.sub(f'import {new_module}', content)
                    updates += 1

            # Write back if changed
            if content != original_content:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                return updates

        except Exception as e:
            logger.warning(f"Error updating imports in {file_path}: {e}")

        return 0

    def fix_file_names(self, execute: bool = False) -> Dict:
        """Fix file naming violations.

        Args:
            execute: If False, only report what would be done

        Returns:
            Summary of fixes
        """
        rename_map = self.generate_rename_map()

        results = {
            'status': 'dry_run' if not execute else 'executed',
            'files_to_rename': len(rename_map),
            'renamed': 0,
            'imports_updated': 0,
            'operations': []
        }

        for old_path, new_path in rename_map.items():
            old = Path(old_path)
            new = Path(new_path)

            operation = {
                'old': old_path,
                'new': new_path
            }

            if execute:
                try:
                    # Use git mv to preserve history
                    import subprocess
                    subprocess.run(['git', 'mv', str(old), str(new)], check=True)
                    operation['status'] = 'renamed'
                    results['renamed'] += 1

                    # Update imports in all Python files
                    for py_file in self.codebase_path.rglob("*.py"):
                        updates = self.update_imports(py_file, {old_path: new_path})
                        if updates > 0:
                            results['imports_updated'] += updates

                except subprocess.CalledProcessError as e:
                    logger.error(f"Error renaming {old_path}: {e}")
                    operation['status'] = 'failed'
                    operation['error'] = str(e)
            else:
                operation['status'] = 'would_rename'

            results['operations'].append(operation)

        return results

    def save_report(self, report_file: str = "naming_violations.json"):
        """Save violations report to JSON file."""
        report_path = Path(report_file)
        try:
            with open(report_path, 'w') as f:
                json.dump(self.violations, f, indent=2)
            logger.info(f"Saved report to {report_path}")
        except Exception as e:
            logger.error(f"Error saving report: {e}")


def scan_codebase(path: str = "v6/src") -> Dict[str, List]:
    """Standalone function to scan codebase for naming violations.

    Args:
        path: Path to scan

    Returns:
        Dictionary of violations by category
    """
    analyzer = NamingAnalyzer(path)
    return analyzer.scan_codebase()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Standardize naming conventions in codebase"
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="v6/src",
        help="Path to scan (default: v6/src)"
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan for naming violations"
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Fix file naming violations (uses git mv)"
    )
    parser.add_argument(
        "--report",
        default="naming_violations.json",
        help="Path to save violations report"
    )
    parser.add_argument(
        "--exclude-files",
        nargs="*",
        default=[],
        help="Additional file patterns to exclude"
    )

    args = parser.parse_args()

    # Add custom exclusions
    if args.exclude_files:
        NamingAnalyzer.EXCLUDE_FILES.update(args.exclude_files)

    # Default to scan if no action specified
    if not args.scan and not args.fix:
        args.scan = True

    # Run analyzer
    analyzer = NamingAnalyzer(args.path)

    if args.scan:
        violations = analyzer.scan_codebase()

        # Print summary
        print("\n" + "="*60)
        print("NAMING CONVENTION VIOLATIONS")
        print("="*60)

        for category, items in violations.items():
            if items:
                print(f"\n{category.upper()}: {len(items)} violations")
                for item in items[:10]:  # Show first 10
                    if category == 'files':
                        print(f"  - {item['name']} ({item['path']})")
                        print(f"    Suggested: {item['suggested']}")
                    else:
                        print(f"  - {item['name']} at {item['file']}:{item['line']}")

                if len(items) > 10:
                    print(f"  ... and {len(items) - 10} more")

        total = sum(len(v) for v in violations.values())
        print(f"\nTotal violations: {total}")
        print("="*60 + "\n")

        # Save report
        analyzer.save_report(args.report)

    if args.fix:
        results = analyzer.fix_file_names(execute=True)

        print("\n" + "="*60)
        print("FILE RENAMING SUMMARY")
        print("="*60)
        print(f"Status: {results['status']}")
        print(f"Files to rename: {results['files_to_rename']}")
        print(f"Renamed: {results['renamed']}")
        print(f"Imports updated: {results['imports_updated']}")
        print("="*60 + "\n")

    return 0


if __name__ == "__main__":
    exit(main())
