"""מרוץ קטן על המסך בזמן שסוכן הקוד עובד: נוהגים בחצים, אוספים נקודות, והמשחק נגמר כשהמשימה מסתיימת.

כמו game.py: Race היא לוגיקה בלבד (נבדקת בלי מק), Layer מצייר אותה בשכבה שקופה מעל הכול.
קואורדינטות של המסך הראשי עם ראשית למעלה משמאל.
"""
import math
import random
import time

FPS = 60
MAX_V = 520           # פיקסלים לשנייה
TURBO_V = MAX_V * 1.6
TURN = 4.2            # רדיאנים לשנייה במהירות מלאה
GRAB_R = 36
HAZARD_R = 28
SPIN_S = 0.8
COMBO_S = 1.6
MAX_COMBO = 5
MAX_ITEMS = 7
PENALTY = 3

# סוג, ערך, אורך חיים, משקל בהגרלה, צבע, כוח מיוחד, בורח מהמכונית
KINDS = [
    dict(kind="⭐", value=1, life=7.0, w=62, color=(1, 0.85, 0.29)),
    dict(kind="💎", value=5, life=4.5, w=12, color=(0.5, 0.85, 1)),
    dict(kind="⚡", value=0, life=6.0, w=8, color=(1, 0.95, 0.42), power="turbo"),
    dict(kind="🧲", value=0, life=6.0, w=8, color=(1, 0.48, 0.85), power="magnet"),
    dict(kind="🐞", value=10, life=7.0, w=10, color=(0.49, 0.99, 0.0), runs=True),
]
HAZARDS = ("🛢️", "🚧")
RED = (1, 0.3, 0.43)


