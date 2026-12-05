"""End to end on a real .docx (built with python-docx) and a fake LLM that plays back JSON."""
import json

import pytest

from docx2cms import llm
from docx2cms.cli import main
from docx2cms.pipeline import convert_docx, convert_html

docx = pytest.importorskip("docx")


@pytest.fixture
def sample_docx(tmp_path):
    d = docx.Document()
    d.add_heading("Python Basics", level=2)
    d.add_paragraph("1. What is a list comprehension?")
    d.add_paragraph("A list comprehension builds a list in one expression.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "List", "Tuple", "Mutable", "Immutable"
    path = tmp_path / "qa.docx"
    d.save(path)
    return path


def fake_llm(calls):
    def complete(prompt):
        calls.append(prompt)
        assert prompt.startswith(llm.PROMPT)
        return json.dumps({"sections": [{"section": "Python Basics", "articles": [
            {"title": "1. What is a list comprehension?", "content": "<p>Builds a list.</p><script>x</script>"}]}]})
    return complete


def test_docx_end_to_end_keeps_table_html_in_the_prompt_and_cleans_output(sample_docx):
    calls = []
    res = convert_docx(sample_docx, fake_llm(calls))
    assert "<table>" in calls[0] and "What is a list comprehension?" in calls[0]
    art = res.sections[0].articles[0]
    assert (art.title, art.hash_path, art.content) == ("What is a list comprehension?", "what-is-a-list-comprehension",
                                                      "<p>Builds a list.</p>")


def test_long_html_is_sent_in_chunks_and_merged():
    calls = []
    html = "".join(f"<h2>Python Basics</h2><p>{'q' * 900}</p>" for _ in range(5))
    res = convert_html(html, fake_llm(calls), chunk_chars=2000)
    assert res.chunks == len(calls) > 1
    assert len(res.sections) == 1 and res.articles == len(calls)  # same section merged, slugs unique
    assert len({a.hash_path for a in res.sections[0].articles}) == res.articles


def test_invalid_json_is_retried_then_succeeds(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    answers = iter(["{not json", json.dumps({"sections": []})])
    assert llm.structure("<p>x</p>", lambda p: next(answers)) == {"sections": []}


def test_truncated_output_is_not_retried(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    calls = []

    def cut_off(p):
        calls.append(p)
        raise llm.LLMError("model stopped early: MAX_TOKENS (try a smaller --chunk-chars)")

    with pytest.raises(llm.LLMError, match="MAX_TOKENS"):
        llm.structure("<p>x</p>", cut_off)
    assert len(calls) == 1


def test_cli_writes_json(sample_docx, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("docx2cms.cli.gemini", lambda model=None: fake_llm([]))
    out = tmp_path / "out.json"
    assert main([str(sample_docx), "-o", str(out)]) == 0
    assert json.loads(out.read_text())[0]["articles"][0]["hash_path"] == "what-is-a-list-comprehension"
    assert "1 sections, 1 articles" in capsys.readouterr().out
