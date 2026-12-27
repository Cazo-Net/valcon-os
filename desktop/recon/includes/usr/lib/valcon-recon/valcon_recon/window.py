"""The recon window: start page, live map, tables, and the panel that asks before active steps."""
import contextlib
import datetime
import functools
import locale
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QTableView, QVBoxLayout, QWidget)

from valcon_ai.engagement import HOME, LOW, Damaged, create
from valcon_ai.scope import Scope, ScopeError
from valcon_ai.text import clean, line

# The pages about bug bounties and the finished report are loaded where they are used, because most starts of Recon don't need them.
from . import drafts, explain, findings, settings
from .hunt_look import ReportRow
from .look import SEVERITY, Code, Step, button, card, label, mark, surface, ui
from .map import STATES, Map
from .recon import AFTER, AGAIN, BEHIND, CAZO, CUT, FIRST, LISTS, LOOK, PAGES, REFUSED, SECOND, STAGES, Recon, sort_name, usual
from .space import FIELDS, Busy, Space, ways

HOURS = 8   # the longest that one tool may run
LONGEST = 10_000_000    # bytes of one line of a tool's output. A longer one is not a result
MOST = 2 << 30      # bytes of all its output. A hostile web server can make one check print a megabyte, and there are thousands of checks
PART = 1 << 16      # bytes of a tool's output that are read at once
KEEP = 60           # seconds until the results of a running tool are saved again
MOMENT = .1         # seconds that the window may spend on them before it looks after the user again
ICONS = {"ports": "plug-connected", "services": "message-circle", "web": "world", "checks": "shield-check"}
LOGO = "/usr/share/icons/hicolor/scalable/apps/valcon-recon.svg"


class Runner(QThread):
    """Runs one approved command, so that the window stays responsive."""
    ended = Signal(object)

    def __init__(self, space, number, argv, targets):
        super().__init__()
        limit, end = HOURS * 3600, space.scope.end
        if end:     # nothing goes on after the last approved day
            limit = max(1, min(limit, (datetime.datetime.combine(end, datetime.time.max) - datetime.datetime.now()).total_seconds()))
        self.space, self.job = space, (number, argv, targets, limit)

    def run(self):
        try:
            self.ended.emit(self.space.run(*self.job))
        except OSError as e:
            self.ended.emit({"result": clean(surface.reason(e))})

    def stop(self):
        """End the command, from another thread. It may not have started yet, so ask until it is over."""
        while not self.wait(100):
            self.space.stop()


class Issue(surface.Reached, QAbstractButton):
    """An issue in the panel: its severity as a lit point and as a word, its title, and where it is."""

    def __init__(self, issue, action):
        super().__init__()
        self.color, self.title = QColor(SEVERITY[issue["severity"]][0]), issue["title"]
        self.where = f"{issue['severity'].capitalize()}  ·  {issue['at']}"
        self.setText(self.title.replace("&", "&&"))
        self.setAccessibleName(f"{self.title}. {self.where}")
        self.setToolTip(issue["at"].replace("<", "‹"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda: action())

    def sizeHint(self):
        return QSize(200, 62)

    def paintEvent(self, _event):
        paint, tones = QPainter(self), surface.Tones(self)
        box = QRectF(self.rect())
        surface.sheet(paint, box, tones, 11, 13, lift=.04 if self.underMouse() else 0, focus=self.hasFocus())
        middle = QPointF(24, box.center().y())
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(self.color)
        paint.drawEllipse(middle, 5, 5)
        inside = box.adjusted(46, 8, -14, -8)
        for font, color, text, where in ((surface.sized(1, 600), tones.loud, self.title, Qt.AlignmentFlag.AlignTop),
                                         (surface.sized(.86), tones.quiet, self.where, Qt.AlignmentFlag.AlignBottom)):
            paint.setFont(font)
            paint.setPen(color)
            paint.drawText(inside, where, QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, round(inside.width())))


class Table(QTableView):
    """A table whose columns share the room that there is. It scrolls sideways only where that is less than they need."""

    def __init__(self, widths):
        super().__init__()
        self.widths = widths

    def resizeEvent(self, event):
        super().resizeEvent(event)
        room = max(1, self.viewport().width() / sum(self.widths))
        for x, width in enumerate(self.widths[:-1]):        # the last one takes the rest
            self.setColumnWidth(x, int(width * room))


class Rows(QAbstractTableModel):
    """What a table shows. It works out only the rows on screen, because a large company has thousands of hosts."""

    def __init__(self, names, marked, texts, parent):
        """texts returns the texts and the severity for one of the things in the table. marked is the column with its mark."""
        super().__init__(parent)
        self.names, self.marked, self.texts, self.things = names, marked, texts, []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.things)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.names)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.names[section]
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            text = self.texts(self.things[index.row()])[0][index.column()]
            return text if role == Qt.ItemDataRole.DisplayRole else text.replace("<", "‹")
        if role == Qt.ItemDataRole.DecorationRole and index.column() == self.marked:
            severity = self.texts(self.things[index.row()])[1]
            return mark(severity) if severity else None
        return None

    def put(self, things):
        """Rows come and go at the end, so that the table keeps its place and its selection."""
        old, new = len(self.things), len(things)
        if new > old:
            self.beginInsertRows(QModelIndex(), old, new - 1)
            self.things = things
            self.endInsertRows()
        elif new < old:
            self.beginRemoveRows(QModelIndex(), new, old - 1)
            self.things = things
            self.endRemoveRows()
        self.things = things
        if new:
            self.dataChanged.emit(self.index(0, 0), self.index(new - 1, len(self.names) - 1))


