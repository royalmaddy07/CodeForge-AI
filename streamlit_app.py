"""Web entry point shared by local Streamlit and hosted deployments."""
import os
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

try:
    secrets = st.secrets.to_dict()
except StreamlitSecretNotFoundError:
    secrets = {}
for key in ("GOOGLE_API_KEY", "TUTOR_MODE", "GEMINI_MODEL", "TUTOR_DATA_DIR",
            "CODEFORGE_QUESTIONS_PER_DAY", "CODEFORGE_GLOBAL_QUESTIONS_PER_DAY", "CODEFORGE_UPLOADS_PER_DAY", "CODEFORGE_PUBLIC_ACCESS", "CODEFORGE_GUEST_DAILY_LIMIT"):
    if key in secrets:
        os.environ.setdefault(key, str(secrets[key]))

from codeforge.ui.app import main

main()
