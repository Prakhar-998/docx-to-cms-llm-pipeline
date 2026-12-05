# docx → CMS LLM Pipeline

[![tests](https://github.com/Prakhar-998/docx-to-cms-llm-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/Prakhar-998/docx-to-cms-llm-pipeline/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

**Turn a freelancer's Word document of interview Q&A into hundreds of CMS entries without
copy-paste.** An LLM structures the document into sections and articles; code enforces everything
that must be exact (titles, slugs, safe HTML); a userscript drives a legacy admin CMS that has no
import API.

> Built originally for a content team that published Q&A guides through an old React admin panel,
> one modal per question. This public version targets any form-based CMS through a config block.

## The problem

- Freelancers deliver Q&A guides as `.docx`: numbered questions, answers with tables, lists and code.
- The CMS has no import endpoint. Every question means: click *Add Article*, type a title, type a
  slug, paste the answer into a rich-text editor, click *Create*. Hundreds of times, error-prone.
- A plain "convert this to JSON" prompt is unreliable: long documents get cut off mid-JSON, slugs
  collide, numbering leaks into titles, and pasted HTML can carry scripts or broken markup.

## Architecture

```mermaid
flowchart LR
    DOCX[/.docx/] --> MAM[mammoth<br/>docx → HTML<br/>keeps tables, lists]
    MAM --> CH[chunking<br/>split before headings,<br/>under the output limit]
    CH --> LLM{{Gemini<br/>structured output<br/>JSON schema}}
    LLM -->|invalid JSON: retry<br/>truncated: fail fast| LLM
    LLM --> NORM[schema.normalise<br/>clean titles · unique slugs ·<br/>allowlist HTML sanitizer]
    NORM --> MERGE[merge chunks<br/>re-join split sections,<br/>renumber slugs]
    MERGE --> JSON[(import JSON)]
    JSON --> US[Tampermonkey userscript<br/>validate · dry run ·<br/>resumable bulk import]
    US --> CMS[[Admin CMS UI<br/>React inputs + CKEditor]]
```

**Division of labour.** The model does what needs judgement (grouping questions into sections,
finding where an answer ends, marking code); code does what must be exact. Titles are stripped of
numbering ("12) What is RAG?" → "What is RAG?"), slugs are generated and de-duplicated across the
whole document, and answer HTML goes through an allowlist sanitizer (no scripts, styles, event
handlers or `javascript:` links). The model's slugs are never trusted.

**Long documents.** HTML is split at block boundaries, preferring headings, so each call stays well
inside the model's output limit. A section that straddles two chunks is merged back, and slugs are
renumbered afterwards so they stay unique.

**Failure handling.** The response shape is enforced with a JSON schema at the API. Invalid JSON is
retried with backoff; a response cut off by the token limit fails immediately with a hint (retrying
the same input would be cut off again).

**Driving a UI with no API.** The userscript sets React-controlled inputs through the native value
setter (plain `el.value = x` is ignored by React) and pastes HTML into CKEditor with a synthetic
`ClipboardEvent`, so tables survive through the editor's own clipboard pipeline. It validates the
JSON first, offers a dry run, shows progress, can be stopped, and saves progress in `localStorage`
so a failed modal or a page reload resumes where it stopped.

## Stack

| Layer | Tools |
|---|---|
| Extraction | Python, mammoth (docx → semantic HTML) |
| LLM | Gemini via `google-genai`, structured JSON output with a response schema |
| Validation | stdlib `html.parser` allowlist sanitizer, dataclasses, deterministic slugs |
| Import | Tampermonkey userscript (vanilla JS): React input handling, CKEditor paste, resumable runs |
| Quality | pytest (real `.docx` built in tests, fake LLM), Node's built-in test runner for the userscript |

## How to run

```bash
git clone https://github.com/Prakhar-998/docx-to-cms-llm-pipeline.git && cd docx-to-cms-llm-pipeline
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

.venv/bin/python -m pytest -q             # no API key needed
node --test tests/userscript.test.js       # userscript contract tests

export GEMINI_API_KEY=...                  # https://aistudio.google.com/apikey
.venv/bin/docx2cms questions.docx -o questions.json -v
```

Options: `--chunk-chars` (default 24,000 HTML characters per call), `--code-blocks pre` to turn
`[CODE]` markers into `<pre><code>` for CMSs without a code-block plugin, `--model`.

Output format (see [`examples/sample_output.json`](examples/sample_output.json)):

```json
[{"section": "SQL", "hash_path": "sql", "articles": [
  {"title": "What does GROUP BY do?", "hash_path": "what-does-group-by-do", "content": "<p>…</p>"}]}]
```

**Import:** install [Tampermonkey](https://www.tampermonkey.net/), add
[`userscript/cms-bulk-import.user.js`](userscript/cms-bulk-import.user.js), set `@match` to your admin
URL and `CONFIG` to its button labels and field selectors. On the admin page: *Bulk import JSON* →
paste → *Dry run* → *Start*.

## Results

- Replaced manual entry of Q&A guides (one modal per question) with a convert-then-import run.
- Formatting that matters for technical answers (tables, lists, code) is preserved end to end.
- Imports are resumable and checkable: a dry run validates the JSON and the page before anything is
  created.

## Layout

```
docx2cms/
  extract.py    docx → HTML (mammoth)
  chunking.py   split HTML at block boundaries
  llm.py        prompt, response schema, Gemini client, retries
  schema.py     output contract: title cleaning, slugs, HTML sanitizer, merge
  pipeline.py   the end-to-end conversion
  cli.py        docx2cms command
userscript/     Tampermonkey bulk importer
examples/       sample output
tests/          pytest + node:test
```

## License

[MIT](LICENSE)
