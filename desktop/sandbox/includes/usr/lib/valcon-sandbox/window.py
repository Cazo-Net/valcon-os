"""Ramlon: opens a file or a web page in a small virtual machine that is thrown away."""
import os
import re
import sys
import threading

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QProgressBar, QStackedWidget, QWidget

from machine import Machine, SandboxError
from screen import Screen
from valcon_apps import ui

LATE = 90_000    # ms until the window says that something is wrong


def address(text):
    """A web address from what the user typed, or nothing if it isn't one."""
    text = text.strip()
    if not re.match(r"[a-z][a-z0-9+.-]*://", text, re.I):
        text = "https://" + text
    scheme, _, rest = text.partition("://")
    text = f"{scheme.lower()}://{rest}"    # what follows looks for http and https
    return text if re.fullmatch(r"https?://[^\s/]+\.[^\s]+|https?://\[[0-9a-f:]+\]\S*", text, re.I) else ""


def target(text):
    """A file or web address from the command line, a drop or Darjon."""
    from PySide6.QtCore import QUrl
    if text.startswith("file://"):
        return QUrl(text).toLocalFile()
    return address(text) if re.match(r"https?://", text, re.I) else os.path.abspath(text)


class Work(QThread):
    """Starts the machine and stays until it is to stop: its programs end when the thread that started them does."""
    done = Signal()
    failed = Signal(str)

    def __init__(self, machine, parent):
        super().__init__(parent)
        self.machine = machine
        self.over = threading.Event()

    def run(self):
        try:
            self.machine.start()
            self.done.emit()
            self.over.wait()
        except SandboxError as e:
            self.failed.emit(str(e))
        except OSError as e:
            self.failed.emit(f"The sandbox did not start: {e.strerror}.")


