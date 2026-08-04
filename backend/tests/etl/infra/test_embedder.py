"""AI Gateway embedder client: auth, request shape, response validation (#38)."""

import unittest
from unittest.mock import MagicMock, patch

from etl.infra.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder


class GatewayEmbedderTests(unittest.TestCase):
    def test_requires_ai_gateway_api_key(self):
        with self.assertRaisesRegex(ValueError, "AI_GATEWAY_API_KEY"):
            GatewayEmbedder("")

    def test_posts_to_vercel_gateway_with_openai_model(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"embedding": [0.1, 0.2, 0.3]}]}

        with patch("etl.infra.embedder.requests.post", return_value=mock_resp) as post:
            embedder = GatewayEmbedder("test-key")
            vector = embedder.embed("Fler cykelbanor")

        self.assertEqual(vector, [0.1, 0.2, 0.3])
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://ai-gateway.vercel.sh/v1/embeddings")
        self.assertEqual(kwargs["json"]["model"], DEFAULT_EMBEDDING_MODEL)
        self.assertEqual(kwargs["json"]["input"], ["Fler cykelbanor"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_embed_many_posts_batch_and_returns_vectors_in_input_order(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # API may return items out of order; index field is the authority.
        mock_resp.json.return_value = {
            "data": [
                {"index": 1, "embedding": [0.0, 1.0]},
                {"index": 0, "embedding": [1.0, 0.0]},
            ]
        }

        with patch("etl.infra.embedder.requests.post", return_value=mock_resp) as post:
            embedder = GatewayEmbedder("test-key")
            vectors = embedder.embed_many(["första", "andra"])

        self.assertEqual(vectors, [[1.0, 0.0], [0.0, 1.0]])
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://ai-gateway.vercel.sh/v1/embeddings")
        self.assertEqual(kwargs["json"]["model"], DEFAULT_EMBEDDING_MODEL)
        self.assertEqual(kwargs["json"]["input"], ["första", "andra"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_embed_many_rejects_incomplete_indexes(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [
                {"index": 0, "embedding": [1.0, 0.0]},
                {"index": 0, "embedding": [0.0, 1.0]},
            ]
        }

        with patch("etl.infra.embedder.requests.post", return_value=mock_resp):
            embedder = GatewayEmbedder("test-key")
            with self.assertRaisesRegex(RuntimeError, "Duplicate embedding index|incomplete"):
                embedder.embed_many(["första", "andra"])

    def test_embed_many_rejects_count_mismatch(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [{"index": 0, "embedding": [1.0, 0.0]}]
        }

        with patch("etl.infra.embedder.requests.post", return_value=mock_resp):
            embedder = GatewayEmbedder("test-key")
            with self.assertRaisesRegex(RuntimeError, "count mismatch"):
                embedder.embed_many(["första", "andra"])


if __name__ == "__main__":
    unittest.main()