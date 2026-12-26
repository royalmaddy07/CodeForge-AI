from pathlib import Path
from streamlit.testing.v1 import AppTest
from codeforge.config import Settings
from codeforge.security import workspace_id
from codeforge.ingestion import ingest_pdf
from codeforge.storage.vectors import get_vector_store

ROOT = Path(__file__).resolve().parents[1]

def test_web_upload_workspace_chat_reset_and_new_session(tmp_path,monkeypatch):
    monkeypatch.delenv("CODEFORGE_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("CODEFORGE_PUBLIC_ACCESS","false")
    monkeypatch.setenv("TUTOR_MODE","offline")
    monkeypatch.setenv("TUTOR_DATA_DIR",str(tmp_path))
    app = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=40).run()
    assert not app.exception
    assert app.chat_input[0].disabled
    assert app.title[0].value == "CodeForge-AI"
    uploader = app.get("file_uploader")[0].proto
    assert {".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".webp", ".mp4", ".webm"}.issubset(set(uploader.type))
    assert uploader.max_upload_size_mb == 50
    original = app.session_state["session"]
    settings = Settings(root=tmp_path,mode="offline")
    visitor = app.session_state["visitor_id"]
    store = get_vector_store(settings,workspace_id(visitor,original))
    ingest_pdf(ROOT/"samples/programming_notes.pdf",store,settings)
    app.run()
    assert not app.chat_input[0].disabled
    app.chat_input[0].set_value("What is binary search?").run()
    assert not app.exception
    assert len(app.chat_message) == 2
    def button(label):
        return next(b for b in app.button if b.label == label)
    button("[x] Clear messages").click().run()
    assert len(app.chat_message) == 0
    button("[+] New conversation").click().run()
    assert not app.exception
    assert app.session_state["session"] != original
    assert app.session_state["visitor_id"] == visitor
    assert app.chat_input[0].disabled
