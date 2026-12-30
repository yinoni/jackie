"""טבלת עובדות מוצפנת בקובץ אחד. מה שנמחק לא נשאר בשום עותק של התוכנה."""
import json
import os
import re
import time
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .hebrew import content_words

# דברים כאלה נשמרים רק אחרי "תזכור" מפורש
SENSITIVE = re.compile(
    r"\b[ולבשמהכ]{0,2}(?:בריאות|מחל|חולה|תרופ|כדור|רופא|פסיכ|דיכאון|חרד|הריון|סרטן|סוכרת|"
    r"משכורת|חוב|הלווא|בנק|אשראי|סיסמ|קוד|תעודת זהות|"
    r"גירוש|בגד|סקס|מין|דת|אלוהים|פוליטי|הצבי|מצביע|משטרה|עבירה|סמים|שיכור|כתובת)"
)


def _key(folder: Path) -> bytes:
    """המפתח יושב ב-Keychain של המק. בלי Keychain: קובץ פרטי."""
    # שם נפרד לכל תיקיית נתונים, כדי ששתי התקנות לא ישתפו מפתח
    try:
        import keyring

        account = str(folder.resolve())
        found = keyring.get_password("jackie-memory", account)
        if not found:
            if (folder / "memory.key").exists():
                return (folder / "memory.key").read_bytes()
            if (folder / "memory.enc").exists():
                raise SystemExit("יש קובץ זיכרון אבל המפתח שלו לא נמצא ב-Keychain. לא נגעתי בקובץ.")
            found = Fernet.generate_key().decode()
            keyring.set_password("jackie-memory", account, found)
        return found.encode()
    except SystemExit:
        raise
    except Exception:
        path = folder / "memory.key"
        if not path.exists():
            if (folder / "memory.enc").exists():
                raise SystemExit("אין גישה למפתח הזיכרון. לא נגעתי בקובץ.")
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        return path.read_bytes()


class Memory:
    def __init__(self, folder: Path, key: bytes | None = None):
        self.path = folder / "memory.enc"
        self._box = Fernet(key or _key(folder))
        self.facts: list[dict] = []
        if self.path.exists():
            try:
                self.facts = json.loads(self._box.decrypt(self.path.read_bytes()))
            except InvalidToken:
                raise SystemExit("קובץ הזיכרון לא נפתח עם המפתח הזה. לא נגעתי בו.")

    def seal(self, path: Path, state: dict) -> None:
        """שומר מצב מוצפן במפתח של הזיכרון, לקריאה אחת בלבד (ריסטארט)."""
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(self._box.encrypt(json.dumps(state, ensure_ascii=False).encode()))

    def unseal(self, path: Path, ttl: int) -> dict | None:
        """קורא ומוחק. ישן מ-ttl שניות, או לא נפתח: None."""
        if not path.exists():
            return None
        try:
            return json.loads(self._box.decrypt(path.read_bytes(), ttl=ttl))
        except (InvalidToken, ValueError):
            return None
        finally:
            path.unlink(missing_ok=True)

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(self._box.encrypt(json.dumps(self.facts, ensure_ascii=False).encode()))
        tmp.replace(self.path)

    def add(self, text: str, kind: str) -> bool:
        text = " ".join(text.split()).strip(" .")
        if not text or any(f["text"] == text for f in self.facts):
            return False
        self.facts.append({"text": text, "kind": kind, "at": int(time.time())})
        self._save()
        return True

    def add_automatic(self, text: str) -> bool:
        """מה שהמוח הציע לשמור לבד. דבר רגיש נעצר כאן גם אם המוח טעה."""
        return False if SENSITIVE.search(text) or len(text) > 120 else self.add(text, "אוטומטי")

    def find(self, query: str) -> list[dict]:
        wanted = content_words(query)
        return [f for f in self.facts if wanted and wanted <= content_words(f["text"])]

    def remove(self, facts: list[dict]) -> None:
        self.facts = [f for f in self.facts if f not in facts]
        self._save()

    def clear(self) -> None:
        self.facts = []
        self._save()

    def relevant(self, text: str, limit: int = 8) -> list[str]:
        """רק מה שקשור לשאלה, ועוד כמה עובדות אחרונות שאינן רגישות."""
        words = content_words(text)
        hits = [f for f in self.facts if words & content_words(f["text"])]
        recent = [f for f in reversed(self.facts) if f not in hits and not SENSITIVE.search(f["text"])][:3]
        return [f["text"] for f in (hits + recent)[:limit]]
