"""משחק יריות קטן: ג'קי יורה על הסמן, וצריך למעוך באגים לפני שהם בורחים.

כל החישובים בקואורדינטות של המסך הראשי עם ראשית למעלה משמאל, כמו ש-CGWindowList מחזיר.
Game הוא לוגיקה בלבד (נבדקת בלי מק), Layer מצייר אותה בשכבה שקופה מעל הכול.
"""
import math
import random
import time

HEARTS = 3
HIT_R = 12          # כמה קרוב כדור צריך להגיע לסמן כדי לפגוע
BUG_R = 22          # כמה קרוב הסמן צריך להגיע לבאג כדי למעוך
BULLET_R = 5
BUG_LIFE = 3.5      # שניות עד שבאג בורח
MAX_BUGS = 4
SAFE_R = 160        # באגים לא נולדים צמוד לג'קי
INVULN = 0.9        # שניות חסינות אחרי פגיעה
FACE_S = 0.7
START_DELAY = 2.0   # שניות מהלחיצה הכפולה עד היריה הראשונה
FPS = 60


def fire_every(elapsed: float, talking: bool) -> float:
    """שניות בין יריות: מתקצר עם הזמן, ואיטי יותר כשג'קי מדבר."""
    return max(0.18, 0.65 - elapsed * 0.02) * (1.8 if talking else 1)


def bullet_speed(elapsed: float) -> float:
    """פיקסלים לשנייה."""
    return 540 + min(elapsed * 12, 480)


def bug_every(elapsed: float) -> float:
    return max(0.7, 1.6 - elapsed * 0.015)


def inside(x: float, y: float, rects) -> bool:
    return any(rx < x < rx + rw and ry < y < ry + rh for rx, ry, rw, rh in rects)


class Game:
    def __init__(self, size, now: float, rng=random):
        self.w, self.h = size
        self.rng = rng
        self.t0 = self.last_shot = self.last_bug = now
        self.hearts, self.score = HEARTS, 0
        self.bullets: list[list[float]] = []  # x, y, vx, vy
        self.bugs: list[list[float]] = []     # x, y, born
        self.sparks: list[list] = []          # x, y, vx, vy, life, color
        self.invuln_until = 0.0
        self.shake = 0.0
        self.over = False
        self.face, self.face_until = "king", now + FACE_S

    def elapsed(self, now: float) -> float:
        return now - self.t0

    def pose(self, now: float) -> str | None:
        return self.face if now < self.face_until else None

    def step(self, now: float, dt: float, mouse, gun, covers=(), talking: bool = False) -> list[str]:
        """מקדם את המשחק ב-dt שניות. מחזיר אירועים: "shot", "squash", "escape", "block", "hit", "over"."""
        events = []
        if self.over:
            return events
        t = self.elapsed(now)
        mx, my = mouse

        if t >= START_DELAY and now - self.last_shot >= fire_every(t, talking):
            self.last_shot = now
            a = math.atan2(my - gun[1], mx - gun[0]) + (self.rng.random() - 0.5) * 0.12
            v = bullet_speed(t)
            self.bullets.append([gun[0], gun[1], math.cos(a) * v, math.sin(a) * v])
            events.append("shot")

        if now - self.last_bug >= bug_every(t) and len(self.bugs) < MAX_BUGS:
            self.last_bug = now
            for _ in range(30):
                x = 40 + self.rng.random() * (self.w - 80)
                y = 70 + self.rng.random() * (self.h - 120)
                if not inside(x, y, covers) and math.hypot(x - gun[0], y - gun[1]) > SAFE_R:
                    self.bugs.append([x, y, now])
                    break

        alive = []
        for g in self.bugs:
            if math.hypot(g[0] - mx, g[1] - my) < BUG_R:
                self.score += 1
                self.burst(g[0], g[1], (0.49, 0.99, 0.0))
                events.append("squash")
            elif now - g[2] > BUG_LIFE:
                self.burst(g[0], g[1], (0.55, 0.55, 0.55))
                events.append("escape")
            else:
                alive.append(g)
        self.bugs = alive

        alive = []
        for b in self.bullets:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if inside(b[0], b[1], covers):
                self.burst(b[0], b[1], (1, 0.6, 0.2))
                events.append("block")
            elif not (-20 < b[0] < self.w + 20 and -20 < b[1] < self.h + 20):
                pass
            elif now >= self.invuln_until and math.hypot(b[0] - mx, b[1] - my) < HIT_R:
                self.hearts -= 1
                self.invuln_until, self.shake = now + INVULN, 12.0
                self.face, self.face_until = "laughing", now + FACE_S
                self.burst(mx, my, (1, 0.3, 0.43))
                events.append("hit")
                if self.hearts <= 0:
                    self.over = True
                    self.face_until = now + 3
                    events.append("over")
            else:
                alive.append(b)
        self.bullets = alive

        for s in self.sparks:
            s[0] += s[2] * dt * FPS
            s[1] += s[3] * dt * FPS
            s[4] -= dt * FPS
        self.sparks = [s for s in self.sparks if s[4] > 0]
        self.shake = self.shake * 0.85 if self.shake > 0.5 else 0.0
        return events

    def burst(self, x, y, color):
        for _ in range(10):
            a, v = self.rng.random() * math.tau, 1 + self.rng.random() * 3
            self.sparks.append([x, y, math.cos(a) * v, math.sin(a) * v, 18.0, color])

    def summary(self, now: float) -> str:
        return f"נפגעת! מעכת {self.score} באגים ב-{self.elapsed(now):.1f} שניות"



