"""Coding mode tests: no model calls, microphone, voice API or filesystem edits by Claude."""
import asyncio
import importlib.util
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from jackie.coding_agent import AgentEvent, ClaudeConnector, HEBREW_REMINDER, SpokenStream, content_blocks, create_connector
from jackie.config import Config
from jackie.engine import Engine


def until(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail("Timed out waiting for agent")
        time.sleep(0.01)


class FakeClient:
    instances = []
    require_permission = False
    hang = False
    fail_connect = False
    fail_query = False

    def __init__(self, options):
        self.options, self.queries = options, []
        self.connected_task = None
        self.interrupted = False
        self.closed = False
        self.decision = None
        self.instances.append(self)

    async def connect(self):
        self.connected_task = asyncio.current_task()
        if self.fail_connect:
            raise RuntimeError("not logged in")

    async def query(self, prompt):
        assert asyncio.current_task() is self.connected_task
        if self.fail_query:
            raise RuntimeError("transport lost")
        self.queries.append([message async for message in prompt])
        self.interrupted = False

    async def receive_response(self):
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolPermissionContext, ToolUseBlock
        assert asyncio.current_task() is self.connected_task
        if self.require_permission:
            self.decision = await self.options.can_use_tool("Bash", {"command": "pytest -q"}, ToolPermissionContext())
        while self.hang and not self.interrupted:
            await asyncio.sleep(0.01)
        yield AssistantMessage(content=[ToolUseBlock(id="t", name="Read", input={"file_path": "README.md"})], model="fake")
        yield AssistantMessage(content=[TextBlock(text="בדקתי את הפרויקט.")], model="fake")
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=0, is_error=False,
                            num_turns=1, session_id="test-session")

    async def interrupt(self):
        self.interrupted = True

    refuse_mode = False

    async def set_permission_mode(self, mode):
        if self.refuse_mode:
            raise RuntimeError("auto mode unavailable")
        self.modes = getattr(self, "modes", []) + [mode]
        return {"mode": mode}

    async def disconnect(self):
        assert asyncio.current_task() is self.connected_task
        self.closed = True


def test_auto_mode_toggle(connector):
    assert connector.permission_mode == "default"
    assert connector.set_auto(True).result(3) == "auto"
    assert connector.permission_mode == "auto"
    assert connector.set_auto(False).result(3) == "default"
    assert FakeClient.instances[0].modes == ["auto", "default"]
    assert FakeClient.instances[0].options.permission_mode == "default"  # sessions always start asking


def test_auto_mode_refused_stays_default(connector):
    FakeClient.refuse_mode = True
    try:
        with pytest.raises(RuntimeError):
            connector.set_auto(True).result(3)
    finally:
        FakeClient.refuse_mode = False
    assert connector.permission_mode == "default"
    assert any("refused" in line for line in connector.log)


def test_auto_mode_unavailable_when_disconnected():
    with pytest.raises(RuntimeError):
        ClaudeConnector(client_factory=FakeClient).set_auto(True)


def test_unchecked_auto_action_is_flagged(connector):
    from claude_agent_sdk import ToolPermissionContext
    context = ToolPermissionContext(auto_mode_unchecked=True, decision_reason="Classifier unavailable")
    worker = threading.Thread(target=lambda: asyncio.run(connector._permission("Bash", {"command": "ls"}, context)))
    worker.start()
    until(lambda: connector.approval is not None)
    assert "did not run" in connector.approval.note and "Classifier unavailable" in connector.approval.note
    connector.decide(connector.approval.id, False)
    worker.join(3)


@pytest.fixture
def connector(tmp_path):
    FakeClient.instances.clear()
    FakeClient.require_permission = FakeClient.hang = FakeClient.fail_connect = FakeClient.fail_query = False
    agent = ClaudeConnector(client_factory=FakeClient)
    agent.connect(tmp_path)
    until(lambda: agent.status in ("ready", "error"))
    assert agent.status == "ready", agent.error
    yield agent
    agent.close()
    assert agent.wait_closed(), "Agent owner thread leaked"


