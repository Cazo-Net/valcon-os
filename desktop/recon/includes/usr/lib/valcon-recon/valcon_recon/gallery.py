"""A client's screenshots in one window, with a search for the text in them.

A screenshot can show anything, and files in the folder can come from anywhere. So another process
opens each one in a sandbox without network, and hands back a small picture as plain pixels and the
text it read. Both are kept in the client's folder, in .screenshots, so each picture is read once.
"""
import os
import re
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QProcess, QRect, QRectF, QSize, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPixmap, QShortcut
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QMainWindow

from valcon_ai.text import clean
from valcon_apps import sandbox, ui

from .shots import KINDS

WIDE, HIGH = 320, 200
MOST = WIDE * HIGH * 3 + (1 << 20)      # what one picture may hand back
TILE = QSize(256, 160)
MOVING = {".webm", ".mp4", ".gif"}
ALIKE = str.maketrans("0i1|", "olll")   # what a reader of small letters mixes up


def fold(text):
    """Text as the search compares it: no spaces, as the reader puts some where there are none, and look-alikes made equal."""
    return "".join(text.casefold().split()).translate(ALIKE)


def unpack(data):
    """Return the small picture and the text of a worker's answer, or None if it isn't one."""
    head = re.match(rb"(\d{1,3}) (\d{1,3})\n", data[:16])
    if not head:
        return None
    w, h = int(head[1]), int(head[2])
    end = head.end() + w * h * 3
    if not (0 < w <= WIDE and 0 < h <= HIGH and len(data) >= end):
        return None
    image = QImage(data[head.end():end], w, h, w * 3, QImage.Format.Format_RGB888).copy()
    return image, clean(data[end:].decode("utf-8", "replace"))


class Reader(QObject):
    """Reads the pictures in a folder, one after the other and with the lowest priority."""

    read = Signal(str)      # the name of a picture that is ready

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.shelf, self.kept = folder / "screenshots", folder / ".screenshots"
        self.found, self.queue, self.now, self.process = {}, [], None, None

    def pictures(self):
        """The client's pictures and recordings, newest first."""
        try:
            files = [(p.stat().st_mtime, p) for p in self.shelf.iterdir() if p.suffix.lower() in KINDS and p.is_file() and not p.is_symlink()]
        except OSError:
            return []
        return [p for _, p in sorted(files, reverse=True)]

    def refresh(self):
        """Read what is new or changed, and forget what is no longer there."""
        pictures = self.pictures()
        names = {p.name for p in pictures}
        self.found = {name: what for name, what in self.found.items() if name in names}
        if self.kept.is_dir():
            for kept in self.kept.iterdir():
                if kept.name not in names:
                    kept.unlink(missing_ok=True)
        for path in pictures:
            if path.suffix.lower() in MOVING or path in self.queue or path == self.now:
                continue
            stamp = path.stat().st_mtime_ns
            if self.found.get(path.name, (0,))[0] == stamp:
                continue
            try:
                kept = self.kept / path.name
                answer = unpack(kept.read_bytes()) if kept.stat().st_mtime_ns == stamp else None
            except OSError:
                answer = None
            if answer:
                self.keep(path.name, stamp, answer)
            else:
                self.queue.append(path)
        self.next()

    def keep(self, name, stamp, answer):
        self.found[name] = (stamp, *(answer or (None, "")))
        self.read.emit(name)

    def next(self):
        while self.queue and not self.process:
            self.now = self.queue.pop(0)
            try:
                self.stamp = self.now.stat().st_mtime_ns
                argv = sandbox.wrap(["/usr/bin/nice", "-n", "19", "/usr/bin/python3", "-I", "-c", WORKER, str(WIDE), str(HIGH)])
            except OSError:
                continue
            self.process = p = QProcess(self)
            p.setStandardInputFile(str(self.now))
            p.setStandardErrorFile(QProcess.nullDevice())
            p.readyReadStandardOutput.connect(lambda p=p: p.kill() if p.bytesAvailable() > MOST else None)
            p.finished.connect(self.done)
            p.errorOccurred.connect(lambda e: self.done() if e == QProcess.ProcessError.FailedToStart else None)
            p.start(argv[0], argv[1:])
            QTimer.singleShot(200000, p, p.kill)

    def done(self, *_):
        p, path, self.process, self.now = self.process, self.now, None, None
        data = bytes(p.readAllStandardOutput().data()) if p.exitStatus() == QProcess.ExitStatus.NormalExit and p.exitCode() == 0 else b""
        p.deleteLater()
        answer = unpack(data)
        if answer:
            self.store(path.name, data)
        self.keep(path.name, self.stamp, answer)
        self.next()

    def store(self, name, data):
        try:
            self.kept.mkdir(mode=0o700, exist_ok=True)
            part = self.kept / ".part"
            part.write_bytes(data)
            os.utime(part, ns=(self.stamp, self.stamp))
            part.replace(self.kept / name)
        except OSError:
            pass    # it is read again next time

    def close(self):
        self.queue.clear()
        if p := self.process:
            self.process = None
            p.finished.disconnect()
            p.kill()
            p.waitForFinished(2000)
        self.deleteLater()


