"""The shared look. Colors and fonts come from the desktop theme, and standard controls keep
the theme's own drawing, so nothing here uses a style sheet. See the desktop's style guide."""
import locale
import os
import signal
import sys
import unicodedata

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette
from PySide6.QtWidgets import (QApplication, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

sys.path.append("/usr/lib/valcon")      # what all of Valcon's windows are made of
import surface  # noqa: E402
import valcon_names as names  # noqa: E402

SEVERITY = {"critical": ("#DC3C3D", "#FFFFFF"), "high": ("#F18A59", "#14100A"), "medium": ("#FBB315", "#14100A"),
            "low": ("#4C8FD6", "#FFFFFF"), "info": ("#8E9BAD", "#14100A")}
SIZES = {"title": (1.7, QFont.Weight.DemiBold), "heading": (1.2, QFont.Weight.DemiBold), "strong": (1, QFont.Weight.DemiBold),
         "note": (.85, QFont.Weight.Normal)}
Role = QPalette.ColorRole


def start(name, title, window, single=False):
    """Run an app whose command and desktop file are both called name. window makes its window.

    A second start of a single app only calls come(page, token) of the window that is already open.
    """
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
    app = QApplication(sys.argv[:1])
    surface.tell_when_the_disk_is_full()
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)      # its text is English, whatever the language of the desktop
    locale.setlocale(locale.LC_TIME, "C")      # and so are the months in it
    if single:
        from .single import Door
        door = Door()
        if door.shown_by_another(name, token):
            return
    app.setApplicationName(name)
    app.setApplicationDisplayName(title)
    app.setDesktopFileName(name)
    app.setWindowIcon(QIcon.fromTheme(name))
    w = window()
    w.show()
    if single:
        door.lead_to(w)
    code = app.exec()
    sys.stdout.flush()
    os._exit(code)  # Python and Qt can crash when they take each other apart at exit


def to_front(window, token=""):
    """Show an open window before all others. token is the desktop's permission for that."""
    if token:
        os.environ["XDG_ACTIVATION_TOKEN"] = token
    window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
    window.show()
    window.raise_()
    window.activateWindow()


def spells(text, i):
    """True for an invisible character that Persian, Urdu or an Indian language needs in the middle of a word."""
    return text[i] in "\u200c\u200d" and all("\u0620" <= c <= "\u0dff" for c in (text[i - 1:i] or " ") + (text[i + 1:i + 2] or " "))


