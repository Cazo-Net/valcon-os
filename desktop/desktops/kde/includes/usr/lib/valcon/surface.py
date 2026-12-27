"""What Valcon's windows are made of: lit cards, tiles, buttons, switches and pictures of light.

Colors come from the desktop's palette, so every theme and accent color works. Nothing here moves
while nobody touches it, and nothing needs 3D graphics.
"""
import errno
import os
import sys
import threading

from PySide6.QtCore import Property, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QHBoxLayout, QLabel, QMessageBox, QScrollArea, QScrollBar, QSizePolicy, QSlider, QStyle, QStyledItemDelegate, QVBoxLayout,
    QWidget)

LIGHT = "/usr/share/valcon/light/"
LINES = "/usr/share/valcon/lines/"
CARD, CARD_CUT = 14, 0              # how round a card's corners are. Nothing is cut off since Plume, see outline()
SMALL, SMALL_CUT = 9, 0             # the same for buttons and other small parts
Role = QPalette.ColorRole


def tell_when_the_disk_is_full():
    """Say so in a window's words when something could not be saved and the part that wrote it does not.

    Without this, a button that saves a choice does nothing on a full disk, and nobody learns why.
    Every fault still goes to the journal first.
    """
    before, shown = sys.excepthook, []

    def show():
        box = QMessageBox(QMessageBox.Icon.Warning, "The disk is full", "The disk is full, so that was not saved.", parent=QApplication.activeWindow())
        box.setInformativeText("Make room, for example by emptying the trash, then try again.")
        box.exec()
        shown.clear()

    def hook(kind, error, trace):
        before(kind, error, trace)
        full = isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT)
        if full and not shown and QApplication.instance() and threading.current_thread() is threading.main_thread():
            shown.append(True)
            QTimer.singleShot(0, show)
    sys.excepthook = hook


REASONS = {errno.ENOSPC: "The disk is full", errno.EDQUOT: "The disk is full", errno.EACCES: "You may not open or change that place",
           errno.EPERM: "You may not open or change that place", errno.EROFS: "That place can only be read", errno.ENAMETOOLONG: "That name is too long",
           errno.ENOENT: "It is not there any more", errno.EIO: "The disk did not answer. It may be damaged or was pulled out"}


def reason(error):
    """An error in the user's words. The system's own begin with a number, such as "[Errno 36] File name too long"."""
    if isinstance(error, OSError) and error.errno:
        return REASONS.get(error.errno) or error.strerror or str(error)
    return str(error)


