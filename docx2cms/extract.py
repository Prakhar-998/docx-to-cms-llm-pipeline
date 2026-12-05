"""Word document -> HTML that keeps tables, lists and emphasis (mammoth)."""
from __future__ import annotations

from pathlib import Path
from typing import List, Tuple


def docx_to_html(path: str | Path) -> Tuple[str, List[str]]:
    """The document body as HTML, plus mammoth's conversion warnings."""
    import mammoth

    with open(path, "rb") as f:
        result = mammoth.convert_to_html(f)
    return result.value, [m.message for m in result.messages]
