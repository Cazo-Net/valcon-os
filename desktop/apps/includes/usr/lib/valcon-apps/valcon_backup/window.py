"""The window: choose a place and a passphrase once, then see the last backup and bring files back."""
import collections
import contextlib
import datetime
import os
import secrets
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QLocale, QPoint, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QHeaderView, QLineEdit,
                               QListWidgetItem, QMainWindow, QMenu, QProgressBar, QSpinBox, QSplitter, QStackedWidget,
                               QTreeWidget, QTreeWidgetItem)

from valcon_apps import ui
from valcon_apps.ui import box, button, label, surface

from . import borg, places, restore, settings
from .settings import HOME

BY_UUID = "/dev/disk/by-uuid"
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"   # without those that look alike
FOUND = 500        # results that a search shows
TEST = 90 * 24 * settings.HOUR   # after this time without a test, the window suggests one
WHEN = (("day", "Every day"), ("week", "Every week"), ("hand", "Only when I start it"))
DATA = Qt.ItemDataRole.UserRole


class Job(QThread):
    """Runs work() away from the window."""
    ended = Signal(object, object)   # result, error
    moved = Signal(object)           # a progress message from Borg

    def __init__(self, work):
        super().__init__()
        self.work, self.repo = work, None

    def open(self, address, secret):
        self.repo = borg.Repo(address, secret)
        return self.repo

    def run(self):
        try:
            result, error = self.work(self), None
        except (borg.BorgError, borg.Stopped, places.PlaceError, OSError, ValueError) as e:
            result, error = None, e
        self.ended.emit(result, error)


say = surface.reason


def size(n):
    return QLocale().formattedDataSize(int(n), 1, QLocale.DataSizeFormat.DataSizeTraditionalFormat)


def date(when, start=False):
    """today at 14:30, yesterday at 9:05, or on a date. With start it begins a line."""
    d = datetime.datetime.fromtimestamp(when) if isinstance(when, (int, float)) else datetime.datetime.fromisoformat(when)
    day = {0: "today", 1: "yesterday"}.get((datetime.date.today() - d.date()).days)
    if start and day:
        day = day.capitalize()
    if not day:
        day = ("" if start else "on ") + QLocale().toString(d.date(), "d MMMM" if d.year == datetime.date.today().year else "d MMM yyyy")
    return f"{day} at {QLocale().toString(d.time(), QLocale.FormatType.ShortFormat)}"


def short(path):
    """A folder the way people call it."""
    p = Path(path)
    return "Home folder" if p == HOME else f"~/{p.relative_to(HOME)}" if p.is_relative_to(HOME) else str(p)


def suggestion():
    return "-".join("".join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(4))


def secret_field():
    f = QLineEdit()
    f.setEchoMode(QLineEdit.EchoMode.Password)
    return f


def in_middle(*parts, width=600):
    inside = ui.page(*parts, gap=12)
    inside.setFixedWidth(width)
    return ui.Scroll(ui.page(1, box(1, inside, 1, across=True), 2, margins=24))


