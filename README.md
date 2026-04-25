# alertlint

A CLI tool that statically analyzes Prometheus alerting rule files and flags common quality issues and anti-patterns. It reads one or more YAML rule files and produces a human-readable report with problems and suggestions.

```mermaid
graph LR
    A["📄 YAML Rule Files"] --> B["alertlint"]
    B --> C["✅ Clean Report"]
    B --> D["⚠️ Issue Report"]
    B --> E["📊 JSON Output"]
    style B fill:#4f46e5,stroke:#3730a3,color:#fff
```

## Quick Start

```bash
pip install -r requirements.txt
python -m alertlint rules/*.yaml
```

Or install as a package for a proper `alertlint` command:

```bash
pip install .
alertlint rules/*.yaml
```

### Example Output

```
rules.yaml:5   high_memory   [warning] missing-for: alert has no 'for' clause and will fire on the first evaluation; add e.g. 'for: 5m' to avoid transient spikes
rules.yaml:5   high_memory   [warning] missing-severity: alert has no 'severity' label; Alertmanager routing typically depends on this -- add e.g. severity: warning
rules.yaml:5   high_memory   [info]    non-camelcase-name: alert name 'high_memory' does not follow CamelCase convention (the Prometheus community standard); consider e.g. 'HighMemory'
rules.yaml:18  MetricMissing [warning] absent-without-for: alert uses absent() but has no 'for' clause; this will false-fire on Prometheus restarts before metrics are scraped -- add at least 'for: 2m'

Found 4 issues (0 errors, 3 warnings, 1 info) in 1 file.
```

### JSON Output

For CI/CD pipelines that need machine-readable output:

```bash
alertlint --format json rules/*.yaml
```

```json
{
  "summary": {
    "total": 4,
    "errors": 0,
    "warnings": 3,
    "info": 1,
    "files_scanned": 1
  },
  "results": [
    {
      "file": "rules.yaml",
      "line": 5,
      "alert": "high_memory",
      "severity": "warning",
      "check_id": "missing-for",
      "message": "alert has no 'for' clause ..."
    }
  ]
}
```

### Exit Codes

| Code | Meaning |
|------|---------|
| 0    | No errors or warnings (info-only findings are OK) |
| 1    | At least one warning or error found |
| 2    | File not found or invalid YAML |

### CI/CD Integration

alertlint is designed to run in CI pipelines. A minimal GitHub Actions example:

```yaml
# .github/workflows/lint-alerts.yaml
name: Lint Alerting Rules
on:
  pull_request:
    paths: ['alerts/**/*.yaml']

jobs:
  alertlint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install .
      - run: alertlint alerts/**/*.yaml
```

## Architecture

```mermaid
flowchart TB
    subgraph Input
        F1["rules/prod.yaml"]
        F2["rules/staging.yaml"]
    end

    subgraph Loader["loader.py"]
        L1["Parse YAML"]
        L2["Extract AlertRules"]
        L3["Resolve line numbers"]
        L1 --> L2 --> L3
    end

    subgraph Engine["engine.py"]
        direction TB
        E1["Run ALL_CHECKS\nagainst every rule"]
        E2["Sort by file, line, severity"]
        E1 --> E2
    end

    subgraph Checks["checks/"]
        direction TB
        C1["⏱ duration\nmissing-for\nshort-for-critical"]
        C2["🏷 metadata\nmissing-severity\nmissing-runbook\nmissing-summary"]
        C3["🔍 selectors\nunfiltered-selector"]
        C4["⚙ expression\nabsent-without-for"]
        C5["🔗 relationships\nduplicate-alert-name\nseverity-gap"]
        C6["✏ naming\nnon-camelcase-name"]
    end

    subgraph Formatter["formatter.py"]
        O1["Text\ncolumn-aligned"]
        O2["JSON\nstructured"]
    end

    F1 & F2 --> L1
    L3 --> E1
    C1 & C2 & C3 & C4 & C5 & C6 -.->|"fn(rule, group, all_rules)\n→ list[LintResult]"| E1
    E2 --> O1 & O2

    style Loader fill:#f0fdf4,stroke:#16a34a
    style Engine fill:#eff6ff,stroke:#2563eb
    style Checks fill:#fefce8,stroke:#ca8a04
    style Formatter fill:#fdf4ff,stroke:#9333ea
```

### Project Structure

