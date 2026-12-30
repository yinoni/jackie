"""החלון עם הפרצוף, והלולאה של ההאזנה."""
import os
import sys
import threading
import time

import numpy as np

from .face import H, W, Fader

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
CELL = 14
HOLD_MIN_S, HOLD_MAX_S = 0.4, 120  # לחיצה קצרה מזה היא לא דיבור; החזקה ארוכה מזה נשלחת לבד


def led_surface(pygame, img: np.ndarray, cell: int = CELL):
    """כל פיקסל כנורת לד עגולה."""
    surf = pygame.Surface((W * cell, H * cell))
    surf.fill((8, 8, 10))
    for y in range(H):
        for x in range(W):
            c = tuple(int(v) for v in img[y, x])
            pygame.draw.circle(surf, c if any(c) else (22, 22, 26),
                               (x * cell + cell // 2, y * cell + cell // 2), int(cell * 0.42))
    return surf


def listen_loop(engine, stt, cloud, mic, stop: threading.Event, status: dict, record=None) -> None:
    """חוט אחד לכל ההאזנה, התמלול והתשובה. בזמן שג'קי מדבר המיקרופון מושלך."""
    import queue

    from .audio import FRAME, MIC_RATE, Segmenter

    try:
        status["text"] = "טוען תמלול מקומי. בפעם הראשונה זה מוריד בערך 1.6 ג'יגה"
        stt.warm()
        engine.speaker.connect()  # קודם בודקים איזה קול זמין, כדי להקליט בו
        if record:
            record(lambda i, n: status.update(text=f"מקליט משפטים בקול שלו, פעם אחת בלבד: {i} מתוך {n}"))
        status["text"] = ""
        engine.start()
        mic.drain()
        seg = Segmenter()
        started, guess, stt_ms = 0.0, None, 0

        held, skip = None, 0  # פריימים של לחיצה ארוכה, ופריימים ישנים מלפני הלחיצה

        def transcribe(audio=None) -> str:
            nonlocal stt_ms
            t0 = time.monotonic()
            text = stt.transcribe(seg.audio() if audio is None else audio)
            stt_ms = round((time.monotonic() - t0) * 1000)
            return text

        while not stop.is_set():
            engine.tick()
            try:
                frame = mic.q.get(timeout=0.1)
            except queue.Empty:
                continue
            if engine.hold_pending:  # התחילו להחזיק: מקליטים הכול, בלי מזהה הדיבור
                engine.hold_pending, held = False, []
                fresh = int((time.monotonic() - engine.hold_at) * MIC_RATE / FRAME)
                skip = max(0, mic.q.qsize() + 1 - fresh)
                seg.reset()
            if held is not None:
                if skip:
                    skip -= 1
                    continue
                held.append(frame)
                if engine.held and len(held) < HOLD_MAX_S * MIC_RATE // FRAME:
                    continue
                pcm, held = np.concatenate(held), None
                if len(pcm) < HOLD_MIN_S * MIC_RATE:  # לחיצה קצרה: רק פותח הקשבה, כמו קודם
                    continue
                end = time.monotonic() - mic.q.qsize() * FRAME / MIC_RATE
                text, usd = transcribe(pcm), 0.0
                if text:
                    print(f"שמעתי (לחיצה): {text}")
                    said = text
                    if cloud and not engine.code_mode:
                        try:
                            said = cloud.transcribe(pcm) or text
                        except Exception as e:
                            print(f"[תמלול ענן] {type(e).__name__}: {e}")
                        usd = cloud.last_usd
                    engine.handle(said, end, stt_ms, usd)
                engine.voice_over()
                if not engine.hold_pending:
                    mic.drain()
                seg.reset()
                continue
            event = seg.push(frame)
            if event == "start":
                started, guess = engine.clock() - 0.3, None
                engine.heard_voice()
            elif event == "pause":  # מתמללים כבר עכשיו, ומחליטים לפי הטקסט כמה עוד לחכות
                guess = transcribe()
                seg.limit_ms = engine.patience_ms(guess, started)
            elif event == "resume":
                guess = None
            elif event == "drop":
                engine.voice_over()
            if event != "end":
                continue
            # הפריימים שהצטברו בזמן התמלול הם חלק מההמתנה
            end = time.monotonic() - (seg.quiet + mic.q.qsize()) * FRAME / MIC_RATE
            pcm, text = seg.audio(), guess if guess is not None else transcribe()
            seg.reset()
            said = engine.wants(text, started) if text else None
            if text:  # רק לטרמינל, לא נשמר בשום מקום
                print(f"שמעתי: {text}" + ("" if said else "   (בלי השם, לא עונה)"))
            if said is None:
                engine.voice_over()
                continue
            usd = 0.0
            if cloud and said == text and not engine.code_mode:  # רק אחרי שהשם זוהה כאן
                try:
                    said = cloud.transcribe(pcm) or text
                except Exception as e:
                    print(f"[תמלול ענן] {type(e).__name__}: {e}")
                usd = cloud.last_usd
            if said != text:
                print(f"נשלח: {said}")
            engine.handle(said, end, stt_ms, usd)
            engine.voice_over()
            if not engine.hold_pending:  # לחצו בזמן שענה: לא זורקים את מה שנאמר מאז
                mic.drain()
            seg.reset()
    except Exception as e:
        import traceback

        traceback.print_exc()
        status["text"] = f"נעצר בגלל שגיאה: {type(e).__name__}. הפרטים בטרמינל"


def run(engine, stt, cloud, player, record=None) -> None:
    from .audio import Mic

    mic = Mic()
    stop, status = threading.Event(), {"text": ""}
    worker = threading.Thread(target=listen_loop, args=(engine, stt, cloud, mic, stop, status, record), daemon=True)
    try:
        window(engine, stop, status, lambda: player.level, worker.start)
    finally:
        stop.set()
        engine.cancel.set()
        engine.close()
        mic.close()
        player.close()
    if engine.restart_requested:
        print("מפעיל מחדש עם הקוד המעודכן")
        sys.stdout.flush()
        os.execv(sys.executable, sys.orig_argv)


def window(engine, stop: threading.Event, status: dict, level, ready) -> None:
    """מציג את הפרצוף עד שסוגרים את החלון או ש-stop נדלק. חייב לרוץ בחוט הראשי."""
    from . import sprite

    if sprite.available():  # במק: הדמות בפינת המסך. פרצוף הלד נשאר לרכב
        return sprite.window(engine, stop, status, level, ready)
    import pygame

    pygame.display.init()
    pygame.font.init()
    screen = pygame.display.set_mode((W * CELL, H * CELL + 36))
    pygame.display.set_caption("ג'קי 0.1 · רווח = הכפתור הגדול")
    font = pygame.font.SysFont("arialhebrew,arial,dejavusans", 18)
    from bidi.algorithm import get_display

    ready()
    fader = Fader()
    clock, t0, dim = pygame.time.Clock(), time.monotonic(), 1.0
    try:
        while not stop.is_set():
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                    return
                if ev.type == pygame.MOUSEBUTTONDOWN or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_SPACE):
                    engine.button()
            night = not 6 <= time.localtime().tm_hour < 19
            dim += 0.05 * ((0.45 if night else 1.0) - dim)
            screen.fill((8, 8, 10))
            screen.blit(led_surface(pygame, fader.frame(engine.face, time.monotonic() - t0, level(), dim)), (0, 0))
            note = status["text"] or ("מצב אורחים" if engine.guests else "")
            if note:
                label = font.render(get_display(note), True, (150, 150, 160))
                screen.blit(label, label.get_rect(center=(W * CELL // 2, H * CELL + 18)))
            pygame.display.flip()
            clock.tick(20)
    finally:
        pygame.quit()
