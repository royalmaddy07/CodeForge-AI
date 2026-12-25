import json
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


def test_login_logout_and_no_unauthenticated_workspace(tmp_path,monkeypatch):
    monkeypatch.setenv("CODEFORGE_REQUIRE_AUTH","true")
    monkeypatch.setenv("CODEFORGE_USERS",json.dumps({"alice":hash_password(PASSWORD)}))
    monkeypatch.setenv("TUTOR_MODE","offline")
    monkeypatch.setenv("TUTOR_DATA_DIR",str(tmp_path))
    app = AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=40).run()
    assert not app.exception
    assert not app.chat_input
    assert not (tmp_path/"chroma").exists()
    app.text_input[0].set_value("alice")
    app.text_input[1].set_value("incorrect")
    app.button[0].click().run()
    assert app.error[0].value == "Invalid username or password."
    app.text_input[1].set_value(PASSWORD)
    app.button[0].click().run()
    assert not app.exception
    assert app.session_state["authenticated_user"] == "alice"
    assert app.chat_input
    next(b for b in app.button if b.label == "[<] Sign out").click().run()
    assert not app.chat_input


def test_invalid_quota_config(monkeypatch):
    monkeypatch.setenv("CODEFORGE_QUESTIONS_PER_DAY","0")
    with pytest.raises(TutorError):
        Settings.from_env()
