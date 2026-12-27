"""Windows that say one thing at a time: a large card with a picture of light, and a strip of facts below it.

A Scene paints the card behind a column of words. The picture is also the progress bar: it lights up from left to
right. Everything is plain QPainter, so it needs no graphics card. Nothing is painted while nothing changes, and if
the user has turned animations off, everything is in place at once.
"""
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics, QLinearGradient, QPainter, QPalette, QPen, QColor
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QSizePolicy, QStyle, QVBoxLayout, QWidget)

from valcon_apps import ui
from valcon_apps.awake import Awake
from valcon_apps.job import Job
from valcon_apps.ui import surface

AS_ROOT = "/usr/bin/pkexec"
WIDTH, HEIGHT = 1120, 720  # the window that the sizes below are for; they grow with it
STRIP, EDGE, GAP, INSET = 122, 28, 14, 40  # the height of the strip, the space around everything, between the cards, and inside the large one
Align, Policy, Weight, Role = Qt.AlignmentFlag, QSizePolicy.Policy, QFont.Weight, QPalette.ColorRole
SMALLEST = {"giant": .6, "title": .7, "value": .75}  # these stay on one line, and get smaller where it is short
KINDS = {  # size, weight, and the color: how strong it is, or quiet
    "giant": (46, Weight.DemiBold, 1),
    "title": (32, Weight.DemiBold, 1),
    "value": (18, Weight.DemiBold, 1),
    "lead": (16, Weight.Normal, .72),
    "strong": (14, Weight.DemiBold, 1),
    "plain": (14, Weight.Normal, 1),
    "note": (13, Weight.Normal, 0),
}


def tone(name):
    """The colors of the user's theme. A number is that much text over the window's color."""
    p = QApplication.palette()
    text, window = p.color(Role.WindowText), p.color(Role.Window)
    if name in ("accent", "ink", "quiet"):
        return {"accent": p.color(Role.Highlight), "ink": p.color(Role.HighlightedText), "quiet": p.color(Role.PlaceholderText)}[name]
    return surface.mix(window, text, name)


def typeface(kind, unit):
    size, weight, _ = KINDS[kind]
    font = QFont(QApplication.font())
    font.setPixelSize(max(1, round(size * unit)))
    font.setWeight(weight)
    return font


