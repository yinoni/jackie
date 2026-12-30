"""A session bookmark contains no messages; Claude owns the conversation."""
import json
import time
from pathlib import Path
from unittest.mock import Mock

import pytest
from cryptography.fernet import Fernet

from jackie import code_sessions
from jackie.config import Config
from jackie.engine import Engine
from jackie.memory import Memory


@pytest.fixture
def saved(tmp_path):
    used = time.time()
    code_sessions.save(tmp_path, "claude", tmp_path, "session-one", used)
    return tmp_path, used


def test_only_four_bookmark_fields_survive_relaunch(saved):
    folder, used = saved
    path = folder / code_sessions.FILE
    assert json.loads(path.read_text()) == {
        "backend": "claude", "session": "session-one", "project": str(folder), "last_used": used,
    }
    assert path.stat().st_mode & 0o777 == 0o600
    before = path.read_bytes()
    first = code_sessions.load(folder)
    assert first == code_sessions.load(folder)
    assert first["expires_at"] == used + code_sessions.TTL_S
    assert path.read_bytes() == before  # reading does not consume/renew the bookmark


def test_expiry_exactly_six_hours(saved):
    folder, used = saved
    assert code_sessions.load(folder, now=used + code_sessions.TTL_S - 1)
    assert code_sessions.load(folder, now=used + code_sessions.TTL_S) is None
    assert not (folder / code_sessions.FILE).exists()
    code_sessions.save(folder, "claude", folder, "old", time.time() - code_sessions.TTL_S - 1)
    assert not (folder / code_sessions.FILE).exists()


def test_new_session_replaces_the_one_bookmark(saved):
    folder, _ = saved
    code_sessions.save(folder, "claude", folder, "session-two", time.time())
    assert code_sessions.load(folder)["session"] == "session-two"
    assert list(folder.glob("*session*")) == [folder / code_sessions.FILE]


@pytest.mark.parametrize("override", [
    {"backend": "unknown"}, {"session": ""}, {"session": 7}, {"project": "relative"},
    {"last_used": "yesterday"}, {"last_used": float("nan")}, {"last_used": True},
])
def test_invalid_bookmark_is_removed(saved, override):
    folder, _ = saved
    path = folder / code_sessions.FILE
    path.write_text(json.dumps({**json.loads(path.read_text()), **override}))
    assert code_sessions.load(folder) is None
    assert not path.exists()


def test_corrupt_bookmark_is_removed_without_touching_other_files(saved):
    folder, _ = saved
    personal = folder / "memory.enc"
    personal.write_bytes(b"unrelated existing memory")
    (folder / code_sessions.FILE).write_text("incomplete json")
    assert code_sessions.load(folder) is None
    assert personal.read_bytes() == b"unrelated existing memory"


def test_failed_write_preserves_previous_bookmark(saved, monkeypatch):
    folder, _ = saved
    path = folder / code_sessions.FILE
    before = path.read_bytes()
    def failed_replace(*args):
        raise OSError("disk error")
    monkeypatch.setattr(Path, "replace", failed_replace)
    with pytest.raises(OSError):
        code_sessions.save(folder, "claude", folder, "replacement", time.time())
    assert path.read_bytes() == before
    assert not list(folder.glob(f".{code_sessions.FILE}.*"))


class SessionAgent:
    status, error, approval = "ready", None, None

    def __init__(self):
        self.permission_mode = "default"
        self.session_id = self.resume = None

    def connect(self, project, resume=None):
        self.project, self.resume = Path(project), resume
        self.session_id = resume

    def activity(self, session):
        self.session_id = session
        self.on_session(session, time.time())

    def close(self): pass
    def interrupt(self): pass
    def wait_closed(self): return True


def make_engine(folder):
    return Engine(Config(data=folder), Memory(folder, Fernet.generate_key()), Mock(), Mock(), Mock())