def test_persistent_session_and_owner_task(connector):
    agent = connector
    for question in ("explain", "and the tests?"):
        events = list(agent.send(question, [], threading.Event()))
        assert [e.kind for e in events] == ["tool", "text"]
    client = FakeClient.instances[0]
    assert len(FakeClient.instances) == 1
    assert len(client.queries) == 2
    assert client.options.cwd == str(agent.project)
    assert client.options.permission_mode == "default"
    assert client.options.allowed_tools == []
    assert client.options.setting_sources == []
    assert client.options.strict_mcp_config
    assert client.options.include_partial_messages
    assert client.options.max_buffer_size == 16 * 1024 * 1024
    assert "עברית בלבד" in client.options.system_prompt["append"]
    for query in client.queries:
        assert query[0]["message"]["content"][0]["text"] == HEBREW_REMINDER
    assert agent.session_id == "test-session"
    agent.close()
    assert agent.wait_closed()
    assert client.closed


@pytest.mark.parametrize("allow", [True, False])
def test_explicit_approval(connector, allow):
    FakeClient.require_permission = True
    events = []
    worker = threading.Thread(target=lambda: events.extend(connector.send("run tests", [], threading.Event())))
    worker.start()
    until(lambda: connector.approval is not None)
    request = connector.approval
    assert request.inputs == {"command": "pytest -q"}
    connector.decide("stale-request", True)
    assert not request.decided.is_set()
    connector.decide(request.id, allow)
    worker.join(3)
    assert not worker.is_alive()
    assert FakeClient.instances[0].decision.behavior == ("allow" if allow else "deny")


def test_approval_times_out_denied(connector):
    connector.approval_timeout = 0.05
    FakeClient.require_permission = True
    list(connector.send("run tests", [], threading.Event()))
    assert FakeClient.instances[0].decision.behavior == "deny"


def test_stop_denies_pending_permission(connector):
    FakeClient.require_permission = True
    worker = threading.Thread(target=lambda: list(connector.send("test", [], threading.Event())))
    worker.start()
    until(lambda: connector.approval is not None)
    connector.interrupt()
    worker.join(3)
    assert not worker.is_alive()
    assert FakeClient.instances[0].decision.behavior == "deny"


def test_cancel_interrupts_and_keeps_session(connector):
    FakeClient.hang = True
    cancel = threading.Event()
    worker = threading.Thread(target=lambda: list(connector.send("work", [], cancel)))
    worker.start()
    until(lambda: bool(FakeClient.instances[0].queries))
    cancel.set()
    worker.join(3)
    assert not worker.is_alive()
    until(lambda: connector.status == "ready")
    assert FakeClient.instances[0].interrupted
    FakeClient.hang = False
    assert list(connector.send("follow up", [], threading.Event()))


def test_end_stops_running_task(connector):
    FakeClient.hang = True
    worker = threading.Thread(target=lambda: list(connector.send("work", [], threading.Event())))
    worker.start()
    until(lambda: bool(FakeClient.instances[0].queries))
    connector.close()
    worker.join(3)
    assert not worker.is_alive()
    assert connector.wait_closed()
    assert FakeClient.instances[0].closed


def test_transport_error_is_visible_and_not_reused(connector):
    FakeClient.fail_query = True
    events = list(connector.send("work", [], threading.Event()))
    assert events[0].kind == "error"
    until(lambda: connector.status == "error")
    with pytest.raises(RuntimeError, match="transport lost"):
        list(connector.send("again", [], threading.Event()))


def test_connection_failure_and_invalid_folder(tmp_path):
    agent = ClaudeConnector(client_factory=FakeClient)
    with pytest.raises(ValueError):
        agent.connect(tmp_path / "missing")
    FakeClient.fail_connect = True
    try:
        agent.connect(tmp_path)
        until(lambda: agent.status == "error")
        assert "not logged in" in agent.error
        assert agent.wait_closed()
    finally:
        FakeClient.fail_connect = False
        agent.close()
    with pytest.raises(ValueError, match="Unknown"):
        create_connector("unsupported")


