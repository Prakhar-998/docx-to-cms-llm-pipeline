"""docx2cms input.docx [-o out.json]: convert a Q&A Word document into CMS import JSON."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .llm import LLMError, gemini
from .pipeline import convert_docx
from .schema import SchemaError, to_json_ready


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="docx2cms", description=__doc__)
    ap.add_argument("docx", type=Path)
    ap.add_argument("-o", "--out", type=Path, help="output JSON (default: <input>_parsed.json)")
    ap.add_argument("--model", help="Gemini model (default: GEMINI_MODEL or gemini-2.5-flash)")
    ap.add_argument("--chunk-chars", type=int, default=24_000, help="max HTML characters per LLM call")
    ap.add_argument("--code-blocks", choices=["keep", "pre"], default="keep",
                    help="keep [CODE] markers for the CMS, or turn them into <pre><code>")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    if not a.docx.exists():
        ap.error(f"{a.docx} not found")
    out = a.out or a.docx.with_name(a.docx.stem + "_parsed.json")
    try:
        result = convert_docx(a.docx, gemini(a.model), a.chunk_chars, a.code_blocks)
    except (LLMError, SchemaError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out.write_text(json.dumps(to_json_ready(result.sections), indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(result.sections)} sections, {result.articles} articles from {result.chunks} chunk(s) -> {out}")
    for w in result.warnings[:5]:
        print(f"  docx warning: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
