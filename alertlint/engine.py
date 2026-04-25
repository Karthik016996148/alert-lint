"""Lint engine -- discovers and runs all registered checks."""

from __future__ import annotations

from typing import Callable

from alertlint.checks.duration import check_missing_for, check_short_for_critical
from alertlint.checks.expression import check_absent_without_for
from alertlint.checks.metadata import (
    check_missing_runbook,
    check_missing_severity,
    check_missing_summary_or_description,
)
from alertlint.checks.naming import check_non_camelcase_name
from alertlint.checks.relationships import (
    check_duplicate_alert_name,
    check_severity_gap,
)
from alertlint.checks.selectors import check_unfiltered_selector
from alertlint.models import AlertRule, LintResult, RuleGroup

CheckFn = Callable[[AlertRule, RuleGroup, list[AlertRule]], list[LintResult]]

ALL_CHECKS: list[CheckFn] = [
    check_missing_for,
    check_short_for_critical,
    check_missing_severity,
    check_missing_runbook,
    check_missing_summary_or_description,
    check_unfiltered_selector,
    check_absent_without_for,
    check_duplicate_alert_name,
    check_severity_gap,
    check_non_camelcase_name,
]


def run_checks(groups: list[RuleGroup]) -> list[LintResult]:
    """Run every registered check against all rules and return findings."""
    all_rules = [rule for g in groups for rule in g.rules]
    results: list[LintResult] = []

    for group in groups:
        for rule in group.rules:
            for check in ALL_CHECKS:
                results.extend(check(rule, group, all_rules))

    results.sort(key=lambda r: (r.rule.source_file, r.rule.line, -r.severity))
    return results
