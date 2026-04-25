"""Human-readable and JSON output for lint results."""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from alertlint.models import LintResult, Severity

_SEVERITY_TAGS = {
    Severity.ERROR: "error",
    Severity.WARNING: "warning",
    Severity.INFO: "info",
}


def format_results(
    results: list[LintResult],
    file_count: int,
    output_format: str = "text",
) -> str:
    if output_format == "json":
        return _format_json(results, file_count)
    return _format_text(results, file_count)


def _format_text(results: list[LintResult], file_count: int) -> str:
    """Render lint results as a column-aligned human-readable report."""
    if not results:
        files_word = "file" if file_count == 1 else "files"
        return f"No issues found in {file_count} {files_word}."

    locs = [_location(r) for r in results]
    names = [r.rule.alert for r in results]
    tags = [f"[{_SEVERITY_TAGS[r.severity]}]" for r in results]

    loc_w = max(len(l) for l in locs)
    name_w = max(len(n) for n in names)
    tag_w = max(len(t) for t in tags)

    lines: list[str] = []
    for r, loc, name, tag in zip(results, locs, names, tags):
        lines.append(
            f"{loc:<{loc_w}}  {name:<{name_w}}  "
            f"{tag:<{tag_w}} {r.check_id}: {r.message}"
        )

    counts = Counter(r.severity for r in results)
    summary_parts = [
        f"{counts.get(Severity.ERROR, 0)} errors",
        f"{counts.get(Severity.WARNING, 0)} warnings",
        f"{counts.get(Severity.INFO, 0)} info",
    ]
    files_word = "file" if file_count == 1 else "files"
    total = len(results)
    issues_word = "issue" if total == 1 else "issues"
    lines.append("")
    lines.append(
        f"Found {total} {issues_word} "
        f"({', '.join(summary_parts)}) in {file_count} {files_word}."
    )
    return "\n".join(lines)


def _format_json(results: list[LintResult], file_count: int) -> str:
    counts = Counter(r.severity for r in results)
    doc = {
        "summary": {
            "total": len(results),
            "errors": counts.get(Severity.ERROR, 0),
            "warnings": counts.get(Severity.WARNING, 0),
            "info": counts.get(Severity.INFO, 0),
            "files_scanned": file_count,
        },
        "results": [
            {
                "file": _relative_path(r.rule.source_file),
                "line": r.rule.line,
                "alert": r.rule.alert,
                "severity": _SEVERITY_TAGS[r.severity],
                "check_id": r.check_id,
                "message": r.message,
            }
            for r in results
        ],
    }
    return json.dumps(doc, indent=2)


def _relative_path(source_file: str) -> str:
    """Show the file path relative to cwd when possible."""
    if not source_file:
        return "<unknown>"
    try:
        return str(Path(source_file).relative_to(Path.cwd()))
    except ValueError:
        return os.path.basename(source_file)


def _location(r: LintResult) -> str:
    name = _relative_path(r.rule.source_file)
    if r.rule.line:
        return f"{name}:{r.rule.line}"
    return name
