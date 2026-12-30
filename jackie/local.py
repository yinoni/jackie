"""מוח וקול שרצים על המק, בחינם ובלי ענן. אחרי ההורדה הראשונה לא צריך אינטרנט."""
import hashlib
import json
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import httpx

from .brain import Prompt, sentences
from .config import CONTENT
from .voice import _line

OLLAMA = "http://127.0.0.1:11434"
# (מינימום זיכרון בג'יגה, מודל, הורדה בערך בג'יגה)
BRAINS = [(32, "gemma4:26b", 18), (16, "gemma4:12b", 8), (0, "gemma4:e4b", 7)]
VOICE_FILES = [
    ("thewh1teagle/kokoro-hebrew-nc", "kokoro.onnx"),
    ("thewh1teagle/kokoro-hebrew-nc", "voices-hebrew.bin"),
    ("thewh1teagle/kokoro-hebrew-nc", "config.json"),
    ("Phonikud/phonikud-onnx", "phonikud-1.0.int8.onnx"),
]


def memory_gb() -> int:
    return round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, check=True).stdout) / 2**30)


def choose_brain(gb: int) -> tuple[str, int]:
    return next((name, size) for least, name, size in BRAINS if gb >= least)


class LocalBrain:
    """מודל פתוח דרך Ollama."""

    free = True
    last_usd = 0.0

    def __init__(self, cfg):
        self.model = cfg.local_brain_model
        self.prompt = Prompt(cfg)
        self.last_error = None
        self.tokens = None
        self.http = httpx.Client(base_url=OLLAMA, timeout=httpx.Timeout(60, connect=2), trust_env=False)

    def _body(self, messages: list[dict]) -> dict:
        # num_predict קצר: מודלים קטנים נוטים לחפור
        return {"model": self.model, "messages": messages, "think": False, "keep_alive": "30m",
                "options": {"num_ctx": 8192, "num_predict": 220, "temperature": 0.8}}

    def warm(self) -> None:
        """טוען את המודל ומעבד מראש את האופי, כדי שהשאלה הראשונה לא תחכה."""
        body = self._body([{"role": "system", "content": self.prompt.system(False)}, {"role": "user", "content": "היי"}])
        body["options"]["num_predict"] = 1
        self.http.post("/api/chat", json=body | {"stream": False}, timeout=300).raise_for_status()

    def reply(self, history: list[dict], facts: list[str], guests: bool) -> Iterator[str]:
        self.last_error = self.tokens = None
        messages = [{"role": "system", "content": self.prompt.system(guests)}, *history[:-1],
                    # מודלים קטנים מתבלבלים מהודעת מערכת באמצע, אז ההקשר מצורף לשאלה
                    {"role": "user", "content": f"({self.prompt.context(facts, guests)})\n\n{history[-1]['content']}"}]
        try:
            with self.http.stream("POST", "/api/chat", json=self._body(messages)) as r:
                r.raise_for_status()
                yield from sentences(self._text(r))
        except (httpx.HTTPError, RuntimeError) as e:
            self.last_error = f"{self.model}: {type(e).__name__}"
            print(f"[מוח] {self.last_error}. Ollama פועל?")
            raise

    def _text(self, r) -> Iterator[str]:
        for line in r.iter_lines():
            if not line:
                continue
            ev = json.loads(line)
            if ev.get("error"):
                raise RuntimeError("ollama")
            if ev.get("message", {}).get("content"):
                yield ev["message"]["content"]
            if ev.get("done"):
                self.tokens = {"in": ev.get("prompt_eval_count", 0), "cached": 0, "out": ev.get("eval_count", 0)}