def test_close_reopen_resume_and_start_new(saved, monkeypatch):
    folder, _ = saved
    monkeypatch.setattr("jackie.coding_agent.create_connector", lambda backend: SessionAgent())
    engine = make_engine(folder)
    engine.resume_last_code(expected_session="session-one")
    old = engine.coding_agent
    assert old.resume == "session-one"
    assert old.project == folder
    assert old.permission_mode == "default"
    old.activity("session-one")
    engine.close()
    # A fresh Jackie instance reads just the ID; no history is restored or sent.
    reopened = make_engine(folder)
    reopened.resume_last_code()
    assert reopened.coding_agent.resume == "session-one"
    assert reopened.history == []
    reopened.brain.reply.assert_not_called()
    reopened.leave_code()
    reopened.enter_code(folder)
    assert reopened.coding_agent.resume is None
    assert reopened.last_code_session()["session"] == "session-one"  # preserved until the new chat is used
    reopened.coding_agent.activity("session-two")
    old.activity("session-one")  # late callbacks from an old connector cannot overwrite the new one
    assert reopened.last_code_session()["session"] == "session-two"


def test_old_connector_callback_is_ignored(saved, monkeypatch):
    folder, _ = saved
    monkeypatch.setattr("jackie.coding_agent.create_connector", lambda backend: SessionAgent())
    engine = make_engine(folder)
    engine.enter_code(folder)
    old = engine.coding_agent
    old.activity("first")
    engine.leave_code()
    engine.enter_code(folder)
    engine.coding_agent.activity("second")
    old.activity("first")
    assert engine.last_code_session()["session"] == "second"


def test_resume_rechecks_expiry_when_dialog_is_open(saved, monkeypatch):
    folder, used = saved
    engine = make_engine(folder)
    load = code_sessions.load
    monkeypatch.setattr(code_sessions, "load", lambda folder: load(folder, now=used + code_sessions.TTL_S))
    with pytest.raises(ValueError, match="פג תוקף"):
        engine.resume_last_code(expected_session="session-one")
    assert not engine.code_mode


def test_replaced_session_or_missing_folder_is_not_silently_resumed(saved):
    folder, _ = saved
    engine = make_engine(folder)
    with pytest.raises(ValueError, match="הוחלף"):
        engine.resume_last_code(expected_session="different")
    code_sessions.save(folder, "claude", folder / "missing", "session-one", time.time())
    with pytest.raises(ValueError, match="existing project"):
        engine.resume_last_code()
    assert not engine.code_mode


def test_actual_connector_saves_id_and_passes_it_back_on_resume(tmp_path, monkeypatch):
    from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage, TextBlock
    from jackie.coding_agent import ClaudeConnector
    from jackie.speaker import SilentSpeaker

    class SDKClient:
        instances = []

        def __init__(self, options):
            self.options = options
            self.requests = []
            self.instances.append(self)

        async def connect(self): pass
        async def disconnect(self): pass
        async def interrupt(self): pass
        async def query(self, prompt):
            self.requests.extend([message async for message in prompt])
        async def receive_response(self):
            sid = self.options.resume or "saved-thread-id"
            yield SystemMessage(subtype="init", data={"session_id": sid})
            yield AssistantMessage(content=[TextBlock(text="קיבלתי.")], model="fake")
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=0,
                                is_error=False, num_turns=1, session_id=sid)

    def ready(agent):
        deadline = time.monotonic() + 3
        while agent.status == "connecting" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert agent.status == "ready", agent.error

    monkeypatch.setattr("jackie.coding_agent.create_connector", lambda backend: ClaudeConnector(client_factory=SDKClient))
    first = make_engine(tmp_path)
    first.speaker = SilentSpeaker()
    first.enter_code(tmp_path)
    try:
        ready(first.coding_agent)
        first.handle("first request")
        assert first.last_code_session()["session"] == "saved-thread-id"
    finally:
        first.close()
    reopened = make_engine(tmp_path)
    reopened.speaker = SilentSpeaker()
    reopened.resume_last_code()
    try:
        ready(reopened.coding_agent)
        assert SDKClient.instances[-1].options.resume == "saved-thread-id"
        assert SDKClient.instances[-1].options.permission_mode == "default"
        reopened.handle("follow up request")
        blocks = SDKClient.instances[-1].requests[0]["message"]["content"]
        assert blocks[-1] == {"type": "text", "text": "follow up request"}
        assert "first request" not in json.dumps(blocks)  # no copied conversation
        bookmark = json.loads((tmp_path / code_sessions.FILE).read_text())
        assert set(bookmark) == {"backend", "session", "project", "last_used"}
    finally:
        reopened.close()
