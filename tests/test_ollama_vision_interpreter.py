
"""Tests for Ollama-backed Cassandra vision interpretation."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from cassandra.observation.vision import (
    OllamaVisionInterpreter,
    VisualObservation,
)


def make_ollama_response() -> dict:
    """Return a representative Ollama chat response."""

    return {
        "model": "qwen3-vl:8b-instruct",
        "message": {
            "role": "assistant",
            "content": json.dumps(
                {
                    "screen_state": "main_menu",
                    "visible_text": [
                        "Start",
                        "Load",
                        "Save",
                    ],
                    "counters": [
                        {"value": 176, "identity": None},
                        {"value": 34, "identity": None},
                    ],
                    "visible_elements": [
                        "menu",
                        "farm preview",
                    ],
                    "uncertainties": [
                        "Resource identities are unknown.",
                    ],
                }
            ),
        },
        "done": True,
    }


@patch("cassandra.observation.vision.ollama.urlopen")
def test_interpret_returns_visual_observation(
    mock_urlopen,
    tmp_path: Path,
) -> None:
    """Return a structured visual observation."""

    image_path = tmp_path / "farmer.png"
    image_path.write_bytes(b"fake image")

    response = MagicMock()
    response.read.return_value = json.dumps(
        make_ollama_response()
    ).encode("utf-8")

    mock_urlopen.return_value.__enter__.return_value = response

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    result = interpreter.interpret(image_path)

    assert isinstance(result, VisualObservation)
    assert result.screen_state == "main_menu"
    assert result.visible_text == [
        "Start",
        "Load",
        "Save",
    ]


@patch("cassandra.observation.vision.ollama.urlopen")
def test_interpret_builds_counters(
    mock_urlopen,
    tmp_path: Path,
) -> None:
    """Build structured counters from model output."""

    image_path = tmp_path / "farmer.png"
    image_path.write_bytes(b"fake image")

    response = MagicMock()
    response.read.return_value = json.dumps(
        make_ollama_response()
    ).encode("utf-8")

    mock_urlopen.return_value.__enter__.return_value = response

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    result = interpreter.interpret(image_path)

    assert len(result.counters) == 2
    assert result.counters[0].value == 176
    assert result.counters[0].identity is None
    assert result.counters[1].value == 34


@patch("cassandra.observation.vision.ollama.urlopen")
def test_interpret_records_model_metadata(
    mock_urlopen,
    tmp_path: Path,
) -> None:
    """Preserve source image and model metadata."""

    image_path = tmp_path / "farmer.png"
    image_path.write_bytes(b"fake image")

    response = MagicMock()
    response.read.return_value = json.dumps(
        make_ollama_response()
    ).encode("utf-8")

    mock_urlopen.return_value.__enter__.return_value = response

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    result = interpreter.interpret(image_path)

    assert result.metadata["interpreter"] == "ollama"
    assert result.metadata["model"] == "qwen3-vl:8b-instruct"
    assert result.metadata["source_image"] == str(image_path)


def test_interpret_rejects_missing_image(
    tmp_path: Path,
) -> None:
    """Reject an image path that does not exist."""

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    missing_image = tmp_path / "missing.png"

    try:
        interpreter.interpret(missing_image)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError(
            "Expected FileNotFoundError."
        )


@patch("cassandra.observation.vision.ollama.urlopen")
def test_interpret_rejects_invalid_model_json(
    mock_urlopen,
    tmp_path: Path,
) -> None:
    """Reject malformed JSON returned by the model."""

    image_path = tmp_path / "farmer.png"
    image_path.write_bytes(b"fake image")

    response = MagicMock()
    response.read.return_value = json.dumps(
        {
            "model": "qwen3-vl:8b-instruct",
            "message": {
                "role": "assistant",
                "content": "This is not JSON.",
            },
            "done": True,
        }
    ).encode("utf-8")

    mock_urlopen.return_value.__enter__.return_value = response

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    try:
        interpreter.interpret(image_path)
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Expected ValueError for invalid model JSON."
        )


@patch("cassandra.observation.vision.ollama.urlopen")
def test_interpret_uses_chat_endpoint(
    mock_urlopen,
    tmp_path: Path,
) -> None:
    """Verify the Ollama chat request contract."""

    image_path = tmp_path / "farmer.png"
    image_path.write_bytes(b"fake image")

    response = MagicMock()
    response.read.return_value = json.dumps(
        make_ollama_response()
    ).encode("utf-8")

    mock_urlopen.return_value.__enter__.return_value = response

    interpreter = OllamaVisionInterpreter(
        base_url="http://localhost:11434",
        model="qwen3-vl:8b-instruct",
    )

    interpreter.interpret(image_path)

    request = mock_urlopen.call_args.args[0]

    assert request.full_url == (
        "http://localhost:11434/api/chat"
    )

    payload = json.loads(
        request.data.decode("utf-8")
    )

    assert payload["model"] == "qwen3-vl:8b-instruct"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["format"] == "json"

    assert len(payload["messages"]) == 1

    message = payload["messages"][0]

    assert message["role"] == "user"
    assert isinstance(message["content"], str)
    assert len(message["images"]) == 1
