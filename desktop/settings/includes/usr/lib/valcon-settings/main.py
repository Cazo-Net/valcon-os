"""Settings: one window for everything on the computer that can be set."""
import functools
import locale
import os
import sys

sys.path[:0] = os.path.dirname(os.path.abspath(__file__)), "/usr/lib/valcon"  # -I leaves the first one out

from PySide6.QtCore import QEvent, QSettings, Qt, QTimer
from PySide6.QtDBus import QDBusConnection, QDBusInterface
from PySide6.QtCore import Slot, QObject, ClassInfo
from PySide6.QtGui import QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QSizePolicy, QStackedWidget,
    QVBoxLayout, QWidget)

import system
import valcon_names
from pages import GROUPS
from pages.results import Results
from surface import beside, Entry, Scroll, tell_when_the_disk_is_full
from widgets import Switch, Tabs, scaled, text

SERVICE = "com.cazonet.valcon.settings"
SERVICE_PATH = "/Settings"


ICONS = {"Home": "home", "Desktop and screen": "device-desktop", "Network": "wifi", "Sound": "volume", "Power": "bolt", "Security": "shield-check",
         "Devices": "keyboard", "System": "cpu"}
WIDE = 1000      # the widest a page gets; longer rows are hard to read across


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(valcon_names.name("settings"))
        self.resize(1160, 780)
        self.setMinimumSize(600, 420)   # two windows fit side by side on a small screen
        self.saved = QSettings("valcon", "settings")

        self.narrow = False
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search settings")
        self.search.setAccessibleName("Search settings")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QIcon.fromTheme("edit-find"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.find)
        self.search.returnPressed.connect(self.open_first)
        self.menu = QListWidget()
        self.menu.setItemDelegate(Entry(self.menu))
        self.menu.setMouseTracking(True)
        self.menu.viewport().setAutoFillBackground(False)
        self.menu.viewport().setBackgroundRole(QPalette.ColorRole.Window)     # for the strip behind the scroll bar
        self.menu.setFrameShape(QFrame.Shape.NoFrame)
        self.menu.setAccessibleName("Groups of settings")
        self.menu.currentRowChanged.connect(self.show_group)
        self.advanced = Switch("Advanced settings")
        self.advanced.show_value(self.saved.value("advanced", False, bool))
        self.advanced.chosen.connect(self.set_advanced)
        self.advanced.setToolTip("Advanced settings")
        self.label = QLabel("Advanced settings")
        self.bottom = bottom = QHBoxLayout()
        bottom.setContentsMargins(14, 0, 12, 0)
        bottom.addWidget(self.label, 1)
        bottom.addWidget(self.advanced)
        side = QVBoxLayout()
        side.setContentsMargins(0, 12, 0, 12)
        side.setSpacing(12)
        self.top = QHBoxLayout()
        self.top.setContentsMargins(12, 0, 12, 0)
        self.top.addWidget(self.search)
        side.addLayout(self.top)
        side.addWidget(self.menu, 1)
        side.addLayout(bottom)
        self.left = QWidget()
        self.left.setLayout(side)
        self.wide_left = self.measure_left()
        self.left.setFixedWidth(self.wide_left)

        self.stack = QStackedWidget()
        self.pages, self.areas = {}, {}
        self.kinds = {kind.name: kind for _title, kinds in GROUPS for kind in kinds}
        self.last = {}      # the tab that was open last in each group
        self.heading = scaled(text(), 1.7, 600)
        self.heading.setWordWrap(False)
        self.heading.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.tabs = Tabs()
        self.tabs.setAccessibleName("Pages of this group")
        self.tabs.chosen.connect(self.show_page)
        for title, kinds in GROUPS:
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, ICONS[title])
            item.setToolTip(title)
            self.menu.addItem(item)
        # A page is built when it is opened, and all of them for a search, one after the other.
        self.builder = QTimer(self, interval=0)
        self.builder.timeout.connect(self.build_next)
        self.results = Results(self)
        self.add_area(self.results)
        whole = QHBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self.left)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        whole.addWidget(line)
        self.head = head = QVBoxLayout()
        head.setContentsMargins(32, 24, 32, 0)
        head.setSpacing(8)
        head.addWidget(self.heading)
        head.addWidget(self.tabs)
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addLayout(head)
        right.addWidget(self.stack, 1)
        whole.addLayout(right, 1)
        QShortcut(QKeySequence.StandardKey.Find, self, self.search.setFocus)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.leave_search)

    @functools.cached_property
    def modules(self):
        """KDE's own pages, read when the first of Valcon's pages names one: the window opens without them."""
        return system.modules()

    def add_area(self, page):
        area = Scroll(page)
        self.areas[page] = area
        self.stack.addWidget(area)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.narrow != (event.size().width() < 800):
            self.narrow = not self.narrow
        self.fit()

    def measure_left(self):
        return max(beside(ICONS), beside([self.label.text()], 86))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:   # another text size
            self.wide_left = self.measure_left()
            self.fit()

    def edge(self):
        """The free room at both sides of a page, so that it stays in the middle of a wide window."""
        return max(18 if self.narrow else 32, (self.width() - (60 if self.narrow else self.wide_left + 1) - WIDE) // 2)

    def fit(self):
        """In a narrow window the list shows only its icons, and the search moves above the page."""
        edge = self.edge()
        self.left.setFixedWidth(60 if self.narrow else self.wide_left)
        self.label.setVisible(not self.narrow)
        self.bottom.setContentsMargins(6 if self.narrow else 14, 0, 6 if self.narrow else 12, 0)
        self.head.setContentsMargins(edge, 12 if self.narrow else 24, edge, 0)
        if self.narrow:
            self.head.insertWidget(0, self.search)
        else:
            self.top.addWidget(self.search)
        self.fit_tabs()
        if self.search.text().strip():
            self.tabs.hide()
        for page in (*self.pages.values(), self.results):
            page.set_edge(edge, self.narrow)

    def fit_tabs(self):
        self.tabs.set_room(10 if self.narrow else 28, self.width() - self.left.width() - 2 * self.edge())

    def page(self, name):
        """A page, built when it is first needed."""
        if name not in self.pages:
            page = self.kinds[name](self)
            page.set_advanced(self.advanced.isChecked())
            page.set_edge(self.edge(), self.narrow)
            self.pages[name] = page
            self.add_area(page)
        return self.pages[name]

    def build_next(self):
        """Build one more page for the search, so that typing goes on meanwhile."""
        words = self.search.text()
        left = [name for name in self.kinds if name not in self.pages]
        if words.strip() and left:
            self.page(left[0])
            return
        self.builder.stop()
        if words.strip():
            self.results.show_for(words)

    def group_of(self, name):
        return next(i for i, (_title, kinds) in enumerate(GROUPS) if self.kinds[name] in kinds)

    def place(self, page):
        """Where a page is, in words."""
        title, kinds = GROUPS[self.group_of(page.name)]
        return title if len(kinds) == 1 or title == page.title else f"{title}, {page.title}"

    def show_group(self, number):
        if number >= 0:
            self.show_page(self.last.get(number, GROUPS[number][1][0].name))

    def show_page(self, name):
        page = self.page(name)
        number = self.group_of(name)
        title, kinds = GROUPS[number]
        if page.only_advanced and not self.advanced.isChecked():
            self.turn_advanced(True)
        self.last[number] = name
        self.menu.blockSignals(True)
        self.menu.setCurrentRow(number)
        self.menu.blockSignals(False)
        self.heading.setText(title)
        self.heading.setVisible(not page.headless)
        self.tabs.set_options([(p.name, p.title) for p in kinds if self.advanced.isChecked() or not p.only_advanced])
        self.fit_tabs()
        self.tabs.show_value(name)
        self.stack.setCurrentWidget(self.areas[page])
        self.areas[page].verticalScrollBar().setValue(0)

    def open(self, name):
        """Open a page by its name, or search for the words when there is no such page."""
        kinds = list(self.kinds.values())
        kind = self.kinds.get(name) or next((k for k in kinds if name in k.also), None) \
            or len(name) > 2 and next((k for k in kinds if any(each.startswith(name) for each in (k.name, *k.also))), None)
        if kind:
            self.leave_search()
            self.show_page(kind.name)
        elif name:
            self.search.setText(name)

    def open_row(self, row):
        """Show a setting in its page, turning the advanced view on when it needs it."""
        page = row.card.page
        if row.advanced:
            self.turn_advanced(True)
        self.open(page.name)
        QTimer.singleShot(50, row, lambda: self.areas[page].ensureWidgetVisible(row, 0, 120))
        row.point_out()
        if row.control is not None:
            row.control.setFocus()

    def turn_advanced(self, on):
        self.advanced.setChecked(on)
        self.set_advanced(on)

    def set_advanced(self, on):
        self.saved.setValue("advanced", on)
        for page in self.pages.values():
            page.set_advanced(on)
        if not self.search.text().strip():
            self.show_again()

    def show_again(self):
        """Show the group that is picked in the list, with the tabs that the view allows."""
        number = max(self.menu.currentRow(), 0)
        first = GROUPS[number][1][0].name
        name = self.last.get(number, first)
        self.show_page(first if self.kinds[name].only_advanced and not self.advanced.isChecked() else name)

    def find(self, words):
        if words.strip():
            if len(self.pages) < len(self.kinds):
                self.builder.start()
            self.results.show_for(words)
            self.heading.setText("Search")
            self.heading.show()
            self.tabs.hide()
            self.stack.setCurrentWidget(self.areas[self.results])
        else:
            self.show_again()

    def open_first(self):
        while self.builder.isActive():
            self.build_next()
        if self.results.found:
            self.results.found[0]()

    def leave_search(self):
        self.search.clear()


@ClassInfo({"D-Bus Interface": SERVICE})
class Remote(QObject):
    """Lets a second start show a page in the window that is already open."""

    def __init__(self, window):
        super().__init__()
        self.window = window

    @Slot(str)
    def Open(self, name):
        if name:
            self.window.open(name)
        self.window.setWindowState(self.window.windowState() & ~Qt.WindowState.WindowMinimized)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()


def main():
    app = QApplication(sys.argv)
    tell_when_the_disk_is_full()
    app.setApplicationName("valcon-settings")
    app.setApplicationDisplayName(valcon_names.name("settings"))
    app.setDesktopFileName("valcon-settings")
    app.setWindowIcon(QIcon.fromTheme("valcon-settings", QIcon.fromTheme("preferences-system")))
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)      # its text is English, whatever the language of the desktop
    locale.setlocale(locale.LC_TIME, "C")      # and so are the months in it
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    bus = QDBusConnection.sessionBus()
    if bus.isConnected() and not bus.registerService(SERVICE):
        QDBusInterface(SERVICE, SERVICE_PATH, SERVICE, bus).call("Open", wanted)
        return 0
    window = Window()
    remote = Remote(window)
    bus.registerObject(SERVICE_PATH, remote, QDBusConnection.RegisterOption.ExportAllSlots)
    window.open(wanted or "overview")
    window.show()
    window.search.setFocus()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
