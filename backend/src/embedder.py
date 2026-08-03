"""Vercel AI Gateway embedding client for the Ämne classify job."""

from __future__ import annotations

from typing import Sequence

import requests

DEFAULT_EMBEDDING_MODEL = "openai/text-embedding-3-small"
DEFAULT_GATEWAY_BASE_URL = "https://ai-gateway.vercel.sh/v1"


class GatewayEmbedder:
    """
    Fixed-model embedder via Vercel AI Gateway (OpenAI-compatible).
    Catalog is not re-embedded on a calendar (ADR 0003).
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_EMBEDDING_MODEL,
        base_url: str = DEFAULT_GATEWAY_BASE_URL,
        timeout: int = 60,
    ):
        if not api_key:
            raise ValueError("AI_GATEWAY_API_KEY is required for embedding")
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def embed(self, text: str) -> Sequence[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = requests.post(
            f"{self._base_url}/embeddings",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={"model": self._model, "input": list(texts)},
            timeout=self._timeout,
        )
        if resp.status_code >= 300:
            raise RuntimeError(
                f"AI Gateway embeddings failed ({resp.status_code}): {resp.text}"
            )
        data = resp.json()
        try:
            items = list(data["data"])
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"Unexpected AI Gateway embeddings response: {data}") from exc
        if len(items) != len(texts):
            raise RuntimeError(
                f"AI Gateway embeddings count mismatch: "
                f"expected {len(texts)}, got {len(items)}"
            )
        by_index: dict[int, list[float]] = {}
        try:
            for i, item in enumerate(items):
                idx = int(item["index"]) if "index" in item else i
                if idx in by_index:
                    raise RuntimeError(
                        f"Duplicate embedding index {idx} in Gateway response"
                    )
                by_index[idx] = list(item["embedding"])
        except RuntimeError:
            raise
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Unexpected AI Gateway embeddings response: {data}") from exc
        expected = set(range(len(texts)))
        if set(by_index) != expected:
            raise RuntimeError(
                f"AI Gateway embeddings indexes incomplete: "
                f"got {sorted(by_index)}, expected {sorted(expected)}"
            )
        return [by_index[i] for i in range(len(texts))]


# Back-compat alias for older imports / local scripts.
OpenAIEmbedder = GatewayEmbedder
