"""תפריט המשחקים הקטן שנפתח ליד ג'קי: מרוץ מכוניות או יריות.

נראה כמו תפריט הצד של ג'קי (זכוכית כהה, מסגרת דקה, טקסט לבן מודגש). מקבל מקלדת בלי להפעיל את ג'קי
כאפליקציה: חצים למעלה ולמטה, Enter להתחלה, Esc לסגירה. לחיצה מחוץ לתפריט סוגרת אותו.
"""
GAMES = [("race", "🏎️", "מרוץ מכוניות"), ("shooter", "🎯", "יריות")]
MENU_W, ROW, HEAD, PAD = 160, 28, 22, 6
TIP_W, GAP = 150, 8
UP, DOWN, RETURN, ENTER, ESC = 126, 125, 36, 76, 53

_classes = {}


def _objc():
    """מחלקות Objective-C נרשמות פעם אחת לכל תהליך."""
    if not _classes:
        import AppKit

        class PickerPanel(AppKit.NSPanel):
            def canBecomeKeyWindow(self):
                return True

            def resignKeyWindow(self):  # לחצו במקום אחר: נסגר
                AppKit.NSPanel.resignKeyWindow(self)
                self.owner.close()

        class PickerView(AppKit.NSView):
            def isFlipped(self):
                return True

            def acceptsFirstResponder(self):
                return True

            def acceptsFirstMouse_(self, event):
                return True

            def drawRect_(self, rect):
                self.owner.draw()

            def keyDown_(self, event):
                self.owner.key(event.keyCode())

            def mouseMoved_(self, event):
                self.owner.hover(self.convertPoint_fromView_(event.locationInWindow(), None))

            def mouseDown_(self, event):
                self.owner.click(self.convertPoint_fromView_(event.locationInWindow(), None))

        _classes.update(panel=PickerPanel, view=PickerView)
    return _classes