def tile(image, icon, ratio):
    """Every picture on the same quiet card, so that the grid stays even."""
    pixels = QPixmap(TILE * ratio)
    pixels.setDevicePixelRatio(ratio)
    pixels.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixels)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    card = QRectF(0, 0, TILE.width(), TILE.height())
    shape = QPainterPath()
    shape.addRoundedRect(card, 8, 8)
    p.fillPath(shape, ui.tint(.06))
    if image:
        p.setClipPath(shape)
        size = QSizeF(image.size()).scaled(card.size(), Qt.AspectRatioMode.KeepAspectRatio)
        place = QRectF(0, 0, size.width(), size.height())
        place.moveCenter(card.center())
        p.drawImage(place, image)
    else:
        place = QRect(0, 0, 32, 32)
        place.moveCenter(card.center().toPoint())
        p.setOpacity(.5)
        QIcon.fromTheme(icon).paint(p, place)
    p.end()
    return QIcon(pixels)


class Gallery(ui.ThemeWatch, QMainWindow):
    def __init__(self, reader, client, launch):
        super().__init__()
        self.reader, self.launch = reader, launch
        self.setWindowTitle(f"Screenshots of {client}")
        self.resize(900, 620)
        self.field = QLineEdit(placeholderText="Find text in the screenshots", clearButtonEnabled=True)
        self.field.setAccessibleName(self.field.placeholderText())
        self.field.addAction(QIcon.fromTheme("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.field.textChanged.connect(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName("Screenshots")
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setFrameShape(QListWidget.Shape.NoFrame)
        self.list.setIconSize(TILE)
        self.list.setGridSize(QSize(276, 214))
        self.list.setUniformItemSizes(True)
        self.list.viewport().setAutoFillBackground(False)
        self.list.itemActivated.connect(lambda item: self.open())
        self.list.currentItemChanged.connect(lambda *_: self.able())
        self.none = ui.label("", muted=True)
        self.none.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.opener = ui.button("Open", self.open, "document-open", main=True)
        self.copier = ui.button("Copy text", self.copy, "edit-copy", tip="Copy the text that was read from this picture. It can hold mistakes")
        self.setCentralWidget(ui.page(self.field, self.none, self.list,
                                      ui.box(self.opener, self.copier, 1, ui.button("Open folder", self.folder, "folder-open"), across=True),
                                      margins=16, gap=12))
        QShortcut(QKeySequence.StandardKey.Find, self, self.field.setFocus)
        self.items, self.seen = {}, None
        reader.read.connect(self.ready)
        self.fill()
        self.field.setFocus()

    def fill(self):
        """Show what is in the folder now."""
        chosen = self.chosen()
        self.list.clear()
        self.items = {}
        self.seen = self.state()
        for path, _ in self.seen:
            item = QListWidgetItem("")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(ui.plain(path.name))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.list.addItem(item)
            self.items[path.name] = item
            if path == chosen:
                self.list.setCurrentItem(item)
        for name in self.items:
            self.show_picture(name)
        self.reader.refresh()
        self.search()

    def state(self):
        return [(p, p.stat().st_mtime_ns) for p in self.reader.pictures()]

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.seen != self.state():
            self.fill()     # edited or deleted in another program

    def show_picture(self, name):
        image = self.reader.found.get(name, (0, None))[1]
        icon = "camera-video-symbolic" if Path(name).suffix.lower() in MOVING else "camera-photo-symbolic"
        self.items[name].setIcon(tile(image, icon, self.devicePixelRatioF()))

    def restyle(self):
        for name in self.items:
            self.show_picture(name)

    def ready(self, name):
        if name in self.items:
            self.show_picture(name)
            self.search()

    def text(self, name):
        return self.reader.found.get(name, (0, None, ""))[2]

    def search(self):
        words = [fold(w) for w in self.field.text().split()]
        shown = 0
        for name, item in self.items.items():
            text = self.text(name)
            all_of_it = fold(text) + "\n" + fold(name)
            match = all(w in all_of_it for w in words)
            item.setHidden(not match)
            shown += match
            when = time.strftime("%d %b %H:%M", time.localtime(self.mtime(item)))
            hit = next((l for l in text.splitlines() if words and words[0] in fold(l)), "")
            item.setText(when + "\n" + ui.plain(hit, 36))
        waiting = bool(self.reader.queue or self.reader.now)
        self.none.setText("" if shown else "Screenshots that you take on this client's desktop appear here." if not self.items else
                          "Still reading the screenshots…" if waiting else "No screenshot has this text.")
        self.none.setVisible(not shown)
        self.list.setVisible(bool(shown))
        if self.list.currentItem() and self.list.currentItem().isHidden():
            self.list.setCurrentItem(None)
        self.able()

    @staticmethod
    def mtime(item):
        try:
            return Path(item.data(Qt.ItemDataRole.UserRole)).stat().st_mtime
        except OSError:
            return 0

    def chosen(self):
        item = self.list.currentItem()
        return Path(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def able(self):
        path = self.chosen()
        self.opener.setEnabled(bool(path))
        self.copier.setEnabled(bool(path and self.text(path.name).strip()))

    def open(self):
        if path := self.chosen():
            self.launch(["xdg-open", str(path)])

    def copy(self):
        if path := self.chosen():
            QGuiApplication.clipboard().setText(self.text(path.name).strip())
            self.statusBar().showMessage("Copied. Check it against the picture: small letters are sometimes read wrong.", 8000)

    def folder(self):
        self.launch(["valcon-files" if Path("/usr/bin/valcon-files").exists() else "xdg-open", str(self.reader.shelf)])


# Twice the size reads much better. More than 4000 pixels across only takes longer.
WORKER = """
import glob, os, resource, subprocess, sys
resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
resource.setrlimit(resource.RLIMIT_CPU, (150, 150))
from PySide6.QtCore import QBuffer, QByteArray, QSize, Qt
from PySide6.QtGui import QImage, QImageReader
wide, high = int(sys.argv[1]), int(sys.argv[2])
buffer = QBuffer()
buffer.setData(QByteArray(sys.stdin.buffer.read()))
buffer.open(QBuffer.OpenModeFlag.ReadOnly)
reader = QImageReader(buffer)
reader.setDecideFormatFromContent(True)
reader.setAutoTransform(True)
image = reader.read()
if image.isNull():
    sys.exit(1)
fit, smooth = Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
small = image.scaled(image.size().scaled(wide, high, fit).expandedTo(QSize(1, 1)), Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
small = small.convertToFormat(QImage.Format.Format_RGB888)
w, h, step = small.width(), small.height(), small.bytesPerLine()
raw = bytes(small.constBits())
grey = image.convertToFormat(QImage.Format.Format_Grayscale8)
if 2 * max(grey.width(), grey.height()) <= 8000 and grey.width() <= 2600:
    grey = grey.scaled(grey.size() * 2, fit, smooth).convertToFormat(QImage.Format.Format_Grayscale8)
out = QBuffer()
out.open(QBuffer.OpenModeFlag.WriteOnly)
grey.save(out, "PGM")
known = {os.path.basename(p)[:-12] for p in glob.glob("/usr/share/tesseract-ocr/*/tessdata/*.traineddata")} - {"osd"}
known = sorted(known, key=lambda k: (k != "eng", k))
try:
    text = subprocess.run(["tesseract", "-", "-", "--psm", "3", "-l", "+".join(known)], input=bytes(out.data().data()), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=dict(os.environ, OMP_THREAD_LIMIT="1"), timeout=170).stdout
except (OSError, subprocess.TimeoutExpired):
    text = b""
text = b"\\n".join(l for l in text.replace(b"\\f", b"").splitlines() if l.strip())
sys.stdout.buffer.write(b"%d %d\\n" % (w, h) + b"".join(raw[y * step:y * step + w * 3] for y in range(h)) + text[:1 << 19])
"""
