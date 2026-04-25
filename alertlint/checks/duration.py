"""Checks related to the 'for' clause on alerting rules."""

from __future__ import annotations

from alertlint.models import (
    AlertRule,
    LintResult,
    RuleGroup,
    Severity,
    parse_duration_seconds,
)

_CRITICAL_KEYWORDS = {"critical", "page", "pager"}
_SHORT_CRITICAL_THRESHOLD = 120  # 2 minutes


def check_missing_for(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    if rule.for_duration is not None:
        return []
    return [
        LintResult(
            rule=rule,
            severity=Severity.WARNING,
            check_id="missing-for",
            message=(
                "alert has no 'for' clause and will fire on the first "
                "evaluation; add e.g. 'for: 5m' to avoid transient spikes"
            ),
        )
    ]


def check_short_for_critical(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    severity_label = rule.labels.get("severity", "").lower()
    if severity_label not in _CRITICAL_KEYWORDS:
        return []

    seconds = parse_duration_seconds(rule.for_duration)
    if seconds is None:
        return []  # missing-for already covers the absent case
    if seconds >= _SHORT_CRITICAL_THRESHOLD:
        return []

    return [
        LintResult(
            rule=rule,
            severity=Severity.WARNING,
            check_id="short-for-critical",
            message=(
                f"critical/page alert has 'for: {rule.for_duration}' "
                f"(under 2m); short durations cause pages on transient "
                f"blips -- consider at least 'for: 2m'"
            ),
        )
    ]
