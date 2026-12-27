"""The monitor's window: an overview, the live traffic, the programs, the network connections, and the processor."""
import datetime
import functools
import html
import os
import re
import signal
import socket
import sys
import time
from pathlib import Path

import psutil
from PySide6.QtCore import QLocale, QProcess, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout, QLineEdit, QMainWindow, QMenu, QScrollArea, QSplitter,
                               QStackedWidget, QSystemTrayIcon, QTabBar)

from valcon_apps import ui
from valcon_apps.ui import Card, box, button, label, plain
from valcon_netscan.ports import KNOWN

from . import ending, model
from .chart import Chart, Key, Meter
from .model import size
from .rows import Role, Row, table
from .windows import Windows

PAGES = ("overview", "traffic", "programs", "network", "processor")
OVERVIEW, TRAFFIC, PROGRAMS, NETWORK, PROCESSOR = range(5)
MEMORY = "memory"        # the programs, those with the most memory first
SOON = 15                # seconds that a program may take to show its first window
INSPECTOR = "/usr/bin/valcon-inspector"


def now():
    """Seconds that also pass while the computer sleeps, unlike those of time.monotonic()."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def percent(n):
    return f"{n:.0f} %" if n >= 9.95 or n < .05 else f"{n:.1f} %"


class Window(ui.ThemeWatch, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(ui.names.name("monitor"))
        self.resize(1120, 740)
        self.load, self.programs, self.apps = model.Load(), model.Programs(), model.Apps()
        self.shown = None        # key of the program in the details
        self.rows, self.links = {}, {}
        self.groups, self.alone = {}, {}     # programs in the list, and the memory of those without a window
        self.beat, self.at = 0, now()
        self.busy = False        # whether the processor has little time to spare
        self.tray = None
        self.told = []           # when the user was told about something while the window was closed
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        for text, icon in (("Overview", "speedometer"), ("Traffic", "network-wireless"), ("Programs", "view-list-details"),
                           ("Connections", "network-wired"), ("Processor", "cpu")):
            self.tabs.addTab(QIcon.fromTheme(icon), text)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.search.setAccessibleName("Search")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QIcon.fromTheme("edit-find"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(300)
        self.search.textChanged.connect(self.search_changed)
        self.everything = QCheckBox("Show system programs")
        self.everything.setToolTip("Also show programs of the system and of other users")
        self.everything.toggled.connect(lambda: self.refresh())
        self.no_window = QCheckBox()
        self.no_window.setToolTip("Only show programs that you started and that go on without a window")
        self.no_window.toggled.connect(lambda: self.refresh())
        self.windows = Windows(lambda: self.pages.currentIndex() == PROGRAMS and self.refresh())
        self.pages = QStackedWidget()
        self.places = [ui.page(), ui.page()]     # of the traffic and the processor, which are built when they are first needed
        self.places[0].setMinimumSize(781, 301)     # what the traffic needs, so that the window doesn't grow when it comes
        for page in (self.make_overview(), self.places[0], self.make_programs(), self.make_network(), self.places[1]):
            self.pages.addWidget(page)
        self.setCentralWidget(ui.page(ui.page(self.tabs, 1, self.no_window, self.everything, self.search, across=True, margins=(12, 8, 12, 8), gap=16), ui.Line(),
                                      self.pages, gap=0))
        self.tabs.currentChanged.connect(self.turn)
        for i in range(len(PAGES)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda i=i: self.tabs.setCurrentIndex(i))
        QShortcut(QKeySequence("Ctrl+F"), self, self.find)
        for keys, action in (("Ctrl+R", "toggle_record"), ("Ctrl+S", "save_table"), ("Ctrl+H", "toggle_history")):
            QShortcut(QKeySequence(keys), self, lambda action=action: self.pages.currentIndex() == TRAFFIC and self.traffic.counter and getattr(self.traffic, action)())
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.escape)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.tick)
        self.programs.look()
        self.open(next((a.removeprefix("--") for a in sys.argv[1:]), ""))
        self.turn(self.tabs.currentIndex())

    @functools.cached_property
    def traffic(self):
        from . import live
        page = live.Page(self)
        self.places[0].layout().addWidget(page)
        return page

    @functools.cached_property
    def processor(self):
        from . import processor
        page = processor.Page()
        self.places[1].layout().addWidget(page)
        return page

    def open(self, page):
        if page == MEMORY:
            self.tree.sortByColumn(2, Qt.SortOrder.DescendingOrder)
            page = PAGES[PROGRAMS]
        if page in PAGES:
            self.tabs.setCurrentIndex(PAGES.index(page))

    def find(self):
        if self.pages.currentIndex() in (OVERVIEW, PROCESSOR):
            self.tabs.setCurrentIndex(PROGRAMS)
        self.search.setFocus()
        self.search.selectAll()

    def search_changed(self):
        if "traffic" in vars(self):
            self.traffic.search()
        self.refresh()

    def escape(self):
        if self.pages.currentIndex() == TRAFFIC and not self.search.text():
            self.traffic.everything()
        self.search.clear()

    def turn(self, i):
        if i in (TRAFFIC, NETWORK):
            self.traffic    # build it
        self.pages.setCurrentIndex(i)
        self.search.setVisible(i not in (OVERVIEW, PROCESSOR))
        self.everything.setVisible(i in (PROGRAMS, NETWORK))
        self.no_window.hide()   # the programs show it once they know about windows
        self.watch_windows()
        if i == NETWORK:
            self.traffic.start()   # it knows how connections are encrypted, and whose those of the system are
        self.refresh()

    def watch_windows(self):
        """Hear about windows only while the programs are shown, because KWin has better things to do."""
        if self.isVisible() and self.pages.currentIndex() == PROGRAMS:
            self.windows.start()
        else:
            self.windows.stop()

    # Only a window that can be seen does any work

    def showEvent(self, event):
        super().showEvent(event)
        self.clock.start()
        self.watch_windows()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.clock.stop()
        self.watch_windows()

    def tick(self):
        if not self.windowHandle().isExposed():
            return   # minimized
        time.tzset()   # or the times stay in the zone where the computer was when this window opened
        before, self.at = self.at, now()
        if self.at - before > 3:   # it was hidden or asleep, and the charts have no gaps to show that
            for chart in self.charts:
                chart.values.clear()
            self.load.read()
            return
        self.beat += 1
        self.take_load()
        page = self.pages.currentIndex()
        if self.beat % (3 if page == NETWORK else 2) == 0:
            self.refresh()

    def refresh(self):
        """Update the page that is shown. The traffic updates itself, once the counter has something new."""
        page = self.pages.currentIndex()
        if page == OVERVIEW:
            self.programs.look()
            self.fill_overview()
        elif page == PROGRAMS:
            self.programs.look()
            self.fill_programs()
        elif page == NETWORK:
            self.fill_network()
        elif page == PROCESSOR:
            self.processor.fill()

    # Overview

    def make_overview(self):
        self.cpu = Chart(("",), percent, most=100)
        self.memory = Chart(("",), percent, most=100)
        self.network = Chart(("received", "sent"), lambda n: size(n, "/s"), least=100_000)
        self.disk = Chart(("read", "written"), lambda n: size(n, "/s"), least=1_000_000)
        self.charts = (self.cpu, self.memory, self.network, self.disk)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.values = {}
        for i, (title, chart) in enumerate(zip(("Processor", "Memory", "Network", "Disk"), self.charts)):
            card, self.values[title] = self.chart_card(title, chart)
            grid.addWidget(card, i // 2, i % 2)
            grid.setRowStretch(i // 2, 1)
            grid.setColumnStretch(i % 2, 1)
        self.busy_rows = [(label("", wrap=False), label("", muted=True, wrap=False)) for _ in range(5)]
        lines = box(gap=6)
        for name, value in self.busy_rows:
            lines.addLayout(box(name, 1, value, across=True))
        busy = Card(box(label("Busiest programs", "heading"), 1, button("All programs", lambda: self.open("programs")), across=True), lines, 1)
        self.disks = box(gap=10)
        disks = Card(label("Storage", "heading"), self.disks, 1)
        grid.addWidget(busy, 2, 0)
        grid.addWidget(disks, 2, 1)
        return ui.Scroll(ui.page(grid, margins=16))

    def chart_card(self, title, chart):
        chart.setAccessibleName(title)
        note = label("", "note", wrap=False)
        if len(chart.names) == 1:
            value = label("", "title", wrap=False)
            top = box(box(label(title, "strong", wrap=False), note, gap=2), 1, value, across=True)
            return Card(top, chart, margins=(16, 12, 16, 10)), (value, note)
        values = [label("", "strong", wrap=False) for _ in chart.names]
        parts = [p for n, name in enumerate(chart.names) for p in (Key(chart, n), values[n], label(name, "note", wrap=False))]
        top = box(box(label(title, "strong", wrap=False), note, gap=2), 1, *parts, across=True, gap=6)
        return Card(top, chart, margins=(16, 12, 16, 10)), (*values, note)

    def take_load(self):
        cpu, memory, received, sent, read, written = self.load.read()
        self.busy = cpu > 70
        used = memory.total - memory.available
        self.cpu.add(cpu)
        self.memory.add(used / memory.total * 100)
        self.network.add(received, sent)
        self.disk.add(read, written)
        if self.pages.currentIndex():
            return
        self.values["Processor"][0].setText(percent(cpu))
        self.values["Memory"][0].setText(size(used))
        self.values["Memory"][1].setText(f"of {size(memory.total)}")
        for name, amounts in (("Network", (received, sent)), ("Disk", (read, written))):
            for w, n in zip(self.values[name], amounts):
                w.setText(size(n, "/s"))
        if self.beat % 5 == 1:
            heat, cores = model.temperature(), len(self.processor.processor.cores)
            self.values["Processor"][1].setText(f"{cores} core{'s' * (cores > 1)}" + (f"  ·  {heat:.0f} °C" if heat else ""))
        if self.beat % 10 == 1:
            self.fill_disks()

    def fill_disks(self):
        ui.clear(self.disks)
        for place, free, total in model.storage()[:4]:
            meter = Meter()
            meter.set(1 - free / total)
            name = {"/": "System", str(Path.home()): "Home"}.get(place, os.path.basename(place) or place)
            self.disks.addLayout(box(box(label(plain(name, 40), wrap=False), 1, label(f"{size(free)} free of {size(total)}", muted=True, wrap=False),
                                         across=True), meter, gap=4))

    def fill_overview(self):
        groups = [(sum(p.cpu for p in all_), sum(p.memory for p in all_), main, all_) for _, main, all_ in self.programs.groups(True) if not main.kernel]
        groups.sort(key=lambda g: (round(g[0], 1), g[1]), reverse=True)
        self.programs.weigh([p for *_, all_ in groups[:len(self.busy_rows)] for p in all_])
        for (name, value), (cpu, _, main, all_) in zip(self.busy_rows, groups):
            name.setText(plain(self.title_of(main), 40))
            value.setText(f"{percent(cpu)}  ·  {size(sum(p.memory for p in all_))}")

    # Programs

    def make_programs(self):
        self.tree = table("Programs", ("Program", "Processor", "Memory", "User", "Process"))
        for i, w in ((1, 100), (2, 100), (3, 100), (4, 190)):
            self.tree.setColumnWidth(i, w)
        self.tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self.tree.currentItemChanged.connect(lambda item, _old: self.show_program(item.data(0, Role.UserRole) if item else None))
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.tree, self.end, context=Qt.ShortcutContext.WidgetShortcut)
        self.in_use = label("", muted=True, wrap=False)
        self.details = box(margins=16, gap=10)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(ui.page(self.details))
        area.setMinimumWidth(320)
        split = QSplitter()
        split.addWidget(ui.page(ui.page(self.in_use, margins=(16, 10, 16, 10)), ui.Line(), self.tree, gap=0))
        split.addWidget(area)
        split.setSizes([740, 380])
        split.setStretchFactor(0, 1)
        split.setChildrenCollapsible(False)
        return split

    def title_of(self, main):
        return main.name if main.is_game else self.apps.find(main.unit)[0] or main.name

    def goes_on_without_a_window(self, main, all_):
        """Whether the user started a program that holds memory but has no window to close it with. Unknown is no."""
        return self.windows.pids is not None and main.by_user and time.time() - self.programs.began(main) > SOON and \
            not any(p.pid in self.windows.pids or p.terminal or p.session or p.pid == os.getpid() for p in all_)

    def fill_programs(self):
        """Update the list in place, so that the selection and the scroll position stay."""
        words = self.search.text().casefold().split()
        self.tree.blockSignals(True)   # Qt selects a neighbor when a row goes, and End must never move to another program
        self.tree.setSortingEnabled(False)
        self.tree.setColumnHidden(3, not self.everything.isChecked())
        self.groups, seen = {}, set()
        groups = self.programs.groups(self.everything.isChecked())
        self.programs.weigh([p for *_, all_ in groups for p in all_])
        self.alone = {key: sum(p.memory for p in all_) for key, main, all_ in groups if self.goes_on_without_a_window(main, all_)}
        self.show_memory()
        for key, main, all_ in groups:
            if self.no_window.isChecked() and key not in self.alone:
                continue
            title = "Kernel" if main.kernel else self.title_of(main)
            hay = f"{title} {main.name} {main.pid} {' '.join(p.name for p in all_)} {model.user(main.uid)}".casefold()
            if not all(w in hay for w in words):
                continue
            self.groups[key] = (title, main, all_)
            self.put(key, None, title, main, all_, f"steam_icon_{main.is_game}" if main.is_game else self.apps.find(main.unit)[1])
            seen.add(key)
            if len(all_) > 1:
                for p in all_:
                    self.put((key, p.pid, p.started), key, p.name, p, [p], "")
                    seen.add((key, p.pid, p.started))
        for key in [k for k in self.rows if k not in seen]:
            row = self.rows.pop(key)
            try:
                (row.parent() or self.tree.invisibleRootItem()).removeChild(row)
            except RuntimeError:
                pass   # it went with its group
        self.tree.setSortingEnabled(True)
        if self.shown not in seen:
            self.tree.setCurrentItem(None)
        self.tree.blockSignals(False)
        if self.shown and self.shown not in seen:
            self.show_program(None)
        elif self.shown:
            self.update_details()

    def show_memory(self):
        """How full the memory is, and what holds it for no visible reason."""
        memory, many = psutil.virtual_memory(), len(self.alone)
        self.in_use.setText(f"{size(memory.total - memory.available)} of {size(memory.total)} of memory in use" + (
            f"  ·  {many} program{'s' * (many > 1)} without a window hold{'s' * (many == 1)} {size(sum(self.alone.values()))}" if many else ""))
        self.no_window.setText(f"Without a window ({many})")
        self.no_window.setVisible(self.windows.pids is not None and (many > 0 or self.no_window.isChecked()))

    def put(self, key, parent, title, main, all_, icon):
        row = self.rows.get(key)
        if row is None:
            row = self.rows[key] = Row(self.rows[parent] if parent else self.tree)
            row.setData(0, Role.UserRole, key)
            for i in (1, 2, 4):
                row.setTextAlignment(i, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if not parent:
                row.setIcon(0, ui.program_icon(icon))
        cpu, memory = sum(p.cpu for p in all_), sum(p.memory for p in all_)
        row.show((title.casefold(), cpu, memory, main.uid, main.pid),
                 (plain(title, 80), percent(cpu), size(memory), model.user(main.uid),
                  ("No window  ·  " if key in self.alone else "") + (str(main.pid) if len(all_) == 1 else f"{len(all_)} processes")))

    def chosen(self):
        """The name, main process and processes of what is shown in the details."""
        if self.shown in self.groups:
            return self.groups[self.shown]
        if len(self.shown or ()) == 3:
            p = self.programs.all.get(self.shown[1])
            if p and p.started == self.shown[2]:
                return p.name, p, [p]
        return None

    def show_program(self, key):
        self.shown = key
        ui.clear(self.details)
        self.live = self.described = None
        found = self.chosen() if key else None
        if not found:
            self.shown = None
            self.details.addWidget(label("Choose a program to see where it comes from and who it talks to.", muted=True))
            return
        title, main, all_ = found
        self.details.addWidget(label(plain(title, 80), "title"))
        self.live = label("", muted=True)
        self.details.addWidget(self.live)
        if main.kernel:
            self.details.addWidget(label("These are parts of the Linux kernel and not programs.", muted=True))
            self.show_load(all_)
            return
        pids = {p.pid for p in all_}
        links = [s for s in model.sockets() if s.pid in pids]
        notes = []
        for p in all_:
            notes += [n for n in p.notes(any(s.open_to_network for s in links if s.pid == p.pid)) if n not in notes]
        if key in self.alone:
            notes.insert(0, "You started it, and it goes on without a window. Some programs do that on purpose, such as those with an icon in the panel.")
        if notes:
            self.details.addWidget(Card(label("Worth knowing", "strong"), *(label(n) for n in notes), margins=12))
        file = main.exe.removesuffix(" (deleted)")
        self.origin = label("", select=True)
        self.details.addWidget(Card(ui.facts(
            ("User", model.user(main.uid)), ("Started", self.date(self.programs.began(main))),
            ("Program file", file or ("Hidden by the program" if main.mine else "Only its owner can see this")),
            *([("Script", main.script)] if main.script else ()), ("Comes from", self.origin)), margins=12))
        self.look_up(main, file)
        if main.command:
            command = label(plain(" ".join(main.command), 1500), "fixed", select=True)
            self.details.addWidget(Card(label("Command", "strong"), command, margins=12))
        if links:
            rows = [label(self.link_words(s)) for s in links[:8]]
            if len(links) > 8:
                rows.append(label(f"and {len(links) - 8} more", muted=True))
            self.details.addWidget(Card(label("Network", "strong"), *rows, margins=12, gap=4))
        acts = [button("End", self.end, "process-stop")] if main.mine else []
        if file and not main.elsewhere and os.path.isfile(file) and os.path.isfile(INSPECTOR):
            acts.append(button("Inspect its file", lambda: QProcess.startDetached(INSPECTOR, [file])))
        if acts:
            self.details.addLayout(box(*acts, 1, across=True))
        self.described = self.facts_of(main, all_)
        self.show_load(all_)

    def facts_of(self, main, all_):
        """What the details say that can change while they are shown, as when a program turns into another one."""
        return main, main.name, self.shown in self.alone, {n for p in all_ for n in p.notes()}

    def update_details(self):
        found = self.chosen()
        if found and self.described and self.described != self.facts_of(*found[1:]):
            self.show_program(self.shown)
        elif found and self.live:
            self.show_load(found[2])

    def show_load(self, all_):
        many = f"  ·  {len(all_)} processes" if len(all_) > 1 else f"  ·  process {all_[0].pid}"
        self.live.setText(f"{percent(sum(p.cpu for p in all_))} of the processor  ·  {size(sum(p.memory for p in all_))}{many}")

    def look_up(self, main, file):
        """Which package a program belongs to."""
        file, unsure = main.script or file, ", if its command line is true" if main.script else ""
        if not file or main.elsewhere:
            self.origin.setText("Unknown")
        elif re.match(r"/usr/(bin|lib|libexec)/valcon-", file):
            self.origin.setText(f"Valcon{unsure}")
        else:
            self.origin.setText("…")
            ask, origin = QProcess(self), self.origin

            def answered(code, _status):
                try:
                    package = bytes(ask.readAllStandardOutput().data()).decode(errors="replace").split(":")[0].split(",")[0]
                    ask.deleteLater()
                    origin.setText(f"Package {plain(package, 60)}{unsure}" if code == 0 and package else "No package. It was put there by hand or by another program.")
                except RuntimeError:
                    pass   # another program is shown by now, or the window is closed
            ask.finished.connect(answered)
            ask.start("/usr/bin/dpkg-query", ["-S", "--", re.sub(r"([*?\[\\])", r"\\\1", file)])

    @staticmethod
    def date(seconds):
        return QLocale().toString(datetime.datetime.fromtimestamp(seconds), QLocale.FormatType.ShortFormat)

    def end(self):
        found = self.chosen()
        if not found:
            return
        title, main, all_ = found
        if not any(p.mine for p in all_):   # the key works on every row
            ui.tell(self, f"{plain(title, 60)} cannot be ended here", "It belongs to the system or to another user.")
            return
        needed = [p for p in all_ if p.session]
        text = ("It is a part of your desktop. Ending it can close your session and everything in it." if any(p.exe for p in needed) else
                "It calls itself a part of your desktop. If that is true, ending it can close your session and everything in it." if needed else
                "Work in it that is not saved will be lost.")
        if ui.ask(self, f"End {plain(title, 60)}?", text, "End", danger=True):
            targets = [(p.pid, p.started) for p in all_ if p.mine]
            self.send(targets, signal.SIGTERM)
            QTimer.singleShot(5000, lambda: self.insist(title, targets))

    def insist(self, title, targets):
        """Offer force to a program that did not end by itself."""
        left = [t for t in targets if ending.alive(*t)]
        if left and ui.ask(self, f"{plain(title, 60)} is still running", "Force it to end? It gets no chance to save anything.", "Force it", danger=True):
            self.send(left, signal.SIGKILL)

    def send(self, targets, number):
        if ending.send(targets, number):
            ui.tell(self, "Not everything could be ended", "Some of its processes belong to another user.")
        self.refresh()

    # Network

    def make_network(self):
        self.doors = label("", "strong")
        self.doors_note = label("", muted=True)
        self.links_table = table("Connections", ("Program", "Connection", "With", "Service", "Encryption", "User"), wide=2)
        for i, w in ((0, 220), (1, 190), (3, 170), (4, 110), (5, 100)):
            self.links_table.setColumnWidth(i, w)
        self.links_table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self.links_table.setRootIsDecorated(False)
        self.links_table.itemActivated.connect(lambda item, _c: self.go_to(item.data(0, Role.UserRole)))
        return ui.page(Card(self.doors, self.doors_note, gap=4), self.links_table,
                       label("Activate a row to see its program. Short connections that have ended are in the history of the traffic page.", "note"), margins=16, gap=12)

    def link_words(self, s):
        service = KNOWN.get(s.remote_port if s.remote else s.port, ("",))[0]
        if s.remote:
            return f"{s.state} to {s.remote} port {s.remote_port}" + (f", {service}" if service else "")
        return f"Waits for connections on port {s.port}" + (", from this computer only" if s.local.is_loopback else "")

    def fill_network(self):
        everything, words = self.everything.isChecked(), self.search.text().casefold().split()
        self.programs.look()
        merged, sealed = {}, {}
        known = self.traffic.traffic.pair_links if self.traffic.counter else {}
        for s in model.sockets():
            p = self.programs.all.get(s.pid)
            link = known.get((socket.IPPROTO_TCP if s.kind == "TCP" else socket.IPPROTO_UDP, s.port, str(s.remote), s.remote_port)) if s.remote else None
            name = link.app.title if link and not p else self.title_of(p) if p else "System" if s.uid == 0 else "Unknown program" if s.uid == self.programs.me else "Another user's program"
            what = s.state if s.remote else ("Open to the network" if s.open_to_network else "On this computer only" if s.local.is_loopback else "Waits for answers")
            mine = s.uid == self.programs.me
            key = (name, s.kind, what, str(s.remote or ""), s.remote_port or s.port, s.uid)
            merged.setdefault(key, [0, s, p, mine])[0] += 1
            if link and link.encryption():
                sealed[key] = link
        doors = sorted({(k[0], s.port, s.kind) for k, (_, s, _, _) in merged.items() if s.open_to_network})
        programs = sorted({d[0] for d in doors}, key=str.casefold)
        if doors:
            self.doors.setText(f"{len(programs)} program{'s' * (len(programs) > 1)} accept{'s' * (len(programs) == 1)} connections from other computers")
            self.doors_note.setText(plain("; ".join(f"{n} on port {', '.join(str(p) for m, p, _ in doors if m == n)}" for n in programs), 300)
                                    + ". The firewall may still block them.")
        else:
            self.doors.setText("No program accepts connections from other computers")
            self.doors_note.setText("Programs on this computer can still open connections themselves, and get answers.")
        if waiting := sum(k[2] == "Waits for answers" for k in merged):
            self.doors_note.setText(f"{self.doors_note.text()} Answers over UDP come in at {waiting} port{'s' * (waiting > 1)}, where strangers can send something too "
                                    "unless the firewall blocks them.")
        t, seen = self.links_table, set()
        t.setSortingEnabled(False)
        t.setColumnHidden(5, not everything)
        for key, (count, s, p, mine) in merged.items():
            name, kind, what, remote, port, uid = key
            service = KNOWN.get(port, ("",))[0]
            hay = " ".join(map(str, (name, what, remote, port, service, model.user(uid), sealed[key].encryption() if key in sealed else ""))).casefold()
            if not (mine or everything or s.open_to_network) or not all(w in hay for w in words):
                continue
            row = self.links.get(key)
            if row is None:
                row = self.links[key] = Row(t)
                row.setIcon(0, ui.program_icon(self.apps.find(p.unit)[1] if p else ""))
                row.setToolTip(2, f"{kind}, port {port}")
            row.setData(0, Role.UserRole, (p.pid, p.started) if p else None)
            link = sealed.get(key)
            if row.toolTip(4) != (tip := link.seal.words if link and link.seal else ""):
                row.setToolTip(4, tip)
            texts = (plain(name, 60), what + (f" ({count})" if count > 1 else ""), f"{remote}" if remote else f"Port {port}",
                     service or f"Port {port}" if remote else service or kind, link.encryption() if link else "", model.user(uid))
            row.show((name.casefold(), (s.open_to_network, bool(remote), what), (remote, port), service or str(port), texts[4], uid), texts)
            seen.add(key)
        for key in [k for k in self.links if k not in seen]:
            row = self.links.pop(key)
            t.takeTopLevelItem(t.indexOfTopLevelItem(row))
        t.setSortingEnabled(True)

    def go_to(self, who):
        p = self.programs.all.get(who[0]) if who else None
        if not p or p.started != who[1]:
            return
        self.search.clear()
        self.no_window.setChecked(False)
        self.open("programs")
        self.programs.look()
        self.fill_programs()
        if not p.mine:
            self.everything.setChecked(True)
        key = next((k for k, (_, _, all_) in self.groups.items() if any(q.pid == p.pid for q in all_)), None)   # a game has a row of its own
        if key:
            self.tree.setCurrentItem(self.rows[key])
            self.tree.scrollToItem(self.rows[key])

    # Recording goes on without the window

    def show_recording(self, on):
        if on and self.tray is None and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon.fromTheme("media-record"), self)
            self.tray.setToolTip(f"{ui.names.name('monitor')} keeps a table of this computer's traffic")
            menu = QMenu(self)
            menu.addAction("Show the traffic", lambda: self.come("traffic"))
            menu.addAction("Stop recording", self.traffic.end_record)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda why: why == QSystemTrayIcon.ActivationReason.Trigger and self.come("traffic"))
            self.tray.show()
        elif not on and self.tray:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None
            if not self.isVisible():
                QApplication.quit()

    def warn(self, findings):
        """Tell the user what deserves a look while the window can't be seen."""
        self.told = [t for t in self.told if time.monotonic() - t < 60]
        if len(self.told) >= 3:
            return   # the rest waits in the window
        self.told.append(time.monotonic())
        text = "\n".join(f.words for f in findings[:3]) + (f"\nand {len(findings) - 3} more" if len(findings) > 3 else "")
        QProcess.startDetached("/usr/bin/notify-send", [f"--app-name={ui.names.name('monitor')}", "--icon=valcon-monitor", "--hint=string:desktop-entry:valcon-monitor",
                                                        "--", "Worth knowing about your network", html.escape(text)])

    def come(self, page, token=""):
        """Show the window that is already open, or that was closed while it records."""
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token   # the desktop's permission to come to the front
        self.open(page)
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.tray:
            self.tray.showMessage("The recording goes on", "It also tells you when a program does something new. This icon shows the traffic again, and stops the recording.", self.tray.icon())
            self.hide()
            event.ignore()
            return
        if "traffic" in vars(self):
            self.traffic.end_record()
            self.traffic.stop()
        self.windows.stop()
        super().closeEvent(event)

    def restyle(self):
        if "traffic" in vars(self):
            self.traffic.restyle()
        for chart in self.charts:
            chart.update()
