"""Per-assertion counts across runs of one scenario: how often each assertion passed, failed or could not be judged.

A seed fixes the traffic, not the timing inside the target, so a race shows on some runs and not others. The
tally is the answer to "how often", with the runs each assertion failed on so that one can be replayed.
"""

from __future__ import annotations

from pathlib import Path

from litetraffic.compare import _load_run

STATUSES = ("pass", "fail", "unknown")
FAILED_RUN_KEYS = ("run_id", "seed", "fault_plan_sha256")


def tally(results: list[dict]) -> dict[str, dict]:
    """Assertion id -> pass/fail/unknown counts over `results`, and the runs it failed on.

    A run that has no row for an assertion (a cancelled run, say) counts as unknown for it."""
    counts: dict[str, dict] = {}
    for result in results:
        for row in result.get("assertions") or []:
            entry = counts.setdefault(row["id"], {"pass": 0, "fail": 0, "unknown": 0, "failed_runs": []})
            status = row.get("status") if row.get("status") in STATUSES else "unknown"
            entry[status] += 1
            if status == "fail":
                entry["failed_runs"].append({key: result[key] for key in FAILED_RUN_KEYS if result.get(key) is not None})
    for entry in counts.values():
        entry["unknown"] = len(results) - entry["pass"] - entry["fail"]
    return counts


def tally_verdict(counts: dict[str, dict], runs: int) -> str:
    if any(entry["fail"] for entry in counts.values()):
        return "fail"
    return "pass" if counts and all(entry["pass"] == runs for entry in counts.values()) else "inconclusive"


def tally_runs(run_dirs: list[Path]) -> dict:
    """Tally the run directories, which must all be runs of the same scenario digest."""
    loaded = [_load_run(Path(run_dir)) for run_dir in run_dirs]
    digests = {run["scenario_sha256"] for run, _ in loaded}
    if len(digests) > 1:
        raise ValueError("runs are from different scenarios; a tally counts one scenario digest")
    # run.json holds the seed and fault plan digest of older or hand-assembled results that lack them.
    results = [{**{key: run[key] for key in FAILED_RUN_KEYS if key in run}, **result} for run, result in loaded]
    counts = tally(results)
    return {
        "schema_version": 1,
        "scenario_sha256": digests.pop(),
        "runs": len(results),
        "verdict": tally_verdict(counts, len(results)),
        "assertions": counts,
    }
