"""Tests for inspecting saved research experiments."""

import json
from unittest.mock import Mock, patch

import pytest

from cassandra.research.experiment import run_experiment
from cassandra.research.inspection import inspect_run, main
from cassandra.research.models import TrialStatus
from cassandra.research.store import TrialStore


def test_inspect_completed_run_matches_runner_summary(tmp_path):
    infer = Mock(side_effect=["{}", TimeoutError("Timed out")])
    summary = run_experiment(
        TrialStore(tmp_path), {}, {"z-control": "One", "a-context": "Two"},
        1, infer, json.loads,
    )

    inspection = inspect_run(summary.run_dir)

    assert inspection.run_dir == summary.run_dir
    assert inspection.outcome_counts == summary.outcome_counts
    assert inspection.raw_only_trial_ids == ()
    assert inspection.missing_trial_ids == ()


def test_inspect_interrupted_run_without_changing_artifacts(tmp_path):
    store = TrialStore(tmp_path)
    save_result = store.save_trial_result

    def fail_second_save(run_dir, result):
        if result.trial_id == 2:
            raise OSError("Disk unavailable")
        return save_result(run_dir, result)

    with patch.object(store, "save_trial_result", side_effect=fail_second_save):
        with pytest.raises(OSError, match="Disk unavailable"):
            run_experiment(
                store, {}, {"control": "Observe."}, 3, lambda _: "{}", json.loads,
            )
    (run_dir,) = tmp_path.iterdir()
    before = {path: path.read_bytes() for path in run_dir.rglob("*") if path.is_file()}

    inspection = inspect_run(run_dir)

    assert inspection.outcome_counts == {"control": {TrialStatus.SUCCESS: 1}}
    assert inspection.raw_only_trial_ids == (2,)
    assert inspection.missing_trial_ids == (3,)
    assert {path: path.read_bytes() for path in run_dir.rglob("*") if path.is_file()} == before


def test_inspect_run_rejects_result_with_wrong_trial_identity(tmp_path):
    summary = run_experiment(
        TrialStore(tmp_path), {}, {"control": "Observe."}, 1, lambda _: "{}", json.loads,
    )
    path = summary.run_dir / "trials" / "1.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result["trial_id"] = 2
    path.write_text(json.dumps(result), encoding="utf-8")

    with pytest.raises(ValueError, match="1.json"):
        inspect_run(summary.run_dir)


def test_inspection_command_prints_json_for_partial_run(tmp_path, capsys):
    store = TrialStore(tmp_path)
    run = store.create_run({"repeats": 3}, {"control": "Observe."})
    store.save_raw_response(run, 2, "{}")
    inspection = inspect_run(run)

    assert main([str(run)]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out) == {
        "run_dir": str(run),
        "outcome_counts": {"control": {}},
        "raw_only_trial_ids": list(inspection.raw_only_trial_ids),
        "missing_trial_ids": list(inspection.missing_trial_ids),
    }
    assert output.err == ""


def test_inspection_command_reports_a_missing_snapshot(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "config.json" in output.err
