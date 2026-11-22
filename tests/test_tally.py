import json

import pytest

from litetraffic.cli import main
from litetraffic.series import repeat_verify
from litetraffic.tally import tally, tally_runs
from test_compare import write_run


def result(run_id, seed, **statuses):
    return {"run_id": run_id, "seed": seed, "assertions": [{"id": name, "status": status} for name, status in statuses.items()]}


def test_tally_counts_each_assertion_and_names_the_runs_it_failed_on():
    counts = tally([
        result("r1", 1, one_charge="pass", stock="pass"),
        result("r2", 2, one_charge="fail", stock="unknown") | {"fault_plan_sha256": "abc"},
        result("r3", 3, one_charge="pass", stock="pass"),
    ])

    assert counts["one_charge"] == {"pass": 2, "fail": 1, "unknown": 0, "failed_runs": [{"run_id": "r2", "seed": 2, "fault_plan_sha256": "abc"}]}
    assert counts["stock"] == {"pass": 2, "fail": 0, "unknown": 1, "failed_runs": []}


def test_a_run_without_a_row_for_an_assertion_counts_as_unknown():
    counts = tally([result("r1", 1, one_charge="pass"), {"run_id": "r2", "seed": 2, "assertions": []}])

    assert counts["one_charge"] == {"pass": 1, "fail": 0, "unknown": 1, "failed_runs": []}


def test_tally_runs_reads_run_directories_of_one_scenario(tmp_path):
    kept, broken = write_run(tmp_path / "a", "a"), write_run(tmp_path / "b", "b", verdict="fail")

    summary = tally_runs([kept, broken])

    assert summary["runs"] == 2 and summary["verdict"] == "fail" and summary["scenario_sha256"] == "same-scenario"
    assert summary["assertions"]["report_complete"] == {"pass": 1, "fail": 1, "unknown": 0, "failed_runs": [{"run_id": "b", "seed": 42}]}


def test_tally_runs_refuses_runs_of_different_scenarios(tmp_path):
    first, other = write_run(tmp_path / "a", "a"), write_run(tmp_path / "b", "b", scenario_sha256="other")

    with pytest.raises(ValueError, match="different scenarios"):
        tally_runs([first, other])


@pytest.mark.parametrize(("verdicts", "status"), [(("pass", "pass"), 0), (("pass", "fail"), 1)])
def test_tally_command_exit_status_follows_the_counts(tmp_path, capsys, verdicts, status):
    for name, verdict in zip("ab", verdicts):
        write_run(tmp_path / name, name, verdict=verdict)

    assert main(["tally", "a", "b", "--runs-dir", str(tmp_path), "--json"]) == status
    assert json.loads(capsys.readouterr().out)["runs"] == 2


def test_tally_command_human_output_names_the_failing_seed(tmp_path, capsys):
    write_run(tmp_path / "a", "a")
    write_run(tmp_path / "b", "b", verdict="fail")

    main(["tally", "a", "b", "--runs-dir", str(tmp_path)])

    assert capsys.readouterr().out.splitlines() == ["verdict: FAIL  runs: 2", "report_complete  pass 1  fail 1  unknown 0", "  failed: seed 42  b"]


def test_repeat_summary_carries_the_tally(tmp_path, monkeypatch):
    import litetraffic.runner as runner

    def run_once(target, scenario, output_dir, k6_path, seed, capture=None):
        status = "fail" if seed == 1 else "pass"
        return result(f"run-{seed}", seed, one_charge=status) | {"verdict": status, "lifecycle": "finished"}

    monkeypatch.setattr(runner, "verify", run_once)

    summary = repeat_verify("http://example.test", "scenario", tmp_path, repeats=3)

    assert summary["assertions"]["one_charge"] == {"pass": 2, "fail": 1, "unknown": 0, "failed_runs": [{"run_id": "run-1", "seed": 1}]}
