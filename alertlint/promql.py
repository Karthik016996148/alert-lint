"""Shared PromQL constants and helpers used by multiple check modules."""

from __future__ import annotations

import re

METRIC_NAME_RE = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")

PROMQL_KEYWORDS: frozenset[str] = frozenset({
    # Functions
    "abs", "absent", "absent_over_time", "avg_over_time", "ceil",
    "changes", "clamp", "clamp_max", "clamp_min", "count_over_time",
    "day_of_month", "day_of_week", "day_of_year", "days_in_month",
    "delta", "deriv", "exp", "floor", "group", "histogram_quantile",
    "holt_winters", "hour", "idelta", "increase", "irate",
    "label_join", "label_replace", "last_over_time", "ln", "log10",
    "log2", "max_over_time", "min_over_time", "minute", "month",
    "predict_linear", "present_over_time", "quantile_over_time",
    "rate", "resets", "round", "scalar", "sgn", "sort", "sort_desc",
    "sqrt", "stddev_over_time", "stdvar_over_time", "sum_over_time",
    "time", "timestamp", "vector", "year",
    # Aggregation operators
    "avg", "bottomk", "count", "count_values", "max", "min",
    "quantile", "stddev", "stdvar", "sum", "topk",
    # Binary operator modifiers and keywords
    "and", "or", "unless", "on", "ignoring", "by", "without",
    "bool", "offset", "inf", "nan",
})

YAML_RULE_KEYS: frozenset[str] = frozenset({
    "for", "keep_firing_for", "alert", "expr", "labels", "annotations",
})