```
alertlint/
├── __init__.py          # Package version
├── __main__.py          # python -m alertlint entry point
├── cli.py               # Argument parsing, exit codes
├── loader.py            # YAML parsing → AlertRule models
├── engine.py            # Runs all checks, collects results
├── models.py            # AlertRule, RuleGroup, LintResult, Severity
├── promql.py            # Shared PromQL constants (keywords, regex)
├── formatter.py         # Text and JSON output rendering
└── checks/
    ├── duration.py      # missing-for, short-for-critical
    ├── metadata.py      # missing-severity, missing-runbook, missing-summary
    ├── selectors.py     # unfiltered-selector (AST + regex fallback)
    ├── expression.py    # absent-without-for
    ├── relationships.py # duplicate-alert-name, severity-gap
    └── naming.py        # non-camelcase-name

tests/
├── test_checks.py       # 45 unit + integration + CLI tests
└── fixtures/
    ├── good_rules.yaml  # Clean rules (expect zero findings)
    └── bad_rules.yaml   # Rules with every anti-pattern
```

## Checks

alertlint implements 10 checks across 6 categories:

```mermaid
graph TD
    subgraph error["🔴 Error — must fix"]
        E1["duplicate-alert-name"]
    end
    subgraph warning["🟡 Warning — should fix"]
        W1["missing-for"]
        W2["short-for-critical"]
        W3["missing-severity"]
        W4["missing-runbook"]
        W5["unfiltered-selector"]
        W6["absent-without-for"]
    end
    subgraph info["🔵 Info — nice to have"]
        I1["missing-summary-or-description"]
        I2["severity-gap"]
        I3["non-camelcase-name"]
    end

    style error fill:#fef2f2,stroke:#dc2626,color:#991b1b
    style warning fill:#fffbeb,stroke:#d97706,color:#92400e
    style info fill:#eff6ff,stroke:#2563eb,color:#1e40af
```

### Duration Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `missing-for` | warning | Alert has no `for` clause and fires on the very first evaluation. Transient metric spikes (network blip, GC pause) will page on-call for a non-issue. |
| `short-for-critical` | warning | Critical/page alert has `for` under 2 minutes. Short durations on high-severity alerts cause pages on brief, self-resolving blips. |

### Metadata Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `missing-severity` | warning | No `severity` label. Alertmanager routing rules almost universally match on this label -- without it, alerts land in a default route or get silently dropped. |
| `missing-runbook` | warning | Critical alert has no `runbook_url` annotation. An on-call engineer at 3 AM needs a link to follow, not a PromQL expression to decipher. |
| `missing-summary-or-description` | info | No `summary` or `description` annotation. The notification arrives with just the alert name and raw labels. |

### Selector Quality Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `unfiltered-selector` | warning | PromQL expression references a metric with zero label matchers (e.g., bare `up == 0`). This can match every target in the cluster, creating an alert storm. |

### Expression Anti-Pattern Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `absent-without-for` | warning | Uses `absent()` without `for` (or `for` under 1 minute). On Prometheus restart, metrics haven't been scraped yet, so `absent()` fires immediately -- a false positive. The `for` clause gives scraping time to catch up. |

### Cross-Rule Relationship Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `duplicate-alert-name` | error | Same alert name appears multiple times in one group. This is almost always a copy-paste mistake that produces duplicate pages. |
| `severity-gap` | info | A group has a critical alert but no corresponding warning for the same signal (detected via shared metric names). Teams lose early-warning visibility and jump straight to paging. |

### Naming Convention Checks
| Check | Severity | What It Catches |
|-------|----------|-----------------|
| `non-camelcase-name` | info | Alert name doesn't follow CamelCase, the convention endorsed by Prometheus docs and the broader community. |

## Running Tests

```bash
python -m pytest tests/ -v
```

```
45 passed in 2.5s
```

## Design Decisions and Tradeoffs

### Static analysis only -- no live Prometheus required

The tool is purely offline. It parses YAML and analyzes PromQL without connecting to a running Prometheus server. This was a deliberate choice:

