"""Looking back: every connection since the traffic page was opened, and the days that were recorded."""
import csv
import datetime
import itertools
import os
import re
import time

import surface
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QComboBox, QSizePolicy, QWidget

from valcon_apps import tables, ui
from valcon_apps.ui import Role as Color
from valcon_apps.ui import box, button, label, plain

from .chart import MARGIN, SECONDS, Chart
from .model import size
from .rows import Role, Row, table
from .traffic import Record

COLUMNS = ("Time", "Lasted", "Program", "Talks to", "Service", "Encryption", "Received", "Sent")
SHOWN = 2000            # rows, the latest ones
READ = 500_000          # lines of a recorded day


def lasted(seconds):
    if seconds < 1:
        return f"{max(1, round(seconds * 1000))} ms"
    if seconds < 100:
        return f"{seconds:.1f} s" if seconds < 10 else f"{seconds:.0f} s"
    return f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} h"


class Entry:
    """A line of a recorded day: what one program and one computer said in one minute."""

    __slots__ = ("began", "program", "file", "incoming", "place", "address", "owner", "country", "about", "bytes", "seal", "count")

    def __init__(self, row):
        row = [*row, "", ""][:13]
        self.began = datetime.datetime.fromisoformat(row[0]).timestamp()
        self.program, self.file, way, self.place, self.address, self.owner, self.country, self.about = (plain(c, 500) for c in row[1:9])
        self.incoming, self.bytes = way == "Incoming", (int(row[9]), int(row[10]))
        self.seal, self.count = plain(row[11], 40), int(row[12] or 0)


def read_day(path):
    """The lines of a recorded day. Those that make no sense are left out."""
    found = []
    with open(path, newline="", errors="replace") as f:
        for line in itertools.islice(f, READ):
            try:   # each line by itself, so that a damaged one takes no others with it
                found += map(Entry, tables.read([line]))
            except (ValueError, IndexError, OverflowError, csv.Error):
                continue   # the names of the columns, or a damaged line
    return found


class Timeline(Chart):
    """Received and sent over the whole time that is shown. A click picks a part of it."""

    picked = Signal()

    def __init__(self):
        super().__init__(("received", "sent"), size, least=10_000)
        self.setAccessibleName("Traffic over the time that is shown")
        self.setToolTip("Click to show only this part of the time, and again to show all")
        self.setFixedHeight(96)
        self.start, self.step, self.part = 0.0, 1.0, None
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_time(self, start, end, entries):
        """entries are (when, received, sent)."""
        self.start, self.step = start, max(1.0, (end - start) / (SECONDS + 1))
        bins = [[0, 0] for _ in range(SECONDS + 1)]
        for when, received, sent in entries:
            spot = bins[min(SECONDS, max(0, int((when - start) / self.step)))]
            spot[0] += received
            spot[1] += sent
        self.show_values(bins)

    def moment(self, i):
        """When the step that is i steps back from the end began."""
        return self.start + (SECONDS - i) * self.step

    def when(self, i):
        return time.strftime("%H:%M" if self.step >= 60 else "%H:%M:%S", time.localtime(self.moment(i)))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            x = (event.position().x() - MARGIN) / max(1, self.width() - 2 * MARGIN)
            i = min(SECONDS, max(0, round((1 - x) * SECONDS)))
            around = self.moment(min(SECONDS, i + 2)), self.moment(max(0, i - 2)) + self.step
            self.part = None if self.part and self.part[0] <= self.moment(i) < self.part[1] else around
            self.update()
            self.picked.emit()

    def paintEvent(self, event):
        if self.part:
            a, b = (MARGIN + (self.width() - 2 * MARGIN) * min(1, max(0, (t - self.start) / self.step / SECONDS)) for t in (self.part[0], self.part[1] - self.step))
            p = QPainter(self)
            p.fillRect(QRectF(QPointF(a - 1, MARGIN), QPointF(b + 1, self.height() - MARGIN)), ui.tint(.16, Color.Highlight))
            p.end()
        super().paintEvent(event)