class Window(ui.ThemeWatch, QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1040, 720)
        self.job, self.target, self.secret, self.busy, self.closing = None, None, None, False, False
        self.config = settings.config()
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        for p in (self.make_place(), self.make_secret(), self.make_overview(), self.make_restore()):
            self.pages.addWidget(p)
        for folder in (settings.RUN, settings.STATE):
            with contextlib.suppress(OSError):   # a full disk. The window still opens, because it is the way to old files
                folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # The worker writes files, and disks appear in a folder, so nothing here asks again and again
        self.watch = QFileSystemWatcher([p for p in (str(settings.RUN), str(settings.STATE), BY_UUID, "/dev/disk") if os.path.isdir(p)], self)
        self.watch.directoryChanged.connect(self.on_change)
        self.disk_timer = QTimer(self, singleShot=True, interval=700)
        self.disk_timer.timeout.connect(self.on_disks)
        self.start_timer = QTimer(self, singleShot=True, interval=5000)
        self.start_timer.timeout.connect(self.check_start)
        self.show_overview() if self.config else self.show_place()

    # Work in the background

    def start(self, work, ended, moved=None):
        """Run work(job). ended(result, error) follows. One job at a time."""
        if self.job:
            return
        self.job = job = Job(work)

        def done(result, error):
            job.wait()
            self.job = None
            if self.closing:
                self.close()
            else:
                ended(result, error)
        job.ended.connect(done)
        if moved:
            job.moved.connect(moved)
        job.start()

    def closeEvent(self, event):
        """A backup goes on without the window. A restore belongs to it, so it stops first."""
        if self.job:
            self.closing = True
            if self.job.repo:
                self.job.repo.stop()
            self.hide()
            event.ignore()
        else:
            event.accept()
            QApplication.instance().quit()

    def on_change(self, folder):
        if folder.startswith("/dev"):
            if folder != BY_UUID and os.path.isdir(BY_UUID):
                self.watch.addPath(BY_UUID)
            self.disk_timer.start()
        elif self.pages.currentIndex() == 2:
            self.refresh()

    def on_disks(self):
        """A disk came or went."""
        if self.pages.currentIndex() == 0:
            self.list_disks()
        elif self.pages.currentIndex() == 3 and not self.archives.count() and not self.job:
            self.show_restore()

    # Step 1: where

    def make_place(self):
        self.places = ui.rows("Places for the backups", large=True)
        self.places.itemSelectionChanged.connect(self.choose_place)
        self.places.itemActivated.connect(lambda _item: self.check_place())
        self.server, self.folder, self.port = QLineEdit(), QLineEdit("valcon-backup"), QSpinBox()
        self.allow_button = button("Allow this computer", self.allow, "network-server")
        self.server.setPlaceholderText("anna@backup.example.org")
        self.port.setRange(1, 65535)
        self.port.setValue(22)
        form = QFormLayout()
        form.setSpacing(8)
        for name, field in (("Name and address:", self.server), ("Port:", self.port), ("Folder on it:", self.folder)):
            form.addRow(name, field)
        self.server_card = ui.page(
            label("Your server", "heading"),
            label("It needs SSH and BorgBackup, version 1.2 or newer. On Debian: apt install borgbackup", muted=True), form,
            label("The first time, allow this computer: a terminal shows the server's key and asks for its password once.", muted=True),
            box(self.allow_button, 1, across=True))
        self.place_note = label("", muted=True, select=True)
        self.place_button = button("Continue", self.check_place, main=True)
        self.place_back = button("Back", self.show_overview)
        where = ui.Card(label("Where do you want to keep them?", "heading"), self.places, self.server_card, self.place_note, 1,
                        box(self.place_back, 1, self.place_button, across=True), gap=10)
        return ui.Opening("stack", "Keep a safe copy of your files", "On your own disk or server, encrypted before anything leaves this computer.",
                          ui.Sides(where, ui.points(("lock", "Only you can read it", "Neither Valcon nor the owner of the server can open a backup."),
                                                    ("history", "Go back in time", "Get one file or all of them back, from any backup."),
                                                    ("calendar", "It runs by itself", "Every day or every week, or only when you start it."))))

    def show_place(self):
        self.setWindowTitle(ui.names.name("backup"))
        self.place_back.setVisible(bool(self.config))
        self.server_card.hide()
        now = self.config.get("target", {})
        if now.get("kind") == "server" and not self.server.text():
            self.server.setText(f"{now['user']}@{now['host']}")
            self.port.setValue(now["port"])
            self.folder.setText(now["folder"])
        self.pages.setCurrentIndex(0)
        self.list_disks()
        self.places.setFocus()

    def list_disks(self):
        if self.pages.currentIndex() != 0 or self.job:
            return
        chosen = self.places.currentItem().data(DATA) if self.places.currentItem() else None
        self.places.blockSignals(True)
        self.places.clear()
        found = places.disks()
        for v in found:
            t = places.disk_target(v)
            kind = ui.plain(v["model"]) if v["model"] and v["model"] != t["name"] else "USB disk" if v["tran"] == "usb" else "Disk"
            free = f"  ·  {size(v['fsavail'])} free" if v.get("fsavail") else ""
            self.add_place("device-usb" if v["tran"] == "usb" else "device-floppy", t["name"], f"{kind}, {size(v['size'])}{free}", t)
        self.add_place("server-2", "My own server", "Over SSH, with BorgBackup on it", "server")
        for i in range(self.places.count()):
            if self.places.item(i).data(DATA) == chosen:
                self.places.setCurrentRow(i)
        self.places.blockSignals(False)
        self.places.setFixedHeight(min(5, self.places.count()) * (self.places.sizeHintForRow(0) + 2) + 4)
        self.place_note.setText("" if found else "Connect a USB disk, and it appears here.")
        self.choose_place()

    def add_place(self, icon, name, note, data):
        self.places.addItem(ui.row(name, note, icon, data))

    def choose_place(self):
        item = self.places.currentItem()
        self.server_card.setVisible(bool(item) and item.data(DATA) == "server")
        self.place_button.setEnabled(bool(item))

    def typed_server(self):
        return places.server_target(self.server.text(), self.port.value(), self.folder.text())

    def allow(self):
        try:
            command = places.connect_command(self.typed_server())
            subprocess.Popen(["konsole", "--hold", "-e", *command], start_new_session=True)
        except (places.PlaceError, OSError) as e:
            self.place_note.setText(say(e))

    def check_place(self):
        item = self.places.currentItem()
        if self.job or not item:
            return
        if item.data(DATA) == "server" and not self.server.text().strip():
            item.setSelected(True)   # the keyboard can open it without choosing it
            self.server.setFocus()
            return
        try:
            target = self.typed_server() if item.data(DATA) == "server" else item.data(DATA)
        except places.PlaceError as e:
            self.place_note.setText(str(e))
            return

        def work(job):
            with places.ready(target) as address:
                return job.open(address, "").exists()

        def ended(exists, error):
            self.place_note.setText(say(error) if error else "")
            if not error:
                self.target = target
                self.show_secret(exists)
            elif getattr(error, "kind", "") == borg.NOT_ALLOWED and self.place_button.hasFocus():
                self.allow_button.setFocus()
        self.place_note.setText("Looking…")   # the button stays as it is, because the keyboard would lose its place
        self.start(work, ended)

    # Step 2: the passphrase

    def make_secret(self):
        self.secret_title, self.secret_text = label("", "title"), label("", muted=True)
        self.first, self.second = secret_field(), secret_field()
        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("Passphrase:", self.first)
        form.addRow("Again:", self.second)
        self.second_label = form.labelForField(self.second)
        self.suggest_button = button("Suggest one", self.suggest, "view-refresh")
        self.warning = ui.Card(label("Nobody can recover a lost passphrase", "heading"),
                               label("Without it, every backup is lost. Neither Valcon nor CAZO can open it. If this computer breaks, you need the "
                                     "passphrase to get your files back, so write it down or keep it in a password manager on another device."))
        self.kept = QCheckBox("I also keep it outside this computer")
        self.warning.layout().addWidget(self.kept)
        self.automatic = QCheckBox("Back up by itself every day")
        self.automatic.setChecked(True)
        self.secret_note = label("")
        self.secret_button = button("", self.set_up, main=True)
        for f in (self.first, self.second):
            f.returnPressed.connect(self.set_up)
        page = in_middle(self.secret_title, self.secret_text, ui.Card(form, box(1, self.suggest_button, across=True)), self.warning, self.automatic,
                         label("For this, the passphrase is kept in your home folder. Only your account can read it there, and whoever takes the disk "
                               "of a computer that is not encrypted.", "note"),
                         self.secret_note, box(button("Back", self.show_place), 1, self.secret_button, across=True))
        QShortcut(QKeySequence(Qt.Key.Key_Escape), page, lambda: self.job or self.show_place(), context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return page

    def show_secret(self, exists):
        self.exists, self.made = exists, False   # made: the backup was started here, and only saving the choice failed
        where = ui.plain(places.name(self.target))
        self.secret_title.setText("Open your backup" if exists else "Choose a passphrase")
        self.secret_text.setText(
            f"There is already a backup on {where}. Enter its passphrase to restore files from it and to go on using it." if exists else
            f"It encrypts everything that goes to {where}. Use at least 12 characters. Four or more unrelated words work well.")
        self.secret_button.setText("Open backup" if exists else "Start first backup")
        for w in (self.second, self.second_label, self.suggest_button, self.warning):
            w.setVisible(not exists)
        for f in (self.first, self.second):
            f.clear()
            f.setEchoMode(QLineEdit.EchoMode.Password)
        self.kept.setChecked(False)
        self.secret_note.setText("")
        self.pages.setCurrentIndex(1)
        self.first.setFocus()

    def suggest(self):
        self.first.setEchoMode(QLineEdit.EchoMode.Normal)
        self.first.setText(suggestion())
        self.second.clear()
        self.second.setFocus()
        self.secret_note.setText("Write it down now, then type it again.")

    def set_up(self):
        secret, target, exists = self.first.text(), self.target, self.exists
        problem = "" if secret else "Enter the passphrase."
        if not exists and not problem:
            from valcon_vault import store
            try:
                store.check_password(secret)   # the same rule as for vaults
            except store.VaultError as e:
                problem = str(e).replace("password", "passphrase")
            if not problem and secret != self.second.text():
                problem = "The two passphrases are not the same."
            if not problem and not self.kept.isChecked():
                problem = "Confirm that you keep the passphrase in another place."
        if self.job:
            return
        if problem:
            self.secret_note.setText(problem)
            return
        when = "day" if self.automatic.isChecked() else "hand"

        def work(job):
            with places.ready(target) as address:
                repo = job.open(address, secret)
                if not exists and not self.made:
                    repo.create_repository()
                repo.check_access()
                return repo.archives() if exists else []

        def ended(found, error):
            if error:
                self.secret_note.setText(say(error))
                return
            self.made = True
            # Another place starts from the beginning, but what is copied stays as it was chosen
            chosen = {k: self.config[k] for k in ("folders", "leave_out") if k in self.config}
            config, before = settings.new_config(target, when) | chosen, settings.passphrase()
            history, aside = settings.STATE / "state.json", settings.STATE / "state.json.before"
            try:
                aside.unlink(missing_ok=True)   # one that a power cut left
                settings.keep_passphrase(secret if when != "hand" else None)
                with contextlib.suppress(FileNotFoundError):
                    history.replace(aside)
                if found:
                    settings.update_state(found=len(found), newest=found[0]["time"])
                settings.save_config(config)   # last: with it, the backup is set up
            except OSError as e:
                with contextlib.suppress(OSError):
                    settings.keep_passphrase(before)   # it belongs to the place that is still set
                with contextlib.suppress(OSError):
                    aside.replace(history)   # needs no room on the disk
                self.secret_note.setText(f"Your choice could not be saved on this computer: {say(e)}. Make room, then try again.")
                return
            with contextlib.suppress(OSError):
                aside.unlink(missing_ok=True)
            self.config, self.secret = config, secret
            for f in (self.first, self.second):
                f.clear()
            self.schedule()
            self.show_overview()
            if not exists:
                self.ask_worker("backup")
        self.secret_note.setText("Opening…" if exists else "Preparing…")
        self.start(work, ended)

    def schedule(self):
        try:
            done = settings.schedule(self.config)
        except OSError:
            done = False
        if not done:
            ui.tell(self, "Backups cannot start by themselves", "The schedule could not be set. You can still start each backup here.")

    # The overview

    def make_overview(self):
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.backup_button = surface.Button("Back up now", lambda: self.ask_worker("backup"), "download", main=True)
        self.stop_button = surface.Button("Stop", self.stop_worker)
        self.restore_button = surface.Button("Restore files", self.show_restore, "history")
        more = QMenu(self)
        self.test_action = more.addAction(QIcon.fromTheme("dialog-ok-apply"), "Test the newest backup", lambda: self.ask_worker("test"))
        self.key_action = more.addAction(QIcon.fromTheme("document-save"), "Save a copy of the key", self.save_key)
        self.other_action = more.addAction(QIcon.fromTheme("drive-removable-media"), "Use another disk or server", self.show_place)
        self.more = surface.Button("More", lambda: more.popup(self.more.mapToGlobal(QPoint(0, self.more.height() + 4))), "dots")
        self.problem = label("", select=True)
        self.problem.setSizePolicy(self.problem.sizePolicy().Policy.Expanding, self.problem.sizePolicy().Policy.Preferred)
        self.problem_button = surface.Button("Show", self.show_warnings)
        self.problem_card = ui.Card(box(self.problem, self.problem_button, across=True))
        self.folders, self.leave_out = box(gap=4), box(gap=4)
        self.when = surface.Segments(WHEN, 26)
        self.when.chosen.connect(self.change_when)
        self.when.setAccessibleName("When")
        self.when_note = label("", "note")
        page = ui.Opening(
            "stack", " ", " ", self.problem_card,
            ui.Card(box(label("When", "heading"), 1, self.when, across=True), self.when_note),
            ui.Sides(
                ui.Card(label("What is copied", "heading"), self.folders, 1,
                        box(surface.Button("Add folder", lambda: self.add_folder("folders"), "plus"), 1, across=True)),
                ui.Card(label("What is left out", "heading"), self.leave_out,
                        label("Caches, the trash and apps from the store are always left out.", "note"), 1,
                        box(surface.Button("Leave out a folder", lambda: self.add_folder("leave_out"), "minus"), 1, across=True)),
                shares=(1, 1)),
            actions=[self.backup_button, self.stop_button, self.restore_button, self.more], wide=940)
        self.status, self.detail = page.title, page.note
        page.speech.layout().insertWidget(3, self.progress)     # between the words and the buttons
        return page

    def show_overview(self):
        self.setWindowTitle(ui.names.name("backup"))
        self.pages.setCurrentIndex(2)
        self.show_choices()
        self.refresh()
        self.backup_button.setFocus()

    def refresh(self):
        s, now, asked = settings.state(), settings.read(settings.RUN / "progress"), settings.asked()
        was, self.busy = self.busy, asked or bool(now) and settings.running()
        where = ui.plain(places.name(self.config["target"]))
        for w in (self.progress, self.stop_button):
            w.setVisible(self.busy)
        for w in (self.backup_button, self.restore_button):
            w.setVisible(not self.busy)
        if was != self.busy and self.more.hasFocus():     # it got the keyboard when the button beside it went away
            (self.stop_button if self.busy else self.backup_button).setFocus()
        for a in (self.test_action, self.key_action, self.other_action):
            a.setEnabled(not self.busy)
        if self.busy:
            doing, done, total = now.get("doing"), now.get("bytes", 0), now.get("of", 0)
            self.status.setText({"backup": "Backing up", "test": "Testing the newest backup", "tidy": "Removing old backups"}.get(doing, "Starting"))
            read = f"{size(done)} read" + (f", {now['files']:n} files" if now.get("files") else "") + ". " if done else ""
            self.detail.setText(f"{read}You can close this window, it goes on. Keep {where} connected.")
            self.progress.setRange(0, 1000 if total and done else 0)
            self.progress.setValue(min(1000, int(1000 * done / total)) if total else 0)
        else:
            last, changed, found = s.get("last"), s.get("changed", 0), s.get("found", 0)
            self.status.setText(f"Backed up {date(last)}" if last else "No backup from this computer yet" if found else "No backup yet")
            text = [f"{size(s['bytes'])} in {s['files']:n} files, encrypted on {where}." if last else f"It goes to {where}, encrypted."]
            if changed:
                text.append(f"{changed:n} files changed meanwhile. The next backup copies them again." if changed > 1 else
                            "One file changed meanwhile. The next backup copies it again.")
            if found and not last:
                text = [f"There {f'are {found:n} backups' if found > 1 else 'is one backup'} on {where}. The newest was made {date(s['newest'])}."]
            if s.get("tested") and not s.get("test_error"):
                text.append(f"Tested {date(s['tested'])}.")
            if last and time.time() - s.get("tested", 0) > TEST:
                text.append("Test it now and then: More, Test the newest backup.")
            if s.get("waiting"):
                disk = self.config["target"]["kind"] == "disk"
                text.append(f"A new one is due. Connect {where}." if disk else "A new one is due, but the server did not answer.")
            self.detail.setText(" ".join(text))
        n = s.get("warned", 0)
        problem = s.get("error", "")
        if s.get("test_error"):
            problem = f"The test found a problem. {s['test_error']} {borg.ADVICE}"
        self.problem.setText(ui.plain(problem, 600) or f"{n:n} file{'s' if n > 1 else ''} or folder{'s' if n > 1 else ''} could not be copied.")
        self.problem_card.setVisible(not self.busy and bool(problem or n))
        self.problem_button.setVisible(not problem and bool(n))

    def show_warnings(self):
        s = settings.state()
        d = QDialog(self)
        d.setWindowTitle("Not copied by the last backup")
        d.resize(720, 420)
        found = ui.rows("Files that were not copied")
        for text in s.get("warnings", []):
            path, _, why = text.partition(": ")
            item = QListWidgetItem(QIcon.fromTheme("text-x-generic"), ui.plain(path))
            ui.describe(item, ui.plain(why))
            item.setToolTip("")
            found.addItem(item)
        d.setLayout(box(label("Everything else was copied. Files that need administrator rights cannot be read by this backup.", muted=True), found,
                        box(1, button("Close", d.accept, main=True), across=True), margins=16))
        d.exec()

    def show_choices(self):
        for key, layout, empty in (("folders", self.folders, ""), ("leave_out", self.leave_out, "Nothing else")):
            ui.clear(layout)
            for path in self.config[key]:
                b = button("", lambda key=key, path=path: self.drop_folder(key, path), "edit-delete-remove",
                           tip=f"Remove {ui.plain(short(path))} from this list")
                b.setVisible(key != "folders" or len(self.config[key]) > 1)
                layout.addLayout(box(label(ui.plain(short(path)), wrap=False), 1, b, across=True))
            if not self.config[key] and empty:
                layout.addWidget(label(empty, muted=True))
        self.when.show_value(self.config["when"])
        disk = self.config["target"]["kind"] == "disk"
        self.when_note.setText("You start each backup here. This computer does not keep the passphrase." if self.config["when"] == "hand" else
                               "Between backups nothing runs. " + ("If the disk is not connected, the backup starts when you connect it."
                                                                   if disk else "If the server cannot be reached, it is tried again later."))

    def add_folder(self, key):
        folder = QFileDialog.getExistingDirectory(self, "Add folder" if key == "folders" else "Leave out a folder", str(HOME))
        if folder and folder not in self.config[key]:
            self.change(**{key: [*self.config[key], folder]})

    def drop_folder(self, key, path):
        self.change(**{key: [p for p in self.config[key] if p != path]})

    def change(self, **what):
        """Save a change to the choices, and show them. Returns whether it worked."""
        try:
            settings.save_config(self.config | what)
        except OSError as e:
            ui.tell(self, "That could not be saved", f"{say(e)}.")
            return False
        else:
            self.config |= what
            return True
        finally:
            self.show_choices()

    def with_secret(self, then):
        """Call then once the passphrase is known. The user is asked if this computer does not keep it."""
        self.secret = self.secret or settings.passphrase()
        if self.secret:
            then()
            return
        d = QDialog(self)
        d.setWindowTitle(ui.names.name("backup"))
        field, note = secret_field(), label("")
        go = button("Continue", lambda: check(), main=True)

        def check():
            text, target = field.text(), self.config["target"]
            if not text or self.job:
                return

            def work(job):
                with places.ready(target) as address:
                    job.open(address, text).check_access()

            def ended(_result, error):
                go.setEnabled(True)
                if error:
                    note.setText(say(error))
                else:
                    self.secret = text
                    d.accept()
            go.setEnabled(False)
            note.setText("Opening…")
            self.start(work, ended)
        d.setLayout(box(label("Enter the passphrase of your backup", "heading"), field, note,
                        box(1, button("Cancel", d.reject), go, across=True), margins=16, gap=12))
        d.setMinimumWidth(420)
        if d.exec() and self.secret:
            then()

    def change_when(self):
        when = self.when.value()

        def change():
            # The plan never says "every day" without the passphrase that it needs, whichever step a full disk stops
            before = settings.passphrase()
            try:
                if when != "hand":
                    settings.keep_passphrase(self.secret)
                if self.change(when=when):
                    if when == "hand":
                        settings.keep_passphrase(None)
                    self.schedule()
                elif when != "hand" and before != self.secret:
                    settings.keep_passphrase(before)
            except OSError as e:
                ui.tell(self, "That could not be saved", f"{say(e)}.")
        if when == "hand":
            self.secret = self.secret or settings.passphrase()
            change()
        else:
            self.with_secret(change)
        self.show_choices()

    def ask_worker(self, what):
        def go():
            try:
                settings.ask(what, self.secret)
            except OSError as e:
                ui.tell(self, "The backup could not start", f"{say(e)}.")
                return
            settings.systemctl("start", "--no-block", "valcon-backup.service")
            self.tries = 2
            self.start_timer.start()
            self.refresh()
        self.with_secret(go)

    def check_start(self):
        """The request is gone once the worker took it. It can miss one that comes while it ends, so this asks again."""
        if not settings.asked() or settings.running():
            return
        if settings.starting():
            self.start_timer.start()
            return
        self.tries -= 1
        if self.tries:
            settings.systemctl("start", "--no-block", "valcon-backup.service")
            self.start_timer.start()
        else:
            settings.take_request()
            self.refresh()
            ui.tell(self, "The backup could not start", settings.systemctl("status", "--no-pager", "valcon-backup.service").stdout.strip()[-600:])

    def stop_worker(self):
        settings.systemctl("stop", "--no-block", "valcon-backup.service")

    def save_key(self):
        def go():
            path, _ = QFileDialog.getSaveFileName(self, "Save a copy of the key", str(HOME / "valcon-backup-key.txt"))
            if not path:
                return
            target, secret = self.config["target"], self.secret

            def work(job):
                with places.ready(target) as address:
                    job.open(address, secret).export_key(path)

            def ended(_result, error):
                ui.tell(self, "The key could not be saved" if error else "The key is saved", say(error) if error else
                        "It helps if the start of the backup is damaged. It does not replace the passphrase, which you still need. Keep it on "
                        "another disk.")
            self.start(work, ended)
        self.with_secret(go)

    # Bringing files back

    def make_restore(self):
        self.archives = ui.rows("Backups", large=True)
        self.archives.currentItemChanged.connect(lambda item, _old: item and self.open_archive(item.data(DATA)))
        self.archives.setMinimumWidth(290)
        self.which = surface.words("", 1.45, 600, "loud")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search file names")
        self.search.setAccessibleName("Search file names")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QIcon.fromTheme("edit-find"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_timer = QTimer(self, singleShot=True, interval=250)
        self.search_timer.timeout.connect(self.fill)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Files in this backup")
        self.tree.setHeaderLabels(["Name", "Size", "Changed", "Folder"])
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        for column in range(4):
            wide = column in (0, 3)
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch if wide else QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().moveSection(3, 1)
        self.tree.header().setStretchLastSection(False)
        self.tree.itemExpanded.connect(self.expand)
        self.tree.itemSelectionChanged.connect(self.selected)
        self.restore_note = label("", muted=True)
        self.restore_progress = QProgressBar()
        self.restore_progress.setTextVisible(False)
        self.restore_stop = button("Stop", lambda: self.job and self.job.repo and self.job.repo.stop())
        self.to_new = button("Restore to a new folder", lambda: self.bring_back(True), main=True)
        self.to_place = button("Put back in place", lambda: self.bring_back(False))
        self.delete_button = button("Delete backup", self.delete_archive, "edit-delete")
        left = ui.page(label("Backups", "heading"), self.archives,
                       box(button("Back", self.leave_restore, "go-previous"), 1, self.delete_button, across=True), margins=12)
        right = ui.page(self.which, label("Choose files or folders, then say where they go.", muted=True), self.search, self.tree, self.restore_note, self.restore_progress,
                        box(self.restore_stop, 1, self.to_place, self.to_new, across=True), margins=12)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([310, 760])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        for keys, act in ((QKeySequence(Qt.Key.Key_Escape), self.leave_restore), (QKeySequence("Ctrl+F"), self.search.setFocus)):
            QShortcut(keys, split, act, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return split

    def leave_restore(self):
        if self.job:
            return
        self.children, self.archive = {}, None
        self.archives.clear()
        self.tree.clear()
        self.show_overview()

    def working(self, text):
        """Show that a job runs on the restore page, or with an empty text that none does."""
        self.restore_progress.setVisible(bool(text))
        self.restore_progress.setRange(0, 0)
        self.restore_stop.setVisible(bool(text))
        self.archives.setEnabled(not text)
        if text:
            self.restore_note.setText(text)
        self.selected()

    def show_restore(self):
        def go():
            self.children, self.archive = {}, None
            self.archives.clear()
            self.tree.clear()
            self.search.clear()
            self.which.setText("")
            self.pages.setCurrentIndex(3)
            target, secret = self.config["target"], self.secret

            def work(job):
                with places.ready(target) as address:
                    return job.open(address, secret).archives()

            self.start(work, self.show_archives)
            self.working("Looking for backups…")
        self.with_secret(go)

    def show_archives(self, found, error):
        self.working("")
        self.restore_note.setText("" if found else say(error) if error else "There is no backup yet.")
        self.archives.blockSignals(True)
        self.archives.clear()
        for a in found or []:
            self.archives.addItem(ui.row(date(a["time"], True), ui.plain(f"From {a['user']} on {a['host']}"), "history", a))
        self.archives.blockSignals(False)
        if found:
            self.archives.setCurrentRow(0)
            self.archives.setFocus()

    def delete_archive(self):
        a = self.archive
        if self.job or not a or not ui.ask(
                self, f"Delete the backup of {date(a['time']).removeprefix('on ')}?",
                ui.plain(f"It was made by {a['user']} on {a['host']}. Files that are only in this backup are gone for good. The other backups stay complete."),
                "Delete backup", danger=True):
            return
        target, secret, own = self.config["target"], self.secret, f"valcon-{self.config['id']}-"

        def work(job):
            with places.ready(target) as address:
                repo = job.open(address, secret)
                repo.delete(a["name"])
                left = repo.archives()
                if a["name"].startswith(own):   # what the first page says about the newest backup, and when the next one is due
                    mine = [b for b in left if b["name"].startswith(own)]
                    if not mine or mine[0]["time"] < a["time"]:
                        settings.update_state(last=datetime.datetime.fromisoformat(mine[0]["time"]).timestamp() if mine else 0)
                with contextlib.suppress(borg.BorgError):   # the next backup tries it again
                    repo.give_back()
                return left

        def ended(left, error):
            if error:   # it is not known how far it came, so the list is read again
                ui.tell(self, "The backup could not be deleted", say(error))
                self.show_restore()
                return
            self.children, self.archive = {}, None
            self.tree.clear()
            self.which.setText("")
            self.show_archives(left, None)
        self.start(work, ended)
        self.working("Deleting…")

    def open_archive(self, archive):
        if self.job:
            return
        self.tree.clear()
        self.children, self.archive = {}, archive
        self.which.setText("Backup of " + date(archive["time"]).removeprefix("on "))
        target, secret = self.config["target"], self.secret

        def work(job):
            children = collections.defaultdict(list)

            def line(f):
                above, _, name = f["path"].rpartition("/")
                children[above].append((name, f["type"] == "d", f["size"], f["mtime"]))
            with places.ready(target) as address:
                job.open(address, secret).files(archive["name"], line)
            for found in children.values():
                found.sort(key=lambda f: (not f[1], f[0].casefold()))
            return dict(children)

        def ended(children, error):
            self.working("")
            self.children = children or {}
            self.fill()
            if error:   # after fill(), which has a note of its own
                self.restore_note.setText(say(error))
        self.start(work, ended)
        self.working("Reading the list of files…")

    def is_vault(self, path):
        """Whether this folder of the backup is a vault, as in restore.py. The home folder never is one."""
        return {"vault.json", "data"} <= {f[0] for f in self.children.get(path, ())} and path != self.home()

    def home(self):
        """The home folder in the open backup, as Borg writes paths."""
        return (self.archive or {}).get("home", "").strip("/")

    def add_file(self, parent, path, name, folder, bytes_, changed):
        vault = folder and self.is_vault(path)
        when = QLocale().toString(datetime.datetime.fromisoformat(changed), QLocale.FormatType.ShortFormat) if changed else ""
        item = QTreeWidgetItem(parent, [ui.plain(name), "" if folder else size(bytes_), when])
        item.setIcon(0, QIcon.fromTheme("object-locked" if vault else "folder" if folder else "text-x-generic"))
        item.setData(0, DATA, path)
        if vault:
            item.setText(0, item.text(0) + "  (vault, restored as a whole)")
        elif self.children.get(path):
            QTreeWidgetItem(item)   # replaced when the folder is opened
            item.setData(0, DATA + 1, True)
        return item

    def expand(self, item):
        if item.data(0, DATA + 1):
            item.setData(0, DATA + 1, False)
            item.takeChildren()
            path = item.data(0, DATA)
            for f in self.children.get(path, ()):
                self.add_file(item, f"{path}/{f[0]}", *f)

    def fill(self):
        """Show the folders that were backed up, or what matches the search."""
        def note(text):
            if not self.job:   # a restore says what it does in the same place
                self.restore_note.setText(text)
        self.search_timer.stop()
        self.tree.clear()
        words = self.search.text().casefold().split()
        home = self.home()
        self.tree.setColumnHidden(3, not words)
        if words:
            vaults = [p + "/" for p in self.children if self.is_vault(p)]
            hits = 0
            for above, found in self.children.items():
                if any((above + "/").startswith(v) for v in vaults):
                    continue
                for f in found:
                    if all(w in f[0].casefold() for w in words):
                        path = f"{above}/{f[0]}" if above else f[0]
                        item = self.add_file(self.tree, path, *f)
                        item.setText(3, "Home folder" if above == home else ui.plain(f"/{above}".removeprefix(f"/{home}/")))
                        item.setToolTip(0, "/" + ui.plain(path))
                        item.setToolTip(3, item.toolTip(0))
                        hits += 1
                        if hits == FOUND:
                            note(f"The first {FOUND} matches. Add letters to see fewer.")
                            return
            note("" if hits else "No file has this name in this backup.")
            return
        note("")
        known = {f"{above}/{f[0]}" if above else f[0]: (above, f) for above, found in self.children.items() for f in found}
        for path, (above, f) in known.items():
            if above not in known:
                item = self.add_file(self.tree, path, "Home folder" if path == home else "/" + path, *f[1:])
                if path == home:
                    item.setIcon(0, QIcon.fromTheme("user-home"))
        if self.tree.topLevelItemCount() == 1:
            self.tree.topLevelItem(0).setExpanded(True)

    def chosen(self):
        """The selected paths, without those inside another selected folder."""
        paths = {i.data(0, DATA) for i in self.tree.selectedItems()} - {None}
        return sorted(p for p in paths if not any(p.startswith(o + "/") for o in paths))

    def selected(self):
        ready = not self.job and bool(self.tree.selectedItems())
        many = len(self.chosen())
        self.to_new.setText(f"Restore {many:n} items to a new folder" if many > 1 else "Restore to a new folder")
        self.to_new.setEnabled(ready)
        self.delete_button.setEnabled(not self.job and bool(self.archive))
        self.to_place.setEnabled(ready)

    def bring_back(self, new_folder):
        paths, archive = self.chosen(), self.archive
        if self.job or not paths:
            return
        if not new_folder and not ui.ask(
                self, "Put these files back where they were?",
                "Files that changed since the backup are kept beside the restored ones, with “before restore” in their name. "
                "A vault that changed is restored beside the current one.", "Put back"):
            return
        target, secret = self.config["target"], self.secret

        def work(job):
            with places.ready(target) as address:
                return restore.restore(job.open(address, secret), archive, paths, new_folder, job.moved.emit)

        def moved(m):
            if m.get("type") == "progress_percent" and m.get("total"):
                self.restore_progress.setRange(0, 1000)
                self.restore_progress.setValue(int(1000 * m.get("current", 0) / m["total"]))

        def ended(result, error):
            self.working("")
            if isinstance(error, borg.Stopped):
                self.restore_note.setText("Stopped. Nothing was changed.")
            elif error:
                self.restore_note.setText(say(error))
            else:
                self.restored(result, new_folder)
        self.start(work, ended, moved)
        self.working("Restoring…")

    def restored(self, result, new_folder):
        beside, failed = len(result["beside"]), result["failed"] + result["warnings"]
        text = [f"Restored to {short(result['folder'])}." if new_folder else
                "Restored." if result["restored"] else "" if failed else "Nothing had to be restored: the files are the same as in the backup."]
        if beside:
            text.append(f"{beside:n} item{'s' if beside > 1 else ''} had changed since. Both versions are there now, for example "
                        f"{short(result['beside'][0])}.")
        if failed:
            text.append(f"{len(failed):n} could not be restored completely, for example {failed[0]}.")
            if result["failed"] and not new_folder:
                text.append("What has no place on this computer can go to a new folder.")
        self.restore_note.setText(ui.plain(" ".join(text), 900))
        if new_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(result["folder"]))
