"""Shared terminal-themed conversation components."""
from html import escape
from pathlib import Path
import streamlit as st
ASSETS = Path(__file__).parent

def section(label):
    st.markdown(f'<div class="section-label">{escape(label)}</div>', unsafe_allow_html=True)


def show_sources(sources):
    if not sources:
        return
    with st.expander(f"[+] SOURCES / {len(sources):02d} passages"):
        for source in sources:
            location = source.get("location", f"Page {source['page']}")
            label = f"[{source['id']}] {source['source']} :: {location}"
            st.markdown(f'<div class="source-label">{escape(label)}</div>', unsafe_allow_html=True)
            st.text(source["excerpt"])
            if source.get("extraction") in {"vision", "text-and-vision", "transcript-and-vision"}:
                st.caption("AI-extracted source content; verify uncertain visual or spoken details against the original file.")


def message(role, text, sources=None):
    avatar = ASSETS / ("user.svg" if role == "user" else "tutor.svg")
    with st.chat_message(role, avatar=str(avatar)):
        st.caption("YOU / INPUT" if role == "user" else "CODEFORGE / RESPONSE")
        st.markdown(text)
        show_sources(sources)