class Window(ui.ThemeWatch, QMainWindow):
    def __init__(self, folder=None, explainer=None, bounty=False):
        super().__init__()
        self.setWindowTitle(ui.names.name("recon"))
        self.setWindowIcon(QIcon.fromTheme("valcon-recon", QIcon(LOGO)))
        self.resize(1320, 820)
        self.space = self.recon = self.runner = self.source = None
        self.filling = self.changed = False     # changed: read() has found something that is not shown yet
        self.again = 0      # when it may show that
        self.queue, self.stage, self.stopped, self.picked, self.words = [], None, False, ("", None), {}
        self.typing, self.unsaved, self.restored = None, {}, set()      # the open form of a finding, and the texts that wait for their form
        self.explainer = explainer or explain.Explainer()
        self.explainer.more.connect(self.on_words)
        self.explainer.ended.connect(self.on_words_end)
        self.reader = QTimer(self, interval=250)
        self.reader.timeout.connect(self.watch)
        self.reader.timeout.connect(self.read)
        self.reader.timeout.connect(self.keep)
        self.awake, self.kept = self.asleep(), time.monotonic()
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.pages.addWidget(self.make_start())
        self.pages.addWidget(self.make_main())
        if folder:
            self.open(folder)
        else:
            self.fill_start()
        if bounty:
            self.start_bounty()

    # Start page

    def make_start(self):
        self.clients = ui.rows("Clients", large=True)
        self.clients.itemActivated.connect(lambda item: self.open(item.data(Qt.ItemDataRole.UserRole)))
        self.clients.itemClicked.connect(lambda item: self.open(item.data(Qt.ItemDataRole.UserRole)))
        self.known = ui.Card(self.clients, margins=6)
        form = QFormLayout()
        form.setSpacing(9)
        self.fields = [QLineEdit() for _ in FIELDS]
        for f, (name, hint) in zip(self.fields, FIELDS):
            f.setPlaceholderText(hint)
            form.addRow(name, f)
        self.form_error = label("", "strong")
        self.form_error.hide()
        self.form = ui.Sides(
            ui.Card(label("New client", "heading"), label("Enter only what the client has approved in writing.", "muted"), form, self.form_error, 1,
                    ui.box(1, button("Create workspace", self.create, main=True), across=True), gap=12),
            ui.points(("shield-check", "Only what is approved", "Valcon refuses every target that the client has not approved."),
                      ("hand-stop", "It asks before it connects", "First it only looks names up. Then you choose what is tested."),
                      ("report", "It ends in a report", "Confirm what you found, and get a PDF for the client.")))
        self.new_button = surface.Button("New client", lambda: self.form.setVisible(not self.form.isVisible()), "plus")
        return ui.Opening("globe", "See what the internet sees",
                          "Each client has a workspace of its own. Scans for one client cannot see another client's data.",
                          self.known, self.form, actions=[self.new_button, surface.Button("Start a bug bounty", self.start_bounty, "bug")])

    def fill_start(self):
        self.clients.clear()
        found = sorted(HOME.glob("*/scope.toml"), key=lambda p: p.stat().st_mtime, reverse=True) if HOME.is_dir() else []
        for path in found[:50]:
            try:
                s = Scope.load(path)
                name, note = s.client, ", ".join(s.targets[:6]) + (" ..." if len(s.targets) > 6 else "")
            except (ScopeError, OSError):
                name, note = path.parent.name, "Its scope file cannot be read"
            self.clients.addItem(ui.row(line(name, 80), line(note, 200), "briefcase", path.parent))
        self.known.setVisible(bool(found))
        self.clients.setFixedHeight(min(6, len(found)) * (self.clients.sizeHintForRow(0) + 2) + 2 if found else 1)
        self.form.setVisible(not found)
        self.new_button.setVisible(bool(found))

    def create(self):
        try:
            self.open(create(*(f.text() for f in self.fields)).folder)
        except (ScopeError, OSError) as e:
            self.form_error.setText(clean(surface.reason(e)))
            self.form_error.show()

    @functools.cached_property
    def bounty(self):
        """The pages about bug bounties, built when they are first needed."""
        from .bounty_page import Start
        page = Start(HOME)
        page.left.connect(self.go_back)
        page.opened.connect(self.begin_bounty)
        page.resumed.connect(self.resume)
        self.pages.addWidget(page)
        return page

    def start_bounty(self):
        self.pages.setCurrentWidget(self.bounty)
        self.bounty.open_first()

    def begin_bounty(self, folder, sealed):
        if not sealed:
            self.open(folder)
            return
        self.fill_start()
        self.pages.setCurrentIndex(0)
        try:
            subprocess.Popen(["valcon-client", str(folder)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as e:
            self.tell("The sealed workspace did not open", clean(surface.reason(e)))

    def open(self, folder):
        space = None
        try:
            space = Space(folder)
            recon = Recon(space)
        except (ScopeError, OSError, Busy) as e:
            if space:
                space.close()
            self.tell("This client cannot be opened", clean(surface.reason(e)))
            if self.recon is None:
                self.fill_start()
            return
        self.leave()
        self.space, self.recon, self.words = space, recon, {}
        self.client.setText(line(space.scope.client, 60))
        self.setWindowTitle(f"{line(space.scope.client, 60)} - {ui.names.name('recon')}")
        self.approved.setText("Approved: " + line(", ".join(space.scope.targets), 120))
        self.approved.setToolTip("\n".join(space.scope.targets + [f"Not {e}" for e in space.scope.exclude]))
        self.map.show_recon(self.recon)
        self.pages.setCurrentIndex(1)
        self.pick("")
        self.refresh()
        self.go.setFocus()
        if recon.damaged:
            self.tell("The last scan can't be read", f"Its file is damaged. It was kept as {recon.damaged.name}, and the client is open without it.")

    def leave(self):
        if self.space:
            if self.recon.unsaved:      # there may be room on the disk by now
                with contextlib.suppress(OSError):
                    self.recon.save()
            self.space.close()
            self.space = None
            self.typing, self.unsaved, self.restored = None, {}, set()

    # Main page

    def make_main(self):
        self.back = surface.Button("", self.go_back, "arrow-left", name="Back to the clients")
        self.client, self.approved = surface.Line("", 1.35, 600, "loud"), surface.Line("", .88, tone="quiet")
        self.views = surface.Segments([(0, "Map"), (1, "Hosts"), (2, "Issues")])
        self.views.setAccessibleName("What to show")
        self.report_button = surface.Button("Report", self.report, "report")
        self.go = surface.Button("Start scan", self.start_or_stop, main=True)
        self.steps = {s.key: Step(s.title, s.tool, s.does) for s in STAGES}
        self.map = Map()
        self.map.picked.connect(self.pick)
        self.hosts = self.table(("Host", "State", "Address", "Open ports", "Web", "Reported"), 5, self.host_row, (180, 190, 115, 105, 110, 160))
        self.issues = self.table(("Severity", "Reported issue", "Where", "In the report"), 0, self.issue_row, (100, 270, 310, 100))
        self.hosts.setAccessibleName("Hosts")
        self.issues.setAccessibleName("Reported issues")
        self.view = QStackedWidget()
        for w in (self.map, *(ui.Card(t, margins=(8, 6, 8, 12)) for t in (self.hosts, self.issues))):
            self.view.addWidget(w)
        self.views.chosen.connect(self.view.setCurrentIndex)
        self.views.show_value(0)
        self.panel = ui.box(gap=10)
        self.side = ui.Scroll(ui.page(self.panel, 1, margins=(2, 0, 12, 12)))
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return ui.page(ui.box(self.back, ui.box(self.client, self.approved, gap=1), self.views, self.report_button, self.go, across=True, gap=12),
                       ui.Card(*self.steps.values(), across=True, margins=0, gap=0), ui.box(self.view, self.side, across=True, gap=14),
                       margins=(18, 14, 10, 16), gap=14)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.side.setFixedWidth(max(300, min(400, round(self.width() * .3))))

    def table(self, names, marked, texts, widths):
        t = Table(widths)
        t.setModel(Rows(names, marked, texts, t))
        t.selectionModel().selectionChanged.connect(lambda *_: self.from_table(t))
        t.verticalHeader().hide()
        t.setShowGrid(False)
        t.setFrameShape(QFrame.Shape.NoFrame)
        for w in (t, t.horizontalHeader()):     # both stand on a lit card
            w.viewport().setAutoFillBackground(False)
        t.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        t.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        t.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        t.setTabKeyNavigation(False)
        t.horizontalHeader().setStretchLastSection(True)
        t.horizontalHeader().setHighlightSections(False)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        t.verticalHeader().setDefaultSectionSize(36)
        return t

    def restyle(self):
        if self.recon:
            self.refresh()

    def add(self, *parts):
        """Put widgets and layouts below what the panel shows already. Only its main button is as wide as the panel."""
        for w in parts:
            if not isinstance(w, QWidget):
                self.panel.addLayout(w)
            elif isinstance(w, QPushButton) and not w.isDefault():
                self.panel.addWidget(w, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                self.panel.addWidget(w)

    def add_back(self, text, host):
        self.panel.addWidget(surface.Button(line(text, 40), lambda: self.pick(host), "arrow-left"), 0, Qt.AlignmentFlag.AlignLeft)

    def go_back(self):
        if self.runner:
            self.tell("A scan is running", "Stop the scan before you leave this client.")
            return
        if not self.may_leave():
            return
        hunting = self.recon is not None and self.recon.program is not None
        self.leave()
        self.recon = self.map.recon = None
        self.setWindowTitle(ui.names.name("recon"))
        self.fill_start()
        if hunting:         # back to where it was opened
            from .bounty_page import MINE
            self.pages.setCurrentWidget(self.bounty)
            self.bounty.show_tab(MINE)
        else:
            self.pages.setCurrentIndex(0)

    # Reports to a bug bounty program

    def write(self, draft):
        if self.bounty.write(self.space.folder, draft, guest=True):
            self.pages.setCurrentWidget(self.bounty)

    def write_about(self, i):
        """The report that an issue has already, or a new one that begins with what the scan said."""
        new = drafts.from_issue(i)
        self.write(next((d for d in drafts.every(self.space.folder) if (d.issue, d.given) == (new.issue, new.given)), new))

    def resume(self):
        self.pages.setCurrentIndex(1)
        self.refresh()
        if self.picked[0] == "drafts":
            self.show_drafts()

    def show_drafts(self):
        """The hunter's reports to this program."""
        self.clear_panel()
        self.picked = ("drafts", None)
        self.add_back("Back", "")
        written = drafts.every(self.space.folder)
        self.add(label("Your reports", "heading"))
        if not written:
            self.add(label("None yet. Open a lead from the scan and choose \"Write a report\", or start with an empty one for what you found by hand.", "muted"))
        else:
            states = {"draft": ("Draft", ""), "sending": ("Did it arrive?", "warm")}
            self.add(ui.Card(*(ReportRow(d.title or "Without a title", d.day or d.changed[:10], d.severity, *states.get(d.state, ("Sent", "")), action=lambda d=d: self.write(d))
                               for d in written), margins=(2, 6, 2, 6), gap=0))
        self.add(button("New report", lambda: self.write(drafts.Draft()), main=True))
        self.add(button("Make a PDF instead", self.report_pdf))

    # Scanning

    def start_or_stop(self):
        if self.runner:
            self.stopped = True
            self.go.setEnabled(False)
            threading.Thread(target=self.runner.stop, daemon=True).start()
            return
        try:
            self.recon.begin()
            self.space.log("approved", scan="lookup", targets=self.space.scope.targets)
        except (ScopeError, OSError) as e:
            self.problem(e)
            return
        self.words = {}
        self.map.show_recon(self.recon)
        self.pick("")
        self.follow(FIRST)

    def tell(self, title, text):
        box = QMessageBox(QMessageBox.Icon.Warning, title, "", parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        box.exec()

    def problem(self, e):
        self.tell("Nothing was started", clean(surface.reason(e)))

    def finish(self, stage, result):
        """Note how a stage ended. The map stays on the screen even if it cannot be saved."""
        try:
            self.recon.finish(stage, result)
        except OSError as e:
            self.queue = []
            self.tell("The results could not be saved", f"{clean(e.strerror or str(e))}. They stay on the screen. Recon tries again when you close this window or scan again, so make sure first that it can write there.")

    def follow(self, stages):
        self.queue, self.stopped = list(stages), False
        self.advance()

    def advance(self):
        """Start the next stage, or finish."""
        while self.queue and not self.stopped:
            stage = self.stage = self.queue.pop(0)
            try:
                self.space.reload_scope()  # it may have been edited, or have ended, since the last stage
                argv, targets = self.recon.command(stage)
                if not targets:
                    self.finish(stage, "nothing to do")
                    continue
                if not shutil.which(argv[0], path="/usr/local/bin:/usr/bin:/bin"):
                    self.finish(stage, f"{stage.tool} is not installed")
                    self.need(stage)
                    continue
                self.launch(stage, argv, targets)
                return
            except (ScopeError, OSError) as e:
                self.finish(stage, line(e))
                self.queue = []
                self.problem(e)
                break
        self.stage = None
        self.refresh()
        if self.waiting():
            self.review()

    def need(self, stage):
        """Nothing is tested unless the approved names were looked up again."""
        if stage is AGAIN and self.recon.done["again"] != "done" and not self.stopped:
            self.queue = []
            self.problem(f"The approved names could not be looked up again: {self.recon.done['again']}")

    def launch(self, stage, argv, targets):
        self.stage = stage
        number = self.recon.numbers[stage.key] = self.space.next_run()
        try:
            self.space.log("started", run=number, command=argv, targets=targets)
        except OSError as e:   # a scan that cannot be written down does not run
            self.queue, self.stage = [], None
            self.recon.done[stage.key] = line(e)
            self.problem(e)
            self.refresh()
            return
        with contextlib.suppress(OSError):      # finish() says it
            self.recon.save(stage)
        self.awake, self.kept = self.asleep(), time.monotonic()
        self.source, self.rest, self.offset = self.space.runs_dir / f"{number:03d}-{argv[0]}.txt", b"", 0
        self.runner = Runner(self.space, number, argv, targets)
        self.runner.ended.connect(self.on_ended)
        self.runner.start()
        self.reader.start()
        self.refresh()

    @staticmethod
    def asleep():
        """How many seconds this computer has slept since it started."""
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)

    def watch(self):
        """Notice what a tool doesn't tell: that it could not reach anything for a while. And end it with the approval, also after a sleep."""
        r, scope = self.recon, self.space.scope
        if scope.end and datetime.date.today() > scope.end and not self.stopped:
            self.start_or_stop()
            self.stopped = f"the approval ended on {scope.end}"
        with contextlib.suppress(OSError):
            if not self.stopped and self.source.stat().st_size > MOST:
                self.start_or_stop()
                self.stopped = "it was stopped, because its output would fill the disk. A host may send too much on purpose"
        if r.trouble or self.stage is CAZO:
            return
        now = ways(r.ways)
        if self.asleep() - self.awake > 2:
            r.trouble = "this computer slept during it"
        elif any(old and old != now[a] for a, old in r.ways.items()) or r.ways and not any(now.values()):
            r.trouble = "this computer's network connection was lost or changed"
        else:
            with contextlib.suppress(OSError):
                if shutil.disk_usage(self.space.runs_dir).free < LOW:
                    r.trouble = "the disk was full"

    def keep(self):
        """Save what the running tool has found so far, for the case that Recon crashes or the user logs out."""
        now = time.monotonic()
        if now - self.kept > KEEP:
            with contextlib.suppress(OSError):
                self.recon.save(self.stage)
            self.kept = now

    def read(self, last=False):
        """Take in what the running tool has printed since the last look, but no longer than a moment. Returns if that was all."""
        if self.stage is CAZO:
            return True     # its result comes as a whole, at the end
        new, end = b"", time.monotonic() + MOMENT
        try:
            with open(self.source, "rb") as f:
                f.seek(self.offset)
                while new := f.read(PART):
                    self.offset += len(new)
                    *lines, self.rest = (self.rest + new).split(b"\n")
                    if len(self.rest) > LONGEST:
                        self.rest = b"{!"       # its end will not be read as a result either, and it is counted as lost
                    for text in lines:
                        self.changed = bool(self.recon.feed(self.stage, text.decode(errors="replace"))) or self.changed
                    if time.monotonic() > end:
                        break
        except OSError:
            self.recon.lost += last     # nothing was read, so it can't be called done
            return True
        if last and not new and self.rest:
            self.changed = bool(self.recon.feed(self.stage, self.rest.decode(errors="replace"))) or self.changed
            self.rest = b""
        now = time.monotonic()
        if (self.changed or self.recon.percent is not None) and now >= self.again:
            self.refresh(self.changed)
            self.changed, took = False, time.monotonic() - now
            self.again = now + 6 * took     # in a large company it takes longer, and must leave time for the user
        return not new

    def on_ended(self, record):
        if not self.runner:
            return      # the window was closed
        self.watch()
        self.reader.stop()
        self.runner.wait()
        if not self.read(last=True):
            QTimer.singleShot(0, lambda: self.on_ended(record))
            return
        result = self.stopped if isinstance(self.stopped, str) else "stopped" if self.stopped else "done" if record["result"] == "exit 0" else record["result"]
        if result.startswith("exit "):
            result = self.reason() or result
        self.runner = None
        self.go.setEnabled(True)
        self.finish(self.stage, result)
        result = self.recon.done[self.stage.key]
        with contextlib.suppress(OSError):   # finish() says it
            self.space.log("finished", stage=self.stage.key, result=result)
        if self.stage is CAZO:
            if result == "done":
                try:
                    self.recon.take_cazo(self.recon.numbers["cazo"])
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                    self.finish(CAZO, f"the answer could not be read: {line(e, 100)}")
            self.stage = None
            self.refresh()
            self.pick("")
            return
        self.need(self.stage)
        self.advance()

    def reason(self):
        """The last thing a failed tool said that is not a result."""
        try:
            with open(self.source, "rb") as f:
                size = f.seek(0, 2)
                f.seek(max(0, size - (1 << 20)))    # a scan's output can be very long
                text = f.read().decode(errors="replace")
        except OSError:
            return ""
        if size > 1 << 20:
            text = text.partition("\n")[2]
        said = [t for t in clean(text).splitlines() if t.strip() and not t.startswith("{")]
        fatal = [t for t in said if re.match(r"\[FTL\]|Error: |panic: |fatal error: ", t)]    # some print how to use them after it
        return line((fatal or said)[-1], 160) if said else ""

    def ask_cazo(self):
        """Offer a scan by CAZO's servers. It is asked for each time, because it sends the domain's name away."""
        self.clear_panel()
        self.picked = ("cazo", None)
        saved, domains = settings.load(), self.recon.cazo_domains()
        self.add(label("Scan with CAZO EASM", "heading"))
        if not domains:
            self.add(label("CAZO's servers scan a whole domain, so the client must have approved the domain and all its "
                                       "subdomains, with none excluded. That is not so for this client, or it is a bug bounty program.", "muted"))
            return
        self.add(label("CAZO's servers scan the domain from outside, and the issues they report are added to this map.", "muted"))
        self.add(card(label("This sends to CAZO", "strong"), label("The domain's name, and nothing else. No finding, host or client "
                                  "name from this workspace is sent. CAZO keeps the scan in your account, and it may use scan credits.")))
        domain, server = QComboBox(), QLineEdit(saved["server"])
        domain.addItems(domains)
        server.setPlaceholderText("https://.../api/v1")
        form = QFormLayout(fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Domain", domain)
        form.addRow("Server", server)
        self.add(form)

        def start(left=None):
            try:
                argv, targets = self.recon.cazo_command(left[1] if left else domain.currentText(), server.text().strip(), left and left[0])
            except ScopeError as e:
                self.problem(e)
                return
            if self.runner or not server.text().strip():
                return
            if not shutil.which("valcon", path="/usr/local/bin:/usr/bin:/bin"):
                self.problem("The valcon command is not installed.")
                return
            try:
                settings.save(saved | {"server": server.text().strip()})
                self.space.log("approved", scan="CAZO EASM", targets=targets, server=server.text().strip(), **({"resume": left[0]} if left else {}))
                self.stopped, self.picked = False, ("host", "")
                self.launch(CAZO, argv, targets)
            except OSError as e:
                self.problem(e)
        yes, buttons = button("Send the name and scan", lambda: start(), main=True), []
        if left := self.recon.cazo_left():
            # valcon stops waiting after some hours, or was stopped. A new scan may use credits again.
            buttons.append(button("Wait for that scan", lambda: start(left)))
            self.add(card(label("A scan is still with CAZO", "strong"), label(f"Scan {left[0]} of {left[1]} was started from here, and its results are not "
                                  "in this map. Waiting for it starts no new scan.")))
            self.add(buttons[0])
        buttons.append(yes)
        for each in buttons:
            each.setEnabled(False)
        QTimer.singleShot(700, lambda: self.picked[0] == "cazo" and [each.setEnabled(True) for each in buttons])
        self.add(yes)
        self.add(label("You need an API key. Save it once in a terminal with: valcon login", "small"))

    # The report

    def report(self):
        """A hunter reports to the program's platform. A client gets a PDF."""
        if self.recon.program:
            self.show_drafts()
        else:
            self.report_pdf()

    def report_pdf(self):
        """One click makes the PDF and opens it. The panel then offers changes."""
        try:
            nothing = not self.space.findings()
        except Damaged:
            nothing = True
        if nothing and self.recon.issues:
            self.show_report()      # nobody has confirmed anything yet, or the list is damaged. It says so
        else:
            self.write_report()

    def summary(self):
        """The tester's own summary, or one made from the records."""
        from . import report
        path = self.space.folder / "summary.txt"
        own = path.read_text() if path.exists() else ""
        return own if own.strip() else report.draft(self.space, self.recon)

    def write_report(self):
        from . import report
        try:
            if findings.not_checked(self.space, findings.to_look_at(self.space, self.recon, self.summary())):
                self.show_report()      # it shows the lines
                return
            path = report.make(self.space, self.recon, self.summary(), settings.load())
            if findings.not_checked(self.space, findings.to_look_at(self.space, self.recon, self.summary())):
                path.unlink()       # Hakyon added something while the report was being made
                self.show_report()
                return
        except (OSError, ValueError) as e:
            self.show_report()
            self.tell("The report was not written", clean(surface.reason(e)))
            return
        self.show_report(path)
        self.open_file(path)

    def open_file(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def show_report(self, path=None):
        from . import report
        self.clear_panel()
        self.picked = ("report", None)
        self.add(label("Report", "heading"))
        try:
            brand, found = settings.load(), findings.ranked(self.space)
        except Damaged as e:
            self.add(label(clean(str(e)), "strong"))
            return
        doubts = {f["id"]: findings.doubts(f, self.recon) for f in found}
        open_points = sum(map(bool, doubts.values()))
        if path:
            self.add(card(label(f"{path.name} is ready", "strong"),
                                      label(f"It is in {path.parent}. Read it before you send it.", "small")))
            self.add(button("Open it", lambda: self.open_file(path)))
        elif not found and self.recon.issues:
            self.add(label("You have not confirmed any issue yet, so the report would have no findings. "
                                       "Open an issue, check it, and add it to the report.", "muted"))
            self.add(button("Show the issues", lambda: self.pick("")))
        self.add(label(f"{len(found)} confirmed finding{'' if len(found) == 1 else 's'}. Only issues that you confirmed are included.", "muted"))
        looked = findings.to_look_at(self.space, self.recon, self.summary())
        new = findings.not_checked(self.space, looked)
        if new:
            self.add(label("There is no new PDF yet. Some lines or pictures need your look first. They are at the end of this page, with a box to tick.", "strong"))
        if open_points:
            self.add(label(f"{open_points} {'needs' if open_points == 1 else 'need'} another look before the report goes out.", "strong"))
        self.add(*(ReportRow(f["title"], " ".join(doubts[f["id"]]) or f["target"], f["severity"], "Fixed" if f.get("fixed") else "",
                             action=lambda f=f: self.edit(f)) for f in found))
        for key, f in self.unsaved.items():
            again = None if isinstance(key, int) else self.still_there(key)
            if again:
                action = lambda f=f, i=again, k=key: self.write_finding(f, i, key=k)
            elif isinstance(key, int):
                action = lambda f=f, n=key: self.write_finding(f, number=n)
            else:       # the last scan didn't report it, so the tester says where it is
                action = lambda f=f, k=key: self.write_finding(f, number=0, key=k)
            self.add(ReportRow(f["title"] or "Without a title", "You haven't saved this text yet", f["severity"], "Not saved", "warm", action=action))
        self.add(button("Add a finding of your own", self.edit))
        self.add(label("Summary for the client", "small"))
        summary = QPlainTextEdit()
        summary.setAccessibleName("Summary for the client")
        summary.setPlaceholderText("What you tested, what matters most, and what the client should do first.")
        summary.setFixedHeight(140)
        summary.setTabChangesFocus(True)
        saved = self.space.folder / "summary.txt"
        summary.setPlainText(self.summary())
        self.add(summary)
        form, fields = QFormLayout(), {}
        for key, name, hint in (("company", "Company", "Your company"), ("tester", "Tester", "Your name"),
                                ("contact", "Contact", "Email or phone"), ("colour", "Colour", "#C46618"), ("logo", "Logo", "PNG, JPEG or SVG file")):
            fields[key] = QLineEdit(brand[key])
            fields[key].setPlaceholderText(hint)
            form.addRow(name, fields[key])
        self.add(label("Your branding, used for every client", "small"))
        self.add(form)

        def choose():
            path, _ = QFileDialog.getOpenFileName(self, "Choose a logo", "", "Images (*.png *.jpg *.jpeg *.svg *.webp)")
            if path:
                fields["logo"].setText(path)
        self.add(button("Choose a logo", choose))

        tick = self.ask_to_look(new) if new else None

        def write():
            words = summary.toPlainText()
            try:
                if tick and tick.isChecked():
                    findings.set_checked(self.space, looked)
                # Text that nobody changed is not kept, so that it follows the findings.
                saved.write_text("" if words.strip() == report.draft(self.space, self.recon).strip() else words)
                settings.save(brand | {k: f.text().strip() for k, f in fields.items()})
            except OSError as e:
                self.tell("The report was not written", clean(surface.reason(e)))
                return
            self.write_report()
        create = button("Create it again" if path else "Create PDF", write, main=True)
        if tick:
            create.setEnabled(False)
            tick.toggled.connect(create.setEnabled)
        self.add(create)

    def ask_to_look(self, new):
        """Show what the tester has not seen yet of the lines that can hold something secret, and of the pictures. Returns the box to tick."""
        self.add(label("Look at these lines first", "heading"))
        self.add(label("They hold stars or a word such as password, or they stand below one. Valcon covers what it recognizes, but it can miss a part. "
                       "Stars can also stand where the client needs your test input to repeat the steps. Open a finding to change its text.", "muted"))
        for number, title, rows in new:
            self.add(label(f"F{number}. {line(title, 120)}" if number else title, "strong"))
            names = {}
            for name, row, _ in rows:
                if name == findings.PICTURE:
                    self.add(button(f"Look at {line(row, 60)}".replace("&", "&&"), lambda n=row: self.show_picture(n)))
                else:
                    names.setdefault(name, []).append(line(row, findings.LONGEST))
            for name, some in names.items():
                self.add(label(name, "small"), Code("\n".join(some)))
            if number:
                self.add(button(f"Open F{number}", lambda n=number: self.edit(next(f for f in findings.every(self.space) if f["id"] == n))))
        if any(name == findings.PICTURE for *_, rows in new for name, *_ in rows):
            self.add(label("Valcon can't read pictures. Look at them for passwords and personal data.", "strong"))
        tick = QCheckBox("I checked this")
        self.add(tick)
        return tick

    def show_picture(self, name):
        """A picture as the report shows it. The sandbox opens it, because it can come from anywhere."""
        try:
            w, h, data = findings.pixels(self.space.folder / findings.PICTURES / Path(name).name)
        except ValueError as e:
            self.tell("The picture can't be shown", clean(str(e)))
            return
        shown, scroll = QLabel(), QScrollArea()
        shown.setPixmap(QPixmap.fromImage(QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)))
        shown.setAccessibleName(line(name, 80))
        scroll.setWidget(shown)
        box = QDialog(self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setWindowTitle(line(name, 80))
        inside = QVBoxLayout(box)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(scroll)
        room = self.screen().availableSize()
        box.resize(min(w + 24, room.width() * 9 // 10), min(h + 24, room.height() * 9 // 10))
        box.open()

    def confirm(self, i):
        """The tester has checked an issue: take their words for the report."""
        shown = drafts.mask("\n".join(findings.shown(i)))
        refs = "\n".join([*i.get("numbers", []), *i["links"]])
        self.write_finding({"title": i["title"], "severity": i["severity"], "about": i["about"], "fix": i["fix"], "steps": findings.first_step(i), "proof": shown, "refs": refs}, issue=i)

    def edit(self, finding=None):
        """Change a finding, or write one that no scan reported."""
        self.write_finding(finding or {"severity": "medium"}, number=finding["id"] if finding else 0)

    def write_finding(self, f, issue=None, number=None, key=None):
        """The form for one finding: of an issue that was just confirmed, of the finding with this number, or of a new one (0).

        key is where its unsaved text waits, if the issue that it began with is gone.
        """
        self.clear_panel()
        if key and not issue:
            f = f | {"target": f.get("target") or key[2], "from": [findings.source(key, f.get("alone") and key[:3] not in self.recon.several)]}
            self.unsaved[key] = f
        key = key or (tuple(findings.origin(issue)) if issue else number)
        self.picked = ("finding", key)
        f = self.unsaved.pop(key, f)
        self.add(label("Add to the report" if not number else f"Finding F{number}", "heading"))
        self.add(label("The client reads this. " + ("The text comes from the check's author, so put it in your own words." if issue else
                                                    "Write it so that someone who has never seen this system can follow it."), "muted"))
        if number:
            self.add(*(label(x, "strong") for x in findings.doubts(f, self.recon)))
        title, severity, target = QLineEdit(maxLength=250), QComboBox(), QLineEdit(f.get("target", ""))
        title.setText(f.get("title", ""))
        title.setPlaceholderText("Anyone can read the shop's passwords")
        target.setPlaceholderText("https://...")
        severity.addItems([s.capitalize() for s in SEVERITY])
        severity.setCurrentText(f["severity"].capitalize())
        form = QFormLayout(fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Title", title)
        form.addRow("Severity", severity)
        own = not issue and not f.get("run")     # only the tester knows where it is
        if own:
            form.addRow("Where", target)
        self.add(form)
        if not own:
            self.add(Code(issue["at"] if issue else f["target"]))
        texts = {}
        for name, words, hint, high in findings.TEXTS:
            self.add(label(words, "small"))
            t = texts[name] = QPlainTextEdit(f.get(name, ""))
            t.setPlaceholderText(hint)
            t.setAccessibleName(words)
            t.setFixedHeight(high)
            t.setTabChangesFocus(True)
            self.add(t)
            if name == "steps" and "****" in f.get(name, ""):
                self.add(label("The stars cover what looks like a password or key. If it was your own test input, such as a script tag, write it back, or nobody can repeat the steps.", "small"))
        also = {}
        if issue and (same := self.recon.same(issue)):
            self.add(label("These may be the same weakness. Tick those that you checked, and they become part of this finding.", "small"))
            for i in same[:50]:
                also[tuple(findings.origin(i))] = w = QCheckBox(line(i["at"] if i["title"] == issue["title"] else f"{i['title']}: {i['at']}", 80).replace("&", "&&"))
                w.setToolTip(f"{i['title']}\n{i['at']}".replace("<", "‹"))
                w.setChecked(tuple(findings.origin(i)) in f.get("ticked", []))
                self.add(w)
        shots = {}
        there = findings.pictures(self.space.folder)
        chosen = [n for n in f.get("pictures", []) if n in there]
        if there:
            self.add(label("Pictures for the report", "small"))
        for n in chosen + [n for n in there if n not in chosen][:8]:
            shots[n] = w = QCheckBox(line(n, 80).replace("&", "&&"))
            w.setChecked(n in chosen)
            self.add(w)
        fixed = QCheckBox("Fixed. I tested it again")
        fixed.setChecked(bool(f.get("fixed")))

        def values():
            return {"title": title.text(), "severity": severity.currentText().lower(), "target": target.text(), **{k: t.toPlainText() for k, t in texts.items()},
                    "pictures": [n for n, w in shots.items() if w.isChecked()], "ticked": [n for n, w in also.items() if w.isChecked()],
                    "fixed": (f.get("fixed") or findings.now()) if fixed.isChecked() else ""}
        before = values()

        def changed():
            now = values()
            return None if now == before and key not in self.restored else f | now
        if issue and "alone" not in f:
            f = f | {"alone": findings.alone(issue, self.recon.issues)}       # known now, but not if a new scan lacks it
        self.typing = key, changed

        def bring():
            path, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", "Pictures (" + " ".join(f"*{k}" for k in findings.KINDS) + ")")
            if not path:
                return
            try:
                name = findings.bring(self.space, Path(path))
            except (OSError, ValueError) as e:
                self.tell("The picture was not added", clean(surface.reason(e)))
                return
            now = f | values()
            self.done_typing()
            self.write_finding(now | {"pictures": [*now["pictures"], name]}, issue, number, key if isinstance(key, tuple) else None)
            self.restored.add(key)
        self.add(button("Add a picture...", bring))
        if number:
            self.add(fixed)

        def add():
            v = values()
            try:
                if issue:
                    self.recon.to_report(issue, v["title"], v["severity"], also=[i for i in self.recon.issues if tuple(findings.origin(i)) in v["ticked"]], alone=f.get("alone", False),
                                         **{k: v[k] for k in (*texts, "pictures")})
                elif own:
                    kept = {k: f[k] for k in ("also", "from") if k in f}
                    new = kept | findings.by_hand(self.space, v) | {"pictures": v["pictures"], "fixed": v["fixed"]}
                    if number:
                        findings.put(self.space, number, new)
                    else:
                        if key and key[:3] in self.recon.several:
                            new["from"] = [list(key)]
                        self.space.add_finding(new)
                        self.space.log("finding added", finding=new)
                        self.recon.confirmed(new)
                else:
                    if not v["title"].strip():
                        raise ValueError("Give it a title.")
                    kept = {k: x for k, x in f.items() if k != "ticked"}
                    findings.put(self.space, number, kept | findings.words(v) | {"title": line(v["title"], 250)} | {k: v[k] for k in ("severity", "pictures", "fixed")})
            except (ScopeError, ValueError, KeyError, OSError) as e:
                self.tell("It was not saved" if number else "It was not added", clean(surface.reason(e)))
                return
            leave()
            self.refresh()

        def leave():
            self.done_typing()
            here = issue and self.still_there(findings.origin(issue))      # a new scan has its own list
            self.pick_issue(here["id"]) if here else self.show_report()

        def remove():
            if not ui.ask(self, "Take this finding out of the report?", "Its text is deleted. An issue that a scan reported stays in the list, and you can add it again.", "Take it out", danger=True):
                return
            try:
                self.recon.out_of_report(findings.put(self.space, number, None))
            except (ValueError, OSError) as e:
                self.tell("It was not taken out", clean(surface.reason(e)))
                return
            leave()
            self.refresh()
        self.add(button("Save it" if number else "Add it", add, main=True))
        self.add(button("Cancel", leave))
        if number:
            self.add(button("Take it out of the report", remove))

    def still_there(self, origin):
        """The issue with this origin in the present list, also if it shows something else now, or None."""
        issues = self.recon.issues
        return next((i for i in issues if findings.origin(i) == list(origin)), None) or \
            next((i for i in issues if findings.kind(i) == list(origin[:3]) and findings.alone(i, issues)), None)

    def done_typing(self):
        """The text in the form is saved, or isn't wanted."""
        if self.typing:
            self.unsaved.pop(self.typing[0], None)
            self.restored.discard(self.typing[0])
        self.typing = None

    def put_aside(self):
        """Keep the text of a form that another panel replaces. It is there again when the form is opened again."""
        if self.typing:
            key, changed = self.typing
            self.typing = None
            if now := changed():
                self.unsaved[key] = now
                self.restored.add(key)

    def may_leave(self):
        """Ask before unsaved text about a finding is lost."""
        self.put_aside()
        if not self.unsaved:
            return True
        names = ", ".join(line(f.get("title", "") or "without a title", 60) for f in self.unsaved.values())
        return ui.ask(self, "Leave without saving?", f"The text that you wrote about a finding is not saved: {names}.", "Leave", danger=True)

    # Panels

    def clear_panel(self):
        self.put_aside()
        ui.clear(self.panel)
        self.explained = None
        self.side.verticalScrollBar().setValue(0)

    def review(self):
        """Ask before anything connects to the client's systems."""
        self.clear_panel()
        self.picked = ("review", None)
        live = [n for n in sorted(self.recon.hosts, key=sort_name) if self.recon.hosts[n]["state"] == "live"]
        if not live:
            self.add(label("No hosts to test", "heading"))
            self.add(label("No approved name has a public address. The Hosts table says why for each one.", "muted"))
            self.show_unfinished()
            return
        self.add(label("Test these hosts?", "heading"))
        self.add(label(f"So far nothing has connected to the {'program' if self.recon.program else 'client'}'s systems. These steps do, and their monitoring may notice:", "muted"))
        self.add(ui.points(*((ICONS[s.key], s.title, f"{s.does[:1].upper()}{s.does[1:]}.") for s in SECOND)))
        self.boxes = {}
        self.allowed = None
        if program := self.recon.program:
            from . import bounty_page
            self.add(label(bounty_page.read_on(program), "strong"))
            for part in bounty_page.rule_cards(program):
                self.add(part)
            self.allowed = QCheckBox("I read the program's rules, and they\nallow automated scans")
            self.allowed.toggled.connect(self.count)
            self.add(self.allowed)
            self.add(button("Read all the rules", self.show_rules))
            if program["header"]:
                self.add(label("Checks that can't send the program's header are left out.", "small"))
        rows = []
        for name in live:
            b = self.boxes[name] = QCheckBox(name)
            b.setChecked(self.recon.hosts[name]["chosen"])
            b.setToolTip(", ".join(self.recon.hosts[name]["addresses"]))
            b.toggled.connect(self.count)
            rows.append(b)
        kept = [h["state"] for h in self.recon.hosts.values() if h["state"] not in ("live", "gone")]
        form = QFormLayout(fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.depth, self.ports, self.rate = QComboBox(), QComboBox(), QSpinBox()
        self.depth.addItem("Quick: the most urgent", "quick")
        self.depth.addItem("Full: can take hours", "full")
        self.ports.addItem("100 most common, and databases", "100")
        self.ports.addItem("1,000 most common, and databases", "1000")
        self.rate.setRange(1, self.recon.program["rate"] if self.recon.program else 1000)
        self.rate.setValue(self.recon.rate)
        self.rate.setSuffix(" a second")
        for name, w in (("Checks", self.depth), ("Ports", self.ports), ("Requests", self.rate)):
            w.setMinimumWidth(100)
            form.addRow(name, w)
        self.add(form)
        self.add(label("Quick looks for exposed files, unsafe settings and weaknesses that are being exploited now. "
                                   "Checks that are known to crash a service, change something or guess passwords are always left out. "
                                   "The list is in /usr/share/valcon-ai/checks-left-out.txt, so you can run one by hand.", "small"))
        self.yes = button("", self.approve, main=True)
        # A click meant for something else must not approve it.
        self.yes.setEnabled(False)
        QTimer.singleShot(700, self.count)
        self.add(self.yes)
        self.add(card(*rows))
        for state in dict.fromkeys(kept):
            self.add(label(f"Left out: {kept.count(state)}. {STATES[state]}.", "small"))
        self.show_unfinished()
        self.count(ready=False)

    def count(self, *_, ready=True):
        if self.picked[0] != "review":
            return
        n = sum(b.isChecked() for b in self.boxes.values())
        self.yes.setText(f"Test {n} host{'' if n == 1 else 's'}")
        self.yes.setEnabled(bool(n) and ready and (self.allowed is None or self.allowed.isChecked()))

    def approve(self):
        if self.runner:
            return
        try:
            if self.recon.program:
                self.space.log("rules read", program=self.recon.program["name"], automated_scans=self.allowed.isChecked())
            self.recon.rate = self.rate.value()
            self.recon.approve({n for n, b in self.boxes.items() if b.isChecked()}, self.depth.currentData(), self.ports.currentData())
        except OSError as e:
            self.problem(e)
            return
        self.picked = ("host", "")
        self.follow(AFTER)

    def from_table(self, table):
        rows = table.selectionModel().selectedRows()
        if rows and not self.filling:
            thing = table.model().things[rows[0].row()]
            self.pick(thing[0]) if table is self.hosts else self.pick_issue(thing["id"])

    def waiting(self):
        """Whether the scan waits for the tester's approval."""
        return not self.runner and self.recon.done.get("dns") not in (None, "stopped", CUT) and "ports" not in self.recon.done

    def pick(self, name):
        self.map.selected = name
        self.map.redraw()
        if not name and self.waiting():
            self.review()
            return
        self.picked = ("host", name)
        self.show_host()

    def show_host(self):
        self.clear_panel()
        name, r = self.picked[1], self.recon
        if not name:
            self.show_overview()
            return
        h = r.hosts[name]
        self.add(label(name, "heading", True))
        self.add(label(STATES[h["state"]] if h["state"] != "live" or h["chosen"] else "This computer has no way to its address" if h.get("far") else "Left out by you", "muted"))
        if self.waiting():
            self.add(button("Back to the approval", lambda: self.pick("")))
        facts = []
        for title, value in (("Address", ", ".join(h["addresses"])), ("Alias of", ", ".join(h.get("cname", []))),
                             ("Known from", ", ".join(h.get("sources", [])[:8])),
                             ("Protected by", h.get("cdn") and f"{h['cdn']} (only ports 80 and 443 are tested)")):
            if value:
                facts += [label(title, "small"), label(value, selectable=True)]
        if h.get("many"):
            facts.append(label("Nearly every port answers. A firewall is probably replying for all of them.", "muted"))
        if facts:
            self.add(card(*facts))
        self.issue_rows(r.issues_of(name))
        for port, p in sorted(h["ports"].items(), key=lambda x: int(x[0])):
            title = f"Port {port}" + (f"   {p['service']}" if p.get("service") else "")
            rest = [label(t, "muted", True) for t in (p.get("title"), p.get("product"), ", ".join(p.get("tech", []))) if t]
            if "status" in p:
                rest.insert(0, label(f"Answers with status {p['status']}", "small"))
            if p.get("page"):
                rest.append(label(f"Leads to {p['page']}" + (f": {p['inside']}" if p.get("inside") else ""), "muted", True))
            if hint := usual(port, p):
                rest.append(label(f"Usually {hint}, going by the port's number", "muted", True))
            self.add(card(label(title, "strong"), *rest))

    def show_rules(self):
        """The rules of the bug bounty program, as they were when its scope was read."""
        from . import bounty_page
        self.clear_panel()
        self.picked = ("rules", None)
        p = self.recon.program
        self.add_back("Back", "")
        self.add(label(line(" ".join(filter(None, (p["platform"], p["name"])))), "heading", True))
        self.add(label(bounty_page.read_on(p), "muted"))
        if p["link"].startswith("https://"):
            self.add(button("Open the program's page", lambda: QDesktopServices.openUrl(QUrl(p["link"]))))
        for part in bounty_page.rule_cards(p):
            self.add(part)
        for title, texts in (("Notes on the targets", [f"{t}: {n}" for t, n in p["notes"]]),
                             ("Left out, because it is not clear", [": ".join(x) for x in p["unclear"]]),
                             ("Not hosts, so not tested here", [f"{x[0]} ({x[1]})" for x in p["others"]])):
            if texts:
                self.add(bounty_page.rows(title, texts))
        self.add(card(label("The program's text", "strong"), label(p["rules"] or "It was not read with the scope. Read it on the program's page.", selectable=True)))

    def show_overview(self):
        r, issues = self.recon, self.recon.issues
        if r.program:
            self.add(ui.box(surface.Button("The rules", self.show_rules, "book"), surface.Button("New report", lambda: self.write(drafts.Draft()), "plus"), 1, across=True, gap=10))
        if not r.started:
            self.add(label("Ready to scan", "heading"), ui.points(
                ("search", "First it looks names up", f"In public sources and DNS. Nothing connects to the {'program' if r.program else 'client'}'s systems."),
                ("hand-stop", "Then it asks you", "It shows the hosts it found and asks before it connects to any of them."),
                ("report", "At the end you write the report", "Valcon helps you with it, checks it, and you send it to the program.") if r.program else
                ("report", "At the end you get a report", "Confirm what it found, and make a PDF for the client.")))
            if any(not e.startswith("*.") and not e[0].isdigit() and ":" not in e for e in self.space.scope.targets) and not r.domains():
                self.add(label("To look for subdomains, the scope must approve them, as in *.example.com.", "muted"))
            return
        self.show_news()
        self.add(label("Reported issues" if issues else "Overview", "heading"))
        if issues:
            self.add(label("Leads from the scanner. Confirm each one before it goes in the report.", "muted"))
            self.issue_rows(sorted(issues, key=lambda i: list(SEVERITY).index(i["severity"]))[:40])
        elif r.done.get("checks") == "done":
            self.add(label("The checks reported nothing. That does not prove that the systems are secure.", "muted"))
        elif r.done.get("ports") == "done" and not r.counts()["ports"]:
            self.add(label("No host had an open port, so there was nothing to check. That can also mean that this computer had no connection to them, "
                           "or that a firewall blocked it.", "muted"))
        else:
            self.add(label("Select a host on the map to see what is known about it.", "muted"))
        self.show_unfinished()
        if r.left_out:
            self.add(card(label("1 name found that is not approved" if len(r.left_out) == 1 else f"{len(r.left_out)} names found that are not approved", "strong"),
                                      label("They are not tested. If one should be, the client has to approve it in writing.", "small"),
                                      label(", ".join(r.left_out[:30]), "muted", True)))
        if self.runner is None:
            self.add(button("Scan with CAZO EASM...", self.ask_cazo))

    def show_unfinished(self):
        r = self.recon
        found = r.unfinished(running=self.runner is not None or self.waiting())
        if found:
            parts = [label(f"{a}: {b}", "muted") for a, b in found]
            if any(f"these servers {REFUSED}" in b for _, b in found):
                parts.append(label("Scan again with fewer requests a second." if r.program else
                                   "Ask the client to let this computer through, or scan again with fewer requests a second."))
            self.add(card(label("Not complete", "strong"), *parts))

    def show_news(self):
        """What the scan before this one did not have, because that is where few have looked yet."""
        found, day = self.recon.news()
        if not found:
            return
        parts = [label(f"New since {day}", "heading")]
        for name in sorted(found, key=sort_name)[:20]:
            parts.append(ReportRow(name, ", ".join(found[name][:4]), self.recon.severity(name) or "", action=lambda n=name: self.pick(n)))
        if len(found) > 20:
            parts.append(label(f"and {len(found) - 20} more hosts", "small"))
        self.add(ui.Card(*parts, margins=(4, 14, 4, 8), gap=2, warm=.08))
        parts[0].setContentsMargins(14, 0, 0, 4)

    def issue_rows(self, issues):
        self.add(*(Issue(i, lambda n=i["id"]: self.pick_issue(n)) for i in issues))

    def pick_issue(self, number):
        self.picked = ("issue", number)
        self.show_issue()

    def show_issue(self):
        self.clear_panel()
        i = next(x for x in self.recon.issues if x["id"] == self.picked[1])
        self.map.selected = i["host"]
        self.map.redraw()
        self.add_back(i["host"], i["host"])
        self.add(label(i["title"], "heading", True))
        self.add(label(f"{i['severity'].capitalize()}, reported by the check {i['check']}", "muted", True))
        self.add(Code(i["at"]), *map(Code, findings.shown(i)))
        if i["about"]:
            self.add(label(i["about"], selectable=True))
        if i["fix"]:
            self.add(card(label("Fix, from the check's author", "small"), label(i["fix"], selectable=True)))
        self.explained = i["id"], label(self.words.get(i["id"], ""), selectable=True)
        self.answer = card(label("Hakyon, the assistant on this computer. It can be wrong.", "small"), self.explained[1])
        self.answer.setVisible(i["id"] in self.words)
        self.add(self.answer)
        self.ask = button("Explain in plain language", lambda: self.explain(i))
        self.ask.setEnabled(not self.explainer.isRunning())
        self.add(self.ask)
        if self.recon.program:
            self.add(button("Write a report", lambda: self.write_about(i), main=True))
        elif i["reported"]:
            self.add(label("You confirmed this, and it is in the findings for the report.", "muted"))
            try:
                f = next((f for f in findings.every(self.space) if i in findings.results(f, self.recon.issues)), None)
            except Damaged:
                f = None
            if f:
                self.add(button("Change what the report says", lambda: self.edit(f), main=True))
        else:
            self.add(button("I checked this. Add it to the report", lambda: self.confirm(i), main=True))
        for url in i["links"][:3]:
            self.add(button("Open " + line(url.split("/")[2], 40), lambda u=url: QDesktopServices.openUrl(QUrl(u))))

    def explain(self, i):
        if why := explain.available():
            self.on_words(i["id"], why)
            return
        p = self.recon.hosts[i["host"]]["ports"].get(i["port"], {})
        if self.explainer.ask(i["id"], explain.question(i, " ".join(filter(None, (p.get("service"), p.get("product")))))):
            self.on_words(i["id"], "Reading the result. The first answer takes longest, because the model has to load.")
            self.ask.setEnabled(False)

    def on_words(self, number, text):
        self.words[number] = text
        if self.explained and self.explained[0] == number:
            self.explained[1].setText(text)
            self.answer.show()

    def on_words_end(self, number, problem):
        if problem:
            self.on_words(number, problem)
        if self.explained:
            self.ask.setEnabled(True)

    # Showing the state

    def refresh(self, all_of_it=True):
        r = self.recon
        counts = r.counts()
        waiting = self.waiting()
        for s in STAGES:
            running = (self.stage is s or self.stage is AGAIN and s.key == "dns" or self.stage in (LISTS, PAGES, LOOK) and s.key == "checks"
                       or self.stage is BEHIND and s.key == "web") and self.runner is not None
            done = r.done.get(s.key)
            state = "running" if running else "failed" if done not in (None, "done", "nothing to do", "stopped") else done or "idle"
            text = ("Running" + (f", {r.percent}%" if r.percent is not None else "") if running else
                    {"done": "Done", "nothing to do": "Nothing to do", "stopped": "Stopped", None: "Waiting for you" if waiting and s in SECOND
                     else s.tool}.get(done, "Not complete"))
            self.steps[s.key].say(counts[s.key], text, state, r.percent if running else None)
        self.report_button.setVisible(bool(r.started or r.program))
        self.report_button.setText("Reports" if r.program else "Report")
        self.report_button.updateGeometry()
        self.report_button.setEnabled(not self.runner)
        self.go.setText("Stop" if self.runner else "Scan again" if r.started else "Start scan")
        self.go.main = not self.runner and not waiting      # while it waits, the main button is the one in the panel
        self.go.updateGeometry()
        busy = []
        if self.runner:
            key = self.stage.key
            busy = [n for n in r.hosts if (key == "dns" and r.hosts[n]["state"] == "found") or (self.stage in (*SECOND, BEHIND, LISTS, PAGES) and r.testable(n))]
        if all_of_it:
            self.map.refresh(busy)
            self.fill_tables()
            if self.picked[0] == "host" and self.picked[1] in ("", *r.hosts):
                place = self.side.verticalScrollBar().value()
                self.show_host()
                QTimer.singleShot(0, lambda: self.side.verticalScrollBar().setValue(place))

    def host_row(self, host):
        name, h = host      # the table can still hold the hosts of the scan before
        found = [i["severity"] for i in self.recon.issues_of(name)] if self.recon else []
        web = next((p["title"] for p in h["ports"].values() if p.get("title")), "")
        return ((name, STATES[h["state"]], ", ".join(h["addresses"]), ", ".join(sorted(h["ports"], key=int)), web,
                 ", ".join(f"{found.count(s)} {s}" for s in SEVERITY if s in found)), next((s for s in SEVERITY if s in found), None))

    def issue_row(self, i):
        return (i["severity"].capitalize(), i["title"], i["at"], "Yes" if i["reported"] else "No"), i["severity"]

    def fill_tables(self):
        self.fill(self.hosts, sorted(self.recon.hosts.items(), key=lambda x: sort_name(x[0])))
        self.fill(self.issues, sorted(self.recon.issues, key=lambda i: list(SEVERITY).index(i["severity"])))

    def fill(self, table, things):
        self.filling = True
        chosen = table.currentIndex().row()
        first = table.model().rowCount() == 0
        table.model().put(things)
        if 0 <= chosen < len(things) and not first:
            table.selectRow(chosen)
        self.filling = False

    def closeEvent(self, event):
        if not self.may_leave():
            event.ignore()
            return
        if self.runner:
            if QMessageBox.question(self, "Stop the scan?", "Closing the window stops the scan. What it has found so far is kept.") \
                    != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.stopped, self.queue = True, []
            if self.runner:     # it may have ended while the question was open
                self.runner.stop()
                self.reader.stop()
                while not self.read(last=True):
                    pass
                self.runner = None
                self.finish(self.stage, "stopped")
        self.explainer.close()
        if "bounty" in vars(self):
            self.bounty.wait()
        self.leave()
        event.accept()


def main(argv=None):
    argv = sys.argv if argv is None else argv
    app = QApplication(argv[:1])
    surface.tell_when_the_disk_is_full()
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)      # its text is English, whatever the language of the desktop
    locale.setlocale(locale.LC_TIME, "C")      # and so are the months in it
    app.setApplicationName("valcon-recon")
    app.setDesktopFileName("valcon-recon")
    folder, bounty = None, argv[1:] == ["--bounty"]
    if len(argv) > 1 and not bounty:
        folder = next((f for f in (Path(argv[1]), HOME / argv[1]) if (f / "scope.toml").is_file()), None)
        if not folder:
            print(f"valcon-recon: there is no client folder {argv[1]!r}", file=sys.stderr)
            return 1
    w = Window(folder, bounty=bounty)
    w.show()
    return app.exec()
