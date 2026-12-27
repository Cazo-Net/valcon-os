"""The Client mode window: choose a client, then open programs in that client's sealed workspace."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QSocketNotifier, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFileDialog, QFormLayout, QLineEdit, QMainWindow, QStackedWidget

from valcon_ai.engagement import HOME, create
from valcon_ai.scope import Scope, ScopeError
from valcon_ai.text import clean, line
from valcon_apps import single, ui
from valcon_apps.ui import surface

from .gallery import Gallery, Reader
from .sealed import Desk, Sealed, burp, forget_clipboard
from .shots import Shots
from .space import FIELDS, Busy

PROGRAMS = (("terminal", "Terminal", "terminal-2"), ("browser", "Browser", "world"), ("files", "Files", "folder"))
VAULT = Path("/usr/share/applications/valcon-vault.desktop")
SEALED = (("briefcase", "Only this client's files", "Programs in the sealed workspace see no others."),
          ("network", "The network is the same", "Nothing in there checks that a target is approved."),
          ("files", "The files stay", "They are kept when you close it. Only disk encryption protects them on this computer."))


def own_icon(name, line):
    """A program's own icon, by its name in the theme or its file. A line icon where there is none."""
    icon = QIcon(name) if name.startswith("/") else QIcon.fromTheme(name)
    return line if icon.isNull() else icon


def testers():
    """Programs for testing web applications by hand that are on this computer. They run in the sealed workspace."""
    if Path("/usr/bin/zaproxy").exists():
        yield "zap", "ZAP", own_icon("valcon-tool-zaproxy", "bolt")
    if found := burp():
        yield "burp", "Burp Suite", own_icon(str(found[2] or ""), "bug")
    if Path("/usr/bin/caido").exists():
        yield "caido", "Caido", "shield"


def door_name(folder):
    """Where the window of this client's open workspace can be called."""
    return "valcon-client-of" + hashlib.sha256(os.fsencode(os.path.realpath(folder))).hexdigest()[:16]


def outside(space):
    """Valcon's own programs for this client. They run outside the seal, and keep their own checks and approvals."""
    found = []
    if Path("/usr/bin/valcon-recon").exists():
        found.append(("Nazron", "radar-2", ["valcon-recon", str(space.folder)]))
    if Path("/usr/bin/valcon-ai").exists():
        found.append(("Hakyon", "sparkles", ["valcon-ai", "window", str(space.folder)]))
    if VAULT.is_file() and "X-Valcon-Folder=true" in VAULT.read_text().splitlines():
        found.append(("Lokron", "notes", ["valcon-vault", "--folder", str(space.folder / "vaults"), "--title", space.short]))
    return found