class Scene(QWidget):
    """A large card with its picture at the right, a column at the left, and a strip at the foot."""
    picture = "glide"  # one of /usr/share/valcon/light

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(880, 580)
        self.unit, self.card, self.light = 1., QRectF(), Moving(self, 1.)
        self.top, self.column, self.strip, self.sheet = QWidget(self), QWidget(self), None, None
        self.head, self.words = QHBoxLayout(self.top), QVBoxLayout(self.column)
        for layout in (self.head, self.words):
            layout.setContentsMargins(0, 0, 0, 0)

    def fill(self, *parts, strip=None):
        """Replace what stands in the column, from the top down, and the strip. A number is that much space.
        The first Main button or Field gets the keyboard."""
        self.close_sheet()
        by_keys = getattr(self.focusWidget(), "ringed", False)
        self.setFocus()  # or Qt gives the keyboard to the next part when the one that has it goes
        clear(self.words)
        parts = [Gap(part) if isinstance(part, (int, float)) else part for part in parts]
        for part in parts:
            self.words.addWidget(part, alignment=Align.AlignLeft if isinstance(part, QAbstractButton) else Align(0))
            part.show()  # or it has no place until the next turn of the event loop
        self.words.addStretch(1)
        self.words.insertStretch(0, 1)
        self.set_strip(strip)
        first = next((part for part in parts if isinstance(part, (Main, Field)) and part.isEnabled()), self)
        first.setFocus(Qt.FocusReason.TabFocusReason if by_keys else Qt.FocusReason.OtherFocusReason)

    def set_strip(self, strip):
        if self.strip and self.strip is not strip:
            self.strip.hide()
            self.strip.deleteLater()
        self.strip = strip
        if strip:
            strip.setParent(self)
            strip.setVisible(not self.sheet)
        self.place()

    def open_sheet(self, title, body):
        """Show more to read over the left of the scene. body is a widget, or a list of texts for Page."""
        self.close_sheet()
        back = self.focusWidget()
        self.sheet = Sheet(self, title, body if isinstance(body, QWidget) else Page(body), back)
        self.place()
        self.column.hide()
        if self.strip:
            self.strip.hide()
        self.sheet.show()
        self.sheet.body.setFocus()

    def close_sheet(self):
        if self.sheet:
            sheet, self.sheet = self.sheet, None
            sheet.hide()
            sheet.deleteLater()
            self.column.show()
            if self.strip:
                self.strip.show()
            self.place()
            if sheet.back:
                sheet.back.setFocus()

    def come(self, _page="", token=""):
        """Come to the front, because the app was started again. See single.py."""
        ui.to_front(self, token)

    def show_progress(self, share, fast=False):
        """Light this share of the picture, from 0 to 1."""
        self.light.to(share, 0 if fast else 900)

    # Places and sizes.

    def showEvent(self, event):
        super().showEvent(event)
        self.place()

    def resizeEvent(self, _event):
        self.unit = max(.8, min(self.width() / WIDTH, self.height() / HEIGHT))
        self.place()

    def place(self):
        u, w, h = self.unit, self.width(), self.height()
        for part in self.findChildren(QWidget):
            if hasattr(part, "fit"):
                part.fit(u)
        edge = round(EDGE * u)
        self.top.setGeometry(edge, round(24 * u), w - 2 * edge, round(34 * u))
        self.head.setSpacing(round(28 * u))
        first = round((70 if self.head.count() else EDGE) * u)
        foot = h - round((STRIP + EDGE + GAP) * u) if self.strip and not self.sheet else h - edge
        self.card = QRectF(edge, first, w - 2 * edge, foot - first)
        self.column.setGeometry(edge + round(INSET * u), first + round(20 * u), round(w * .41), foot - first - round(40 * u))
        if self.strip:
            self.strip.setGeometry(edge, h - round((STRIP + EDGE) * u), w - 2 * edge, round(STRIP * u))
        if self.sheet:
            self.sheet.setGeometry(edge, first, min(w - 2 * edge, max(round(660 * u), round(w * .58))), h - first - edge)
        self.update()

    def paintEvent(self, event):
        p, tones, u, light = QPainter(self), surface.Tones(self), self.unit, self.light.value
        p.fillRect(event.rect(), tones.window)
        radius, corner = surface.CARD + 4, surface.CARD_CUT + 10
        surface.sheet(p, self.card, tones, radius, corner)
        picture = surface.light(self.picture, tones, round(self.card.height()), self.devicePixelRatioF())
        if picture.isNull():
            return
        p.setClipPath(surface.outline(self.card.adjusted(1, 1, -1, -1), radius - 1, corner))
        width = picture.width() / picture.devicePixelRatio()
        # The thing in the picture stands in its right half. A high card shows less of the dark that is beside it.
        at = QPointF(self.card.right() - width + max(0, (width - self.card.width()) * .18), self.card.top())
        # The light ends where the words begin, or they are hard to read.
        words = self.column.geometry().right()
        picture = surface.dimmed(picture, words * .75 - at.x(), words + 70 * u - at.x(), .12)
        full = 1 if tones.dark else .8
        p.setOpacity(full * (.2 if light < 1 else 1))
        p.drawPixmap(at, picture)
        if 0 < light < 1:
            start = max(at.x() + width * .42, self.column.geometry().right())  # nobody would see it under the words
            end = start + (self.card.right() - start) * light
            p.save()
            p.setOpacity(full)
            p.setClipRect(QRectF(self.card.left(), self.card.top(), end - self.card.left(), self.card.height()), Qt.ClipOperation.IntersectClip)
            p.drawPixmap(at, picture)
            p.restore()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self.isVisible():  # another theme
            self.place()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.sheet:
            self.close_sheet()
        else:
            super().keyPressEvent(event)


