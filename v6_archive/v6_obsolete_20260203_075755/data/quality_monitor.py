"""
Data Quality Monitoring Module

Provides automated monitoring for data quality issues including:
- Completeness: Missing data detection
- Accuracy: Greeks validation, range checks
- Timeliness: Data freshness checks
- Consistency: Cross-contract validation
- Anomalies: Statistical outlier detection

Usage:
    from v6.data.quality_monitor import DataQualityMonitor

    monitor = DataQualityMonitor()
    report = monitor.generate_daily_report()

    if report.has_critical_issues():
        monitor.send_alert(report)
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

import polars as pl
from loguru import logger


class Severity(str, Enum):
    """Issue severity levels."""

    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass
class QualityIssue:
    """Represents a data quality issue."""

    category: str  # completeness, accuracy, timeliness, consistency, anomaly
    severity: Severity
    description: str
    table: str
    affected_rows: int = 0
    details: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "category": self.category,
            "severity": self.severity.value,
            "description": self.description,
            "table": self.table,
            "affected_rows": self.affected_rows,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class DataQualityReport:
    """Data quality assessment report."""

    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    overall_score: float = 100.0
    issues: list[QualityIssue] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def add_issue(self, issue: QualityIssue):
        """Add an issue to the report."""
        self.issues.append(issue)

        # Adjust score based on severity
        severity_penalty = {
            Severity.INFO: 0,
            Severity.WARNING: 1,
            Severity.ERROR: 5,
            Severity.CRITICAL: 20,
        }
        self.overall_score -= severity_penalty.get(issue.severity, 0)
        self.overall_score = max(0, min(100, self.overall_score))

    def has_critical_issues(self) -> bool:
        """Check if report has critical issues."""
        return any(issue.severity == Severity.CRITICAL for issue in self.issues)

    def has_errors(self) -> bool:
        """Check if report has error or critical issues."""
        return any(
            issue.severity in (Severity.ERROR, Severity.CRITICAL)
            for issue in self.issues
        )

    def get_issues_by_severity(self, severity: Severity) -> list[QualityIssue]:
        """Get issues filtered by severity."""
        return [issue for issue in self.issues if issue.severity == severity]

    def summary(self) -> str:
        """Get summary of report."""
        critical = len(self.get_issues_by_severity(Severity.CRITICAL))
        errors = len(self.get_issues_by_severity(Severity.ERROR))
        warnings = len(self.get_issues_by_severity(Severity.WARNING))

        return (
            f"Data Quality Score: {self.overall_score:.1f}/100 | "
            f"Critical: {critical}, Errors: {errors}, Warnings: {warnings}"
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "overall_score": self.overall_score,
            "total_issues": len(self.issues),
            "critical_issues": len(self.get_issues_by_severity(Severity.CRITICAL)),
            "error_issues": len(self.get_issues_by_severity(Severity.ERROR)),
            "warning_issues": len(self.get_issues_by_severity(Severity.WARNING)),
            "issues": [issue.to_dict() for issue in self.issues],
            "metrics": self.metrics,
        }


class DataQualityMonitor:
    """
    Data quality monitoring system.

    Monitors Delta Lake tables for quality issues and generates reports.
    """

    def __init__(self, data_dir: Path | None = None):
        """
        Initialize data quality monitor.

        Args:
            data_dir: Path to data directory (default: ../data/lake)
        """
        if data_dir is None:
            data_dir = Path(__file__).parent.parent.parent / "data" / "lake"

        self.data_dir = Path(data_dir)
        self.report = DataQualityReport()

    async def check_option_snapshots_completeness(self) -> list[QualityIssue]:
        """
        Check option_snapshots table for completeness issues.

        Returns:
            List of quality issues
        """
        issues = []
        table_path = self.data_dir / "option_snapshots"

        if not table_path.exists():
            issues.append(
                QualityIssue(
                    category="completeness",
                    severity=Severity.CRITICAL,
                    description="Option snapshots table does not exist",
                    table="option_snapshots",
                )
            )
            return issues

        try:
            df = pl.read_delta(table_path)

            if df.is_empty():
                issues.append(
                    QualityIssue(
                        category="completeness",
                        severity=Severity.CRITICAL,
                        description="Option snapshots table is empty",
                        table="option_snapshots",
                        affected_rows=0,
                    )
                )
                return issues

            total_rows = len(df)

            # Check for null values in critical columns
            critical_columns = ["symbol", "strike", "expiration", "right", "delta", "gamma"]
            for col in critical_columns:
                if col in df.columns:
                    null_count = df.filter(pl.col(col).is_null()).shape[0]
                    if null_count > 0:
                        null_percentage = (null_count / total_rows) * 100

                        severity = Severity.ERROR if null_percentage > 5 else Severity.WARNING

                        issues.append(
                            QualityIssue(
                                category="completeness",
                                severity=severity,
                                description=f"Null values in {col}: {null_percentage:.1f}%",
                                table="option_snapshots",
                                affected_rows=null_count,
                                details={"column": col, "null_percentage": null_percentage},
                            )
                        )

            # Check for all expected symbols
            expected_symbols = {"SPY", "QQQ", "IWM"}
            if "symbol" in df.columns:
                found_symbols = set(df["symbol"].unique().to_list())
                missing_symbols = expected_symbols - found_symbols

                if missing_symbols:
                    issues.append(
                        QualityIssue(
                            category="completeness",
                            severity=Severity.WARNING,
                            description=f"Missing symbols: {missing_symbols}",
                            table="option_snapshots",
                            details={"missing_symbols": list(missing_symbols)},
                        )
                    )

        except Exception as e:
            issues.append(
                QualityIssue(
                    category="completeness",
                    severity=Severity.ERROR,
                    description=f"Failed to check option snapshots: {str(e)}",
                    table="option_snapshots",
                )
            )

        return issues

    async def check_greeks_accuracy(self) -> list[QualityIssue]:
        """
        Check Greeks values for accuracy issues.

        Returns:
            List of quality issues
        """
        issues = []
        table_path = self.data_dir / "option_snapshots"

        if not table_path.exists():
            return issues

        try:
            df = pl.read_delta(table_path)

            if df.is_empty():
                return issues

            total_rows = len(df)

            # Validate delta range (-1 to 1)
            if "delta" in df.columns:
                invalid_delta = df.filter(
                    (pl.col("delta").is_null()) | (pl.col("delta") < -1.0) | (pl.col("delta") > 1.0)
                ).shape[0]

                if invalid_delta > 0:
                    issues.append(
                        QualityIssue(
                            category="accuracy",
                            severity=Severity.ERROR,
                            description=f"Invalid delta values: {invalid_delta} rows",
                            table="option_snapshots",
                            affected_rows=invalid_delta,
                            details={"invalid_percentage": (invalid_delta / total_rows) * 100},
                        )
                    )

            # Validate gamma (should be positive)
            if "gamma" in df.columns:
                invalid_gamma = df.filter(
                    (pl.col("gamma").is_null()) | (pl.col("gamma") <= 0)
                ).shape[0]

                if invalid_gamma > 0:
                    issues.append(
                        QualityIssue(
                            category="accuracy",
                            severity=Severity.ERROR,
                            description=f"Invalid gamma values: {invalid_gamma} rows",
                            table="option_snapshots",
                            affected_rows=invalid_gamma,
                        )
                    )

            # Validate vega (should be positive)
            if "vega" in df.columns:
                invalid_vega = df.filter(
                    (pl.col("vega").is_null()) | (pl.col("vega") <= 0)
                ).shape[0]

                if invalid_vega > 0:
                    issues.append(
                        QualityIssue(
                            category="accuracy",
                            severity=Severity.ERROR,
                            description=f"Invalid vega values: {invalid_vega} rows",
                            table="option_snapshots",
                            affected_rows=invalid_vega,
                        )
                    )

        except Exception as e:
            issues.append(
                QualityIssue(
                    category="accuracy",
                    severity=Severity.ERROR,
                    description=f"Failed to check Greeks: {str(e)}",
                    table="option_snapshots",
                )
            )

        return issues

    async def check_data_freshness(self) -> list[QualityIssue]:
        """
        Check data freshness/timeliness.

        Returns:
            List of quality issues
        """
        issues = []
        tables = ["option_snapshots", "position_updates", "futures_snapshots"]

        for table_name in tables:
            table_path = self.data_dir / table_name

            if not table_path.exists():
                continue

            try:
                df = pl.read_delta(table_path)

                if df.is_empty():
                    continue

                # Get most recent timestamp
                if "snapshot_timestamp" in df.columns:
                    latest_timestamp = df["snapshot_timestamp"].max()
                elif "timestamp" in df.columns:
                    latest_timestamp = df["timestamp"].max()
                else:
                    continue

                if latest_timestamp is None:
                    issues.append(
                        QualityIssue(
                            category="timeliness",
                            severity=Severity.WARNING,
                            description=f"No timestamp found in {table_name}",
                            table=table_name,
                        )
                    )
                    continue

                # Check data age (should be < 5 minutes for real-time data)
                now = datetime.now(timezone.utc)
                data_age = (now - latest_timestamp).total_seconds() / 60  # minutes

                if data_age > 30:  # 30 minutes
                    severity = Severity.CRITICAL if data_age > 120 else Severity.ERROR

                    issues.append(
                        QualityIssue(
                            category="timeliness",
                            severity=severity,
                            description=f"Stale data in {table_name}: {data_age:.0f} minutes old",
                            table=table_name,
                            details={"data_age_minutes": data_age},
                        )
                    )

            except Exception as e:
                issues.append(
                    QualityIssue(
                        category="timeliness",
                        severity=Severity.WARNING,
                        description=f"Failed to check freshness for {table_name}: {str(e)}",
                        table=table_name,
                    )
                )

        return issues

    async def detect_greeks_anomalies(self) -> list[QualityIssue]:
        """
        Detect Greeks anomalies using statistical methods.

        Returns:
            List of quality issues
        """
        issues = []
        table_path = self.data_dir / "option_snapshots"

        if not table_path.exists():
            return issues

        try:
            df = pl.read_delta(table_path)

            if df.is_empty():
                return issues

            # Detect delta outliers using IQR method
            if "delta" in df.columns:
                q1 = df["delta"].quantile(0.25)
                q3 = df["delta"].quantile(0.75)
                iqr = q3 - q1

                if iqr > 0:
                    lower_bound = q1 - 3 * iqr
                    upper_bound = q3 + 3 * iqr

                    outliers = df.filter(
                        (pl.col("delta") < lower_bound) | (pl.col("delta") > upper_bound)
                    ).shape[0]

                    if outliers > 0:
                        issues.append(
                            QualityIssue(
                                category="anomaly",
                                severity=Severity.WARNING,
                                description=f"Delta outliers detected: {outliers} rows",
                                table="option_snapshots",
                                affected_rows=outliers,
                                details={
                                    "lower_bound": float(lower_bound),
                                    "upper_bound": float(upper_bound),
                                },
                            )
                        )

            # Detect gamma spikes
            if "gamma" in df.columns:
                gamma_mean = df["gamma"].mean()
                gamma_std = df["gamma"].std()

                if gamma_std is not None and gamma_std > 0:
                    spikes = df.filter(pl.col("gamma") > gamma_mean + 3 * gamma_std).shape[0]

                    if spikes > 0:
                        issues.append(
                            QualityIssue(
                                category="anomaly",
                                severity=Severity.WARNING,
                                description=f"Gamma spikes detected: {spikes} rows",
                                table="option_snapshots",
                                affected_rows=spikes,
                                details={"mean": float(gamma_mean), "std": float(gamma_std)},
                            )
                        )

        except Exception as e:
            issues.append(
                QualityIssue(
                    category="anomaly",
                    severity=Severity.WARNING,
                    description=f"Failed anomaly detection: {str(e)}",
                    table="option_snapshots",
                )
            )

        return issues

    async def generate_report(self) -> DataQualityReport:
        """
        Generate comprehensive data quality report.

        Returns:
            DataQualityReport with all issues found
        """
        logger.info("Generating data quality report...")

        report = DataQualityReport()

        # Run all checks
        checks = [
            self.check_option_snapshots_completeness(),
            self.check_greeks_accuracy(),
            self.check_data_freshness(),
            self.detect_greeks_anomalies(),
        ]

        results = await asyncio.gather(*checks)

        # Add all issues to report
        for issues in results:
            for issue in issues:
                report.add_issue(issue)

        # Log summary
        logger.info(f"Data quality report complete: {report.summary()}")

        if report.has_critical_issues():
            logger.error(f"CRITICAL data quality issues detected: {report.summary()}")

        return report

    async def run_continuous_monitoring(self, interval_minutes: int = 5):
        """
        Run continuous monitoring with specified interval.

        Args:
            interval_minutes: Minutes between checks
        """
        logger.info(f"Starting continuous data quality monitoring (interval: {interval_minutes} min)")

        while True:
            try:
                report = await self.generate_report()

                if report.has_critical_issues() or report.has_errors():
                    logger.warning(f"Data quality issues detected: {report.summary()}")

                # Send alerts if needed (TODO: implement alert sending)
                # if report.has_critical_issues():
                #     await self.send_alert(report)

            except Exception as e:
                logger.error(f"Error in data quality monitoring: {e}")

            # Wait for next interval
            await asyncio.sleep(interval_minutes * 60)


async def main():
    """Run data quality monitoring."""
    monitor = DataQualityMonitor()
    report = await monitor.generate_report()

    print("\n" + "=" * 60)
    print("DATA QUALITY MONITORING REPORT")
    print("=" * 60)
    print(f"\nTimestamp: {report.timestamp}")
    print(f"Overall Score: {report.overall_score:.1f}/100")
    print(f"Total Issues: {len(report.issues)}")
    print(f"\nBreakdown:")
    print(f"  Critical: {len(report.get_issues_by_severity(Severity.CRITICAL))}")
    print(f"  Errors: {len(report.get_issues_by_severity(Severity.ERROR))}")
    print(f"  Warnings: {len(report.get_issues_by_severity(Severity.WARNING))}")
    print(f"  Info: {len(report.get_issues_by_severity(Severity.INFO))}")

    if report.issues:
        print(f"\nTop Issues:")
        for issue in report.issues[:10]:
            print(f"  [{issue.severity.value}] {issue.category}: {issue.description}")

    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
