"""חגיגה קטנה כשסוכן הקוד מסיים משימה: טבעת ירוקה, קונפטי בצבעים של ג'קי וצליל קצר.

Burst היא לוגיקה בלבד (נבדקת בלי מק), Layer מציירת אותה בשכבה שקופה סביב ג'קי, ו-chime מנגן את הצליל.
"""
import io
import math
import random
import time
import wave

FPS = 60
GRAVITY = 900
SIZE = (700, 620)            # השכבה סביב ג'קי, בנקודות
RING_S, RING_R = 0.8, 160
# הטורקיז של הקפוצ'ון, החרדל של המשקפיים, לבן, הכחול של המכנסיים והירוק של הווי
COLORS = [(0.44, 0.87, 0.82), (0.91, 0.73, 0.24), (0.98, 0.98, 0.96), (0.25, 0.43, 0.64), (0.37, 0.81, 0.53)]
GREEN = COLORS[4]


class Burst:
    def __init__(self, origin, now: float, rng=random, n: int = 70):
        self.t0, self.origin = now, origin
        x, y = origin
        self.bits = []  # x, y, vx, vy, rot, vr, w, h, color, life
        for i in range(n):
            a, v = -math.pi / 2 + (rng.random() - 0.5) * 2.4, 260 + rng.random() * 380
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v, rng.random() * 6, (rng.random() - 0.5) * 14,
                              5 + rng.random() * 5, 3 + rng.random() * 4, COLORS[i % len(COLORS)], 1.6 + rng.random() * 0.6])

    def ring(self, now: float):
        """(רדיוס, שקיפות) של הטבעת, או None כשנגמרה."""
        k = (now - self.t0) / RING_S
        return (5 + k * RING_R, 1 - k) if 0 <= k < 1 else None

    def step(self, dt: float, height: float):
        for b in self.bits:
            b[3] += GRAVITY * dt
            b[2] *= 0.985
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += b[5] * dt
            b[9] -= dt
        self.bits = [b for b in self.bits if b[9] > 0 and b[1] < height + 20]

    def over(self, now: float) -> bool:
        return not self.bits and self.ring(now) is None


def chime_wav(rate: int = 44100) -> bytes:
    """שני צלילים רכים שעולים, כקובץ WAV בזיכרון."""
    total = int(rate * 0.85)
    samples = [0.0] * total
    for freq, at in ((784, 0.0), (1175, 0.12)):
        start = int(at * rate)
        for i in range(int(rate * 0.7)):
            if start + i >= total:
                break
            t = i / rate
            env = min(1.0, t / 0.02) * math.exp(-t * 7.5)
            samples[start + i] += 0.18 * env * math.sin(math.tau * freq * t)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(int(max(-1, min(1, s)) * 32767).to_bytes(2, "little", signed=True) for s in samples))
    return out.getvalue()


_sound = None


def chime():
    global _sound
    import AppKit

    if _sound is None:
        from Foundation import NSData

        wav = chime_wav()
        _sound = AppKit.NSSound.alloc().initWithData_(NSData.dataWithBytes_length_(wav, len(wav)))
    _sound.stop()
    _sound.play()


class Layer:
    """שכבה שקופה סביב ג'קי שמציירת את החגיגה ונעלמת לבד. לחיצות עוברות דרכה.
    center(): מרכז הגוף בקואורדינטות מסך של AppKit (ראשית למטה משמאל)."""

    def __init__(self, center):
        self.center = center
        self.burst, self.panel, self.view, self.timer = None, None, None, None
        self.last = 0.0

    def start(self):
        import AppKit
        from Foundation import NSRunLoop, NSRunLoopCommonModes, NSTimer

        from .game import _objc

        cx, cy = self.center()
        frame = ((cx - SIZE[0] / 2, cy - SIZE[1] * 0.45), SIZE)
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
            self.view = classes["view"].alloc().initWithFrame_(((0, 0), SIZE))
            self.view.owner = self
            self.panel.setContentView_(self.view)
            self.driver = classes["driver"].alloc().init()
            self.driver.owner = self
        self.panel.setFrame_display_(frame, False)
        now = time.monotonic()
        # בשכבה ההפוכה (ראשית למעלה) ג'קי יושב קצת מתחת לאמצע, והקונפטי יוצא מגובה החזה
        self.burst, self.last = Burst((SIZE[0] / 2, SIZE[1] * 0.45), now), now
        self.panel.orderFrontRegardless()
        if self.timer is None:
            self.timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(1 / FPS, self.driver, "step:", None, True)
            NSRunLoop.currentRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)

    def stop(self):
        if self.timer is not None:
            self.timer.invalidate()
            self.timer = None
        if self.panel is not None:
            self.panel.orderOut_(None)

    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.05), now
        self.burst.step(dt, SIZE[1])
        self.view.setNeedsDisplay_(True)
        if self.burst.over(now):
            self.stop()

    def draw(self):
        import AppKit

        if self.burst is None:
            return
        rgb = lambda c, a=1.0: AppKit.NSColor.colorWithRed_green_blue_alpha_(c[0], c[1], c[2], a)
        ring = self.burst.ring(time.monotonic())
        if ring:
            r, alpha = ring
            x, y = self.burst.origin
            path = AppKit.NSBezierPath.bezierPathWithOvalInRect_(((x - r, y - r), (r * 2, r * 2)))
            path.setLineWidth_(3)
            rgb(GREEN, 0.8 * alpha).setStroke()
            path.stroke()
        for x, y, _, _, rot, _, w, h, color, life in self.burst.bits:
            AppKit.NSGraphicsContext.saveGraphicsState()
            t = AppKit.NSAffineTransform.transform()
            t.translateXBy_yBy_(x, y)
            t.rotateByRadians_(rot)
            t.concat()
            rgb(color, max(0.0, min(1.0, life))).setFill()
            AppKit.NSRectFill(((-w / 2, -h / 2), (w, h)))
            AppKit.NSGraphicsContext.restoreGraphicsState()