def plain(text, limit=300):
    """Put text from outside on one line, without characters that hide or reorder it."""
    text = str(text)
    text = " ".join("".join(c if c.isspace() or unicodedata.category(c)[0] != "C" or spells(text, i) else " " for i, c in enumerate(text)).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def tint(opacity, role=Role.WindowText):
    """A theme color at a low opacity, for cards, lines and hover."""
    color = QColor(QApplication.palette().color(role))
    color.setAlphaF(opacity)
    return color


def blend(opacity):
    """The text color at this strength over the window's, without transparency."""
    p = QApplication.palette()
    a, b = p.color(Role.WindowText), p.color(Role.Window)
    return QColor(*(round(x * opacity + y * (1 - opacity)) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def warning():
    """The color for a warning in the text, readable on dark and on light themes."""
    return QColor("#F18A59" if QApplication.palette().color(Role.Window).lightness() < 128 else "#A8400A")


def font(kind=""):
    f = QFont(QApplication.font())
    if kind == "fixed":
        f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    elif kind in SIZES:
        scale, weight = SIZES[kind]
        f.setPointSizeF(f.pointSizeF() * scale)
        f.setWeight(weight)
    return f


def program_icon(name):
    """A program's icon from the theme or from a file, or a general one if there is none."""
    general = QIcon.fromTheme("application-x-executable")
    if name.startswith("/"):
        found = QIcon(name)
        return found if found.availableSizes() else general
    return QIcon.fromTheme(name, general)


def label(text="", kind="", muted=False, wrap=True, select=False):
    """Text is always shown as it is, never as HTML."""
    tone = "loud" if kind in ("title", "heading") else "quiet" if kind == "note" else "soft" if muted else "text"
    w = surface.words(text, tone=tone, wrap=wrap)
    if kind:
        w.setFont(font(kind))
    if select:
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
    return w


def button(text, action, icon="", main=False, tip=""):
    b = QPushButton(text)
    if icon:
        b.setIcon(QIcon.fromTheme(icon))
    b.setAutoDefault(False)
    b.setDefault(main)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(text or tip)
    b.clicked.connect(lambda: action())
    return b


def box(*parts, across=False, margins=0, gap=8):
    """A layout of widgets and layouts. A number adds that much stretch."""
    layout = QHBoxLayout() if across else QVBoxLayout()
    layout.setContentsMargins(*(margins if isinstance(margins, tuple) else (margins,) * 4))
    layout.setSpacing(gap)
    for part in parts:
        if isinstance(part, int):
            layout.addStretch(part)
        elif isinstance(part, QWidget):
            layout.addWidget(part)
        else:
            layout.addLayout(part)
    return layout


def facts(*rows):
    """Names and values in two columns. A value is a widget or text, and rows without one are left out."""
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(6)
    grid.setColumnStretch(1, 1)
    for name, value in rows:
        if value:
            n = grid.rowCount()
            grid.addWidget(label(name, muted=True, wrap=False), n, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value if isinstance(value, QWidget) else label(plain(value), select=True), n, 1)
    return grid


def page(*parts, **how):
    w = QWidget()
    w.setLayout(box(*parts, **how))
    return w


class Scroll(surface.Scroll):
    """A page that scrolls when its window is too low for it, instead of pressing its fields and text together.

    A layout asks for less height than wrapped text needs, and snapped windows can get very low.
    """

    def __init__(self, inside):
        # Qt gives the page the height that it would like to have, so a list on it would never get lower
        inside.heightForWidth = inside.layout().totalMinimumHeightForWidth
        super().__init__(inside)

    def minimumSizeHint(self):
        return QSize(self.widget().minimumSizeHint().width(), 120)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if field := self.focusWidget():
            self.ensureWidgetVisible(field)   # nobody should type into a field that is out of sight


class Card(QFrame):
    """A lit card. warm lets the accent color shine from its top, for what needs attention."""

    def __init__(self, *parts, across=False, margins=18, gap=8, warm=0.):
        super().__init__()
        self.warm = warm
        self.setLayout(box(*parts, across=across, margins=margins, gap=gap))

    def paintEvent(self, _event):
        corners = (surface.CARD, surface.CARD_CUT) if self.height() > 90 else (10, 12)
        surface.sheet(QPainter(self), QRectF(self.rect()), surface.Tones(self), *corners, warm=self.warm)


class Sides(QWidget):
    """Two parts beside each other, or below each other where there is no room for that."""

    def __init__(self, first, second, shares=(3, 2), least=760, gap=16):
        super().__init__()
        self.shares, self.least = shares, least
        self.line = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.line.setContentsMargins(0, 0, 0, 0)
        self.line.setSpacing(gap)
        for part in (first, second):
            self.line.addWidget(part)
        self.line.addStretch(0)

    def minimumSizeHint(self):
        return QSize(max(self.line.itemAt(i).minimumSize().width() for i in (0, 1)), 0)

    def resizeEvent(self, event):
        wide = self.width() >= self.least
        self.line.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)
        for i, share in enumerate(self.shares):
            self.line.setStretch(i, share if wide else 0)
        self.line.setStretch(2, 0 if wide else 1)       # room that is left over stands below both, not between them
        super().resizeEvent(event)


def points(*rows):
    """A card with what is good to know: a drawing, a few words and a line that explains them."""
    return surface.Rows(*(surface.Row(title, note, icon=icon) for icon, title, note in rows))


class Opening(Scroll):
    """The first page of an app: a large card that says what the app is for, with a picture of light, and parts below it."""

    def __init__(self, picture, title, note, *parts, actions=(), wide=1000, least=228, most=330):
        """The large card is from least to most pixels high, depending on the window."""
        self.least, self.most, self.wide = least, most, wide
        self.title, self.note = surface.words(title, 1.9, 600, "loud"), surface.words(note, 1.04, tone="soft")
        self.hero = surface.Hero(picture, least)
        self.actions = box(*actions, 1, across=True, margins=(0, 12, 0, 0), gap=10) if actions else None
        self.speech = page(1, self.title, self.note, *([self.actions] if actions else []), 1, gap=8)
        self.hero.setLayout(box(self.speech, 1, across=True, margins=(34, 24, 34, 24)))
        column = page(self.hero, *parts, gap=16)
        column.setMaximumWidth(wide)
        across = QHBoxLayout()
        across.addStretch(1)
        across.addWidget(column, 1000)      # as wide as it may be, before the space beside it gets any
        across.addStretch(1)
        super().__init__(page(1, across, 2, margins=(28, 24, 28, 28)))

    def resizeEvent(self, event):
        self.hero.setMinimumHeight(min(self.most, max(self.least, round(self.height() * .34))))
        width = min(self.wide, self.viewport().width() - 56)
        self.title.setFont(surface.sized(2.35 if width > 760 else 1.75, 600))
        beside = max(min(500, round(width * .54)), self.actions.sizeHint().width() if self.actions else 0)       # its buttons keep their size
        self.speech.setFixedWidth(max(240, min(beside, width - 68) if width > 620 else width - 68))      # beside the picture, where there is room
        super().resizeEvent(event)


class Line(QFrame):
    """A thin line between two parts of a window."""

    def __init__(self, upright=False):
        super().__init__()
        self.setFixedWidth(1) if upright else self.setFixedHeight(1)

    def paintEvent(self, _event):
        QPainter(self).fillRect(self.rect(), tint(.14))


class Rows(QStyledItemDelegate):
    """Draws list items with a title, and a note below it that is stored under NOTE."""
    NOTE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent, large=False):
        """In a large list, each item stands behind one of Valcon's line drawings, and has its name instead of an icon."""
        super().__init__(parent)
        self.large = large

    def sizeHint(self, option, index):
        return QSize(120, option.fontMetrics.height() * 2 + (22 if self.large else 18))

    def paint(self, p, option, index):
        p.save()
        tones, state = surface.Tones(self.parent()), option.state
        area = QRectF(option.rect).adjusted(4, 1, -4, -1)
        keyboard, selected = surface.by_keyboard(state), bool(state & QStyle.StateFlag.State_Selected)
        if selected:
            surface.sheet(p, area, tones, 10, 11, warm=.16, focus=keyboard)
        elif state & QStyle.StateFlag.State_MouseOver or keyboard:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillPath(surface.outline(area, 10, 11), surface.faint(tones.text, .06))
        inside = area.adjusted(12 if self.large else 10, 7, -10, -7).toRect()
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon and self.large:
            surface.badge(p, QRectF(inside.x(), round(area.center().y() - 17), 34, 34), icon, tones)
        elif icon:
            icon.paint(p, inside.x(), inside.y(), 22, inside.height())
        if icon:
            inside.setLeft(inside.left() + (50 if self.large else 34))
        if self.large:
            inside.adjust(0, 3, -26, -3)
            surface.line_icon(p, "chevron-right", QRectF(area.right() - 30, round(area.center().y() - 8), 16, 16), tones.quiet)
        for part, kind, color, where in ((index.data(), "strong", tones.loud, Qt.AlignmentFlag.AlignTop),
                                         (index.data(self.NOTE), "note", tones.soft if selected else tones.quiet, Qt.AlignmentFlag.AlignBottom)):
            p.setFont(font(kind))
            p.setPen(color)
            p.drawText(inside, where, p.fontMetrics().elidedText(part or "", Qt.TextElideMode.ElideRight, inside.width()))
        p.restore()


def row(name, note, icon, data):
    """An item for a large list. icon is one of Valcon's line drawings."""
    item = QListWidgetItem(plain(name, 80))
    item.setData(Qt.ItemDataRole.DecorationRole, icon)
    item.setData(Qt.ItemDataRole.UserRole, data)
    describe(item, note)
    return item


def describe(item, note):
    """Set the line below an item's name. Screen readers say it after the name."""
    item.setData(Rows.NOTE, note)
    item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, note)


