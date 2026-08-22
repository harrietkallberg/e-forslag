"""Anthropic-direct summarizer for non-Göteborg Förslag (not Vercel AI Gateway)."""

from __future__ import annotations

import os
from typing import Optional

import anthropic

from etl.transform.amne import SummaryResult

DEFAULT_SUMMARY_MODEL = "claude-haiku-4-5"
ALLOWED_SUMMARY_STATUS_REASONS = frozenset(
    {
        "no_concrete_proposal",
        "insufficient_content",
        "unintelligible_source",
    }
)

_SUMMARY_TOOL_NAME = "proposal_summaries"

_TOOLS = [
    {
        "name": _SUMMARY_TOOL_NAME,
        "description": "Return the atomic summary pair, or a controlled rejection.",
        "input_schema": {
            "type": "object",
            "properties": {
                "can_summarize": {"type": "boolean"},
                "classification_summary": {"type": ["string", "null"]},
                "public_summary": {"type": ["string", "null"]},
                "summary_status_reason": {"type": ["string", "null"]},
            },
            "required": [
                "can_summarize",
                "classification_summary",
                "public_summary",
                "summary_status_reason",
            ],
        },
    }
]

_SYSTEM_PROMPT = """Du sammanfattar svenska medborgarförslag. Svara endast via verktyget proposal_summaries.

classification_summary:
- Svenska.
- Vanligen 15–40 ord, mjukt max ~50.
- Fokusera på konkret begärd åtgärd/förändring, subjekt/objekt, relevant plats, målgrupp och väsentlig motivering bara när den identifierar ämnet.
- Bevara materiellt särskiljande detaljer. Hitta inte på. Fyll inte ut enkla förslag.
- Ingen värderande/politisk inramning om den inte behövs för att identifiera ämnet.

public_summary:
- Svenska.
- Vanligen 25–70 ord; 70 är mjukt max, inte ett mål.
- Bevara förslagsställarens perspektiv och sakliga inramning. Inför inte distanserande språk som "förslagsställaren menar".
- Bevara konkret särskiljande detalj: åtgärd, begränsningar, plats/objekt, målgrupp, mängder/tid/fysiska egenskaper och central motivering när den finns.
- Mest extraktivt: föredra författarens formuleringar; parafrasera lätt för kompression.
- Hitta inte på detaljer. Imponera inte en redaktionell neutraltone. Ta bort upprepning och administrativt brus.

Gemensam regel:
- Generera båda när en konkret begärd förändring kan identifieras med rimlig säkerhet.
- Dålig stil, gles prosa eller stark inramning är inte skäl att avvisa.
- Om konkret åtgärd saknas: can_summarize=false, båda sammanfattningarna null, och summary_status_reason ett av: no_concrete_proposal, insufficient_content, unintelligible_source.
- Ingen kedja-av-tankar. Ingen fri resonemangstext i reason-fältet.
"""


class AnthropicSummarizer:
    def __init__(
        self,
        api_key: str,
        *,
        model: Optional[str] = None,
    ):
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for summarization")
        self._api_key = api_key
        self._model = (
            model
            or os.environ.get("ANTHROPIC_SUMMARY_MODEL")
            or DEFAULT_SUMMARY_MODEL
        )
        self._client = anthropic.Anthropic(api_key=api_key)

    @property
    def model(self) -> str:
        return self._model

    def summarize(self, *, title: str, description: str) -> SummaryResult:
        user = f"Titel: {title}\n\nBeskrivning:\n{description}"
        resp = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=_SYSTEM_PROMPT,
            tools=_TOOLS,
            tool_choice={"type": "tool", "name": _SUMMARY_TOOL_NAME},
            messages=[{"role": "user", "content": user}],
        )
        payload = _tool_payload(resp)
        return _parse_summary_result(payload)


def _tool_payload(resp: object) -> dict:
    content = getattr(resp, "content", None) or []
    for block in content:
        if getattr(block, "type", None) == "tool_use":
            data = getattr(block, "input", None)
            if isinstance(data, dict):
                return data
    raise RuntimeError(f"Unexpected Anthropic summary response: {resp!r}")


def _parse_summary_result(payload: dict) -> SummaryResult:
    can = payload.get("can_summarize")
    if not isinstance(can, bool):
        raise RuntimeError("Invalid structured summary output: can_summarize")
    classification = payload.get("classification_summary")
    public = payload.get("public_summary")
    reason = payload.get("summary_status_reason")
    if can:
        if not str(classification or "").strip() or not str(public or "").strip():
            raise RuntimeError("Invalid structured summary output: missing summaries")
        if reason not in (None, ""):
            raise RuntimeError("Invalid structured summary output: unexpected reason")
        return SummaryResult(
            can_summarize=True,
            classification_summary=str(classification).strip(),
            public_summary=str(public).strip(),
            summary_status_reason=None,
        )
    if classification is not None or public is not None:
        raise RuntimeError("Invalid structured summary output: summaries present")
    if reason not in ALLOWED_SUMMARY_STATUS_REASONS:
        raise RuntimeError("Invalid structured summary output: reason code")
    return SummaryResult(
        can_summarize=False,
        classification_summary=None,
        public_summary=None,
        summary_status_reason=str(reason),
    )
