"""זמן ועלות לכל תור. נשמרים מספרים בלבד, אף פעם לא מה שנאמר."""
import datetime as dt
import json
import statistics
from pathlib import Path


class Metrics:
    def __init__(self, folder: Path, prices: dict):
        self.path = folder / "turns.jsonl"
        self.prices = prices

    def text_cost(self, model: str, inp: int, cached: int, out: int) -> float:
        p = self.prices["text_per_1m"][model]
        return ((inp - cached) * p["in"] + cached * p["cached"] + out * p["out"]) / 1e6

    def voice_cost(self, model: str, usage: dict) -> float:
        p = self.prices["realtime_per_1m"][model]
        i, o = usage.get("input_token_details") or {}, usage.get("output_token_details") or {}
        cached = i.get("cached_tokens") or 0
        text_in = (i.get("text_tokens") or 0) - cached
        return (text_in * p["text_in"] + cached * p["text_cached"]
                + (o.get("text_tokens") or 0) * p["text_out"] + (o.get("audio_tokens") or 0) * p["audio_out"]) / 1e6

    def stt_cost(self, model: str, seconds: float) -> float:
        return self.prices["transcribe_per_min"][model] * seconds / 60

    def log(self, **row) -> None:
        row["at"] = dt.datetime.now().isoformat(timespec="seconds")
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def rows(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text("utf-8").splitlines()] if self.path.exists() else []

    def today_usd(self) -> float:
        today = dt.date.today().isoformat()
        return sum(r.get("usd", 0) for r in self.rows() if r["at"].startswith(today))

    def summary(self) -> str:
        rows = self.rows()
        if not rows:
            return "עוד אין שיחות למדוד."
        out = [f"סה\"כ {len(rows)} תורים, עלות {sum(r.get('usd', 0) for r in rows):.4f}$, היום {self.today_usd():.4f}$"]
        for route, name in (("reflex", "רפלקס"), ("memory", "זיכרון"), ("brain", "מוח")):
            part = [r for r in rows if r["route"] == route]
            waits = sorted(r["wait_ms"] for r in part if r.get("wait_ms") is not None)
            if not waits:
                continue
            usd = sum(r.get("usd", 0) for r in part) / len(part)
            slow = waits[min(len(waits) - 1, int(len(waits) * 0.9))]
            answers = [r["answer_ms"] for r in part if r.get("answer_ms") is not None]
            if answers:
                name += f" (התשובה עצמה אחרי {statistics.median(answers):.0f} מ\"ש)"
            out.append(f"{name}: {len(part)} תורים, המתנה חציונית {statistics.median(waits):.0f} מ\"ש, "
                       f"איטיים {slow} מ\"ש, {usd:.5f}$ לתור")
        detailed = [r for r in rows if r.get("tokens")]
        if detailed:
            t = {k: sum(r["tokens"][k] for r in detailed) / len(detailed) for k in ("in", "cached", "out")}
            out.append(f"טוקנים לתור מוח: {t['in']:.0f} נכנסים (מהם {t['cached']:.0f} במחיר מוזל), {t['out']:.0f} יוצאים")
            voice = sum(r.get("voice_usd", 0) for r in detailed)
            out.append(f"מתוך העלות של תורים אלה, הקול: {voice:.4f}$ מ-{sum(r['usd'] for r in detailed):.4f}$")
        errors: dict[str, int] = {}
        for r in rows:
            for key, name in (("error", "מוח"), ("voice_error", "קול")):
                if r.get(key):
                    errors[f"{name}: {r[key]}"] = errors.get(f"{name}: {r[key]}", 0) + 1
        out += [f"תקלה, {n} פעמים. {e}" for e, n in errors.items()]
        return "\n".join(out)
