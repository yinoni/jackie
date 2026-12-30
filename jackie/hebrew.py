"""ניקוי טקסט והשוואת מילים בעברית."""
import re

_NIQQUD = re.compile(r"[\u0591-\u05C7]")
_APOS = str.maketrans({"׳": "'", "’": "'", "‘": "'", "`": "'", "´": "'", "״": '"', "“": '"', "”": '"'})
STOP = set("אני אתה את הוא היא זה זאת של על עם אל לי לך לו לה כל כי גם או לא כן מה יש אין היה ש ב ל ה מ ו שאני שלי שלך".split())


def normalize(text: str) -> str:
    text = _NIQQUD.sub("", text.translate(_APOS)).lower()
    text = re.sub(r"[^\w\s'\"]", " ", text)
    text = re.sub(r"(?<!\w)['\"]|['\"](?!\w)", " ", text)
    return " ".join(text.split())


def stem(word: str) -> str:
    """מוריד אות שימוש אחת, כדי ש'הקפה' ו'קפה' ייחשבו אותה מילה."""
    return word[1:] if len(word) > 3 and word[0] in "הולבמשכ" else word


def content_words(text: str) -> set[str]:
    return {stem(w) for w in normalize(text).split() if w not in STOP and len(w) > 1}
