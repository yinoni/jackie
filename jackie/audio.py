"""מיקרופון, רמקול, וחיתוך הדיבור למשפטים."""
import collections
import queue
import threading
import time

import numpy as np

MIC_RATE, OUT_RATE = 16000, 24000
FRAME = 320  # 20 מ"ש


class Segmenter:
    """חותך דיבור למשפטים מפריימים של 20 מ"ש. הכול בזיכרון בלבד.

    מחזיר "pause" אחרי 200 מ"ש של שקט, כדי שהתמלול יתחיל כבר אז, ו-"end" כשהשקט הגיע ל-limit_ms.
    מי שמשתמש בו מקצר או מאריך את limit_ms לפי מה שנאמר.
    """

    PAUSE_MS, DEFAULT_MS = 200, 600

    def __init__(self, is_speech=None, max_s=20):
        if is_speech is None:
            import webrtcvad

            vad = webrtcvad.Vad(2)
            is_speech = lambda f: vad.is_speech(f.tobytes(), MIC_RATE)
        self.is_speech, self.max = is_speech, max_s * 50
        self.reset()

    def reset(self) -> None:
        self.pre = collections.deque(maxlen=15)
        self.flags = collections.deque(maxlen=6)
        self.frames, self.quiet, self.voiced, self.streak = [], 0, 0, 0
        self.active, self.paused = False, False
        self.limit_ms = self.DEFAULT_MS

    def audio(self) -> np.ndarray:
        return np.concatenate(self.frames)

    def push(self, frame: np.ndarray) -> str | None:
        speech = self.is_speech(frame)
        if not self.active:
            self.pre.append(frame)
            self.flags.append(speech)
            if sum(self.flags) >= 4:
                self.active, self.frames, self.voiced = True, list(self.pre), sum(self.flags)
                return "start"
            return None
        self.frames.append(frame)
        self.voiced += speech
        self.streak = self.streak + 1 if speech else 0
        if self.streak >= 2:  # פריים רועש אחד לא מבטל את השקט
            resumed, self.quiet, self.paused = self.paused, 0, False
            if resumed:
                self.limit_ms = self.DEFAULT_MS
                return "resume"
        else:
            self.quiet += 1
        if len(self.frames) >= self.max or self.quiet * 20 >= self.limit_ms:
            if self.voiced >= 10:
                return "end"
            self.reset()
            return "drop"
        if self.quiet * 20 >= self.PAUSE_MS and not self.paused and self.voiced >= 10:
            self.paused = True
            return "pause"
        return None


class Mic:
    def __init__(self):
        import sounddevice as sd

        self.q: queue.Queue = queue.Queue()
        self.stream = sd.InputStream(samplerate=MIC_RATE, channels=1, dtype="int16", blocksize=FRAME,
                                     callback=lambda data, *_: self.q.put(data[:, 0].copy()))
        self.stream.start()

    def drain(self) -> None:
        while not self.q.empty():
            self.q.get_nowait()

    def close(self) -> None:
        self.stream.close()


class Player:
    def __init__(self):
        import sounddevice as sd

        self.buf, self.lock = bytearray(), threading.Lock()
        self.level = 0.0
        self.stream = sd.OutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", blocksize=480,
                                      latency="low", callback=self._cb)
        self.stream.start()

    def _cb(self, out, frames, *_):
        need = frames * 2
        with self.lock:
            data = bytes(self.buf[:need])
            del self.buf[:need]
        data += b"\0" * (need - len(data))
        a = np.frombuffer(data, np.int16)
        out[:, 0] = a
        rms = float(np.sqrt(np.mean((a / 32768.0) ** 2)))
        self.level += 0.35 * (min(1.0, rms * 6) - self.level)

    def play(self, pcm: bytes) -> None:
        with self.lock:
            self.buf += pcm

    def stop(self) -> None:
        with self.lock:
            self.buf.clear()

    @property
    def busy(self) -> bool:
        return bool(self.buf)

    def wait(self, cancel: threading.Event) -> None:
        while self.busy and not cancel.is_set():
            time.sleep(0.02)
        if cancel.is_set():
            self.stop()
        time.sleep(0.4)  # זנב הרמקול וההד בחדר, ובאוזניות בלוטות' גם השהיה, שלא ישמע את עצמו

    def close(self) -> None:
        self.stream.close()
