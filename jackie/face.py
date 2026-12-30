"""הפרצוף, 64×32 פיקסלים. פונקציה אחת שמחזירה תמונה, כך שאותו קוד יתאים גם למסך הלד.

בלי הבהובים: כל תנועה איטית, והעין נעצמת ונפתחת בהדרגה.
"""
import math

import numpy as np

W, H = 64, 32
STATES = ("awake", "noticing", "listening", "thinking", "speaking", "sleeping")
MOODS = ("eyeroll", "melting", "doubt", "laughing", "king", "hurt")
COLORS = {
    "awake": (255, 176, 60), "noticing": (255, 176, 60), "listening": (90, 220, 200), "thinking": (150, 150, 255),
    "speaking": (255, 176, 60), "sleeping": (90, 100, 170),
}
_Y, _X = np.mgrid[0:H, 0:W]


def _eye(mask, cx, cy, w, h):
    """עין מלאה עם פינות מעוגלות."""
    h = max(1.0, h)
    dx, dy = np.abs(_X - cx) / (w / 2), np.abs(_Y - cy) / (h / 2)
    mask |= (dx ** 4 + dy ** 4) < 0.97


def _arc(mask, cx, cy, w, bend, thick=2):
    """קו מעוקל. bend חיובי מחייך, שלילי הוא קשת הפוכה."""
    for x in range(int(cx - w / 2), int(cx + w / 2) + 1):
        y = round(cy + bend * (1 - ((x - cx) / (w / 2)) ** 2))
        if 0 <= x < W:
            mask[max(0, y):max(0, min(H, y + thick)), x] = True


def _lid(t: float) -> float:
    """עפעוף איטי, פעם בחמש שניות."""
    p = (t % 5.0) / 0.5
    return 1.0 if p >= 1 else 1 - 0.9 * math.sin(math.pi * p)


WHITE, AMBER, BLUE, RED, PINK, OFF = (244, 241, 230), (255, 178, 56), (90, 184, 255), (255, 90, 90), (255, 143, 176), (0, 0, 0)


def _mood(name: str) -> np.ndarray:
    """פרצופים מצחיקים. תמונה קבועה בלי תנועה, כדי לא למשוך את העין בנהיגה."""
    img = np.zeros((H, W, 3), np.uint8)

    def rect(x, y, w, h, c):
        img[y:y + h, x:x + w] = c

    def line(points, c):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            n = max(abs(x1 - x0), abs(y1 - y0))
            for i in range(n + 1):
                x, y = math.floor(x0 + (x1 - x0) * i / n + 0.5), math.floor(y0 + (y1 - y0) * i / n + 0.5)
                img[y:y + 2, x] = c

    def oval(cx, cy, rx, ry, c, top=0):
        img[((_X - cx) / rx) ** 2 + ((_Y - cy) / ry) ** 2 <= 1] = c
        img[:top] = OFF if top else img[:top]

    if name == "eyeroll":
        for c in (18, 46):
            oval(c, 13, 8, 6, WHITE)
        img[:12] = OFF
        for c in (18, 46):
            line([(c - 9, 11), (c + 9, 11)], AMBER)
            rect(c + 3, 13, 4, 4, OFF)
        line([(24, 25), (40, 25)], WHITE)
    elif name == "melting":
        line([(10, 15), (25, 11)], WHITE)
        line([(54, 15), (39, 11)], WHITE)
        line([(14, 19), (23, 17)], AMBER)
        line([(50, 19), (41, 17)], AMBER)
        line([(22, 26), (26, 24), (30, 26), (34, 24), (38, 26), (42, 24)], WHITE)
        rect(40, 27, 2, 4, BLUE)
    elif name == "doubt":
        oval(18, 14, 8, 6, WHITE, top=13)
        line([(9, 11), (27, 12)], AMBER)
        rect(17, 14, 4, 4, OFF)
        oval(46, 13, 8, 7, WHITE)
        rect(44, 11, 4, 4, OFF)
        line([(37, 4), (46, 1), (55, 3)], AMBER)
        line([(24, 26), (36, 26), (42, 22)], WHITE)
    elif name == "laughing":
        oval(32, 20, 11, 10, WHITE, top=20)
        oval(32, 27, 6, 3, RED)
        line([(12, 7), (22, 12), (12, 17)], WHITE)
        line([(52, 7), (42, 12), (52, 17)], WHITE)
        rect(7, 17, 2, 5, BLUE)
        rect(55, 17, 2, 5, BLUE)
    elif name == "king":
        for x in (8, 36):
            rect(x, 7, 20, 11, AMBER)
            rect(x + 1, 9, 18, 8, OFF)
            line([(x + 4, 14), (x + 8, 10)], WHITE)
        rect(28, 8, 8, 2, AMBER)
        line([(24, 25), (36, 25), (41, 22)], WHITE)
        line([(37, 25), (47, 28)], AMBER)
    elif name == "hurt":
        for c, pupil, brow in ((18, 11, [(9, 6), (25, 10)]), (46, 39, [(55, 6), (39, 10)])):
            oval(c, 15, 7, 5, WHITE)
            rect(pupil, 13, 4, 4, OFF)
            line(brow, AMBER)
        line([(27, 27), (30, 24), (34, 24), (37, 27)], WHITE)
        rect(6, 22, 5, 2, PINK)
        rect(53, 22, 5, 2, PINK)
    return img


