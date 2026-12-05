from docx2cms.chunking import split_html


def test_small_documents_are_one_chunk_and_empty_is_none():
    assert split_html("<p>a</p>", 100) == ["<p>a</p>"]
    assert split_html("   ", 100) == []


def test_chunks_cut_only_at_block_starts_and_lose_nothing():
    html = "".join(f"<h2>S{i}</h2>" + "".join(f"<p>{'x' * 40} {i}.{j}</p>" for j in range(10)) for i in range(6))
    chunks = split_html(html, 1500)
    assert len(chunks) > 1 and "".join(chunks) == html
    assert all(c.startswith("<") and len(c) <= 1500 for c in chunks)


def test_prefers_to_start_chunks_at_headings():
    html = "".join(f"<h2>S{i}</h2>" + "<p>" + "y" * 300 + "</p>" for i in range(8))
    assert all(c.startswith("<h2>") for c in split_html(html, 1000))


def test_oversized_single_block_is_kept_whole():
    big = "<table>" + "z" * 5000 + "</table>"
    assert split_html("<p>a</p>" + big + "<p>b</p>", 1000) == ["<p>a</p>", big, "<p>b</p>"]
