"""OpenAI embedding client for the Ämne classify job."""

from __future__ import annotations

from typing import Sequence

import requests

DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"


class OpenAIEmbedder:
    """Fixed-model embedder; catalog is not re-embedded on a calendar (ADR 0003)."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_EMBEDDING_MODEL,
        timeout: int = 60,
    ):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required for embedding")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def embed(self, text: str) -> Sequence[float]:
        resp = requests.post(
            "https://api.openai.com/v1/embeddings",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={"model": self._model, "input": text},
            timeout=self._timeout,
        )
        if resp.status_code >= 300:
            raise RuntimeError(f"OpenAI embeddings failed ({resp.status_code}): {resp.text}")
        data = resp.json()
        try:
            return list(data["data"][0]["embedding"])
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Unexpected OpenAI embeddings response: {data}") from exc