def test_force_close_when_agent_ignores_interrupt(tmp_path):
    class StuckClient(FakeClient):
        fail_query = fail_connect = False

        async def receive_response(self):
            while True:
                await asyncio.sleep(0.01)
            yield  # make this an async iterator

    agent = ClaudeConnector(client_factory=StuckClient)
    agent.connect(tmp_path)
    until(lambda: agent.status == "ready")
    worker = threading.Thread(target=lambda: list(agent.send("work", [], threading.Event())))
    worker.start()
    until(lambda: agent.status == "working")
    agent.close()
    worker.join(3)
    assert not worker.is_alive()
    assert agent.wait_closed(5)
    assert agent.status == "disconnected"


def test_close_immediately_after_start(tmp_path):
    agent = ClaudeConnector(client_factory=FakeClient)
    agent.connect(tmp_path)
    agent.close()
    assert agent.wait_closed(5)
    assert agent.status == "disconnected"


def test_attachment_conversion():
    parts = content_blocks("look", [
        {"type": "input_image", "image_url": "data:image/jpeg;base64,YQ=="},
        {"type": "input_file", "file_data": "data:application/pdf;base64,Yg==", "filename": "a.pdf"},
        {"type": "input_text", "text": "hello"},
    ])
    assert [p["type"] for p in parts] == ["text", "image", "document", "text"]
    assert parts[1]["source"]["media_type"] == "image/jpeg"
    assert parts[2]["source"]["media_type"] == "application/pdf"
    with pytest.raises(ValueError):
        content_blocks("look", [{"type": "input_image", "image_url": "https://example.com/a.jpg"}])


class Voice:
    def __init__(self):
        self.lines, self.cues = [], []
        self.first_audio = None
        self.usd = 0
        self.last_error = None
        self.on_answer = None

    def begin(self): pass
    def filler(self, text):
        self.cues.append(text)
        return True
    def mute(self): self.muted = True
    def wait(self, cancel): pass
    def say(self, text, cancel, fixed=False):
        if self.on_answer:
            self.on_answer()
        if not cancel.is_set():
            self.lines.append(text)


class DummyAgent:
    status, error, session_id, approval = "ready", None, None, None

    def __init__(self):
        self.calls = []
        self.stopped = self.closed = False

    def send(self, text, attachments, cancel):
        self.calls.append((text, attachments))
        yield AgentEvent("text", "בדקתי.\n```python\nsecret_code()\n```\nהכול מוכן.")

    def connect(self, project): self.project = Path(project)
    def interrupt(self): self.stopped = True
    def close(self): self.closed = True
    def wait_closed(self): return True


@pytest.fixture
def engine(tmp_path):
    cfg = Config(data=tmp_path)
    e = Engine(cfg, Mock(), Mock(), Voice(), Mock())
    e.metrics.today_usd.return_value = 0
    e.code_mode = True
    e.coding_agent = DummyAgent()
    return e


def test_code_mode_bypasses_brain_reflexes_and_memory(engine):
    engine.history = [{"role": "user", "content": "private normal conversation"}]
    engine.handle("תזכור לתקן את הבאג")
    assert engine.coding_agent.calls[0][0] == "תזכור לתקן את הבאג"
    engine.brain.reply.assert_not_called()
    assert engine.memory.mock_calls == []
    assert engine.history == [{"role": "user", "content": "private normal conversation"}]
    assert "secret_code" not in " ".join(engine.speaker.lines)
    assert engine.metrics.log.call_args.kwargs["route"] == "code"
    assert not engine.busy
    assert engine.speaker.cues  # pre-recorded acknowledgment before agent output


def test_code_mode_screenshot_is_forwarded_once(engine):
    engine.look(b"jpeg")
    engine.handle("look here")
    engine.handle("and now?")
    assert engine.coding_agent.calls[0][1][0]["type"] == "input_image"
    assert engine.coding_agent.calls[1][1] == []


