"""Replaceable coding-agent boundary. No OpenAI calls; SDK imports are lazy.

One owner task connects, queries, receives and disconnects the SDK client: its
anyio task group must never be entered/exited from different asyncio tasks.
The UI and voice worker communicate with that owner through thread-safe queues.
"""
import asyncio
import concurrent.futures
import json
import queue
import re
import shutil
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Protocol


@dataclass(frozen=True)
class AgentEvent:
    kind: str
    text: str = ""


@dataclass
class Approval:
    tool: str
    inputs: dict
    title: str = ""
    note: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    decided: threading.Event = field(default_factory=threading.Event)
    allowed: bool = False


class CodingAgent(Protocol):
    project: Path
    status: str
    error: str | None
    approval: Approval | None
    permission_mode: str
    on_session: Callable[[str, float], None] | None

    def connect(self, project: str | Path, resume: str | None = None) -> None: ...
    def set_auto(self, on: bool) -> concurrent.futures.Future: ...
    def send(self, text: str, attachments: list[dict], cancel: threading.Event) -> Iterator[AgentEvent]: ...
    def interrupt(self) -> None: ...
    def close(self) -> None: ...
    def decide(self, request_id: str, allow: bool) -> None: ...


def content_blocks(text: str, attachments: list[dict]) -> list[dict]:
    """Convert Jackie's existing attachment format without a second model."""
    blocks = [{"type": "text", "text": text}]
    for part in attachments:
        kind = part.get("type")
        if kind == "input_text":
            blocks.append({"type": "text", "text": part["text"]})
        elif kind in ("input_image", "input_file"):
            url = part["image_url"] if kind == "input_image" else part["file_data"]
            header, data = url.split(",", 1)
            if not header.startswith("data:") or not header.endswith(";base64"):
                raise ValueError("Only inline base64 attachments are supported")
            blocks.append({"type": "image" if kind == "input_image" else "document",
                           "source": {"type": "base64", "media_type": header[5:-7], "data": data}})
        else:
            raise ValueError(f"Unsupported attachment: {kind}")
    return blocks


HEBREW_REMINDER = (
    "הוראת ממשק קולי: כל תגובה, שאלה ועדכון למשתמש בעברית בלבד, גם כשהבקשה או הפרויקט באנגלית. "
    "כתוב משפטים מלאים וזורמים להקראה, שמחברים כמה רעיונות עם פסיקים ומילות קישור במקום הרבה משפטים קצרצרים; בלי קוד או פלט פקודות בתגובה המדוברת. שפת הקוד והקבצים לפי המשימה."
)


class SpokenStream:
    """Buffer top-level text deltas into sentences; never expose thinking/tool JSON.

    Keep the whole current text block to filter fenced code even when its fence
    is split across network chunks. Full AssistantMessages remain the log source.
    """
    def __init__(self):
        self.streamed = set()
        self.buffers, self.offsets = {}, {}
        self.completed = []

    def covers(self, text):
        return text in self.completed or text in self.buffers.values()

    def feed(self, event):
        kind = event.get("type")
        if kind == "message_start":
            self.streamed.clear()
            self.buffers.clear()
            self.offsets.clear()
            self.completed.clear()
            return []
        index = event.get("index", 0)
        if kind == "content_block_start":
            block = event.get("content_block", {})
            if block.get("type") != "text":
                return []
            self.buffers[index], self.offsets[index] = block.get("text", ""), 0
            self.streamed.add(index)
        elif kind == "content_block_delta":
            delta = event.get("delta", {})
            if delta.get("type") != "text_delta":
                return []
            self.buffers[index] = self.buffers.get(index, "") + delta.get("text", "")
            self.offsets.setdefault(index, 0)
            self.streamed.add(index)
        elif kind != "content_block_stop" or index not in self.buffers:
            return []
        visible = re.sub(r"```.*?(?:```|\Z)", "", self.buffers[index], flags=re.S)
        visible = re.sub(r"`{1,2}$", "", visible)
        offset = self.offsets[index]
        pending, out = visible[offset:], []
        while match := re.search(r"(?<=[.!?…])\s+|\n+", pending):
            sentence = pending[:match.start()].strip()
            if sentence:
                out.append(sentence)
            offset += match.end()
            pending = pending[match.end():]
        self.offsets[index] = offset
        if kind == "content_block_stop":
            if pending.strip():
                out.append(pending.strip())
            self.completed.append(self.buffers.pop(index))
            self.offsets.pop(index, None)
        return out