class Window(ui.ThemeWatch, QMainWindow):
    def __init__(self, folder=None):
        super().__init__()
        self.space = self.desk = self.shots = self.reader = self.gallery = None
        self.watches = []
        self.door = single.Door()
        self.door.lead_to(self)
        self.setWindowTitle("Client mode")
        self.resize(820, 680)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.pages.addWidget(self.make_list())
        self.pages.addWidget(self.make_form())
        self.inside = None
        self.fill()
        if folder:
            self.open(folder)

    # Choosing a client

    def make_list(self):
        self.clients = ui.rows("Clients", large=True)
        self.clients.itemActivated.connect(lambda item: self.open(item.data(Qt.ItemDataRole.UserRole)))
        self.clients.itemClicked.connect(lambda item: self.open(item.data(Qt.ItemDataRole.UserRole)))
        return ui.Opening("cube", "A sealed room per client",
                          "Choose a client. A terminal, browser and files open that belong to this client only.",
                          ui.Card(self.clients, margins=6), actions=[surface.Button("New client", self.new, "plus", main=True)])

    def make_form(self):
        self.fields = [QLineEdit() for _ in FIELDS]
        form = QFormLayout()
        form.setSpacing(9)
        for field, (name, hint) in zip(self.fields, FIELDS):
            field.setPlaceholderText(hint)
            form.addRow(ui.label(name), field)
            field.setAccessibleName(name)
        self.wrong = ui.label("", "strong")
        self.wrong.hide()
        self.back = ui.button("Cancel", self.fill)
        return ui.Opening("cube", "New client",
                          "Enter only what the client has approved in writing. Nazron and the assistant refuse everything else.",
                          ui.Card(form, self.wrong, ui.box(1, self.back, ui.button("Open workspace", self.create, main=True), across=True), gap=14),
                          least=170, most=220)

    def fill(self):
        self.clients.clear()
        found = sorted(HOME.glob("*/scope.toml"), key=lambda p: p.stat().st_mtime, reverse=True) if HOME.is_dir() else []
        for path in found:
            try:
                scope = Scope.load(path)
                name, note = scope.client, ", ".join(scope.targets)
            except (ScopeError, OSError):
                name, note = path.parent.name, "Its scope file cannot be read"
            self.clients.addItem(ui.row(line(name, 60), line(note, 120), "briefcase", str(path.parent)))
        self.clients.setFixedHeight(min(8, len(found)) * (self.clients.sizeHintForRow(0) + 2) + 2 if found else 1)
        self.back.setVisible(bool(found))
        self.pages.setCurrentIndex(0 if found else 1)

    def new(self):
        self.wrong.hide()
        self.pages.setCurrentIndex(1)
        self.fields[0].setFocus()

    def create(self):
        try:
            folder = create(*(f.text() for f in self.fields)).folder
        except (ScopeError, OSError) as e:
            self.wrong.setText(clean(surface.reason(e)))
            self.wrong.show()
            return
        self.open(folder)

    # The workspace

    def come(self, _page="", token=""):
        """Another start asked for the client that is open here."""
        ui.to_front(self, token)

    def open(self, folder):
        if self.door.shown_by_another(door_name(folder)):
            return
        space = None
        try:
            space = Sealed(folder)
            space.open()
        except (ScopeError, OSError, Busy) as e:
            if space:
                space.close()
            self.door.leave(door_name(folder))
            self.fill()
            ui.tell(self, "The workspace was not opened", clean(surface.reason(e)))
            return
        self.space = space
        # Ready to read once the workspace or its screen has ended, so nothing needs to look at them from time to time.
        for p in (space.process, space.screen):
            watch = QSocketNotifier(os.pidfd_open(p.pid), QSocketNotifier.Type.Read, self)
            watch.activated.connect(self.ended)
            self.watches.append(watch)
        self.desk = Desk(space.short)
        self.shots = Shots(space, self.desk.in_front, self)
        self.shots.filed.connect(self.filed)
        self.shots.failed.connect(lambda why: ui.tell(self, "The screenshot was not filed with the client", clean(why)))
        self.reader = Reader(space.folder, self)
        self.reader.refresh()
        self.setWindowTitle(f"{space.short} - Client mode")
        self.show_inside()
        self.move_here()

    def move_here(self):
        """Bring this window to the current desktop: it appears on the one where it is shown again."""
        if self.isVisible():
            self.hide()
            self.show()

    def show_inside(self):
        scope = self.space.scope
        try:
            scope.check_open()
            state = f"Testing is approved until {scope.end}" if scope.end else "Testing is approved, with no end date"
        except ScopeError as e:
            state = line(e)[:1].upper() + line(e)[1:]
        approved = [surface.Row(state, "Approved: " + line(", ".join(scope.targets), 300), icon="shield-check")]
        if scope.exclude:
            approved.append(surface.Row("Not approved", line(", ".join(scope.exclude), 300), icon="hand-stop"))
        programs = [self.tile(icon, name, "Sealed", lambda n=key: self.start(n)) for key, name, icon in (*PROGRAMS, *testers())]
        own = [self.tile(icon, name, "For this client", lambda a=argv: self.launch(a)) for name, icon, argv in outside(self.space)]
        self.pictures = surface.Button("Screenshots", self.show_shots, "photo")
        self.pictures.setToolTip("Those that you take on this desktop, with a search for the text in them")
        page = ui.Opening("cube", line(scope.client, 60), "This workspace is sealed. Close it when you change to another client.",
                          ui.label("In the sealed workspace", "strong"), self.flow(programs),
                          *([ui.label("Valcon's own programs, for this client", "strong"), self.flow(own)] if own else []),
                          surface.Rows(*approved), ui.points(*SEALED),
                          actions=[surface.Button("Add files", self.add, "plus"), self.pictures, surface.Button("Close workspace", self.close_space, "lock")])
        if self.inside:
            self.pages.removeWidget(self.inside)
            self.inside.deleteLater()
        self.inside = page
        self.pages.addWidget(page)
        self.pages.setCurrentWidget(page)
        programs[0].setFocus()

    @staticmethod
    def tile(icon, name, note, action):
        tile = surface.Tile(icon, note, action)
        tile.say(name)
        tile.setToolTip("")
        tile.setAccessibleName(name)
        return tile

    @staticmethod
    def flow(tiles):
        flow = surface.Flow(170)
        for tile in tiles:
            flow.add(tile)
        return flow

    def start(self, program):
        try:
            self.space.start(program)
        except OSError:
            self.ended()

    def launch(self, argv):
        try:
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            ui.tell(self, "It did not start", clean(surface.reason(e)))

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Copy files into the workspace", str(Path.home()))
        if not paths:
            return
        try:
            self.space.add(paths)
        except OSError as e:
            ui.tell(self, "The files were not all copied", clean(surface.reason(e)))
            return
        self.statusBar().showMessage("Copied. In the workspace they are in client/inbox.", 10000)

    def filed(self, path):
        self.statusBar().showMessage(f"Filed with {self.space.short}: {Path(path).name}", 10000)
        self.gallery.fill() if self.gallery else self.reader.refresh()

    def show_shots(self):
        (self.space.folder / "screenshots").mkdir(mode=0o700, exist_ok=True)
        if not self.gallery:
            self.gallery = Gallery(self.reader, self.space.short, self.launch)
        self.gallery.fill()
        ui.to_front(self.gallery)

    def ended(self):
        """The workspace stopped by itself."""
        if self.space:
            self.finish()
            ui.tell(self, "The workspace has ended", "Its programs are closed. The files are kept, and you can open it again.")

    def finish(self):
        self.door.leave(door_name(self.space.folder))
        for watch in self.watches:
            watch.setEnabled(False)
            os.close(watch.socket())
            watch.deleteLater()
        self.watches = []
        self.shots.close()
        self.reader.close()
        if self.gallery:
            self.gallery.close()
            self.gallery.deleteLater()
        self.space.close()
        self.desk.close()
        forget_clipboard()
        self.space = self.desk = self.shots = self.reader = self.gallery = None
        self.setWindowTitle("Client mode")
        self.fill()
        self.move_here()

    def close_space(self):
        if not ui.ask(self, "Close the workspace?", "Its programs close, and text that is not saved in them is lost. "
                      "The clipboard and its history are cleared. The client's files are kept.", "Close workspace", danger=True):
            return False
        if self.space:   # it can end while the question is open
            self.finish()
        return True

    def closeEvent(self, event):
        if self.space and not self.close_space():
            event.ignore()
            return
        event.accept()


def main():
    folder = None
    if len(sys.argv) > 1:
        folder = next((f for f in (Path(sys.argv[1]), HOME / sys.argv[1]) if (f / "scope.toml").is_file()), None)
        if not folder:
            sys.exit(f"valcon-client: there is no client folder {sys.argv[1]!r}")

    def window():
        w = Window()
        if folder:
            if w.door.shown_by_another(door_name(folder), os.environ.get("XDG_ACTIVATION_TOKEN", "")):
                os._exit(0)   # as ui.start does
            w.open(folder)
        return w
    ui.start("valcon-client", "Client mode", window)