def rows(name, large=False):
    """A list drawn with Rows, on the window's own background. name says what it lists, for screen readers."""
    w = QListWidget()
    w.setAccessibleName(name)
    w.setItemDelegate(Rows(w, large))
    w.setMouseTracking(True)
    w.setFrameShape(QFrame.Shape.NoFrame)
    w.viewport().setAutoFillBackground(False)
    w.viewport().setBackgroundRole(Role.Window)     # for the strip behind the scroll bar
    w.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return w


class ThemeWatch:
    """Mix into a window to have restyle() called when the user changes the theme."""

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            self.update()
            self.restyle()
        super().changeEvent(event)

    def restyle(self):
        pass


def tell(parent, title, text=""):
    m = QMessageBox(QMessageBox.Icon.Warning, title, "", parent=parent)
    m.setTextFormat(Qt.TextFormat.PlainText)
    m.setText(title)
    m.setInformativeText(text)
    m.exec()


def ask(parent, title, text, yes, danger=False):
    """Ask a question. The button that does it is named yes; Escape and Cancel mean no."""
    m = QMessageBox(QMessageBox.Icon.Question, title, "", parent=parent)
    m.setTextFormat(Qt.TextFormat.PlainText)
    m.setText(title)
    m.setInformativeText(text)
    go = m.addButton(yes, QMessageBox.ButtonRole.DestructiveRole if danger else QMessageBox.ButtonRole.AcceptRole)
    stay = m.addButton(QMessageBox.StandardButton.Cancel)
    m.setDefaultButton(stay if danger else go)
    m.setEscapeButton(stay)
    m.exec()
    return m.clickedButton() is go


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if w := item.widget():
            w.hide()
            w.deleteLater()
        elif item.layout():
            clear(item.layout())
