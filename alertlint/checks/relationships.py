"""Checks that analyze relationships between alert rules."""

from __future__ import annotations

from alertlint.models import AlertRule, LintResult, RuleGroup, Severity
from alertlint.promql import METRIC_NAME_RE, PROMQL_KEYWORDS


def _extract_metric_names(expr: str) -> set[str]:
    """Pull metric names from an expression, filtering out PromQL builtins."""
    return {
        name for name in METRIC_NAME_RE.findall(expr)
        if name.lower() not in PROMQL_KEYWORDS and not name.startswith("__")
    }


def check_duplicate_alert_name(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    """Flag when the same alert name appears more than once in a group."""
    count = sum(1 for r in group.rules if r.alert == rule.alert)
    if count <= 1:
        return []

    if rule is not group.rules[
        next(i for i, r in enumerate(group.rules) if r.alert == rule.alert)
    ]:
        return []

    return [
        LintResult(
            rule=rule,
            severity=Severity.ERROR,
            check_id="duplicate-alert-name",
            message=(
                f"alert name '{rule.alert}' appears {count} times in "
                f"group '{group.name}'; duplicates produce redundant "
                f"pages -- deduplicate or differentiate with labels"
            ),
        )
    ]


def check_severity_gap(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    """Flag critical alerts that lack a corresponding warning-level alert
    for the same signal (approximated by shared metric names)."""
    severity = rule.labels.get("severity", "").lower()
    if severity not in ("critical", "page", "pager"):
        return []

    my_metrics = _extract_metric_names(rule.expr)
    if not my_metrics:
        return []

    warning_alerts = [
        r
        for r in group.rules
        if r is not rule
        and r.labels.get("severity", "").lower() in ("warning", "warn", "ticket")
    ]

    for w in warning_alerts:
        w_metrics = _extract_metric_names(w.expr)
        if my_metrics & w_metrics:
            return []

    return [
        LintResult(
            rule=rule,
            severity=Severity.INFO,
            check_id="severity-gap",
            message=(
                f"critical alert '{rule.alert}' has no corresponding "
                f"warning-level alert in group '{group.name}'; teams "
                f"lose early-warning visibility and go straight to paging"
            ),
        )
    ]
