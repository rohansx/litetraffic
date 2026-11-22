"""Plain-text renderings of command results for terminals (the --json output is the stable contract)."""

from __future__ import annotations

import json
from pathlib import Path


def _number(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "?" if value is None else str(value)


def _journeys(result: dict) -> str:
    delivered = _number(result.get("metrics", {}).get("iterations"))
    return f"journeys: {delivered}/{_number(result.get('planned_journeys'))}"


def format_export(result: dict) -> list[str]:
    lines = [f"wrote: {result['out']}"]
    lines += [f"measured: {line}" for line in result["measured"]]
    return lines + [f"assumed: {line}" for line in result["assumed"]]


def format_verify(result: dict, output_dir: Path) -> list[str]:
    if result.get("mode") == "repeat":
        lines = [
            f"verdict: {result['verdict'].upper()}  lifecycle: {result['lifecycle']}"
            f"  runs: {result['completed_runs']}/{result['requested_runs']}"
            f"  consistent: {'yes' if result['consistent'] else 'no'}"
        ]
        for run in result["runs"]:
            lines.append(f"seed {run['seed']}  {run['verdict'].upper()}  {run['lifecycle']}  {_journeys(run)}")
        lines += format_tally(result)[1:]
        lines.append(f"summary: {Path(output_dir).resolve() / result['result']}")
        return lines
    lines = [f"verdict: {result['verdict'].upper()}  lifecycle: {result['lifecycle']}  {_journeys(result)}"]
    lines += [
        f"{item['id']}  {item['status']}  {item['samples']}" + (f"  ({item['reason']})" if item.get("reason") else "")
        for item in result.get("assertions", [])
    ]
    if unexpected := result.get("metrics", {}).get("unexpected_http_failure_rate"):
        lines.append(f"unexpected HTTP failure rate: {unexpected['rate'] * 100:.1f}% ({unexpected['failed']}/{unexpected['samples']})")
    lines += [f"- {limitation}" for limitation in result.get("limitations", [])]
    if "run_id" in result and "report" in result:
        lines.append(f"report: {Path(output_dir).resolve() / result['run_id'] / result['report']}")
    return lines


def format_tally(result: dict) -> list[str]:
    lines = [f"verdict: {result['verdict'].upper()}  runs: {result['runs']}"]
    for name, entry in result.get("assertions", {}).items():
        lines.append(f"{name}  pass {entry['pass']}  fail {entry['fail']}  unknown {entry['unknown']}")
        lines += [f"  failed: seed {run.get('seed', '?')}  {run.get('run_id', '?')}" for run in entry["failed_runs"]]
    return lines


def format_diff(result: dict) -> list[str]:
    lines = [f"verdict: {result['verdict'].upper()}"]
    lines += [f"- {reason}" for reason in result.get("reasons", [])]
    incompatible = result.get("incompatibilities", [])
    lines.append(f"compatibility: incompatible ({', '.join(incompatible)})" if incompatible else "compatibility: comparable")
    lines += [f"regression: {item}" for item in result["correctness"]["assertion_regressions"]]
    p95 = result["performance"]["p95"]
    change = "" if p95["change_percent"] is None else f" ({p95['change_percent']:+}%)"
    baseline = "n/a" if p95["baseline_ms"] is None else f"{p95['baseline_ms']}ms"
    candidate = "n/a" if p95["candidate_ms"] is None else f"{p95['candidate_ms']}ms"
    lines.append(f"p95: {baseline} -> {candidate}{change}  status: {p95['status']}")
    if unexpected := result["performance"].get("unexpected_http_error_rate"):
        before, after = ("n/a" if rate is None else f"{rate * 100:.1f}%" for rate in (unexpected["baseline"], unexpected["candidate"]))
        change = "" if unexpected["change_percentage_points"] is None else f" ({unexpected['change_percentage_points']:+}pp)"
        lines.append(f"unexpected HTTP failure rate: {before} -> {after}{change}")
    for name, item in result["performance"].get("by_operation", {}).items():
        change = "" if item["change_percent"] is None else f" ({item['change_percent']:+}%)"
        lines.append(f"p95 {name}: {item['baseline_p95_ms']}ms -> {item['candidate_p95_ms']}ms{change}")
    for name, stages in result.get("journeys", {}).items():
        lines += [f"journey {name} {stage}: {item['baseline']} -> {item['candidate']} reached ({item['change']:+})" for stage, item in stages.items()]
    return lines


def format_inspect(result: dict) -> list[str]:
    lines = [
        f"name: {result['name']}",
        f"script: {result['script']}",
        f"scenario sha256: {result['scenario_sha256']}",
        f"planned journeys: {result['planned_journeys']}",
        f"max journey requests: {result['maximum_journey_requests']}",
        f"max observation requests: {result['maximum_observation_requests']}",
        f"max journey writes: {result['maximum_journey_writes']}",
    ]
    lines += [f"phase: {phase['name']}  {phase['seconds']}s at {phase['rate']}/s" for phase in result["resolved_schedule"]]
    lines += [f"assertion: {assertion}" for assertion in result["assertions"]]
    lines += [f"stages {name}: {' -> '.join(stages)}" for name, stages in result.get("stages", {}).items()]
    command = result.get("fixture", {}).get("command")
    if command:
        # ponytail: space-joined for reading, not shell-quoted; --json has the exact argv.
        lines += [f"fixture {stage}: {' '.join(command[stage])}" for stage in ("setup", "teardown")]
        lines += [f"fixture input: {name}" for name in command.get("inputs", [])]
        lines += [f"fixture command file: {name}" for name in command.get("hashed_files", [])]
    lines += [f"observation {item['assertion']} expected: {json.dumps(item['expected'])}" for item in result.get("observations", [])]
    lines += [f"observation {item['assertion']} origin env: {item['origin_env']}" for item in result.get("observations", []) if item.get("origin_env")]
    if result.get("allowed_origins_env"):
        lines.append(f"allowed origins env: {result['allowed_origins_env']}")
    return lines
