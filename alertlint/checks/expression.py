"""Checks for PromQL expression anti-patterns."""

from __future__ import annotations

import re

from alertlint.models import (
    AlertRule,
    LintResult,
    RuleGroup,
    Severity,
    parse_duration_seconds,
)

_ABSENT_RE = re.compile(r"\babsent\s*\(", re.IGNORECASE)
_MIN_FOR_ABSENT = 60  # 2x a typical 30s scrape interval


def check_absent_without_for(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    if not _ABSENT_RE.search(rule.expr):
        return []

    for_seconds = parse_duration_seconds(rule.for_duration)

    if for_seconds is not None and for_seconds >= _MIN_FOR_ABSENT:
        return []

    if for_seconds is None:
        detail = "has no 'for' clause"
    else:
        detail = f"has 'for: {rule.for_duration}' (under 1m)"

    return [
        LintResult(
            rule=rule,
            severity=Severity.WARNING,
            check_id="absent-without-for",
            message=(
                f"alert uses absent() but {detail}; this will false-fire "
                f"on Prometheus restarts before metrics are scraped -- "
                f"add at least 'for: 2m'"
            ),
        )
    ]
