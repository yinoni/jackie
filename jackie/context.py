"""מה שג'קי רושם בשבילך בתיקייה context: מעקב אחרי מפתחים שכתבת להם."""
import csv
import datetime as dt
from pathlib import Path

FIELDS = ["sent_at", "name", "role", "company", "location", "platform", "notes"]


def track_developer(folder: Path, developer: dict) -> None:
    """מוסיף שורה ל-developers.csv. הזמן מהשעון ולא מהמודל: מבקשים לעקוב רגע אחרי ששולחים."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "developers.csv"
    is_new = not path.exists()
    row = {field: str(developer.get(field, "")).strip() for field in FIELDS}
    row["sent_at"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    row["platform"] = row["platform"] or "LinkedIn"
    # BOM רק בקובץ חדש: בלעדיו Excel מציג עברית כג'יבריש, ו-utf-8-sig היה מוסיף אותו בכל הוספה
    with path.open("a", newline="", encoding="utf-8-sig" if is_new else "utf-8") as f:
        writer = csv.DictWriter(f, FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)