class KokoroVoice:
    """קול גברי בעברית על המעבד. הרישיון לא מסחרי: טוב לאב-טיפוס, לא למוצר שנמכר."""

    free = True
    last_usd = 0.0
    SPEED = 1.1

    def __init__(self):
        self.id = f"kokoro-he_shaul-{self.SPEED}"
        self.lock = threading.Lock()
        self.model = None
        self.slang = json.loads((CONTENT / "pronounce.json").read_text("utf-8"))

    def _slang(self, pointed: str) -> str:
        """מחליף מילות סלנג בהגייה מוכנה, אחרי שהמודל הוסיף ניקוד."""
        def swap(m):
            word = re.sub(r"[\u0591-\u05C7|]", "", m[0])
            return f"[{word}](/{self.slang[word]}/)" if word in self.slang else m[0]

        return re.sub(r"[\u0591-\u05EA|'\"]+", swap, pointed)

    def warm(self) -> None:
        with self.lock:
            if self.model is None:
                from huggingface_hub import hf_hub_download
                from kokoro_onnx import Kokoro
                from phonikud_onnx import Phonikud

                onnx, voices, vocab, nikud = (hf_hub_download(*f) for f in VOICE_FILES)
                self.nikud = Phonikud(nikud)
                self.model = Kokoro(onnx, voices, vocab_config=vocab)

    def stream(self, text: str) -> Iterator[bytes]:
        import numpy as np
        from phonikud import phonemize

        self.warm()
        # המוח אמור לכתוב הכול בעברית. אם ברחה מילה באנגלית, היא מקבלת הגייה אנגלית
        text = re.sub(r"[A-Za-z][A-Za-z']*", lambda m: f"[{m[0]}](/{self.model.tokenizer.phonemize(m[0], 'en-us').strip()}/)", text)
        with self.lock:
            sounds = phonemize(self._slang(self.nikud.add_diacritics(text)))
            samples, rate = self.model.create(sounds, voice="he_shaul", speed=self.SPEED, is_phonemes=True)
        if rate != 24000:
            raise RuntimeError(f"קצב לא צפוי: {rate}")
        # הקול הזה מוקלט חלש, מיישרים לעוצמה אחידה
        peak = float(np.abs(samples).max()) or 1.0
        pcm = (samples / peak * 0.8 * 32767).astype(np.int16).tobytes()
        yield from (pcm[i:i + 9600] for i in range(0, len(pcm), 9600))

    def close(self) -> None: ...


def clauses(text: str, least: int = 14) -> list[str]:
    """מחלק משפט לחלקים קצרים, כדי שהקול יתחיל לפני שכל המשפט מוכן."""
    out = [""]
    for part in re.findall(r"[^,.!?…]+[,.!?…]*\s*|[,.!?…]+\s*", text):
        if len(out[-1]) >= least and len(part) >= least // 2:
            out.append("")
        out[-1] += part
    return [x.strip() for x in out if x.strip()]


