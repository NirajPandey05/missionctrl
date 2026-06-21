"""Benchmark result types and report formatter."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


@dataclass
class ScenarioResult:
    name: str
    passed: bool
    duration_sec: float
    metrics: Dict[str, Any]
    errors: List[str] = field(default_factory=list)


def _fmt_duration(sec: float) -> str:
    if sec < 1:
        return f"{sec*1000:.0f}ms"
    return f"{sec:.2f}s"


def _check(value, target, label: str) -> str:
    ok = "✓" if value == target else "✗"
    return f"  {ok} {label:<30} {value}  (target: {target})"


def _metric_lines(r: ScenarioResult) -> List[str]:
    m = r.metrics
    lines = []
    for key, val in m.items():
        if isinstance(val, float):
            lines.append(f"    {key:<34} {val:.2f}")
        else:
            lines.append(f"    {key:<34} {val}")
    return lines


def format_report(results: List[ScenarioResult], cli_cmd: str = "missionctrl") -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    total_time = sum(r.duration_sec for r in results)

    width = 62
    border = "─" * width

    lines = [
        "╔" + "═" * width + "╗",
        "║" + "  MissionCtrl Effectiveness Benchmark Report".center(width) + "║",
        "╚" + "═" * width + "╝",
        f"  Run: {now}   CLI: {cli_cmd}",
        "",
        f"  {'#':<3} {'Scenario':<38} {'Status':<7} {'Time'}",
        "  " + border,
    ]

    for i, r in enumerate(results, 1):
        status = "PASS" if r.passed else "FAIL"
        lines.append(
            f"  {i:<3} {r.name:<38} {status:<7} {_fmt_duration(r.duration_sec)}"
        )

    lines += [
        "  " + border,
        f"  {'Overall:':<42} {passed}/{total} passed   {_fmt_duration(total_time)}",
        "",
    ]

    lines.append("Detailed Metrics")
    lines.append("=" * (width + 2))
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        lines.append(f"\n[{status}] {r.name}  ({_fmt_duration(r.duration_sec)})")
        for key, val in r.metrics.items():
            if isinstance(val, float):
                lines.append(f"    {key:<34} {val:.3f}")
            else:
                lines.append(f"    {key:<34} {val}")
        if r.errors:
            lines.append("  Errors:")
            for e in r.errors:
                lines.append(f"    ✗ {e}")

    lines += [
        "",
        "=" * (width + 2),
        f"Result: {passed}/{total} scenarios passed",
    ]
    if passed < total:
        failed_names = [r.name for r in results if not r.passed]
        lines.append(f"Failed: {', '.join(failed_names)}")

    return "\n".join(lines)


def format_json(results: List[ScenarioResult]) -> str:
    payload = [
        {
            "name": r.name,
            "passed": r.passed,
            "duration_sec": round(r.duration_sec, 4),
            "metrics": r.metrics,
            "errors": r.errors,
        }
        for r in results
    ]
    return json.dumps({"results": payload, "summary": {
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "total_duration_sec": round(sum(r.duration_sec for r in results), 4),
    }}, indent=2)
