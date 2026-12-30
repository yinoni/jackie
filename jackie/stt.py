"""שכבת התמלול. המקומי תמיד ראשון: בלי השם "ג'קי" שום קול לא יוצא מהמחשב."""
import io
import wave

import numpy as np

from .config import CLOUD_STT_MODEL

RATE = 16000
HINT = "שיחה ברכב עם ג'קי."
# מה ש-Whisper "שומע" ברעש ובשקט, בביטחון מלא, כי למד מכתוביות של יוטיוב
HALLUCINATIONS = {"תודה רבה", "תודה רבה לכם", "תודה שצפיתם", HINT.strip(" .")}


class LocalSTT:
    def __init__(self, model: str):
        self.model = model

    def transcribe(self, pcm: np.ndarray) -> str:
        import mlx_whisper

        r = mlx_whisper.transcribe(
            pcm.astype(np.float32) / 32768, path_or_hf_repo=self.model, language="he", temperature=0.0,
            condition_on_previous_text=False, initial_prompt=HINT)
        text = " ".join(s["text"].strip() for s in r["segments"] if s["no_speech_prob"] < 0.6)
        return "" if text.strip(" .!,") in HALLUCINATIONS else text.strip()

    def warm(self) -> None:
        self.transcribe(np.zeros(RATE, np.int16))


class CloudSTT:
    def __init__(self, cfg, metrics):
        from openai import OpenAI

        self.client = OpenAI(api_key=cfg.api_key, timeout=8, max_retries=0)
        self.metrics = metrics
        self.last_usd = 0.0

    def transcribe(self, pcm: np.ndarray) -> str:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
        self.last_usd = self.metrics.stt_cost(CLOUD_STT_MODEL, len(pcm) / RATE)
        r = self.client.audio.transcriptions.create(
            model=CLOUD_STT_MODEL, file=("speech.wav", buf.getvalue()),
            extra_body={"languages": ["he"], "keywords": ["ג'קי"]})
        return r.text.strip()