class Race:
    def __init__(self, size, now: float, start=None, rng=random):
        self.w, self.h = size
        self.rng = rng
        self.t0 = now
        x, y = start or (self.w / 2, self.h / 2)
        self.car = [min(max(x, 40), self.w - 40), min(max(y, 40), self.h - 40), math.pi, 0.0]  # x, y, כיוון, מהירות
        self.score, self.combo, self.last_grab = 0, 1, -9.0
        self.items: list[dict] = []
        self.hazards: list[dict] = []
        self.skids: list[list[float]] = []   # x, y, life
        self.sparks: list[list] = []         # x, y, vx, vy, life, color
        self.pops: list[list] = []           # x, y, text, color, life, big
        self.spin_until = self.turbo_until = self.magnet_until = self.double_until = 0.0
        self.next_item, self.next_hazard = now, now + 3
        self.next_event = now + self.rng.uniform(10, 15)
        self.banner = None                   # (text, color, until)
        self.shake = self.bump = 0.0
        self.face, self.face_until = "king", now + 0.7

    def elapsed(self, now: float) -> float:
        return now - self.t0

    def pose(self, now: float) -> str | None:
        return self.face if now < self.face_until else None

    def spot(self):
        for _ in range(30):
            x, y = self.rng.uniform(50, self.w - 50), self.rng.uniform(80, self.h - 60)
            if math.hypot(x - self.car[0], y - self.car[1]) > 150:
                return x, y
        return self.rng.uniform(50, self.w - 50), self.rng.uniform(80, self.h - 60)

    def pick(self) -> dict:
        r = self.rng.random() * sum(k["w"] for k in KINDS)
        for k in KINDS:
            r -= k["w"]
            if r < 0:
                return k
        return KINDS[0]

    def add(self, kind: dict, born: float, life: float | None = None):
        x, y = self.spot()
        self.items.append({**kind, "x": x, "y": y, "born": born, "life": life or kind["life"]})

    def step(self, now: float, dt: float, keys=frozenset()) -> list[str]:
        """keys: קבוצה מתוך "up", "down", "left", "right". מחזיר אירועים: "grab", "power", "crash", "event", "max"."""
        events = []
        t = self.elapsed(now)
        self.spawn(now, t, events)
        self.drive(now, dt, keys)
        self.collect(now, dt, events)
        for s in self.skids:
            s[2] -= dt * 0.5
        self.skids = [s for s in self.skids if s[2] > 0][-300:]
        for p in self.sparks:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= 0.92
            p[3] *= 0.92
            p[4] -= dt
        self.sparks = [p for p in self.sparks if p[4] > 0]
        for p in self.pops:
            p[4] -= dt
            p[1] -= 50 * dt
        self.pops = [p for p in self.pops if p[4] > 0]
        self.shake = self.shake * 0.85 if self.shake > 0.5 else 0.0
        self.bump *= 0.85
        return events

    def spawn(self, now, t, events):
        if now >= self.next_item and len(self.items) < MAX_ITEMS:
            self.add(self.pick(), now)
            self.next_item = now + self.rng.uniform(0.45, 1.0)
        if now >= self.next_event:  # הפתעה כל 10 עד 16 שניות
            which = self.rng.randrange(3)
            if which == 0:
                self.banner = ("🌠 גשם כוכבים!", KINDS[0]["color"], now + 2)
                for i in range(14):
                    self.add(KINDS[0], now + i * 0.06, life=5.0)
            elif which == 1:
                self.banner = ("✖2 נקודות כפולות!", KINDS[1]["color"], now + 2)
                self.double_until = now + 7
            else:
                self.banner = ("🐞 להקת באגים!", KINDS[4]["color"], now + 2)
                for _ in range(4):
                    self.add(KINDS[4], now)
            self.next_event = now + self.rng.uniform(10, 16)
            events.append("event")
        if now >= self.next_hazard and len(self.hazards) < 3 + int(t // 15):
            x, y = self.spot()
            self.hazards.append({"kind": self.rng.choice(HAZARDS), "x": x, "y": y, "born": now, "life": 9.0})
            self.next_hazard = now + max(1.2, 3 - t * 0.04)

    def drive(self, now, dt, keys):
        c = self.car
        if now < self.spin_until:
            c[2] += 12 * dt
            c[3] *= 0.96
        else:
            steer = ("right" in keys) - ("left" in keys)
            c[2] += steer * TURN * dt * min(1, abs(c[3]) / 150) * (1 if c[3] >= 0 else -1)
            turbo = now < self.turbo_until
            if "up" in keys or turbo:
                c[3] += (1400 if turbo else 600) * dt
            elif "down" in keys:
                c[3] -= (900 if c[3] > 0 else 400) * dt
            else:
                c[3] *= 1 - min(1, dt * 1.5)
            c[3] = max(-200, min(TURBO_V if turbo else MAX_V, c[3]))
            if steer and abs(c[3]) > 330:
                self.skids.append([c[0], c[1], 1.0])
            if turbo:  # להבות מהאגזוז
                back = c[2] + math.pi
                self.sparks.append([c[0] + math.cos(back) * 24, c[1] + math.sin(back) * 24,
                                    math.cos(back) * 120 + self.rng.uniform(-40, 40),
                                    math.sin(back) * 120 + self.rng.uniform(-40, 40), 0.35,
                                    (1, 0.69, 0.13) if self.rng.random() < 0.5 else (1, 0.3, 0.18)])
        c[0] = max(20, min(self.w - 20, c[0] + math.cos(c[2]) * c[3] * dt))
        c[1] = max(20, min(self.h - 20, c[1] + math.sin(c[2]) * c[3] * dt))

    def collect(self, now, dt, events):
        cx, cy = self.car[0], self.car[1]
        if now - self.last_grab > COMBO_S:
            self.combo = 1
        for it in self.items:
            d = math.hypot(it["x"] - cx, it["y"] - cy) or 1
            if it.get("runs") and d < 220:  # באגים בורחים מהמכונית
                it["x"] = max(30, min(self.w - 30, it["x"] + (it["x"] - cx) / d * 170 * dt))
                it["y"] = max(60, min(self.h - 30, it["y"] + (it["y"] - cy) / d * 170 * dt))
            if now < self.magnet_until and not it.get("power") and d < 320:
                it["x"] += (cx - it["x"]) / d * 420 * dt
                it["y"] += (cy - it["y"]) / d * 420 * dt
        alive = []
        for it in self.items:
            if now < it["born"]:
                alive.append(it)
            elif math.hypot(it["x"] - cx, it["y"] - cy) < GRAB_R:
                self.burst(it["x"], it["y"], it["color"])
                power = it.get("power")
                if power == "turbo":
                    self.turbo_until, self.shake = now + 3, 8.0
                    self.banner = ("⚡ טורבו!", it["color"], now + 2)
                    events.append("power")
                elif power == "magnet":
                    self.magnet_until = now + 6
                    self.banner = ("🧲 מגנט!", it["color"], now + 2)
                    events.append("power")
                else:
                    self.combo = min(MAX_COMBO, self.combo + 1) if now - self.last_grab < COMBO_S else 1
                    self.last_grab = now
                    pts = it["value"] * self.combo * (2 if now < self.double_until else 1)
                    self.score += pts
                    self.bump = 1.0
                    self.pops.append([it["x"], it["y"], f"+{pts}", it["color"], 1.2, pts >= 5])
                    events.append("grab")
                    if self.combo == MAX_COMBO:
                        self.face, self.face_until = "king", now + 0.7
                        events.append("max")
            elif now - it["born"] < it["life"]:
                alive.append(it)
        self.items = alive
        alive = []
        for h in self.hazards:
            if now >= self.spin_until and math.hypot(h["x"] - cx, h["y"] - cy) < HAZARD_R:
                self.spin_until = now + SPIN_S
                self.score, self.combo = max(0, self.score - PENALTY), 1
                self.pops.append([h["x"], h["y"], f"-{PENALTY}", RED, 1.2, True])
                self.burst(h["x"], h["y"], RED, 10)
                self.shake = 14.0
                self.face, self.face_until = "laughing", now + 0.7
                events.append("crash")
            elif now - h["born"] < h["life"]:
                alive.append(h)
        self.hazards = alive

    def burst(self, x, y, color, n=16):
        for _ in range(n):
            a, v = self.rng.random() * math.tau, self.rng.uniform(80, 320)
            self.sparks.append([x, y, math.cos(a) * v, math.sin(a) * v, 0.7, color])

    def summary(self, now: float, finished: bool) -> str:
        if finished:
            return f"🏁 המשימה הסתיימה! אספת {self.score} נקודות ב-{self.elapsed(now):.0f} שניות"
        return f"עצרת באמצע, {self.score} נקודות"


ARROWS = {123: "left", 124: "right", 125: "down", 126: "up", 53: "esc"}  # קודי מקשים של macOS


class Keys:
    """החצים ו-Esc מכל אפליקציה, רק בזמן המרוץ. קיצורים גלובליים של macOS, בלי הרשאות.
    בזמן שהם רשומים המקשים האלה לא מגיעים לאפליקציות אחרות."""
    SIG = int.from_bytes(b"JRCE", "big")

    def __init__(self, on_esc):
        import ctypes

        self.ctypes, self.on_esc, self.refs, self.down = ctypes, on_esc, [], set()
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
                return -9874  # eventNotHandledErr: שאר הקיצורים של ג'קי ממשיכים לטיפול הרגיל
            name = ARROWS.get(which.id)
            try:
                if carbon.GetEventKind(event) == 6:  # kEventHotKeyReleased
                    self.down.discard(name)
                elif name == "esc":
                    self.on_esc()
                else:
                    self.down.add(name)
            except Exception as e:
                print(f"[מרוץ] {type(e).__name__}: {e}")
            return 0

        self.handler = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(handle)
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.GetEventKind.argtypes, carbon.GetEventKind.restype = [ctypes.c_void_p], ctypes.c_uint32
        carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                               ctypes.c_void_p, ctypes.c_void_p]
        carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p,
                                               ctypes.c_uint32, ctypes.c_void_p]
        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        self.target = carbon.GetApplicationEventTarget()
        kinds = (Spec * 2)(Spec(code(b"keyb"), 5), Spec(code(b"keyb"), 6))  # pressed, released
        carbon.InstallEventHandler(self.target, self.handler, 2, kinds, None, None)

    def on(self):
        if self.refs:
            return
        for key in ARROWS:
            ref = self.ctypes.c_void_p()
            if not self.carbon.RegisterEventHotKey(key, 0, self.HotKeyID(self.SIG, key), self.target, 0,
                                                   self.ctypes.byref(ref)):
                self.refs.append(ref)

    def off(self):
        for ref in self.refs:
            self.carbon.UnregisterEventHotKey(ref)
        self.refs, self.down = [], set()


