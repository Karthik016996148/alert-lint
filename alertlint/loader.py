"""Load and validate Prometheus alerting rule YAML files."""

from __future__ import annotations

from pathlib import Path

import yaml

from alertlint.models import AlertRule, RuleGroup


class LoadError(Exception):
    """Raised when a rule file cannot be loaded or is structurally invalid."""


def _find_alert_line(raw_text: str, alert_name: str, seen: dict[str, int]) -> int:
    """Best-effort line number for an alert definition.

    Tracks how many times we've already matched this alert name so that
    duplicate names in the same file get distinct line numbers.
    """
    count = seen.get(alert_name, 0)
    hits = 0
    for i, line in enumerate(raw_text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("- alert:") or stripped.startswith("alert:"):
            name_part = stripped.split(":", 1)[1].strip().strip("'\"")
            if name_part == alert_name:
                if hits == count:
                    seen[alert_name] = count + 1
                    return i
                hits += 1
    return 0


def load_file(path: str | Path) -> list[RuleGroup]:
    """Parse a single YAML rule file and return a list of RuleGroups."""
    path = Path(path)
    raw = path.read_text(encoding="utf-8")
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise LoadError(f"{path}: invalid YAML: {exc}") from exc

    if not isinstance(doc, dict) or "groups" not in doc:
        raise LoadError(f"{path}: expected top-level 'groups' key")

    groups: list[RuleGroup] = []
    seen_names: dict[str, int] = {}

    for g in doc["groups"]:
        if not isinstance(g, dict) or "name" not in g:
            raise LoadError(f"{path}: each group must have a 'name'")

        group = RuleGroup(
            name=g["name"],
            interval=g.get("interval"),
            source_file=str(path),
        )

        for r in g.get("rules", []):
            if not isinstance(r, dict):
                continue
            if "alert" not in r:
                continue  # recording rules -- skip silently
            if "expr" not in r:
                raise LoadError(
                    f"{path}: alert '{r['alert']}' is missing 'expr'"
                )

            raw_for = r.get("for")
            raw_kff = r.get("keep_firing_for")

            rule = AlertRule(
                alert=r["alert"],
                expr=str(r["expr"]),
                for_duration=str(raw_for) if raw_for is not None else None,
                keep_firing_for=str(raw_kff) if raw_kff is not None else None,
                labels=r.get("labels") or {},
                annotations=r.get("annotations") or {},
                line=_find_alert_line(raw, r["alert"], seen_names),
                source_file=str(path),
            )
            group.rules.append(rule)

        groups.append(group)

    return groups
