"""Anthropic summarizer adapter: model, auth, and structured output."""

import os
import unittest
from unittest.mock import MagicMock, patch

from etl.infra.summarizer import (
    ALLOWED_SUMMARY_STATUS_REASONS,
    DEFAULT_SUMMARY_MODEL,
    AnthropicSummarizer,
)
from etl.transform.amne import SummaryResult


def _tool_response(payload):
    block = MagicMock()
    block.type = "tool_use"
    block.input = payload
    resp = MagicMock()
    resp.content = [block]
    return resp


class AnthropicSummarizerConfigTests(unittest.TestCase):
    def test_requires_anthropic_api_key(self):
        with self.assertRaisesRegex(ValueError, "ANTHROPIC_API_KEY"):
            AnthropicSummarizer("")

    def test_defaults_to_claude_haiku_4_5(self):
        with patch("etl.infra.summarizer.anthropic.Anthropic"):
            summarizer = AnthropicSummarizer("sk-test")
        self.assertEqual(summarizer.model, DEFAULT_SUMMARY_MODEL)
        self.assertIn("haiku-4-5", DEFAULT_SUMMARY_MODEL)

    def test_model_override_does_not_change_summary_version(self):
        with patch.dict(os.environ, {"ANTHROPIC_SUMMARY_MODEL": "claude-sonnet-4-5"}):
            with patch("etl.infra.summarizer.anthropic.Anthropic"):
                summarizer = AnthropicSummarizer("sk-test")
        self.assertEqual(summarizer.model, "claude-sonnet-4-5")
        from etl.transform.amne import CURRENT_SUMMARY_VERSION

        self.assertEqual(CURRENT_SUMMARY_VERSION, 1)

    def test_does_not_use_vercel_ai_gateway(self):
        with patch("etl.infra.summarizer.anthropic.Anthropic") as client_cls:
            AnthropicSummarizer("sk-test")
        kwargs = client_cls.call_args.kwargs
        self.assertNotIn("ai-gateway.vercel.sh", str(kwargs))
        self.assertEqual(client_cls.call_args.kwargs.get("api_key"), "sk-test")


class AnthropicSummarizerOutputTests(unittest.TestCase):
    def test_maps_structured_pair_when_can_summarize(self):
        client = MagicMock()
        client.messages.create.return_value = _tool_response(
            {
                "can_summarize": True,
                "classification_summary": "Bygg en cykelväg i Umeå.",
                "public_summary": "Bygg en cykelväg längs älven.",
                "summary_status_reason": None,
            }
        )
        with patch("etl.infra.summarizer.anthropic.Anthropic", return_value=client):
            summarizer = AnthropicSummarizer("sk-test")
        result = summarizer.summarize(title="Fler cyklar", description="Bygg cykelväg.")
        self.assertEqual(
            result,
            SummaryResult(
                can_summarize=True,
                classification_summary="Bygg en cykelväg i Umeå.",
                public_summary="Bygg en cykelväg längs älven.",
                summary_status_reason=None,
            ),
        )
        kwargs = client.messages.create.call_args.kwargs
        self.assertEqual(kwargs["model"], DEFAULT_SUMMARY_MODEL)
        self.assertNotIn("ai-gateway.vercel.sh", str(kwargs))

    def test_maps_unsummarizable_reason_codes(self):
        client = MagicMock()
        client.messages.create.return_value = _tool_response(
            {
                "can_summarize": False,
                "classification_summary": None,
                "public_summary": None,
                "summary_status_reason": "no_concrete_proposal",
            }
        )
        with patch("etl.infra.summarizer.anthropic.Anthropic", return_value=client):
            summarizer = AnthropicSummarizer("sk-test")
        result = summarizer.summarize(title="Hmm", description="Ingen åtgärd.")
        self.assertFalse(result.can_summarize)
        self.assertIsNone(result.classification_summary)
        self.assertIn(result.summary_status_reason, ALLOWED_SUMMARY_STATUS_REASONS)

    def test_invalid_structured_output_is_infrastructure_failure(self):
        client = MagicMock()
        client.messages.create.return_value = _tool_response(
            {
                "can_summarize": True,
                "classification_summary": None,
                "public_summary": None,
                "summary_status_reason": None,
            }
        )
        with patch("etl.infra.summarizer.anthropic.Anthropic", return_value=client):
            summarizer = AnthropicSummarizer("sk-test")
        with self.assertRaises(RuntimeError):
            summarizer.summarize(title="Titel", description="Beskrivning")


if __name__ == "__main__":
    unittest.main()
