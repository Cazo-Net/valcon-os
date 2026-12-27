"""The vault's window: choose and unlock a vault, then write and attach files."""
import datetime
import os
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import SLOT, QFile, QLocale, QMimeData, QStandardPaths, QStorageInfo, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtDBus import QDBusConnection
from PySide6.QtGui import QAction, QCursor, QDesktopServices, QIcon, QImage, QKeySequence, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFormLayout, QFrame, QLineEdit, QListWidgetItem,
                               QMainWindow, QMenu, QPlainTextEdit, QProgressBar, QScrollArea, QSplitter, QStackedWidget)

from valcon_apps import ui
from valcon_apps.ui import box, button, label, surface

from . import picture, store
from .store import Vault, VaultError

HOME = Path.home() / "Vaults"
IDLE = 10 * 60        # seconds without a key or the pointer until the vault locks
NEW = "Untitled"


def of_client(folder, title):
    """The window for one client's vaults. If their folder is not a safe place, it says so and ends."""
    try:
        store.check_place(folder)
    except VaultError as e:
        ui.tell(None, "These vaults cannot be opened", str(e))
        os._exit(1)
    return Window(folder, title or folder.parent.name)


class Job(QThread):
    """Runs work(stopped) away from the window. stopped() turns true when the user stops it."""
    ended = Signal(object, object)   # result, error

    def __init__(self, work):
        super().__init__()
        self.work, self.stop = work, threading.Event()

    def run(self):
        try:
            result, error = self.work(self.stop.is_set), None
        except (VaultError, store.Stopped, OSError) as e:
            result, error = None, e
        except Exception as e:   # a mistake in Lokron. Without an answer the window would wait forever
            traceback.print_exc()
            result, error = None, e
        self.ended.emit(result, error)


say = surface.reason


def date(text):
    return QLocale().toString(datetime.datetime.fromisoformat(text).astimezone(), QLocale.FormatType.ShortFormat)


def secret(text):
    """Text for the clipboard, marked so that the clipboard's history leaves it out."""
    data = QMimeData()
    data.setText(text)
    data.setData("x-kde-passwordManagerHint", b"secret")
    return data


def to_trash(folder):
    """Move a whole vault to the trash, unless a window has it open."""
    lock = Vault._take(folder)
    try:
        Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)).mkdir(parents=True, exist_ok=True)   # Qt doesn't make it
        QFile.moveToTrash(str(folder))
        if folder.exists():
            raise VaultError("There is no trash for this disk. You can delete the vault's folder in Darjon.")
    finally:
        lock.close()


class Title(QLineEdit):
    """A line of text that is copied as a secret. Qt asks nobody before it copies from a line, so its keys and its menu are taken over."""

    def take(self, cut):
        if self.hasSelectedText():
            QApplication.clipboard().setMimeData(secret(self.selectedText()))
            if cut and not self.isReadOnly():
                self.del_()

    def keyPressEvent(self, event):
        cut = event.matches(QKeySequence.StandardKey.Cut)
        if cut or event.matches(QKeySequence.StandardKey.Copy):
            self.take(cut)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for name, cut in (("edit-copy", False), ("edit-cut", True)):
            if act := menu.findChild(QAction, name):
                act.triggered.disconnect()
                act.triggered.connect(lambda _on=False, cut=cut: self.take(cut))
        menu.popup(event.globalPos())


class Editor(QPlainTextEdit):
    """Plain text. Copied text is marked as secret, so that the clipboard history leaves it out."""
    pasted = Signal(bytes)
    dropped = Signal(list)   # files, also when they were copied and pasted

    def createMimeDataFromSelection(self):
        return secret(self.textCursor().selection().toPlainText())

    @staticmethod
    def picture(data):
        """The picture in copied data, as it came. Decoding it here would let a hostile one near the key."""
        return next((data.data(t).data() for t in ("image/png", "image/jpeg") if data.hasFormat(t)), None)

    def canInsertFromMimeData(self, data):
        return data.hasText() or data.hasFormat("image/png") or data.hasFormat("image/jpeg")

    def insertFromMimeData(self, data):
        found, paths = self.picture(data), [u.toLocalFile() for u in data.urls() if u.isLocalFile()]
        if paths:
            self.dropped.emit(paths)
        elif found is not None:
            self.pasted.emit(found)
        else:
            self.insertPlainText(data.text())