_MOOD_IMAGES = {name: _mood(name) for name in MOODS}


class Fader:
    """מעבר רך בין פרצופים, בלי קפיצה."""

    SECONDS = 0.35

    def __init__(self):
        self.state, self.since, self.old, self.last = None, 0.0, None, None

    def frame(self, state: str, t: float, level: float, brightness: float) -> np.ndarray:
        if state != self.state:
            self.state, self.since, self.old = state, t, self.last
        new = render(state, t, level, brightness)
        k = (t - self.since) / self.SECONDS
        if self.old is not None and k < 1:
            new = (self.old * (1 - k) + new * k).astype(np.uint8)
        self.last = new
        return new


def render(state: str, t: float, level: float = 0.0, brightness: float = 1.0) -> np.ndarray:
    if state in _MOOD_IMAGES:
        return (_MOOD_IMAGES[state] * brightness).astype(np.uint8)
    m = np.zeros((H, W), bool)
    lx, rx, ey, mouth = 19, 44, 11, 24
    if state == "sleeping":
        _arc(m, lx, ey, 10, 2)
        _arc(m, rx, ey, 10, 2)
        _eye(m, 31.5, mouth, 5, 2.5 + math.sin(t * 1.2))
        k = (t / 4) % 1  # Z קטנה שעולה לאט
        zx, zy = 55 + round(2 * k), 9 - round(6 * k)
        m[zy, zx:zx + 4] = m[zy + 3, zx:zx + 4] = True
        m[zy + 1, zx + 2] = m[zy + 2, zx + 1] = True
    elif state == "thinking":
        look = 3 * math.sin(t * 1.3)
        _eye(m, lx + look, ey - 1, 8, 9 * _lid(t))
        _eye(m, rx + look, ey - 1, 8, 5 * _lid(t))  # עין אחת מצומצמת: ספקן
        if level > 0.05:
            _eye(m, 33, mouth, 9, 2 + 7 * min(1.0, level))
        else:
            _arc(m, 33, mouth, 8, 0)
    elif state == "noticing":  # מישהו מדבר: מרים מבט, עוד לא יודע אם אליו
        _eye(m, lx, ey - 1, 9, 13 * _lid(t))
        _eye(m, rx, ey - 1, 9, 12 * _lid(t))
        _arc(m, 32, mouth - 1, 12, 1)
    elif state == "listening":
        _eye(m, lx, ey, 10, 13 * _lid(t))
        _eye(m, rx, ey, 10, 13 * _lid(t))
        _arc(m, 31.5, mouth, 8, 1)
    elif state == "speaking":
        _eye(m, lx, ey, 9, 11 * _lid(t))
        _eye(m, rx, ey, 9, 11 * _lid(t))
        _eye(m, 31.5, mouth, 14, 2 + 9 * max(0.0, min(1.0, level)))
    else:
        _eye(m, lx, ey, 9, 11 * _lid(t))
        _eye(m, rx, ey, 9, 8 * _lid(t))
        _arc(m, 32, mouth - 1, 14, 2)
        m[mouth - 2, 39] = m[mouth - 3, 40] = True  # חיוך עקום
    img = np.zeros((H, W, 3), np.uint8)
    img[m] = [int(c * brightness) for c in COLORS[state]]
    return img
