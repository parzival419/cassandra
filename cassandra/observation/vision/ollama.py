
"""Ollama-backed vision interpretation for Cassandra."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from cassandra.observation.vision.models import (
    VisualCounter,
    VisualObservation,
)


class OllamaVisionInterpreter:
    """Interpret images using an Ollama vision model."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.timeout = timeout

        if not self.base_url:
            raise ValueError(
                "OllamaVisionInterpreter requires a base URL."
            )

        if not self.model:
            raise ValueError(
                "OllamaVisionInterpreter requires a model."
            )

    def interpret(
        self,
        image_path: Path,
    ) -> VisualObservation:
        """Interpret an image as structured visual evidence."""

        image_data = base64.b64encode(
            image_path.read_bytes()
        ).decode("ascii")

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": self._build_prompt(),
                    "images": [image_data],
                }
            ],
            "stream": False,
            "think": False,
            "format": "json",
        }

        http_request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with urlopen(
            http_request,
            timeout=self.timeout,
        ) as response:
            response_data: dict[str, Any] = json.loads(
                response.read().decode("utf-8")
            )

        message = response_data.get("message", {})
        content = message.get("content", "")

        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                "Ollama returned an empty vision response."
            )

        visual_data = json.loads(content)

        if not isinstance(visual_data, dict):
            raise ValueError(
                "Ollama vision response must be a JSON object."
            )

        counters = [
            VisualCounter(
                value=counter["value"],
                identity=counter.get("identity"),
            )
            for counter in visual_data.get("counters", [])
        ]

        return VisualObservation(
            screen_state=visual_data.get("screen_state"),
            visible_text=visual_data.get("visible_text", []),
            counters=counters,
            visible_elements=visual_data.get(
                "visible_elements", []
            ),
            uncertainties=visual_data.get(
                "uncertainties", []
            ),
            metadata={
                "source_image": str(image_path),
                "interpreter": "ollama",
                "model": response_data.get(
                    "model",
                    self.model,
                ),
            },
        )

    @staticmethod
    def _build_prompt() -> str:
        """Build the visual observation prompt."""

        return (
            "Act only as a visual observer. "
            "Report only information supported by the image. "
            "Do not recommend actions or strategies. "
            "Return a JSON object with exactly these fields: "
            "screen_state, visible_text, counters, "
            "visible_elements, uncertainties. "
            "screen_state must be a string or null. "
            "visible_text, visible_elements, and uncertainties "
            "must be arrays of strings. "
            "counters must be an array of objects, each containing "
            "a numeric value and a string or null identity. "
            "Do not guess the identity of ambiguous icons."
        )