class Window(ui.ThemeWatch, QMainWindow):
    """With folder and client it has the vaults of one client only: it lists and makes them in that folder, and leads nowhere else."""

    def __init__(self, folder=None, client=""):
        super().__init__()
        self.resize(1120, 720)
        self.home, self.only, self.client = folder or HOME, bool(folder), ui.plain(client, 80)
        self.near = str(folder.parent if folder else Path.home())   # where files to add usually are
        self.vault = self.entry = self.job = None
        self.texts, self.dirty, self.closing, self.lock_later = {}, False, False, ""
        self.telling = self.told = False   # that the text could not be saved: now on the screen, or said before
        self.seen, self.use = time.monotonic(), None
        self.save_timer = QTimer(self, singleShot=True, interval=1200)
        self.save_timer.timeout.connect(lambda: self.save(by_itself=True))
        self.idle_timer = QTimer(self, interval=5000)
        self.idle_timer.timeout.connect(self.check_idle)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        for p in (self.make_start(), self.make_unlock(), self.make_main()):
            self.pages.addWidget(p)
        self.setAcceptDrops(True)
        QApplication.instance().commitDataRequest.connect(lambda _manager: self.save())
        QDBusConnection.sessionBus().connect("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "ActiveChanged",
                                             self, SLOT("on_signal(bool)"))
        QDBusConnection.systemBus().connect("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
                                            "PrepareForSleep", self, SLOT("on_signal(bool)"))
        self.show_start()

    # The list of vaults, and a new one

    def make_start(self):
        self.vaults = ui.rows("Vaults", large=True)
        self.vaults.itemActivated.connect(lambda i: self.ask_password(i.data(Qt.ItemDataRole.UserRole)))
        self.vaults.itemClicked.connect(lambda i: self.ask_password(i.data(Qt.ItemDataRole.UserRole)))
        self.name, self.first, self.second = QLineEdit(), QLineEdit(), QLineEdit()
        self.name.setPlaceholderText("Notes" if self.only else "Northwind Ltd")
        for f in (self.first, self.second):
            f.setEchoMode(QLineEdit.EchoMode.Password)
        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("Name:", self.name)
        form.addRow("Password:", self.first)
        form.addRow("Password again:", self.second)
        self.form_error = label()
        self.form_error.hide()
        self.create_button = button("Create vault", self.create, main=True)
        self.second.returnPressed.connect(self.create)
        self.form = ui.Sides(
            ui.Card(label("New vault", "heading"), form, self.form_error, 1, box(1, self.create_button, across=True), gap=12),
            ui.points(("lock", "Only your password opens it", "If you forget it, nobody can recover what is inside, and neither can CAZO."),
                      ("clock", "It locks itself", f"After {IDLE // 60} minutes without you, and when the screen locks."),
                      ("clipboard", "Copied text stays secret", "The clipboard's history leaves it out.")))
        self.temporary = ui.Card(label("This system runs from the installation medium", "strong"),
                                 label("Vaults in your home folder can disappear when you shut down. Copy the vault's folder to another disk first.",
                                       muted=True))
        self.temporary.setVisible(QStorageInfo(str(Path.home())).fileSystemType().data() in (b"overlay", b"tmpfs"))
        self.new_button = surface.Button("New vault", self.show_form, "plus")
        elsewhere = surface.Button("Open another folder", self.browse, "folder")
        if self.only:
            elsewhere.hide()
        self.known = ui.Card(self.vaults, margins=6)
        return ui.Opening("vault", self.client or "Locked away, and yours alone",
                          "Encrypted notes, screenshots and files" + (" for this client." if self.only else ", with one vault for each client."),
                          self.temporary, self.known, self.form, actions=[self.new_button, elsewhere])

    def name_window(self, vault=""):
        self.setWindowTitle(" – ".join(filter(None, (vault, self.client, ui.names.name("vault") if not vault else ""))))

    def guard(self, *folders):
        """Before a client's vaults are used: nothing may lead out of their folder. Something may have changed since the window opened."""
        for folder in (self.home, *folders) if self.only else ():
            store.check_place(folder)

    def find_vaults(self):
        try:
            self.guard()
            found = [p.parent for p in self.home.glob("*/vault.json") if not (self.only and p.parent.is_symlink())]
        except (VaultError, OSError):
            return []   # a new vault says why
        return sorted(found, key=lambda p: p.name.lower())

    def show_form(self):
        self.form.show()
        self.new_button.hide()
        self.name.setFocus()

    def show_start(self):
        self.name_window()
        self.vaults.clear()
        found = self.find_vaults()
        for folder in found:
            changed = (folder / "index").stat().st_mtime if (folder / "index").exists() else folder.stat().st_mtime
            self.vaults.addItem(ui.row(folder.name, "Last changed " + date(datetime.datetime.fromtimestamp(changed).isoformat()), "lock", str(folder)))
        self.known.setVisible(bool(found))
        self.vaults.setFixedHeight(min(6, len(found)) * (self.vaults.sizeHintForRow(0) + 2) + 2 if found else 1)
        self.form.setVisible(not found)
        self.new_button.setVisible(bool(found))
        self.pages.setCurrentIndex(0)
        (self.vaults if found else self.name).setFocus()

    def create(self):
        name, first = self.name.text().strip(), self.first.text()
        try:
            if not name or name.startswith(".") or "/" in name or len(name.encode()) > 200:
                raise VaultError("Give the vault a name without a slash or a leading dot.")
            store.check_password(first, name)
            if first != self.second.text():
                raise VaultError("The two passwords are not the same.")
        except VaultError as e:
            self.form_error.setText(str(e))
            self.form_error.show()
            return
        self.form_error.hide()
        self.first.clear()
        self.second.clear()
        self.create_button.setEnabled(False)

        def work(_stopped):
            self.guard()
            self.home.mkdir(mode=0o700, exist_ok=True)
            return Vault.create(self.home / name, first), {}

        def ended(result, error):
            self.create_button.setEnabled(True)
            if error:
                self.form_error.setText(say(error))
                self.form_error.show()
            else:
                self.name.clear()
                self.opened(*result)
        self.start(work, ended)

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Open a vault", str(Path.home()))
        if folder and store.is_vault(folder):
            self.ask_password(folder)
        elif folder:
            ui.tell(self, "This folder is not a vault", "A vault's folder contains a file called vault.json.")

    # Unlocking

    def make_unlock(self):
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Password")
        self.password.setAccessibleName("Password")
        self.password.returnPressed.connect(self.unlock)
        self.unlock_button = surface.Button("Unlock", self.unlock, main=True)
        self.password.setMaximumWidth(360)
        page = ui.Opening("vault", "", "", actions=[self.unlock_button, surface.Button("Back", self.show_start), surface.Button("Delete", self.delete_vault)], least=300, most=400)
        self.unlock_name, self.unlock_note = page.title, page.note
        page.speech.layout().insertWidget(3, self.password)
        page.setTabOrder(self.password, self.unlock_button)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), page, self.show_start, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return page

    def ask_password(self, folder, note="This vault is locked."):
        self.folder = Path(folder)
        self.unlock_name.setText(ui.plain(self.folder.name))
        self.unlock_note.setText(note)
        self.password.clear()
        self.pages.setCurrentIndex(1)
        self.password.setFocus()

    def delete_vault(self):
        """The whole vault goes to the trash. It needs no password, because whoever forgot it cannot open the vault any more."""
        folder = self.folder
        if self.job or not ui.ask(self, f"Delete the vault “{ui.plain(folder.name, 60)}”?", "All of its notes, screenshots and files go to the trash, still "
                                  "locked with its password. Once the trash is emptied, they are gone for good.", "Move to the trash", danger=True):
            return
        try:
            self.guard(folder)
            to_trash(folder)
        except (VaultError, OSError) as error:
            ui.tell(self, "The vault could not be deleted", say(error))
            return
        self.show_start()

    def unlock(self):
        password = self.password.text()
        if self.job or not password:
            return
        self.password.clear()
        self.unlock_button.setEnabled(False)
        self.unlock_note.setText("Opening…")
        folder = self.folder

        def work(_stopped):
            self.guard(folder)
            vault, texts = Vault.open(folder, password), {}
            for e in vault.entries():
                try:
                    texts[e["id"]] = vault.text(e["id"])
                except (VaultError, OSError):
                    texts[e["id"]] = None
            return vault, texts

        def ended(result, error):
            self.unlock_button.setEnabled(True)
            if error:
                self.ask_password(folder, say(error))
            else:
                self.opened(*result)
        self.start(work, ended)

    def opened(self, vault, texts):
        self.vault, self.folder, self.texts, self.entry = vault, vault.folder, texts, None
        self.name_window(ui.plain(vault.folder.name))
        self.search.clear()
        self.pages.setCurrentIndex(2)
        self.seen = time.monotonic()
        self.idle_timer.start()
        self.fill()
        self.list.setFocus()
        if self.lock_later:   # the screen was locked while it opened
            self.lock(self.lock_later)
            return
        if vault.notice:
            ui.tell(self, "This vault's files are not as they were left", vault.notice)
        self.renew()

    # The open vault

    def make_main(self):
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search titles, text and file names")
        self.search.setAccessibleName("Search titles, text and file names")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QIcon.fromTheme("edit-find"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda: self.fill(searching=True))
        self.list = ui.rows("Entries")
        self.list.currentItemChanged.connect(lambda item, _old: self.pick(item.data(Qt.ItemDataRole.UserRole) if item else None))
        more = QMenu(self)
        for text, icon, act in (("Activity record", "view-history", self.show_log), ("Check for damage", "dialog-ok-apply", self.check),
                                ("Change password", "password-copy", self.change_password), ("Open the vault's folder", "folder-open", self.reveal)):
            more.addAction(QIcon.fromTheme(icon), text, act)
        self.more = button("More", lambda: None)
        self.more.setMenu(more)
        self.lock_button = button("Lock", lambda: self.lock("This vault is locked."), "object-locked", tip="Lock the vault (Ctrl+L)")
        self.new_entry = button("New entry", self.add, "list-add", main=True, tip="New entry (Ctrl+N)")
        left = ui.page(self.new_entry, self.search, self.list, box(self.lock_button, self.more, 1, across=True), margins=12)
        left.setMinimumWidth(250)

        self.title = Title()
        self.title.setFont(ui.font("title"))
        self.title.setFrame(False)
        self.title.setPlaceholderText("Title")
        self.title.setAccessibleName("Title")
        self.state = label("", "note", wrap=False)
        self.editor = Editor()
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.editor.setPlaceholderText("Write here. Paste a screenshot, or drop files on this window to add them.")
        self.editor.setAccessibleName("Text")
        self.editor.pasted.connect(self.paste_picture)
        self.editor.dropped.connect(self.attach)
        self.title.textEdited.connect(self.changed)
        self.title.returnPressed.connect(self.editor.setFocus)
        self.editor.textChanged.connect(self.changed)
        self.files = box(gap=4)
        self.files.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.files_area = QScrollArea()
        self.files_area.setWidgetResizable(True)
        self.files_area.setFrameShape(QFrame.Shape.NoFrame)
        inside = ui.page(self.files)
        self.files_area.setWidget(inside)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.stop_button = button("Stop", lambda: self.job and self.job.stop.set())
        self.working = ui.page(self.progress, self.stop_button, across=True)
        self.working.hide()
        self.right = QStackedWidget()
        self.right.addWidget(ui.page(1, box(1, label("Choose an entry, or make a new one.", muted=True, wrap=False), 1, across=True), 1))
        self.right.addWidget(ui.page(
            box(self.title, self.state, button("", self.remove, "edit-delete", tip="Delete this entry"), across=True), self.editor, ui.Line(),
            box(label("Files", "heading"), 1, button("Add files", self.browse_files, "mail-attachment", tip="Add files (Ctrl+O)"), across=True),
            self.working, self.files_area, margins=(16, 12, 16, 12)))
        paper = self.right.widget(1)
        paper.setAutoFillBackground(True)
        paper.setBackgroundRole(QPalette.ColorRole.Base)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(self.right)
        split.setSizes([300, 820])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        for keys, act in (("Ctrl+N", self.add), ("Ctrl+L", self.lock), ("Ctrl+F", self.search.setFocus), ("Ctrl+O", self.browse_files),
                          ("Ctrl+S", self.save)):
            QShortcut(QKeySequence(keys), split, lambda act=act: act(), context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return split

    def fill(self, choose=None, searching=False):
        """Show the entries that match the search, and keep the chosen one.

        Only a new search takes it away. Otherwise its page would close while someone changes the word that was searched.
        """
        choose = (choose or self.entry) if self.vault else None
        words = self.search.text().casefold().split()
        self.entries = {e["id"]: e for e in self.vault.entries()} if self.vault else {}
        self.list.blockSignals(True)
        self.list.clear()
        for e in self.entries.values():
            text = self.texts.get(e["id"]) or ""
            hay = "\n".join((e["title"], text, *(f["name"] for f in e["files"]))).casefold()
            if not all(w in hay for w in words) and (searching or e["id"] != choose):
                continue
            item = QListWidgetItem(QIcon.fromTheme("mail-attachment" if e["files"] else "text-x-generic"), ui.plain(e["title"]) or NEW)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            n = len(e["files"])
            ui.describe(item, date(e["changed"]) + (f"  ·  {n} file{'s' if n > 1 else ''}" if n else ""))
            self.list.addItem(item)
            if e["id"] == choose:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        now = self.list.currentItem()
        if choose != self.entry or not now or self.entry is None:
            self.pick(now.data(Qt.ItemDataRole.UserRole) if now else None)

    def pick(self, entry):
        if entry == self.entry and entry is not None:
            return
        if self.dirty and not self.save(refill=False):
            return
        self.entry = entry
        self.right.setCurrentIndex(1 if entry else 0)
        for w in (self.title, self.editor):
            w.blockSignals(True)
        text = self.texts.get(entry, "") if entry else ""
        self.title.setText(self.entries[entry]["title"] if entry else "")
        self.editor.setPlainText("This text is damaged and cannot be shown." if text is None else text)
        self.editor.setReadOnly(text is None)
        self.title.setReadOnly(text is None)
        for w in (self.title, self.editor):
            w.blockSignals(False)
        self.state.setText("")
        self.show_files()

    def changed(self):
        self.dirty = True
        self.state.setText("Not saved yet")
        self.save_timer.start()

    def save(self, refill=True, by_itself=False):
        """Save the entry on screen. Returns False when that failed; the text then stays on screen.

        Nobody may be there when it saves by itself, so it says once that this fails, and not again until it worked.
        """
        self.save_timer.stop()
        if not self.dirty or not self.vault or not self.entry:
            return True
        title, text = self.title.text().strip() or NEW, self.editor.toPlainText()
        try:
            self.vault.write(self.entry, title, text)
        except (VaultError, OSError) as e:
            self.state.setText("Not saved")
            self.save_timer.start(30000)
            if not self.telling and not (by_itself and self.told):
                self.telling = self.told = True
                ui.tell(self, "Your text could not be saved", f"{say(e)}. It is still on the screen, and Lokron will try again.")
                self.telling = False
            return False
        self.told = False
        self.dirty, self.texts[self.entry] = False, text
        self.state.setText("Saved")
        if refill:
            self.fill()
        elif self.entry in self.entries:   # the list stays, but the next look at this entry needs its new title
            self.entries[self.entry]["title"] = title
            for item in map(self.list.item, range(self.list.count())):
                if item.data(Qt.ItemDataRole.UserRole) == self.entry:
                    item.setText(ui.plain(title) or NEW)
        return True

    def attempt(self, title, work):
        try:
            return work()
        except (VaultError, OSError) as e:
            ui.tell(self, title, say(e))

    def add(self):
        if not self.save():
            return
        entry = self.attempt("The entry could not be added", lambda: self.vault.add(NEW))
        if entry:
            self.search.clear()
            self.texts[entry["id"]] = ""
            self.fill(entry["id"])
            self.title.selectAll()
            self.title.setFocus()

    def remove(self):
        e = self.entries[self.entry]
        n = len(e["files"])
        if ui.ask(self, f"Delete “{ui.plain(e['title'], 60)}”?", "Its text" + (f" and {n} attached file{'s' if n > 1 else ''}" if n else "")
                  + " will be gone for good. The activity record keeps the title" + (" and the files' hashes." if n else "."), "Delete", danger=True):
            try:
                self.vault.remove(e["id"])
            except (VaultError, OSError) as error:   # the entry is still there, and so is what was typed
                ui.tell(self, "The entry could not be deleted", say(error))
                return
            self.save_timer.stop()
            self.dirty = False
            self.entry = None
            self.fill()

    # Files

    def show_files(self):
        ui.clear(self.files)
        files = self.entries[self.entry]["files"] if self.entry in self.entries else []
        for f in files:
            name = label(ui.plain(f["name"], 80), "strong")
            sha = label(f["sha256"], "fixed", muted=True, select=True)
            sha.setFont(self.small_fixed())
            facts = label(f"{QLocale().formattedDataSize(f['size'])}  ·  added {date(f['added'])}", "note")
            acts = [button("", lambda f=f: self.export(f), "document-save", tip="Save a copy outside the vault"),
                    button("", lambda f=f: self.detach(f), "edit-delete", tip="Delete this file from the vault")]
            if f["name"].lower().endswith((".png", ".jpg", ".jpeg")) and f["size"] <= picture.LARGEST:
                acts.insert(0, button("Show", lambda f=f: self.show_picture(f)))
            self.files.addWidget(ui.Card(box(name, facts, sha, gap=2), 1, *acts, across=True, margins=(12, 8, 8, 8)))
        self.files_area.setVisible(bool(files))
        self.files_area.setFixedHeight(min(3, len(files)) * 84 if files else 0)

    @staticmethod
    def small_fixed():
        f = ui.font("fixed")
        f.setPointSizeF(ui.font("note").pointSizeF() * .92)
        return f

    def start(self, work, ended):
        self.lock_later = ""
        self.job, self.after_job = Job(work), ended
        self.job.ended.connect(self.on_ended)
        self.job.start()

    def on_ended(self, result, error):
        self.job.wait()
        self.job = None
        self.after_job(result, error)

    def busy(self, work, title, after=lambda result: None):
        """Do something long with the open vault. It cannot be locked or closed under it."""
        if self.vault and self.job:
            ui.tell(self, "Lokron is still busy", "Wait until the work before this one has ended, or stop it. Then try again.")
            return
        if not self.vault or not self.save():
            return
        self.working.show()

        def ended(result, error):
            self.working.hide()
            self.seen = time.monotonic()
            if self.lock_later:
                self.lock(self.lock_later)
                if self.closing:
                    self.close()
                return
            if error and not isinstance(error, store.Stopped):
                ui.tell(self, title, say(error))
            if not self.vault:
                return
            self.fill()
            self.show_files()
            if not error:
                after(result)
            if self.closing:
                self.close()
        self.start(work, ended)

    def browse_files(self):
        if self.entry:
            self.attach(QFileDialog.getOpenFileNames(self, "Add files to this entry", self.near)[0])

    def attach(self, paths):
        vault, entry = self.vault, self.entry
        if paths and entry:
            self.busy(lambda stopped: [vault.attach(entry, p, stopped) for p in paths], "Not everything was added")

    def paste_picture(self, data):
        kind = picture.kind(data)
        if not kind:
            ui.tell(self, "The picture could not be added", "Only PNG and JPEG pictures can be pasted.")
            return
        vault, entry = self.vault, self.entry
        name = f"Screenshot {datetime.datetime.now():%Y-%m-%d %H-%M-%S}.{'jpg' if kind == b'jpeg' else 'png'}"
        self.busy(lambda _stopped: vault.attach_bytes(entry, name, data), "The picture could not be added")

    def export(self, f):
        folder = self.only and self.near or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home())
        name = ui.plain(f["name"], 120).replace("/", "_").lstrip(".") or "file"
        path, _ = QFileDialog.getSaveFileName(self, "Save a copy, which will not be encrypted", str(Path(folder) / name))
        vault, entry = self.vault, self.entry
        if path:
            self.busy(lambda stopped: vault.export(entry, f["id"], path, stopped), "The copy was not saved")

    def detach(self, f):
        if ui.ask(self, f"Delete “{ui.plain(f['name'], 60)}” from the vault?",
                  "Its contents will be gone for good. The activity record keeps its name and hash.", "Delete", danger=True):
            self.attempt("The file could not be deleted", lambda: self.vault.detach(self.entry, f["id"]))
            self.fill()
            self.show_files()

    def show_picture(self, f):
        vault, entry = self.vault, self.entry
        self.busy(lambda _stopped: picture.decode(vault.read(entry, f["id"], picture.LARGEST)), "This picture cannot be shown",
                  lambda result: self.picture_window(ui.plain(f["name"], 80), *result))

    def picture_window(self, name, w, h, pixels):
        image = QImage(pixels, w, h, w * 3, QImage.Format.Format_RGB888)
        area = self.screen().availableSize() * .8
        shown = QPixmap.fromImage(image)
        if w > area.width() or h > area.height():
            shown = shown.scaled(area, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        view = label()
        view.setPixmap(shown)
        self.dialog(name, view, margins=0).exec()

    # Around the vault

    def dialog(self, title, *parts, margins=16):
        d = QDialog(self)
        d.setWindowTitle(title)
        d.setLayout(box(*parts, margins=margins, gap=12))
        d.finished.connect(d.deleteLater)   # it can hold passwords, titles or a picture
        return d

    def show_log(self):
        text = Editor("\n".join(
            f"{r['time'][:19].replace('T', ' ')}  {r['event']}" + "".join(f"  {ui.plain(r[k], 200)}" for k in ("entry", "file", "sha256") if r.get(k))
            + "".join(f"\n    {ui.plain(n, 200)}  {s}" for n, s in r.get("files", ())) for r in self.vault.log()))
        text.setReadOnly(True)
        text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        text.setFont(ui.font("fixed"))
        d = self.dialog("Activity record", label("What was added, copied out and deleted in this vault, with each file's SHA-256. Anyone with the "
                                                 "password could rewrite it, so on its own it proves nothing to others.", muted=True), text)
        d.resize(900, 520)
        d.exec()

    def check(self):
        vault = self.vault

        def after(bad):
            if bad:
                ui.tell(self, "Some things in this vault are damaged", "\n".join(ui.plain(b, 80) for b in bad[:20]))
            else:
                self.done("Everything in this vault is intact")
        self.busy(vault.check, "The check did not finish", after)

    def change_password(self):
        old, new, again = QLineEdit(), QLineEdit(), QLineEdit()
        form = QFormLayout()
        for text, f in (("Current password:", old), ("New password:", new), ("New password again:", again)):
            f.setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(text, f)
        d = self.dialog("Change password", label("Everything is then encrypted again, which takes longer for large files. The old password "
                                                    "still opens copies of this vault that were made before.", muted=True), form)
        d.layout().addLayout(box(1, button("Cancel", d.reject), button("Change password", d.accept, main=True), across=True))
        d.setMinimumWidth(460)
        if not d.exec() or not self.vault:
            return
        if new.text() != again.text():
            ui.tell(self, "The password was not changed", "The two new passwords are not the same.")
            return
        vault, a, b = self.vault, old.text(), new.text()
        self.busy(lambda _stopped: vault.change_password(a, b), "The password was not changed",
                  lambda _r: (self.done("Password changed"), self.renew()))

    def done(self, text):
        """Say how something ended, beside the open entry or, without one, in a window."""
        self.state.setText(text)
        if not self.entry:
            ui.tell(self, text)

    def renew(self):
        """After a password change, encrypt everything again. If this is stopped, it goes on when the vault is next opened."""
        if self.vault and self.vault.unfinished:   # it can have been locked while a message was read
            self.busy(self.vault.renew, "Not everything is encrypted with the new key yet")

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.vault.folder)))

    # Locking

    def lock(self, note="This vault is locked.", by_itself=False):
        """Forget everything. Text that cannot be saved keeps the vault open, so that it is not lost."""
        if self.job:   # it can also be opening a vault just now
            self.lock_later = note
            self.job.stop.set()
            return False
        self.lock_later = ""
        if not self.vault or not self.save(refill=False, by_itself=by_itself):
            return False
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QDialog):
                w.reject()
        folder = self.vault.folder
        self.vault.close()
        self.vault = None
        self.idle_timer.stop()
        self.texts = {}
        self.fill()
        self.pick(None)
        self.editor.document().clearUndoRedoStacks()
        self.name_window()
        self.ask_password(folder, note)
        return True

    def check_idle(self):
        use = (QCursor.pos(), self.editor.textCursor().position(), self.editor.verticalScrollBar().value(), self.editor.document().revision(),
               self.title.text(), self.search.text(), self.list.currentRow())
        if use != self.use or self.job:
            self.use, self.seen = use, time.monotonic()
        if time.monotonic() - self.seen > IDLE:
            self.lock("Locked after 10 minutes without use.", by_itself=True)

    @Slot(bool)
    def on_signal(self, started):
        """The screen was locked, or the computer is going to sleep."""
        if started:
            self.lock("Locked with the screen.", by_itself=True)

    def restyle(self):
        if self.vault:
            self.show_files()

    def dragEnterEvent(self, event):
        if self.vault and self.entry and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.attach([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def closeEvent(self, event):
        if self.job and self.vault:
            self.closing = True
            self.job.stop.set()
            event.ignore()
            return
        if not self.save(refill=False) and not ui.ask(self, "Close without saving?", "Your last changes could not be saved.", "Close", danger=True):
            self.closing = False
            event.ignore()
            return
        if self.vault:
            self.vault.close()
        event.accept()
