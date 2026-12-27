"""Choices that show what they do: pictures, accent colors, and keys as they stand on a keyboard."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QSizePolicy, QWidget

from surface import SMALL, Flow, Reached, Tones, mix, outline, sheet, sized


class Choice(Reached, QAbstractButton):
    """One of several, with its value. Each kind paints itself."""

    def __init__(self, value, title):
        super().__init__()
        self.value = value
        self.setText(title)
        self.setAccessibleName(title)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            event.ignore()      # Choices goes to the next one. Qt would also choose it
        else:
            super().keyPressEvent(event)


class Picture(Choice):
    """A picture with a name below it, and a line about it."""
    EDGE = 7

    def __init__(self, value, title, draw, note="", shape=9 / 16):
        """draw(size, scale) returns the picture for that size. shape is its height for each pixel of its width."""
        super().__init__(value, title)
        self.draw, self.note, self.shape, self.ready = draw, note, shape, None
        self.setAccessibleDescription(note)
        self.big, self.on, self.small = sized(1, 500), sized(1, 600), sized(.86)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def renew(self):
        """Draw the picture again, because what it shows has changed."""
        self.ready = None
        self.update()

    def picture_size(self, width):
        inside = width - 2 * self.EDGE
        return QSize(inside, round(inside * self.shape))

    def heightForWidth(self, width):
        return (self.EDGE + self.picture_size(width).height() + 8 + QFontMetrics(self.big).height()
                + (QFontMetrics(self.small).height() if self.note else 0) + 10)

    def sizeHint(self):
        return QSize(220, self.heightForWidth(220))

    def paintEvent(self, _event):
        paint, tones, on = QPainter(self), Tones(self), self.isChecked()
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if not self.isEnabled():
            paint.setOpacity(.45)
        box = QRectF(self.rect())
        sheet(paint, box, tones, lift=.035 if self.underMouse() else 0, warm=.13 if on else 0, focus=on or self.reached())
        size, scale = self.picture_size(self.width()), self.devicePixelRatioF()
        if self.ready is None or self.ready.deviceIndependentSize().toSize() != size or self.ready.devicePixelRatio() != scale:
            self.ready = self.draw(size, scale)
        place = QRectF(self.EDGE, self.EDGE, size.width(), size.height())
        shape = QPainterPath()
        shape.addRoundedRect(place, SMALL - 1, SMALL - 1)
        paint.save()
        paint.setClipPath(shape)
        paint.drawPixmap(place.topLeft(), self.ready)
        paint.restore()
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.setPen(QPen(tones.over(.14), 1))
        paint.drawPath(shape)
        line = QRectF(self.EDGE + 7, place.bottom() + 8, size.width() - 14, QFontMetrics(self.big).height())
        if on:
            tick(paint, QPointF(line.right() - 8, line.center().y()), tones)
        paint.setFont(self.on if on else self.big)
        paint.setPen(tones.loud if on else tones.text)
        paint.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(paint.font()).elidedText(self.text(), Qt.TextElideMode.ElideMiddle, round(line.width()) - (24 if on else 0)))
        if self.note:
            paint.setFont(self.small)
            paint.setPen(tones.soft if on else tones.quiet)
            below = QRectF(line.x(), line.bottom(), line.width() - 12, QFontMetrics(self.small).height())
            paint.drawText(below, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           QFontMetrics(self.small).elidedText(self.note, Qt.TextElideMode.ElideRight, round(below.width())))
        if on and self.reached():
            paint.setPen(QPen(tones.loud, 1.5))
            paint.drawPath(outline(box.adjusted(3, 3, -3, -3), 11, 20))


def tick(paint, at, tones):
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(tones.accent)
    paint.drawEllipse(at, 8.5, 8.5)
    paint.setPen(QPen(tones.ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    paint.setBrush(Qt.BrushStyle.NoBrush)
    paint.drawPolyline([at + QPointF(-3.6, .2), at + QPointF(-1, 2.9), at + QPointF(3.8, -2.9)])


class Choices(Flow):
    """Choices side by side, of which one is on. Tab goes to that one, the arrow keys to the others, and Enter chooses."""
    chosen = Signal(object)     # its value, when the user picks one

    def __init__(self, least, most=99, gap=12):
        super().__init__(least, gap, most)
        self.group = QButtonGroup(self)

    def fill(self, choices):
        """Show these instead of the ones before."""
        for old in self.tiles:
            self.group.removeButton(old)
            old.hide()
            old.deleteLater()
        self.tiles = []
        for choice in choices:
            self.group.addButton(choice)
            choice.clicked.connect(lambda _on, c=choice: self.chosen.emit(c.value))
            self.add(choice)
            choice.show()
        self.arrange()

    def show_value(self, value):
        """Mark the one that is set now, or none."""
        now = next((c for c in self.tiles if c.value == value), None)
        if now:
            now.setChecked(True)
        elif self.group.checkedButton():
            self.group.setExclusive(False)
            self.group.checkedButton().setChecked(False)
            self.group.setExclusive(True)
        if not any(c.hasFocus() for c in self.tiles):
            for c in self.tiles:
                c.setFocusPolicy(Qt.FocusPolicy.StrongFocus if c is (now or self.tiles[0]) else Qt.FocusPolicy.ClickFocus)

    def keyPressEvent(self, event):
        shown, here = [c for c in self.tiles if c not in self.hidden], self.focusWidget()
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -self.across, Qt.Key.Key_Down: self.across}.get(event.key())
        if step and here in shown and 0 <= shown.index(here) + step < len(shown):
            shown[shown.index(here) + step].setFocus(Qt.FocusReason.TabFocusReason)
        else:
            super().keyPressEvent(event)

    def renew(self):
        for picture in self.tiles:
            picture.renew()


class Swatch(Choice):
    """A color to choose. Without one, it stands for every other color."""

    def __init__(self, value, title, color=None):
        super().__init__(value, title)
        self.color = color
        self.setToolTip(title)

    def sizeHint(self):
        return QSize(42, 42)

    def paintEvent(self, _event):
        paint, tones = QPainter(self), Tones(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF((self.width() - 42) / 2, 0, 42, 42)
        if self.color:
            fill = QColor(self.color)
        else:
            fill = QConicalGradient(box.center(), 90)
            for i in range(9):
                fill.setColorAt(i / 8, QColor.fromHsvF(i / 8 % 1, .62, .95))
        paint.fillPath(outline(box.adjusted(7, 7, -7, -7), 8, 8), fill)
        if not self.color:
            paint.setPen(QPen(QColor("#101214"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            paint.drawLine(box.center() + QPointF(-5, 0), box.center() + QPointF(5, 0))
            paint.drawLine(box.center() + QPointF(0, -5), box.center() + QPointF(0, 5))
        focus = self.reached()
        if self.isChecked() or self.underMouse() or focus:
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.setPen(QPen(tones.loud if self.isChecked() or focus else tones.over(.35), 2))
            paint.drawPath(outline(box.adjusted(2.5, 2.5, -2.5, -2.5), 11, 11))
        if focus:       # a second line, because the chosen one has the first
            paint.setPen(QPen(tones.loud, 1))
            paint.drawPath(outline(box.adjusted(5.25, 5.25, -5.25, -5.25), 9))


class Keys(QWidget):
    """Keys as they stand on a keyboard. Between two ways to do the same there is an "or"."""
    NAMES = {"Return": "Enter", "Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "PgUp": "Page ↑", "PgDown": "Page ↓"}

    def __init__(self, text):
        super().__init__()
        self.setAccessibleName(text)
        self.parts = []       # (is it a key, what it says)
        for way in text.split(" or "):
            if self.parts:
                self.parts.append((False, "or"))
            keys = way[:-2].split("+") + ["+"] if way.endswith("++") else way.split("+")
            self.parts += [(True, self.NAMES.get(key, key)) for key in keys]
        self.arrange()

    def arrange(self):
        self.setFont(sized(.86, 500))
        measure, left, self.boxes = QFontMetrics(self.font()), 0, []
        high = measure.height() + 8
        for key, says in self.parts:
            wide = max(high, measure.horizontalAdvance(says) + 14) if key else measure.horizontalAdvance(says) + 4
            self.boxes.append(QRectF(left, 0, wide, high))
            left += wide + 4
        self.setFixedSize(round(left) - 4, high + 2)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ApplicationFontChange:
            self.arrange()

    def paintEvent(self, _event):
        paint, tones = QPainter(self), Tones(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        for (key, says), box in zip(self.parts, self.boxes):
            if key:
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(tones.over(.22))
                paint.drawRoundedRect(box.adjusted(0, 2, 0, 2), 6, 6)
                paint.setPen(QPen(tones.over(.25), 1))
                paint.setBrush(tones.over(.10) if tones.dark else mix(tones.window, QColor("white"), .7))
                paint.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 6, 6)
            paint.setPen(tones.text if key else tones.quiet)
            paint.drawText(box, Qt.AlignmentFlag.AlignCenter, says)
