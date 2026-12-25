# CodeForge-AI

A document-grounded programming tutor with an ASCII terminal workspace. Upload programming notes, ask follow-up questions, and trace answers to their original PDF pages.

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

Set `GOOGLE_API_KEY` in `.env`; Gemini is the default mode. Run `python scripts/create_user.py owner` and put its JSON output in `CODEFORGE_USERS` in `.env` (single-quote the JSON). Sign in with that username and password. Then start the app:

```powershell
streamlit run streamlit_app.py
```

On macOS/Linux use `source .venv/bin/activate` and `cp .env.example .env`.

Add a text-based PDF in the document panel, select **[>] Index document**, and ask your question. Open **[+] SOURCES** to inspect filenames, page numbers, and exact excerpts. **[~] Session controls** lets you save or restore a conversation ID and clear messages. **[+] New conversation** opens a separate document workspace.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `GOOGLE_API_KEY` | Server-side Gemini credential | Required in Gemini mode |
| `TUTOR_MODE` | `gemini` for generated tutoring; `offline` for source excerpts | `gemini` |
| `GEMINI_MODEL` | Generation model | `gemini-2.5-flash` |
| `TUTOR_DATA_DIR` | Writable persistent index/history directory | `runtime/` in the checkout |

Gemini mode sends document text to Google for embeddings, and source excerpts and bounded history for generation. Provider usage may incur charges. `offline` uses local hashed-word retrieval and returns verbatim excerpts; it does not generate explanations. Modes use separate document collections: re-index documents when switching modes.

## Repository structure

```text
CodeForge-AI/
|-- codeforge/
|   |-- config.py               # Settings and user-facing errors
|   |-- ingestion.py            # PDF parsing and repeat-safe indexing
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
    PDF[PDF upload] --> Index[Validate / split / index]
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

**30 automated tests pass**, covering indexing, duplicate prevention, invalid/encrypted/empty PDFs, credentials, retrieval, source labels, persistence, session isolation, follow-ups, API failures, CLI EOF handling, and the upload-workspace/chat/reset/new-conversation UI flow. Browser screenshots additionally exercise actual PDF upload and source expansion on desktop and mobile.

The [26-question offline evaluation](evaluation/results.json) includes 24 answerable questions with expected passages and two unrelated questions. Expected passages appear in the top three for **23/24 (95.8%)** questions. Both unrelated questions abstain. These are lexical retrieval/excerpt results, not Gemini answer accuracy. The report records median/p95 response latency and every individual result; timings exclude startup and indexing. This small, synthetic dataset is a baseline rather than independent evidence of generalization.

`python scripts/live_smoke.py` verifies Gemini indexing and two cited responses, including a follow-up. It requires credentials and makes billable API calls. [Recorded live results](evaluation/live-smoke.json) are a functional check, not a broad quality benchmark.

CI checks dependencies, runs tests and evaluation, and uploads the result artifact. CI has been configured but has not been executed on the remote repository as part of this change. `requirements-runtime.txt` pins direct runtime dependencies; `requirements.txt` installs the lock; `requirements-lock.txt` freezes the verified environment with development tools.

## Deployment and storage

See [deployment instructions](docs/deployment.md) for Streamlit Community Cloud, account provisioning, secrets, and Docker. Community Cloud local storage is ephemeral: conversations, indexed documents and usage counters can disappear on rebuilds or restarts. The Dockerfile has a non-root user and health check; the Linux container build and service checks are verified locally. See the deployment guide for Community Cloud setup.

Credentials, local PDFs, databases, environments, and generated caches are excluded from Git. Browser assets are local; the interface does not depend on a font CDN.

## Limits

- Text PDFs only, up to 10 MB and 200 pages. Scanned documents require OCR beforehand.
- A password login is required by default. Workspaces are scoped to the signed-in user; question/upload/login limits apply across conversations. Administrators provision users with salted password hashes.
- Citation labels are validated; semantic support for every generated claim is not guaranteed. The retrieval cutoff needs corpus-specific calibration.
- A changed file adds a new version; old chunks remain. Start a new conversation for a clean corpus. Clearing messages retains documents.
- No streaming, code execution, OCR, or document deletion interface is included. Legacy `chroma_db/` collections are not migrated automatically.

## Development assets

```powershell
python scripts/make_sample.py
python scripts/capture_screenshots.py
```

Screenshot capture uses a temporary workspace and Microsoft Edge. Pass `--mode gemini` to capture generated answers; this requires a key and makes provider calls. The default is local excerpt retrieval. Windows process cleanup may require an unrestricted terminal.

## License

[MIT](LICENSE), including the original sample notes.
