import hashlib
import json

import pytest
from pydantic import ValidationError

from litetraffic.cli import main
from litetraffic.compare import compare_runs
from litetraffic.faultplan import load_fault_plan
from litetraffic.runner import verify
from test_compare import write_run
from test_runner import assertion, fake_k6
from test_scenario import write_bundle

PLAN = {"schema_version": 1, "seed": 42, "faults": [{"kind": "retry", "target": "create_payment", "params": {"after_ms": 50}}]}


def write_plan(tmp_path, plan=PLAN):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    return path


def test_load_fault_plan_returns_the_plan_and_a_digest_that_ignores_key_order(tmp_path):
    plan, digest = load_fault_plan(write_plan(tmp_path), 42)
    _, reordered = load_fault_plan(write_plan(tmp_path, dict(reversed(PLAN.items()))), 42)

    assert plan == PLAN
    assert digest == reordered == hashlib.sha256(json.dumps(PLAN, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_load_fault_plan_refuses_a_plan_for_another_seed(tmp_path):
    with pytest.raises(ValueError, match="fault plan seed 42 does not match run seed 7"):
        load_fault_plan(write_plan(tmp_path), 7)


@pytest.mark.parametrize("fault", [{"kind": "meteor", "target": "x"}, {"kind": "retry"}, {"kind": "retry", "target": "x", "extra": 1}])
def test_load_fault_plan_refuses_unknown_kinds_missing_targets_and_extra_keys(tmp_path, fault):
    with pytest.raises(ValidationError):
        load_fault_plan(write_plan(tmp_path, PLAN | {"faults": [fault]}), 42)


def test_load_fault_plan_refuses_non_json(tmp_path):
    path = tmp_path / "plan.json"
    path.write_text("not json")

    with pytest.raises(ValueError, match="not valid JSON"):
        load_fault_plan(path, 42)


def run(tmp_path, monkeypatch, **kwargs):
    events = [assertion("accepted_orders_persist") for _ in range(20)]
    monkeypatch.setenv("FAKE_K6_EVENTS", json.dumps(events))
    return verify("http://127.0.0.1:8000", write_bundle(tmp_path / "scenario"), tmp_path / "runs", str(fake_k6(tmp_path, events)), seed=42, **kwargs)


def test_verify_records_the_fault_plan_in_the_run_and_its_artifact_manifest(tmp_path, monkeypatch):
    result = run(tmp_path, monkeypatch, fault_plan=write_plan(tmp_path))

    run_dir = tmp_path / "runs" / result["run_id"]
    _, digest = load_fault_plan(write_plan(tmp_path), 42)
    assert result["verdict"] == "pass" and result["fault_plan_sha256"] == digest
    assert json.loads((run_dir / "run.json").read_text())["fault_plan_sha256"] == digest
    assert json.loads((run_dir / "fault_plan.json").read_text()) == PLAN
    assert "fault_plan.json" in [entry["path"] for entry in json.loads((run_dir / "artifacts.json").read_text())["files"]]


def test_verify_without_a_fault_plan_records_none(tmp_path, monkeypatch):
    result = run(tmp_path, monkeypatch)

    assert "fault_plan_sha256" not in result
    assert not (tmp_path / "runs" / result["run_id"] / "fault_plan.json").exists()


def test_an_invalid_fault_plan_stops_the_run_before_a_run_directory_exists(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="does not match run seed"):
        run(tmp_path, monkeypatch, fault_plan=write_plan(tmp_path, PLAN | {"seed": 1}))

    assert not (tmp_path / "runs").exists()


def test_fault_plan_with_consecutive_seed_repeat_is_refused(tmp_path, capsys):
    status = main(["verify", "scenario", "--target", "http://example.test", "--repeat", "3", "--fault-plan", str(write_plan(tmp_path)), "--json"])

    assert status == 3
    assert "requires --same-seed" in json.loads(capsys.readouterr().out)["error"]


def test_diff_treats_runs_under_different_fault_plans_as_incompatible(tmp_path):
    baseline, candidate = write_run(tmp_path / "a", "a"), write_run(tmp_path / "b", "b")
    run_json = json.loads((candidate / "run.json").read_text())
    (candidate / "run.json").write_text(json.dumps(run_json | {"fault_plan_sha256": "abc"}))

    assert compare_runs(baseline, candidate)["incompatibilities"] == ["fault_plan_sha256"]
