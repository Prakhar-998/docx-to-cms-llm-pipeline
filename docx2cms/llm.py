"""The LLM step: HTML chunk -> sections/articles JSON. Gemini by default; any callable works in tests."""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

PROMPT = """You convert HTML extracted from an educational question-and-answer document into JSON.

Rules:
1. Group the questions into logical sections. Use the document's own headings as section names when present.
2. Each question is one article. "title" is the question as written (numbering is removed later).
3. "content" is the complete answer as HTML. Keep the formatting: <p>, <b>, <i>, <ul>, <ol>, <li>, <table>.
   Do not summarise, shorten, reorder or add anything.
4. Wrap every code snippet, terminal command or syntax example in [CODE] and [/CODE], not <pre> or <code>.
5. Answer with JSON only: {"sections": [{"section": "...", "articles": [{"title": "...", "content": "..."}]}]}

HTML:
"""

# JSON schema for the response (Gemini structured output), so the shape is enforced by the API
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"sections": {"type": "array", "items": {
        "type": "object",
        "properties": {"section": {"type": "string"}, "articles": {"type": "array", "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "content": {"type": "string"}},
            "required": ["title", "content"]}}},
        "required": ["section", "articles"]}}},
    "required": ["sections"],
}

Complete = Callable[[str], str]  # prompt -> raw JSON text


class LLMError(RuntimeError):
    pass


def gemini(model: Optional[str] = None, api_key: Optional[str] = None) -> Complete:
    """A Gemini completion function with JSON output enforced by RESPONSE_SCHEMA."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key or os.environ.get("GEMINI_API_KEY"))
    name = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    config = types.GenerateContentConfig(response_mime_type="application/json", response_schema=RESPONSE_SCHEMA,
                                         temperature=0.1)

    def complete(prompt: str) -> str:
        resp = client.models.generate_content(model=name, contents=prompt, config=config)
        reason = resp.candidates[0].finish_reason.name if resp.candidates else "NO_CANDIDATES"
        if reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
            raise LLMError(f"model stopped early: {reason} (try a smaller --chunk-chars)")
        return resp.text

    return complete


def structure(html_chunk: str, complete: Complete, retries: int = 2, backoff: float = 2.0) -> Any:
    """Parsed JSON for one chunk. Retries on invalid JSON and transient errors."""
    last: Exception = LLMError("no attempt made")
    for attempt in range(retries + 1):
        try:
            text = complete(PROMPT + html_chunk)
            return json.loads(text)
        except json.JSONDecodeError as e:
            last = LLMError(f"invalid JSON from the model: {e}")
        except LLMError as e:
            last = e
            if "stopped early" in str(e):
                break  # the same input will be cut off again: don't retry
        except Exception as e:  # network / 429 / 5xx
            last = e
        if attempt < retries:
            wait = backoff * 2 ** attempt
            log.warning("attempt %d failed (%s); retrying in %.0fs", attempt + 1, last, wait)
            time.sleep(wait)
    raise LLMError(str(last))
