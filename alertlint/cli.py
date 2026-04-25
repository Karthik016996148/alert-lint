"""Command-line interface for alertlint."""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

from alertlint import __version__
from alertlint.engine import run_checks
from alertlint.formatter import format_results
from alertlint.loader import LoadError, load_file
from alertlint.models import RuleGroup, Severity


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="alertlint",
        description="Lint Prometheus alerting rule files for common quality issues.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        dest="output_format",
        help="output format (default: text)",
    )
    parser.add_argument(
        "files",
        nargs="+",
        help="YAML rule files or glob patterns to lint",
    )
    args = parser.parse_args(argv)

    paths = _resolve_paths(args.files)
    if not paths:
        print("error: no matching YAML files found", file=sys.stderr)
        sys.exit(2)

    groups: list[RuleGroup] = []
    had_load_errors = False

    for p in paths:
        try:
            groups.extend(load_file(p))
        except LoadError as exc:
            print(f"error: {exc}", file=sys.stderr)
            had_load_errors = True

    if had_load_errors and not groups:
        sys.exit(2)

    results = run_checks(groups)
    report = format_results(
        results, file_count=len(paths), output_format=args.output_format,
    )
    print(report)

    worst = max((r.severity for r in results), default=Severity.INFO)
    if had_load_errors or worst >= Severity.WARNING:
        sys.exit(1)
    sys.exit(0)


def _resolve_paths(patterns: list[str]) -> list[Path]:
    """Expand glob patterns and return unique sorted paths."""
    seen: set[Path] = set()
    result: list[Path] = []
    for pattern in patterns:
        matches = glob.glob(pattern, recursive=True)
        if not matches:
            p = Path(pattern)
            if p.is_file():
                matches = [str(p)]
        for m in matches:
            path = Path(m).resolve()
            if path not in seen:
                seen.add(path)
                result.append(path)
    result.sort()
    return result
