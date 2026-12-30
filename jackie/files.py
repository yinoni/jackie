"""קבצים שזורקים על ג'קי: הופכים אותם לחלקים של הודעה למוח, עם תקרה."""
import base64
from pathlib import Path

MAX_MB = 20  # לכל הקבצים של זריקה אחת יחד. OpenAI מקבל עד 50MB, וקידוד base64 מנפח בשליש
MAX_CHARS = 100_000  # טקסט: בערך 30 אלף טוקנים, כדי שקובץ לוג ענק לא יעלה הון
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def data_url(mime: str, raw: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def parts(paths) -> tuple[list[dict], list[str]]:
    """מחזיר את מה שאפשר לשלוח, ואת השמות של מה שלא, עם הסיבה."""
    out, refused, used = [], [], 0
    for p in map(Path, paths):
        if not p.is_file():
            refused.append(f"{p.name}: תיקייה")
            continue
        size = p.stat().st_size
        if used + size > MAX_MB * 2**20:
            refused.append(f"{p.name}: גדול מדי, עד {MAX_MB}MB ביחד")
            continue
        kind = p.suffix.lower()
        if kind in IMAGES:
            out.append({"type": "input_image", "image_url": data_url(IMAGES[kind], p.read_bytes())})
        elif kind == ".pdf":
            out.append({"type": "input_file", "filename": p.name, "file_data": data_url("application/pdf", p.read_bytes())})
        else:
            try:
                text = p.read_text("utf-8")
            except (UnicodeDecodeError, OSError):
                refused.append(f"{p.name}: לא יודע לקרוא את הסוג הזה")
                continue
            if len(text) > MAX_CHARS:
                refused.append(f"{p.name}: ארוך מדי")
                continue
            out.append({"type": "input_text", "text": f"--- {p.name} ---\n{text}"})
        used += size
    return out, refused