def mix(a, b, part):
    """part of color b over color a."""
    return QColor.fromRgbF(*(x + (y - x) * part for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def faint(color, opacity):
    color = QColor(color)
    color.setAlphaF(opacity)
    return color


class Tones:
    """The colors of a window, all made from its palette."""

    def __init__(self, widget):
        # Always those of the active window: with windows side by side, the drawings of the others would look switched off.
        colors = widget.palette()
        self.window, self.text, self.accent, self.ink, paper = (
            colors.color(QPalette.ColorGroup.Active, role) for role in (Role.Window, Role.WindowText, Role.Highlight, Role.HighlightedText, Role.Base))
        self.dark = self.window.lightness() < 128
        self.loud = mix(self.text, QColor("white" if self.dark else "black"), .55)     # for large words
        self.soft = mix(self.window, self.text, .68 if self.dark else .74)
        # This one can just be read well, also on a card under the pointer: a contrast of 4.5 to 1
        self.quiet = mix(self.window, self.text, .61 if self.dark else .69)
        self.top = self.over(.062) if self.dark else paper
        self.bottom = self.over(.026) if self.dark else mix(paper, self.window, .3)
        self.edge = self.over(.115 if self.dark else .14)
        # How much white is in the upper edge of a part in the accent color. A dark one would shine with as much as a pale one.
        self.light = .2 if self.accent.lightnessF() > .4 else .06

    def over(self, part):
        """The text's color at this strength over the window's."""
        return mix(self.window, self.text, part)


def paper(widget):
    """What stands behind text that can be changed: white, or almost, in a light theme."""
    return widget.palette().color(QPalette.ColorGroup.Active, Role.Base)


def outline(box, radius=CARD, _cut=0):
    """A rectangle with round corners. The lower right one was cut off before Plume, and callers may still say how much."""
    left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
    radius = min(radius, box.width() / 2, box.height() / 2)
    turn = 2 * radius      # parts of a circle, so that a switch and its knob are round at their ends
    path = QPainterPath(QPointF(left + radius, top))
    path.arcTo(right - turn, top, turn, turn, 90, -90)
    path.arcTo(right - turn, bottom - turn, turn, turn, 0, -90)
    path.arcTo(left, bottom - turn, turn, turn, 270, -90)
    path.arcTo(left, top, turn, turn, 180, -90)
    path.closeSubpath()
    return path


def sheet(paint, box, tones, radius=CARD, _cut=0, lift=0., warm=0., focus=False):
    """A card with a thin line around it. lift makes it brighter, as under the pointer. warm gives it some of the accent color."""
    box = QRectF(box).adjusted(.5, .5, -.5, -.5)
    path = outline(box, radius)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill = QLinearGradient(box.topLeft(), box.bottomLeft())
    fill.setColorAt(0, mix(mix(tones.top, tones.text, lift), tones.accent, warm * .7))
    fill.setColorAt(1, mix(mix(tones.bottom, tones.text, lift), tones.accent, warm * .6))
    paint.fillPath(path, fill)
    paint.setBrush(Qt.BrushStyle.NoBrush)
    paint.setPen(QPen(tones.accent if focus else mix(tones.edge, tones.accent, warm), 1))
    paint.drawPath(path)


_light = {}


def light(name, tones, height, scale=1.):
    """A picture of light in the accent color. Its file holds only how bright each point is."""
    key = name, tones.accent.rgb(), tones.dark, height, scale
    if key not in _light:
        file = QImageReader(LIGHT + name + ".webp")
        size, high = file.size(), round(height * scale)
        file.setScaledSize(QSize(max(1, round(size.width() * high / max(1, size.height()))), high))     # quicker than making it smaller afterwards
        picture = file.read().convertToFormat(QImage.Format.Format_Grayscale8)
        if picture.isNull():
            return QPixmap()
        shades = QImage(picture.constBits(), picture.width(), picture.height(), picture.bytesPerLine(), QImage.Format.Format_Indexed8)
        hot = QColor("#FFF4DC") if tones.dark else mix(tones.accent, tones.text, .35)
        table = []
        for i in range(256):
            part = i / 255
            table.append(faint(mix(tones.accent, hot, max(0., (part - .60) / .40) ** 1.3), min(1., part * 1.06) if i > 3 else 0).rgba())
        shades.setColorTable(table)
        ready = shades.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        ready.setDevicePixelRatio(scale)
        _light[key] = QPixmap.fromImage(ready)
    return _light[key]


def dimmed(picture, start, end, left):
    """The picture, with only a part of its light left of `start`, and all of it from `end`. Words stand there.

    A shade painted over the card instead would show stripes: a screen has too few dark colors for it.
    """
    ready = QPixmap(picture)
    fade = QLinearGradient(start, 0, end, 0)
    fade.setColorAt(0, QColor(0, 0, 0, round(255 * left)))
    fade.setColorAt(1, QColor(0, 0, 0))
    paint = QPainter(ready)
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    paint.fillRect(QRectF(QPointF(0, 0), picture.deviceIndependentSize()), fade)
    paint.end()
    return ready


_lines = {}


def line_icon(paint, name, box, color):
    """One of Valcon's line drawings, in any color."""
    size, scale = QSize(round(box.width()), round(box.height())), paint.device().devicePixelRatioF()
    key = name, size.width(), color.rgba(), scale
    if key not in _lines:
        file = f"{LINES}{name}.line.svg"
        # Names without a drawing of their own are looked up in the icon theme.
        picture = (QIcon(file) if os.path.exists(file) else QIcon.fromTheme(name)).pixmap(size, scale)
        if picture.isNull():
            return
        tint = QPainter(picture)
        tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        tint.fillRect(picture.rect(), color)
        tint.end()
        _lines[key] = picture
    paint.drawPixmap(box.topLeft(), _lines[key])


def sized(factor, weight=None):
    font = QFont(QApplication.font())
    font.setPointSizeF(font.pointSizeF() * factor)
    if weight:
        font.setWeight(QFont.Weight(weight))
    return font


def more(lines=1):
    """How much higher so many lines are than with letters of the usual size, for parts with a height of their own."""
    usual = QFont(QApplication.font())
    usual.setPointSizeF(11)
    return lines * max(0, QFontMetrics(QApplication.font()).height() - QFontMetrics(usual).height())


def beside(names, room=75, least=236):
    """How wide a list of pages has to be for the longest name in it."""
    measure = QFontMetrics(QApplication.font())
    return max(least, room + max(map(measure.horizontalAdvance, names)))


def words(text="", factor=1., weight=None, tone="text", wrap=True):
    """A label. Names of networks, devices and files come from outside, so nothing is read as HTML."""
    label = Words(tone)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    label.setWordWrap(wrap)
    if factor != 1 or weight:
        label.setFont(sized(factor, weight))
    return label


class Words(QLabel):
    """A label that takes its color from the tones of what it stands on, also after a change of theme."""

    def __init__(self, tone):
        super().__init__()
        self.tone = tone
        self.setForegroundRole(Role.WindowText)     # in a button it would take the button's color of text
        self.recolor()

    def recolor(self):
        tones, colors = Tones(self.parentWidget() or QApplication.instance()), self.palette()
        color = getattr(tones, self.tone)
        if colors.color(QPalette.ColorGroup.Active, Role.WindowText) != color:
            colors.setColor(Role.WindowText, color)
            colors.setColor(QPalette.ColorGroup.Disabled, Role.WindowText, mix(tones.window, color, .5))
            self.setPalette(colors)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (event.Type.ParentChange, event.Type.PaletteChange, event.Type.ApplicationPaletteChange):
            self.recolor()


class Reached:
    """What the keyboard does with a control. The frame of the one that has it shows only to people who use the keyboard."""
    keyboard = False

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() != Qt.FocusReason.ActiveWindowFocusReason:
            self.keyboard = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)

    def keyPressEvent(self, event):
        self.keyboard = True
        self.update()
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and isinstance(self, QAbstractButton):   # Qt only does this in dialogs
            self.click()
        else:
            super().keyPressEvent(event)

    def reached(self):
        return self.keyboard and self.hasFocus()


class Line(Words):
    """A label of one line. Where there is no room for all of it, it ends in an ellipsis."""

    def __init__(self, text="", factor=1., weight=None, tone="text"):
        super().__init__(tone)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)
        if factor != 1 or weight:
            self.setFont(sized(factor, weight))

    def minimumSizeHint(self):
        return QSize(40, super().minimumSizeHint().height())

    def paintEvent(self, _event):
        paint = QPainter(self)
        paint.setPen(self.palette().color(QPalette.ColorGroup.Active if self.isEnabled() else QPalette.ColorGroup.Disabled, Role.WindowText))
        paint.drawText(self.contentsRect(), self.alignment(),
                       self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width()))