- **Why**: The primary use case is CI/CD pipelines and code review, where a live Prometheus may not be available. It also means zero configuration -- point it at files and go.
- **Tradeoff**: We can't verify that metrics actually exist, that selectors match real series, or estimate alert firing frequency. Tools like Cloudflare's [pint](https://github.com/cloudflare/pint) fill that gap with live server access. alertlint complements rather than replaces live validation.

### PromQL parsing with regex fallback

```mermaid
flowchart LR
    Expr["PromQL expression"] --> Try{"promql-parser\navailable?"}
    Try -->|Yes| AST["AST walk\n✅ Correct by construction"]
    Try -->|No| Regex["Regex heuristics\n⚠️ Best-effort"]
    AST --> Result["Unfiltered selectors"]
    Regex --> Result

    style AST fill:#f0fdf4,stroke:#16a34a
    style Regex fill:#fffbeb,stroke:#d97706
```

For expression-level checks (unfiltered selectors, `absent()` detection), we use the `promql-parser` library (Rust-backed, from the Prometheus ecosystem) to get a proper AST. If the library isn't available (e.g., no binary wheel for the platform), we fall back to regex heuristics.

- **Why**: AST parsing is correct by construction -- it handles nested expressions, function calls, and operator precedence properly. But the Rust binding has limited platform support.
- **Tradeoff**: The regex fallback is best-effort and can produce false positives/negatives on complex expressions (e.g., subqueries, nested aggregations). In practice, the library installs fine on Linux, macOS, and Windows with Python 3.8+.

### Three severity levels with opinionated exit codes

```mermaid
flowchart LR
    Results["Lint results"] --> Max{"Worst\nseverity?"}
    Max -->|"error / warning"| E1["Exit 1\n🚫 Block merge"]
    Max -->|"info only"| E0["Exit 0\n✅ Pass"]
    Load["Load failure"] --> E2["Exit 2\n💥 Bad input"]

    style E0 fill:#f0fdf4,stroke:#16a34a
    style E1 fill:#fef2f2,stroke:#dc2626
    style E2 fill:#fef2f2,stroke:#dc2626
```

Findings are classified as `error` (likely broken), `warning` (probably noisy/unreliable), and `info` (style/best-practice). The tool exits with code 1 if there are any errors or warnings, and 0 if only info-level findings.

- **Why**: In CI, you want to block merges on real problems but not on style nits. The three-level model matches how teams actually triage: errors must be fixed, warnings should be fixed, info is nice-to-have.
- **Tradeoff**: Some teams may want to promote certain info checks to warnings (e.g., enforcing runbooks on all alerts, not just critical). A future `--severity-override` flag would address this, but was omitted to keep the first version simple.

### JSON output for CI/CD integration

The `--format json` flag produces structured output that downstream tools can parse -- GitHub Actions annotations, Slack bots, custom dashboards, or aggregation across many rule files.

- **Why**: A linter that only produces human-readable output is only useful in a terminal. JSON output makes alertlint composable with other tooling.
- **Tradeoff**: The JSON schema is intentionally flat and simple. A more complex schema (e.g., grouping results by file or by check) could be more ergonomic for some consumers, but flat arrays are the easiest to process with `jq`, Python scripts, and CI tooling.

### Check selection and scope

We chose 10 checks across 6 categories rather than trying to be exhaustive. The selection was guided by which issues cause the most real-world pain during incidents:

1. **Missing `for` and short-for-critical** are the #1 source of alert noise. Every SRE guide and every post-incident review about alert fatigue points to these.
2. **Missing metadata** (severity, runbook, summary) directly impacts mean-time-to-resolve. An alert without context forces the responder to context-switch into detective mode.
3. **Unfiltered selectors** cause alert storms -- one bad rule creates N alerts where N is the number of matching time series.
4. **`absent()` without `for`** is subtle and often overlooked. It only manifests on Prometheus restarts, which happen infrequently enough that teams don't notice until it wakes them up during a maintenance window.
5. **Duplicate names** are a mechanical check but catch real copy-paste errors.
6. **Severity gap** is the most opinionated check. Not every critical alert needs a warning counterpart, but flagging the gap prompts a useful conversation.

### What we intentionally left out

- **PromQL syntax validation**: `promtool check rules` already does this well. Duplicating it adds complexity without adding value.
- **Alertmanager config analysis**: Routing, grouping, and inhibition rules live in a different file with a different schema. Analyzing them together would be valuable but doubles the scope.
- **Threshold reasonableness**: Determining whether `> 0.8` is a good threshold requires domain knowledge about the service. Static analysis can't judge this.
- **SLO burn-rate pattern detection**: Recognizing multi-window burn-rate alerts (the Google SRE gold standard) would be a high-value check but requires understanding recording rule chains, which crosses file boundaries.

### Extensibility

Each check is a plain function with the signature `(rule, group, all_rules) -> list[LintResult]`. Adding a new check means writing a function and adding it to the `ALL_CHECKS` list in `engine.py`. There's no class hierarchy, no registration decorator, no plugin system -- just a list of functions. This was intentional: the tool is small enough that indirection would hurt readability more than it helps extensibility.

```python
# Adding a new check is two steps:
# 1. Write the function
def check_my_new_rule(rule, group, all_rules):
    if looks_bad(rule):
        return [LintResult(rule=rule, severity=Severity.WARNING,
                           check_id="my-check", message="...")]
    return []

# 2. Add it to the list in engine.py
ALL_CHECKS.append(check_my_new_rule)
```
