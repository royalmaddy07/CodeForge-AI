"""Start Streamlit on the hosting platform port."""
import os
import sys
port = int(os.getenv("PORT", "8501"))
os.execv(sys.executable, [sys.executable,"-m","streamlit","run","streamlit_app.py", "--server.address=0.0.0.0",f"--server.port={port}","--server.headless=true","--browser.gatherUsageStats=false"])