def test_disconnected_code_never_falls_back(engine):
    engine.coding_agent.status = "error"
    engine.handle("fix this")
    engine.brain.reply.assert_not_called()
    assert engine.coding_agent.calls == []
    assert engine.speaker.lines


def test_code_mute_and_stop_are_different(engine):
    engine.state = "thinking"
    engine.button()
    assert engine.code_voice_cancel.is_set()
    assert engine.speaker.muted
    assert not engine.cancel.is_set()
    assert not engine.coding_agent.stopped
    engine.stop_code_task()
    assert engine.cancel.is_set()
    assert engine.coding_agent.stopped


def test_end_session_preserves_normal_history_and_releases_agent(engine):
    engine.history = [{"role": "user", "content": "hello"}]
    engine.seen = [{"type": "input_text", "text": "coding attachment"}]
    engine.leave_code()
    assert not engine.code_mode
    assert engine.coding_agent.closed
    assert engine.seen is None
    assert engine.history[0]["content"] == "hello"


def test_enter_mode_connects_without_sending_and_clears_pending_attachment(engine, tmp_path, monkeypatch):
    engine.code_mode = False
    engine.seen = [{"type": "input_text", "text": "private normal attachment"}]
    agent = DummyAgent()
    monkeypatch.setattr("jackie.coding_agent.create_connector", lambda backend: agent)
    engine.enter_code(tmp_path)
    assert engine.code_mode
    assert engine.coding_agent is agent
    assert agent.project == tmp_path
    assert agent.calls == []
    assert engine.seen is None
    engine.brain.reply.assert_not_called()
    engine.close()
    assert agent.closed


def test_cannot_switch_while_busy(engine):
    engine.busy = True
    with pytest.raises(RuntimeError):
        engine.leave_code()
    assert engine.code_mode


def test_code_guest_does_not_send_project_data(engine):
    engine.guests = True
    engine.handle("show project")
    assert engine.coding_agent.calls == []
    engine.brain.reply.assert_not_called()


def test_all_developer_poses_exist():
    from jackie.sprite import ART
    spec = importlib.util.spec_from_file_location("draw_jackie", ART / "draw_jackie.py")
    art = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(art)
    for name in art.POSES:
        assert (ART / "code" / f"{name}.png").is_file()
    svg = art.svg("idle", developer=True)
    assert "&lt;/&gt;" in svg
    assert "#233647" in svg


def test_spoken_stream_filters_thinking_and_split_code_fences():
    speech = SpokenStream()
    assert speech.feed({"type": "content_block_delta", "index": 0,
                        "delta": {"type": "thinking_delta", "thinking": "not speech"}}) == []
    assert speech.feed({"type": "content_block_start", "index": 1,
                        "content_block": {"type": "text", "text": ""}}) == []
    def delta(text):
        return speech.feed({"type": "content_block_delta", "index": 1,
                            "delta": {"type": "text_delta", "text": text}})
    assert delta("שלום. ") == ["שלום."]
    assert delta("``") == []
    assert delta("`python\nsecret_code()\n") == []
    assert delta("```מוכן. ") == ["מוכן."]
    assert speech.feed({"type": "content_block_stop", "index": 1}) == []
    assert speech.covers("שלום. ```python\nsecret_code()\n```מוכן. ")
    speech.feed({"type": "message_start"})
    assert not speech.completed


