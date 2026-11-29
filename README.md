# CodeForge-AI

**A conversational programming tutor built with Python, Google Gemini, LangChain, and LangGraph, with a separate PDF indexing and semantic search pipeline.**

CodeForge-AI helps learners explore programming concepts through a terminal chat interface. It preserves conversation context during a running session so users can ask follow-up questions. Its document pipeline turns PDF notes into searchable embeddings stored locally in Chroma.

The project demonstrates stateful LLM workflow design, prompt engineering, document processing, and vector search through a modular Python implementation.

## Features and current scope

- **Programming tutor:** Uses Gemini 2.5 Flash with instructions to explain concepts clearly, provide examples, and discuss time and space complexity when relevant.
- **Contextual conversations:** LangGraph maintains message state and checkpoints conversations in memory, enabling follow-up questions within the same running process.
- **PDF indexing:** Loads PDF pages, splits text into overlapping chunks, generates Gemini embeddings, and stores documents in a persistent local Chroma collection.
- **Semantic search:** Retrieves matching document chunks, with a default of three results. The standalone example prints source, page, and content.
- **Modular implementation:** Separates the terminal interface, model configuration, prompts, workflow, ingestion, retrieval, and vector storage.

**Implementation status:** The conversational tutor and document search run independently. Retrieved context is not yet passed to the tutor, so the application does not currently provide end-to-end retrieval-augmented generation (RAG).

## Architecture

### Conversational workflow

```mermaid
flowchart LR
    A[Terminal input] --> B[LangGraph message state]
    B --> C[Tutor prompt and conversation history]
    C --> D[Gemini 2.5 Flash]
    D --> E[Assistant message]
    E --> F[Terminal output]
    B <--> G[In-memory checkpoint]
```

The graph follows `START -> chatbot -> END`. Each invocation adds a user message, formats the conversation history with the tutor's system instructions, calls Gemini, and appends the response to the message state. The CLI uses a fixed `thread_id` of `user1`; checkpoints survive between turns but are cleared when the process ends.

### Document search pipeline

```mermaid
flowchart LR
    A[PDF notes] --> B[PyPDFLoader]
    B --> C[Text chunks]
    C --> D[Gemini embeddings]
    D --> E[(Local Chroma database)]
    F[Search query] --> G[Query embedding and similarity search]
    E --> G
    G --> H[Top matching chunks and metadata]
```

Documents are split into chunks of **500 characters** with **100 characters of overlap**. The vector store uses `gemini-embedding-001`, the collection `ai_tutor_notes`, and the persistence directory `./chroma_db`.

## Technology stack

| Technology | Role in the project |
| --- | --- |
| Python | Application logic and command-line interface |
| LangChain | Prompt templates, messages, document loading, and text splitting |
| LangGraph | Message state, workflow execution, and in-memory checkpointing |
| Google Gemini 2.5 Flash | Response generation, configured with `temperature=0` |
| Google Gemini Embeddings | Document and query embeddings for semantic search |
| Chroma | Local persistent vector storage and similarity search |
| python-dotenv | Loads API credentials from a local `.env` file |

## Project structure

```text
CodeForge-AI/
|-- app.py              # Interactive terminal chat entry point
|-- chatbot.py          # Gemini chat model configuration
|-- graph.py            # LangGraph workflow and in-memory checkpointer
|-- prompts.py          # Programming tutor prompt and history placeholder
|-- ingest.py           # PDF loading, chunking, and indexing
|-- retriever.py        # Similarity search and standalone search example
|-- vector_store.py     # Gemini embeddings and persistent Chroma connection
|-- memory.py           # Earlier chat-history helper; unused by the active graph
|-- requirements.txt    # Pinned Python dependencies
|-- .env.example        # API key configuration template
|-- .gitignore
`-- README.md
```

The `data/` and `chroma_db/` directories are local artifacts excluded from Git. Supply your own PDF before running ingestion.

## Run locally

You need Python 3.10 or later, a Google API key with access to the configured models, and an internet connection for model and embedding calls.

### 1. Clone and install

```bash
git clone https://github.com/royalmaddy07/CodeForge-AI.git
cd CodeForge-AI
python -m venv venv
```

Activate the environment in PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Or on macOS/Linux:

```bash
source venv/bin/activate
```

Install the pinned dependencies:

```bash
python -m pip install -r requirements.txt
```

For PDF indexing and document search, also install the integrations imported by those modules. These are currently missing from `requirements.txt`:

```bash
python -m pip install langchain-community langchain-text-splitters langchain-chroma pypdf
```

### 2. Configure credentials

Copy `.env.example` to `.env` in the project root. In PowerShell:

```powershell
Copy-Item .env.example .env
```

On macOS/Linux:

```bash
cp .env.example .env
```

Set your key in `.env`:

```dotenv
GOOGLE_API_KEY="your-google-api-key-here"
```

The `.env` file is excluded from Git. Model and embedding requests use your Google API account and may incur usage charges.

### 3. Start the tutor

Run commands from the project root:

```bash
python app.py
```

Example questions to try:

```text
You: Explain binary search with a Python example.
You: What is its time and space complexity?
You: How would the implementation change for a descending array?
```

Type `exit` to quit. The current terminal interface displays the name `AI Tutor`.

### 4. Index and search PDF notes

Place a text-based PDF at `data/os_notes.pdf`, the default path in `ingest.py`, then run:

```bash
python ingest.py
python retriever.py
```

The retrieval example searches for the CPU scheduling algorithm that uses a time quantum and prints matching chunks. Change the example question in `retriever.py`, or use the helper directly:

```python
from retriever import retrieve_documents

documents = retrieve_documents("How does round-robin scheduling work?", k=3)

for document in documents:
    print(document.metadata)
    print(document.page_content)
```

To index another PDF, change the path in `ingest.py` or call `ingest_pdf(file_path)` from Python. Ingestion appends documents to the collection; repeatedly indexing the same PDF can create duplicate entries.

## Engineering decisions and limitations

- **Explicit state management:** `MessagesState` and `InMemorySaver` manage the active conversation. The older helper in `memory.py` is not part of the running chat workflow.
- **Separate storage lifetimes:** Chat history lasts for the Python process; document embeddings persist on disk in Chroma.
- **Independent retrieval layer:** Ingestion and search can be exercised without running the tutor, providing a foundation for integrating document context into generation.
- **Prototype scope:** The current application uses synchronous calls and a single fixed chat thread. It has no web interface, authentication, persistent chat history, automated test suite, or evaluation benchmarks.

## Next steps

- Connect retrieved document context to the LangGraph response workflow and expose source references.
- Add persistent conversation checkpoints and configurable thread IDs.
- Consolidate document-search dependencies into `requirements.txt`.
- Add duplicate-safe ingestion, API error handling, and retrieval quality evaluation.
- Add response streaming and a web interface.

## Author

**Yash Patel** - [GitHub](https://github.com/royalmaddy07)

[CodeForge-AI repository](https://github.com/royalmaddy07/CodeForge-AI)
