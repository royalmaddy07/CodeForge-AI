"""Fail-closed login gate. Authentication lasts for the browser connection."""
import os
import streamlit as st
from codeforge.security import configured_users, verify_password, workspace_id
from codeforge.storage.limits import UsageLimiter


def login(settings):
    if os.getenv("CODEFORGE_REQUIRE_AUTH", "true").lower() == "false":
        return "local"
    users = configured_users()
    principal = st.session_state.get("authenticated_user")
    if principal and principal in users:
        with st.sidebar:
            st.caption(f"SIGNED IN / {principal}")
            if st.button("[<] Sign out", use_container_width=True):
                st.session_state.clear()
                st.rerun()
        return principal
    st.title("CodeForge-AI")
    st.caption("[ ACCESS REQUIRED ] Sign in to your document workspace.")
    with st.form("login"):
        username = st.text_input("Username", max_chars=64)
        password = st.text_input("Password", type="password", max_chars=1024)
        submitted = st.form_submit_button("[>] Sign in")
    if submitted:
        limiter = UsageLimiter(settings.root / "usage.sqlite3")
        # A global cap also bounds attempts across arbitrary usernames.
        limiter.consume(username[:64], "login", per_minute=5, per_day=100, global_daily=500)
        encoded = users.get(username)
        # Use a real configured hash for unknown users to avoid skipping password work.
        valid = verify_password(password, encoded or next(iter(users.values())))
        if encoded and valid:
            st.session_state.clear()
            st.session_state.authenticated_user = username
            st.rerun()
        st.error("Invalid username or password.")
    st.stop()
