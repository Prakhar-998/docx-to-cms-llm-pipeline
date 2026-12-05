import json
from pathlib import Path

import pytest

from docx2cms.schema import SchemaError, clean_title, merge, normalise, renumber, sanitize_html, slugify, to_json_ready


@pytest.mark.parametrize("raw, want", [
    ("1. What is AI?", "What is AI?"),
    ("<b>12) What is RAG?</b>", "What is RAG?"),
    ("Q3: Explain joins", "Explain joins"),
    ("Question 4 - What is &amp; used for?", "What is & used for?"),
    ("2026 hiring trends", "2026 hiring trends"),
    ("Q1", "Q1"),  # a year that starts a title is not numbering
])
def test_clean_title(raw, want):
    assert clean_title(raw) == want


def test_slugify_is_ascii_and_bounded():
    assert slugify("Café: Résumé tips — 2026!") == "cafe-resume-tips-2026"
    assert slugify("???") == "untitled"
    assert len(slugify("word " * 50)) <= 80


def test_sanitizer_keeps_formatting_and_drops_active_content():
    dirty = ('<p class="x" onclick="evil()">Hi <b>there</b></p><script>alert(1)</script>'
             '<a href="javascript:alert(1)">bad</a><a href="https://ok.example">ok</a>'
             '<table><tr><td colspan="2" style="color:red">c</td></tr></table>')
    assert sanitize_html(dirty) == ('<p>Hi <b>there</b></p><a>bad</a><a href="https://ok.example">ok</a>'
                                    '<table><tr><td colspan="2">c</td></tr></table>')


def test_code_markers_kept_or_converted():
    frag = "<p>Run:</p>[CODE]print('<hi>')[/CODE]"
    assert "[CODE]" in sanitize_html(frag)
    assert sanitize_html(frag, "pre") == "<p>Run:</p><pre><code>print(&#x27;&lt;hi&gt;&#x27;)</code></pre>"


def test_normalise_cleans_and_dedupes_slugs_across_sections():
    raw = {"sections": [
        {"section": "1. Basics", "articles": [{"title": "1. What is X?", "content": "<p>a</p>"},
                                             {"title": "2. What is X?", "content": "<p>b</p>"}]},
        {"section": "Basics", "articles": [{"title": "What is X?", "content": "<p>c</p>"}]},
    ]}
    secs = normalise(raw)
    assert [s.hash_path for s in secs] == ["basics", "basics-2"]
    assert [a.hash_path for s in secs for a in s.articles] == ["what-is-x", "what-is-x-2", "what-is-x-3"]


@pytest.mark.parametrize("bad", [{"x": 1}, [{"section": "A"}], [{"section": "A", "articles": [{"content": "c"}]}],
                                 [{"section": "A", "articles": [{"title": "<b></b>", "content": "c"}]}]])
def test_normalise_rejects_wrong_shapes(bad):
    with pytest.raises(SchemaError):
        normalise(bad)


def test_merge_joins_a_section_split_across_chunks_and_renumbers():
    a = normalise([{"section": "SQL", "articles": [{"title": "Q1", "content": ""}]}])
    b = normalise([{"section": "sql", "articles": [{"title": "Q1", "content": ""}]},
                   {"section": "Python", "articles": [{"title": "Q2", "content": ""}]}])
    merged = renumber(merge([a, b]))
    assert [(s.section, len(s.articles)) for s in merged] == [("SQL", 2), ("Python", 1)]
    assert [x.hash_path for x in merged[0].articles] == ["q1", "q1-2"]


def test_example_output_is_a_fixed_point_of_normalise():
    data = json.loads((Path(__file__).parents[1] / "examples" / "sample_output.json").read_text())
    assert to_json_ready(normalise(data)) == data
