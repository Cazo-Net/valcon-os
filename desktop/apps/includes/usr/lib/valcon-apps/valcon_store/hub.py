"""The hub: one place to pick a program or a game for Windows, or an app for Linux that came as a file. Valcon finds out how it runs, gets
what is missing, opens it, and shows here what it is doing. It asks only where a person has to decide: see Hub.plan().

Nothing here runs a program itself. The hub starts valcon-windows and valcon-linux-app as the rest of the store does, and shows what their
starts say about themselves (valcon_apps/progress.py). Names of files and programs come from outside, so all of them are shown as plain text.
"""
import contextlib
import os
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QRectF, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics, QIcon, QPixmap
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from valcon_apps import progress, ui
from valcon_apps import way as ways_to_run
from valcon_apps.addon import Problem
from valcon_linux import apps as for_linux
from valcon_linux import look as linux_file
from valcon_windows import apps as for_windows
from valcon_windows import look as windows_file
from valcon_windows import support

from . import archive, look, windows

SLOW_SETUP = 45   # seconds before offering another engine after Stop, never an automatic timeout
PATIENCE = 20     # seconds that a start may take to say its first step
EAGER = 5         # seconds after a pick in which the hub looks four times a second, so that the first step shows at once
SOON = .2         # seconds after which the hub says that it is still reading a picked file; nobody notices less
ENDINGS = (".exe", ".msi", ".appimage")   # what counts as a program when a folder is picked
OTHERS = (".deb", ".flatpakref", ".rpm", ".snap", ".apk", ".dmg", ".pkg", ".msix", ".appx")   # further files that the store has something to say about
DEEP, DEEPER, MOST, SHOWN = 2, 5, 3000, 60   # how far into a picked folder the hub looks, how far if nothing is there, how many entries it reads, and how many programs it offers
# Beside a game there are programs that only repair, remove or report. Nobody picks a folder to run those.
HELPERS = re.compile(r"unins|setup|install|redist|dxsetup|dxwebsetup|directx|dotnet|oalinst|prereq|crash|report|update|elevat|helper|subprocess|notification|cleanup", re.I)
GAME_SHOPS = ("com.valvesoftware.steam", "com.heroicgameslauncher.hgl")
NAMES = "Programs and games (*.exe *.EXE *.msi *.MSI *.AppImage *.appimage *.deb *.flatpakref *.zip *.ZIP *.7z *.7Z *.rar *.RAR);;All files (*)"


def store():
    from . import window   # here, because that module needs this one
    return window


def command(side):
    return store().WINDOWS if side == "windows" else store().LINUX


