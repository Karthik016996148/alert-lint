"""Unit tests for all alertlint checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from alertlint.checks.duration import check_missing_for, check_short_for_critical
from alertlint.checks.expression import check_absent_without_for
from alertlint.checks.metadata import (
    check_missing_runbook,
    check_missing_severity,
    check_missing_summary_or_description,
)
from alertlint.checks.naming import check_non_camelcase_name
from alertlint.checks.relationships import check_duplicate_alert_name, check_severity_gap
from alertlint.checks.selectors import check_unfiltered_selector
from alertlint.engine import run_checks
from alertlint.formatter import format_results
from alertlint.loader import load_file
from alertlint.models import AlertRule, LintResult, RuleGroup, Severity, parse_duration_seconds

FIXTURES = Path(__file__).parent / "fixtures"


# ── helpers ──────────────────────────────────────────────────────────────

def _rule(**kwargs) -> AlertRule:
    defaults = dict(alert="TestAlert", expr="up == 1", line=1, source_file="test.yaml")
    defaults.update(kwargs)
    return AlertRule(**defaults)

def _group(rules: list[AlertRule] | None = None, name: str = "test") -> RuleGroup:
    return RuleGroup(name=name, rules=rules or [])

def _ids(results: list[LintResult]) -> set[str]:
    return {r.check_id for r in results}


# ── parse_duration_seconds ───────────────────────────────────────────────

class TestParseDuration:
    def test_basic(self):
        assert parse_duration_seconds("5m") == 300
        assert parse_duration_seconds("1h") == 3600
        assert parse_duration_seconds("30s") == 30
        assert parse_duration_seconds("1h30m") == 5400

    def test_zero(self):
        assert parse_duration_seconds("0") == 0.0
        assert parse_duration_seconds("0s") == 0.0

    def test_none(self):
        assert parse_duration_seconds(None) is None
        assert parse_duration_seconds("") is None

    def test_complex(self):
        assert parse_duration_seconds("1d12h") == 86400 + 43200


# ── duration checks ─────────────────────────────────────────────────────

class TestMissingFor:
    def test_fires_when_absent(self):
        r = _rule(for_duration=None)
        results = check_missing_for(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "missing-for"

    def test_passes_when_present(self):
        r = _rule(for_duration="5m")
        assert check_missing_for(r, _group(), []) == []


class TestShortForCritical:
    def test_fires_on_short_critical(self):
        r = _rule(for_duration="30s", labels={"severity": "critical"})
        results = check_short_for_critical(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "short-for-critical"

    def test_passes_on_adequate_duration(self):
        r = _rule(for_duration="5m", labels={"severity": "critical"})
        assert check_short_for_critical(r, _group(), []) == []

    def test_ignores_non_critical(self):
        r = _rule(for_duration="10s", labels={"severity": "warning"})
        assert check_short_for_critical(r, _group(), []) == []


# ── metadata checks ─────────────────────────────────────────────────────

class TestMissingSeverity:
    def test_fires_when_absent(self):
        r = _rule(labels={})
        results = check_missing_severity(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "missing-severity"

    def test_passes_when_present(self):
        r = _rule(labels={"severity": "warning"})
        assert check_missing_severity(r, _group(), []) == []


class TestMissingRunbook:
    def test_fires_on_critical_without_runbook(self):
        r = _rule(labels={"severity": "critical"}, annotations={"summary": "x"})
        results = check_missing_runbook(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "missing-runbook"

    def test_passes_with_runbook_url(self):
        r = _rule(
            labels={"severity": "critical"},
            annotations={"runbook_url": "https://example.com"},
        )
        assert check_missing_runbook(r, _group(), []) == []

    def test_ignores_non_critical(self):
        r = _rule(labels={"severity": "warning"}, annotations={})
        assert check_missing_runbook(r, _group(), []) == []


class TestMissingSummaryOrDescription:
    def test_fires_when_both_absent(self):
        r = _rule(annotations={})
        results = check_missing_summary_or_description(r, _group(), [])
        assert len(results) == 1

    def test_passes_with_summary(self):
        r = _rule(annotations={"summary": "something broke"})
        assert check_missing_summary_or_description(r, _group(), []) == []

    def test_passes_with_description(self):
        r = _rule(annotations={"description": "something broke"})
        assert check_missing_summary_or_description(r, _group(), []) == []


# ── selector checks ─────────────────────────────────────────────────────

class TestUnfilteredSelector:
    def test_fires_on_bare_metric(self):
        r = _rule(expr="node_cpu_seconds_total > 0.8")
        results = check_unfiltered_selector(r, _group(), [])
        ids = _ids(results)
        assert "unfiltered-selector" in ids

    def test_passes_with_labels(self):
        r = _rule(expr='up{job="api"} == 0')
        results = check_unfiltered_selector(r, _group(), [])
        assert not any(r.check_id == "unfiltered-selector" for r in results)

    def test_skips_metrics_inside_absent(self):
        r = _rule(expr="absent(my_custom_metric)")
        results = check_unfiltered_selector(r, _group(), [])
        assert not any(r.check_id == "unfiltered-selector" for r in results)


# ── expression checks ───────────────────────────────────────────────────

class TestAbsentWithoutFor:
    def test_fires_without_for(self):
        r = _rule(expr='absent(up{job="payments"})', for_duration=None)
        results = check_absent_without_for(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "absent-without-for"

    def test_fires_with_short_for(self):
        r = _rule(expr='absent(up{job="payments"})', for_duration="30s")
        results = check_absent_without_for(r, _group(), [])
        assert len(results) == 1

    def test_passes_with_adequate_for(self):
        r = _rule(expr='absent(up{job="payments"})', for_duration="2m")
        assert check_absent_without_for(r, _group(), []) == []

    def test_ignores_non_absent(self):
        r = _rule(expr='rate(http_requests_total[5m]) > 100')
        assert check_absent_without_for(r, _group(), []) == []


# ── relationship checks ─────────────────────────────────────────────────

class TestDuplicateAlertName:
    def test_fires_on_duplicates(self):
        r1 = _rule(alert="HighCPU", expr="a > 1")
        r2 = _rule(alert="HighCPU", expr="a > 2")
        g = _group([r1, r2])
        results = check_duplicate_alert_name(r1, g, [r1, r2])
        assert len(results) == 1
        assert results[0].check_id == "duplicate-alert-name"
        assert results[0].severity == Severity.ERROR

    def test_passes_on_unique_names(self):
        r1 = _rule(alert="HighCPU")
        r2 = _rule(alert="HighMemory")
        g = _group([r1, r2])
        assert check_duplicate_alert_name(r1, g, [r1, r2]) == []


class TestSeverityGap:
    def test_fires_when_no_warning(self):
        r = _rule(
            alert="DiskFull",
            expr='node_filesystem_avail_bytes{mountpoint="/"} < 1e9',
            labels={"severity": "critical"},
        )
        g = _group([r])
        results = check_severity_gap(r, g, [r])
        assert len(results) == 1
        assert results[0].check_id == "severity-gap"

    def test_passes_when_warning_exists(self):
        crit = _rule(
            alert="DiskFull",
            expr='node_filesystem_avail_bytes{mountpoint="/"} < 1e9',
            labels={"severity": "critical"},
        )
        warn = _rule(
            alert="DiskFillingUp",
            expr='node_filesystem_avail_bytes{mountpoint="/"} < 5e9',
            labels={"severity": "warning"},
        )
        g = _group([crit, warn])
        assert check_severity_gap(crit, g, [crit, warn]) == []

    def test_ignores_warning_severity(self):
        r = _rule(labels={"severity": "warning"})
        assert check_severity_gap(r, _group([r]), [r]) == []


# ── naming checks ────────────────────────────────────────────────────────

class TestNonCamelcaseName:
    def test_fires_on_snake_case(self):
        r = _rule(alert="high_memory")
        results = check_non_camelcase_name(r, _group(), [])
        assert len(results) == 1
        assert results[0].check_id == "non-camelcase-name"

    def test_passes_on_camelcase(self):
        r = _rule(alert="HighMemory")
        assert check_non_camelcase_name(r, _group(), []) == []

    def test_fires_on_lowercase(self):
        r = _rule(alert="highmemory")
        results = check_non_camelcase_name(r, _group(), [])
        assert len(results) == 1


# ── formatter ────────────────────────────────────────────────────────────

class TestFormatter:
    def test_text_alignment(self):
        r1 = _rule(alert="A", line=1, source_file="x.yaml")
        r2 = _rule(alert="LongName", line=100, source_file="x.yaml")
        results = [
            LintResult(rule=r1, severity=Severity.WARNING, check_id="c1", message="m1"),
            LintResult(rule=r2, severity=Severity.INFO, check_id="c2", message="m2"),
        ]
        text = format_results(results, file_count=1, output_format="text")
        lines = text.strip().split("\n")
        assert "[warning]" in lines[0]
        assert "[info]" in lines[1]

    def test_json_output(self):
        r = _rule(alert="Test", line=5, source_file="test.yaml")
        results = [
            LintResult(rule=r, severity=Severity.WARNING, check_id="c1", message="m1"),
        ]
        raw = format_results(results, file_count=1, output_format="json")
        doc = json.loads(raw)
        assert doc["summary"]["total"] == 1
        assert doc["summary"]["warnings"] == 1
        assert len(doc["results"]) == 1
        assert doc["results"][0]["check_id"] == "c1"
        assert doc["results"][0]["severity"] == "warning"

    def test_json_empty(self):
        raw = format_results([], file_count=2, output_format="json")
        doc = json.loads(raw)
        assert doc["summary"]["total"] == 0
        assert doc["results"] == []

    def test_no_issues_text(self):
        text = format_results([], file_count=3, output_format="text")
        assert "No issues" in text
        assert "3 files" in text


# ── integration: fixture files ───────────────────────────────────────────

class TestFixtures:
    def test_good_rules_clean(self):
        groups = load_file(FIXTURES / "good_rules.yaml")
        results = run_checks(groups)
        assert len(results) == 0, (
            f"Expected clean run but got: "
            + "; ".join(f"{r.check_id} on {r.rule.alert}" for r in results)
        )

    def test_bad_rules_has_findings(self):
        groups = load_file(FIXTURES / "bad_rules.yaml")
        results = run_checks(groups)
        ids = _ids(results)
        assert "missing-for" in ids
        assert "missing-severity" in ids
        assert "short-for-critical" in ids
        assert "missing-runbook" in ids
        assert "absent-without-for" in ids
        assert "duplicate-alert-name" in ids
        assert "non-camelcase-name" in ids
        assert "severity-gap" in ids

    def test_bad_rules_has_errors(self):
        groups = load_file(FIXTURES / "bad_rules.yaml")
        results = run_checks(groups)
        assert any(r.severity == Severity.ERROR for r in results)


# ── CLI exit codes ───────────────────────────────────────────────────────

class TestCLI:
    def test_exit_0_on_clean(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", str(FIXTURES / "good_rules.yaml")],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

    def test_exit_1_on_problems(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", str(FIXTURES / "bad_rules.yaml")],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 1
        assert "Found" in result.stdout

    def test_version_flag(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", "--version"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "0.1.0" in result.stdout

    def test_exit_2_on_missing_file(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", "nonexistent.yaml"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2

    def test_json_format_flag(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", "--format", "json",
             str(FIXTURES / "bad_rules.yaml")],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 1
        doc = json.loads(result.stdout)
        assert doc["summary"]["total"] > 0
        assert isinstance(doc["results"], list)

    def test_json_clean_file(self):
        result = subprocess.run(
            [sys.executable, "-m", "alertlint", "--format", "json",
             str(FIXTURES / "good_rules.yaml")],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        doc = json.loads(result.stdout)
        assert doc["summary"]["total"] == 0
