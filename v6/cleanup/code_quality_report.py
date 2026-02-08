#!/usr/bin/env python3
"""
Code quality metrics generation and dashboard.

This script generates comprehensive code quality metrics including:
- Pylint scores
- Flake8 style violations
- Cyclomatic complexity
- Lines of code
- Docstring coverage
- Test coverage

Usage:
    python -m v6.cleanup.code_quality_report --analyze v6/src
    python -m v6.cleanup.code_quality_report --dashboard
"""

import argparse
import ast
import json
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class CodeQualityAnalyzer:
    """Analyze code quality metrics for Python codebase."""

    def __init__(self, codebase_path: str = "v6"):
        self.codebase_path = Path(codebase_path)
        self.metrics = {
            'timestamp': datetime.now().isoformat(),
            'codebase_path': str(self.codebase_path),
            'summary': {},
            'files': [],
            'technical_debt': []
        }

    def run_pylint(self, file_path: Path) -> Dict:
        """Run pylint on a file and return score and issues.

        Returns dict with score, errors, warnings, conventions
        """
        if not file_path.exists():
            return {'score': None, 'error': 'File not found'}

        try:
            # Run pylint with JSON output
            result = subprocess.run(
                ['pylint', '--output-format=json', str(file_path)],
                capture_output=True,
                text=True,
                timeout=30
            )

            # Parse JSON output
            issues = json.loads(result.stdout) if result.stdout else []

            # Extract score from stderr
            score = None
            for line in result.stderr.split('\n'):
                if 'rated' in line:
                    # Parse: "Your code has been rated at X.XX/10"
                    try:
                        score_str = line.split('rated at ')[1].split('/')[0]
                        score = float(score_str)
                    except (IndexError, ValueError):
                        pass

            # Count by type
            errors = sum(1 for i in issues if i.get('type') == 'error')
            warnings = sum(1 for i in issues if i.get('type') == 'warning')
            conventions = sum(1 for i in issues if i.get('type') == 'convention')
            refactors = sum(1 for i in issues if i.get('type') == 'refactor')

            return {
                'score': score,
                'errors': errors,
                'warnings': warnings,
                'conventions': conventions,
                'refactors': refactors,
                'total_issues': len(issues)
            }

        except subprocess.TimeoutExpired:
            logger.warning(f"Pylint timeout on {file_path}")
            return {'score': None, 'error': 'timeout'}
        except FileNotFoundError:
            logger.warning("Pylint not installed")
            return {'score': None, 'error': 'pylint not installed'}
        except Exception as e:
            logger.warning(f"Error running pylint on {file_path}: {e}")
            return {'score': None, 'error': str(e)}

    def run_flake8(self, file_path: Path) -> Dict:
        """Run flake8 on a file and return style violations.

        Returns dict with counts by severity
        """
        if not file_path.exists():
            return {}

        try:
            result = subprocess.run(
                ['flake8', '--max-line-length=100', str(file_path)],
                capture_output=True,
                text=True,
                timeout=30
            )

            violations = result.stdout.strip().split('\n') if result.stdout else []
            violations = [v for v in violations if v]

            # Count by error code
            # E: error, W: warning, C: convention, N: naming, F: pyflakes
            errors = sum(1 for v in violations if ': E' in v)
            warnings = sum(1 for v in violations if ': W' in v)
            conventions = sum(1 for v in violations if ': C' in v)
            naming = sum(1 for v in violations if ': N' in v)
            pyflakes = sum(1 for v in violations if ': F' in v)

            return {
                'total': len(violations),
                'errors': errors,
                'warnings': warnings,
                'conventions': conventions,
                'naming': naming,
                'pyflakes': pyflakes
            }

        except subprocess.TimeoutExpired:
            logger.warning(f"Flake8 timeout on {file_path}")
            return {}
        except FileNotFoundError:
            logger.debug("Flake8 not installed")
            return {}
        except Exception as e:
            logger.warning(f"Error running flake8 on {file_path}: {e}")
            return {}

    def calculate_complexity(self, file_path: Path) -> int:
        """Calculate cyclomatic complexity of a Python file.

        Returns average complexity per function
        """
        if not file_path.exists():
            return 0

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()

            tree = ast.parse(source, filename=str(file_path))

            complexities = []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Calculate complexity: 1 + number of decision points
                    complexity = 1
                    for child in ast.walk(node):
                        if isinstance(child, (
                            ast.If, ast.While, ast.For, ast.ExceptHandler,
                            ast.With, ast.BoolOp, ast.Compare
                        )):
                            complexity += 1

                    complexities.append(complexity)

            if complexities:
                return sum(complexities) // len(complexities)

            return 0

        except Exception as e:
            logger.warning(f"Error calculating complexity for {file_path}: {e}")
            return 0

    def count_lines_of_code(self, file_path: Path) -> Dict:
        """Count lines of code in a file.

        Returns dict with total, blank, comment, code lines
        """
        if not file_path.exists():
            return {'total': 0, 'blank': 0, 'comment': 0, 'code': 0}

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            total = len(lines)
            blank = 0
            comment = 0
            code = 0

            for line in lines:
                stripped = line.strip()

                if not stripped:
                    blank += 1
                elif stripped.startswith('#'):
                    comment += 1
                else:
                    code += 1

            return {
                'total': total,
                'blank': blank,
                'comment': comment,
                'code': code
            }

        except Exception as e:
            logger.warning(f"Error counting LOC for {file_path}: {e}")
            return {'total': 0, 'blank': 0, 'comment': 0, 'code': 0}

    def calculate_docstring_coverage(self, file_path: Path) -> float:
        """Calculate percentage of functions with docstrings.

        Returns percentage (0-100)
        """
        if not file_path.exists():
            return 0.0

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()

            tree = ast.parse(source, filename=str(file_path))

            total_functions = 0
            with_docstrings = 0

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    total_functions += 1

                    # Check if function has docstring
                    if (node.body and
                        isinstance(node.body[0], ast.Expr) and
                        isinstance(node.body[0].value, ast.Constant) and
                        isinstance(node.body[0].value.value, str)):
                        with_docstrings += 1

            if total_functions == 0:
                return 100.0

            return (with_docstrings / total_functions) * 100

        except Exception as e:
            logger.warning(f"Error calculating docstring coverage for {file_path}: {e}")
            return 0.0

    def analyze_file(self, file_path: Path) -> Dict:
        """Analyze a single file for all quality metrics.

        Returns dict with all metrics
        """
        logger.debug(f"Analyzing {file_path}")

        rel_path = file_path.relative_to(self.codebase_path) if file_path.is_absolute() else file_path

        metrics = {
            'path': str(rel_path),
            'name': file_path.name,
            'loc': self.count_lines_of_code(file_path),
            'complexity': self.calculate_complexity(file_path),
            'docstring_pct': self.calculate_docstring_coverage(file_path),
            'pylint': self.run_pylint(file_path),
            'flake8': self.run_flake8(file_path)
        }

        return metrics

    def analyze_quality(self, path: str = None) -> Dict:
        """Analyze code quality for entire codebase.

        Args:
            path: Path to analyze (default: self.codebase_path)

        Returns:
            Dict with summary metrics and per-file metrics
        """
        analyze_path = Path(path) if path else self.codebase_path

        logger.info(f"Analyzing code quality for {analyze_path}...")

        if not analyze_path.exists():
            logger.error(f"Path {analyze_path} does not exist")
            return self.metrics

        # Find all Python files
        py_files = list(analyze_path.rglob("*.py"))

        # Exclude test files and common exclusions
        exclude_dirs = {'.git', '__pycache__', '.pytest_cache', '.mypy_cache', 'node_modules'}
        py_files = [
            f for f in py_files
            if not any(excluded in f.parts for excluded in exclude_dirs)
        ]

        logger.info(f"Found {len(py_files)} Python files")

        # Analyze each file
        for py_file in py_files:
            try:
                file_metrics = self.analyze_file(py_file)
                self.metrics['files'].append(file_metrics)
            except Exception as e:
                logger.warning(f"Error analyzing {py_file}: {e}")

        # Calculate summary statistics
        self._calculate_summary()

        # Generate technical debt list
        self._generate_technical_debt()

        return self.metrics

    def _calculate_summary(self):
        """Calculate summary statistics from file metrics."""
        files = self.metrics['files']

        if not files:
            self.metrics['summary'] = {}
            return

        total_loc = sum(f['loc']['code'] for f in files)
        avg_complexity = sum(f['complexity'] for f in files) // len(files) if files else 0
        avg_docstring = sum(f['docstring_pct'] for f in files) / len(files) if files else 0

        pylint_scores = [f['pylint'].get('score') for f in files if f['pylint'].get('score') is not None]
        avg_pylint = sum(pylint_scores) / len(pylint_scores) if pylint_scores else None

        self.metrics['summary'] = {
            'total_files': len(files),
            'total_loc': total_loc,
            'avg_complexity': avg_complexity,
            'avg_docstring_pct': round(avg_docstring, 1),
            'avg_pylint_score': round(avg_pylint, 2) if avg_pylint else None,
            'files_with_pylint_score': len(pylint_scores)
        }

    def _generate_technical_debt(self):
        """Generate prioritized technical debt list."""
        debt = []

        for file_metrics in self.metrics['files']:
            path = file_metrics['path']
            complexity = file_metrics['complexity']
            pylint_score = file_metrics['pylint'].get('score')
            loc = file_metrics['loc']['code']
            docstring_pct = file_metrics['docstring_pct']

            # High complexity
            if complexity > 15:
                debt.append({
                    'file': path,
                    'issue': 'High cyclomatic complexity',
                    'value': complexity,
                    'threshold': 15,
                    'priority': 'high',
                    'estimated_effort': '2-4 hours'
                })

            # Low quality
            if pylint_score is not None and pylint_score < 5:
                debt.append({
                    'file': path,
                    'issue': 'Low pylint score',
                    'value': pylint_score,
                    'threshold': 5,
                    'priority': 'high',
                    'estimated_effort': '4-8 hours'
                })

            # Missing documentation
            if docstring_pct < 50:
                debt.append({
                    'file': path,
                    'issue': 'Low docstring coverage',
                    'value': f"{docstring_pct:.1f}%",
                    'threshold': '50%',
                    'priority': 'medium',
                    'estimated_effort': '1-2 hours'
                })

            # Large files
            if loc > 500:
                debt.append({
                    'file': path,
                    'issue': 'Large file (consider splitting)',
                    'value': loc,
                    'threshold': 500,
                    'priority': 'medium',
                    'estimated_effort': '2-4 hours'
                })

        # Sort by priority
        priority_order = {'high': 0, 'medium': 1, 'low': 2}
        debt.sort(key=lambda x: priority_order.get(x['priority'], 3))

        self.metrics['technical_debt'] = debt

    def save_metrics(self, output_file: str = "code_quality_metrics.json"):
        """Save metrics to JSON file."""
        output_path = Path(output_file)

        try:
            # Create parent directory if needed
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, 'w') as f:
                json.dump(self.metrics, f, indent=2)

            logger.info(f"Saved metrics to {output_path}")

        except Exception as e:
            logger.error(f"Error saving metrics: {e}")

    def print_summary(self):
        """Print summary of quality metrics."""
        summary = self.metrics.get('summary', {})

        print("\n" + "="*60)
        print("CODE QUALITY SUMMARY")
        print("="*60)
        print(f"Total files: {summary.get('total_files', 0)}")
        print(f"Total LOC: {summary.get('total_loc', 0)}")
        print(f"Avg complexity: {summary.get('avg_complexity', 0)}")
        print(f"Avg docstring coverage: {summary.get('avg_docstring_pct', 0)}%")
        print(f"Avg pylint score: {summary.get('avg_pylint_score', 'N/A')}")

        # Top 5 worst files
        files = sorted(
            self.metrics.get('files', []),
            key=lambda f: f['pylint'].get('score', 10)
        )[:5]

        if files:
            print("\nTop 5 files needing attention:")
            for i, f in enumerate(files, 1):
                score = f['pylint'].get('score', 'N/A')
                complexity = f['complexity']
                print(f"  {i}. {f['path']} (score: {score}, complexity: {complexity})")

        # Technical debt summary
        debt = self.metrics.get('technical_debt', [])
        if debt:
            print(f"\nTechnical debt items: {len(debt)}")
            high_priority = sum(1 for d in debt if d['priority'] == 'high')
            medium_priority = sum(1 for d in debt if d['priority'] == 'medium')
            print(f"  High priority: {high_priority}")
            print(f"  Medium priority: {medium_priority}")

        print("="*60 + "\n")


