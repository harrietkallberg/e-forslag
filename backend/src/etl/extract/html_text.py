"""One reading of rendered text out of a detail page's markup.

Both detail extractors face the same problem: a Kommun's description is
authored as HTML, and the line breaks a visitor sees are structural (`<br>`,
`<p>`, `<div>`) rather than characters in the text. `get_text()` throws them
away and welds the last word of one paragraph onto the first of the next;
`get_text("\n")` inserts a break at every tag boundary and shreds inline
markup mid-sentence. This does neither.

It lives in `extract/` and is shared by `url_fetch` (the standard provider's
`show/{matter_id}` page) and `gbg_fetch` (Göteborg's `ViewFeedBasic.aspx`)
because a description that reads differently depending on which Kommun it came
from is a difference the product would then have to carry forever — into
search, into `content_hash`, into the summarizer's input.
"""

from __future__ import annotations

import re

from bs4 import NavigableString

_BLOCK_TAGS = {"article", "blockquote", "div", "li", "p", "section"}


def text_with_structural_line_breaks(container) -> str:
    """Rendered text from `container`, keeping only the breaks a reader sees."""
    parts: list[str] = []

    def append_line_break():
        if parts and parts[-1] != "\n":
            parts.append("\n")

    def visit(node):
        if isinstance(node, NavigableString):
            text = re.sub(r"\s+", " ", str(node))
            if text.strip():
                parts.append(text)
            return

        if node.name == "br":
            append_line_break()
            return

        is_block = node is not container and node.name in _BLOCK_TAGS
        if is_block:
            append_line_break()

        for child in node.children:
            visit(child)

        if is_block:
            append_line_break()

    visit(container)
    return "\n".join(
        line.strip()
        for line in "".join(parts).split("\n")
        if line.strip()
    )
