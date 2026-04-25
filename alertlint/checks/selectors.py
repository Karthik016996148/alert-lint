"""Checks for overly broad or narrow metric selectors in PromQL expressions."""

from __future__ import annotations

from alertlint.models import AlertRule, LintResult, RuleGroup, Severity
from alertlint.promql import METRIC_NAME_RE, PROMQL_KEYWORDS, YAML_RULE_KEYS


def _try_promql_parser(expr: str) -> list[str] | None:
    """Use promql-parser AST to find unfiltered selectors. Returns metric
    names that have zero label matchers, or None if the library is unavailable."""
    try:
        import promql_parser  # type: ignore[import-untyped]
    except ImportError:
        return None

    try:
        ast = promql_parser.parse(expr)
    except Exception:
        return None

    unfiltered: list[str] = []
    _walk_ast(ast, unfiltered)
    return unfiltered


def _walk_ast(node: object, unfiltered: list[str], inside_absent: bool = False) -> None:
    """Recursively walk the promql-parser AST looking for VectorSelectors
    with no label matchers.  Skips selectors inside absent() calls, where
    an unfiltered metric is intentional."""
    if node is None:
        return

    node_type = type(node).__name__

    if node_type == "VectorSelector":
        if inside_absent:
            return
        name = getattr(node, "name", None) or ""
        matchers_obj = getattr(node, "matchers", None)
        matcher_list = getattr(matchers_obj, "matchers", None) if matchers_obj else None
        has_matchers = matcher_list is not None and len(matcher_list) > 0
        if name and not has_matchers:
            unfiltered.append(name)
        return

    if node_type == "MatrixSelector":
        vs = getattr(node, "vector_selector", None)
        if vs is not None:
            _walk_ast(vs, unfiltered, inside_absent)
        return

    if node_type == "Call":
        func = getattr(node, "func", None)
        func_name = getattr(func, "name", "") if func else ""
        child_absent = func_name in ("absent", "absent_over_time")
        for arg in getattr(node, "args", []) or []:
            _walk_ast(arg, unfiltered, inside_absent or child_absent)
        return

    for attr_name in ("expr", "lhs", "rhs", "args", "param"):
        child = getattr(node, attr_name, None)
        if child is None:
            continue
        if isinstance(child, list):
            for item in child:
                _walk_ast(item, unfiltered, inside_absent)
        else:
            _walk_ast(child, unfiltered, inside_absent)


def _regex_fallback(expr: str) -> list[str]:
    """Heuristic regex approach: find metric names not followed by '{'."""
    unfiltered: list[str] = []
    i = 0
    while i < len(expr):
        m = METRIC_NAME_RE.match(expr, i)
        if not m:
            i += 1
            continue
        name = m.group(0)
        end = m.end()
        i = end

        if name.lower() in PROMQL_KEYWORDS or name.lower() in YAML_RULE_KEYS:
            continue
        if name.startswith("__"):
            continue

        rest = expr[end:].lstrip()
        if rest.startswith("{") or rest.startswith("(") or rest.startswith("["):
            continue
        unfiltered.append(name)
    return unfiltered


def check_unfiltered_selector(
    rule: AlertRule,
    group: RuleGroup,
    all_rules: list[AlertRule],
) -> list[LintResult]:
    ast_result = _try_promql_parser(rule.expr)

    if ast_result is not None:
        metrics = ast_result
    else:
        metrics = _regex_fallback(rule.expr)

    results: list[LintResult] = []
    seen: set[str] = set()
    for metric in metrics:
        if metric in seen:
            continue
        seen.add(metric)
        results.append(
            LintResult(
                rule=rule,
                severity=Severity.WARNING,
                check_id="unfiltered-selector",
                message=(
                    f"expression uses '{metric}' without label filters; "
                    f"this may match every series in the cluster and "
                    f"cause alert storms"
                ),
            )
        )
    return results
