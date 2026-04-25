from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field


class Severity(enum.IntEnum):
    """Lint finding severity, ordered so that max() gives the worst."""
    INFO = 0
    WARNING = 1
    ERROR = 2

    def tag(self) -> str:
        return self.name.lower()


@dataclass
class AlertRule:
    """A single parsed Prometheus alerting rule."""
    alert: str
    expr: str
    for_duration: str | None = None
    keep_firing_for: str | None = None
    labels: dict[str, str] = field(default_factory=dict)
    annotations: dict[str, str] = field(default_factory=dict)
    line: int = 0
    source_file: str = ""


@dataclass
class RuleGroup:
    """A named group containing one or more alert rules."""
    name: str
    interval: str | None = None
    rules: list[AlertRule] = field(default_factory=list)
    source_file: str = ""


@dataclass
class LintResult:
    """A single lint finding attached to a specific rule."""
    rule: AlertRule
    severity: Severity
    check_id: str
    message: str


_DURATION_RE = re.compile(
    r"^(?:(\d+)y)?(?:(\d+)w)?(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?(?:(\d+)ms)?$"
)


def parse_duration_seconds(d: str | None) -> float | None:
    """Parse a Prometheus-style duration string into seconds.

    Returns None if the string is None or unparseable.
    """
    if not d:
        return None
    d = d.strip()
    if d == "0":
        return 0.0
    m = _DURATION_RE.match(d)
    if not m:
        return None
    y, w, day, h, mi, s, ms = (int(g) if g else 0 for g in m.groups())
    return (
        y * 365 * 86400
        + w * 7 * 86400
        + day * 86400
        + h * 3600
        + mi * 60
        + s
        + ms / 1000
    )
