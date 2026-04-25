"""Checks for missing labels and annotations that on-call engineers need."""

from __future__ import annotations

from alertlint.models import AlertRule, LintResult, RuleGroup, Severity

_CRITICAL_KEYWORDS = {"critical", "page", "pager"}


def check_missing_severity(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    if "severity" in rule.labels:
        return []
    return [
        LintResult(
            rule=rule,
            severity=Severity.WARNING,
            check_id="missing-severity",
            message=(
                "alert has no 'severity' label; Alertmanager routing "
                "typically depends on this -- add e.g. severity: warning"
            ),
        )
    ]


def check_missing_runbook(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    severity_label = rule.labels.get("severity", "").lower()
    if severity_label not in _CRITICAL_KEYWORDS:
        return []
    has_runbook = (
        "runbook_url" in rule.annotations or "runbook" in rule.annotations
    )
    if has_runbook:
        return []
    return [
        LintResult(
            rule=rule,
            severity=Severity.WARNING,
            check_id="missing-runbook",
            message=(
                "critical/page alert has no 'runbook_url' annotation; "
                "on-call engineers need a link to follow at 3 AM"
            ),
        )
    ]


def check_missing_summary_or_description(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    has_context = "summary" in rule.annotations or "description" in rule.annotations
    if has_context:
        return []
    return [
        LintResult(
            rule=rule,
            severity=Severity.INFO,
            check_id="missing-summary-or-description",
            message=(
                "alert has no 'summary' or 'description' annotation; "
                "without context the on-call has to read the PromQL to "
                "understand what fired"
            ),
        )
    ]