class Moving(QVariantAnimation):
    """A number that goes softly to a new value and repaints its scene on the way."""

    def __init__(self, scene, value):
        super().__init__(scene)
        self.value, self.goal, self.last = value, value, 0
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.valueChanged.connect(self.step)

    def to(self, goal, ms):
        goal = float(goal)
        if goal == self.goal:
            return
        self.goal = goal
        self.stop()
        if not ms or not self.parent().isVisible() or not animated(self.parent()):
            return self.step(goal)
        self.setDuration(ms)
        self.setStartValue(self.value)
        self.setEndValue(goal)
        self.start()

    def step(self, value):
        # 30 times a second is enough, and leaves more of the processor to the work that is shown.
        if value is not None and (value == self.goal or time.monotonic() - self.last > .03):
            self.value, self.last = value, time.monotonic()
            self.parent().update()


def animated(widget):
    return bool(widget.style().styleHint(QStyle.StyleHint.SH_Widget_Animation_Duration, None, widget))


def clear(layout):
    while layout.count():
        if part := layout.takeAt(0).widget():
            part.hide()
            part.deleteLater()


class Stage(Scene):
    """A scene that can also run a job, with the picture as its progress bar."""

    def __init__(self):
        super().__init__()
        self.job, self.log = None, []
        self.awake = Awake(QApplication.applicationDisplayName())

    def work(self, command, steps, done, secret="", note="You can keep working. Leave this window open.", strip=None):
        """Run command. steps are its titles, each with a short name and about how long it takes compared to the others.
        A strip stays as it is; without one, it shows the steps. done gets the exit code and all that the command said."""
        self.steps, self.done, self.at, self.log, self.now = steps, done, 0, [], 0
        first = "Waiting for your password" if command[0] == AS_ROOT else steps[0][0]
        self.percent, self.title, self.note = Words("0%", "giant"), Words(first, "lead"), Words(note, "note")
        self.states = [] if strip or len(steps) < 2 else [Words("Next", "note") for _ in steps]
        if self.states:
            strip = Strip(*((f"Step {n}", Words(name, "value"), state) for n, ((_, name, _), state) in enumerate(zip(steps, self.states), 1)))
        self.fill(self.percent, 10, self.title, 4, self.note, 20, Link("Show what happens", self.show_log), strip=strip)
        self.show_progress(0, fast=True)
        self.job = Job(self, command, secret)
        self.job.said.connect(self.log.append)
        self.job.stepped.connect(self.step)
        self.job.told.connect(self.tell)
        self.job.ended.connect(self.end)
        self.job.begin()

    def step(self, title):
        self.awake.hold(title)
        self.log.append("== " + title)
        self.title.say(title)
        number = next((n for n, step in enumerate(self.steps) if step[0] == title), None)
        if number is None:  # it undoes what it did, because something went wrong
            return
        for state in self.states[:number]:
            state.say("Done")
        self.now = number
        self.tell(0, "Starting")

    def tell(self, share, text):
        weights = [weight for _, _, weight in self.steps]
        self.at = max(self.at, (sum(weights[:self.now]) + weights[self.now] * share) / sum(weights))
        self.percent.say(f"{min(99, int(self.at * 100))}%")
        self.show_progress(min(.995, self.at))
        (self.states[self.now] if self.states else self.note).say(text, accent=bool(self.states))

    def end(self, code):
        job, self.job = self.job, None
        job.deleteLater()
        self.awake.let_go()
        self.show_progress(1)
        self.done(code, "\n".join(self.log))

    def failed(self, text, back):
        """Say why the job did not work. The picture stays dark until the user goes back."""
        self.fill(Words("That didn't work", "title"), 14, Words(text.strip().splitlines()[-1], "lead"), 26,
                  Main("Back", lambda: (self.show_progress(1), back())), 12, Link("Show what happened", self.show_log))
        self.show_progress(0)

    def show_log(self):
        body = QPlainTextEdit("\n".join(self.log), readOnly=True)
        body.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        body.setFrameShape(QFrame.Shape.NoFrame)
        body.viewport().setAutoFillBackground(False)
        body.setAccessibleName("What happens")
        if self.job:
            self.job.said.connect(body.appendPlainText)
        self.open_sheet("What happens", body)
        body.verticalScrollBar().setValue(body.verticalScrollBar().maximum())

    def closeEvent(self, event):
        """Stopping halfway leaves software half installed, so the window stays until the job ends."""
        if self.job:
            self.close_sheet()
            self.note.say("This can't stop halfway. You can minimize the window.", accent=True)
            event.ignore()


