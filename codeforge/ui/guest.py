"""Public, read-only sample corpus with browser-local conversation history."""
import hashlib
import uuid
from pathlib import Path

import streamlit as st

from codeforge.config import TutorError
from codeforge.ingestion import ingest_pdf
from codeforge.storage.limits import UsageLimiter
from codeforge.storage.vectors import get_vector_store
from codeforge.workflow import Tutor
from codeforge.ui.components import section, message

SAMPLE = Path(__file__).resolve().parents[2] / "samples/programming_notes.pdf"
BROWSER_QUESTION_LIMIT = 5


class GuestHistory:
    """Only the current browser's dictionary; no private SQLite conversations."""
    def __init__(self, backing):
        self.backing = backing

    def history(self, session, limit=50):
        return self.backing.get(session, [])[-limit:]

    def append(self, session, question, answer, sources):
        self.backing.setdefault(session, []).append(
            {"question": question, "answer": answer, "sources": sources})


@st.cache_resource(show_spinner=False)
def sample_store(settings, document_digest):
    # Shared immutable corpus: public code has no upload/delete controls.
    store = get_vector_store(settings, "public-original-notes:" + document_digest)
    ingest_pdf(SAMPLE, store, settings)
    return store


def ask_guest(question, settings, store, history, session, attempts):
    if not question.strip():
        raise TutorError("Please enter a question.")
    if len(question) > 1000:
        raise TutorError("Keep public-workspace questions under 1,000 characters.")
    if attempts >= BROWSER_QUESTION_LIMIT:
        raise TutorError("This browser session has used its five questions. You can still explore the notes and citations.")
    # Shared public budget cannot be bypassed by changing conversation IDs or refreshing.
    UsageLimiter(settings.root / "usage.sqlite3").consume(
        "public-visitors", "guest-question", per_minute=10,
        per_day=settings.guest_questions_per_day, global_daily=settings.guest_questions_per_day)
    return Tutor(store, history, settings).ask(question, session, principal="public-visitors")


def guest_workspace(settings):
    settings.require_key()
    state = st.session_state
    if "guest_id" not in state:
        state.guest_id = str(uuid.uuid4())
        state.guest_history = {}
        state.guest_attempts = 0
    with st.sidebar:
        st.markdown('<div class="brand">[ cf_ ] CODEFORGE</div>', unsafe_allow_html=True)
        section("// OPEN WORKSPACE")
        st.caption("No account required. Explore the included programming notes.")
        st.caption(f"{max(0, BROWSER_QUESTION_LIMIT-state.guest_attempts)} / 5 questions remaining in this browser session.")
        section("// SOURCE MATERIAL")
        st.markdown("`[f] programming_notes.pdf`")
        st.caption("12 pages / algorithms, data structures, operating systems and databases.")
        st.download_button("[v] Read the notes", data=SAMPLE.read_bytes(), file_name=SAMPLE.name, mime="application/pdf", use_container_width=True)
        if st.button("[x] Clear conversation", use_container_width=True):
            state.guest_history = {}
            st.rerun()
        st.caption("Clearing messages keeps the question allowance unchanged.")
        section("// YOUR DOCUMENTS")
        if st.button("[>] Upload your own documents", use_container_width=True):
            state.private_workspace = True
            st.rerun()
        st.caption("No account required. Your workspace stays separate for this browser session.")
    st.markdown('<div class="terminal-line">WORKSPACE / <span>DOCUMENT INTELLIGENCE</span></div>', unsafe_allow_html=True)
    st.title("CodeForge-AI")
    st.caption("OPEN ACCESS / ORIGINAL PROGRAMMING NOTES / PAGE-LEVEL CITATIONS")
    memory = GuestHistory(state.guest_history)
    history = memory.history(state.guest_id)
    if not history:
        st.markdown('<div class="hero"><div class="eyebrow">[ READY TO EXPLORE ]</div><h2>Ask a question. Inspect the evidence.</h2><p>Programming notes are already loaded. Explore a concept, ask a follow-up, and trace the answer to its source page.</p></div>', unsafe_allow_html=True)
    for turn in history:
        message("user", turn["question"])
        message("assistant", turn["answer"], turn["sources"])
    selected = None
    if not history:
        section("// START A THREAD")
        for column, question in zip(st.columns(3), ["What is binary search?", "How does round robin scheduling work?", "What does ACID mean?"]):
            with column:
                if st.button(question, use_container_width=True, disabled=state.guest_attempts >= BROWSER_QUESTION_LIMIT):
                    selected = question
    question = st.chat_input("> Ask the programming notes...", disabled=state.guest_attempts >= BROWSER_QUESTION_LIMIT) or selected
    if state.guest_attempts >= BROWSER_QUESTION_LIMIT:
        st.info("Your five questions are complete. The notes and your source-linked answers remain available to explore.")
    if question:
        # Reserve the local allowance before any provider calls, including failures.
        attempts = state.guest_attempts
        state.guest_attempts += 1
        with st.spinner("Searching the notes..."):
            digest = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
            store = sample_store(settings, digest)
            response = ask_guest(question, settings, store, memory, state.guest_id, attempts)
        state.guest_latency = response["latency_ms"]
        st.rerun()
    if history and "guest_latency" in state:
        st.caption(f"[ok] Response completed in {state.guest_latency/1000:.2f}s")
    st.caption("Public questions stay in this browser session. A shared daily allowance protects API usage.")
