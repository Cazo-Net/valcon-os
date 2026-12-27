"""What the bug bounty pages are made of: emblems of light, cards for programs, rewards, and the rows of reports."""
import hashlib
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFontMetrics, QPainter, QPainterPath, QPalette, QPen, QPixmap, QTextBlockFormat, QTextCharFormat, QTextCursor,
                           QTextOption)
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QSizePolicy, QTextBrowser, QWidget

from .look import SEVERITY, surface, ui

Left, Top, Bottom, Right = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignTop, Qt.AlignmentFlag.AlignBottom, Qt.AlignmentFlag.AlignRight
Middle, Dots = Qt.AlignmentFlag.AlignVCenter, Qt.TextElideMode.ElideRight
SIGNS = {"USD": "$", "EUR": "€", "GBP": "£"}


def money(amount, currency):
    """An amount as people write it. Without a currency it stays a plain number."""
    return f"{SIGNS[currency]}{amount:,}" if currency in SIGNS else f"{amount:,} {currency}".strip()


def between(low, high, currency):
    return money(high, currency) if low == high else f"{money(low, currency)} – {money(high, currency)}"


_emblems = {}


def emblem(name, tones, size, scale=1., letter=True):
    """A sign that belongs to one program. It is made from the program's name, so it is always the same."""
    key = name, size, scale, tones.accent.rgb(), tones.dark, letter
    if key in _emblems:
        return _emblems[key]
    pix = QPixmap(round(size * scale), round(size * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.GlobalColor.transparent)
    paint = QPainter(pix)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    seed, middle = hashlib.sha256(name.lower().encode()).digest(), QPointF(size / 2, size / 2)
    hot = surface.mix(tones.accent, QColor("#FFF4DC") if tones.dark else tones.text, .55 if tones.dark else .35)
    large = size > 100
    paint.setBrush(Qt.BrushStyle.NoBrush)

    def stroke(path, strength, width):
        pen = QPen(surface.faint(hot, strength), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        paint.strokePath(path, pen)
    thin = size / (190 if large else 46)
    at = lambda radius, angle: middle + QPointF(math.cos(angle), math.sin(angle)) * radius  # noqa: E731
    nodes = []
    for ring, part in enumerate((.445, .355, .265)):
        radius, byte = size * part, seed[ring * 5:ring * 5 + 5]
        box, pieces = QRectF(middle.x() - radius, middle.y() - radius, 2 * radius, 2 * radius), 1 + byte[0] % 3
        for n in range(pieces):
            path, start = QPainterPath(), byte[1] * 360 / 256 + n * 360 / pieces
            path.arcMoveTo(box, start)
            path.arcTo(box, start, (150 + byte[2] % 150) / pieces)
            stroke(path, (.95, .7, .5)[ring], thin * (1.5, 1.1, .9)[ring])
        nodes += [(radius, (byte[3] + 97 * k) % 256 * math.tau / 256) for k in range(1 + byte[4] % 2)]
    if large:
        for k in range(120):
            path = QPainterPath(at(size * .47, k * math.tau / 120))
            path.lineTo(at(size * (.488 if k % 10 else .496), k * math.tau / 120))
            stroke(path, .32 if k % 10 else .7, thin * .55)
    for radius, angle in nodes:
        if large:
            path = QPainterPath(at(size * .17, angle))
            path.lineTo(at(radius, angle))
            stroke(path, .4, thin * .8)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(hot)
        dot = size * (.011 if large else .03)
        paint.drawEllipse(at(radius, angle), dot, dot)
        paint.setBrush(Qt.BrushStyle.NoBrush)
    if letter:
        font = surface.sized(1, 600)
        font.setPixelSize(max(9, round(size * (.17 if large else .34))))
        paint.setFont(font)
        paint.setPen(tones.loud)
        paint.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, next((c for c in name if c.isalnum()), "?").upper())
    paint.end()
    if len(_emblems) > 400:
        _emblems.clear()
    _emblems[key] = pix
    return pix


def small_mark(paint, box, name, tones):
    """The emblem on a small raised square, as an app stands in the store."""
    surface.sheet(paint, box, tones, 11, 12, .05)
    side = round(box.width() - 6)
    paint.drawPixmap(QPointF(box.left() + 3, box.top() + 3), emblem(name, tones, side, paint.device().devicePixelRatioF()))


def chip(paint, x, middle, text, tones, font, warm=False, color=None):
    """A few words in a small frame. Returns where it ends."""
    measure = QFontMetrics(font)
    box = QRectF(x, middle - 11, measure.horizontalAdvance(text) + 18, 22)
    path = surface.outline(box.adjusted(.5, .5, -.5, -.5), 7, 7)
    tint = color or tones.accent
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint.fillPath(path, surface.faint(tint, .14) if warm or color else surface.faint(tones.text, .05))
    paint.setBrush(Qt.BrushStyle.NoBrush)
    paint.setPen(QPen(surface.faint(tint, .5) if warm or color else surface.faint(tones.text, .16), 1))
    paint.drawPath(path)
    paint.setFont(font)
    ink = surface.mix(tint, QColor("white") if tones.dark else tones.text, .25 if tones.dark else .5)
    paint.setPen(ink if warm or color else tones.soft)
    paint.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    return box.right() + 6


class HuntCard(QAbstractButton):
    """A program: its emblem, its name, a line about it, and what stands out. buttons are for more than opening it."""

    def __init__(self, name, note, chips=(), action=None, buttons=(), alarm=""):
        """chips are (words, whether they matter most). alarm is a line in the accent color instead of the note."""
        super().__init__()
        self.name, self.note, self.chips, self.alarm = name, note, list(chips), alarm
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setText(name.replace("&", "&&"))
        self.setAccessibleName(f"{name}. {alarm or note}. {', '.join(words for words, _ in self.chips)}")
        self.setToolTip(f"{name}\n{alarm or note}".replace("<", "‹"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.big, self.small, self.tiny = surface.sized(1.06, 600), surface.sized(.88), surface.sized(.8, 500)
        self.wide = 0
        if buttons:
            row = QHBoxLayout(self)
            row.setContentsMargins(0, 0, 14, 12)
            row.setSpacing(8)
            row.addStretch(1)
            for b in buttons:
                row.addWidget(b, 0, Bottom)
            self.wide = sum(b.sizeHint().width() + 8 for b in buttons)
        if action:
            self.clicked.connect(lambda: action())

    def sizeHint(self):
        return QSize(290, 130)      # the same for all, because they stand in rows

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        paint, tones, box = QPainter(self), surface.Tones(self), QRectF(self.rect())
        surface.sheet(paint, box, tones, lift=.04 if self.underMouse() else 0, warm=.10 if self.alarm else 0, focus=self.hasFocus())
        small_mark(paint, QRectF(16, 16, 54, 54), self.name, tones)
        inside = QRectF(84, 18, box.width() - 98, 60)
        paint.setFont(self.big)
        measure = QFontMetrics(self.big)
        paint.setPen(tones.loud)
        paint.drawText(inside, Top, measure.elidedText(self.name, Dots, round(inside.width())))
        paint.setFont(self.small)
        paint.setPen(tones.quiet if not self.alarm else surface.mix(tones.accent, tones.text, .2 if tones.dark else .5))
        paint.drawText(inside.adjusted(0, measure.height() + 1, 0, 0), Top,
                       QFontMetrics(self.small).elidedText(self.alarm or self.note, Dots, round(inside.width())))
        x, y = 16., box.bottom() - 30
        for words, warm in self.chips:
            if x + QFontMetrics(self.tiny).horizontalAdvance(words) + 18 > box.width() - 20 - self.wide:
                break
            x = chip(paint, x, y, words, tones, self.tiny, warm)


class Reward(QWidget):
    """What a program pays for one severity."""

    def __init__(self, severity, low, high, currency):
        super().__init__()
        self.severity, self.amount = severity, between(low, high, currency)
        self.setAccessibleName(f"{severity.capitalize()}: {self.amount}")
        self.setToolTip(self.accessibleName())
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.small = surface.sized(.88, 500)

    def sizeHint(self):
        return QSize(130, 78)

    def paintEvent(self, _event):
        paint, tones, box = QPainter(self), surface.Tones(self), QRectF(self.rect())
        color = QColor(SEVERITY[self.severity][0])
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = surface.outline(box.adjusted(.5, .5, -.5, -.5), 11, 13)
        paint.fillPath(path, surface.faint(color, .09))
        paint.setPen(QPen(surface.faint(color, .38), 1))
        paint.drawPath(path)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(color)
        paint.drawEllipse(QPointF(22, 24), 4.5, 4.5)
        paint.setFont(self.small)
        paint.setPen(tones.soft)
        paint.drawText(QRectF(36, 10, box.width() - 40, 28), Middle, self.severity.capitalize())
        room = round(box.width() - 26)
        for factor in (1.2, 1.05, .92, .82):        # a range is long, so it gets smaller before it is cut
            font = surface.sized(factor, 600)
            if QFontMetrics(font).horizontalAdvance(self.amount) <= room:
                break
        paint.setFont(font)
        paint.setPen(tones.loud)
        paint.drawText(QRectF(15, 40, room, 28), Middle, QFontMetrics(font).elidedText(self.amount, Dots, room))


class ReportRow(surface.Reached, QAbstractButton):
    """A report: how serious it is, its title, where it went, and how it stands."""

    def __init__(self, title, note, severity="", state="", tone="", paid="", action=None):
        """tone is warm for what waits for the hunter, or a severity whose color the state gets."""
        super().__init__()
        self.title, self.note, self.severity, self.state, self.tone, self.paid = title, note, severity, state, tone, paid
        self.setText(title.replace("&", "&&"))
        self.setAccessibleName(". ".join(filter(None, (title, note, severity.capitalize(), state, paid))))
        self.setToolTip(title.replace("<", "‹"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if action:
            self.clicked.connect(lambda: action())

    def sizeHint(self):
        return QSize(300, 62)

    def paintEvent(self, _event):
        paint, tones, box = QPainter(self), surface.Tones(self), QRectF(self.rect())
        if self.underMouse() or self.hasFocus():
            surface.sheet(paint, box.adjusted(4, 1, -4, -1), tones, 10, 12, lift=.03, focus=self.hasFocus())
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        color, middle = QColor(SEVERITY[self.severity][0]) if self.severity else tones.quiet, QPointF(27, box.center().y())
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(color)
        paint.drawEllipse(middle, 4.5, 4.5)
        end, tiny, big = box.right() - 18, surface.sized(.82, 500), surface.sized(1, 600)
        narrow = box.width() < 480
        if self.paid and not narrow:
            paint.setFont(big)
            paint.setPen(tones.loud)
            paint.drawText(QRectF(end - 130, 0, 130, box.height()), Middle | Right, self.paid)
            end -= QFontMetrics(big).horizontalAdvance(self.paid) + 14
        if self.state:
            wide = QFontMetrics(tiny).horizontalAdvance(self.state) + 18
            chip(paint, end - wide, box.center().y(), self.state, tones, tiny, self.tone == "warm", QColor(SEVERITY[self.tone][0]) if self.tone in SEVERITY else None)
            end -= wide + 12
        inside = QRectF(48, 10, end - 48, box.height() - 20)
        note = " · ".join(filter(None, (self.note, self.paid if narrow else "")))
        for font, ink, text, where in ((big, tones.loud, self.title, Top), (surface.sized(.86), tones.quiet, note, Bottom)):
            paint.setFont(font)
            paint.setPen(ink)
            paint.drawText(inside, where, QFontMetrics(font).elidedText(text, Dots, round(inside.width())))


class EmblemHero(surface.Hero):
    """The large card of one program, with its own sign instead of a picture."""

    def __init__(self, name, height=236):
        super().__init__("", height)
        self.name = name

    def draw_picture(self, paint, box, tones):
        size = round(self.height() * 1.16)
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            x = -size * .03
        else:
            x = box.right() - size * 1.03
        room = min(1., max(0., (box.width() - 480) / 260))
        paint.setOpacity(.22 + .78 * room)
        paint.drawPixmap(QPointF(x, box.center().y() - size / 2), emblem(self.name, tones, size, self.devicePixelRatioF(), room > .6))


class Facts(QWidget):
    """Short facts beside each other with a point between them. They go to the next line where there is no room."""

    def __init__(self, *facts):
        super().__init__()
        self.facts = [f for f in facts if f]
        self.setAccessibleName(". ".join(self.facts))
        rule = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        rule.setHeightForWidth(True)
        self.setSizePolicy(rule)

    def places(self, width):
        measure, x, y, found = self.fontMetrics(), 0, 0, []
        for f in self.facts:
            wide = measure.horizontalAdvance(f)
            if x and x + wide > width:
                x, y = 0, y + measure.height() + 4
            found.append((x, y, f))
            x += wide + 26
        return found, y + measure.height()

    def heightForWidth(self, width):
        return self.places(width)[1]

    def sizeHint(self):
        return QSize(200, self.places(max(self.width(), 460))[1])

    def minimumSizeHint(self):
        return QSize(80, self.fontMetrics().height())

    def paintEvent(self, _event):
        paint, tones, measure = QPainter(self), surface.Tones(self), self.fontMetrics()
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, y, f in self.places(self.width())[0]:
            if x:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(tones.quiet)
                paint.drawEllipse(QPointF(x - 13, y + measure.height() / 2 + 1), 2, 2)
            paint.setPen(tones.soft)
            paint.drawText(QRectF(x, y, self.width() - x, measure.height()), Left | Top, measure.elidedText(f, Dots, self.width() - x))


class Preview(QTextBrowser):
    """A report as the program will read it. It loads nothing, and its links do nothing."""
    text = ""

    def __init__(self):
        super().__init__()
        self.setOpenLinks(False)
        self.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.setAccessibleName("The report as the program will read it")

        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDocumentMargin(0)

    def loadResource(self, _kind, _name):
        return None

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self.text:
            self.show_text(self.text)       # the links have the color of the text, which is another one now

    def show_text(self, text):
        self.text = text
        page = self.document()
        page.setMarkdown(text, page.MarkdownFeature.MarkdownNoHTML | page.MarkdownFeature.MarkdownDialectGitHub)
        plain, block = self.palette().color(QPalette.ColorRole.Text), page.begin()
        while block.isValid():
            level, parts, it = block.blockFormat().headingLevel(), [], block.begin()
            while not it.atEnd():
                parts.append((it.fragment().position(), it.fragment().length(), it.fragment().charFormat().isAnchor()))
                it += 1
            for start, length, anchor in parts:
                look = QTextCharFormat()
                if anchor:
                    look.setForeground(plain)
                    look.setFontUnderline(False)
                at = QTextCursor(page)
                at.setPosition(start)
                at.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
                if level:       # Qt's own headings are far too large for this place
                    look.setFont(surface.sized({1: 1.3}.get(level, 1.06), 600))
                    at.setCharFormat(look)
                else:
                    at.mergeCharFormat(look)
            if level > 1:
                space = QTextBlockFormat()
                space.setTopMargin(15)
                QTextCursor(block).mergeBlockFormat(space)
            block = block.next()
        self.fit()

    def fit(self):
        """As high as its text, because the page around it scrolls."""
        self.document().setTextWidth(self.viewport().width())
        self.setFixedHeight(round(self.document().size().height()) + 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Both(ui.Sides):
    """Two rows of controls beside each other, or below each other. Unlike cards with text they never get lower than they are."""

    def minimumSizeHint(self):
        return QSize(super().minimumSizeHint().width(), self.line.minimumSize().height())


class Title(surface.Words):
    """The largest words of a page. They get smaller where there is less room."""

    def __init__(self, text):
        super().__init__("loud")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setText(text)
        self.setFont(surface.sized(1.7, 600))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        factor = 2.3 if self.width() > 440 and len(self.text()) < 60 else 1.7
        font = surface.sized(factor, 600)
        if self.font().pointSizeF() != font.pointSizeF():
            self.setFont(font)


def front(hero, title, *parts, tag="", actions=()):
    """Fill the large card at the top of a page: a tag, the title, what there is to say, and its buttons."""
    speech = ui.box(1, *([surface.Tag(tag)] if tag else []), Title(title), *parts, gap=9)
    if actions:
        speech.addLayout(ui.box(*actions, 1, across=True, margins=(0, 12, 0, 0), gap=10))
    speech.addStretch(1)
    words = QWidget()
    words.setLayout(speech)
    words.setMaximumWidth(600)
    row = QHBoxLayout(hero)
    row.setContentsMargins(34, 22, 34, 22)
    row.addWidget(words, 1000)
    row.addStretch(1)
    return hero
