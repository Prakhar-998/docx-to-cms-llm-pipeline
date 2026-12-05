"""The output contract, and the deterministic clean-up applied to whatever the model returns.

The model groups and splits Q&A; code does everything that must be exact: titles, slugs, HTML."""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Any, Dict, Iterable, List, Set

ALLOWED_TAGS = {"p", "b", "strong", "i", "em", "u", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th",
                "td", "br", "pre", "code", "blockquote", "a", "h3", "h4", "sup", "sub"}
ALLOWED_ATTRS = {"a": {"href"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
_VOID = {"br"}
# "1. ", "12) ", "(3) ", "Q3: ", "Question 4 - " (a bare "2026 hiring trends" is left alone)
_NUMBERING = re.compile(r"^\s*(?:q(?:uestion)?\s*\d{1,3}[a-z]?\s*[\).:\-–]?\s*|\(?\d{1,3}[a-z]?[\).:\-–]\s*)", re.I)


class SchemaError(ValueError):
    pass


@dataclass
class Article:
    title: str
    hash_path: str
    content: str


@dataclass
class Section:
    section: str
    hash_path: str
    articles: List[Article] = field(default_factory=list)


def clean_title(raw: str) -> str:
    """'<b>12. What is RAG?</b>' -> 'What is RAG?'"""
    text = html.unescape(re.sub(r"<[^>]+>", "", raw or ""))
    text = " ".join(text.split())
    return _NUMBERING.sub("", text).strip() or text  # "Q1" alone is a title, not numbering


def slugify(text: str, max_len: int = 80) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "untitled"


def unique(slug: str, taken: Set[str]) -> str:
    out, n = slug, 2
    while out in taken:
        out = f"{slug}-{n}"
        n += 1
    taken.add(out)
    return out


class _Sanitizer(HTMLParser):
    """Keep an allowlist of tags and attributes; drop scripts, styles, classes and event handlers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: List[str] = []
        self._skip = 0  # inside <script>/<style>

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif not self._skip and tag in ALLOWED_TAGS:
            keep = []
            for k, v in attrs:
                if k in ALLOWED_ATTRS.get(tag, ()) and v is not None:
                    if k == "href" and not re.match(r"^(https?:|mailto:|/|#)", v.strip(), re.I):
                        continue  # no javascript: links
                    keep.append(f' {k}="{html.escape(v, quote=True)}"')
            self.out.append(f"<{tag}{''.join(keep)}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif not self._skip and tag in ALLOWED_TAGS and tag not in _VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)

    def handle_entityref(self, name):
        if not self._skip:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self._skip:
            self.out.append(f"&#{name};")


def sanitize_html(fragment: str, code_blocks: str = "keep") -> str:
    """Allowlisted HTML. [CODE]...[/CODE] markers become <pre><code> when code_blocks="pre"."""
    if code_blocks == "pre":
        fragment = re.sub(r"\[CODE\](.*?)\[/CODE\]",
                          lambda m: "<pre><code>" + html.escape(html.unescape(m.group(1))) + "</code></pre>",
                          fragment, flags=re.S)
    p = _Sanitizer()
    p.feed(fragment)
    p.close()
    return "".join(p.out).strip()


def normalise(raw: Any, code_blocks: str = "keep") -> List[Section]:
    """Validate the model's JSON and apply the exact rules. Raises SchemaError on a wrong shape."""
    if isinstance(raw, dict) and "sections" in raw:
        raw = raw["sections"]
    if not isinstance(raw, list):
        raise SchemaError("expected a list of sections")
    section_slugs: Set[str] = set()
    article_slugs: Set[str] = set()  # unique across the document: they become URL fragments
    out: List[Section] = []
    for i, s in enumerate(raw):
        if not isinstance(s, dict) or not isinstance(s.get("articles"), list):
            raise SchemaError(f"section {i}: needs 'section' and an 'articles' list")
        name = clean_title(str(s.get("section", ""))) or f"Section {i + 1}"
        sec = Section(name, unique(slugify(name), section_slugs))
        for j, a in enumerate(s["articles"]):
            if not isinstance(a, dict) or not a.get("title"):
                raise SchemaError(f"section {i} article {j}: needs a 'title'")
            title = clean_title(str(a["title"]))
            content = sanitize_html(str(a.get("content", "")), code_blocks)
            if not title:
                raise SchemaError(f"section {i} article {j}: empty title after cleaning")
            sec.articles.append(Article(title, unique(slugify(title), article_slugs), content))
        if sec.articles:
            out.append(sec)
    return out


def merge(parts: Iterable[List[Section]]) -> List[Section]:
    """Join chunk results: a section split across two chunks becomes one section again."""
    merged: List[Section] = []
    for part in parts:
        for s in part:
            if merged and merged[-1].section.lower() == s.section.lower():
                merged[-1].articles.extend(s.articles)
            else:
                merged.append(s)
    return merged


def to_json_ready(sections: List[Section]) -> List[Dict[str, Any]]:
    return [asdict(s) for s in sections]


def renumber(sections: List[Section]) -> List[Section]:
    """Recompute slugs after a merge so they stay unique across the whole document."""
    sec_taken: Set[str] = set()
    art_taken: Set[str] = set()
    for s in sections:
        s.hash_path = unique(slugify(s.section), sec_taken)
        for a in s.articles:
            a.hash_path = unique(slugify(a.title), art_taken)
    return sections
