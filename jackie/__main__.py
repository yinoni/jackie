"""python -m jackie [free | cheap | clone | voices | text | record | check-wake תיקייה | stats | doctor | faces]"""
import argparse
import sys


def build(cfg, speaker=None):
    from .engine import Engine
    from .memory import Memory
    from .metrics import Metrics

    metrics = Metrics(cfg.data, cfg.prices)
    brain = None
    if cfg.brain == "local":
        from .local import LocalBrain, ensure_brain

        ensure_brain(cfg)
        brain = LocalBrain(cfg)
        print("טוען את המוח. בפעם הראשונה זה לוקח קצת")
        brain.warm()
    elif cfg.api_key:
        from .brain import OpenAIBrain

        brain = OpenAIBrain(cfg, metrics)
    return Engine(cfg, Memory(cfg.data), metrics, speaker, brain), metrics


def pick_voice(cfg, metrics):
    from .voice import MacVoice, OpenAIVoice

    if cfg.voice == "kokoro":
        from .local import KokoroVoice

        return KokoroVoice()
    if cfg.voice == "smoky":
        from .local import KokoroVoice, SmokyVoice

        return SmokyVoice(cfg) if SmokyVoice.ready() else KokoroVoice()
    return OpenAIVoice(cfg, metrics) if cfg.voice == "openai" and cfg.api_key else MacVoice()


def cmd_run(cfg, _):
    from .app import run
    from .audio import Player
    from .speaker import Speaker
    from .stt import CloudSTT, LocalSTT
    from .voice import Cache, MacVoice

    from .sprite import screen_jpeg

    engine, metrics = build(cfg)
    engine.screenshot = screen_jpeg
    player = Player()
    engine.speaker = Speaker(pick_voice(cfg, metrics), MacVoice(), Cache(cfg.data), player,
                             lambda: metrics.today_usd() >= cfg.daily_limit_usd)
    if not cfg.api_key and cfg.brain != "local":
        print("אין מפתח ב-.env. ג'קי יעבוד עם רפלקסים, זיכרון וקול של המק, בלי מוח.")
    cloud = CloudSTT(cfg, metrics) if cfg.cloud_transcribe and cfg.api_key else None
    if engine.restore():
        print("חזרתי מריסטארט עם אותה שיחה" + (" ואותו סשן קוד" if engine.code_mode else ""))

    def record(report):
        try:
            record_all(cfg, engine.speaker.active, engine.speaker.cache, metrics, report)
        except Exception as e:
            print(f"[הקלטה] נעצרה, ממשיכים בלי: {type(e).__name__}: {e}")

    run(engine, LocalSTT(cfg.local_stt_model), cloud, player, record)


def cmd_free(cfg, args):
    """הכול על המק: בלי מפתח, בלי עלות, ושום דבר מהשיחה לא יוצא מהמחשב."""
    cfg.brain, cfg.voice, cfg.cloud_transcribe = "local", args.voice, False
    (cmd_text if args.text else cmd_run)(cfg, args)


def cmd_cheap(cfg, args):
    """מוח זול של OpenAI, וקול חינמי על המק."""
    cfg.brain, cfg.brain_model, cfg.voice, cfg.cloud_transcribe = "openai", "gpt-6-luna", args.voice, False
    (cmd_text if args.text else cmd_run)(cfg, args)


def cmd_clone(cfg, args):
    """לוקח הקלטה של 10 עד 30 שניות והופך אותה לקול של ג'קי. ההקלטה נשארת על המק."""
    import subprocess
    import wave

    if not args.file:
        (cfg.data / "voice.wav").unlink(missing_ok=True)
        print("חזרנו לקול הצרוד המובנה.")
        return
    from .local import ask

    if not ask("ההקלטה שלך, או של מישהו שהסכים שג'קי ידבר בקול שלו?"):
        raise SystemExit("צריך הסכמה של מי שמוקלט. לא שמרתי כלום.")
    out = cfg.data / "voice.new.wav"
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@24000", "-c", "1", args.file, str(out)], check=True)
    with wave.open(str(out)) as w:
        seconds = w.getnframes() / w.getframerate()
    if not 5 <= seconds <= 40:
        out.unlink()
        raise SystemExit(f"ההקלטה באורך {seconds:.0f} שניות. צריך 10 עד 30.")
    out.replace(cfg.data / "voice.wav")
    print("נשמר. עכשיו: ./start.command cheap")


def cmd_voices(cfg, _):
    """משמיע אותם משפטים בכל קול, כדי לבחור באוזן."""
    import threading
    import time

    from .audio import Player
    from .local import SAMPLES, KokoroVoice, SmokyVoice
    from .metrics import Metrics
    from .voice import MacVoice, OpenAIVoice

    metrics, player = Metrics(cfg.data, cfg.prices), Player()
    options = [("הצרוד, חינמי על המק (VoxCPM2)", SmokyVoice(cfg))] if SmokyVoice.ready() else []
    options += [("חינמי על המק (Kokoro)", KokoroVoice()), ("כרמית של המק", MacVoice())]
    if cfg.api_key:
        options.append(("OpenAI", OpenAIVoice(cfg, metrics)))
    for name, voice in options:
        print(f"\n{name}")
        try:
            voice.warm()
            for text in SAMPLES:
                t, first = time.monotonic(), None
                for pcm in voice.stream(text):
                    first = first or time.monotonic() - t
                    player.play(pcm)
                if voice.last_usd:
                    metrics.log(route="voices", usd=round(voice.last_usd, 6))
                print(f"  {text}  (התחיל אחרי {first:.1f} שנ')")
                player.wait(threading.Event())
                time.sleep(0.4)
        except Exception as e:
            print(f"  לא עבד: {type(e).__name__}: {e}")
        voice.close()
    player.close()