def test_speaks_before_full_message_without_duplicates(tmp_path):
    from claude_agent_sdk import AssistantMessage, ResultMessage, StreamEvent, TextBlock
    finish = threading.Event()

    class StreamingClient(FakeClient):
        fail_query = fail_connect = False

        async def receive_response(self):
            events = [
                {"type": "message_start"},
                {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
                {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "בודק. "}},
            ]
            for event in events:
                yield StreamEvent(uuid="test", session_id="test", event=event)
            while not finish.is_set():
                await asyncio.sleep(0.01)
            yield StreamEvent(uuid="test", session_id="test", event={"type": "content_block_delta", "index": 1,
                              "delta": {"type": "text_delta", "text": "מוכן."}})
            yield StreamEvent(uuid="test", session_id="test", event={"type": "content_block_stop", "index": 1})
            yield AssistantMessage(content=[TextBlock(text="בודק. מוכן.")], model="fake")
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=0, is_error=False,
                                num_turns=1, session_id="test")

    agent = ClaudeConnector(client_factory=StreamingClient)
    agent.connect(tmp_path)
    until(lambda: agent.status == "ready")
    try:
        stream = agent.send("test", [], threading.Event())
        first = next(stream)
        assert first == AgentEvent("text", "בודק.")
        assert not finish.is_set()  # the response is still in flight
        finish.set()
        assert list(stream) == [AgentEvent("text", "מוכן.")]
    finally:
        finish.set()
        agent.close()
        assert agent.wait_closed()


def test_long_wait_cue_is_bounded_and_respects_mute(engine):
    class WaitingAgent(DummyAgent):
        def send(self, text, attachments, cancel):
            assert engine.speaker.cues  # acknowledgment happens before dispatch
            for _ in range(3):
                yield AgentEvent("waiting")
            engine.mute_code_voice()
            yield AgentEvent("waiting")
            yield AgentEvent("text", "מוכן.")
    engine.coding_agent = WaitingAgent()
    engine.handle("test")
    assert len(engine.speaker.cues) == 2  # initial cue plus at most one reminder
    assert engine.speaker.lines == []  # muting never unmutes itself mid-task


def test_restart_keeps_history_and_resumes_code_session(tmp_path, monkeypatch):
    from jackie import coding_agent
    from jackie.memory import Memory

    class ResumingAgent(DummyAgent):
        def connect(self, project, resume=None):
            self.project, self.session_id = Path(project), resume

    monkeypatch.setitem(coding_agent.CONNECTORS, "claude", ResumingAgent)
    cfg = Config(data=tmp_path)
    key = __import__("cryptography.fernet", fromlist=["Fernet"]).Fernet.generate_key()
    before = Engine(cfg, Memory(tmp_path, key), Mock(), Voice(), Mock())
    before.history = [{"role": "user", "content": "שלום"}]
    before.code_mode, before.coding_agent = True, ResumingAgent()
    before.coding_agent.connect(tmp_path, "sess-1")
    before.save_for_restart()
    assert before.restart_requested
    assert b"\xd7\xa9" not in (tmp_path / "restart.enc").read_bytes()  # מוצפן, לא טקסט גלוי

    after = Engine(cfg, Memory(tmp_path, key), Mock(), Voice(), Mock())
    assert after.restore()
    assert after.history == [{"role": "user", "content": "שלום"}]
    assert after.code_mode and after.coding_agent.session_id == "sess-1"
    assert not (tmp_path / "restart.enc").exists()  # נקרא פעם אחת בלבד
    assert not Engine(cfg, Memory(tmp_path, key), Mock(), Voice(), Mock()).restore()


def test_stale_restart_state_is_ignored(tmp_path):
    from cryptography.fernet import Fernet
    from jackie.memory import Memory

    memory = Memory(tmp_path, Fernet.generate_key())
    memory.seal(tmp_path / "restart.enc", {"history": []})
    assert memory.unseal(tmp_path / "restart.enc", ttl=-1) is None
    assert not (tmp_path / "restart.enc").exists()


def test_connector_passes_resume_to_claude(tmp_path):
    FakeClient.instances.clear()
    FakeClient.require_permission = FakeClient.hang = FakeClient.fail_query = False
    FakeClient.fail_connect = False
    agent = ClaudeConnector(client_factory=FakeClient)
    agent.connect(tmp_path, resume="sess-9")
    until(lambda: agent.status in ("ready", "error"))
    assert FakeClient.instances[-1].options.resume == "sess-9"
    agent.close()
    assert agent.wait_closed()
