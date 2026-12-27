"""How the store looks: warm black and ivory, as in the theme Plume. The window decides what is shown.

Everything is plain QPainter, so it needs no graphics card. Sizes follow the system's font, and
nothing is painted while nothing changes. Movements are short, and there are none if the user
has turned animations off.
"""
import math
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QFontInfo, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap,
                           QPixmapCache, QTextLayout, QTextOption)
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QLabel, QLineEdit, QScrollArea, QScrollBar, QStyle, QVBoxLayout, QWidget

ART = Path(__file__).parent / "art"
BACK, RAISED, TILE, LINE = QColor("#171614"), QColor("#201E1C"), QColor("#262421"), QColor("#302D2A")
TEXT, SOFT, QUIET = QColor("#EFE8DE"), QColor("#B3AAA0"), QColor("#928A80")
MAIN, INK = QColor("#E3D6C4"), QColor("#1B1815")       # the main button, and the words on it
ROUND = 9        # the corners of buttons, fields and tabs
Flag, Weight, Role = Qt.AlignmentFlag, QFont.Weight, QPalette.ColorRole


def px(n):
    """A length that grows with the system's font. The design was drawn for 14 pixels."""
    return round(n * QFontInfo(QApplication.font()).pixelSize() / 14)


def type_(size, weight=Weight.Normal):
    f = QFont(QApplication.font())
    f.setPixelSize(max(8, px(size)))
    f.setWeight(weight)
    return f


def clear(color, opacity):
    c = QColor(color)
    c.setAlphaF(opacity)
    return c


def palette():
    """The store is always dark, whatever the theme is, because its pictures are made for that."""
    look = QPalette(QApplication.palette())
    for role, color in ((Role.Window, BACK), (Role.WindowText, TEXT), (Role.Base, BACK), (Role.Text, TEXT), (Role.Button, TILE), (Role.ButtonText, TEXT),
                        (Role.PlaceholderText, QUIET), (Role.Highlight, MAIN), (Role.HighlightedText, INK), (Role.Link, MAIN)):
        look.setColor(role, color)
    return look


