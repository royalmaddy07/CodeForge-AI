# CodeForge-AI

A source-grounded assistant with an ASCII terminal workspace. Upload PDFs, Word documents, text, images, or videos, ask follow-up questions on any topic in your files, and inspect citations to pages, sections, images, or video time ranges.

**LangGraph / Gemini / ChromaDB / SQLite / Streamlit**

![CodeForge-AI workspace](docs/workspace-desktop.png)

[Empty workspace](docs/workspace-empty.png) / [Mobile](docs/workspace-mobile.png) / [Architecture](docs/architecture.md) / [Deployment](docs/deployment.md)

## Getting started

Python **3.14** is the supported baseline. Verified locally with Python 3.14.3 on Windows.

```powershell
git clone https://github.com/royalmaddy07/CodeForge-AI.git
cd CodeForge-AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
Copy-Item .env.example .env
```

Set `GOOGLE_API_KEY` in `.env`; Gemini is the default mode. No account or sign-in is required. Then start the app:

```powershell
streamlit run streamlit_app.py
```

On macOS/Linux use `source .venv/bin/activate` and `cp .env.example .env`.

Explore the included programming notes immediately, or select **[>] Upload your own documents** to open a separate workspace. Add a supported file in the document panel, select **[>] Index document**, and ask your question. Upload additional files to ask across them in the same conversation. Open **[+] SOURCES** to inspect filenames, source locations, and indexed excerpts. **[~] Session controls** lets you restore a conversation ID within the same browser session and clear messages. **[+] New conversation** opens a separate document workspace.

## Supported uploads

| Type | Extraction and citations | Limits |
| --- | --- | --- |
| PDF | Native text; Gemini reads scans and pages containing images/forms; page citations | 10 MB, 200 pages, up to 20 visual pages |
| Word (`.docx`) | Paragraphs, headings, tables, headers/footers; Gemini reads embedded raster images; section/image citations | 10 MB, 50 MB expanded, 20 images |
| Text / Markdown (`.txt`, `.md`) | UTF-8 text; line-range citations | 10 MB |
| Images (`.png`, `.jpg`, `.jpeg`, `.webp`) | Gemini extracts readable text and visual descriptions; image citations | 10 MB, 20 million pixels |
| Videos (`.mp4`, `.mov`, `.m4v`, `.webm`, `.avi`, `.mpeg`, `.mpg`) | Gemini extracts speech, visible text, and scene details in 30-second clips; time-range citations | 50 MB, three minutes |

Legacy `.doc` files need conversion to `.docx`. Unsupported formats are rejected with an explanation. Image, scanned/visual PDF, embedded Word image, and video extraction require Gemini mode. Original media goes to Google for extraction; extracted text is embedded in Chroma and retrieved for answers. Extraction may miss unclear speech, tiny text, or brief events. Answers use the extracted representation rather than querying the original media for every question. Temporary provider video uploads are deleted after processing; provider expiry applies if cleanup fails.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `GOOGLE_API_KEY` | Server-side Gemini credential | Required in Gemini mode |
| `TUTOR_MODE` | `gemini` for generated tutoring; `offline` for source excerpts | `gemini` |
| `GEMINI_MODEL` | Generation model | `gemini-2.5-flash` |
| `TUTOR_DATA_DIR` | Writable persistent index/history directory | `runtime/` in the checkout |
| `CODEFORGE_PUBLIC_ACCESS` | Start with sample notes (`true`) or the upload workspace (`false`); both require no sign-in | `true` |

Gemini mode sends media to Google for extraction, document text for embeddings, and source excerpts and bounded history for generation. Provider usage may incur charges. `offline` supports text-only PDFs/DOCX and UTF-8 text/Markdown, uses local hashed-word retrieval, and returns verbatim excerpts; it does not generate explanations or process visual media. Modes use separate document collections: re-index files when switching modes.

## Repository structure

```text
CodeForge-AI/
|-- codeforge/
|   |-- config.py               # Settings and user-facing errors
|   |-- ingestion.py            # Format validation, extraction, repeat-safe indexing
|   |-- media.py                # Gemini vision/video extraction and bounded video probe
|   |-- retrieval.py            # Conversational queries and scored search
|   |-- workflow.py             # LangGraph orchestration and citations
|   |-- llm.py                  # Lazy Gemini client
|   |-- prompts.py              # Grounding instructions
|   |-- cli.py                  # Terminal client
|   |-- storage/
|   |   |-- conversations.py    # Transactional SQLite history
|   |   `-- vectors.py          # Chroma and embedding providers
|   `-- ui/
|       |-- app.py              # Streamlit workspace
|       |-- theme.css           # ASCII terminal theme
|       `-- *.svg               # Local avatar assets
|-- scripts/                    # Evaluation, sample generation, screenshots
|-- tests/                      # Service and UI checks
|-- samples/                    # Original, MIT-licensed PDF fixture
|-- evaluation/                 # Questions and recorded results
|-- docs/                       # Architecture, deployment, screenshots
|-- .github/workflows/          # Continuous integration
|-- .streamlit/config.toml      # Theme and upload limits
|-- streamlit_app.py            # Web deployment entry point
|-- app.py                      # Terminal entry point
|-- pyproject.toml              # Package metadata and CLI commands
`-- Dockerfile
```

