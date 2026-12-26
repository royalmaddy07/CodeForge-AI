from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from codeforge.config import Settings, TutorError
from codeforge.security import hash_password, verify_password, workspace_id, configured_users
from codeforge.storage.limits import UsageLimiter
from codeforge.storage.conversations import ConversationStore

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "a-long-test-password"


def test_password_hashing_and_verification():
    encoded = hash_password(PASSWORD)
    assert encoded != hash_password(PASSWORD)
    assert verify_password(PASSWORD, encoded)
    assert not verify_password("wrong-password", encoded)
    assert not verify_password(PASSWORD, "malformed")
    assert not verify_password("x"*1025, encoded)
    with pytest.raises(TutorError):
        hash_password("short")


def test_missing_or_invalid_users_fail_closed(monkeypatch):
    for value in ["{}", "[]", "invalid json", '{"bad name":"invalid"}']:
        monkeypatch.setenv("CODEFORGE_USERS",value)
        with pytest.raises(TutorError):
            configured_users()


def test_same_session_identifier_does_not_cross_users(tmp_path):
    memory = ConversationStore(tmp_path/"history.sqlite3")
    alice, bob = workspace_id("alice","same"),workspace_id("bob","same")
    assert alice != bob
    memory.append(alice,"private question","private answer",[])
    assert memory.history(bob) == []
    memory.clear(bob)
    assert memory.history(alice)


def test_persistent_limits_and_window_rollover(tmp_path):
    path = tmp_path/"usage.sqlite3"
    limiter = UsageLimiter(path)
    limiter.consume("alice","question",per_minute=1,per_day=2,now=0)
    with pytest.raises(TutorError,match="Usage limit"):
        UsageLimiter(path).consume("alice","question",per_minute=1,per_day=2,now=1)
    limiter.consume("alice","question",per_minute=1,per_day=2,now=61)
    with pytest.raises(TutorError):
        limiter.consume("alice","question",per_minute=1,per_day=2,now=121)
    limiter.consume("alice","question",per_minute=1,per_day=2,now=86401)


def test_global_limit_cannot_be_bypassed_with_new_user(tmp_path):
    limiter = UsageLimiter(tmp_path/"usage.sqlite3")
    limiter.consume("alice","upload",global_daily=1,now=0)
    with pytest.raises(TutorError):
        limiter.consume("bob","upload",global_daily=1,now=0)
    # A rejected reservation rolls back all counters, including Bob's.
    with limiter.connect() as conn:
        assert conn.execute("SELECT count(*) FROM usage WHERE principal='bob'").fetchone()[0] == 0


def test_upload_workspace_needs_no_login_and_isolates_browsers(tmp_path,monkeypatch):
    # Existing deployment settings must not bring back the removed sign-in gate.
    monkeypatch.setenv("CODEFORGE_REQUIRE_AUTH","true")
    monkeypatch.setenv("CODEFORGE_USERS","{}")
    monkeypatch.setenv("CODEFORGE_PUBLIC_ACCESS","false")
    monkeypatch.setenv("TUTOR_MODE","offline")
    monkeypatch.setenv("TUTOR_DATA_DIR",str(tmp_path))
    app = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=40).run()
    assert not app.exception
    assert not app.error
    assert app.chat_input
    assert all(field.label not in {"Username", "Password"} for field in app.text_input)
    visitor = app.session_state["visitor_id"]
    other = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=40).run()
    assert not other.exception
    assert not other.error
    assert other.session_state["visitor_id"] != visitor
    session = app.session_state["session"]
    memory = ConversationStore(tmp_path/"conversations.sqlite3")
    memory.append(workspace_id(visitor,session),"private question","private answer",[])
    other.text_input[0].set_value(session).run()
    assert not other.chat_message
    app.run()
    assert len(app.chat_message) == 2


def test_sample_to_upload_workspace_without_account(tmp_path,monkeypatch):
    monkeypatch.setenv("CODEFORGE_PUBLIC_ACCESS","true")
    monkeypatch.setenv("TUTOR_MODE","offline")
    monkeypatch.setenv("TUTOR_DATA_DIR",str(tmp_path))
    monkeypatch.setenv("CODEFORGE_USERS","{}")
    app = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=40).run()
    assert not app.exception
    next(b for b in app.button if b.label == "[>] Upload your own documents").click().run()
    assert not app.exception
    assert not app.error
    assert app.chat_input[0].disabled
    assert any(b.label == "[>] Index document" for b in app.button)
    visitor = app.session_state["visitor_id"]
    next(b for b in app.button if b.label == "[<] Back to open workspace").click().run()
    assert not app.exception
    assert not app.chat_input[0].disabled
    next(b for b in app.button if b.label == "[>] Upload your own documents").click().run()
    assert app.session_state["visitor_id"] == visitor


def test_invalid_quota_config(monkeypatch):
    monkeypatch.setenv("CODEFORGE_QUESTIONS_PER_DAY","0")
    with pytest.raises(TutorError):
        Settings.from_env()
