"""שכבת הקול. להחלפת ספק: מחלקה עם id, last_usd ו-stream(text) שמחזירה PCM 16 ביט, 24kHz, מונו."""
import base64
import hashlib
import json
import subprocess
import tempfile
import threading
import time
import wave
from collections.abc import Iterator
from pathlib import Path

from .config import CONTENT, VOICE_MODEL

RATE = 24000
AUDIO_TOKENS_PER_SEC = 20
STYLE = (
    "You are a voice actor reading lines in Israeli Hebrew. Each message is JSON; say response_text aloud word for word, "
    "and nothing else. Never answer it, translate it or add to it. Native Israeli accent, casual street Hebrew. "
    "Character: a dry, sarcastic but warm male friend in the passenger seat. Relaxed, slightly quick, deadpan, never a radio announcer. "
    "Stop the moment the last word ends: no extra syllables, sounds, breaths or mumbling after it."
)


def _line(text: str) -> str:
    """נקודה או פסיק בסוף גורמים למודל למלמל אחרי המילה האחרונה. שאלה וקריאה נשארות בשביל האינטונציה."""
    return text.strip().rstrip(" .,;:…-–—").strip() or text.strip()


class VoiceError(Exception):
    """code הוא קוד של הספק, למשל model_not_found."""

    def __init__(self, code: str | None):
        super().__init__(code or "unknown")


def _translate(e: Exception) -> Exception:
    """שגיאת חיבור של OpenAI מגיעה כסיבת סגירה, כמו invalid_request_error.model_not_found."""
    close = getattr(e, "rcvd", None)
    return VoiceError(close.reason.rsplit(".", 1)[-1]) if close and close.reason else e


class OpenAIVoice:
    """מודל Realtime שמקריא. נבחר כי מודלי ההקראה הרגילים של OpenAI נסגרים ב-6.1.2027."""

    free = False

    def __init__(self, cfg, metrics):
        self.cfg, self.metrics = cfg, metrics
        self.id = f"openai-{VOICE_MODEL}-{cfg.voice_name}"
        self.last_usd = 0.0
        self.ws = None
        self.lock = threading.Lock()
        self.failed: tuple[float, Exception] | None = None

    def _connect(self):
        from websockets.sync.client import connect

        ws = connect(f"wss://api.openai.com/v1/realtime?model={VOICE_MODEL}",
                     additional_headers={"Authorization": f"Bearer {self.cfg.api_key}"},
                     open_timeout=8, max_size=None, legacy=True)
        ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "instructions": STYLE, "output_modalities": ["audio"],
            "reasoning": {"effort": "minimal"},
            "audio": {"input": {"turn_detection": None},
                      "output": {"format": {"type": "audio/pcm", "rate": RATE}, "voice": self.cfg.voice_name}},
        }}))
        while True:
            ev = json.loads(ws.recv(timeout=8))
            if ev["type"] == "error":
                ws.close()
                raise VoiceError(ev["error"].get("code"))
            if ev["type"] == "session.updated":
                return ws

    def warm(self) -> None:
        from websockets.protocol import State

        with self.lock:
            if self.ws is not None and self.ws.state is State.OPEN:
                return
            if self.failed and time.monotonic() - self.failed[0] < 2:
                raise self.failed[1]  # חוט אחר ניסה ממש עכשיו ונכשל. לא מחכים שוב
            try:
                self.ws, self.failed = self._connect(), None
            except Exception as e:
                self.ws, self.failed = None, (time.monotonic(), _translate(e))
                raise self.failed[1]

    def close(self) -> None:
        if self.ws is not None:
            self.ws.close()
            self.ws = None

    def stream(self, text: str) -> Iterator[bytes]:
        self.last_usd = 0.0
        reused = self.ws is not None
        got, finished = 0, False
        try:
            while True:
                try:
                    self.warm()
                    for pcm in self._say(text):
                        got += len(pcm)
                        yield pcm
                    finished = True
                    return
                except Exception as e:
                    self.close()
                    if got or not reused:
                        raise _translate(e)
                    reused = False  # החיבור הישן נסגר בינתיים. מנסים פעם אחת עם חדש
        finally:
            if not finished:  # הופסק באמצע: סוגרים, ומעריכים עלות לפי מה שהתקבל
                self.close()
                self.last_usd = self.metrics.voice_cost(VOICE_MODEL, {"output_token_details": {
                    "audio_tokens": got / 2 / RATE * AUDIO_TOKENS_PER_SEC}})

    def _say(self, text: str) -> Iterator[bytes]:
        payload = json.dumps({"response_text": _line(text), "require_repeat_verbatim": True}, ensure_ascii=False)
        self.ws.send(json.dumps({"type": "response.create", "response": {
            "conversation": "none", "output_modalities": ["audio"],
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": payload}]}],
        }}))
        while True:
            ev = json.loads(self.ws.recv(timeout=10))
            if ev["type"] == "response.output_audio.delta":
                yield base64.b64decode(ev["delta"])
            elif ev["type"] == "error":
                raise VoiceError(ev["error"].get("code"))
            elif ev["type"] == "response.done":
                self.last_usd = self.metrics.voice_cost(VOICE_MODEL, ev["response"].get("usage") or {})
                if ev["response"].get("status") not in ("completed", None):
                    raise VoiceError("response_" + ev["response"]["status"])
                return


class MacVoice:
    """כרמית, הקול העברי שבא עם המק. חינם ועובד בלי אינטרנט."""

    id = "mac-carmit"
    free = True
    last_usd = 0.0

    def stream(self, text: str) -> Iterator[bytes]:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "say.wav"
            subprocess.run(["say", "-v", "Carmit", "-o", str(path), "--file-format=WAVE",
                            f"--data-format=LEI16@{RATE}", "--", text], check=True, capture_output=True, timeout=20)
            with wave.open(str(path)) as w:
                pcm = w.readframes(w.getnframes())
        yield from (pcm[i:i + 9600] for i in range(0, len(pcm), 9600))

    def warm(self) -> None: ...
    def close(self) -> None: ...


RECORDED = CONTENT / "recorded"  # צלילים מוקלטים לקול המובנה, במקום שהמודל ינסה לומר "הממ"


class Cache:
    """רפלקסים מוקלטים. כל משפט מוקלט פעם אחת לכל קול, ומשם הוא מיידי ובחינם."""

    def __init__(self, folder: Path):
        self.folder = folder / "reflex_audio"
        self.folder.mkdir(parents=True, exist_ok=True)

    def path(self, voice_id: str, text: str) -> Path:
        return self.folder / (hashlib.sha256(f"{voice_id}|{text}".encode()).hexdigest()[:24] + ".pcm")

    def get(self, voice_id: str, text: str) -> bytes | None:
        p = self.path(voice_id, text)
        for f in (RECORDED / p.name, p):  # הצליל שנבחר קודם למה שהמודל הקליט בעבר
            if f.exists():
                return f.read_bytes()
        return None

    def put(self, voice_id: str, text: str, pcm: bytes) -> None:
        tmp = self.path(voice_id, text).with_suffix(".tmp")
        tmp.write_bytes(pcm)
        tmp.replace(self.path(voice_id, text))