class History(QWidget):
    chosen = Signal(object)     # a connection, a line of a recorded day, or None

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.day = None             # the file of a recorded day, or None for what is counted now
        self.entries, self.rows = [], {}
        self.days = QComboBox()
        self.days.setAccessibleDescription("Time to look back at")
        self.days.activated.connect(self.turn)
        self.note = label("", muted=True, wrap=False)
        self.chart = Timeline()
        self.chart.picked.connect(self.fill)
        self.table = table("Traffic of each program", COLUMNS, wide=3)
        self.table.setRootIsDecorated(False)
        for i, w in ((0, 96), (1, 74), (2, 150), (4, 130), (5, 100), (6, 84), (7, 84)):
            self.table.setColumnWidth(i, w)
        self.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        self.table.header().sortIndicatorChanged.connect(lambda *_: self.sort())
        self.table.currentItemChanged.connect(lambda row, _old: self.chosen.emit(row.data(0, Role.UserRole) if row else None))
        top = ui.page(box(self.days, self.note, 1, button("Open the folder", page.open_recordings, "folder-open"), across=True), self.chart, margins=(16, 12, 16, 8))
        top.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)     # all other room is for the table
        self.setLayout(box(top, ui.Line(), self.table, gap=0))

    def find_days(self):
        """The recorded days, the newest first."""
        files = sorted((f for f in Record.FOLDER.glob("*.csv") if re.fullmatch(r"\d{4}-\d\d-\d\d", f.stem) and os.path.isfile(f)), reverse=True) \
            if os.path.isdir(Record.FOLDER) else []
        self.days.clear()
        self.days.addItem("Now: every connection", None)
        for f in files[:400]:
            self.days.addItem(f"Recorded on {f.stem}", str(f))
        self.days.setCurrentIndex(max(0, self.days.findData(str(self.day)) if self.day else 0))

    def open(self):
        self.find_days()
        self.turn()

    def turn(self, *_):
        """Show the time that the user chose."""
        path = self.days.currentData()
        self.day, self.chart.part = path, None
        self.clear()
        self.entries = []
        if path:
            try:
                self.entries = read_day(path)
            except OSError as e:
                ui.tell(self, "This day cannot be read", surface.reason(e))
        self.fill()
        self.chosen.emit(None)

    def clear(self):
        self.table.blockSignals(True)
        self.table.clear()
        self.table.blockSignals(False)
        self.rows = {}

    def fill(self):
        """Show what there is. Rows that stay are only updated."""
        traffic = self.page.traffic
        if not traffic:
            return
        links = self.entries if self.day else list(traffic.log)
        if self.day:
            start = datetime.datetime.combine(datetime.datetime.fromtimestamp(links[0].began).date(), datetime.time()).timestamp() if links else 0
            end = start + 86400
        else:
            start, end = max(traffic.began, links[0].began if len(links) == traffic.log.maxlen else 0), time.time()
        self.chart.show_time(start, end, ((link.began, *link.bytes) for link in links))
        if self.chart.part:
            a, b = self.chart.part
            links = [link for link in links if a <= link.began < b]
        words = self.page.window_.search.text().casefold().split()
        if words:
            links = [link for link in links if all(w in self.hay(link) for w in words)]
        many, what = len(links), "minutes with traffic" if self.day else "connections"
        links = links[-SHOWN:]
        self.note.setText(f"{many:,} {what}" + (f", the latest {SHOWN:,} are shown" if many > SHOWN else ""))
        before = len(self.rows)
        wanted = set(links)
        gone = [k for k in self.rows if k not in wanted]
        for link in gone:
            self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(self.rows.pop(link)))
        for link in links:
            if link not in self.rows or not self.day and not self.rows[link].done:
                self.put(link)
        if len(self.rows) != before or gone:
            self.sort()

    def sort(self):
        header = self.table.header()
        self.table.setSortingEnabled(False)
        self.table.sortItems(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def hay(self, link):
        if self.day:
            return " ".join((link.program, link.place, link.address, link.owner, link.about, link.seal)).casefold()
        return " ".join((link.app.title, link.place, link.address, self.page.traffic.owners.find(link.address)[0], link.service(), link.encryption(), link.fate())).casefold()

    def put(self, link):
        row = self.rows.get(link)
        if row is None:
            row = self.rows[link] = Row(self.table)
            row.done = False
            row.setData(0, Role.UserRole, link)
            if not self.day:
                row.setIcon(2, ui.program_icon(link.app.icon))
            for i in (1, 6, 7):
                row.setTextAlignment(i, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        clock = time.strftime("%H:%M" if self.day else "%H:%M:%S", time.localtime(link.began))
        if self.day:
            row.show((link.began, 0, link.program.casefold(), link.place, link.about, link.seal, *link.bytes),
                     (clock, "", link.program, link.place + (" (it called)" if link.incoming else ""), link.about, link.seal, *map(size, link.bytes)))
            return
        fate, long = link.fate(), max(0, link.ended - link.began) if link.ended else None
        # Only what was watched from the start has a length that is true.
        text = "open" if long is None else lasted(long) if link.watched or link.incoming else ""
        row.show((link.began, 1e12 if long is None else long, link.app.title.casefold(), link.place, link.service(), link.encryption(), *link.bytes),
                 (clock, text, link.app.title, link.place + (" (it called)" if link.incoming else ""), link.service(), fate or link.encryption(), *map(size, link.bytes)))
        row.done = bool(link.ended and time.time() - link.ended > 5)

    def tick(self):
        """Go on with what is counted now. A recorded day stays as it is."""
        if not self.day:
            self.fill()