class EscKey:
    """Esc מכל אפליקציה, רק בזמן המשחק. קיצור גלובלי של macOS, בלי הרשאות. בזמן שהוא רשום Esc לא מגיע לאפליקציות."""
    SIG = int.from_bytes(b"JGME", "big")

    def __init__(self, on_press):
        import ctypes

        self.ctypes, self.on_press, self.ref = ctypes, on_press, None
        carbon = self.carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        code = lambda four: int.from_bytes(four, "big")

        class Spec(ctypes.Structure):
            _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]

        class HotKeyID(ctypes.Structure):
            _fields_ = [("sig", ctypes.c_uint32), ("id", ctypes.c_uint32)]

        self.HotKeyID = HotKeyID

        def handle(_, event, __):
            which = HotKeyID()
            carbon.GetEventParameter(event, code(b"----"), code(b"hkid"), None, ctypes.sizeof(which), None,
                                     ctypes.byref(which))
            if which.sig != self.SIG:
                return -9874  # eventNotHandledErr: הקיצורים של ג'קי ממשיכים לטיפול הרגיל
            try:
                self.on_press()
            except Exception as e:
                print(f"[Esc] {type(e).__name__}: {e}")
            return 0

        self.handler = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(handle)
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.c_void_p]
        carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p,
                                               ctypes.c_uint32, ctypes.c_void_p]
        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        self.target = carbon.GetApplicationEventTarget()
        kinds = (Spec * 1)(Spec(code(b"keyb"), 5))  # kEventHotKeyPressed
        carbon.InstallEventHandler(self.target, self.handler, 1, kinds, None, None)

    def on(self):
        if self.ref is None:
            ref = self.ctypes.c_void_p()
            if not self.carbon.RegisterEventHotKey(53, 0, self.HotKeyID(self.SIG, 0), self.target, 0,
                                                   self.ctypes.byref(ref)):
                self.ref = ref

    def off(self):
        if self.ref is not None:
            self.carbon.UnregisterEventHotKey(self.ref)
            self.ref = None


_classes = {}


def _objc():
    """מחלקות Objective-C נרשמות פעם אחת לכל תהליך."""
    if not _classes:
        import AppKit
        from Foundation import NSObject

        class GameView(AppKit.NSView):
            def isFlipped(self):
                return True

            def drawRect_(self, rect):
                self.owner.draw()

        class GameDriver(NSObject):
            def step_(self, _):
                self.owner.step()

        _classes.update(view=GameView, driver=GameDriver)
    return _classes


