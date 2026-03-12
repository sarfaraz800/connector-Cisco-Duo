import sys
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _safe_percent(value) -> str:
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def _aggregate_percent(files: dict, include_predicate) -> float | None:
    covered = 0
    total = 0
    for filename, details in files.items():
        if not include_predicate(filename):
            continue
        summary = (details or {}).get("summary", {})
        num_statements = summary.get("num_statements")
        covered_lines = summary.get("covered_lines")
        if not isinstance(num_statements, int) or not isinstance(covered_lines, int):
            continue
        if num_statements <= 0:
            continue
        total += num_statements
        covered += covered_lines
    if total <= 0:
        return None
    return (covered / total) * 100.0


def pytest_sessionfinish(session, exitstatus):
    coverage_path = ROOT / "coverage.json"
    report_path = ROOT / "docs" / "Test_Report.md"

    terminal_reporter = session.config.pluginmanager.getplugin("terminalreporter")

    failed_nodeids = []
    if terminal_reporter is not None:
        for report in terminal_reporter.stats.get("failed", []):
            nodeid = getattr(report, "nodeid", None)
            if nodeid:
                failed_nodeids.append(nodeid)

    per_file = []
    total_coverage = "N/A"
    if coverage_path.exists():
        try:
            data = json.loads(coverage_path.read_text(encoding="utf-8"))
            totals = data.get("totals", {})
            total_coverage = _safe_percent(totals.get("percent_covered"))

            files = data.get("files", {})
            for filename, details in files.items():
                summary = details.get("summary", {})
                per_file.append((filename, _safe_percent(summary.get("percent_covered"))))

            per_file.sort(key=lambda x: x[0])
        except (OSError, json.JSONDecodeError):
            per_file = []
            total_coverage = "N/A"

    prd_targets = {
        "Overall line coverage": 80.0,
        "OCSF Transformer": 90.0,
        "Action Handler": 90.0,
        "Duo API Client": 85.0,
        "Other components": 75.0,
    }

    files = {}
    overall_pct = None
    if coverage_path.exists():
        try:
            data = json.loads(coverage_path.read_text(encoding="utf-8"))
            files = data.get("files", {}) or {}
            totals = data.get("totals", {}) or {}
            overall_pct = totals.get("percent_covered")
            if isinstance(overall_pct, str):
                try:
                    overall_pct = float(overall_pct)
                except ValueError:
                    overall_pct = None
        except (OSError, json.JSONDecodeError):
            files = {}
            overall_pct = None

    def is_transformer(path: str) -> bool:
        return path.startswith("src/transformers/ocsf_") and path.endswith(".py")

    def is_action_handler(path: str) -> bool:
        return path.startswith("src/connectors/cisco_duo/actions/") or path == "src/connectors/actions.py"

    def is_duo_client(path: str) -> bool:
        return path == "src/connectors/cisco_duo/client.py"

    def is_other(path: str) -> bool:
        if not path.startswith("src/"):
            return False
        return not (is_transformer(path) or is_action_handler(path) or is_duo_client(path))

    achieved = {
        "Overall line coverage": float(overall_pct) if isinstance(overall_pct, (int, float)) else None,
        "OCSF Transformer": _aggregate_percent(files, is_transformer),
        "Action Handler": _aggregate_percent(files, is_action_handler),
        "Duo API Client": _aggregate_percent(files, is_duo_client),
        "Other components": _aggregate_percent(files, is_other),
    }

    run_dt = datetime.now(timezone.utc).astimezone()
    lines = [
        "# Test Report",
        "",
        f"**Run timestamp:** {run_dt.isoformat(timespec='seconds')}",
        f"**Exit status:** {exitstatus}",
        "",
        "## Test Coverage Target (from PRD)",
        "",
    ]

    for area_name in [
        "Overall line coverage",
        "OCSF Transformer",
        "Action Handler",
        "Duo API Client",
        "Other components",
    ]:
        target = prd_targets[area_name]
        got = achieved.get(area_name)
        got_str = _safe_percent(got)
        status = "PASS" if isinstance(got, (int, float)) and got >= target else "FAIL"
        lines.extend([
            f"### {area_name}",
            "",
            f"- Target: {target:.0f}%",
            f"- Achieved: {got_str}",
            f"- Status: {status}",
            "",
        ])

    lines.extend([
        "## Per-file coverage",
        "",
        "| File | Coverage |",
        "| --- | ---: |",
    ])

    if per_file:
        for filename, pct in per_file:
            lines.append(f"| `{filename}` | {pct} |")
    else:
        lines.append("| *(coverage data unavailable)* | N/A |")

    lines.extend([
        "",
        "## Failed Tests",
        "",
    ])

    if failed_nodeids:
        for nodeid in failed_nodeids:
            lines.append(f"- `{nodeid}`")
    else:
        lines.append("- *(none)*")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
