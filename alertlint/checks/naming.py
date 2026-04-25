"""Checks for alert naming conventions."""

from __future__ import annotations

import re

from alertlint.models import AlertRule, LintResult, RuleGroup, Severity

_CAMEL_CASE_RE = re.compile(r"^[A-Z][a-zA-Z0-9]*$")


def check_non_camelcase_name(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    if _CAMEL_CASE_RE.match(rule.alert):
        return []
    return [
        LintResult(
            rule=rule,
            severity=Severity.INFO,
            check_id="non-camelcase-name",
            message=(
                f"alert name '{rule.alert}' does not follow CamelCase "
                f"convention (the Prometheus community standard); "
                f"consider e.g. '{_suggest_camelcase(rule.alert)}'"
            ),
        )
    ]


def _suggest_camelcase(name: str) -> str:
    """Best-effort conversion to CamelCase."""
    parts = re.split(r"[_\-\s]+", name)
    return "".join(p.capitalize() for p in parts if p)
