"""האם דיברו אל ג'קי, עליו, או בכלל לא. רץ מקומית, בלי ענן.

במקרה של ספק הוא שותק: קפיצה בטעות מעצבנת יותר מלחזור על השם.
"""
import re
from enum import Enum

from .hebrew import normalize


class Address(Enum):
    TO = "אליו"
    ABOUT = "עליו"
    NONE = "בלי השם"


NAME = r"(?:ג'?ק+י|ג'אקי|ג'קית|צ'קי|ז'קי|דג'קי|jack(?:ie|y)|jacki)"
_NAME = re.compile(rf"^{NAME}$")
_PREFIXED = re.compile(rf"^[ולבשמהכ]{{1,3}}{NAME}$")

FILLERS = set("אז נו יאללה טוב תגיד רגע אוקיי אוקי וואלה אחי היי הי שמע תשמע אה".split())
BEFORE_ABOUT = set("של עם את על אצל כמו בלי לו לה בשם זה הזה בשביל לגבי ליד בגלל שם אמא אבא דוד סבא".split())
THIRD = set("הוא היא אמר אומר היה יהיה עשה עושה ענה עונה סיפר מספר הזה הלך בא נשמע יודע חושב צריך יכול רוצה מדבר דיבר צחק התחיל עובד שלי שלנו צ'אן צאן chan".split())
PAST = set("אמר עשה היה ענה סיפר דיבר צחק התחיל הלך".split())
SECOND = re.compile(
    r"\b(?:אתה|לך|שלך|אותך|איתך|אליך|עליך|ממך|בך|"
    r"תגיד|תספר|תשמע|תזכור|תשכח|תמחק|תעזור|תכין|תבנה|תעשה|תן|תחשוב|תמצא|תשתוק|תפסיק|תענה|תזכיר|תסביר|תבחר|תציע|"
    r"ספר|שמע|עזור|בוא|שתוק|די|עצור|מצא)\b"
)


def is_name(token: str) -> bool:
    return bool(_NAME.match(token))


def only_name(text: str) -> bool:
    words = [w for w in normalize(text).split() if w not in FILLERS]
    return bool(words) and all(is_name(w) for w in words)


def strip_name(text: str) -> str:
    return " ".join(w for w in normalize(text).split() if not is_name(w))


def classify(text: str) -> Address:
    words = normalize(text).split()
    spots = [i for i, w in enumerate(words) if is_name(w)]
    if not spots:
        return Address.ABOUT if any(_PREFIXED.match(w) for w in words) else Address.NONE
    if only_name(text):
        return Address.TO
    return Address.TO if any(_vocative(words, i) for i in spots) else Address.ABOUT


def _vocative(words: list[str], i: int) -> bool:
    before = [w for w in words[:i] if w not in FILLERS]
    after = words[i + 1:]
    if before[-2:] == ["מה", "אומר"]:
        return len(before) == 2  # "מה אומר ג'קי" כן, "שמעת מה אומר ג'קי" לא
    if before and (before[-1] in BEFORE_ABOUT or before[-1] in PAST):
        return False
    if after and after[0] in THIRD:
        return False
    if not before or not after:
        return True
    return bool(SECOND.search(" ".join(words)))