class Button(Reached, QAbstractButton):
    """A button. The main one of a window is filled with the accent color, and the card below it glows.

    One with a drawing alone is a square. It needs a name of its own, for screen readers and as its tool tip."""

    def __init__(self, text, action=None, icon="", main=False, name=""):
        super().__init__()
        self.setText(text)
        if name:
            self.setAccessibleName(name)
            self.setToolTip(name)
        self.icon_name, self.main = icon, main
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFont(sized(1, 600 if main else 500))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if action:
            self.clicked.connect(lambda: action())

    def sizeHint(self):
        if not self.text():
            return QSize(38, 38)
        measure = QFontMetrics(self.font())
        return QSize(measure.horizontalAdvance(self.text()) + 38 + (24 if self.icon_name else 0), 38)

    def paintEvent(self, _event):
        paint = QPainter(self)
        tones = Tones(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            paint.setOpacity(.42)
        box = QRectF(self.rect())
        lift = -.10 if self.isDown() else .08 if self.underMouse() else 0
        if self.main:
            path = outline(box, SMALL, SMALL_CUT)
            fill = QLinearGradient(box.topLeft(), box.bottomLeft())
            fill.setColorAt(0, mix(tones.accent, QColor("white"), tones.light + max(lift, 0)))
            fill.setColorAt(1, mix(tones.accent, QColor("black" if lift < 0 else "white"), abs(lift)))
            paint.fillPath(path, fill)
            ink = tones.ink
        else:
            # As the style draws the buttons of all other programs
            path = outline(box.adjusted(.5, .5, -.5, -.5), SMALL)
            paint.fillPath(path, faint(tones.text, .09 + lift * .6) if tones.dark else faint(tones.text, .06 + abs(lift) * .4) if lift else paper(self))
            paint.setPen(QPen(faint(tones.text, .3 if lift > 0 else .2), 1))
            paint.drawPath(path)
            ink = tones.loud
        if self.reached():
            paint.setPen(QPen(tones.ink if self.main else tones.accent, 1.5))     # on the accent color only its ink stands out
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawPath(outline(box.adjusted(1.5, 1.5, -1.5, -1.5), SMALL - 1, SMALL_CUT))
        if self.icon_name:
            line_icon(paint, self.icon_name, QRectF(box.left() + (14 if self.text() else 10), box.center().y() - 9, 18, 18), ink)
            box.setLeft(box.left() + 24)
        paint.setPen(ink)
        paint.setFont(self.font())
        paint.drawText(box, Qt.AlignmentFlag.AlignCenter, self.text())


class IconButton(Reached, QAbstractButton):
    """A small button with only a drawing. Its frame comes with the pointer or the keyboard."""

    def __init__(self, icon, name, action=None, size=34):
        super().__init__()
        self.icon_name = icon
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(size, size)
        if action:
            self.clicked.connect(lambda: action())

    def paintEvent(self, _event):
        paint, tones, box = QPainter(self), Tones(self), QRectF(self.rect())
        if self.underMouse() or self.reached() or self.isDown():
            sheet(paint, box, tones, SMALL, SMALL_CUT, .02 if self.isDown() else .06, focus=self.reached())
        line_icon(paint, self.icon_name, QRectF((box.width() - 18) / 2, (box.height() - 18) / 2, 18, 18), tones.loud if self.underMouse() else tones.soft)


class Tag(QLabel):
    """A few words in a small frame, in the accent color."""

    def __init__(self, text):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFont(sized(.82, 600))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self.text()) + 24, 25 + more())

    def paintEvent(self, _event):
        paint = QPainter(self)
        tones = Tones(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = outline(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        paint.fillPath(path, faint(tones.accent, .15))
        paint.setPen(QPen(faint(tones.accent, .55), 1))
        paint.drawPath(path)
        paint.setPen(tones.accent if tones.dark else mix(tones.accent, tones.text, .45))
        paint.setFont(self.font())
        paint.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class Hero(QWidget):
    """The large card at the top of a window, with a picture of light at its right."""

    def __init__(self, picture, height=264):
        super().__init__()
        self.picture = picture
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def event(self, event):
        """Words that may not take the whole width get the height that they need, so that large text makes the card higher."""
        if event.type() in (event.Type.LayoutRequest, event.Type.Resize):
            for label in self.findChildren(Words):
                if label.wordWrap() and label.maximumWidth() < 5000:
                    label.setMinimumHeight(max(0, label.heightForWidth(min(label.maximumWidth(), max(100, self.width() - 72)))))
        return super().event(event)

    def draw_picture(self, paint, box, tones):
        """The picture, at the end of the card. The card's outline cuts it."""
        picture = light(self.picture, tones, self.height(), self.devicePixelRatioF())
        if picture.isNull():
            return
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            paint.scale(-1, 1)
            paint.translate(-box.width(), 0)
        room = min(1., max(0., (box.width() - 520) / 260))      # in a narrow window the words stand on the picture
        wide = picture.width() / picture.devicePixelRatio()
        left = box.right() - wide
        if room and wide > box.width() * .6:      # it reaches the words, so its light ends where they begin
            picture = dimmed(picture, box.width() * .36 - left, box.width() * .66 - left, .1)
        paint.setOpacity((.34 + .66 * room) * (1 if tones.dark else .8))
        paint.drawPixmap(QPointF(left, 0), picture)
        paint.setOpacity(1)

    def paintEvent(self, _event):
        paint = QPainter(self)
        tones = Tones(self)
        box = QRectF(self.rect())
        sheet(paint, box, tones, CARD + 4)
        paint.save()
        paint.setClipPath(outline(box.adjusted(1, 1, -1, -1), CARD + 3))
        self.draw_picture(paint, box, tones)
        paint.restore()


class Tile(Reached, QAbstractButton):
    """A card that opens something: a drawing, a name and what there is to know about it."""

    def __init__(self, icon, title, action=None):
        super().__init__()
        self.icon_name, self.title, self.state, self.alarm = icon, title, "", False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.setMinimumSize(150, 108 + more(2))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.big, self.small = sized(1.02, 600), sized(.88)
        if action:
            self.clicked.connect(lambda: action())

    def sizeHint(self):
        return QSize(190, 108 + more(2))

    def say(self, state, alarm=False):
        self.state, self.alarm = state, alarm
        self.setAccessibleDescription(state)
        self.setToolTip(state)
        self.update()

    def paintEvent(self, _event):
        paint = QPainter(self)
        tones = Tones(self)
        box = QRectF(self.rect())
        sheet(paint, box, tones, lift=.035 if self.underMouse() else 0, warm=.10 if self.alarm else 0, focus=self.reached())
        badge(paint, QRectF(16, 15, 34, 34), self.icon_name, tones, self.alarm)
        inside = box.adjusted(16, 0, -14, -13)
        paint.setFont(self.small)
        paint.setPen(tones.quiet)
        measure = QFontMetrics(self.big)
        paint.drawText(inside.adjusted(0, 0, 0, -measure.height() - 1), Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, self.title)
        paint.setFont(self.big)
        paint.setPen(tones.loud)
        paint.drawText(inside, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
                       measure.elidedText(self.state, Qt.TextElideMode.ElideRight, round(inside.width())))


def badge(paint, box, icon, tones, on=False, size=19):
    """A drawing on a small square of its own. on fills the square with the accent color.

    A program by others has a QIcon, its own icon, in place of a drawing's name. It fills the square.
    """
    if isinstance(icon, QIcon):
        icon.paint(paint, box.toAlignedRect())
        return
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = outline(box, 9, 9)
    if on:
        fill = QLinearGradient(box.topLeft(), box.bottomLeft())
        fill.setColorAt(0, mix(tones.accent, QColor("white"), tones.light))
        fill.setColorAt(1, tones.accent)
        paint.fillPath(path, fill)
    else:
        paint.fillPath(path, faint(tones.accent, .13 if tones.dark else .16))
    line_icon(paint, icon, QRectF(round(box.center().x() - size / 2), round(box.center().y() - size / 2), size, size),
              tones.ink if on else tones.accent if tones.dark else mix(tones.accent, tones.text, .45))


class Badge(QWidget):
    """The drawing in front of a row."""

    def __init__(self, icon, size=34):
        super().__init__()
        self.icon_name = icon
        self.setFixedSize(size, size)

    def paintEvent(self, _event):
        paint = QPainter(self)
        if not self.isEnabled():
            paint.setOpacity(.5)
        badge(paint, QRectF(self.rect()), self.icon_name, Tones(self), size=round(self.width() * .56))


class Row(QWidget):
    """One setting: its name, a line that explains it, and its control on the right."""
    first = True        # it has no line above it

    def __init__(self, title, note="", control=None, icon=None):
        super().__init__()
        self.control = control
        self.title = words(title)
        self.note = words(note, .88, tone="quiet")
        self.note.setVisible(bool(note))
        self.lines = QVBoxLayout()
        self.lines.setSpacing(2)
        self.lines.addStretch(1)        # in a row that is higher than it needs to be, the words stay together
        self.lines.addWidget(self.title)
        self.lines.addWidget(self.note)
        self.lines.addStretch(1)
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(18, 13, 18, 13)
        self.line.setSpacing(16)
        if icon:
            self.line.addWidget(Badge(icon))
        self.line.addLayout(self.lines, 1)
        if control is not None:
            self.line.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if not control.accessibleName():
                (control.focusProxy() or control).setAccessibleName(title)
            if isinstance(control, QComboBox) and "&" not in title:     # its name on Linux is its value, so it needs a label. A & would be drawn as an underline
                self.title.setBuddy(control)
        self.describe(note)

    def describe(self, note):
        """A screen reader says the explanation after the name. Segments say there which one is chosen."""
        if self.control is not None and not isinstance(self.control, Segments):
            (self.control.focusProxy() or self.control).setAccessibleDescription(note)

    def set_note(self, note):
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.describe(note)

    def paintEvent(self, _event):
        if not self.first:
            QPainter(self).fillRect(18, 0, self.width() - 36, 1, faint(Tones(self).text, .09))


class Rows(QWidget):
    """A lit card with rows below each other."""

    def __init__(self, *rows):
        super().__init__()
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(1, 3, 1, 3)
        self.column.setSpacing(0)
        for i, row in enumerate(rows):
            row.first = not i
            self.column.addWidget(row)

    def paintEvent(self, _event):
        sheet(QPainter(self), QRectF(self.rect()), Tones(self))


class Toggle(Reached, QAbstractButton):
    """A tile that turns something on and off, and shows it by its color."""
    chosen = Signal(bool)

    def __init__(self, icon, title):
        super().__init__()
        self.icon_name, self.title, self.note = icon, title, ""
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.setMinimumSize(170, 64 + more(2))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.big, self.small = sized(1, 600), sized(.86)
        self.clicked.connect(self.chosen)

    def sizeHint(self):
        return QSize(190, 64 + more(2))

    def show_value(self, on):
        self.setChecked(bool(on))

    def set_note(self, note):
        self.note = note
        self.setAccessibleDescription(note)
        self.update()

    def paintEvent(self, _event):
        paint = QPainter(self)
        tones = Tones(self)
        if not self.isEnabled():
            paint.setOpacity(.5)
        on = self.isChecked()
        box = QRectF(self.rect())
        sheet(paint, box, tones, lift=.035 if self.underMouse() else 0, warm=.16 if on else 0, focus=self.reached())
        badge(paint, QRectF(14, box.center().y() - 17, 34, 34), self.icon_name, tones, on)
        inside = box.adjusted(60, 0, -12, 0)
        note = self.note or ("On" if on else "Off")
        measure, small = QFontMetrics(self.big), QFontMetrics(self.small)
        top = round((box.height() - measure.height() - small.height()) / 2)
        paint.setFont(self.big)
        paint.setPen(tones.loud)
        paint.drawText(inside.adjusted(0, top, 0, 0), Qt.AlignmentFlag.AlignTop, measure.elidedText(self.title, Qt.TextElideMode.ElideRight, round(inside.width())))
        paint.setFont(self.small)
        paint.setPen(tones.soft if on else tones.quiet)
        paint.drawText(inside.adjusted(0, top + measure.height(), 0, 0), Qt.AlignmentFlag.AlignTop,
                       small.elidedText(note, Qt.TextElideMode.ElideRight, round(inside.width())))


class Switch(Reached, QAbstractButton):
    chosen = Signal(bool)

    def __init__(self, name=""):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(name)
        self._place = 0.0
        self.slide = QPropertyAnimation(self, b"place", self)
        self.toggled.connect(self.move_knob)
        self.clicked.connect(self.chosen)

    def sizeHint(self):
        return QSize(48, 26)

    def move_knob(self, on):
        self.slide.stop()
        length = self.style().styleHint(QStyle.StyleHint.SH_Widget_Animation_Duration, None, self)
        if not length or not self.isVisible():
            self.place = float(on)
            return
        self.slide.setDuration(120)
        self.slide.setEndValue(float(on))
        self.slide.start()

    def _get(self):
        return self._place

    def _set(self, value):
        self._place = value
        self.update()

    place = Property(float, _get, _set)

    def show_value(self, on):
        self.setChecked(bool(on))

    def value(self):
        return self.isChecked()

    def paintEvent(self, _event):
        paint = QPainter(self)
        if not self.isEnabled():
            paint.setOpacity(0.4)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        tones, on = Tones(self), self._place
        track = QRectF((self.width() - 44) / 2 + .5, (self.height() - 24) / 2 + .5, 43, 23)
        fill = QLinearGradient(track.topLeft(), track.bottomLeft())
        fill.setColorAt(0, mix(tones.over(.10), mix(tones.accent, QColor("white"), tones.light), on))
        fill.setColorAt(1, mix(tones.over(.15), tones.accent, on))
        path = outline(track, 11.5)
        paint.fillPath(path, fill)
        paint.setPen(QPen(tones.loud if self.reached() else mix(tones.over(.24), tones.accent, on), 1))
        paint.drawPath(path)
        if self.reached() and on > .5:      # around the accent color a bright line can't be seen
            paint.setPen(QPen(tones.ink, 1.2))
            paint.drawPath(outline(track.adjusted(1.7, 1.7, -1.7, -1.7), 9.8))
        paint.fillPath(outline(QRectF(track.left() + 3 + 20 * on, track.top() + 3, 17, 17), 8.5), mix(tones.soft, tones.ink, on))


class _Part(QAbstractButton):
    """One of the words of Segments, for screen readers. Segments draws it and answers the mouse and the keyboard."""

    def __init__(self, parent, name, action):
        super().__init__(parent)
        self.setCheckable(True)
        self.setAutoExclusive(True)     # which makes it a radio button for them
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # Segments has it. Tab would stop once more, where nothing shows it
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clicked.connect(lambda: action())

    def paintEvent(self, _event):
        pass


class Segments(Reached, QWidget):
    """A few (value, words) side by side, for a choice that is good to see at once."""
    chosen = Signal(object)
    HIGH = 32

    def __init__(self, options, room=32):
        """room is the space around the words of each."""
        super().__init__()
        self.room, self.parts = room, []
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_options(options)

    def set_options(self, options):
        self.options, self.at = list(options), -1
        measure = QFontMetrics(QApplication.font())
        self.widths = [measure.horizontalAdvance(words) + self.room for _value, words in self.options]
        for part in self.parts:
            part.hide()
            part.deleteLater()
        self.parts = [_Part(self, words, lambda i=i: self.choose(i)) for i, (_value, words) in enumerate(self.options)]
        self.arrange()
        for part in self.parts:
            part.show()

    def arrange(self, most=None):
        """Put the words side by side, and into a further line where they would be wider than most."""
        self.boxes, left, line = [], 1, 0
        for width in self.widths:
            if most and left > 1 and left + width + 1 > most:
                left, line = 1, line + 1
            self.boxes.append(QRect(left, line * self.HIGH, width, self.HIGH))
            left += width
        for part, box in zip(self.parts, self.boxes):
            part.setGeometry(box)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(max((box.x() + box.width() for box in self.boxes), default=1) + 1, max((box.y() + box.height() for box in self.boxes), default=self.HIGH))

    def show_value(self, value):
        self.at = next((i for i, (known, _words) in enumerate(self.options) if known == value), -1)
        if self.at >= 0:
            self.setAccessibleDescription(self.options[self.at][1])
            self.parts[self.at].setChecked(True)
        self.update()

    def value(self):
        return self.options[self.at][0] if self.at >= 0 else None

    def choose(self, i):
        if 0 <= i < len(self.options) and i != self.at:
            self.show_value(self.options[i][0])
            self.chosen.emit(self.options[i][0])

    def mousePressEvent(self, event):
        self.choose(next((i for i, box in enumerate(self.boxes) if box.contains(event.position().toPoint())), -1))

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step:
            self.keyboard = True
            self.choose(self.at + step)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        paint = QPainter(self)
        if not self.isEnabled():
            paint.setOpacity(0.4)
        tones = Tones(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = outline(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 11)
        paint.fillPath(frame, tones.over(.045))
        paint.setPen(QPen(tones.accent if self.reached() else tones.edge, 1))
        paint.drawPath(frame)
        for i, ((_value, words), place) in enumerate(zip(self.options, self.boxes)):
            box = QRectF(place).adjusted(0, 1, 0, -1)
            if i == self.at:
                sheet(paint, box.adjusted(2, 2, -2, -2), tones, 8, 8, warm=.17)
            paint.setPen(tones.loud if i == self.at else tones.soft)
            paint.drawText(box, Qt.AlignmentFlag.AlignCenter, words)


class Slider(QWidget):
    """A slider with its value beside it. Sends at most ten changes a second while it moves."""
    chosen = Signal(int)

    def __init__(self, low=0, high=100, unit=" %", step=5, describe=None):
        super().__init__()
        self.describe = describe or (lambda n: f"{n}{unit}")
        self.bar = QSlider(Qt.Orientation.Horizontal)
        self.bar.setRange(low, high)
        self.bar.setSingleStep(step)
        self.bar.setPageStep(step)
        self.bar.setMinimumWidth(200)
        self.bar.wheelEvent = lambda event: event.ignore()
        self.number = QLabel()
        self.number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.number.setMinimumWidth(max(map(QFontMetrics(QApplication.font()).horizontalAdvance, (self.describe(low), self.describe(high), "100 %"))) + 4)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.bar, 1)
        row.addWidget(self.number)
        self.setFocusProxy(self.bar)
        self.showing = False
        self.later = QTimer(self, singleShot=True, interval=100)
        self.later.timeout.connect(lambda: self.chosen.emit(self.bar.value()))
        self.bar.valueChanged.connect(self.moved)
        self.moved(self.bar.value())   # not always the lowest one: a range can go below zero
        self.later.stop()

    def moved(self, value):
        self.number.setText(self.describe(value))
        if not self.showing and not self.later.isActive():
            self.later.start()

    def show_value(self, value):
        self.showing = True
        self.bar.setValue(int(value))
        self.showing = False

    def value(self):
        return self.bar.value()

    def busy(self):
        return self.bar.isSliderDown() or self.later.isActive()


class Flow(QWidget):
    """Tiles of the same width, as many beside each other as there is room for."""

    def __init__(self, least, gap=12, most=99):
        """least is the smallest width of a tile, most the largest number in a row."""
        super().__init__()
        self.least, self.gap, self.most = least, gap, most
        self.tiles, self.hidden, self.across = [], set(), 1

    def add(self, tile):
        tile.setParent(self)
        self.tiles.append(tile)

    def show_only(self, tile, shown):
        """Leave out what this computer doesn't have."""
        if (tile in self.hidden) == bool(shown):
            self.hidden.symmetric_difference_update({tile})
            tile.setVisible(bool(shown))
            self.arrange()

    def arrange(self):
        there = [tile for tile in self.tiles if tile not in self.hidden]
        if not there or self.width() < 10:
            return
        across = max(1, min(len(there), self.most, (self.width() + self.gap) // (self.least + self.gap)))
        if len(there) % across and len(there) > across:     # no single tile alone in the last row
            across = max(1, -(-len(there) // -(-len(there) // across)))
        self.across = across
        width = (self.width() - self.gap * (across - 1)) / across
        high = there[0].heightForWidth(round(width)) if there[0].hasHeightForWidth() else there[0].sizeHint().height()
        for i, tile in enumerate(there):
            left, right = round(i % across * (width + self.gap)), round(i % across * (width + self.gap) + width)
            tile.setGeometry(left, i // across * (high + self.gap), right - left, high)
        self.setFixedHeight(-(-len(there) // across) * (high + self.gap) - self.gap)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()


class Columns(QWidget):
    """Cards of different heights: in two columns where there is room for them, or else below each other."""

    def __init__(self, least=400, gap=18):
        """least is the smallest width of a column."""
        super().__init__()
        self.least, self.gap, self.cards = least, gap, []

    def add(self, card):
        card.setParent(self)
        self.cards.append(card)
        card.show()

    def arrange(self):
        across = 2 if self.width() >= 2 * self.least + self.gap else 1
        width, ends = (self.width() - self.gap * (across - 1)) // across, [0] * across
        for card in self.cards:
            if not card.isHidden():
                column = ends.index(min(ends))
                high = card.heightForWidth(width) if card.hasHeightForWidth() else card.sizeHint().height()
                card.setGeometry(column * (width + self.gap), ends[column], width, high)
                ends[column] += high + self.gap
        self.setFixedHeight(max(0, max(ends) - self.gap))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def event(self, event):
        if event.type() == event.Type.LayoutRequest:    # a card has become higher or lower
            self.arrange()
        return super().event(event)


class Group(QWidget):
    """A heading, and a card with rows below it."""

    def __init__(self, title, *rows):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        column.addWidget(words(title, 1.14, 600))
        column.addWidget(Rows(*rows))


class Scroll(QScrollArea):
    """Holds a page that can be higher than the window.

    Its bar lies over the free edge of the page and takes no room. Otherwise a page with pictures
    would get lower beside the bar, need no bar any more, get higher again, and so on without end.
    """

    def __init__(self, page):
        super().__init__()
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidget(page)
        self.viewport().setAutoFillBackground(False)
        page.setAutoFillBackground(False)
        self.over = QScrollBar(Qt.Orientation.Vertical, self)
        self.over.hide()
        inner = self.verticalScrollBar()
        inner.rangeChanged.connect(self.place_bar)
        inner.valueChanged.connect(self.over.setValue)
        self.over.valueChanged.connect(inner.setValue)
        QApplication.instance().focusChanged.connect(self.keep_in_sight)

    def keep_in_sight(self, before, now):
        """Scroll to what the keyboard has come to, but not when the user only comes back to the window."""
        page = self.widget()
        if before and now and page and page.isAncestorOf(now) and QApplication.mouseButtons() == Qt.MouseButton.NoButton:
            self.ensureWidgetVisible(now, 0, 30)

    def place_bar(self):
        inner, wide = self.verticalScrollBar(), self.over.sizeHint().width()
        self.over.setRange(inner.minimum(), inner.maximum())
        self.over.setPageStep(inner.pageStep())
        self.over.setSingleStep(inner.singleStep())
        self.over.setValue(inner.value())
        self.over.setVisible(inner.maximum() > 0)
        self.over.setGeometry(self.width() - wide, 0, wide, self.height())
        self.over.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place_bar()


def by_keyboard(state):
    """Whether an item of a list has the keyboard, for people who use it."""
    return bool(state & QStyle.StateFlag.State_HasFocus and state & QStyle.StateFlag.State_KeyboardFocusChange)


class Entry(QStyledItemDelegate):
    """One group in the list: a drawing and its name, with light on the open one."""

    def sizeHint(self, option, index):
        return QSize(0, 44)

    def paint(self, paint, option, index):
        paint.save()
        tones = Tones(self.parent())
        box = QRectF(option.rect).adjusted(10, 2, -10, -2)
        picked = bool(option.state & QStyle.StateFlag.State_Selected)
        if picked:
            sheet(paint, box, tones, 10, 11, warm=.16, focus=by_keyboard(option.state))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            paint.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint.fillPath(outline(box, 10, 11), faint(tones.text, .06))
        name = index.data(Qt.ItemDataRole.UserRole)
        narrow = box.width() < 80
        left = box.center().x() - 10 if narrow else box.left() + 13
        line_icon(paint, name, QRectF(round(left), round(box.center().y() - 10), 20, 20), tones.accent if picked else tones.soft)
        if not narrow:
            paint.setPen(tones.loud if picked else tones.soft)
            paint.drawText(box.adjusted(45, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, index.data())
        paint.restore()
