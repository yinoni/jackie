"""הגדרות. הכול מגיע מקובץ .env שליד הקוד."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
VOICE_MODEL = "gpt-realtime-2.1-mini"
CLOUD_STT_MODEL = "gpt-transcribe"


@dataclass
class Config:
    api_key: str = ""
    brain: str = "openai"
    local_brain_model: str = ""
    brain_model: str = "gpt-6.1-terra"
    backup_brain_model: str = "gpt-6-luna"
    voice: str = "openai"
    voice_name: str = "cedar"
    cloud_transcribe: bool = False
    local_stt_model: str = "mlx-community/whisper-large-v3-turbo"
    guest_word: str = "שקשוקה"
    daily_limit_usd: float = 1.0
    data: Path = ROOT / "data"
    context: Path = ROOT / "context"  # מה שג'קי רושם בשבילך, כמו מעקב אחרי מפתחים
    prices: dict = field(default_factory=lambda: json.loads((CONTENT / "prices.json").read_text("utf-8")))
    reflexes: dict = field(default_factory=lambda: json.loads((CONTENT / "reflexes.json").read_text("utf-8")))
    faces: dict = field(default_factory=lambda: json.loads((CONTENT / "faces.json").read_text("utf-8")))
    personality: str = field(default_factory=lambda: (CONTENT / "personality.md").read_text("utf-8"))


def load() -> Config:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    e = os.environ.get
    c = Config(
        api_key=e("OPENAI_API_KEY", "").strip(),
        brain=e("BRAIN") or Config.brain,
        local_brain_model=e("LOCAL_BRAIN_MODEL") or "",
        brain_model=e("BRAIN_MODEL") or Config.brain_model,
        voice=e("VOICE") or Config.voice,
        voice_name=e("VOICE_NAME") or Config.voice_name,
        cloud_transcribe=e("CLOUD_TRANSCRIBE", "0") == "1",
        local_stt_model=e("LOCAL_STT_MODEL") or Config.local_stt_model,
        guest_word=e("GUEST_WORD") or Config.guest_word,
        daily_limit_usd=float(e("DAILY_LIMIT_USD") or Config.daily_limit_usd),
    )
    if c.brain_model not in c.prices["text_per_1m"]:
        raise SystemExit(f"אין מחיר ל-{c.brain_model}. להוסיף אותו ל-content/prices.json, אחרת אי אפשר למדוד עלות.")
    c.data.mkdir(mode=0o700, exist_ok=True)
    return c
