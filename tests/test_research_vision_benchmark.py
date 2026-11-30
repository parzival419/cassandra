"""Verify manifest validation and scoring of saved vision trials."""

import hashlib
import json
from unittest.mock import Mock

import pytest

from cassandra.research.store import TrialStore
from cassandra.research.vision_cases import load_vision_cases, run_vision_cases
from cassandra.research.vision_scoring import score_vision_run


@pytest.fixture
def manifest(tmp_path):
    (tmp_path / "red.png").write_bytes(b"red image")
    (tmp_path / "blue.png").write_bytes(b"blue image")
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([
        {"id": "red", "condition": "control", "image": "red.png",
         "prompt": "Identify the color.", "expected": {"color": "red"}},
        {"id": "blue", "condition": "contextual", "image": "blue.png",
         "prompt": "Identify the color.", "expected": {"color": "blue"}},
    ]), encoding="utf-8")
    return path


def test_benchmark_scores_valid_wrong_answer_separately(manifest, tmp_path):
    cases = load_vision_cases(manifest)
    infer = Mock(side_effect=['{"color":"red"}', '{"color":"green"}', "{broken",
                              TimeoutError("offline")])
    run = run_vision_cases(TrialStore(tmp_path / "runs"), {"model": "test"},
                           cases, 2, infer, json.loads)

    assert [call.args[0] for call in infer.call_args_list] == [
        b"red image", b"red image", b"blue image", b"blue image",
    ]
    config = json.loads((run / "config.json").read_bytes())
    assert config["vision_cases"]["red"]["sha256"] == hashlib.sha256(b"red image").hexdigest()
    before = {path: path.read_bytes() for path in run.rglob("*") if path.is_file()}

    scores = score_vision_run(run)

    assert scores["control"].correct == 1
    assert scores["control"].incorrect_trial_ids == (2,)
    assert scores["control"].accuracy == 0.5
    assert scores["contextual"].failure_trial_ids == {
        "syntax_error": (3,), "transport_error": (4,),
    }
    assert scores["contextual"].accuracy is None
    assert {path: path.read_bytes() for path in run.rglob("*") if path.is_file()} == before


def test_score_interrupted_run_separates_raw_only_and_missing(manifest, tmp_path):
    store = TrialStore(tmp_path / "runs")
    cases = load_vision_cases(manifest)
    infer = Mock(return_value='{"color":"red"}')

    def fail_save(*args):
        raise OSError("disk unavailable")

    store.save_trial_result = fail_save
    with pytest.raises(OSError, match="disk unavailable"):
        run_vision_cases(store, {}, cases, 1, infer, json.loads)

    (run,) = store.root.iterdir()
    scores = score_vision_run(run)
    assert scores["control"].raw_only_trial_ids == (1,)
    assert scores["contextual"].missing_trial_ids == (2,)
    assert scores["control"].accuracy is None


@pytest.mark.parametrize("change", ["duplicate", "missing_image", "invalid_expected"])
def test_load_vision_cases_rejects_invalid_manifest(manifest, change):
    cases = json.loads(manifest.read_bytes())
    if change == "duplicate":
        cases[1]["id"] = cases[0]["id"]
    elif change == "missing_image":
        cases[1]["image"] = "missing.png"
    else:
        cases[1]["expected"] = []
    manifest.write_text(json.dumps(cases), encoding="utf-8")

    with pytest.raises(ValueError):
        load_vision_cases(manifest)
