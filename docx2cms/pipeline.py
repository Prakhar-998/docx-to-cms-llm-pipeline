"""docx -> HTML -> chunks -> LLM -> validated, cleaned sections."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .chunking import split_html
from .extract import docx_to_html
from .llm import Complete, structure
from .schema import Section, merge, normalise, renumber

log = logging.getLogger(__name__)


@dataclass
class Result:
    sections: List[Section]
    chunks: int
    warnings: List[str] = field(default_factory=list)

    @property
    def articles(self) -> int:
        return sum(len(s.articles) for s in self.sections)


def convert_html(html: str, complete: Complete, chunk_chars: int = 24_000, code_blocks: str = "keep") -> Result:
    chunks = split_html(html, chunk_chars)
    parts = []
    for i, chunk in enumerate(chunks, 1):
        log.info("chunk %d/%d (%d chars)", i, len(chunks), len(chunk))
        parts.append(normalise(structure(chunk, complete), code_blocks))
    return Result(renumber(merge(parts)), len(chunks))


def convert_docx(path: str | Path, complete: Complete, chunk_chars: int = 24_000, code_blocks: str = "keep") -> Result:
    html, warnings = docx_to_html(path)
    result = convert_html(html, complete, chunk_chars, code_blocks)
    result.warnings = warnings
    return result