class Gap(QWidget):
    def __init__(self, size):
        super().__init__()
        self.size_ = size

    def fit(self, unit):
        self.setFixedHeight(round(self.size_ * unit))


class Words(QLabel):
    """Text in one of KINDS. It is always shown as it is, never as HTML."""

    def __init__(self, text, kind="plain", accent=False):
        super().__init__()
        self.kind, self.accent, self.unit, self.natural = kind, accent, 1., 0
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(kind not in SMALLEST)
        self.say(text, accent)

    def say(self, text, accent=False):
        self.full, self.accent = text, accent
        self.shorten()
        self.recolor()

    def recolor(self):
        palette, color = self.palette(), tone("accent" if self.accent else KINDS[self.kind][2] or "quiet")
        if palette.color(Role.WindowText) != color:
            palette.setColor(Role.WindowText, color)
            self.setPalette(palette)

    def shorten(self):
        """Write a word that is wider than its place smaller. If that is not enough, end it with dots."""
        if self.wordWrap():
            return self.setText(self.full)
        face, room = typeface(self.kind, self.unit), max(1, self.contentsRect().width())
        self.natural = QFontMetrics(face).horizontalAdvance(self.full) + 2
        face.setPixelSize(max(1, int(face.pixelSize() * min(1, max(SMALLEST.get(self.kind, 1), room / self.natural)))))
        self.setFont(face)
        self.setMinimumWidth(1)
        self.setText(self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, room))
        self.setAccessibleName(self.full)
        self.setToolTip(self.full.replace("<", "‹") if self.text() != self.full else "")  # it would show HTML

    def sizeHint(self):
        size = super().sizeHint()
        return size if self.wordWrap() else QSize(self.natural, size.height())

    def fit(self, unit):
        self.unit = unit
        face = typeface(self.kind, unit)
        self.setFont(face)
        self.updateGeometry()
        if self.kind == "giant":  # without the empty space that fonts keep above and below
            self.setFixedHeight(round(1.16 * face.pixelSize()))
        self.shorten()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.shorten()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:  # another theme
            self.recolor()


class Press(QAbstractButton):
    """A button painted to stand on a scene. It is a real one, so that the keyboard and screen readers work."""

    def __init__(self, text, action=None, name=""):
        """name is for screen readers, where the text alone does not say enough."""
        super().__init__()
        self.setText(text)
        self.setAccessibleName(name)
        self.unit, self.ringed = 1., False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(Policy.Fixed, Policy.Fixed)
        if action:
            self.clicked.connect(lambda: action())

    def fit(self, unit):
        self.unit = unit
        self.setFont(self.face())
        self.setFixedSize(self.sizeHint())

    def face(self):
        return typeface("plain", self.unit)

    def width_of_text(self):
        return self.fontMetrics().horizontalAdvance(self.text())

    def lit(self):
        return self.isEnabled() and (self.underMouse() or self.ringed)

    def focusInEvent(self, event):
        """Show where the keyboard is, but only to those who use it."""
        self.ringed = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.ringed = False
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font())
        self.paint(p, self.unit, QRectF(self.rect()))


