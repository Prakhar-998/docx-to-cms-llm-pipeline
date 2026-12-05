"""Split long HTML at block boundaries so each LLM call stays well inside its output limit.

One call per whole document fails on long files: the JSON answer gets cut off mid-string
(finish reason MAX_TOKENS). Splitting before a heading or paragraph keeps every chunk valid HTML."""
from __future__ import annotations

import re
from typing import List

_BLOCK_START = re.compile(r"(?=<(?:h[1-6]|p|table|ul|ol|pre|blockquote)\b)", re.I)
_HEADING = re.compile(r"^<h[1-6]\b", re.I)


def split_html(html: str, max_chars: int = 24_000) -> List[str]:
    """Chunks of at most ~max_chars, cut only before a block element, preferring headings."""
    if len(html) <= max_chars:
        return [html] if html.strip() else []
    blocks = [b for b in _BLOCK_START.split(html) if b]
    chunks: List[str] = []
    cur = ""
    for b in blocks:
        soft_limit = max_chars * 0.6  # past this, start a new chunk at the next heading
        if cur and (len(cur) + len(b) > max_chars or (len(cur) > soft_limit and _HEADING.match(b))):
            chunks.append(cur)
            cur = ""
        cur += b  # a single block bigger than max_chars becomes its own chunk
    if cur.strip():
        chunks.append(cur)
    return chunks
