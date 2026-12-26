"""ASCII-inspired document workspace built with accessible native Streamlit controls."""
from html import escape
from pathlib import Path
import tempfile
import uuid

import streamlit as st

from codeforge.config import Settings, TutorError
from codeforge.ingestion import SUPPORTED_EXTENSIONS, ingest_file, upload_limit
from codeforge.storage.conversations import ConversationStore
from codeforge.storage.vectors import get_vector_store
from codeforge.workflow import Tutor
from codeforge.security import workspace_id
from codeforge.storage.limits import UsageLimiter
from codeforge.ui.components import section, message
import os

ASSETS = Path(__file__).parent


def new_conversation():
    st.session_state.session = str(uuid.uuid4())


def empty_workspace(has_documents):
    eyebrow = "[ READY FOR INPUT ]" if has_documents else "[ AWAITING DOCUMENTS ]"
    title = "Your notes. Your next breakthrough."
    description = "Ask a question, follow a thread, and trace every answer back to its source." if has_documents else "Upload documents, images, or videos. Ask questions grounded in your material, with citations you can inspect."
    st.markdown(f'<div class="hero"><div class="eyebrow">{eyebrow}</div><h2>{title}</h2><p>{description}</p></div>', unsafe_allow_html=True)
    for column, number, label, text in zip(st.columns(3), ["01", "02", "03"], ["ADD YOUR MATERIAL", "ASK THE QUESTION", "FOLLOW THE EVIDENCE"], ["Upload a PDF, Word file, image, video, or text file.", "Ask about any topic in your files. Follow up in the same conversation.", "Inspect source excerpts with page, section, or video timestamps."]):
        with column:
            st.markdown(f'<div class="step"><b>[{number}] {label}</b><p>{text}</p></div>', unsafe_allow_html=True)
    section("// SUGGESTED INPUT")
    st.code('> Summarize the key points in these files.\n> Explain the chart in the image.\n> What happens in the video, and when?', language=None)


def main():
    st.set_page_config(page_title="CodeForge-AI | Document workspace", page_icon=str(ASSETS / "tutor.svg"), layout="wide")
    st.markdown(f"<style>{(ASSETS / 'theme.css').read_text()}</style>", unsafe_allow_html=True)
    if "session" not in st.session_state:
        new_conversation()
    try:
        settings = Settings.from_env()
        if os.getenv("CODEFORGE_PUBLIC_ACCESS", "true").lower() == "true" and not st.session_state.get("private_workspace"):
            from codeforge.ui.guest import guest_workspace
            guest_workspace(settings)
            return
        if os.getenv("CODEFORGE_PUBLIC_ACCESS", "true").lower() == "true":
            with st.sidebar:
                if st.button("[<] Back to open workspace", use_container_width=True):
                    st.session_state.private_workspace = False
                    st.rerun()
        if "visitor_id" not in st.session_state:
            st.session_state.visitor_id = str(uuid.uuid4())
        principal = st.session_state.visitor_id
        settings.require_key()
        memory = ConversationStore(settings.root / "conversations.sqlite3")
        with st.sidebar:
            st.markdown('<div class="brand">[ cf_ ] CODEFORGE</div>', unsafe_allow_html=True)
            st.markdown('<div class="ascii-mark">+----------------------+<br>| READ.ASK.UNDERSTAND. |<br>+----------------------+</div>', unsafe_allow_html=True)
            st.button("[+] New conversation", on_click=new_conversation, use_container_width=True)
            with st.expander("[~] Session controls"):
                session = st.text_input("Conversation ID", key="session", max_chars=100)
                st.caption("Use this ID to reopen a conversation during this browser session.")
                if st.button("[x] Clear messages", use_container_width=True):
                    memory.clear(workspace_id(principal, session))
                    st.rerun()
            if not session.strip():
                st.warning("Enter a conversation ID.")
                st.stop()
        workspace = workspace_id(principal, session)
        store = get_vector_store(settings, workspace)
        limiter = UsageLimiter(settings.root / "usage.sqlite3")
        with st.sidebar:
            section("// DOCUMENTS")
            uploaded = st.file_uploader("Add a file", type=list(SUPPORTED_EXTENSIONS),
                                        help="PDF, DOCX, TXT, Markdown, PNG, JPEG, WebP; MP4, MOV, M4V, WebM, AVI, MPEG. Documents/images: 10 MB. Videos: 50 MB, three minutes.")
            st.caption("PDF / WORD / TEXT / IMAGE / VIDEO")
            st.caption("Documents and images: 10 MB. Videos: 50 MB, three minutes. PDFs: 200 pages, up to 20 visual/scanned pages.")
            if settings.mode == "gemini":
                st.caption("Images, visual PDF pages and video are sent to Google for extraction. Answers use extracted content; unclear details may be missed.")
            else:
                st.caption("Offline supports text PDFs, text-only DOCX, TXT and Markdown. Images, visual PDFs and video require Gemini mode.")
            if st.button("[>] Index document", disabled=uploaded is None, type="primary", use_container_width=True):
                suffix = Path(uploaded.name).suffix.lower()
                if uploaded.size > upload_limit(suffix, settings):
                    raise TutorError("File exceeds the upload limit: 10 MB for documents/images, 50 MB for videos.")
                limiter.consume(principal, "upload", per_minute=2, per_day=settings.uploads_per_day, global_daily=50)
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / ("upload" + suffix)
                    path.write_bytes(uploaded.getvalue())
                    with st.spinner("Reading and indexing..."):
                        stats = ingest_file(path, store, settings, source_name=uploaded.name)
                st.success("Document indexed." if stats["added"] else "This document is already indexed.")
            metadata = store.get(include=["metadatas"])["metadatas"]
            filenames = sorted({item["source"] for item in metadata})
            for filename in filenames:
                st.markdown(f'<div class="doc">[f] {escape(filename)}</div>', unsafe_allow_html=True)
            if not filenames:
                st.caption("[ ] No documents indexed")
            section("// WORKSPACE")
            mode = "GROUNDED GENERATION" if settings.mode == "gemini" else "EXCERPT RETRIEVAL"
            st.markdown(f'<div class="status">[+] {mode}</div>', unsafe_allow_html=True)
            if settings.mode == "offline":
                st.caption("Returns source excerpts without generated explanations.")
            st.caption("Conversations are saved automatically.")
        st.markdown('<div class="terminal-line">WORKSPACE / <span>DOCUMENT INTELLIGENCE</span></div>', unsafe_allow_html=True)
        st.title("CodeForge-AI")
        st.caption(f"{len(filenames):02d} DOCUMENTS  /  SOURCE-LINKED ANSWERS  /  PERSISTENT CONVERSATION")
        history = memory.history(workspace)
        if not history:
            empty_workspace(bool(filenames))
        else:
            section("// CONVERSATION LOG")
        for turn in history:
            message("user", turn["question"])
            message("assistant", turn["answer"], turn["sources"])
        question = st.chat_input("> Ask your notes..." if filenames else "> Add a file to begin", disabled=not filenames)
        if question:
            message("user", question)
            with st.spinner("Searching sources and composing response..."):
                result = Tutor(store, memory, settings).ask(question, workspace, principal=principal)
            # Rerender from saved history so the empty state disappears immediately.
            st.session_state.last_latency = result["latency_ms"]
            st.rerun()
        if history and "last_latency" in st.session_state:
            st.caption(f"[ok] Response completed in {st.session_state.last_latency / 1000:.2f}s")
    except TutorError as exc:
        st.error(str(exc))
    except Exception:
        st.error("Cannot open the workspace. Check writable storage, configuration, and dependencies.")
