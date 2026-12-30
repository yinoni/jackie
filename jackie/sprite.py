"""ג'קי כדמות קטנה בפינת המסך: חלון AppKit שקוף, בלי מסגרת, שלא גונב את המקלדת."""
import math
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import arcade, celebrate, files, game, race
from .engine import FILES_ASK
from .face import MOODS

ART = Path(__file__).resolve().parent.parent / "content" / "art"
FACES = ART / "face"              # המראה הנוכחי: פרצוף עגול. נוצר ב-content/art/draw_face.py
HEIGHT, WIDTH = 135, 135          # נקודות, הציורים ריבועיים (600×600)
BUBBLE = 64                       # מקום מעל הראש להודעות
MENU_W, ROW = 84, 26              # תפריט הצד: רוחב וגובה שורה
MENU_LINGER = 0.6                 # שניות שהתפריט נשאר פתוח אחרי שהעכבר יצא
PEEK = WIDTH / 2 + 12             # כמה ממנו נשאר על המסך כשהוא ישן: הגב עד קצת אחרי האמצע
POSES = {"noticing": "listen", "listening": "listen", "thinking": "think", "sleeping": "sleep"}


def pose(face: str, state: str, level: float) -> str:
    """איזה ציור מתאים. מצב רוח מוחזר גם בזמן דיבור, אז לכל מצב רוח יש גם ציורי דיבור עם אותו פרצוף."""
    if state == "speaking":
        talk = "talk-0" if level < 0.12 else "talk-1" if level < 0.4 else "talk-2"
        return f"{face}-{talk}" if face in MOODS else talk
    if state == "thinking":
        return "think"
    return face if face in MOODS else POSES.get(face, "idle")


def typing_pose(now: float, state: str, level: float) -> str:
    """מקליד על הלפטופ בזמן שסוכן הקוד עובד: הידיים מתחלפות, האור מהמסך מהבהב לפעמים, והפה זז כשהוא מדבר."""
    hands = "ab"[int(now / 0.14) % 2]
    beat = now % 3.2
    dim = "-dim" if 1.0 <= beat < 1.12 or 2.2 <= beat < 2.6 else ""
    talk = ""
    if state == "speaking":
        talk = "" if level < 0.12 else "-talk-1" if level < 0.4 else "-talk-2"
    return f"typing-{hands}{dim}{talk}"


DONE_NOTE = "✓ סיימתי"
CHEER_S = 3.0  # שניות של אגודל למעלה כשהמשימה נגמרת


SPACE, OPTION, SHIFT = 49, 0x0800, 0x0200
SHORTCUTS = {"⌥רווח": (SPACE, OPTION), "⌥⇧רווח": (SPACE, OPTION | SHIFT)}


def may_record() -> bool:
    """בלי ההרשאה, צילום של כל המסך "מצליח" אבל מחזיר רק רקע ושורת תפריטים. סימון ביד עובד גם בלעדיה."""
    import ctypes

    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cg.CGPreflightScreenCaptureAccess.restype = cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
    return cg.CGPreflightScreenCaptureAccess() or cg.CGRequestScreenCaptureAccess()


def screen_jpeg() -> bytes | None:
    """כל המסך הראשי, מוקטן ל-1024, בלי להסתיר את ג'קי: אפשר לקרוא לזה מכל חוט. None בלי הרשאת הקלטת מסך."""
    if not may_record():
        return None
    with tempfile.TemporaryDirectory() as folder:
        shot = Path(folder) / "screen.jpg"
        subprocess.run(["screencapture", "-x", "-m", "-t", "jpg", shot], capture_output=True)
        if not shot.exists():
            return None
        subprocess.run(["sips", "-Z", "1024", shot], capture_output=True)
        return shot.read_bytes()


def hotkeys(actions: dict, released: dict | None = None):
    """קיצורים מכל אפליקציה, דרך מנגנון הקיצורים הגלובליים של macOS שלא צריך הרשאות.
    actions: {שם מ-SHORTCUTS: פונקציה}. מחזיר (handler, תפוסים): צריך להחזיק ב-handler כל עוד הקיצורים פעילים,
    ו"תפוסים" הם השמות שאפליקציה אחרת כבר לקחה. released: {שם: פונקציה} לשחרור המקש."""
    import ctypes

    carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    code = lambda four: int.from_bytes(four, "big")

    class Spec(ctypes.Structure):
        _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]

    class HotKeyID(ctypes.Structure):
        _fields_ = [("sig", ctypes.c_uint32), ("id", ctypes.c_uint32)]

    names, released = list(actions), released or {}

    def on_press(_, event, __):
        which = HotKeyID()
        carbon.GetEventParameter(event, code(b"----"), code(b"hkid"), None, ctypes.sizeof(which), None,
                                 ctypes.byref(which))
        try:
            if carbon.GetEventKind(event) == 6:  # kEventHotKeyReleased
                if names[which.id] in released:
                    released[names[which.id]]()
            else:
                actions[names[which.id]]()
        except Exception as e:
            print(f"[{names[which.id]}] {type(e).__name__}: {e}")
        return 0

    handler = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(on_press)
    carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
    carbon.GetEventKind.argtypes, carbon.GetEventKind.restype = [ctypes.c_void_p], ctypes.c_uint32
    carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                           ctypes.c_void_p, ctypes.c_void_p]
    carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p,
                                           ctypes.c_uint32, ctypes.c_void_p]
    carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                         ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
    target = carbon.GetApplicationEventTarget()
    kinds = (Spec * 2)(Spec(code(b"keyb"), 5), Spec(code(b"keyb"), 6))  # kEventHotKeyPressed, kEventHotKeyReleased
    carbon.InstallEventHandler(target, handler, 2, kinds, None, None)
    taken = [name for i, name in enumerate(names)
             if carbon.RegisterEventHotKey(*SHORTCUTS[name], HotKeyID(code(b"JCKI"), i), target, 0,
                                           ctypes.byref(ctypes.c_void_p()))]
    return handler, taken


