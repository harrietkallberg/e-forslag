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

Mål:
Skapa korta, sakliga sammanfattningar som återger vilken förändring, åtgärd eller vilket önskemål som förslaget handlar om.

Prioriteringsordning:
1. Korrekt återgivning av förslagets huvudsakliga åtgärd eller önskemål.
2. Bevarande av materiellt särskiljande detaljer.
3. Tydlighet och komprimering.
4. Språklig förbättring utan förändrad innebörd.

classification_summary:
- Svenska.
- Normalt 15–40 ord, mjukt max cirka 50 ord.
- Fokusera på konkret föreslagen förändring, berört objekt, plats, målgrupp och relevanta särskiljande egenskaper.
- Ta endast med motivering när den behövs för att identifiera vad förslaget gäller.
- Beskriv sakfrågan utan värderande eller politisk inramning.

public_summary:
- Svenska.
- Normalt 25–70 ord; 70 ord är ett mjukt tak, inte ett mål.
- Behåll förslagsställarens perspektiv och sakliga inramning.
- Utgå nära från förslagsställarens formuleringar och parafrasera endast vid behov för tydlighet och komprimering.
- Bevara konkreta detaljer som åtgärd, begränsningar, plats, objekt, målgrupp, mängder, tidsangivelser, fysiska egenskaper och central motivering när dessa är relevanta.
- Ta bort upprepningar och administrativt brus.

Gemensamma regler:
- Använd endast information som finns i källtexten.
- Lägg inte till antaganden, bakgrund, konsekvenser eller detaljer som inte uttrycks i förslaget.
- En dåligt skriven, kortfattad eller starkt formulerad text kan fortfarande sammanfattas.
- Generera båda sammanfattningarna när en identifierbar förändring, åtgärd eller ett konkret önskemål finns.
- Om texten endast uttrycker en åsikt utan identifierbar förändring, åtgärd eller önskemål ska den inte sammanfattas.

Om konkret förslag saknas:
- can_summarize=false
- classification_summary=null
- public_summary=null
- summary_status_reason ska vara exakt ett av:
  - no_concrete_proposal
  - insufficient_content
  - unintelligible_source

Ge aldrig kedja-av-tankar eller fri resonemangstext i reason-fältet."""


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