class Layer:
    """השכבה השקופה של המרוץ מעל כל המסך הראשי. לחיצות עכבר עוברות דרכה לחלונות שמתחת.
    start(): מאיפה המכונית יוצאת. above: החלון של ג'קי. task_running(): האם הסוכן עדיין עובד.
    on_end(text, finished): finished=True כשהמשימה הסתיימה בזמן המשחק."""

    def __init__(self, start, above, task_running, on_end):
        self.start_at, self.above, self.task_running, self.on_end = start, above, task_running, on_end
        self.race, self.panel, self.view, self.timer, self.keys = None, None, None, None, None
        self.last, self.saw_task = 0.0, False

    @property
    def running(self) -> bool:
        return self.timer is not None

    def pose(self) -> str | None:
        return self.race.pose(time.monotonic()) if self.race else None

    def toggle(self):
        self.stop() if self.running else self.start()

    def start(self):
        import AppKit
        from Foundation import NSRunLoop, NSRunLoopCommonModes, NSTimer

        from .game import _objc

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
        if self.keys is None:
            try:
                self.keys = Keys(self.stop)
            except Exception as e:
                print(f"[מרוץ] החצים לא זמינים: {type(e).__name__}: {e}")
        if self.keys:
            self.keys.on()
        now = time.monotonic()
        self.race, self.last = Race(self.size, now, self.start_at()), now
        self.saw_task = bool(self.task_running())
        self.panel.orderFrontRegardless()
        self.above.orderFrontRegardless()
        self.timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(1 / FPS, self.driver, "step:", None, True)
        NSRunLoop.currentRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)

    def stop(self, finished: bool = False):
        if not self.running:
            return
        self.timer.invalidate()
        self.timer = None
        if self.keys:
            self.keys.off()
        self.panel.orderOut_(None)
        self.race.face, self.race.face_until = ("king", time.monotonic() + 3) if finished else ("king", 0)
        self.on_end(self.race.summary(time.monotonic(), finished), finished)

    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.05), now
        if self.task_running():
            self.saw_task = True
        elif self.saw_task:  # הסוכן סיים: המשחק נגמר
            self.stop(finished=True)
            return
        self.race.step(now, dt, frozenset(self.keys.down) if self.keys else frozenset())
        self.view.setNeedsDisplay_(True)

    def draw(self):
        import AppKit

        r, now = self.race, time.monotonic()
        if r is None:
            return
        rgb = lambda c, a=1.0: AppKit.NSColor.colorWithRed_green_blue_alpha_(c[0], c[1], c[2], a)
        oval = lambda x, y, rad: AppKit.NSBezierPath.bezierPathWithOvalInRect_(((x - rad, y - rad), (rad * 2, rad * 2)))

        def text(s, x, y, size, color, weight=False, outline=0.0, alpha=1.0):
            font = AppKit.NSFont.systemFontOfSize_weight_(size, AppKit.NSFontWeightHeavy if weight else 0)
            attrs = {AppKit.NSFontAttributeName: font, AppKit.NSForegroundColorAttributeName: rgb(color, alpha)}
            if outline:  # קו מתאר שחור מאחורי הטקסט, כדי שיבלוט על כל רקע
                attrs[AppKit.NSStrokeColorAttributeName] = AppKit.NSColor.colorWithWhite_alpha_(0, 0.6 * alpha)
                attrs[AppKit.NSStrokeWidthAttributeName] = -outline
            ns = AppKit.NSString.stringWithString_(s)
            w = ns.sizeWithAttributes_(attrs)
            ns.drawAtPoint_withAttributes_((x - w.width / 2, y - w.height / 2), attrs)

        AppKit.NSGraphicsContext.saveGraphicsState()
        if r.shake:
            shift = AppKit.NSAffineTransform.transform()
            shift.translateXBy_yBy_((random.random() - 0.5) * r.shake, (random.random() - 0.5) * r.shake)
            shift.concat()

        for x, y, life in r.skids:
            AppKit.NSColor.colorWithWhite_alpha_(0.08, 0.35 * life).setFill()
            AppKit.NSRectFill(((x - 3, y - 3), (6, 6)))

        cx, cy, angle, _ = r.car
        if now < r.magnet_until:
            ring = oval(cx, cy, 320 * ((now * 1.5) % 1))
            ring.setLineWidth_(3)
            rgb(KINDS[3]["color"], 0.35).setStroke()
            ring.stroke()

        for it in r.items:
            if now < it["born"]:
                continue
            left = 1 - (now - it["born"]) / it["life"]
            pulse = 1 + math.sin(now * 6 + it["x"]) * 0.12
            x, y = it["x"], it["y"] + math.sin(now * 4 + it["x"]) * 4
            glow = AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(rgb(it["color"], 0.65), rgb(it["color"], 0))
            glow.drawInBezierPath_relativeCenterPosition_(oval(x, y, 34 * pulse), (0, 0))
            arc = AppKit.NSBezierPath.bezierPath()
            arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((x, y), 24, -90, -90 + 360 * left, False)
            arc.setLineWidth_(3)
            rgb(it["color"]).setStroke()
            arc.stroke()
            if left > 0.25 or int(now * 10) % 2:
                text(it["kind"], x, y, round(30 * pulse), (1, 1, 1))

        for h in r.hazards:
            text(h["kind"], h["x"], h["y"], 28, (1, 1, 1))
        for x, y, _, _, life, color in r.sparks:
            rgb(color, min(1, life * 2)).setFill()
            AppKit.NSRectFill(((x - 2, y - 2), (4, 4)))

        AppKit.NSGraphicsContext.saveGraphicsState()  # המכונית, מסובבת לפי הכיוון
        turn = AppKit.NSAffineTransform.transform()
        turn.translateXBy_yBy_(cx, cy)
        turn.rotateByRadians_(angle)
        turn.concat()
        powered = (1, 0.69, 0.13) if now < r.turbo_until else KINDS[3]["color"] if now < r.magnet_until else None
        shadow = AppKit.NSShadow.alloc().init()
        shadow.setShadowColor_(rgb(powered) if powered else AppKit.NSColor.colorWithWhite_alpha_(0, 0.5))
        shadow.setShadowBlurRadius_(25 if powered else 10)
        shadow.setShadowOffset_((0, 0))
        AppKit.NSGraphicsContext.saveGraphicsState()
        shadow.set()
        rgb((1, 0.23, 0.36)).setFill()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((-22, -12), (44, 24)), 7, 7).fill()
        AppKit.NSGraphicsContext.restoreGraphicsState()
        AppKit.NSColor.colorWithWhite_alpha_(0.13, 1).setFill()
        for wx, wy in ((-14, -14), (8, -14), (-14, 10), (8, 10)):
            AppKit.NSRectFill(((wx, wy), (9, 4)))
        rgb((0.62, 0.85, 1)).setFill()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((2, -9), (10, 18)), 3, 3).fill()
        AppKit.NSColor.whiteColor().setFill()
        AppKit.NSRectFill(((-20, -2), (30, 4)))
        rgb((1, 0.96, 0.63)).setFill()
        AppKit.NSRectFill(((20, -10), (3, 5)))
        AppKit.NSRectFill(((20, 5), (3, 5)))
        AppKit.NSGraphicsContext.restoreGraphicsState()

        for x, y, label, color, life, big in r.pops:
            size = (42 if big else 30) * (1 + max(0, life - 0.9) * 2)
            text(label, x, y, size, color, weight=True, outline=5, alpha=min(1, life))
        AppKit.NSGraphicsContext.restoreGraphicsState()

        if r.banner and now < r.banner[2]:
            k = r.banner[2] - now
            icon, words = r.banner[0].split(" ", 1)  # קו מתאר הופך אימוג'י לריבוע, אז מציירים אותו בנפרד
            size, cx, cy = 56 + max(0, k - 1.7) * 80, self.size[0] / 2, self.size[1] * 0.3
            font = AppKit.NSFont.systemFontOfSize_weight_(size, AppKit.NSFontWeightHeavy)
            gap = AppKit.NSString.stringWithString_(words).sizeWithAttributes_({AppKit.NSFontAttributeName: font}).width / 2 + size * 0.6
            text(words, cx, cy, size, r.banner[1], weight=True, outline=6, alpha=min(1, k * 2))
            text(icon, cx + gap, cy, size * 0.9, r.banner[1], weight=True, alpha=min(1, k * 2))  # מימין, כמו בעברית

        combo = f"   x{r.combo}" if r.combo > 1 else ""
        hud = f"🏁  {r.score} נק'{combo}   ·   {'קלוד עובד' if self.saw_task else 'Esc ליציאה'}"
        attrs = {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_weight_(22 + r.bump * 10, AppKit.NSFontWeightHeavy),
                 AppKit.NSForegroundColorAttributeName: rgb(KINDS[1]["color"] if now < r.double_until else KINDS[0]["color"])}
        ns = AppKit.NSString.stringWithString_(hud)
        size = ns.sizeWithAttributes_(attrs)
        x, y = (self.size[0] - size.width) / 2, 34
        AppKit.NSColor.colorWithWhite_alpha_(0, 0.5).setFill()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((x - 18, y - 7), (size.width + 36, size.height + 14)), 18, 18).fill()
        ns.drawAtPoint_withAttributes_((x, y), attrs)
