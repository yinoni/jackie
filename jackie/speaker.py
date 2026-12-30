"""מחבר בין קול, הקלטות מוכנות ורמקול. כשהענן נופל, עובר לקול של המק."""
import threading
import time


RETRY_S = 15


class Speaker:
    """אם הקול הראשי נופל, עוברים מיד לגיבוי ובודקים ברקע מתי הוא חזר. אף תשובה לא מחכה לבדיקה."""

    def __init__(self, voice, backup, cache, player, over_budget):
        self.voice, self.backup, self.cache, self.player = voice, backup, cache, player
        self.over_budget = over_budget
        self.first_audio = None
        self.on_answer = None  # נקרא כשתשובה (לא מילוי שתיקה) מתחילה להישמע
        self.usd = 0.0
        self.last_error = None
        self.down = False
        self.tried = float("-inf")
        self.muted = False  # כפתור ההשתקה: התשובות נכתבות אבל לא נשמעות, וגם לא מזמינים קול

    def begin(self) -> None:
        self.first_audio, self.usd, self.last_error = None, 0.0, None

    @property
    def active(self):
        blocked = not self.voice.free and self.over_budget()
        return self.backup if self.down or blocked else self.voice

    def _failed(self, e: Exception) -> None:
        self.last_error = f"{type(e).__name__} {e}"[:120]
        if not self.down:
            print(f"[קול] {self.voice.id} לא זמין, עובר לקול של המק: {self.last_error}")
        self.down, self.tried = True, time.monotonic()

    def _play(self, pcm: bytes) -> None:
        if self.first_audio is None:
            self.first_audio = time.monotonic()
        self.player.play(pcm)

    def _answer(self, pcm: bytes) -> None:
        if self.on_answer:
            self.on_answer()
        self._play(pcm)

    def filler(self, text: str) -> bool:
        """פתיח או מילוי שתיקה. רק אם כבר מוקלט, אחרת הוא עצמו יעכב."""
        if self.muted:
            return False
        pcm = self.cache.get(self.active.id, text)
        if pcm:
            self._play(pcm)
        return bool(pcm)

    def connect(self) -> None:
        try:
            self.voice.warm()
        except Exception as e:
            return self._failed(e)
        if self.down:
            print(f"[קול] {self.voice.id} חזר")
        self.down = False

    def prepare(self) -> None:
        """פותח את החיבור לקול ברקע, לפני שיש מה לומר."""
        if (not self.voice.free and self.over_budget()) or (self.down and time.monotonic() - self.tried < RETRY_S):
            return
        self.tried = time.monotonic()
        threading.Thread(target=self.connect, daemon=True).start()

    def say(self, text: str, cancel, fixed: bool = False) -> None:
        print(f"ג'קי: {text}")
        if self.muted:
            if self.on_answer:
                self.on_answer()
            self.first_audio = self.first_audio or time.monotonic()
            return
        for voice in dict.fromkeys((self.active, self.backup)):
            pcm = self.cache.get(voice.id, text) if fixed else None
            if pcm:
                self._answer(pcm)
                return
            got = bytearray()
            stream = voice.stream(text)
            try:
                for chunk in stream:
                    if cancel.is_set():
                        break
                    got += chunk
                    self._answer(chunk)
            except Exception as e:
                if voice is self.voice:
                    self._failed(e)
                else:
                    print(f"[קול] גם קול הגיבוי נכשל: {type(e).__name__}: {e}")
                if not got:
                    continue
                return
            finally:
                stream.close()
                self.usd += voice.last_usd
            if fixed and got and not cancel.is_set():
                self.cache.put(voice.id, text, bytes(got))
            return

    def mute(self) -> None:
        self.player.stop()

    def set_muted(self, on: bool) -> None:
        self.muted = on
        if on:
            self.player.stop()

    def wait(self, cancel) -> None:
        self.player.wait(cancel)


class SilentSpeaker:
    """למצב טקסט: מדפיס במקום לדבר."""

    def __init__(self):
        self.first_audio, self.on_answer, self.usd, self.last_error = None, None, 0.0, None

    def begin(self) -> None:
        self.first_audio = None

    def filler(self, text: str) -> bool:
        return False

    def prepare(self) -> None: ...
    def connect(self) -> None: ...

    def say(self, text: str, cancel, fixed: bool = False) -> None:
        if self.on_answer:
            self.on_answer()
        self.first_audio = self.first_audio or time.monotonic()
        print(f"ג'קי: {text}")

    def mute(self) -> None: ...
    def set_muted(self, on: bool) -> None: ...

    def wait(self, cancel) -> None: ...