class Main(Press):
    """The one thing to do here: the accent color."""

    def face(self):
        font = typeface("lead", self.unit)
        font.setWeight(Weight.DemiBold)
        return font

    def sizeHint(self):
        return QSize(round(self.width_of_text() + 44 * self.unit), round(44 * self.unit))

    def paint(self, p, u, box):
        tones = surface.Tones(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        path = surface.outline(box, surface.SMALL * u, surface.SMALL_CUT * u)
        fill = QLinearGradient(box.topLeft(), box.bottomLeft())
        fill.setColorAt(0, surface.mix(tones.accent, QColor("white"), tones.light + (.08 if self.lit() else 0)))
        fill.setColorAt(1, surface.mix(tones.accent, QColor("white"), .08 if self.lit() else 0))
        p.fillPath(path, fill)
        if self.ringed:
            p.setPen(QPen(tones.ink, 1.5))
            p.drawPath(surface.outline(box.adjusted(1.5, 1.5, -1.5, -1.5), surface.SMALL * u - 1, surface.SMALL_CUT * u))
        p.setPen(tones.ink)
        p.drawText(box, Align.AlignCenter, self.text())


class Link(Press):
    """Something else that can be done, in quiet words."""

    def sizeHint(self):
        return QSize(round(self.width_of_text() + 2 * self.unit), round(30 * self.unit))

    def paint(self, p, u, box):
        p.setPen(tone(1) if self.lit() else tone("quiet"))
        p.drawText(box, Align.AlignVCenter | Align.AlignLeft, self.text())
        if self.ringed:
            p.fillRect(QRectF(0, box.bottom() - 4 * u, box.width(), max(1, u)), tone("accent"))


class Pick(Press):
    """One of several values in a row. The chosen one has the accent color."""

    def __init__(self, text, name, chosen=False, action=None):
        super().__init__(text, name=name)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setChecked(chosen)
        if action:
            self.toggled.connect(lambda on: on and action())

    def sizeHint(self):
        return QSize(round(max(38 * self.unit, self.width_of_text() + 18 * self.unit)), round(30 * self.unit))

    def paint(self, p, u, box):
        chosen = self.isChecked()
        path = surface.outline(box.adjusted(.5, .5, -.5, -.5), 7 * u, 7 * u)
        p.fillPath(path, tone("accent") if chosen else tone(.06))
        p.setPen(tone("accent") if chosen else tone(.6 if self.lit() else .18))
        p.drawPath(path)
        p.setPen(tone("ink") if chosen else tone(.82))
        p.drawText(box, Align.AlignCenter, self.text())
        if chosen and self.ringed:
            p.fillRect(QRectF(6 * u, box.bottom() - 5 * u, box.width() - 18 * u, max(1, u)), tone("ink"))


class Switch(Press):
    """On or off, with its words beside it."""

    def __init__(self, text, on=False, action=None):
        super().__init__(text)
        self.setCheckable(True)
        self.setChecked(on)
        if action:
            self.toggled.connect(action)

    def sizeHint(self):
        return QSize(round(self.width_of_text() + 50 * self.unit), round(30 * self.unit))

    def paint(self, p, u, box):
        track, on = QRectF(0, box.center().y() - 9 * u, 36 * u, 18 * u), self.isChecked()
        p.fillPath(surface.outline(track, 6 * u, 6 * u), tone("accent") if on else tone(.2))
        knob = QRectF(track.left() + (21 if on else 3) * u, track.top() + 3 * u, 12 * u, 12 * u)
        p.fillPath(surface.outline(knob, 4 * u, 4 * u), tone("ink") if on else tone(.6))
        p.setPen(tone(1))
        p.drawText(box.adjusted(48 * u, 0, 0, 0), Align.AlignVCenter | Align.AlignLeft, self.text())
        if self.ringed:
            p.fillRect(QRectF(48 * u, box.bottom() - 4 * u, box.width() - 50 * u, max(1, u)), tone("accent"))


class Field(QLineEdit):
    """A line to type in."""

    def __init__(self, name, secret=False, size=(380, 46)):
        super().__init__()
        self.size_, self.kind = size, "lead" if size[1] > 40 else "plain"
        self.setAccessibleName(name)
        self.setPlaceholderText(name)
        self.setFrame(False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)

    def fit(self, unit):
        palette = QPalette(QApplication.palette())
        palette.setColor(Role.Base, QColor(0, 0, 0, 0))
        palette.setColor(Role.Text, tone(1))
        self.setPalette(palette)
        self.setFont(typeface(self.kind, unit))
        side = round(self.size_[1] * .3 * unit)
        self.setTextMargins(side, 0, side, 0)
        self.setFixedSize(round(self.size_[0] * unit), round(self.size_[1] * unit))

    def paintEvent(self, event):
        p = QPainter(self)
        box = QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = surface.outline(box.adjusted(.5, .5, -.5, -.5), surface.SMALL, 0)
        p.fillPath(path, tone(.055))
        p.setPen(tone("accent") if self.hasFocus() else tone(.42 if self.underMouse() else .2))
        p.drawPath(path)
        p.end()
        super().paintEvent(event)


class Strip(QWidget):
    """Facts or controls beside each other. Each cell is a name and what stands below it. A tuple stands in one row."""

    def __init__(self, *cells):
        super().__init__()
        self.unit, self.cells = 1., []
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for name, *parts in cells:
            cell = QWidget()
            box = QVBoxLayout(cell)
            for part in (Words(name, "note"), *parts):
                if isinstance(part, tuple):
                    part = Side(*part)
                box.addWidget(part, alignment=Align.AlignLeft if isinstance(part, QAbstractButton) else Align(0))
            box.addStretch(1)
            row.addWidget(cell, 1)
            self.cells.append(cell)

    def fit(self, unit):
        self.unit = unit
        self.layout().setSpacing(round(GAP * unit))
        for cell in self.cells:
            cell.layout().setContentsMargins(round(20 * unit), round(16 * unit), round(12 * unit), round(10 * unit))
            cell.layout().setSpacing(round(6 * unit))

    def paintEvent(self, _event):
        p, tones = QPainter(self), surface.Tones(self)
        for cell in self.cells:
            surface.sheet(p, QRectF(cell.geometry()), tones)


class Side(QWidget):
    """Parts beside each other."""

    def __init__(self, *parts, gap=6):
        super().__init__()
        self.gap = gap
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for part in parts:
            if isinstance(part, Words):
                part.setWordWrap(False)
            row.addWidget(part)
        row.addStretch(1)

    def fit(self, unit):
        self.layout().setSpacing(round(self.gap * unit))


class Sheet(QWidget):
    """A panel with more to read. Escape or Back closes it."""

    def __init__(self, scene, title, body, back):
        super().__init__(scene)
        self.unit, self.body, self.back = 1., body, back
        box = QVBoxLayout(self)
        box.addWidget(Words(title, "title"))
        box.addWidget(body, 1)
        box.addWidget(Link("Back", scene.close_sheet), alignment=Align.AlignLeft)

    def fit(self, unit):
        self.unit = unit
        self.layout().setContentsMargins(*(round(n * unit) for n in (INSET, 32, INSET, 22)))
        self.layout().setSpacing(round(18 * unit))

    def paintEvent(self, _event):
        surface.sheet(QPainter(self), QRectF(self.rect()), surface.Tones(self), surface.CARD + 4, surface.CARD_CUT + 10)


class Page(surface.Scroll):
    """Texts below each other: a string is a heading, a pair is a title with what it means, and a widget stays one."""

    def __init__(self, texts):
        inside = QWidget()
        box = QVBoxLayout(inside)
        for number, text in enumerate(texts):
            if isinstance(text, str):
                box.addWidget(Gap(18 if number else 0))
                box.addWidget(Words(text, "value", accent=True))
                box.addWidget(Gap(4))
            elif isinstance(text, QWidget):
                box.addWidget(text, alignment=Align.AlignLeft)
            else:
                for part, kind in zip(text, ("strong", "plain")):
                    if part:
                        box.addWidget(Words(part, kind))
                box.addWidget(Gap(10))
        box.addStretch(1)
        super().__init__(inside)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the arrow keys move the text

    def fit(self, unit):
        self.widget().layout().setContentsMargins(0, 0, round(24 * unit), 0)
        self.widget().layout().setSpacing(round(2 * unit))