def display_quality_metrics(metrics: Dict):
    """Display quality metrics in a dashboard format.

    This is a placeholder for future Streamlit dashboard integration.
    """
    summary = metrics.get('summary', {})

    print("\n" + "="*60)
    print("QUALITY METRICS DASHBOARD")
    print("="*60)

    # Summary cards
    print("\nSUMMARY")
    print(f"  Files analyzed: {summary.get('total_files', 0)}")
    print(f"  Lines of code: {summary.get('total_loc', 0):,}")
    print(f"  Avg complexity: {summary.get('avg_complexity', 0)}")
    print(f"  Documentation: {summary.get('avg_docstring_pct', 0)}%")
    print(f"  Quality score: {summary.get('avg_pylint_score', 'N/A')}/10")

    # Technical debt table
    debt = metrics.get('technical_debt', [])
    if debt:
        print("\nTECHNICAL DEBT (Priority Order)")
        print(f"{'Priority':<10} {'File':<40} {'Issue':<30} {'Value':<10}")
        print("-" * 90)

        for item in debt[:10]:  # Show top 10
            file_short = item['file'][-37:] + '...' if len(item['file']) > 40 else item['file']
            print(f"{item['priority']:<10} {file_short:<40} {item['issue']:<30} {str(item['value']):<10}")

    print("="*60 + "\n")


