"""בודק לאילו מודלים המפתח מגיע, וכמה זמן כל חלק לוקח. המפתח לא מודפס ולא נשמר."""
import datetime as dt
import json
import re
import statistics
import time

from .brain import error_code
from .config import VOICE_MODEL
from .metrics import Metrics
from .voice import MacVoice, OpenAIVoice

TRIES = 6


def attempt(fn, times: int) -> dict:
    ok, ms, errors, projects = 0, [], {}, set()
    for _ in range(times):
        t = time.monotonic()
        try:
            fn()
            ok += 1
        except Exception as e:
            code = f"{error_code(e)} {e}" if type(e).__name__ == "VoiceError" else error_code(e)
            errors[code] = errors.get(code, 0) + 1
            projects |= set(re.findall(r"proj_\w+", str(e)))
        ms.append(round((time.monotonic() - t) * 1000))
    return {"ok": ok, "of": times, "median_ms": round(statistics.median(ms)), "errors": errors, "projects": projects}


def verdict(name: str, r: dict) -> str:
    head = f"{name}: הצליח {r['ok']} מתוך {r['of']}, בערך {r['median_ms']} מ\"ש"
    return head + "".join(f"\n    {n} פעמים {e}" for e, n in r["errors"].items())


def run(cfg) -> None:
    results, projects = {}, set()

    def check(name, fn, times=TRIES):
        r = attempt(fn, times)
        projects.update(r.pop("projects"))
        results[name] = r
        print(verdict(name, r), flush=True)

    check("הקול של המק", lambda: b"".join(MacVoice().stream("מה קורה?")), 2)
    if not cfg.api_key:
        print("אין מפתח ב-.env, אז אין מה לבדוק מול OpenAI.")
    else:
        from openai import OpenAI

        client = OpenAI(api_key=cfg.api_key, timeout=15, max_retries=0)
        wanted = [cfg.brain_model, cfg.backup_brain_model, VOICE_MODEL]
        try:
            listed = {m.id for m in client.models.list()}
            results["listed"] = {m: m in listed for m in wanted}
            for m in wanted:
                print(f"{m}: {'מופיע' if m in listed else 'לא מופיע'} ברשימת המודלים של המפתח")
        except Exception as e:
            results["listed"] = error_code(e)
            print(f"רשימת המודלים לא נקראה: {error_code(e)}")
        for m in wanted[:2]:
            check(m, lambda: client.responses.create(model=m, input="היי", reasoning={"effort": "none"},
                                                     max_output_tokens=16, store=False))

        def voice():
            v = OpenAIVoice(cfg, Metrics(cfg.data, cfg.prices))
            try:
                v.warm()
            finally:
                v.close()

        check(VOICE_MODEL, voice)
        good = sum(results[m]["ok"] for m in wanted)
        total = sum(results[m]["of"] for m in wanted)
        print()
        if good == total:
            print("הגישה תקינה לכל המודלים.")
        elif good:
            print("הגישה חלקית. אם אותו מודל מצליח ונכשל לסירוגין, זה בצד של OpenAI ולא בקוד.")
        else:
            print("אין גישה לאף מודל. לבדוק ב-platform.openai.com את הפרויקט שהמפתח שייך אליו: Limits, Model Usage, וגם קרדיט.")
        if projects:
            print("הפרויקט של המפתח: " + ", ".join(sorted(projects)))
    results["at"] = dt.datetime.now().isoformat(timespec="seconds")
    (cfg.data / "doctor.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")