def available() -> bool:
    try:
        import AppKit  # noqa: F401
        return True
    except ImportError:
        return False


def window(engine, stop: threading.Event, status: dict, level, ready) -> None:
    """כמו app.window, רק כדמות. חייב לרוץ בחוט הראשי."""
    import AppKit
    import Quartz  # noqa: F401 — registers CGColorRef/CALayer bridge metadata before .CGColor()
    import objc
    from Foundation import NSURL, NSObject, NSTimer, NSUserDefaults

    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # בלי אייקון ב-Dock
    images = {p.stem: AppKit.NSImage.alloc().initWithContentsOfFile_(str(p)) for p in FACES.glob("*.png")}
    images.update({"code-" + p.stem: AppKit.NSImage.alloc().initWithContentsOfFile_(str(p))
                   for p in (FACES / "code").glob("*.png")})
    app.setApplicationIconImage_(images["idle"])  # הפרצוף במקום הסמל של פייתון בחלונות של ג'קי

    def new_alert():
        """חלון התראה עם הפרצוף של ג'קי. NSAlert לוקח את הסמל מהחבילה של פייתון, אז קובעים אותו ישירות."""
        alert = AppKit.NSAlert.alloc().init()
        alert.setIcon_(app.applicationIconImage())
        return alert
    prefs = NSUserDefaults.standardUserDefaults()
    width, height = 220, HEIGHT + BUBBLE

    class Body(AppKit.NSImageView):
        def acceptsFirstMouse_(self, event):
            return True

        def mouseEntered_(self, event):
            ticker.done = False  # ראית שסיימתי
            zzz.setHidden_(ticker.asleep)
            eyes.setHidden_(ticker.asleep or not engine.can_see)
            hush.setHidden_(ticker.asleep)

        def mouseExited_(self, event):
            zzz.setHidden_(True)
            eyes.setHidden_(True)
            hush.setHidden_(True)

        def mouseDown_(self, event):
            self.grab, self.moved = AppKit.NSEvent.mouseLocation(), False

        def mouseDragged_(self, event):
            if ticker.asleep:
                return
            now, f = AppKit.NSEvent.mouseLocation(), self.window().frame()
            dx, dy = now.x - self.grab.x, now.y - self.grab.y
            self.moved = self.moved or abs(dx) + abs(dy) > 3
            self.window().setFrameOrigin_((f.origin.x + dx, f.origin.y + dy))
            self.grab = now

        def mouseUp_(self, event):
            if self.moved:
                o = self.window().frame().origin
                prefs.setObject_forKey_([o.x, o.y], "jackie.origin")
            elif ticker.asleep:
                ticker.wake()
            elif event.clickCount() == 2:  # לחיצה כפולה: משחק. הלחיצה הראשונה שלה לא מפעילה הקלטה
                ticker.click_at = 0.0
                toggle_play()
            elif event.clickCount() == 1:  # מחכים לראות שזו לא תחילת לחיצה כפולה
                ticker.click_at = time.monotonic() + min(AppKit.NSEvent.doubleClickInterval(), 0.35)

        def draggingEntered_(self, info):
            return AppKit.NSDragOperationCopy if engine.can_see else AppKit.NSDragOperationNone

        def draggingUpdated_(self, info):  # NSImageView עונה כאן "לא" כשהוא לא editable, אז עונים בעצמנו
            return self.draggingEntered_(info)

        def prepareForDragOperation_(self, info):
            return engine.can_see

        def performDragOperation_(self, info):
            only_files = {AppKit.NSPasteboardURLReadingFileURLsOnlyKey: True}
            urls = info.draggingPasteboard().readObjectsForClasses_options_([NSURL], only_files) or []
            ticker.drop([url.path() for url in urls])
            return True

        def rightMouseDown_(self, event):
            menu = AppKit.NSMenu.alloc().init()
            menu.addItemWithTitle_action_keyEquivalent_("Code Mode", "code:", "").setTarget_(ticker)
            if engine.code_mode:
                menu.addItemWithTitle_action_keyEquivalent_("Stop Task", "stopCode:", "").setTarget_(ticker)
                auto_on = engine.coding_agent and engine.coding_agent.permission_mode == "auto"
                menu.addItemWithTitle_action_keyEquivalent_("Auto Mode", "autoCode:", "").setTarget_(ticker)
                menu.itemArray()[-1].setState_(AppKit.NSControlStateValueOn if auto_on else AppKit.NSControlStateValueOff)
                menu.addItemWithTitle_action_keyEquivalent_("Session Details", "details:", "").setTarget_(ticker)
                menu.addItemWithTitle_action_keyEquivalent_("End Session", "endCode:", "").setTarget_(ticker)
            menu.addItemWithTitle_action_keyEquivalent_("יציאה", "quit:", "").setTarget_(ticker)
            AppKit.NSMenu.popUpContextMenu_withEvent_forView_(menu, event, self)

    class Ticker(NSObject):
        def tick_(self, _):
            if time.monotonic() >= self.prune_at:
                self.prune_at = time.monotonic() + 30
                try:
                    engine.last_code_session()  # expire the bookmark even when Code Mode is closed
                except OSError as exc:
                    print(f"[session cleanup] {type(exc).__name__}: {exc}")
            agent = engine.coding_agent
            if self.approval_alert and (stop.is_set() or not agent or agent.approval is not self.approval_request):
                app.abortModal()
            if self.end_pending and not engine.busy:
                engine.leave_code()
                self.end_pending = False
            if stop.is_set():
                app.stop_(None)  # run() חוזר רק אחרי אירוע, אז שולחים אחד ריק
                app.postEvent_atStart_(AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                    AppKit.NSEventTypeApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0), True)
                return
            if self.click_at and time.monotonic() >= self.click_at:
                self.click_at = 0.0
                engine.button()
            if engine.play:
                wanted, engine.play = engine.play, None
                if self.asleep and wanted == "start":
                    self.wake()
                if wanted == "stop":
                    menu.close()
                    play.stop()
                    racing.stop()
                elif not (play.running or racing.running):
                    choice, engine.game_choice = engine.game_choice, None
                    start_game(choice) if choice else menu.show("race" if task_running() else None)
            if self.asleep:
                self.armed = self.armed or engine.state == "awake"  # התור שהשתקנו עוד נגמר
                if engine.addressed or (self.armed and engine.state != "awake"):
                    self.wake()  # קראו לו בשם
            status_now = agent.status if engine.code_mode and agent else None
            if status_now == "working":
                self.was_working, self.done = True, False
            elif self.was_working and status_now != "approval":  # המשימה נגמרה
                self.was_working = False
                if status_now == "ready" and not self.user_stopped:
                    self.done, self.cheer_until = True, time.monotonic() + CHEER_S
                    if not self.asleep:
                        party.start()
                    if not getattr(engine.speaker, "muted", False):
                        celebrate.chime()
                self.user_stopped = False
            name = "back" if self.asleep else pose(engine.face, engine.state, level())
            fun = play.pose() or racing.pose()
            if not self.asleep and fun and engine.state != "speaking":
                name = fun
            elif not self.asleep and status_now == "working":
                name = typing_pose(time.monotonic(), engine.state, level())
            elif not self.asleep and time.monotonic() < self.cheer_until and engine.state != "speaking":
                name = "king"
            if engine.code_mode:
                name = "code-" + name
            if name != self.shown:  # מחליפים תמונה רק כשהיא משתנה, אז בשקט כמעט אין עבודה
                body.setImage_(images[name])
                self.shown = name
            if not engine.code_mode:
                self.done = False
            note = status["text"] or (DONE_NOTE if self.done else "") \
                or (self.note if time.monotonic() < self.note_until else "") \
                or ("🎙️" if engine.state == "awake" and engine.clock() < engine.open_until else "") \
                or ("מצב אורחים" if engine.guests else "")
            if engine.code_mode != self.icon_code:  # במצב קוד: הפרצוף עם הכובע
                self.icon_code = engine.code_mode
                app.setApplicationIconImage_(images["code-idle" if engine.code_mode else "idle"])
            retitle(code, "☕ Code" if engine.code_mode else "⌨ Code")
            for control in code_controls:
                control.setHidden_(not engine.code_mode)
            auto_on = bool(engine.code_mode and agent and agent.permission_mode == "auto")
            retitle(auto, "Auto: On" if auto_on else "Auto: Off")
            self.menu()
            if engine.code_mode and agent:
                labels = {"connecting": "מתחבר", "working": "עובד", "approval": "ממתין לאישור",
                          "closing": "סוגר", "disconnected": "מנותק", "error": "שגיאה"}  # "מוכן" לא מוצג — שקט = הכול תקין
                code_note = labels.get(agent.status, "" if agent.status == "ready" else agent.status)
                note = f"{note}\n{code_note}".strip()
                code.setToolTip_(f"Claude Code · {agent.project}\n{agent.error or agent.status}")
            if self.done and note.startswith(DONE_NOTE):  # התגית של "סיימתי": מסגרת ירוקה שנושמת עד שרואים אותה
                breath = (math.sin(time.monotonic() * math.tau / 1.8) + 1) / 2
                pill.layer().setBorderWidth_(1.5)
                pill.layer().setBorderColor_(AppKit.NSColor.colorWithRed_green_blue_alpha_(0.37, 0.81, 0.53, 0.6 + 0.4 * breath).CGColor())
                pill.layer().setShadowColor_(AppKit.NSColor.colorWithRed_green_blue_alpha_(0.37, 0.81, 0.53, 1).CGColor())
                pill.layer().setShadowOpacity_(0.5 * breath)
                pill.layer().setShadowRadius_(6)
                pill.layer().setShadowOffset_((0, 0))
            elif pill.layer().borderWidth():
                pill.layer().setBorderWidth_(0)
                pill.layer().setShadowOpacity_(0)
            if note != bubble.stringValue():
                bubble.setStringValue_(note)
                fit = bubble.cell().cellSizeForBounds_(((0, 0), (width - 24, BUBBLE - 12)))
                w, h = min(width - 24, fit.width + 2), min(BUBBLE - 12, fit.height)
                cx = width - WIDTH / 2  # מעל מרכז הגוף
                pill.setFrame_(((max(0, min(width - w - 12, cx - w / 2 - 6)), HEIGHT + 2), (w + 12, h + 6)))
                bubble.setFrame_(((6, 3), (w, h)))
                pill.setHidden_(not note)
            if engine.code_mode and agent and agent.approval and not self.dialog:
                self.permission(agent)

        @objc.python_method
        def menu(self):
            """פותח את תפריט הצד כשהעכבר על הגוף, ומשאיר אותו פתוח כל עוד העכבר עליו או על הגוף."""
            shown = [r for r in rows if not r.isHidden()]
            menu_h = len(shown) * ROW + 8
            top = min(height, max(HEIGHT - 12, menu_h))  # הפרצוף נמוך מהתפריט: מרימים אותו כדי שלא ייחתך בתחתית החלון
            side.setFrameSize_((MENU_W, menu_h))
            for i, r in enumerate(shown):
                r.setFrame_(((4, side.frame().size.height - 4 - (i + 1) * ROW), (MENU_W - 8, ROW - 2)))
            mouse, now = AppKit.NSEvent.mouseLocation(), time.monotonic()
            on_body = AppKit.NSPointInRect(mouse, panel.convertRectToScreen_(body.frame()))
            on_menu = self.menu_open and AppKit.NSPointInRect(mouse, panel.convertRectToScreen_(side.frame()))
            if (on_body or on_menu) and not self.asleep:
                self.menu_seen = now
            want = not self.asleep and (self.dialog or now - self.menu_seen < MENU_LINGER)
            for r in shown:  # השורה שמתחת לעכבר מודגשת
                hot = on_menu and AppKit.NSPointInRect(mouse, panel.convertRectToScreen_(side.convertRect_toView_(r.frame(), None)))
                r.layer().setBackgroundColor_(AppKit.NSColor.colorWithWhite_alpha_(1, 0.18 if hot else 0).CGColor())
            if want == self.menu_open:
                if not want:
                    side.setFrameOrigin_((-12, top - side.frame().size.height))
                return
            self.menu_open = want
            if want:
                side.setFrameOrigin_((-12, top - side.frame().size.height))
                side.setHidden_(False)
            def animate(context):
                context.setDuration_(0.18)
                side.animator().setAlphaValue_(1 if want else 0)
                side.animator().setFrameOrigin_((0 if want else -12, top - side.frame().size.height))
            def done():
                if not self.menu_open:
                    side.setHidden_(True)  # שקוף לגמרי לא אמור לתפוס לחיצות
            AppKit.NSAnimationContext.runAnimationGroup_completionHandler_(animate, done)

        @objc.python_method
        def message(self, title, text):
            alert = new_alert()
            alert.setMessageText_(title)
            alert.setInformativeText_(text)
            alert.addButtonWithTitle_("OK")
            self.dialog = True
            try:
                app.activateIgnoringOtherApps_(True)
                alert.runModal()
            finally:
                self.dialog = False

        @objc.python_method
        def text_alert(self, title, text, buttons):
            alert = new_alert()
            alert.setMessageText_(title)
            scroll = AppKit.NSScrollView.alloc().initWithFrame_(((0, 0), (560, 280)))
            scroll.setHasVerticalScroller_(True)
            view = AppKit.NSTextView.alloc().initWithFrame_(((0, 0), (540, 280)))
            view.setEditable_(False)
            view.setSelectable_(True)
            view.setVerticallyResizable_(True)
            view.setMaxSize_((540, 10_000_000))
            view.setAutoresizingMask_(AppKit.NSViewWidthSizable)
            view.textContainer().setContainerSize_((540, 10_000_000))
            view.textContainer().setWidthTracksTextView_(True)
            view.setFont_(AppKit.NSFont.userFixedPitchFontOfSize_(12))
            view.setString_(text)
            scroll.setDocumentView_(view)
            alert.setAccessoryView_(scroll)
            for label in buttons:
                alert.addButtonWithTitle_(label)
            return alert

        @objc.python_method
        def permission(self, agent):
            import json

            request = agent.approval
            warning = f"{request.note}\n\n" if request.note else ""
            text = f"{warning}Project: {agent.project}\nTool: {request.tool}\n\n{json.dumps(request.inputs, ensure_ascii=False, indent=2)}\n\nApproval is for this action only; unanswered requests expire after two minutes."
            alert = self.text_alert(request.title, text, ["Deny", "Allow once"])
            self.dialog, self.approval_alert, self.approval_request = True, alert, request
            try:
                app.activateIgnoringOtherApps_(True)
                result = alert.runModal()
                agent.decide(request.id, result == AppKit.NSAlertSecondButtonReturn and not stop.is_set())
            finally:
                self.dialog, self.approval_alert, self.approval_request = False, None, None

        @objc.typedSelector(b"v@:@")
        def code_(self, _):
            if self.dialog:
                return
            if engine.code_mode:
                self.endCode_(None)
                return
            if engine.busy or engine.state != "awake":
                self.message("Code Mode", "Wait for the current reply to finish first.")
                return
            if engine.guests:
                self.message("Code Mode", "Exit guest mode before opening your project.")
                return
            try:
                saved = engine.last_code_session()
            except OSError as exc:
                self.message("Code Mode", f"Could not read the saved session: {exc}")
                return
            alert = new_alert()
            alert.setMessageText_("מצב קוד")
            if saved:
                import datetime as dt
                used = dt.datetime.fromtimestamp(saved["last_used"]).strftime("%H:%M")
                expires = dt.datetime.fromtimestamp(saved["expires_at"]).strftime("%H:%M")
                alert.setInformativeText_(
                    f"סשן אחרון · Claude Code\n{saved['project']}\nפעילות אחרונה: {used} · זמין עד {expires}\n\n"
                    "להמשיך עם ההקשר הקודם, או לבחור פרויקט ולהתחיל שיחה חדשה? הסשן נשמר לשש שעות ללא פעילות.")
            else:
                alert.setInformativeText_("אין סשן שמור זמין. אפשר לבחור פרויקט ולהתחיל שיחה חדשה.\nסשן אחרון נשמר עד שש שעות ללא פעילות, ללא רשימת היסטוריה.")
            alert.addButtonWithTitle_("המשך סשן אחרון")
            alert.addButtonWithTitle_("סשן חדש")
            alert.addButtonWithTitle_("ביטול")
            alert.buttons()[0].setEnabled_(bool(saved))
            if not saved:
                alert.buttons()[0].setKeyEquivalent_("")
                alert.buttons()[1].setKeyEquivalent_("\r")
            self.dialog = True
            try:
                app.activateIgnoringOtherApps_(True)
                result = alert.runModal()
            finally:
                self.dialog = False
            if result == AppKit.NSAlertFirstButtonReturn and saved:
                try:
                    engine.resume_last_code(expected_session=saved["session"])
                    prefs.setObject_forKey_(saved["project"], "jackie.code.project")
                except Exception as exc:
                    self.message("לא ניתן להמשיך את הסשן", str(exc))
                return
            if result == AppKit.NSAlertSecondButtonReturn:
                self.new_code()

        @objc.python_method
        def new_code(self):
            picker = AppKit.NSOpenPanel.openPanel()
            picker.setCanChooseDirectories_(True)
            picker.setCanChooseFiles_(False)
            picker.setAllowsMultipleSelection_(False)
            picker.setTitle_("Code Mode — choose Claude's project")
            picker.setPrompt_("Connect Claude")
            picker.setMessage_("First choose the project folder Claude should work on, then click Connect Claude. The connection runs inside Jackie; no separate Claude window opens. Only choose a project you trust. Claude usage and voice may have separate costs.")
            previous = prefs.stringForKey_("jackie.code.project")
            folder = Path(previous) if previous and Path(previous).is_dir() else ART.parent.parent
            picker.setDirectoryURL_(NSURL.fileURLWithPath_(str(folder)))
            self.dialog = True
            try:
                app.activateIgnoringOtherApps_(True)
                accepted = picker.runModal() == AppKit.NSModalResponseOK
            finally:
                self.dialog = False
            if accepted:
                project = picker.URL().path()
                try:
                    engine.enter_code(project)
                    prefs.setObject_forKey_(project, "jackie.code.project")
                except Exception as exc:
                    self.message("Could not connect", str(exc))

        @objc.typedSelector(b"v@:@")
        def stopCode_(self, _):
            self.user_stopped = self.was_working  # עצירה ביד היא לא "סיימתי"
            engine.stop_code_task()

        @objc.typedSelector(b"v@:@")
        def autoCode_(self, _):
            """Auto mode: a Claude classifier approves or denies each action instead of asking."""
            agent = engine.coding_agent
            if self.dialog or not engine.code_mode or not agent:
                return
            turning_on = agent.permission_mode != "auto"
            if turning_on:
                alert = new_alert()
                alert.setMessageText_("Turn on Auto Mode?")
                alert.setInformativeText_(
                    f"Project: {agent.project}\n\nClaude's safety classifier will approve or deny each action "
                    "instead of asking you. Approved actions run without a prompt, including file edits and "
                    "commands, and there is no sandbox limiting them to the project folder. "
                    "Actions the classifier could not check still ask you. Turn it off any time.")
                alert.addButtonWithTitle_("Cancel")
                alert.addButtonWithTitle_("Turn on")
                self.dialog = True
                try:
                    app.activateIgnoringOtherApps_(True)
                    accepted = alert.runModal() == AppKit.NSAlertSecondButtonReturn
                finally:
                    self.dialog = False
                if not accepted:
                    return
            try:
                future = agent.set_auto(turning_on)
            except Exception as exc:
                self.message("Auto Mode", str(exc))
                return

            def done(result):
                if result.cancelled() or result.exception():
                    self.note = "אוטו לא הופעל, הפרטים ב-Details" if turning_on else "לא הצלחתי לכבות אוטו, הפרטים ב-Details"
                elif turning_on and result.result() != "auto":
                    self.note = f"קלוד נשאר במצב {result.result()}"
                else:
                    self.note = "אוטו פועל" if result.result() == "auto" else "אוטו כבוי, חוזר לשאול"
                self.note_until = time.monotonic() + 6
            future.add_done_callback(done)

        @objc.typedSelector(b"v@:@")
        def endCode_(self, _):
            if self.dialog:
                return
            if engine.busy or (engine.coding_agent and engine.coding_agent.status in ("working", "approval")):
                alert = new_alert()
                alert.setMessageText_("Stop work and end the coding session?")
                alert.setInformativeText_("File changes already made will stay. Ending the session does not undo them.")
                alert.addButtonWithTitle_("Keep working")
                alert.addButtonWithTitle_("Stop and end")
                self.dialog = True
                try:
                    result = alert.runModal()
                finally:
                    self.dialog = False
                if result != AppKit.NSAlertSecondButtonReturn:
                    return
                self.user_stopped = self.was_working
                engine.stop_code_task()
                self.end_pending = True
            else:
                engine.leave_code()

        @objc.typedSelector(b"v@:@")
        def details_(self, _):
            if self.dialog or not engine.coding_agent:
                return
            agent = engine.coding_agent
            text = f"Backend: Claude Code\nProject: {agent.project}\nStatus: {agent.status}\nPermission mode: {agent.permission_mode}\nSession: {agent.session_id or 'not started'}\n{agent.error or ''}\n\n" + "\n\n".join(list(agent.log))
            alert = self.text_alert("Coding session details", text, ["Close"])
            self.dialog = True
            try:
                alert.runModal()
            finally:
                self.dialog = False

        @objc.typedSelector(b"v@:@")
        def restart_(self, _):
            if self.dialog:
                return
            if engine.busy:
                engine.stop_code_task()  # משימה באמצע נעצרת, ההקשר של הסשן נשאר
            engine.save_for_restart()
            self.note, self.note_until = "מפעיל מחדש…", time.monotonic() + 30
            stop.set()

        @objc.typedSelector(b"v@:@")
        def quit_(self, _):
            stop.set()

        @objc.typedSelector(b"v@:@")
        def sleep_(self, _):
            """מסתובב והולך לקצה המסך, ומשאיר בחוץ רק את הגב."""
            engine.sleep()
            play.stop()
            racing.stop()
            menu.close()
            self.asleep, self.armed, self.home = True, False, panel.frame().origin
            zzz.setHidden_(True)
            hush.setHidden_(True)
            self.tick_(None)
            edge = (panel.screen() or AppKit.NSScreen.mainScreen()).visibleFrame()
            slide((edge.origin.x + edge.size.width - (width - WIDTH) - PEEK, self.home.y))

        @objc.typedSelector(b"v@:@")
        def hush_(self, _):  # הכפתור 🔇/🔊: משתיק או מחזיר את הקול
            muted = not getattr(engine.speaker, "muted", False)
            set_muted = getattr(engine.speaker, "set_muted", None)
            if set_muted:
                set_muted(muted)
            hush.setTitle_("🔇" if muted else "🔊")
            hush.setToolTip_("להחזיר את הקול" if muted else "להשתיק")

        @objc.typedSelector(b"v@:@")
        def look_(self, _):  # הכפתור 👀: כל המסך
            self.capture(False)

        @objc.python_method
        def capture(self, area: bool):
            """מצלם בלעדיו, ומקשיב לשאלה שתבוא איתו. area: סימון כמו ⌘⇧4, רווח = חלון, Esc = כל המסך."""
            panel.orderOut_(None)
            with tempfile.TemporaryDirectory() as folder:
                shot = Path(folder) / "screen.jpg"
                if area:
                    subprocess.run(["screencapture", "-x", "-i", "-o", "-t", "jpg", shot], capture_output=True)
                if not shot.exists() and may_record():  # Esc בסימון, או הכפתור
                    subprocess.run(["screencapture", "-x", "-m", "-t", "jpg", shot], capture_output=True)
                panel.orderFrontRegardless()
                if not shot.exists():
                    self.note, self.note_until = "צריך לאשר הקלטת מסך לטרמינל, ואז לפתוח אותו מחדש", time.monotonic() + 10
                    subprocess.run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"])
                    return
                pixels = AppKit.NSImageRep.imageRepWithContentsOfFile_(str(shot))
                if max(pixels.pixelsWide(), pixels.pixelsHigh()) > 1024:  # sips גם מגדיל, ושטח קטן לא צריך את זה
                    subprocess.run(["sips", "-Z", "1024", shot], capture_output=True)  # נמדד: מהיר ב-0.6 שנ' וזול ב-60% מ-1600, והטקסט עדיין נקרא
                engine.look(shot.read_bytes())

        @objc.python_method
        def drop(self, paths):
            """קבצים שגררו עליו: נשארים בשיחה, והוא מגיב לבד אם שותקים."""
            if self.asleep:
                self.wake()
            sent, refused = files.parts(paths)
            got = [f"קיבלתי {len(sent)} קבצים"] if sent else []
            self.note, self.note_until = "\n".join(got + refused), time.monotonic() + 8
            if sent:
                engine.attach(sent, FILES_ASK, keep=True)

        def wake(self):
            self.asleep = False
            slide(self.home)

    screen = AppKit.NSScreen.mainScreen().visibleFrame()  # בלי ה-Dock ושורת התפריטים
    home = (screen.origin.x + screen.size.width - width - 16, screen.origin.y + 8)
    x, y = prefs.arrayForKey_("jackie.origin") or home
    if not any(AppKit.NSPointInRect((x + width / 2, y + HEIGHT / 2), s.frame()) for s in AppKit.NSScreen.screens()):
        x, y = home  # המסך שהיה עליו נותק
    panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        ((x, y), (width, height)),
        AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel,
        AppKit.NSBackingStoreBuffered, False)
    panel.setOpaque_(False)  # פיקסלים שקופים מעבירים לחיצות לחלון שמתחת
    panel.setBackgroundColor_(AppKit.NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setLevel_(AppKit.NSFloatingWindowLevel)
    panel.setHidesOnDeactivate_(False)
    panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                 | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)

    body = Body.alloc().initWithFrame_(((width - WIDTH, 0), (WIDTH, HEIGHT)))
    body.setImageScaling_(AppKit.NSImageScaleProportionallyUpOrDown)
    body.registerForDraggedTypes_([AppKit.NSPasteboardTypeFileURL])
    pill = AppKit.NSView.alloc().initWithFrame_(((0, HEIGHT + 2), (0, 0)))  # כתובית קטנה בגודל הטקסט
    pill.setWantsLayer_(True)
    pill.layer().setBackgroundColor_(AppKit.NSColor.colorWithWhite_alpha_(0, 0.45).CGColor())
    pill.layer().setCornerRadius_(9)
    pill.setHidden_(True)
    bubble = AppKit.NSTextField.wrappingLabelWithString_("")
    bubble.setAlignment_(AppKit.NSTextAlignmentCenter)
    bubble.setFont_(AppKit.NSFont.systemFontOfSize_(11))
    bubble.setTextColor_(AppKit.NSColor.whiteColor())
    bubble.setDrawsBackground_(False)
    pill.addSubview_(bubble)
    body.addTrackingArea_(AppKit.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
        ((0, 0), (0, 0)), AppKit.NSTrackingMouseEnteredAndExited | AppKit.NSTrackingActiveAlways
        | AppKit.NSTrackingInVisibleRect, body, None))
    panel.contentView().addSubview_(body)
    panel.contentView().addSubview_(pill)
    panel.orderFrontRegardless()

    ticker = Ticker.alloc().init()
    ticker.shown, ticker.asleep, ticker.note, ticker.note_until = None, False, "", 0.0
    ticker.dialog, ticker.end_pending = False, False
    ticker.prune_at = time.monotonic() + 30
    ticker.menu_open, ticker.menu_seen = False, 0.0
    ticker.approval_alert, ticker.approval_request = None, None
    ticker.icon_code = False
    ticker.was_working, ticker.done, ticker.user_stopped, ticker.cheer_until = False, False, False, 0.0
    ticker.click_at = 0.0

    def gun():  # מרכז הגוף, בקואורדינטות של המשחק (ראשית למעלה משמאל במסך הראשי)
        r = panel.convertRectToScreen_(body.frame())
        top = AppKit.NSScreen.screens()[0].frame().size.height
        return r.origin.x + r.size.width / 2, top - (r.origin.y + r.size.height * 0.6)

    def game_over(text):
        ticker.note, ticker.note_until = text, time.monotonic() + 6

    play = game.Layer(gun, panel, lambda: engine.state == "speaking", game_over)

    def task_running():
        agent = engine.coding_agent
        return bool(engine.code_mode and agent and agent.status in ("working", "approval"))

    def race_over(text, finished):
        ticker.note, ticker.note_until = text, time.monotonic() + (10 if finished else 6)

    racing = race.Layer(gun, panel, task_running, race_over)

    def body_center():
        r = panel.convertRectToScreen_(body.frame())
        return r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2

    party = celebrate.Layer(body_center)

    def start_game(game_name):
        (racing if game_name == "race" else play).start()

    menu = arcade.Picker(panel, start_game,
                         lambda game_name: "נגמר כשקלוד מסיים" if game_name == "race" and task_running() else None)

    def toggle_play():
        """לחיצה כפולה: עוצרת משחק שרץ, ואחרת פותחת או סוגרת את תפריט המשחקים."""
        if play.running or racing.running:
            play.stop()
            racing.stop()
        else:
            menu.toggle("race" if task_running() else None)
    # תפריט צד בסגנון משחק: נפתח כשהעכבר על הגוף, ונסגר קצת אחרי שיוצאים ממנו ומהגוף
    side = AppKit.NSView.alloc().initWithFrame_(((0, 0), (MENU_W, 0)))
    side.setWantsLayer_(True)
    side.layer().setBackgroundColor_(AppKit.NSColor.colorWithWhite_alpha_(0.06, 0.82).CGColor())
    side.layer().setCornerRadius_(10)
    side.layer().setBorderWidth_(1)
    side.layer().setBorderColor_(AppKit.NSColor.colorWithWhite_alpha_(1, 0.12).CGColor())
    side.setAlphaValue_(0)
    side.setHidden_(True)
    panel.contentView().addSubview_(side)

    def row(title, action, tip=""):
        button = AppKit.NSButton.buttonWithTitle_target_action_(title, ticker, action)
        button.setBordered_(False)
        button.setAlignment_(AppKit.NSTextAlignmentLeft)
        button.setWantsLayer_(True)
        button.layer().setCornerRadius_(6)
        button.setToolTip_(tip)
        side.addSubview_(button)
        return button

    def retitle(button, title):
        if button.title() != "  " + title:
            button.setAttributedTitle_(AppKit.NSAttributedString.alloc().initWithString_attributes_(
                "  " + title, {AppKit.NSForegroundColorAttributeName: AppKit.NSColor.whiteColor(),
                               AppKit.NSFontAttributeName: AppKit.NSFont.boldSystemFontOfSize_(12)}))

    code = row("", "code:", "Code Mode · Claude Code")
    auto = row("", "autoCode:", "Auto Mode: Claude's classifier approves or denies each action instead of asking")
    code_controls = [auto] + [row("", action) for action in ("stopCode:", "details:", "endCode:")]
    for button, title in zip(code_controls[1:], ("■ Stop", "Details", "End")):
        retitle(button, title)
    restart = row("", "restart:", "מפעיל מחדש עם הקוד המעודכן, ומשאיר את השיחה ואת סשן הקוד")
    retitle(restart, "↻ Restart")
    rows = [code] + code_controls + [restart]
    zzz = AppKit.NSButton.buttonWithTitle_target_action_("💤", ticker, "sleep:")
    zzz.setFrame_(((width - WIDTH, HEIGHT - 28), (36, 28)))
    zzz.setToolTip_("לישון")
    zzz.setHidden_(True)
    panel.contentView().addSubview_(zzz)
    eyes = AppKit.NSButton.buttonWithTitle_target_action_("👀", ticker, "look:")
    eyes.setFrame_(((width - WIDTH + 38, HEIGHT - 28), (36, 28)))
    eyes.setToolTip_("תסתכל על המסך")
    eyes.setHidden_(True)
    panel.contentView().addSubview_(eyes)
    hush = AppKit.NSButton.buttonWithTitle_target_action_("🔊", ticker, "hush:")
    hush.setFrame_(((width - WIDTH + 76, HEIGHT - 28), (36, 28)))
    hush.setToolTip_("להשתיק")
    hush.setHidden_(True)
    panel.contentView().addSubview_(hush)

    def slide(origin):
        panel.setFrame_display_animate_((origin, (width, height)), True, True)

    ticker.tick_(None)
    timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.08, ticker, "tick:", None, True)
    from Foundation import NSRunLoop
    NSRunLoop.currentRunLoop().addTimer_forMode_(timer, AppKit.NSModalPanelRunLoopMode)
    def shortcut():  # כמו לחיצה עליו, רק מכל אפליקציה. החזקה = מקליט עד שעוזבים
        ticker.done = False
        if ticker.asleep:
            ticker.wake()
        engine.button()
        engine.hold(True)

    def look_now():  # כמו 👀, אבל אפשר לסמן שטח או חלון
        if ticker.asleep:
            ticker.wake()
        ticker.capture(True) if engine.can_see else engine.button()

    keep, taken = hotkeys({"⌥רווח": shortcut, "⌥⇧רווח": look_now},
                          {"⌥רווח": lambda: engine.hold(False)})  # noqa: F841 — ה-handler חייב לחיות כל זמן הלולאה
    for name in taken:
        print(f"{name} כבר תפוס על ידי אפליקציה אחרת. אפשר עדיין ללחוץ על ג'קי")
    old = signal.signal(signal.SIGINT, lambda *_: stop.set())  # Ctrl+C בטרמינל סוגר יפה
    ready()
    try:
        app.run()
    finally:
        signal.signal(signal.SIGINT, old)
        play.stop()
        racing.stop()
        menu.close()
        party.stop()
        panel.orderOut_(None)
        engine.close()