## Terminal client

```powershell
python -m codeforge.ingestion samples/programming_notes.pdf --session study
python -m codeforge --session study
```

Use the same session ID for ingestion and questions. `python app.py --session study` also works. Type `exit`, Ctrl+C, or EOF to leave. The included 12-page fixture contains original notes distributed under MIT; see [provenance](samples/README.md).

## Architecture

```mermaid
flowchart LR
    PDF[Document / image / video upload] --> Extract[Text / vision / timestamped video extraction]
    Extract --> Index[Validate / split / index]
    Index --> Chroma[(Chroma)]
    Question[Question] --> Resolve[Resolve follow-up]
    SQLite[(SQLite history)] --> Resolve
    Resolve --> Retrieve[Retrieve source passages]
    Chroma --> Retrieve
    Retrieve --> Generate[Gemini or source excerpts]
    Generate --> Validate[Validate citation labels]
    Validate --> Answer[Answer and source excerpts]
    Answer --> SQLite
```

Content-addressed chunk IDs skip repeat uploads. Each conversation has a separate document collection. Complete turns persist in SQLite. Context is limited to three retrieved chunks and 12,000 characters of recent history. Empty or weak retrieval produces an explicit abstention.

## Verification

```powershell
python -m pip check
python -m pytest -q
python scripts/evaluate.py
```

Automated tests cover multimodal indexing and retrieval, duplicate prevention, format validation, Word tables, image/scan extraction, video timestamps and duration limits, provider cleanup, credentials, source labels, persistence, browser-session isolation, account-free access, follow-ups, API failures, CLI EOF handling, and the upload-workspace/chat/reset/new-conversation UI flow. Media unit tests use controlled extractor responses; `python scripts/multimodal_smoke.py` separately checks real Gemini extraction and cited answers using original synthetic TXT, DOCX, image, scanned-PDF and silent-video fixtures. It requires credentials and makes billable API calls. Browser screenshots exercise PDF upload and source expansion on desktop and mobile.

The [26-question offline evaluation](evaluation/results.json) includes 24 answerable questions with expected passages and two unrelated questions. Expected passages appear in the top three for **23/24 (95.8%)** questions. Both unrelated questions abstain. These are lexical retrieval/excerpt results, not Gemini answer accuracy. The report records median/p95 response latency and every individual result; timings exclude startup and indexing. This small, synthetic dataset is a baseline rather than independent evidence of generalization.

`python scripts/live_smoke.py` verifies Gemini indexing and two cited responses, including a follow-up. It requires credentials and makes billable API calls. [Recorded live results](evaluation/live-smoke.json) are a functional check, not a broad quality benchmark.

CI checks dependencies, runs tests and evaluation, and uploads the result artifact. CI has been configured but has not been executed on the remote repository as part of this change. `requirements-runtime.txt` pins direct runtime dependencies; `requirements.txt` installs the lock; `requirements-lock.txt` freezes the verified environment with development tools.

## Deployment and storage

See [deployment instructions](docs/deployment.md) for Streamlit Community Cloud, secrets, and Docker. Community Cloud local storage is ephemeral: conversations, indexed documents and usage counters can disappear on rebuilds or restarts. The Dockerfile has a non-root user and health check; the Linux container build and service checks are verified locally. See the deployment guide for Community Cloud setup.

Credentials, local PDFs, databases, environments, and generated caches are excluded from Git. Browser assets are local; the interface does not depend on a font CDN.

## Limits

- File and media limits are listed above. Scans and images use Gemini extraction; unclear or omitted content may not be answerable. Video citations identify 30-second extraction windows, rather than word-level timestamps.
- No sign-in is required. Upload workspaces are scoped to a browser session; conversation IDs cannot restore them in a new browser session. Stored documents and conversations remain on the server. Question/upload limits apply across conversations, with shared global caps. The sample workspace allows five questions per browser session and a shared daily allowance.
- Citation labels are validated; semantic support for every generated claim is not guaranteed. The retrieval cutoff needs corpus-specific calibration.
- A changed file adds a new version; old chunks remain. Start a new conversation for a clean corpus. Clearing messages retains documents.
- No streaming, code execution, or document deletion interface is included. Legacy `chroma_db/` collections are not migrated automatically.

## Development assets

```powershell
python scripts/make_sample.py
python scripts/capture_screenshots.py
```

Screenshot capture uses a temporary workspace and Microsoft Edge. Pass `--mode gemini` to capture generated answers; this requires a key and makes provider calls. The default is local excerpt retrieval. Windows process cleanup may require an unrestricted terminal.

## License

[MIT](LICENSE), including the original sample notes.