class ClaudeConnector:
    name = "Claude Code"
    approval_timeout = 120.0

    def __init__(self, client_factory=None):
        self.project = Path.cwd()
        self.status, self.error, self.approval = "disconnected", None, None
        self.session_id = None
        self.permission_mode = "default"  # every new session starts with prompts
        self.log = deque(maxlen=300)  # in-memory details, never spoken or written to disk by Jackie
        self._factory = client_factory
        self._commands = queue.Queue()
        self._lock = threading.RLock()
        self._closing, self._interrupted = threading.Event(), threading.Event()
        self._thread = self._loop = self._client = self._owner_task = None
        self._active = False
        self._resume = None
        self.on_session = None
        self.last_activity_at = None

    def _session_activity(self, session=None):
        previous = self.session_id
        if isinstance(session, str) and session:
            self.session_id = session
        self.last_activity_at = time.time()
        if self.session_id != previous:
            self._save_session()  # capture the ID as soon as Claude supplies it

    def _save_session(self):
        if self.on_session and self.session_id and self.last_activity_at is not None:
            try:
                self.on_session(self.session_id, self.last_activity_at)
            except Exception as exc:
                # Persistence failure must not terminate coding work or approvals.
                self.log.append(f"Could not save session bookmark: {type(exc).__name__}: {exc}")

    def connect(self, project, resume=None):
        folder = Path(project).expanduser().resolve()
        if not folder.is_dir():
            raise ValueError("Choose an existing project folder")
        with self._lock:
            if self._thread is not None:
                raise RuntimeError("Create a new connector for a new session")
            self.project, self.status = folder, "connecting"
            self._resume = self.session_id = resume
            self._thread = threading.Thread(target=self._run, name="jackie-claude", daemon=True)
            self._thread.start()

    def _run(self):
        try:
            asyncio.run(self._owner())
        except asyncio.CancelledError:
            if not self._closing.is_set():
                self.error, self.status = "Agent owner cancelled unexpectedly", "error"
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            self.error = f"Could not resume session. No new session was started. {detail}" if self._resume else detail
            self.log.append(self.error)
            self.status = "error"
        finally:
            if self.status != "error":
                self.status = "disconnected"

    async def _permission(self, tool, inputs, context):
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

        note = ""
        if getattr(context, "auto_mode_unchecked", False):
            reason = getattr(context, "decision_reason", None) or ""
            note = f"Auto mode's safety check did not run for this action. {reason}".strip()
        request = Approval(tool, inputs, getattr(context, "title", None) or tool, note)
        # Parallel tools serialize their prompts, rather than overwriting an unanswered request.
        deadline = time.monotonic() + self.approval_timeout
        while self.approval is not None and not self._closing.is_set() and not self._interrupted.is_set():
            if time.monotonic() >= deadline:
                return PermissionResultDeny(message="Approval timed out")
            await asyncio.sleep(0.05)
        if self._closing.is_set() or self._interrupted.is_set():
            return PermissionResultDeny(message="Session stopped")
        self.approval, self.status = request, "approval"
        try:
            while not request.decided.is_set():
                if self._closing.is_set() or self._interrupted.is_set() or time.monotonic() >= deadline:
                    break
                await asyncio.sleep(0.05)
            if request.decided.is_set() and request.allowed and not self._closing.is_set() and not self._interrupted.is_set():
                return PermissionResultAllow(updated_input=inputs)
            return PermissionResultDeny(message="Not approved by the user")
        finally:
            if self.approval is request:
                self.approval = None
            if not self._closing.is_set():
                self.status = "working"

    def set_auto(self, on):
        """Switch between default prompts and auto mode (a classifier approves or denies
        each tool call). Returns a Future resolving to the mode Claude reports in effect."""
        mode = "auto" if on else "default"
        with self._lock:
            if self._closing.is_set() or self.status not in ("ready", "working", "approval") \
                    or not self._loop or not self._loop.is_running():
                raise RuntimeError(f"Claude is {self.status}")
            return asyncio.run_coroutine_threadsafe(self._set_mode(mode), self._loop)

    async def _set_mode(self, mode):
        try:
            result = await self._client.set_permission_mode(mode)
        except Exception as exc:
            self.log.append(f"Permission mode {mode} refused: {type(exc).__name__}: {exc}")
            raise
        actual = result.get("mode") if isinstance(result, dict) else None
        self.permission_mode = actual or mode  # None: Claude did not report it, assume the request held
        self.log.append(f"Permission mode: {self.permission_mode}" + ("" if actual else " (not confirmed by Claude)"))
        return self.permission_mode

    def decide(self, request_id, allow):
        with self._lock:
            request = self.approval
            if request and request.id == request_id and not request.decided.is_set():
                request.allowed = bool(allow)
                request.decided.set()

    async def _owner(self):
        from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
                                      ResultMessage, StreamEvent, SystemMessage, TextBlock, ToolUseBlock)

        self._loop = asyncio.get_running_loop()
        self._owner_task = asyncio.current_task()
        if self._closing.is_set():
            return
        prompt = (Path(__file__).resolve().parent.parent / "content" / "coding-personality.md").read_text()
        options = ClaudeAgentOptions(
            cwd=str(self.project), cli_path=shutil.which("claude"),
            system_prompt={"type": "preset", "preset": "claude_code", "append": prompt},
            permission_mode="default", can_use_tool=self._permission,
            # Clarifications are spoken and answered in the next voice turn,
            # not through a terminal-only multiple-choice widget.
            disallowed_tools=["AskUserQuestion"],
            setting_sources=[], strict_mcp_config=True, include_partial_messages=True,
            # Large CLI tool-result frames can exceed the SDK's 1 MiB default.
            max_buffer_size=16 * 1024 * 1024,
            stderr=lambda line: self.log.append(line.rstrip()),
            resume=self._resume,
        )
        client = self._client = (self._factory or ClaudeSDKClient)(options=options)
        try:
            await client.connect()  # resume failures are visible; never silently start a fresh conversation
            self.status = "ready"
            while not self._closing.is_set():
                try:
                    command = self._commands.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.05)
                    continue
                if command is None:
                    break
                text, attachments, events = command
                if self._interrupted.is_set() or self._closing.is_set():
                    with self._lock:
                        self._active = False
                    events.put(None)
                    continue
                self.status = "working"
                try:
                    async def prompt_stream():
                        blocks = [{"type": "text", "text": HEBREW_REMINDER}, *content_blocks(text, attachments)]
                        yield {"type": "user", "message": {"role": "user", "content": blocks}}
                    speech = SpokenStream()
                    self.log.append(f"You: {text}")
                    self._session_activity()
                    self._save_session()
                    await client.query(prompt_stream())
                    async for message in client.receive_response():
                        if not getattr(message, "parent_tool_use_id", None):
                            session = getattr(message, "session_id", None)
                            if isinstance(message, SystemMessage) and message.subtype == "init":
                                session = message.data.get("session_id")
                            self._session_activity(session)
                        if isinstance(message, StreamEvent) and not message.parent_tool_use_id:
                            for sentence in speech.feed(message.event):
                                events.put(AgentEvent("text", sentence))
                        elif isinstance(message, AssistantMessage) and not message.parent_tool_use_id:
                            if message.error:
                                events.put(AgentEvent("error", str(message.error)))
                            for block in message.content:
                                if isinstance(block, TextBlock):
                                    self.log.append(f"Jackie: {block.text}")
                                    if not speech.covers(block.text):
                                        events.put(AgentEvent("text", block.text))
                                elif isinstance(block, ToolUseBlock):
                                    self.log.append(f"Tool: {block.name}\n{json.dumps(block.input, ensure_ascii=False, indent=2)}")
                                    events.put(AgentEvent("tool", block.name))
                        elif isinstance(message, ResultMessage):
                            self.session_id = message.session_id
                            if message.is_error:
                                detail = "; ".join(message.errors or []) or message.subtype
                                events.put(AgentEvent("error", detail))
                                self.log.append(f"Error: {detail}")
                    self.status = "ready"
                except Exception as exc:
                    self.error = f"{type(exc).__name__}: {exc}"
                    self.status = "error"
                    events.put(AgentEvent("error", self.error))
                    break  # a failed transport must not be silently reused
                finally:
                    self._save_session()
                    with self._lock:
                        self._active = False
                    events.put(None)
        finally:
            await client.disconnect()
            self._client = None

    def send(self, text, attachments, cancel):
        with self._lock:
            if self.status != "ready" or self._active or self._closing.is_set():
                raise RuntimeError(self.error or f"Claude is {self.status}")
            self._active = True
            self._interrupted.clear()
            events = queue.Queue()
            self._commands.put((text, attachments, events))
        next_cue = time.monotonic() + 15
        try:
            while True:
                if cancel.is_set() or self._closing.is_set():
                    self.interrupt()
                    return
                try:
                    event = events.get(timeout=0.1)
                except queue.Empty:
                    if self._thread is None or not self._thread.is_alive():
                        raise RuntimeError(self.error or "Claude disconnected")
                    if time.monotonic() >= next_cue and self.status == "working":
                        yield AgentEvent("waiting")
                        next_cue = time.monotonic() + 30
                    continue
                if event is None:
                    return
                next_cue = time.monotonic() + 15
                yield event
        finally:
            if self._active:
                self.interrupt()

    async def _interrupt(self):
        try:
            if self._client:
                await self._client.interrupt()
        except Exception as exc:
            self.log.append(f"Interrupt: {type(exc).__name__}")

    def interrupt(self):
        self._interrupted.set()
        request = self.approval
        if request:
            self.decide(request.id, False)
        if self._active and self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._interrupt(), self._loop)

    def _abort_if_closing(self):
        # A tool/transport may never deliver its final result after interrupt.
        # Cancel the owner, whose finally disconnects the CLI in that same task.
        if self._closing.is_set() and self._owner_task and not self._owner_task.done():
            self._owner_task.cancel()

    def close(self):
        if self._closing.is_set():
            return
        self._closing.set()
        self.interrupt()
        self._commands.put(None)
        self.status = "closing" if self._thread and self._thread.is_alive() else "disconnected"
        if self._loop and self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(lambda: self._loop.call_later(2, self._abort_if_closing))
            except RuntimeError:
                pass  # loop finished between the status check and scheduling

    def wait_closed(self, timeout=12):
        if self._thread:
            self._thread.join(timeout)
        return self._thread is None or not self._thread.is_alive()


CONNECTORS = {"claude": ClaudeConnector}


def create_connector(backend="claude") -> CodingAgent:
    try:
        return CONNECTORS[backend]()
    except KeyError:
        raise ValueError(f"Unknown coding backend: {backend}") from None