class Layer:
    """השכבה השקופה של המשחק מעל כל המסך הראשי. לחיצות עוברות דרכה לחלונות שמתחת.
    gun(): מאיפה יורים, בקואורדינטות למעלה-משמאל. above: החלון של ג'קי, שיישאר מעל השכבה."""

    def __init__(self, gun, above, talking, on_end):
        self.gun, self.above, self.talking, self.on_end = gun, above, talking, on_end
        self.game, self.panel, self.view, self.timer, self.esc = None, None, None, None, None
        self.last = 0.0

    @property
    def running(self) -> bool:
        return self.timer is not None

    def pose(self) -> str | None:
        return self.game.pose(time.monotonic()) if self.game else None

    def toggle(self):
        self.stop() if self.running else self.start()

    def start(self):
        import AppKit
        from Foundation import NSRunLoop, NSRunLoopCommonModes, NSTimer

        if self.running:
            return
        frame = AppKit.NSScreen.screens()[0].frame()
        self.size = (frame.size.width, frame.size.height)
        if self.panel is None:
            classes = _objc()
            self.panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
                frame, AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel,
                AppKit.NSBackingStoreBuffered, False)
            self.panel.setOpaque_(False)
            self.panel.setBackgroundColor_(AppKit.NSColor.clearColor())
            self.panel.setHasShadow_(False)
            self.panel.setIgnoresMouseEvents_(True)
            self.panel.setLevel_(AppKit.NSFloatingWindowLevel)
            self.panel.setHidesOnDeactivate_(False)
            self.panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                              | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
            self.view = classes["view"].alloc().initWithFrame_(((0, 0), frame.size))
            self.view.owner = self
            self.panel.setContentView_(self.view)
            self.driver = classes["driver"].alloc().init()
            self.driver.owner = self
        self.panel.setFrame_display_(frame, False)
        self.view.setFrame_(((0, 0), frame.size))
        if self.esc is None:
            try:
                self.esc = EscKey(self.stop)
            except Exception as e:
                print(f"[משחק] Esc לא זמין: {type(e).__name__}: {e}")
        if self.esc:
            self.esc.on()
        now = time.monotonic()
        self.game, self.last = Game(self.size, now), now
        self.panel.orderFrontRegardless()
        self.above.orderFrontRegardless()
        self.timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(1 / FPS, self.driver, "step:", None, True)
        NSRunLoop.currentRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)

    def stop(self):
        if not self.running:
            return
        self.timer.invalidate()
        self.timer = None
        if self.esc:
            self.esc.off()
        self.panel.orderOut_(None)
        now = time.monotonic()
        if self.game.over:
            self.on_end(self.game.summary(now))
        else:
            self.game.face_until = 0
            self.on_end(f"מעכת {self.game.score} באגים")

    def mouse(self):
        import AppKit

        m = AppKit.NSEvent.mouseLocation()
        return m.x, self.size[1] - m.y

    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.05), now
        self.game.step(now, dt, self.mouse(), self.gun(), talking=self.talking())
        self.view.setNeedsDisplay_(True)
        if self.game.over:
            self.stop()

    def draw(self):
        import AppKit

        g, now = self.game, time.monotonic()
        if g is None:
            return
        rgb = lambda c, a=1.0: AppKit.NSColor.colorWithRed_green_blue_alpha_(c[0], c[1], c[2], a)
        AppKit.NSGraphicsContext.saveGraphicsState()
        if g.shake:
            shift = AppKit.NSAffineTransform.transform()
            shift.translateXBy_yBy_((random.random() - 0.5) * g.shake, (random.random() - 0.5) * g.shake)
            shift.concat()

        bug = {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_(24)}
        for x, y, born in g.bugs:
            left = max(0.0, 1 - (now - born) / BUG_LIFE)
            if left > 0.3 or int(now * 10) % 2:
                AppKit.NSString.stringWithString_("🐞").drawAtPoint_withAttributes_(
                    (x - 14 + math.sin(now * 12 + x) * 2, y - 15), bug)
            ring = AppKit.NSBezierPath.bezierPath()
            ring.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
                (x, y), 20, -90, -90 + 360 * left, False)
            ring.setLineWidth_(3)
            rgb((0.49, 0.99, 0.0)).setStroke()
            ring.stroke()

        AppKit.NSGraphicsContext.saveGraphicsState()
        glow = AppKit.NSShadow.alloc().init()
        glow.setShadowColor_(rgb((1, 0.82, 0.25)))
        glow.setShadowBlurRadius_(12)
        glow.setShadowOffset_((0, 0))
        glow.set()
        rgb((1, 0.9, 0.5)).setFill()
        for x, y, _, _ in g.bullets:
            AppKit.NSBezierPath.bezierPathWithOvalInRect_(((x - BULLET_R, y - BULLET_R), (BULLET_R * 2, BULLET_R * 2))).fill()
        AppKit.NSGraphicsContext.restoreGraphicsState()

        for x, y, _, _, life, color in g.sparks:
            rgb(color, life / 18).setFill()
            AppKit.NSRectFill(((x, y), (3, 3)))

        if now < g.invuln_until and int(now * 11) % 2:  # הסמן מהבהב אחרי פגיעה
            mx, my = self.mouse()
            ring = AppKit.NSBezierPath.bezierPathWithOvalInRect_(((mx - 16, my - 16), (32, 32)))
            ring.setLineWidth_(3)
            rgb((1, 0.3, 0.43)).setStroke()
            ring.stroke()
        AppKit.NSGraphicsContext.restoreGraphicsState()

        hud = "❤️" * g.hearts + "🤍" * (HEARTS - g.hearts) + f"    🐞 {g.score}    {g.elapsed(now):.1f} שנ'"
        attrs = {AppKit.NSFontAttributeName: AppKit.NSFont.boldSystemFontOfSize_(16),
                 AppKit.NSForegroundColorAttributeName: AppKit.NSColor.whiteColor()}
        text = AppKit.NSString.stringWithString_(hud)
        size = text.sizeWithAttributes_(attrs)
        x, y = (self.size[0] - size.width) / 2, 34
        AppKit.NSColor.colorWithWhite_alpha_(0, 0.5).setFill()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((x - 16, y - 7), (size.width + 32, size.height + 14)), 16, 16).fill()
        text.drawAtPoint_withAttributes_((x, y), attrs)