class Window(QWidget):
    def __init__(self, what=""):
        super().__init__()
        self.setWindowTitle(ui.names.name("sandbox"))
        self.setAcceptDrops(True)
        self.machine = self.work = self.screen_view = None
        self.pages = QStackedWidget()
        self.setLayout(ui.box(self.pages))
        self.late = QTimer(self, singleShot=True, interval=LATE)
        self.late.timeout.connect(lambda: self.problem("The sandbox takes too long to start. " + self.machine.problem()))
        room = self.screen().availableSize()
        if what:
            self.resize(min(1440, room.width() * 9 // 10), min(960, room.height() * 9 // 10))
            QTimer.singleShot(0, lambda: self.open(what))
        else:
            self.resize(980, 660)
        self.ask()

    # The page to choose what to open
    def ask(self):
        self.field = QLineEdit()
        self.field.setPlaceholderText("Web address")
        self.field.setAccessibleName("Web address")
        self.field.returnPressed.connect(self.open_address)
        self.hint = ui.label("", muted=True)
        what = ui.Card(ui.label("What do you want to open?", "heading"),
                       ui.box(self.field, ui.button("Open", self.open_address, main=True), across=True), self.hint, 1,
                       ui.box(ui.button("Choose a file…", self.choose, "document-open"), ui.label("or drop one here", muted=True), 1, across=True), gap=12)
        page = ui.Opening("cube", "Open something you don't trust", "In a small computer of its own, away from your files.",
                          ui.Sides(what, ui.points(("trash", "Nothing stays", "It is deleted with everything it did when you close the window."),
                                                   ("folder", "Your files are out of reach", "It sees only the one that you open in it."),
                                                   ("world", "Web pages can't look around", "They reach the internet, but not your network."))), wide=900)
        self.show_page(page)
        self.field.setFocus()
        copied = QGuiApplication.clipboard().text()[:2000]
        if re.match(r"https?://", copied, re.I):
            self.field.setText(address(copied))
            self.field.selectAll()

    @staticmethod
    def middle(text, kind="", muted=False):
        w = ui.label(text, kind, muted)
        w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return w

    def show_page(self, page):
        old = self.pages.currentWidget()
        self.pages.addWidget(page)
        self.pages.setCurrentWidget(page)
        if old:
            self.pages.removeWidget(old)
            old.deleteLater()

    def open_address(self):
        found = address(self.field.text())
        if found:
            self.open(found)
        else:
            self.hint.setText("Type a web address, such as example.com.")

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open in the sandbox")
        if path:
            self.open(path)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.machine:
            event.acceptProposedAction()

    def dropEvent(self, event):
        what = target(event.mimeData().urls()[0].toString())
        if what:
            self.open(what)
        else:
            self.hint.setText("That is not a file or a web address that can be opened here.")

    # The sandbox itself
    def open(self, what):
        if self.machine:
            return
        self.what = what
        link = what.startswith(("http://", "https://"))
        name = ui.plain(re.sub(r"^https?://", "", what, flags=re.I).split("/")[0] if link else os.path.basename(what.rstrip("/")), 60)
        self.setWindowTitle(name)
        room = self.screen().availableSize()
        if self.width() < 1100 and not self.isMaximized():
            self.resize(min(1440, room.width() * 9 // 10), min(960, room.height() * 9 // 10))
        note = "Reaches the internet, but not your files or your network" if link else "No internet, and your computer is out of reach"
        self.close_button = ui.button("Close and delete", self.close, "edit-delete")
        shield = QLabel()
        shield.setPixmap(QIcon.fromTheme("valcon-sandbox").pixmap(22, 22))
        self.bar = ui.page(shield, ui.label(name, "strong", wrap=False), ui.label(note, muted=True, wrap=False), 1, self.close_button, across=True, margins=(12, 8, 8, 8), gap=10)
        self.wait = QProgressBar()
        self.wait.setRange(0, 0)
        self.wait.setFixedWidth(260)
        self.wait.setTextVisible(False)
        self.screen_view = Screen()
        self.screen_view.ready.connect(self.shown)
        self.screen_view.ended.connect(self.ended)
        self.views = QStackedWidget()
        self.views.addWidget(ui.page(1, self.middle("Starting a new small computer…", "heading"), ui.box(1, self.wait, 1, across=True), 1, gap=16))
        self.views.addWidget(self.screen_view)
        self.show_page(ui.page(self.bar, ui.Line(), self.views, gap=0))
        QTimer.singleShot(0, self.launch)

    def launch(self):
        size = self.views.size()
        try:
            self.machine = Machine(self.what, (max(size.width() // 8 * 8, 800), max(size.height(), 560)))
        except SandboxError as e:
            self.problem(str(e))
            return
        self.work = Work(self.machine, self)
        self.work.done.connect(self.join)
        self.work.failed.connect(self.problem)
        self.work.start()
        self.late.start()

    def join(self):
        self.screen_view.connect_to(self.machine.path("sockets/screen"))

    def shown(self):
        self.late.stop()
        self.views.setCurrentWidget(self.screen_view)
        self.screen_view.setFocus()

    def ended(self, why):
        """The machine stopped. That is normal after its last program was closed there."""
        if why or not self.screen_view.seen:
            self.problem(why or "The sandbox stopped while it started. " + self.machine.problem())
        else:
            self.close()

    def problem(self, text):
        self.late.stop()
        self.clean()
        again = ui.button("Try again", lambda: self.open(self.what), main=True)
        self.show_page(ui.page(1, self.middle("This did not open", "title"), self.middle(ui.plain(text, 500), muted=True),
                               ui.box(1, again, ui.button("Close", self.close), 1, across=True), 1, margins=(72, 24, 72, 24), gap=14))
        again.setFocus()

    def clean(self):
        if self.screen_view:
            self.screen_view.leave()
            self.screen_view = None
        if self.machine:
            if self.work:
                self.work.over.set()
                self.work.wait()
                self.work = None
            self.machine.stop()
            self.machine = None

    def closeEvent(self, event):
        self.hide()     # a sandbox that is just starting takes a moment to end
        self.clean()
        event.accept()


def main():
    what = target(sys.argv[1]) if len(sys.argv) > 1 else ""
    ui.start("valcon-sandbox", ui.names.name("sandbox"), lambda: Window(what))