def cmd_text(cfg, _):
    """שיחה בהקלדה בטרמינל, עם הפרצוף בחלון. כאן אין צורך בשם."""
    import os
    import threading

    from .app import window
    from .speaker import SilentSpeaker

    engine, metrics = build(cfg, SilentSpeaker())
    stop = threading.Event()

    def chat():
        try:
            engine.start()
            while True:
                text = input("> ").strip()
                if text:
                    engine.handle(text)
        except EOFError:
            pass
        finally:
            stop.set()

    try:
        window(engine, stop, {"text": ""}, lambda: 0.0, threading.Thread(target=chat, daemon=True).start)
    except KeyboardInterrupt:
        pass
    print("\n" + metrics.summary(), flush=True)
    os._exit(0)  # החוט של ההקלדה עדיין מחכה לקלט, ויציאה רגילה הייתה נתקעת עליו


def record_all(cfg, voice, cache, metrics, report) -> float:
    """מקליט את הרפלקסים שעוד לא הוקלטו בקול הזה. מחזיר את העלות."""
    todo = [t for lines in cfg.reflexes.values() for t in lines if not cache.get(voice.id, t)]
    total = 0.0
    for i, text in enumerate(todo, 1):
        if metrics.today_usd() >= cfg.daily_limit_usd:
            print("הגענו לתקרה היומית. ההקלטה תמשיך מאותו מקום בפעם הבאה.")
            break
        report(i, len(todo))
        try:
            pcm = b"".join(voice.stream(text))
        finally:
            if voice.last_usd:
                metrics.log(route="record", usd=round(voice.last_usd, 6))
            total += voice.last_usd
        cache.put(voice.id, text, pcm)
    return total


def cmd_record(cfg, _):
    from .metrics import Metrics
    from .voice import Cache

    metrics = Metrics(cfg.data, cfg.prices)
    voice = pick_voice(cfg, metrics)
    usd = record_all(cfg, voice, Cache(cfg.data), metrics, lambda i, n: print(f"{i}/{n}"))
    voice.close()
    print(f"מוכן. עלות: {usd:.4f}$")


def cmd_check_wake(cfg, args):
    """בודק הקלטות מהרכב: האם ג'קי היה עונה. שם הקובץ מתחיל ב'אל' או ב'על'."""
    import subprocess
    import tempfile
    import unicodedata
    import wave
    from pathlib import Path

    import numpy as np

    from .addressing import Address, classify
    from .stt import LocalSTT

    stt, good, total = LocalSTT(cfg.local_stt_model), 0, 0
    files = sorted(p for p in Path(args.folder).iterdir() if p.suffix.lower() in (".m4a", ".wav", ".mp3", ".aiff", ".caf"))
    for p in files:
        name = unicodedata.normalize("NFC", p.name)
        if not name.startswith(("אל", "על")):
            print(f"מדלג על {name}: השם צריך להתחיל ב'אל' או ב'על'")
            continue
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "a.wav"
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(p), str(out)], check=True)
            with wave.open(str(out)) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        text = stt.transcribe(pcm)
        ok = (classify(text) is Address.TO) == name.startswith("אל")
        good, total = good + ok, total + 1
        print(f"{'✓' if ok else '✗'} {name}: {text}")
    print(f"\n{good} מתוך {total} נכונים")


def cmd_stats(cfg, _):
    from .metrics import Metrics

    print(Metrics(cfg.data, cfg.prices).summary())


def cmd_faces(cfg, args):
    """שומר תמונה של כל הפרצופים."""
    import os

    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame

    from .app import led_surface
    from .face import MOODS, STATES, H, W, render

    pygame.display.init()
    names = MOODS if args.moods else STATES + MOODS
    cell, gap, rows = 8, 16, -(-len(names) // 3)
    sheet = pygame.Surface((3 * W * cell + 4 * gap, rows * H * cell + (rows + 1) * gap))
    sheet.fill((40, 40, 46))
    for i, s in enumerate(names):
        sheet.blit(led_surface(pygame, render(s, 1, 0.6 if s == "speaking" else 0), cell),
                   (gap + (i % 3) * (W * cell + gap), gap + (i // 3) * (H * cell + gap)))
    pygame.image.save(sheet, args.out)
    print(args.out)


def cmd_doctor(cfg, _):
    from .doctor import run

    run(cfg)


def main():
    ap = argparse.ArgumentParser(prog="jackie")
    sub = ap.add_subparsers(dest="cmd")
    for name, fn in (("run", cmd_run), ("text", cmd_text), ("record", cmd_record), ("stats", cmd_stats), ("doctor", cmd_doctor), ("voices", cmd_voices)):
        sub.add_parser(name).set_defaults(fn=fn)
    for name, fn in (("free", cmd_free), ("cheap", cmd_cheap)):
        p = sub.add_parser(name)
        p.add_argument("--text", action="store_true", help="הקלדה במקום דיבור")
        p.add_argument("--voice", choices=("smoky", "kokoro", "mac"), default="smoky")
        p.set_defaults(fn=fn)
    p = sub.add_parser("clone")
    p.add_argument("file", nargs="?", help="הקלטה. בלי קובץ: חזרה לקול המובנה")
    p.set_defaults(fn=cmd_clone)
    p = sub.add_parser("check-wake")
    p.add_argument("folder")
    p.set_defaults(fn=cmd_check_wake)
    p = sub.add_parser("faces")
    p.add_argument("--out", default="faces.png")
    p.add_argument("--moods", action="store_true", help="רק הפרצופים המצחיקים")
    p.set_defaults(fn=cmd_faces)
    args = ap.parse_args()
    from .config import load

    getattr(args, "fn", cmd_run)(load(), args)


if __name__ == "__main__":
    sys.exit(main())