def lines(text, font, width, most):
    """Break text into at most this many lines, the last one with an ellipsis if there is more."""
    layout, found, m = QTextLayout(text, font), [], QFontMetrics(font)
    layout.setTextOption(QTextOption(Flag.AlignLeft))
    layout.beginLayout()
    while len(found) < most and (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        found.append((line.textStart(), line.textLength()))
    layout.endLayout()
    parts = [text[a:a + n].strip() for a, n in found]
    if parts:
        last = found[-1][0]
        parts[-1] = m.elidedText(text[last:].strip(), Qt.TextElideMode.ElideRight, width)
    return parts


def round_rect(p, r, radius, fill=None, edge=None, width=1.):
    p.setPen(QPen(edge, width) if edge is not None else Qt.PenStyle.NoPen)
    p.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
    half = width / 2 if edge is not None else 0
    p.drawRoundedRect(QRectF(r).adjusted(half, half, -half, -half), radius, radius)


def brush(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return p


def draw_mark(p, x, y, size):
    """The badge of an app that its own maker publishes: a small seal with a tick."""
    c, r, seal = QPointF(x + size / 2, y + size / 2), size / 2, QPainterPath()
    for n in range(97):
        a = n / 96 * 2 * math.pi
        q = r * (.93 + .07 * math.cos(8 * a))
        at = c + QPointF(math.cos(a) * q, math.sin(a) * q)
        seal.lineTo(at) if n else seal.moveTo(at)
    p.fillPath(seal, MAIN)
    p.setPen(QPen(INK, size * .115, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline([c + QPointF(-.42 * r, .03 * r), c + QPointF(-.1 * r, .35 * r), c + QPointF(.44 * r, -.3 * r)])


def draw_star(p, x, y, size):
    star, c = QPainterPath(), QPointF(x + size / 2, y + size * .53)
    for n in range(10):
        a, q = -math.pi / 2 + n * math.pi / 5, size / 2 * (1 if n % 2 == 0 else .42)
        at = c + QPointF(math.cos(a) * q, math.sin(a) * q)
        star.lineTo(at) if n else star.moveTo(at)
    star.closeSubpath()
    p.setPen(QPen(MAIN, size * .08, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(MAIN)
    p.drawPath(star)


def moves(widget):
    return bool(widget.style().styleHint(QStyle.StyleHint.SH_Widget_Animation_Duration, None, widget))


class Move(QVariantAnimation):
    """A number on its way to another. It calls show with each value, or only with the last one."""

    def __init__(self, parent, show, value=0., ms=180):
        super().__init__(parent)
        self.value, self.show = float(value), show
        self.setDuration(ms)
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.valueChanged.connect(self.take)

    def take(self, value):
        self.value = float(value)
        self.show(self.value)

    def to(self, value):
        self.stop()
        if not moves(self.parent()) or not self.parent().isVisible():
            self.take(value)
        elif value != self.value:
            self.setStartValue(self.value)
            self.setEndValue(float(value))
            self.start()


class Pressed(QAbstractButton):
    """A real button, so that the keyboard and screen readers work. Each kind paints itself."""

    def __init__(self, text="", action=None):
        super().__init__()
        self.setText(text)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if action:
            self.clicked.connect(lambda: action())

    def lit(self):
        return self.isEnabled() and (self.underMouse() or self.isDown())

    def ringed(self):
        """Whether to show where the keyboard is. A mouse click alone doesn't."""
        return self.hasFocus() and getattr(self, "by_key", False)

    def focusInEvent(self, event):
        self.by_key = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)

    def let_go(self):
        """From a button that goes away Qt hands the keyboard on as if Tab had been pressed, and another one gets the ring. After a mouse click nobody
        asked for that: the page gets the keyboard then, for its keys to scroll."""
        if self.hasFocus() and not self.ringed():
            place = self.parentWidget()
            while place and not isinstance(place, Page):
                place = place.parentWidget()
            if place and place.isVisible():
                place.setFocus()
            else:
                self.clearFocus()

    def setEnabled(self, enabled):
        if not enabled:
            self.let_go()
        super().setEnabled(enabled)

    def hideEvent(self, event):
        self.let_go()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.isAutoRepeat():  # a key that is held down must not press what appears later
            event.accept()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):  # Qt only does this in dialogs
            self.click()
        else:
            super().keyPressEvent(event)


class Pill(Pressed):
    """A button. While something is being installed it fills up instead."""

    def __init__(self, text, action=None, main=False, large=False, plain=False, wary=False):
        """wary: at the end of a line in a list. When a line above goes, this button comes to lie under the mouse."""
        super().__init__(text, action and (lambda: self.settled() and action()))
        self.fresh, self.wary = False, wary
        self.main, self.large, self.plain, self.part, self.stops = main, large, plain, None, False
        self.fill = Move(self, lambda _v: self.update(), 0, 350)
        self.setFont(type_(15.5 if large else 13.5, Weight.DemiBold if main else Weight.Medium))

    def say(self, text, part=None, stops=False, enabled=True, name=""):
        """Show a word, and how far it is: from 0 to 1."""
        if (text, part, stops, enabled) == (self.text(), self.part, self.stops, self.isEnabled()):
            return
        if part is None or self.part is None:
            self.freshen(part is not None and self.underMouse())  # the mouse still lies where it was clicked
            self.fill.stop()
            self.fill.value = part or 0.
        else:
            self.fill.to(part)
        self.part, self.stops = part, stops
        self.setText(text)
        self.setAccessibleName(f"{text} {name}".strip())
        self.setToolTip("Stop" if stops else "")
        self.setEnabled(enabled)
        self.updateGeometry()
        self.update()

    def settled(self):
        """Whether a click is meant: the second half of a double click must not stop what the first one began, nor press what came into its place."""
        return not (self.fresh and (self.stops or self.wary) and self.underMouse())

    def freshen(self, fresh):
        self.fresh = fresh
        if fresh:
            QTimer.singleShot(QApplication.doubleClickInterval() + 200, self, self.calm)

    def calm(self):
        self.fresh = False
        self.update()

    def showEvent(self, event):
        if self.wary:
            self.freshen(True)
        super().showEvent(event)

    def leaveEvent(self, event):
        self.fresh = False
        super().leaveEvent(event)

    def sizeHint(self):
        m, words = self.fontMetrics(), self.text()
        tall = px(39 if self.large else 28)
        wide = m.horizontalAdvance(words) + (4 if self.plain else px(36 if self.large else 24))
        if self.part is not None:
            wide = max(wide, m.horizontalAdvance("100 %") + px(36 if self.large else 24))
        return QSize(max(wide, round(tall * 1.5)), tall)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event):
        p, r = brush(self), QRectF(self.rect())
        corner, lit = px(ROUND), self.lit()
        color = TEXT if self.isEnabled() else QUIET
        if self.part is not None:
            round_rect(p, r, corner, clear(MAIN, .10), clear(MAIN, .45))
            p.save()
            shape = QPainterPath()
            shape.addRoundedRect(r, corner, corner)
            p.setClipPath(shape)
            p.fillRect(QRectF(r.x(), r.y(), r.width() * self.fill.value, r.height()), clear(MAIN, .42))
            p.restore()
        elif self.main:
            round_rect(p, r, corner, MAIN.lighter(108) if lit else MAIN)
            color = INK
        elif self.plain:
            color = MAIN.lighter(118) if lit else MAIN
        else:
            round_rect(p, r, corner, clear(TEXT, .13 if lit else .055), clear(TEXT, .30 if lit else .17))
        if self.ringed():
            round_rect(p, r.adjusted(2, 2, -2, -2), corner - 2, None, INK if self.main and self.part is None else MAIN, 1.5)
        p.setPen(color)
        p.setFont(self.font())
        p.drawText(r, Flag.AlignCenter, "Stop" if self.stops and lit and not self.fresh else self.text())


class Tabs(QWidget):
    chosen = Signal(str)

    class Tab(Pressed):
        def paintEvent(self, _event):
            box, p = self.parent(), brush(self)
            here = box.here == self.text()
            r = self.rect()
            if here:
                r = r.adjusted(px(12), 0, 0, 0)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(MAIN)
                x = (self.width() - self.fontMetrics().horizontalAdvance(self.text())) / 2 - px(4)
                p.drawEllipse(QPointF(x, self.height() / 2 + .5), px(6) / 2, px(6) / 2)
            p.setPen(TEXT if here or self.lit() else SOFT)
            p.drawText(r, Flag.AlignCenter, self.text())
            if self.ringed():
                round_rect(p, QRectF(self.rect()).adjusted(3, 3, -3, -3), px(ROUND) - 3, None, MAIN, 1.5)

    def __init__(self, names):
        super().__init__()
        self.here, self.count = names[0], 0
        self.tabs = {}
        for n in names:
            tab = self.tabs[n] = self.Tab(n, lambda n=n: self.chosen.emit(n))
            tab.setParent(self)
            tab.setFont(type_(15, Weight.Medium))
        self.slide = Move(self, lambda _v: self.update(), 0, 260)
        self.from_ = self.to_ = QRectF()
        self.lay()

    def lay(self):
        x, pad, tall = px(5), px(5), px(34)
        for tab in self.tabs.values():
            wide = tab.fontMetrics().horizontalAdvance(tab.text()) + px(44)
            tab.setGeometry(x, pad + px(7), wide, tall)
            x += wide
        self.setFixedSize(x + pad, tall + 2 * pad + px(14))
        self.to_ = self.from_ = self.place_of(self.here)

    def place_of(self, name):
        return QRectF(self.tabs[name].geometry()) if name else QRectF()

    def at(self):
        v, a, b = self.slide.value, self.from_, self.to_
        return QRectF(a.x() + (b.x() - a.x()) * v, a.y(), a.width() + (b.width() - a.width()) * v, a.height())

    def go(self, name):
        """Move the frame to a tab. No name takes it away, for a page that belongs to none."""
        if name != self.here:
            self.from_ = self.at() if self.here else self.place_of(name)
            self.here = name
            self.to_ = self.place_of(name) if name else self.from_
            self.slide.stop()
            self.slide.value = 0.
            self.slide.to(1)
            for t in self.tabs.values():
                t.update()
            self.update()

    def badge(self, count):
        self.count = count
        self.tabs["Updates"].setAccessibleName(f"Updates, {count}" if count else "Updates")
        self.update()

    def paintEvent(self, _event):
        p, gap = brush(self), px(7)
        r = QRectF(self.rect()).adjusted(0, gap, 0, -gap)
        round_rect(p, r, px(ROUND + 4), RAISED, clear(TEXT, .13))
        if self.here:
            at = self.at()
            round_rect(p, at, px(ROUND), clear(MAIN, .14), clear(MAIN, .24))
        if self.count:
            words = str(self.count) if self.count < 100 else "99+"
            f = type_(10.5, Weight.Bold)
            tall = px(17)
            wide = max(tall, QFontMetrics(f).horizontalAdvance(words) + px(9))
            spot = QRectF(self.tabs["Updates"].geometry().right() - px(20), gap - px(4), wide, tall)
            round_rect(p, spot, tall / 2, MAIN)
            p.setFont(f)
            p.setPen(INK)
            p.drawText(spot, Flag.AlignCenter, words)


class Search(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setFrame(False)
        self.setPalette(palette_of_field())
        self.setFont(type_(15))
        self.setPlaceholderText("Search apps…")
        self.setAccessibleName("Search apps")
        self.setTextMargins(px(36), 0, px(12), 0)
        self.setFixedHeight(px(36))
        self.textChanged.connect(lambda _t: self.update())

    def paintEvent(self, event):
        p = brush(self)
        round_rect(p, self.rect(), px(ROUND), TILE, clear(MAIN, .75) if self.hasFocus() else clear(TEXT, .14))
        c, r = QPointF(px(19), self.height() / 2 - 1), px(13) / 2
        p.setPen(QPen(SOFT, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(c, r, r)
        p.drawLine(c + QPointF(r * .75, r * .75), c + QPointF(r * 1.35, r * 1.35))
        hint = "Ctrl K"
        if not self.text() and self.width() > px(175):
            p.setFont(type_(12.5))
            p.setPen(QUIET)
            p.drawText(self.rect().adjusted(0, 0, -px(12), 0), Flag.AlignRight | Flag.AlignVCenter, hint)
        p.end()
        super().paintEvent(event)


def palette_of_field():
    look = palette()
    look.setColor(Role.Base, QColor(0, 0, 0, 0))
    return look


class Face(Pressed):
    """The user's own picture, or the first letter of their name."""

    def __init__(self, name, picture, action):
        super().__init__("My apps", action)
        self.setToolTip("My apps")
        self.letter, self.picture = (name[:1] or "?").upper(), picture
        self.setFixedSize(px(36), px(36))

    def paintEvent(self, _event):
        p, r = brush(self), QRectF(self.rect()).adjusted(1, 1, -1, -1)
        ring = QPainterPath()
        ring.addEllipse(r)
        if self.picture.isNull():
            p.fillPath(ring, LINE)
            p.setFont(type_(15, Weight.DemiBold))
            p.setPen(MAIN)
            p.drawText(r, Flag.AlignCenter, self.letter)
        else:
            p.setClipPath(ring)
            fit = self.picture.scaled(self.size() * self.devicePixelRatioF(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(r, fit, QRectF((fit.width() - fit.height()) / 2 if fit.width() > fit.height() else 0, 0, min(fit.width(), fit.height()), min(fit.width(), fit.height())))
            p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(MAIN if self.lit() or self.ringed() else clear(TEXT, .22), 1.5))
        p.drawEllipse(r)


class Top(QWidget):
    """The store's name, its places, the search and the user. In a narrow window it has two rows."""

    def __init__(self, tabs, find, face):
        super().__init__()
        self.tabs, self.find, self.face = tabs, find, face
        for w in (tabs, find, face):
            w.setParent(self)
        self.setFixedHeight(px(84))

    def narrow(self):
        return self.width() < self.tabs.width() + 2 * px(230)

    def resizeEvent(self, _event):
        w, side, two = self.width(), px(36) if self.width() >= px(900) else px(20), self.narrow()
        self.setFixedHeight(px(122 if two else 84))
        line = px(38) if two else self.height() // 2
        self.tabs.move((w - self.tabs.width()) // 2, px(66) if two else line - self.tabs.height() // 2)
        self.face.move(w - side - self.face.width(), line - self.face.height() // 2)
        end = self.face.x() - px(14)
        wide = min(px(300), end - side - px(180)) if two else min(px(240), end - self.tabs.geometry().right() - px(20))
        self.find.setGeometry(end - wide, line - self.find.height() // 2, wide, self.find.height())
        self.side, self.line = side, line

    def paintEvent(self, _event):
        p = brush(self)
        r = QRectF(self.side, self.line - px(13), px(26), px(26))
        round_rect(p, r, px(6), TILE, clear(TEXT, .12))
        bag = r.adjusted(px(6), px(8.5), -px(6), -px(4.5))
        round_rect(p, bag, px(2.4), MAIN)
        p.setPen(QPen(MAIN, px(1.6)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        k = bag.width() * .52
        p.drawArc(QRectF(bag.center().x() - k / 2, bag.top() - k * .62, k, k * 1.2), 0, 180 * 16)
        p.setPen(QPen(INK, px(1.3)))
        k = bag.width() * .34
        p.drawArc(QRectF(bag.center().x() - k / 2, bag.top() + px(1.6), k, k), 180 * 16, 180 * 16)
        p.setPen(TEXT)
        p.setFont(type_(17, Weight.DemiBold))
        p.drawText(QRectF(r.right() + px(12), self.line - px(20), px(200), px(40)), Flag.AlignVCenter, "Matjon")


def tile(p, r, icon, ratio):
    """An app's own icon with nothing behind it, or an empty tile until it has arrived."""
    side = r.width() * .94
    if icon.isNull():
        round_rect(p, r, r.width() * .19, TILE, clear(TEXT, .12))
    else:
        key = f"valcon-store-{icon.cacheKey()}-{round(side * ratio)}"
        fit = QPixmap()
        if not QPixmapCache.find(key, fit):
            fit = icon.scaled(QSize(round(side * ratio), round(side * ratio)), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            QPixmapCache.insert(key, fit)
        w, h = fit.width() / ratio, fit.height() / ratio
        p.drawPixmap(QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h), fit, QRectF(fit.rect()))


def draw_tag(p, x, y, words):
    f = type_(12.5)
    wide, tall = QFontMetrics(f).horizontalAdvance(words) + px(18), px(24)
    round_rect(p, QRectF(x, y, wide, tall), px(7), TILE, clear(TEXT, .11))
    p.setFont(f)
    p.setPen(SOFT)
    p.drawText(QRectF(x, y, wide, tall), Flag.AlignCenter, words)
    return x + wide


def draw_dot(p, x, middle):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(clear(TEXT, .30))
    p.drawEllipse(QPointF(x, middle), px(4) / 2, px(4) / 2)


def draw_stars(p, x, middle, rating, size, many=False):
    """The mean of what real users gave, and how many they are."""
    stars, count = rating
    f, box = type_(size), px(30)
    p.setFont(f)
    p.setPen(MAIN)
    words = f"{stars:.1f}"
    p.drawText(QRectF(x, middle - box / 2, px(60), box), Flag.AlignVCenter, words)
    x += QFontMetrics(f).horizontalAdvance(words) + px(5)
    draw_star(p, x, middle - px(size * .5), px(size))
    x += px(size + 5)
    if many:
        words = f"({count / 1000:.0f}k ratings)" if count >= 10000 else f"({count:,} ratings)"
        p.setPen(QUIET)
        p.drawText(QRectF(x, middle - box / 2, px(200), box), Flag.AlignVCenter, words)
        x += QFontMetrics(f).horizontalAdvance(words)
    return x


class Rated:
    def rate(self, rating):
        """Take on an app's rating that has come later."""
        if rating != self.item.rating:
            self.item.rating, self.now = rating, None
            self.update()


class Card(Rated, Pressed):
    """One app: its icon, what it is, and a button that installs or opens it."""

    def __init__(self, item, open_, act):
        super().__init__(item.name, lambda: open_(item))
        self.setAccessibleDescription(item.summary)
        self.item, self.rows = item, []
        self.pill = Pill("Install", lambda: act(item))
        self.pill.setParent(self)
        self.setFixedHeight(px(132))
        self.setMinimumWidth(px(250))

    def resizeEvent(self, _event):
        self.rows = lines(self.item.summary, type_(13.5), max(px(60), self.width() - px(89)), 2)
        self.place()

    def place(self):
        s = self.pill.sizeHint()
        self.pill.setGeometry(self.width() - s.width(), px(83), s.width(), s.height())

    def paintEvent(self, _event):
        p, lit = brush(self), self.lit()
        side, x, w, i = px(72), px(89), self.width(), self.item
        r = QRectF(0, px(12), side, side)
        tile(p, r, i.icon, self.devicePixelRatioF())
        if lit:
            round_rect(p, r, side * .19, clear(TEXT, .05), clear(MAIN, .55))
        f, mark = type_(16, Weight.DemiBold), px(17)
        m = QFontMetrics(f)
        name = m.elidedText(i.name, Qt.TextElideMode.ElideRight, w - x - (mark + px(8) if i.verified else 0))
        p.setFont(f)
        p.setPen(QColor("#FFFFFF") if lit else TEXT)
        p.drawText(QRectF(x, px(10), w - x, px(24)), Flag.AlignVCenter, name)
        if i.verified:
            draw_mark(p, x + m.horizontalAdvance(name) + px(8), px(22) - mark / 2, mark)
        f = type_(13.5)
        p.setFont(f)
        p.setPen(SOFT)
        for n, line in enumerate(self.rows):
            p.drawText(QRectF(x, px(36) + n * px(18), w - x, px(18)), Flag.AlignVCenter, line)
        end = draw_tag(p, x, px(85), i.tag)
        if i.rating:
            draw_dot(p, end + px(10), px(97))
            draw_stars(p, end + px(20), px(97), i.rating, 13.5)
        p.fillRect(QRectF(0, self.height() - 1, w, 1), clear(TEXT, .09))
        if self.ringed():
            round_rect(p, QRectF(self.rect()).adjusted(0, px(3), 0, -px(10)), px(14), None, MAIN, 1.5)


class Grid(QWidget):
    """Cards in as many columns as there is room for."""

    def __init__(self, even=False):
        super().__init__()
        self.cards, self.even = [], even  # even: rather full rows than as many columns as fit
        rule = self.sizePolicy()
        rule.setHeightForWidth(True)
        self.setSizePolicy(rule)

    def add(self, cards):
        for c in cards:
            c.setParent(self)
            c.show()
        self.cards += cards
        self.lay()
        self.updateGeometry()

    def columns(self, width):
        many = max(1, min(5, (width + px(34)) // px(330)))
        while self.even and len(self.cards) % many:
            many -= 1
        return many

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return -(-len(self.cards) // self.columns(width)) * px(134)

    def sizeHint(self):
        return QSize(px(700), self.heightForWidth(px(700)))

    def resizeEvent(self, event):
        if event.size().width() != event.oldSize().width():
            self.lay()

    def lay(self):
        many, gap = self.columns(self.width()), px(34)
        wide = (self.width() - gap * (many - 1)) // many
        tall = px(134)
        for n, c in enumerate(self.cards):
            c.setGeometry(n % many * (wide + gap), n // many * tall, wide, px(132))


class Hero(Rated, QWidget):
    """The featured app, with its logo in ivory glass, or unchanged where its makers ask for that. The dots lead to the others."""
    turned = Signal(int)

    class Dot(Pressed):
        def paintEvent(self, _event):
            p, here = brush(self), self.parent().number == self.number
            w = px(20 if here else 7)
            r = QRectF((self.width() - w) / 2, (self.height() - px(7)) / 2, w, px(7))
            round_rect(p, r, px(3.5), MAIN if here else clear(TEXT, .55 if self.lit() or self.ringed() else .22))

    def __init__(self, many, get, explore):
        super().__init__()
        self.number, self.item, self.feature, self.facts, self.old, self.now = 0, None, None, [], None, None
        self.get, self.more = Pill("Get", get, main=True, large=True), Pill("Explore Features", explore, large=True)
        self.dots = []
        for n in range(many if many > 1 else 0):
            d = self.Dot("", lambda n=n: self.turned.emit(n))
            d.number = n
            self.dots.append(d)
        for w in (self.get, self.more, *self.dots):
            w.setParent(self)
        self.fade = Move(self, lambda _v: self.update(), 1, 320)
        self.setFixedHeight(px(338))

    def show_(self, number, feature, item):
        self.old = self.now if self.item else None
        self.number, self.feature, self.item, self.facts, self.now = number, feature, item, [], None
        for d in self.dots:
            d.setAccessibleName(f"Featured app {d.number + 1}")
            d.update()
        self.fade.stop()
        self.fade.value = 0. if self.old else 1.
        self.fade.to(1)
        self.place()
        self.update()

    def know(self, facts):
        if facts != self.facts:
            self.facts, self.now = facts, None
            self.update()

    def resizeEvent(self, _event):
        self.now = self.old = None
        self.place()

    def place(self):
        x, y = px(36), px(272)
        s = self.get.sizeHint()
        self.get.setGeometry(x, y, s.width(), s.height())
        t = self.more.sizeHint()
        self.more.setGeometry(x + s.width() + px(14), y, t.width(), t.height())
        for d in self.dots:
            d.setGeometry(self.width() - px(24) - (len(self.dots) - d.number) * px(24), self.height() - px(34), px(24), px(20))

    def paintEvent(self, _event):
        if self.now is None or self.now.devicePixelRatio() != self.devicePixelRatioF():
            self.now = self.draw()
        p, v = QPainter(self), self.fade.value
        if v < 1 and self.old:
            p.drawPixmap(0, 0, self.old)
            p.setOpacity(v)
        p.drawPixmap(0, 0, self.now)
        if v == 1:
            self.old = None

    def draw(self):
        ratio, w, h = self.devicePixelRatioF(), self.width(), self.height()
        picture = QPixmap(self.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(BACK)
        p = brush(picture)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, w, h), px(16), px(16))
        p.setClipPath(shape)
        p.fillRect(0, 0, w, h, RAISED)
        roomy = w > px(760)
        middle = QPointF(w - h * .755 if w > px(1000) else w - h * .56, h * .5)
        art = QPixmap(str(ART / f"{self.feature['art']}.webp"))
        if not art.isNull() and (roomy or not self.feature.get("unchanged")):    # a faint logo is a changed one
            tall = h * .95
            wide = tall * art.width() / art.height()
            fit = art.scaled(QSize(round(wide * ratio), round(tall * ratio)), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.setOpacity(1 if roomy else .16)
            p.drawPixmap(QRectF(middle.x() - wide / 2, middle.y() - tall / 2, wide, tall), fit, QRectF(fit.rect()))
            p.setOpacity(1)
        p.setClipping(False)
        round_rect(p, QRectF(0, 0, w, h), px(16), None, clear(TEXT, .12))

        x, i = px(36), self.item
        room = (middle.x() - h * .40 if roomy else w - px(20)) - x
        f = type_(12.5, Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 103)
        words = "FEATURED APP"
        r = QRectF(x, px(34), QFontMetrics(f).horizontalAdvance(words) + px(22), px(25))
        round_rect(p, r, px(7), clear(MAIN, .14), clear(MAIN, .32))
        p.setFont(f)
        p.setPen(MAIN)
        p.drawText(r, Flag.AlignCenter, words)
        for size in (42, 38, 34, 30, 26, 22):
            f = type_(size, Weight.Bold)
            if QFontMetrics(f).horizontalAdvance(self.feature["title"]) <= room:
                break
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(x, px(68), room, px(58)), Flag.AlignVCenter, self.feature["title"])
        f = type_(21, Weight.Medium)
        p.setFont(f)
        p.setPen(TEXT)
        p.drawText(QRectF(x, px(132), room, px(32)), Flag.AlignVCenter, i.name)
        if i.verified:
            draw_mark(p, x + QFontMetrics(f).horizontalAdvance(i.name) + px(9), px(148) - px(10), px(20))
        f = type_(15)
        p.setFont(f)
        p.setPen(SOFT)
        for n, line in enumerate(lines(self.feature["words"], f, min(room, px(460)), 2)):
            p.drawText(QRectF(x, px(167) + n * px(21), room, px(21)), Flag.AlignVCenter, line)
        self.draw_facts(p, x, px(232), room)
        p.end()
        return picture

    def draw_facts(self, p, x, middle, room):
        f, first, end = type_(13.5), True, x + room
        m = QFontMetrics(f)
        for words in self.facts:
            wide = m.horizontalAdvance(words)
            if x + wide > end:
                return
            if not first:
                draw_dot(p, x - px(12), middle)
            p.setFont(f)
            p.setPen(QUIET)
            p.drawText(QRectF(x, middle - px(12), wide + 4, px(24)), Flag.AlignVCenter, words)
            x, first = x + wide + px(24), False
        if self.item.rating and x + px(130) < end:
            if not first:
                draw_dot(p, x - px(12), middle)
            draw_stars(p, x, middle, self.item.rating, 13.5, many=True)


class Head(Rated, QWidget):
    """An app's page begins with this: a large icon, the name, and what it is."""

    def __init__(self, item):
        super().__init__()
        self.item, self.facts = item, []
        self.setMinimumWidth(px(200))
        self.setAccessibleName(item.name)

    def know(self, facts):
        self.facts = facts
        self.update()

    def resizeEvent(self, _event):
        self.fit()

    def fit(self):
        x = px(136)
        self.words = lines(self.item.summary, type_(15.5), max(px(60), self.width() - x), 2)
        self.setFixedHeight(px(126))

    def paintEvent(self, _event):
        p, i, w, x = brush(self), self.item, self.width(), px(136)
        tile(p, QRectF(0, px(6), px(112), px(112)), i.icon, self.devicePixelRatioF())
        room = w - x - (px(34) if i.verified else 0)
        for size in (30, 26, 22, 18):
            f = type_(size, Weight.Bold)
            if QFontMetrics(f).horizontalAdvance(i.name) <= room:
                break
        m = QFontMetrics(f)
        name = m.elidedText(i.name, Qt.TextElideMode.ElideRight, room)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(x, px(4), room + 4, px(40)), Flag.AlignVCenter, name)
        if i.verified:
            draw_mark(p, x + m.horizontalAdvance(name) + px(11), px(24) - px(11), px(22))
        p.setFont(type_(15.5))
        p.setPen(SOFT)
        for n, line in enumerate(self.words):
            p.drawText(QRectF(x, px(47) + n * px(21), w - x, px(21)), Flag.AlignVCenter, line)
        middle = px(106)
        end = draw_tag(p, x, middle - px(12), i.tag) + px(24)
        f = type_(13.5)
        for words in self.facts:
            wide = QFontMetrics(f).horizontalAdvance(words)
            if end + wide > w:
                break
            draw_dot(p, end - px(12), middle)
            p.setFont(f)
            p.setPen(QUIET)
            p.drawText(QRectF(end, middle - px(12), wide + 4, px(24)), Flag.AlignVCenter, words)
            end += wide + px(24)
        if i.rating and end + px(130) < w:
            draw_dot(p, end - px(12), middle)
            draw_stars(p, end, middle, i.rating, 13.5, many=True)


class Shots(QWidget):
    """Pictures of an app in use, side by side. Until one has arrived, its place is a dark panel."""

    class Turn(Pressed):
        def paintEvent(self, _event):
            p, r = brush(self), QRectF(self.rect()).adjusted(1, 1, -1, -1)
            p.setPen(QPen(MAIN if self.ringed() else clear(TEXT, .28), 1.2))
            p.setBrush(LINE if self.lit() else TILE)
            p.drawEllipse(r)
            k, c = px(5) * self.way, r.center()
            p.setPen(QPen(TEXT, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([c + QPointF(-k * .5, -px(5)), c + QPointF(k * .5, 0), c + QPointF(-k * .5, px(5))])

    def __init__(self, sizes):
        super().__init__()
        self.sizes, self.full, self.fitted = [QSize(*s) for s in sizes], {}, {}
        self.shown = {}
        self.at = Move(self, lambda _v: self.moved(), 0, 320)
        self.turns = []
        for way, name in ((-1, "Previous picture"), (1, "Next picture")):
            t = self.Turn(name, lambda way=way: self.turn(way))
            t.setText("")
            t.way = way
            t.setParent(self)
            t.setFixedSize(px(38), px(38))
            self.turns.append(t)
        self.places, self.long = {}, 0
        rule = self.sizePolicy()
        rule.setHeightForWidth(True)
        self.setSizePolicy(rule)
        if not sizes:
            self.hide()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return min(px(360), max(px(200), round(width * .42)))

    def sizeHint(self):
        return QSize(px(700), self.heightForWidth(px(700)))

    def rects(self):
        x, tall, found = 0., self.heightForWidth(self.width()), {}
        for n, s in enumerate(self.sizes):
            if s is not None:
                wide = min(tall * s.width() / s.height(), self.width())
                found[n] = QRectF(x, 0, wide, wide * s.height() / s.width())
                x += wide + px(16)
        self.long = max(0, x - px(16) - self.width())
        return found

    def resizeEvent(self, event):
        if event.size().width() != event.oldSize().width():
            self.fitted.clear()
            self.places = self.rects()
            self.at.stop()
            self.at.value = min(self.at.value, self.long)
            self.moved()

    def moved(self):
        a, b = self.turns
        y = (self.height() - a.height()) // 2
        a.move(px(12), y)
        b.move(self.width() - px(12) - b.width(), y)
        goal = self.at.endValue() if self.at.state() == Move.State.Running else self.at.value
        a.setVisible(goal > 1)
        b.setVisible(goal < self.long - 1)
        self.update()

    def turn(self, way):
        """Bring the next picture to the edge."""
        now = self.at.endValue() if self.at.state() == Move.State.Running else self.at.value
        edges = sorted(min(r.x(), self.long) for r in self.places.values())
        to = next((x for x in (edges if way > 0 else edges[::-1]) if (x - now) * way > 2), None)
        if to is not None:
            self.at.to(to)
            self.moved()

    def came(self, number, picture):
        """A picture has arrived, or it could not be had and gives up its place."""
        if number >= len(self.sizes):
            return
        if picture is None or picture.isNull():
            self.sizes[number] = None
            self.setVisible(any(s is not None for s in self.sizes))
        else:
            self.full[number], self.sizes[number] = picture, picture.size()
            self.shown[number] = Move(self, lambda _v: self.update(), 0, 260)
            self.shown[number].to(1)
        self.places = self.rects()
        self.fitted.clear()
        self.at.value = min(self.at.value, self.long)
        self.moved()

    def wheelEvent(self, event):
        across = event.pixelDelta().x() or event.angleDelta().x()
        if across and abs(across) > abs(event.angleDelta().y()):
            self.at.stop()
            self.at.value = max(0., min(self.long, self.at.value - across))
            self.moved()
            event.accept()
        else:
            event.ignore()  # the page scrolls

    def paintEvent(self, _event):
        p, ratio = brush(self), self.devicePixelRatioF()
        for n, r in self.places.items():
            r = r.translated(-self.at.value, 0)
            if r.right() < 0 or r.left() > self.width():
                continue
            v = self.shown[n].value if n in self.shown else 0
            if v < 1:
                round_rect(p, r, px(12), RAISED)
            if n in self.full:
                if n not in self.fitted:
                    self.fitted[n] = self.round(self.full[n], r.size(), ratio)
                p.setOpacity(v)
                p.drawPixmap(r.topLeft(), self.fitted[n])
                p.setOpacity(1)
            round_rect(p, r, px(12), None, clear(TEXT, .12))

    @staticmethod
    def round(picture, size, ratio):
        fit = QPixmap((size * ratio).toSize())
        fit.fill(QColor(0, 0, 0, 0))
        p = brush(fit)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(fit.rect()), px(12) * ratio, px(12) * ratio)
        p.setClipPath(shape)
        p.drawImage(fit.rect(), picture.scaled(fit.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
        p.end()
        fit.setDevicePixelRatio(ratio)
        return fit


class Line(QLabel):
    """One line of text that ends in … where there is no room for all of it."""

    def __init__(self, text):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def minimumSizeHint(self):
        return QSize(px(60), super().minimumSizeHint().height())

    def paintEvent(self, _event):
        p = brush(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.setFont(self.font())
        p.drawText(self.rect(), Flag.AlignLeft | Flag.AlignVCenter, self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width()))


class Words(QLabel):
    """A longer text, in lines that are not too long to read."""

    def __init__(self, text):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setFont(type_(15))
        self.setMaximumWidth(px(820))
        colors = QPalette(self.palette())
        colors.setColor(Role.WindowText, SOFT)
        self.setPalette(colors)

    def heightForWidth(self, width):
        return super().heightForWidth(min(width, self.maximumWidth()))


class Panel(QWidget):
    """A quiet frame around a few facts."""

    def paintEvent(self, _event):
        round_rect(brush(self), self.rect(), px(14), RAISED, clear(TEXT, .10))


class Bar(QScrollBar):
    """A slim scroll bar without a track."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(px(12))
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _event):
        p = brush(self)
        p.fillRect(self.rect(), BACK)
        whole = self.maximum() - self.minimum() + self.pageStep()
        if self.maximum() > self.minimum():
            room = self.height() - 4
            tall = max(px(36), room * self.pageStep() / whole)
            y = 2 + (room - tall) * (self.value() - self.minimum()) / (self.maximum() - self.minimum())
            lit = self.underMouse() or self.isSliderDown()
            wide = px(7 if lit else 5)
            round_rect(p, QRectF(self.width() - wide - 2, y, wide, tall), wide / 2, clear(TEXT, .38 if lit else .20))


class Page(QScrollArea):
    """One place in the store. It keeps its scroll position while another page is on top."""
    near_end = Signal()

    def __init__(self, tab=""):
        super().__init__()
        self.tab = tab
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBar(Bar())
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)  # its room is part of the margin
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.inside = QWidget()
        self.inside.setAutoFillBackground(True)
        self.column = QVBoxLayout(self.inside)
        self.column.setSpacing(0)
        self.setWidget(self.inside)
        self.scroll = Move(self, lambda v: self.verticalScrollBar().setValue(round(v)), 0, 160)
        self.verticalScrollBar().valueChanged.connect(self.look_ahead)
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self.look_ahead())

    def add(self, *parts):
        """Add widgets or layouts. A number adds that much room."""
        for part in parts:
            if isinstance(part, (int, float)):
                self.column.addSpacing(px(part))
            elif isinstance(part, QWidget):
                self.column.addWidget(part)
            else:
                self.column.addLayout(part)

    def resizeEvent(self, event):
        side = px(36) if self.width() >= px(900) else px(20)
        side = max(side, (self.width() - px(1640)) // 2)
        self.column.setContentsMargins(side, px(4), side - px(12), px(28))
        super().resizeEvent(event)

    def look_ahead(self, *_):
        bar = self.verticalScrollBar()
        if bar.maximum() - bar.value() < self.height():
            self.near_end.emit()

    def wheelEvent(self, event):
        """A mouse wheel moves softly. A touchpad is exact already."""
        bar, step = self.verticalScrollBar(), event.angleDelta().y()
        if not event.pixelDelta().isNull() or not step:
            self.scroll.stop()
            super().wheelEvent(event)
            return
        running = self.scroll.state() == Move.State.Running
        goal = (self.scroll.endValue() if running else bar.value()) - step * px(120) / 120
        if not running:
            self.scroll.value = float(bar.value())
        self.scroll.to(max(bar.minimum(), min(bar.maximum(), goal)))
        event.accept()


class Fade(QWidget):
    """What was there before, on its way out."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.old = None
        self.light = Move(self, self.step, 0, 170)
        self.hide()

    def over(self, widget, change):
        """Make a change, and let the old picture of the widget fade."""
        old = widget.grab() if widget.isVisible() and moves(self) else None
        change()
        if old:
            self.old = old
            self.setGeometry(widget.geometry())
            self.raise_()
            self.show()
            self.light.stop()
            self.light.value = 1.
            self.light.to(0)

    def step(self, value):
        if value <= 0:
            self.old = None
            self.hide()
        self.update()

    def paintEvent(self, _event):
        if self.old:
            p = QPainter(self)
            p.setOpacity(self.light.value)
            p.drawPixmap(0, 0, self.old)


class Notice(QWidget):
    """A few words at the bottom: something is ready, or it didn't work. It covers nothing for long."""

    def __init__(self, parent):
        super().__init__(parent)
        self.words, self.more, self.does = "", "", None
        self.pill = Pill("", lambda: (self.does or (lambda: None))(), plain=True)
        self.shut = Pill("Close", self.leave, plain=True)
        self.pill.setParent(self)
        self.shut.setParent(self)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.leave)
        self.hide()

    def say(self, words, more="", offer="", does=None, stay=False):
        self.words, self.more, self.does = words, more, does
        self.pill.say(offer)
        self.pill.setVisible(bool(offer))
        self.shut.setVisible(stay)
        self.setAccessibleName(f"{words}. {more}")
        self.show()
        self.raise_()
        self.fit()
        self.timer.stop()
        if not stay:
            self.timer.start(7000)

    def leave(self):
        self.words = ""
        self.timer.stop()
        self.hide()

    def fit(self):
        """Take the size that the words need, in the middle of the lower edge."""
        if not self.words:
            return
        host, pad = self.parent(), px(18)
        side = sum(b.sizeHint().width() + px(18) for b, on in ((self.pill, bool(self.pill.text())), (self.shut, not self.shut.isHidden())) if on)
        most = min(px(620), host.width() - px(40)) - 2 * pad - side
        self.title, self.note = type_(14.5, Weight.DemiBold), type_(13)
        self.rows = lines(self.words, self.title, most, 1), lines(self.more, self.note, most, 3) if self.more else []
        wide = max([QFontMetrics(self.title).horizontalAdvance(self.rows[0][0]), *(QFontMetrics(self.note).horizontalAdvance(t) for t in self.rows[1])])
        w, h = wide + 2 * pad + side + 4, px(46) + len(self.rows[1]) * px(19)
        self.setGeometry((host.width() - w) // 2, host.height() - h - px(22), w, h)
        x = w - px(9)
        for b in (self.shut, self.pill):
            if not b.isHidden():
                s = b.sizeHint()
                x -= s.width() + px(9)
                b.setGeometry(x, (h - s.height()) // 2, s.width(), s.height())
        self.update()

    def paintEvent(self, _event):
        p = brush(self)
        round_rect(p, self.rect(), px(14), TILE, clear(TEXT, .20))
        p.setPen(TEXT)
        p.setFont(self.title)
        y = px(12)
        p.drawText(QRectF(px(18), y, self.width(), px(22)), Flag.AlignVCenter, self.rows[0][0])
        p.setPen(SOFT)
        p.setFont(self.note)
        for n, line in enumerate(self.rows[1]):
            p.drawText(QRectF(px(18), y + px(23) + n * px(19), self.width(), px(19)), Flag.AlignVCenter, line)
