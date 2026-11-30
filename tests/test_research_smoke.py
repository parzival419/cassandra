"""Exercise the Ollama smoke run through its HTTP and artifact boundaries."""

import base64
import hashlib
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


def test_image_smoke_sends_image_and_records_input_identity(tmp_path, capsys):
    image = tmp_path / "sample.png"
    image.write_bytes(b"fixture image bytes")
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps({
        "response": '{"color": "red"}',
    }).encode()
    root = tmp_path / "runs"

    with patch("cassandra.research.ollama.urlopen", return_value=response) as send:
        assert main([
            "--base-url", "http://ollama.test:11434", "--model", "vision:test",
            "--image", str(image), "--root", str(root), "--repeats", "1",
        ]) == 0

    (run,) = root.iterdir()
    config = json.loads((run / "config.json").read_bytes())
    prompts = json.loads((run / "prompts.json").read_bytes())
    assert config["image"] == {
        "name": "sample.png", "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    }
    assert send.call_count == 2
    for call, prompt in zip(send.call_args_list, prompts.values(), strict=True):
        payload = json.loads(call.args[0].data)
        assert payload["prompt"] == prompt
        assert [base64.b64decode(encoded) for encoded in payload["images"]] == [
            image.read_bytes(),
        ]
    assert (run / "trials" / "1.raw").read_bytes() == b'{"color": "red"}'
    assert json.loads(capsys.readouterr().out)["outcome_counts"] == {
        "control": {"success": 1}, "contextual": {"success": 1},
    }


def test_image_smoke_rejects_missing_input_before_creating_a_run(tmp_path):
    root = tmp_path / "runs"
    with patch("cassandra.research.ollama.urlopen") as send:
        with pytest.raises(SystemExit) as exc:
            main([
                "--base-url", "http://ollama.test:11434", "--model", "vision:test",
                "--image", str(tmp_path / "missing.png"), "--root", str(root),
            ])
    assert exc.value.code == 2
    send.assert_not_called()
    assert not root.exists()