def generate_quality_report(path: str = "v6") -> Dict:
    """Generate code quality report for a codebase.

    Args:
        path: Path to analyze

    Returns:
        Dict with quality metrics
    """
    analyzer = CodeQualityAnalyzer(path)
    metrics = analyzer.analyze_quality()
    analyzer.print_summary()

    return metrics


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate code quality metrics"
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="v6",
        help="Path to analyze (default: v6)"
    )
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Analyze code quality"
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Display dashboard view"
    )
    parser.add_argument(
        "--output",
        default="code_quality_metrics.json",
        help="Output file for metrics JSON"
    )
    parser.add_argument(
        "--single-file",
        help="Analyze a single file (quick test)"
    )

    args = parser.parse_args()

    # Default to analyze if no action specified
    if not args.analyze and not args.dashboard and not args.single_file:
        args.analyze = True

    analyzer = CodeQualityAnalyzer(args.path)

    if args.single_file:
        # Quick test on single file
        file_path = Path(args.single_file)
        if not file_path.exists():
            logger.error(f"File not found: {args.single_file}")
            return 1

        print(f"\nAnalyzing {args.single_file}...")
        metrics = analyzer.analyze_file(file_path)

        print("\nFile Metrics:")
        print(f"  LOC: {metrics['loc']['code']} (total: {metrics['loc']['total']})")
        print(f"  Complexity: {metrics['complexity']}")
        print(f"  Docstring coverage: {metrics['docstring_pct']:.1f}%")
        print(f"  Pylint score: {metrics['pylint'].get('score', 'N/A')}")
        if metrics['pylint'].get('errors'):
            print(f"  Errors: {metrics['pylint']['errors']}")
        if metrics['pylint'].get('warnings'):
            print(f"  Warnings: {metrics['pylint']['warnings']}")

        return 0

    if args.analyze:
        metrics = analyzer.analyze_quality()
        analyzer.save_metrics(args.output)

    if args.dashboard:
        if not args.analyze:
            metrics = analyzer.analyze_quality()
        display_quality_metrics(analyzer.metrics)

    return 0


if __name__ == "__main__":
    exit(main())
