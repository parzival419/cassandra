"""Ollama inference adapter for research prompts."""

from __future__ import annotations

import base64
import json
from urllib.request import Request, urlopen


class OllamaInference:
    """Return the generated text from a non-streaming Ollama request."""

    def __init__(
        self, base_url: str, model: str, timeout: float = 120.0,
        *, image: bytes | None = None,
    ) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.model = model.strip()
        self.timeout = timeout
        self._encoded_image = (
            base64.b64encode(image).decode("ascii") if image is not None else None
        )
        if not self.base_url or not self.model:
            raise ValueError("An Ollama base URL and model tag are required.")

    def __call__(self, prompt: str) -> str:
        payload: dict[str, str | bool | list[str]] = {
            "model": self.model, "prompt": prompt, "stream": False,
        }
        if self._encoded_image is not None:
            payload["images"] = [self._encoded_image]
        request = Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            payload = json.loads(response.read())
        if not isinstance(payload, dict) or not isinstance(payload.get("response"), str):
            raise ValueError("Ollama response did not contain generated text.")
        return payload["response"]
