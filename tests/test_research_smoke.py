"""Exercise the Ollama smoke run through its HTTP and artifact boundaries."""

import json
from unittest.mock import MagicMock, patch

import pytest

from cassandra.research.smoke import main


def test_smoke_run_snapshots_two_conditions_and_records_model_outputs(tmp_path, capsys):
    response = MagicMock()
    response.__enter__.return_value.read.side_effect = [
        b'{"response": "{\\"value\\": 42}"}',
        b'{"response": "bad json"}',
        b'{"response": "{}"}',
        b'{"response": "{\\"value\\": 42}"}',
    ]
    with patch("cassandra.research.ollama.urlopen", return_value=response) as send:
        assert main([
            "--base-url", "http://ollama.test:11434", "--model", "test:model",
            "--root", str(tmp_path),
        ]) == 0

    report = json.loads(capsys.readouterr().out)
    (run,) = tmp_path.iterdir()
    assert report["run_dir"] == str(run)
    assert report["outcome_counts"] == {
        "control": {"success": 1, "syntax_error": 1},
        "contextual": {"schema_error": 1, "success": 1},
    }
    prompts = json.loads((run / "prompts.json").read_bytes())
    assert json.loads((run / "config.json").read_bytes())["model"] == "test:model"
    assert (run / "trials" / "2.raw").read_bytes() == b"bad json"
    assert send.call_count == 4
    request = send.call_args_list[0].args[0]
    assert request.full_url == "http://ollama.test:11434/api/generate"
    assert json.loads(request.data) == {
        "model": "test:model", "prompt": prompts["control"], "stream": False,
    }


def test_smoke_run_reports_transport_errors(tmp_path, capsys):
    with patch("cassandra.research.ollama.urlopen", side_effect=TimeoutError("offline")):
        assert main([
            "--base-url", "http://ollama.test:11434", "--model", "test:model",
            "--root", str(tmp_path), "--repeats", "1",
        ]) == 0

    assert json.loads(capsys.readouterr().out)["outcome_counts"] == {
        "control": {"transport_error": 1}, "contextual": {"transport_error": 1},
    }


def test_smoke_requires_an_explicit_base_url(tmp_path, capsys):
    with patch("cassandra.research.ollama.urlopen") as send:
        with pytest.raises(SystemExit) as exc:
            main(["--model", "test:model", "--root", str(tmp_path)])

    assert exc.value.code == 2
    assert "--base-url" in capsys.readouterr().err
    send.assert_not_called()
    assert list(tmp_path.iterdir()) == []