class Picker:
    """anchor: החלון של ג'קי. on_pick(game): "race" או "shooter". hint(game): טולטיפ לשורה, או None."""

    def __init__(self, anchor, on_pick, hint=lambda game: None):
        self.anchor, self.on_pick, self.hint = anchor, on_pick, hint
        self.panel = self.view = None
        self.selected = 0

    @property
    def open(self) -> bool:
        return bool(self.panel and self.panel.isVisible())

    def toggle(self, selected: str | None = None):
        self.close() if self.open else self.show(selected)

    def show(self, selected: str | None = None):
        import AppKit

        if selected:
            self.selected = [g[0] for g in GAMES].index(selected)
        height = PAD * 2 + HEAD + ROW * len(GAMES)
        width = TIP_W + GAP + MENU_W
        if self.panel is None:
            classes = _objc()
            self.panel = classes["panel"].alloc().initWithContentRect_styleMask_backing_defer_(
                ((0, 0), (width, height)),
                AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel,
                AppKit.NSBackingStoreBuffered, False)
            self.panel.owner = self
            self.panel.setOpaque_(False)  # הפיקסלים השקופים (מקום הטולטיפ) מעבירים לחיצות הלאה
            self.panel.setBackgroundColor_(AppKit.NSColor.clearColor())
            self.panel.setHasShadow_(False)
            self.panel.setLevel_(AppKit.NSFloatingWindowLevel + 1)
            self.panel.setHidesOnDeactivate_(False)
            self.panel.setAcceptsMouseMovedEvents_(True)
            self.panel.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                              | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
            self.view = classes["view"].alloc().initWithFrame_(((0, 0), (width, height)))
            self.view.owner = self
            self.panel.setContentView_(self.view)
        f = self.anchor.frame()
        screen = (self.anchor.screen() or AppKit.NSScreen.mainScreen()).visibleFrame()
        x = f.origin.x - width + 4                      # משמאל לג'קי, כמו תפריט הצד
        if x < screen.origin.x:                         # אין מקום משמאל: מימין לו
            x = f.origin.x + f.size.width - TIP_W - GAP
        y = max(screen.origin.y, f.origin.y + 30)
        self.panel.setFrame_display_(((x, y), (width, height)), True)
        self.view.setNeedsDisplay_(True)
        self.panel.makeKeyAndOrderFront_(None)
        self.panel.makeFirstResponder_(self.view)

    def close(self):
        if self.open:
            self.panel.orderOut_(None)

    def pick(self):
        game = GAMES[self.selected][0]
        self.close()
        self.on_pick(game)

    def key(self, code: int):
        if code == ESC:
            self.close()
        elif code in (RETURN, ENTER):
            self.pick()
        elif code in (UP, DOWN):
            self.selected = (self.selected + (1 if code == DOWN else -1)) % len(GAMES)
            self.view.setNeedsDisplay_(True)

    def row_at(self, point):
        x, y = point.x, point.y
        if x < TIP_W + GAP:
            return None
        i = int((y - PAD - HEAD) // ROW)
        return i if 0 <= i < len(GAMES) and y >= PAD + HEAD else None

    def hover(self, point):
        i = self.row_at(point)
        if i is not None and i != self.selected:
            self.selected = i
            self.view.setNeedsDisplay_(True)

    def click(self, point):
        i = self.row_at(point)
        if i is not None:
            self.selected = i
            self.pick()

    def draw(self):
        import AppKit

        left, height = TIP_W + GAP, PAD * 2 + HEAD + ROW * len(GAMES)
        white = lambda a: AppKit.NSColor.colorWithWhite_alpha_(1, a)
        box = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((left + 0.5, 0.5), (MENU_W - 1, height - 1)), 10, 10)
        AppKit.NSColor.colorWithWhite_alpha_(0.06, 0.82).setFill()
        box.fill()
        white(0.12).setStroke()
        box.stroke()

        def text(s, right, mid_y, size, color, bold=False, align_left=None):
            font = AppKit.NSFont.boldSystemFontOfSize_(size) if bold else AppKit.NSFont.systemFontOfSize_(size)
            attrs = {AppKit.NSFontAttributeName: font, AppKit.NSForegroundColorAttributeName: color}
            ns = AppKit.NSString.stringWithString_(s)
            w = ns.sizeWithAttributes_(attrs)
            x = align_left if align_left is not None else right - w.width
            ns.drawAtPoint_withAttributes_((x, mid_y - w.height / 2), attrs)
            return w

        text("משחקים", left + MENU_W - 12, PAD + HEAD / 2, 11, white(0.45))
        for i, (game, icon, title) in enumerate(GAMES):
            top = PAD + HEAD + i * ROW
            if i == self.selected:
                white(0.14).setFill()
                AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    ((left + 4, top), (MENU_W - 8, ROW - 2)), 6, 6).fill()
            mid = top + (ROW - 2) / 2
            text(icon, left + MENU_W - 12, mid, 15, white(1))
            text(title, left + MENU_W - 40, mid, 12, white(1), bold=True)

        tip = self.hint(GAMES[self.selected][0])
        if tip:  # טולטיפ קטן משמאל לשורה הנבחרת
            attrs = {AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_(11)}
            w = AppKit.NSString.stringWithString_(tip).sizeWithAttributes_(attrs)
            tw, th = min(TIP_W, w.width + 16), w.height + 8
            mid = PAD + HEAD + self.selected * ROW + (ROW - 2) / 2
            bubble = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                ((TIP_W - tw + 0.5, mid - th / 2 + 0.5), (tw - 1, th - 1)), 6, 6)
            AppKit.NSColor.colorWithWhite_alpha_(0.06, 0.9).setFill()
            bubble.fill()
            white(0.12).setStroke()
            bubble.stroke()
            text(tip, 0, mid, 11, white(1), align_left=TIP_W - tw + 8)