def programs_in(folder, own=True, deep=DEEP):
    """The programs in a folder: (how deep, path), the nearest and largest first. It looks a little into the folders below, follows no link,
    and stops reading a folder with thousands of files. own: it is the folder of a program, so an installer in it is only a helper.
    If none of them can run here, it returns those that can't: the store says why, and which app helps."""
    found, places, seen = [], [(0, str(folder))], 0
    while places and seen < MOST:
        depth, place = places.pop(0)
        try:
            with os.scandir(place) as entries:
                for entry in entries:
                    seen += 1
                    if seen > MOST:
                        break
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if depth < deep and not entry.name.startswith("."):
                                places.append((depth + 1, entry.path))
                        elif entry.is_file(follow_symlinks=False) and entry.name.lower().endswith(ENDINGS):
                            found.append((depth, -entry.stat(follow_symlinks=False).st_size, entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    runs, others = [], []
    for depth, _size, path in sorted(found)[:SHOWN]:   # each of them is read, so not all of a folder with hundreds
        if facts := ways_to_run.look(path):
            (others if "stop" in facts else runs).append((depth, path))
    runs = runs or others
    return own and [(depth, path) for depth, path in runs if not HELPERS.search(Path(path).stem)] or runs


def named_like(paths, folder):
    """Those of these programs that are called like the folder that was picked, or like the one that they lie in: openarena.exe in "openarena-0.8.8"."""
    def letters(name):
        return re.sub(r"[\W_]+", "", name).lower()
    return [path for path in paths if len(name := letters(Path(path).stem)) > 2
            and any(letters(place).startswith(name) for place in (os.path.basename(folder), Path(path).parent.name))]


def icon_of(side, path=""):
    """A program's own picture if it has left one here, or else the general one for its kind."""
    if path and os.path.exists(path) and not (own := QPixmap(path)).isNull():
        return own
    general = QIcon.fromTheme("application-x-executable")
    return (QIcon.fromTheme("application-x-ms-dos-executable", general) if side == "windows" else general).pixmap(128, 128)


class Drop(look.Panel):
    """Where a program is dropped or chosen."""

    def __init__(self, choose_file, choose_folder):
        super().__init__()
        self.over = False
        title = QLabel("Drop a program or a game here")
        title.setFont(look.type_(18, look.Weight.DemiBold))
        words = QLabel("For Windows: an .exe or .msi file, or the folder of a game. For Linux: an AppImage, a .deb or a .flatpakref file. "
                       "A .zip, .7z or .rar is unpacked first.")
        words.setFont(look.type_(14))
        words.setForegroundRole(look.Role.PlaceholderText)
        words.setWordWrap(True)
        for text in (title, words):
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setAlignment(look.Flag.AlignHCenter)
        self.file, self.folder = look.Pill("Choose a file", choose_file, main=True, large=True), look.Pill("Choose a folder", choose_folder, large=True)
        buttons = QHBoxLayout()
        buttons.setSpacing(look.px(12))
        buttons.addStretch(1)
        buttons.addWidget(self.file)
        buttons.addWidget(self.folder)
        buttons.addStretch(1)
        column = QVBoxLayout(self)
        column.setContentsMargins(look.px(24), look.px(26), look.px(24), look.px(26))
        column.setSpacing(0)
        column.addWidget(title)
        column.addSpacing(look.px(6))
        column.addWidget(words)
        column.addSpacing(look.px(18))
        column.addLayout(buttons)

    def light(self, on):
        """Show that what is dragged over the window may be dropped."""
        if on != self.over:
            self.over = on
            self.update()

    def paintEvent(self, _event):
        look.round_rect(look.brush(self), self.rect(), look.px(14), look.RAISED, look.clear(look.MAIN, .75) if self.over else look.clear(look.TEXT, .10), 1.5 if self.over else 1.)


class Row(QWidget):
    """One line of the hub: a program's picture and name, a sentence about it, how far a download is, and buttons at its end."""

    def __init__(self, icon, name, words, *pills):
        super().__init__()
        self.icon, self.name, self.words, self.part, self.pills, self.room = icon, "", "", None, pills, 0
        self.setFixedHeight(look.px(76))
        self.setMinimumWidth(look.px(300))
        for pill in pills:
            pill.setParent(self)
        self.say(name, words)

    def say(self, name, words, part=None):
        """Other words, and how much of a download is here: from 0 to 1. The words come from a program or its file, so they are only ever text."""
        name, words = ui.plain(name, 80), ui.plain(words, 400)
        if (name, words, part) != (self.name, self.words, self.part):
            self.name, self.words, self.part = name, words, part
            self.setAccessibleName(f"{name}. {words}")
            self.update()

    def resizeEvent(self, _event):
        self.place()

    def place(self):
        x = self.width()
        for pill in reversed(self.pills):
            if not pill.isHidden():
                size = pill.sizeHint()
                x -= size.width()
                pill.setGeometry(x, (self.height() - size.height()) // 2, size.width(), size.height())
                x -= look.px(9)
        self.room = x
        self.update()

    def paintEvent(self, _event):
        p, side, x = look.brush(self), look.px(46), look.px(62)
        look.tile(p, QRectF(0, (self.height() - side) / 2 - 1, side, side), self.icon, self.devicePixelRatioF())
        wide = max(look.px(60), self.room - x - look.px(12))
        title, text = look.type_(15.5, look.Weight.DemiBold), look.type_(13.5)
        p.setFont(title)
        p.setPen(look.TEXT)
        p.drawText(QRectF(x, look.px(12), wide, look.px(22)), look.Flag.AlignVCenter, QFontMetrics(title).elidedText(self.name, Qt.TextElideMode.ElideRight, wide))
        p.setFont(text)
        p.setPen(look.SOFT)
        for n, line in enumerate(look.lines(self.words, text, wide, 1 if self.part is not None else 2)):
            p.drawText(QRectF(x, look.px(34) + n * look.px(17), wide, look.px(17)), look.Flag.AlignVCenter, line)
        if self.part is not None:
            bar = QRectF(x, look.px(58), min(wide, look.px(420)), look.px(4))
            look.round_rect(p, bar, bar.height() / 2, look.clear(look.TEXT, .12))
            look.round_rect(p, QRectF(bar.x(), bar.y(), max(bar.height(), bar.width() * self.part), bar.height()), bar.height() / 2, look.MAIN)
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), look.clear(look.TEXT, .09))


class Reader(QObject):
    """Tells the window that a picked file has been read. That happens apart from the window: all of a file is read for its key, and with a
    large program the window would stand still for seconds."""
    done = Signal(str, object)


class Hub:
    """The part of the store's window that is the hub. The window is made of it and of Qt's own."""

    def hub_start(self):
        """Once, when the window is made."""
        # What was picked here and has not ended: (side, key) -> its name, when it was started, if its start was seen, and the command while it
        # waits for Windows support. looking: the picked files that are still being read, and since when. folders: the folder that a file was picked with.
        self.picked, self.looking, self.folders, self.eager = {}, {}, {}, 0
        self.reader = Reader(self)
        self.reader.done.connect(self.hub_looked)
        self.setAcceptDrops(True)
        self.hub_timer = QTimer(self, interval=1000)
        self.hub_timer.timeout.connect(self.hub_refresh)

    def hub_watch(self):
        """Look for what starts and ends only while the hub is in front."""
        page = self.stack.currentWidget()
        if page is not None and page.tab == "Hub":
            self.hub_timer.start(250 if time.monotonic() < self.eager else 1000)
        else:
            self.hub_timer.stop()

    def hub_tells(self):
        """True while the hub is in front and says in a line of its own that Windows support is being fetched."""
        return self.place() == "Hub" and any(side == "windows" and start["waits"] for (side, _key), start in self.picked.items())

    # The page.

    def fill_hub(self, page):
        self.read_installed()   # a program starts apart from the store, which doesn't hear that it is here now
        page.drop = Drop(self.choose_file, self.choose_folder)
        page.add(8, self.title("Hub", large=True), 4, self.note("Pick a program or a game for Windows, or an app for Linux that came as a file. "
                                                                "Valcon finds out how it runs, gets what is missing and opens it, apart from your files."), 14, page.drop)
        now = self.hub_now()
        failed = [row for row in self.hub_failed() if not any((row[0], row[1].key) == (side, key) for side, key, *_ in now)]   # one that is tried again has its line above
        page.rows, page.failed = {}, [(side, app.key, kept["time"]) for side, app, kept in failed]
        if now:
            page.add(26, self.title("Now"), 4)
            for side, key, name, words, part in now:
                row = page.rows[side, key] = Row(self.hub_icon(side, key), name, words, look.Pill("Stop", lambda side=side, key=key: self.stop_start(side, key), wary=True))
                row.say(name, words, part)
                page.add(row)
        if failed:
            page.add(26, self.title("Did not run"), 4)
            for side, app, kept in failed:
                name = ui.plain(app.name, 60)
                title, text = ui.plain(kept["title"], 120), ui.plain(kept["text"], 400)
                again = [look.Pill("Try again", lambda kept=kept: self.pick(kept["file"], kept["folder"]), wary=True)] if kept["file"] and os.path.isfile(kept["file"]) else []
                page.add(Row(self.hub_icon(side, app.key), title if name in title else name, text if name in title else f"{title}. {text}", *again,
                             look.Pill("Forget", lambda side=side, key=app.key: self.forget(side, key), wary=True)))
        mine = sorted((a for a in self.windows if a["offers"][0]["ref"] != "support"), key=lambda a: a["name"].lower())
        page.add(26, self.title("Your programs and games"), 2)
        page.add(self.note("Programs have their place in the Start menu too." if mine else "What you open here stays in this list, and gets its place in the Start menu."), 8)
        page.mine = self.grid(page, mine)
        if shops := self.catalog.by_keys(GAME_SHOPS):
            page.add(26, self.title("Games from Steam and other shops"), 2)
            page.add(self.note("They come through their own shops. To see how a game runs here, type its name in the search above."), 8)
            self.grid(page, shops)

    def hub_icon(self, side, key):
        if key.lower().endswith(tuple(archive.KINDS)):
            return QIcon.fromTheme("application-zip", QIcon.fromTheme("package-x-generic")).pixmap(128, 128)
        if side == "file":   # it is still being read, and nothing is known of it but its name
            return icon_of("windows" if key.lower().endswith((".exe", ".msi")) else "linux")
        try:
            app = (for_windows if side == "windows" else for_linux).App(key)
            return icon_of(side, str(app.icon(app.first) if side == "windows" else app.icon))
        except (Problem, OSError, ValueError, KeyError, TypeError, IndexError):
            return icon_of(side)

    def setup_retry(self, side, key, note):
        """Only retry our own single-file launch, with the original identity check.
        Never take a path, argument or permission from the progress folder."""
        start = self.picked.get((side, key))
        if not start or side != "windows" or note["step"] != "installer" or note["way"] not in ("Wine", "Proton"):
            return None
        if note["time"] < start["wall"] - 2 or time.time() - note["time"] < SLOW_SETUP:
            return None
        return start.get("setup") if len(start.get("setup", ())) == 4 else None

    def hub_now(self):
        """What is starting or running: (side, key, name, sentence, part), the oldest first. Several starts of one app are one line."""
        found, rows = {}, []
        for note in progress.running():
            found.setdefault((note["side"], note["key"]), note)
        for (side, key), note in found.items():
            name, text = progress.words(note)
            if self.setup_retry(side, key, note):
                text = f"No window yet with {note['way']}. Wait for setup, or stop it to try another engine."
            rows.append((side, key, name, text, note["part"]))
            if (side, key) in self.picked:
                self.picked[side, key]["seen"] = True
        fetched = next((job for job in (self.job, *self.queue) if job and job.kind == "windows"), None)
        for (side, key), start in list(self.picked.items()):
            if (side, key) in found:
                continue
            if start["waits"]:   # the store gets what runs it first
                rows.append((side, key, start["name"], progress.words({"name": start["name"], "step": "support"})[1], fetched.percent / 100 if fetched else 0))
            elif start["seen"] or time.monotonic() - start["when"] > PATIENCE or self.hub_gave_up(side, key, start):
                del self.picked[side, key]
            else:
                rows.append((side, key, start["name"], "Getting ready.", None))
        for path, since in self.looking.items():
            if time.monotonic() - since >= SOON:
                rows.append(("file", path, os.path.basename(path), "Looking at it.", None))
        for job in self.unpacking():
            rows.append(("archive", job.file, os.path.basename(job.file), *(("Unpacking it.", job.percent / 100) if job is self.job else ("It waits until the store has finished something else.", None))))
        return rows

    def unpacking(self):
        """The store's jobs that unpack a picked archive, the one that runs first."""
        return [job for job in (self.job, *self.queue) if job and job.kind == "unpack"]

    @staticmethod
    def hub_kept(side, key):
        """When this app's last start came to nothing, if it did and that is still what is known about it."""
        try:
            kept = progress.failure((for_windows if side == "windows" else for_linux).App(key).known)
        except (Problem, OSError):
            return None
        return kept["time"] if kept else None

    def hub_gave_up(self, side, key, start):
        """True if this start has ended already and left a word about it, before the hub saw it run."""
        return (self.hub_kept(side, key) or 0) >= start["wall"] - 2

    @staticmethod
    def hub_failed():
        """The programs whose last start came to nothing: (side, app, what was kept of it), the newest first."""
        found = []
        for side, module in (("windows", for_windows), ("linux", for_linux)):
            try:
                found += [(side, app, kept) for app in module.apps(failed=True) if (kept := progress.failure(app.known))]
            except OSError:
                continue
        return sorted(found, key=lambda entry: -entry[2]["time"])

    def hub_refresh(self):
        """Bring the hub up to date. A line changes where it stands; the page is only built again when a start began or ended."""
        page = self.stack.currentWidget()
        if page is None or page.tab != "Hub" or not self.isVisible() or self.isMinimized():
            return
        if self.hub_timer.interval() < 1000 and time.monotonic() > self.eager:
            self.hub_timer.setInterval(1000)
        now = self.hub_now()
        # One began or ended, or one that did not run the last time runs now: only then are the lists below different too.
        if [row[:2] for row in now] != list(page.rows) or any(self.hub_kept(side, key) != when for side, key, when in page.failed):
            self.redraw_hub()
            return
        for side, key, name, words, part in now:
            page.rows[side, key].say(name, words, part)

    def redraw_hub(self):
        """Build the page again where it stands."""
        old = self.stack.currentWidget()
        if old is not None and old.tab == "Hub":
            at = old.verticalScrollBar().value()
            page = look.Page("Hub")
            self.fill_hub(page)
            page.column.addStretch(1)
            self.stack.addWidget(page)
            self.stack.setCurrentWidget(page)
            self.drop(old)
            self.arrived()
            QTimer.singleShot(0, lambda: page is self.stack.currentWidget() and page.verticalScrollBar().setValue(at))

    # Picking.

    def choose_file(self):
        path, _kind = QFileDialog.getOpenFileName(self, "Choose a program or a game", self.hub_folder(), NAMES)
        if path:
            self.pick(path)

    def choose_folder(self):
        if path := QFileDialog.getExistingDirectory(self, "Choose the folder of a program or a game", self.hub_folder()):
            self.pick(path)

    @staticmethod
    def hub_folder():
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)   # it has another name in other languages
        return downloads if os.path.isdir(downloads) else str(Path.home())

    def native(self, path):
        """What the store itself has for this file: the kind of match (see windows.match), and the apps."""
        kind, _name, found = windows.match(path, self.catalog.rows("SELECT key, name FROM app"), self.picks)
        entry = found if kind == "known" else {}
        return kind, [o for o in self.own() if o["key"] == entry.get("own")] + self.catalog.by_keys(entry.get("use", []) if entry else found)

    @staticmethod
    def called(app, path):
        """What the hub calls a program for Windows until its start says it: its Start menu entry, the name it ran under, or the one its file gives it."""
        if app.known.get("programs") or app.known.get("name"):
            return app.name
        try:
            return for_windows.name_for(app, Path(path))
        except (OSError, ValueError):   # the file went away meanwhile: its start says so
            return os.path.basename(path)

    def plan(self, path, guard=None):
        """What to do with a picked file. ("run", side, key, name, words) starts it without a question, ("client", folder) opens a client's
        workspace, and ("unpack",) is for an archive. ("ask",) is for all that a person has to decide or do first, which the page for an opened
        file puts into words: the store has the app itself, a package wants the password, a game is protected against cheating, files that it
        needs lie where it may not look, it says that it is a newer version of an app that is here. guard: what Gaming said about it, if it was asked already."""
        packed = archive.is_one(path)
        if (packed or ways_to_run.look(path) or path.lower().endswith(ENDINGS)) and (of := ways_to_run.client(path)):
            return "client", of
        if packed:
            return ("unpack",)
        if facts := linux_file.look(path):
            if facts.get("run") != "appimage" or "stop" in facts:
                return ("ask",)
            key = for_linux.key_of(path)   # before it is read, so that a file that is exchanged later is refused
            app = for_linux.App(key)
            if not app.known.get("worked"):
                kind, apps = self.native(path)
                if kind == "known" or kind == "same" and apps or app.known.get("missing"):
                    return ("ask",)
            return "run", "linux", key, app.known.get("name") or for_linux.name_of(path), ["open", "--key", key, "--with-my-files" if app.known.get("everything") else "--apart", path]
        facts = windows_file.look(path)
        if not facts or "stop" in facts:
            return ("ask",)
        key, part = windows_file.key(path), windows_file.beside(path)
        app, old, sees = for_windows.of_file(path), for_windows.older(path), self.sees(path, part)
        if app.known.get("programs"):   # it is installed: its program opens, and not its installer once more
            return "run", "windows", app.key, app.name, ["start", app.key, str(app.first)]
        name, picked = self.called(app, path), sees if "--from" in sees else []
        if app.known.get("worked"):   # it sees as much as the last time, or all of the folder that it was picked with now
            return ("run", "windows", app.key, name, ["open", "--key", key, *picked, path]) if picked or for_windows.opens_at_once(path) else ("ask",)
        kind, apps = self.native(path)
        lacks = app.known.get("missing") and not (picked and (progress.failure(app.known) or {}).get("folder") != picked[1])   # now it sees more than when it failed
        if kind == "known" or kind == "same" and apps or lacks or (self.guarded(path) if guard is None else guard):
            return ("ask",)
        if part and not sees:
            return ("ask",)
        if old:   # it calls itself like an app that is here. Any file can, and as an update it would get all that the app keeps
            return ("ask",)
        return "run", "windows", app.key, name, ["open", "--key", key, *sees, path]

    def sees(self, path, part):
        """What a program for Windows is to see besides itself, as words for the command. If it was picked with a folder, that is all of it, wherever in there
        the program lies: many games keep their program some folders deeper than its data, and who picks a folder has said that they belong together.
        Else it is its own folder, if part of it lies there and nothing but it does."""
        if (folder := self.folders.get(path)) and (folder := for_windows.picked_with(path, folder)):
            return ["--from", str(folder)]
        return ["--with-folder"] if part and for_windows.may_show_folder(path) else []

    def pick(self, path, folder=""):
        """The user chose this file or folder in the hub: open it, with a question only where there has to be one. folder: the one that the file was found in."""
        path = os.path.abspath(path)
        if os.path.isdir(path):
            self.pick_folder(path)
        elif path not in self.looking:   # a second click while it is being read changes nothing
            self.looking[path], self.folders[path] = time.monotonic(), folder
            threading.Thread(target=self.hub_read, args=(path,), daemon=True).start()
            QTimer.singleShot(int(SOON * 1000) + 20, lambda: path in self.looking and self.hub_front())

    def hub_read(self, path):
        """In a thread of its own: what takes time with a large file or with a game. All of the file is read for its key, and Gaming is
        asked about a program for Windows that never ran here. The key is kept (windows_file.key), so plan() finds it without reading again."""
        guard = None
        try:
            if (ways_to_run.look(path) or path.lower().endswith(ENDINGS)) and ways_to_run.client(path):
                pass   # it opens in the client's workspace, and nothing of it is read here
            elif linux_file.look(path).get("run") == "appimage":
                for_linux.key_of(path)
            elif (facts := windows_file.look(path)) and "stop" not in facts:
                known = for_windows.of_file(path).known
                if not (known.get("programs") or known.get("worked")):
                    guard = self.guarded(path)
        except (Problem, OSError, ValueError):
            pass
        finally:   # whatever went wrong: the window hears that the reading is over, and says it in its own words
            with contextlib.suppress(RuntimeError):   # the window was closed meanwhile
                self.reader.done.emit(path, guard)

    def hub_looked(self, path, guard):
        """Back in the window: the picked file is read, and what to do with it takes no time now."""
        if self.looking.pop(path, None) is None:   # the user stopped it meanwhile
            return
        try:
            plan = self.plan(path, guard)
        except (Problem, OSError, ValueError):
            plan = ("ask",)
        if plan[0] != "run":
            self.hub_refresh()   # the line that said "Looking at it" goes; a start brings its own
        if plan[0] == "client":
            self.open_client(plan[1])
        elif plan[0] == "run":
            self.hub_run(*plan[1:])
        elif plan[0] == "unpack":
            self.hub_unpack(path)
        elif ways_to_run.look(path) or path.lower().endswith((*ENDINGS, *OTHERS)) or self.openers(path):
            self.open_installer(path)
        else:
            self.notice.say("This is not a program", "Valcon opens it with the app for files of its kind.", "Open it", self.opener(path))

    def opener(self, path):
        return self.again(lambda: QProcess.startDetached("/usr/bin/valcon-open", [path]))

    def hub_unpack(self, path):
        """Unpack an archive into a folder, as a job of the store. Then it is as if that folder had been picked."""
        if not any(job.file == path for job in self.unpacking()):
            job = store().Job([*store().UNPACK, path], "unpack", then=self.hub_unpacked)
            job.file = path
            self.start(job)
        self.hub_front()

    def hub_unpacked(self, job):
        """A picked archive is unpacked, or can't be."""
        self.hub_refresh()
        if job.stopping:   # also if it was just complete then
            return
        if self.leaving:   # the window was closed meanwhile. It comes back, or what is in the archive would not open
            self.come("hub")
        if folder := job.answer.get("folder"):
            if job.answer.get("new"):
                self.notice.say(f"“{ui.plain(os.path.basename(folder), 60)}” is unpacked", f"Its files are in “{ui.plain(os.path.basename(os.path.dirname(folder)), 60)}”. The archive isn't needed any more.")
            self.pick_folder(folder)
        elif error := job.answer.get("error"):
            self.notice.say(job.answer.get("title", "It can't be unpacked"), ui.plain(error, 220), "Open it", self.opener(job.file), stay=True)

    def hub_run(self, side, key, name, words):
        """Start what was picked, and show it in the hub. A program for Windows waits until the store has fetched what runs it."""
        if self.file_copy(side, key, words):
            return
        waits = side == "windows" and not support.ready()
        self.picked[side, key] = {"name": ui.plain(name, 60), "when": time.monotonic(), "wall": time.time(), "seen": False, "waits": list(words) if waits else None}
        # Record the candidate separately from the narrow setup-retry command.
        # Linux AppImages and Windows installers with folder options can also
        # race an installation from the other ecosystem.
        if words and words[0] == "open" and "--update" not in words:
            self.picked[side, key]["candidate"] = words[-1]
        if side == "windows" and len(words) in (4, 5) and list(words[:3]) == ["open", "--key", key] and (len(words) == 4 or words[3] == "--quiet-msi"):
            self.picked[side, key]["setup"] = tuple(words)
        self.hub_front()
        if waits:
            job = next((job for job in (self.job, *self.queue) if job and job.kind == "windows"), None)
            if job is None:
                job = store().Job([*command("windows"), "add"], "windows")
                self.start(job)
            if not getattr(job, "hub", False):   # whoever asked for it: the hub hears of its end
                job.hub, before = True, job.then
                job.then = lambda job: (before and before(job), self.hub_supported(job))
        else:
            self.hub_launch(side, key, words)
        self.hub_front()

    def hub_front(self):
        """Bring the hub to the front and up to date, and let it look often for a while: something has just begun."""
        self.eager = time.monotonic() + EAGER
        if self.place() != "Hub":
            self.show_tab("Hub")
        self.hub_watch()
        self.hub_refresh()

    def hub_launch(self, side, key, words):
        started, _pid = QProcess.startDetached(*self.apart(*command(side), *words))
        if not started:
            start = self.picked.pop((side, key))
            self.notice.say(f"{start['name']} could not start", "Matjon could not start the launcher.", "Try again",
                            self.again(lambda: self.hub_run(side, key, start["name"], words)), stay=True)

    def hub_supported(self, job):
        """Windows support is here, or could not be fetched: start what waited for it, or say why not."""
        waited = [(key, start) for (side, key), start in self.picked.items() if side == "windows" and start["waits"]]
        self.read_installed()
        if self.notice.words == "Getting Windows support":   # said while another page was in front
            self.notice.leave()
        for key, start in waited:
            words, start["waits"] = start["waits"], None
            if job.answer.get("done"):
                # Runtime retrieval can take minutes. A matching native
                # package may have been installed in the meantime, even outside
                # Matjon. Recheck before running the queued installer.
                if self.file_copy("windows", key, words):
                    self.picked.pop(("windows", key), None)
                    continue
                start["when"], start["wall"] = time.monotonic(), time.time()
                self.hub_launch("windows", key, words)
            else:
                del self.picked["windows", key]
                if job.answer.get("error"):
                    self.notice.say("Windows support couldn't be fetched", ui.plain(job.answer["error"], 220), "Try again",
                                    self.again(lambda key=key, start=start, words=words: self.hub_run("windows", key, start["name"], words)), stay=True)
        self.eager = time.monotonic() + EAGER
        self.hub_watch()
        self.hub_refresh()

    def open_client(self, folder):
        QProcess.startDetached("/usr/bin/valcon-client", [str(folder)])
        self.notice.say(f"It belongs to the client {ui.plain(folder.name, 40)}", "It opens in the client's workspace, apart from your files and other clients.")

    def pick_folder(self, folder):
        """A folder was picked: if one program in it is the likely one, that opens. It is the only one, or the only one that is called like the
        folder. Else the user says which, as in a folder like Downloads, where all kinds of files lie."""
        if of := ways_to_run.client(folder):
            self.open_client(of)
            return
        own = for_windows.may_show(Path(folder).resolve())
        found = programs_in(folder, own) or programs_in(folder, own, DEEPER)
        if not found:
            self.notice.say("No program in this folder", "Programs for Windows end in .exe or .msi, and those for Linux in .AppImage.")
            return
        nearest = [path for depth, path in found if not own or depth == found[0][0]]
        if own and len(nearest) > 1 and len(named := named_like(nearest, folder)) == 1:
            nearest = named
        if len(nearest) == 1:
            self.pick(nearest[0], folder)
        else:
            self.show_choice(folder, [path for _depth, path in found])

    def show_choice(self, folder, paths):
        page = look.Page("choice")
        page.add(self.way_back(), 10, self.title(f"“{ui.plain(os.path.basename(folder), 60)}”", large=True), 4,
                 self.note("This folder has more than one program. Choose the one to open."), 12)
        for path in paths:
            inside = os.path.dirname(os.path.relpath(path, folder))
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
            words = f"{'In “' + inside + '”, ' if inside else ''}{f'{size / 1e6:.0f} MB' if size >= 1e6 else f'{max(1, size // 1000)} KB'}"
            page.add(Row(icon_of("windows" if path.lower().endswith((".exe", ".msi")) else "linux"), os.path.basename(path), words,
                         look.Pill("Open", lambda path=path: self.pick(path, folder))))
        page.column.addStretch(1)
        self.show_page(page, keep=True)

    # What a line's buttons do.

    def stop_start(self, side, key):
        """End a start, whatever it is doing. Its line goes when it has ended."""
        page, name = self.stack.currentWidget(), ""
        if page is not None and (row := getattr(page, "rows", {}).get((side, key))):
            name = row.name
            row.pills[0].say("Stopping", enabled=False)
        if side == "file":   # it is only being read, and what the reading finds is not used
            self.looking.pop(key, None)
            self.hub_refresh()
            return
        if side == "archive":
            for job in self.unpacking():
                if job.file == key:
                    self.stop(job)
            self.hub_refresh()
            return
        if self.picked.get((side, key), {}).get("waits"):   # nothing of it runs yet, and nothing will
            del self.picked[side, key]
            self.hub_refresh()
            return

        start = self.picked.get((side, key))
        notes = [n for n in progress.running() if (n["side"], n["key"]) == (side, key)] if side == "windows" and start else []
        retry = self.setup_retry(side, key, notes[0]) if len(notes) == 1 else None

        def done(code):
            if self.picked.get((side, key)) is not start:
                return
            self.picked.pop((side, key), None)
            self.hub_refresh()
            if any((note["side"], note["key"]) == (side, key) for note in progress.running()):
                self.notice.say(f"{name or 'It'} does not end", "Try again in a moment.")
            elif retry and not code:
                other = "Wine" if notes[0]["way"] == "Proton" else "Proton"
                size = f" This downloads {support.PROTON_MB} MB." if other == "Proton" and not support.ready(proton=True) else ""
                order = ["open", "--with", other.lower(), *retry[1:]]

                def switch():
                    if (side, key) not in self.picked and not any((n["side"], n["key"]) == (side, key) for n in progress.running()):
                        self.hub_run(side, key, start["name"], order)
                self.notice.say(f"{start['name']} stopped", f"Try {other} and keep it for this app if it works.{size}",
                                f"Try {other}", self.again(switch), stay=True)
        self.hub_ask(side, ["stop", key], done)

    def hub_ask(self, side, words, done):
        """Let the one that runs programs of this side do something small, and go on when it has."""
        job, argv = QProcess(self), command(side)
        ended = []

        def end(code):
            if not ended:   # a program that could not start says so twice
                ended.append(code)
                job.deleteLater()
                done(code)
        job.finished.connect(lambda code, _how: end(code))
        job.errorOccurred.connect(lambda error: error == QProcess.ProcessError.FailedToStart and end(1))
        job.start(argv[0], [*argv[1:], *words])

    def forget(self, side, key):
        """Take a program off the list of those that did not run. One that never ran is deleted with it, which can take a moment."""
        def done(code):
            if code:
                self.notice.say("It is still there", "It is open, or just starting. Close it first.")
            self.read_installed()
            self.redraw_hub()
        self.hub_ask(side, ["forget", key], done)

    # Dropping a file on the window.

    @staticmethod
    def dropped(event):
        """The files or folders of this computer that are being dragged."""
        data = event.mimeData()
        return [url.toLocalFile() for url in data.urls() if url.isLocalFile()] if data.hasUrls() else []

    def dragEnterEvent(self, event):
        if self.dropped(event):
            event.acceptProposedAction()
            if drop := getattr(self.stack.currentWidget(), "drop", None):
                drop.light(True)

    def dragLeaveEvent(self, _event):
        if drop := getattr(self.stack.currentWidget(), "drop", None):
            drop.light(False)

    def dropEvent(self, event):
        paths = self.dropped(event)
        self.dragLeaveEvent(event)
        if len(paths) == 1:
            event.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.pick(paths[0]))   # after the drop is over: the program that it came from waits for that
        elif paths:
            self.notice.say("One at a time", "Drop one program, or one folder.")
