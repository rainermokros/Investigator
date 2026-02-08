"""
V6 Cleanup utilities.

This package contains utilities for cleaning up technical debt from rapid development:
- consolidate_phases: Detect and consolidate duplicate phase directories
- standardize_naming: Detect and standardize naming inconsistencies
- code_quality_report: Generate code quality metrics
"""

# Import available modules
try:
    from v6.cleanup.consolidate_phases import PhaseConsolidator, scan_planning_directory
    _has_consolidate = True
except ImportError:
    _has_consolidate = False

try:
    from v6.cleanup.standardize_naming import NamingAnalyzer, scan_codebase
    _has_naming = True
except ImportError:
    _has_naming = False

try:
    from v6.cleanup.code_quality_report import CodeQualityAnalyzer, generate_quality_report, display_quality_metrics
    _has_quality = True
except ImportError:
    _has_quality = False

__all__ = []

if _has_consolidate:
    __all__.extend(['PhaseConsolidator', 'scan_planning_directory'])

if _has_naming:
    __all__.extend(['NamingAnalyzer', 'scan_codebase'])

if _has_quality:
    __all__.extend(['CodeQualityAnalyzer', 'generate_quality_report', 'display_quality_metrics'])