class SmokyVoice:
    """קול צרוד, לפי הקלטת דוגמה. מודל פתוח (VoxCPM2, Apache-2.0, מותר גם מסחרית) על המעבד הגרפי של המק.

    data/voice.wav, אם יש, הוא הקלטה של אדם אמיתי שהסכים. אחרת content/voice.wav, קול שהומצא מתיאור.
    """

    free = True
    last_usd = 0.0
    MODEL = "mlx-community/VoxCPM2-8bit"
    STYLE = "cracked raspy smoky voice, loud, lively, fast street talk, Israeli native accent"
    STEP_S = 0.16  # כל צעד של המודל הוא 0.16 שנייה של קול

    def __init__(self, cfg):
        mine = cfg.data / "voice.wav"
        self.reference = mine if mine.exists() else CONTENT / "voice.wav"
        self.id = "smoky-" + hashlib.sha256(self.reference.read_bytes()).hexdigest()[:10]
        self.model = None
        self.worker = ThreadPoolExecutor(1)  # MLX צריך שהטעינה וההפקה יקרו באותו חוט

    @classmethod
    def ready(cls) -> bool:
        """האם המודל כבר על המק. אם לא, שואלים לפני שמורידים."""
        from huggingface_hub import snapshot_download

        try:
            snapshot_download(cls.MODEL, local_files_only=True)
            return True
        except Exception:
            pass
        if not ask("הקול הצרוד הוא הורדה של 3.2 ג'יגה, פעם אחת. להוריד עכשיו?"):
            return False
        snapshot_download(cls.MODEL)
        return True

    def _load(self) -> None:
        if self.model is None:
            from mlx_audio.tts.utils import load_model

            self.model = load_model(self.MODEL)

    def _speak(self, part: str) -> bytes:
        import numpy as np
        from scipy.signal import resample_poly

        self._load()
        # לפעמים המודל לא יודע לעצור וממשיך למלמל. קובעים תקרה לפי אורך הטקסט, ומי שהגיע אליה מנסה שוב
        limit = 2 + len(part) / 7
        for _ in range(3):
            r = next(iter(self.model.generate(text=part, instruct=self.STYLE, ref_audio=str(self.reference),
                                              max_tokens=round(limit / self.STEP_S))))
            samples = np.asarray(r.audio, np.float32).reshape(-1)
            if len(samples) / r.sample_rate < limit - 2 * self.STEP_S:
                break
        if r.sample_rate != 24000:
            samples = resample_poly(samples, 24000, r.sample_rate)
        peak = float(np.abs(samples).max()) or 1.0
        return (samples / peak * 0.8 * 32767).astype(np.int16).tobytes()

    def warm(self) -> None:
        self.worker.submit(self._load).result()

    def stream(self, text: str) -> Iterator[bytes]:
        for part in clauses(re.sub(r"[()\[\]{}]", " ", text)):
            pcm = self.worker.submit(self._speak, _line(part)).result()  # פסיק או נקודה בסוף: מלמול אחרי המילה האחרונה
            yield from (pcm[i:i + 9600] for i in range(0, len(pcm), 9600))

    def close(self) -> None: ...


# --- הכנה בפעם הראשונה ---
def ask(question: str) -> bool:
    return input(f"{question} [כן/לא] ").strip().lower() in ("כן", "כ", "y", "yes")


def _up() -> bool:
    try:
        return httpx.get(OLLAMA + "/api/version", timeout=2, trust_env=False).is_success
    except httpx.HTTPError:
        return False


def ensure_brain(cfg) -> None:
    gb = memory_gb()
    suggested, size = choose_brain(gb)
    cfg.local_brain_model = cfg.local_brain_model or suggested
    if not _up():
        subprocess.run(["open", "-a", "Ollama"], capture_output=True)
        for _ in range(20):
            if _up():
                break
            time.sleep(1)
        else:
            raise SystemExit("Ollama לא פועל. להתקין או לפתוח אותו מ-ollama.com, ואז להריץ שוב.")
    have = {m["name"] for m in httpx.get(OLLAMA + "/api/tags", trust_env=False).json()["models"]}
    name = cfg.local_brain_model
    print(f"במק הזה יש {gb} ג'יגה זיכרון. המוח המקומי: {name}")
    if name in have or f"{name}:latest" in have:
        return
    about = f"בערך {size} ג'יגה" if name == suggested else "כמה ג'יגה"
    if not ask(f"להוריד אותו עכשיו? {about}, פעם אחת."):
        raise SystemExit("בסדר, לא הורדתי כלום.")
    with httpx.stream("POST", OLLAMA + "/api/pull", json={"model": name}, timeout=None, trust_env=False) as r:
        for line in r.iter_lines():
            ev = json.loads(line) if line else {}
            if ev.get("error"):
                raise SystemExit(f"\nההורדה נכשלה: {ev['error']}")
            if ev.get("total"):
                print(f"\rמוריד: {100 * ev.get('completed', 0) // ev['total']}%   ", end="", flush=True)
    print("\rהמוח מוכן.        ")


SAMPLES = ["בוקר טוב אלוף. נראה שהמיטה ניצחה בנקודות.",
           "וואלה, רעיון גרוע. אני בפנים.",
           "השעה 8:30, ואנחנו עדיין באיילון. מי היה מאמין."]

