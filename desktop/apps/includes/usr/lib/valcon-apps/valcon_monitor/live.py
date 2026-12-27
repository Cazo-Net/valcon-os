"""The monitor's page about live traffic: which program talks to which computer, and how much."""
import os
import platform
import re
import time
from pathlib import Path

import surface
from PySide6.QtCore import QEvent, QLocale, QProcess, QSocketNotifier, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QGridLayout, QMenu, QScrollArea, QSplitter, QStackedWidget, QWidget

from valcon_apps import tables, ui
from valcon_apps.ui import Card, box, button, label, plain

from .chart import Chart, Key
from .history import Entry, History, lasted
from .model import size
from .rows import Role, Row, table
from .stream import Stream
from .traffic import Counter, NoCounter, Record, Traffic
from .watch import Watch

FACTS = ("Program", "Program file", "Address", "Network", "Country", "Service", "Encryption", "Connections", "Rhythm", "Began with", "Goes through",
         "Received", "Sent", "First seen", "Last seen")
HONEST = "A name is the one that the program asked for. Networks and countries come from a list on this computer, which can be out of date."


def country(code):
    return QLocale.territoryToString(QLocale.codeToTerritory(code)) if code else ""


def clock(seconds):
    form = "%H:%M:%S" if time.time() - seconds < 20 * 3600 else "%Y-%m-%d %H:%M"
    return time.strftime(form, time.localtime(seconds))


def networks(text):
    """The connected networks, from what nmcli says: a list of (kind, name, address, signal, security)."""
    found, values = [], {}
    for line in [*text.split("\n"), "GENERAL.DEVICE:"]:
        key, _, value = line.partition(":")
        if key == "GENERAL.DEVICE":
            kind = values.get("GENERAL.TYPE", "")
            if values.get("GENERAL.STATE", "").startswith("100") and kind not in ("loopback", "bridge", "wifi-p2p"):
                here = next((k[:-7] for k, v in values.items() if k.startswith("AP[") and k.endswith(".IN-USE") and v == "*"), "")
                found.append((kind, values.get(f"{here}.SSID") or values.get("GENERAL.CONNECTION", ""), values.get("IP4.ADDRESS[1]", "").split("/")[0],
                              values.get(f"{here}.SIGNAL", ""), values.get(f"{here}.SECURITY", "") if here else None))
            values = {}
        values[key] = re.sub(r"\\(.)", r"\1", value)
    return found


class Page(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.traffic = self.counter = self.notifier = self.record = None
        self.watch = Watch()
        self.look_back = None            # the line of the history that the side is about, if it is not live
        self.pick = (None, None, None)   # a program, the name of a computer, and whether that one called
        self.rows, self.moved = {}, set()
        self.sorted = True
        self.nets = []
        self.stack = QStackedWidget()
        self.stack.addWidget(self.make_view())
        self.trouble = label("", muted=True)
        self.trouble.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(ui.page(1, self.trouble, box(1, button("Try again", self.start), 1, across=True), 1, margins=40, gap=16))
        self.setLayout(box(self.stack))
        self.patience = QTimer(self, interval=20_000, singleShot=True)
        self.patience.timeout.connect(self.silence)
        self.asker = QTimer(self, interval=15_000)
        self.asker.timeout.connect(self.ask_network)

    def make_view(self):
        self.chart = Chart(("received", "sent"), lambda n: size(n, "/s"), least=10_000)
        self.chart.setAccessibleName("Traffic of the last two minutes")
        self.net_icon = label()
        self.net_icon.setFixedSize(32, 32)
        self.net_name, self.net_note = label("This computer", "strong", wrap=False), label("", "note", wrap=False)
        self.now = [label("0 B/s", "title", wrap=False) for _ in range(2)]
        self.record_button = button("Record", self.toggle_record, "media-record", tip="Keep a table on this computer of who talked to whom, one line a minute, and go on watching when the window is closed (Ctrl+R)")
        self.record_button.setCheckable(True)
        self.history_button = button("History", self.toggle_history, "view-history", tip="Look back at every connection, and at the days that you recorded (Ctrl+H)")
        self.history_button.setCheckable(True)
        self.save_button = button("Save", lambda: None, "document-save")
        menu = QMenu(self.save_button)
        menu.addAction(QIcon.fromTheme("edit-copy"), "Copy a summary", self.copy_summary)
        menu.addAction(QIcon.fromTheme("document-save-as"), "Save as a table…\tCtrl+S", self.save_table)
        menu.addSeparator()
        menu.addAction(QIcon.fromTheme("folder-open"), "Open the recordings", self.open_recordings)
        menu.addAction(QIcon.fromTheme("edit-clear-history"), "Forget what is usual…", self.forget)
        self.save_button.setMenu(menu)
        numbers = [p for i, word in enumerate(("received", "sent")) for p in (Key(self.chart, i), self.now[i], label(word, "note", wrap=False), 16)]
        for i in (3, 7):
            numbers[i] = QWidget()
            numbers[i].setFixedWidth(12)
        head = box(self.net_icon, box(self.net_name, self.net_note, gap=2), 1, *numbers, self.history_button, self.record_button, self.save_button, across=True, margins=(16, 12, 16, 12))

        self.stream = Stream()
        self.stream.chosen.connect(lambda app, name: self.choose(app, name, None))
        self.table = table("Connections", ("Program", "Talks to", "Network", "Service", "Encryption", "Received", "Sent", "Total"), wide=1)
        for i, w in ((0, 160), (2, 190), (3, 110), (4, 90), (5, 84), (6, 84), (7, 84)):
            self.table.setColumnWidth(i, w)
        self.table.installEventFilter(self)
        self.table.setRootIsDecorated(False)
        self.table.sortByColumn(7, Qt.SortOrder.DescendingOrder)
        self.table.header().sortIndicatorChanged.connect(lambda *_: self.sort())
        self.table.currentItemChanged.connect(self.row_chosen)
        left = QSplitter(Qt.Orientation.Vertical)
        left.addWidget(ui.page(self.stream, margins=(12, 0, 12, 8)))
        left.addWidget(self.table)
        left.setSizes([330, 230])
        left.setStretchFactor(0, 1)
        left.setChildrenCollapsible(False)
        self.history = History(self)
        self.history.chosen.connect(self.entry_chosen)
        self.views = QStackedWidget()
        self.views.addWidget(left)
        self.views.addWidget(self.history)

        self.title, self.note = label("", "title"), label("", muted=True)
        self.chart.setMinimumHeight(110)
        self.facts = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        for i, name in enumerate(FACTS):
            self.facts[name] = label(name, muted=True, wrap=False), label("", select=True)
            grid.addWidget(self.facts[name][0], i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(self.facts[name][1], i, 1)
        self.findings = [label("") for _ in range(5)]
        self.findings_more = label("", "note")
        self.findings_card = Card(label("Worth knowing", "strong"), *self.findings, self.findings_more, margins=12)
        self.most = [(label("", wrap=False), label("", muted=True, wrap=False)) for _ in range(6)]
        self.most_title = label("", "strong")
        self.most_card = Card(self.most_title, *(box(a, 1, b, across=True) for a, b in self.most), margins=12, gap=4)
        self.program_button = button("Show the program", self.show_program)
        self.all_button = button("Show everything", self.everything)
        self.missed = label("", "note")
        side = box(self.title, self.note, self.chart, self.findings_card, Card(grid, margins=12), self.most_card, box(self.program_button, self.all_button, 1, across=True), 1,
                   self.missed, label(HONEST, "note"), margins=16, gap=10)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = QWidget()
        inside.setLayout(side)
        area.setWidget(inside)
        area.setMinimumWidth(320)
        split = QSplitter()
        split.addWidget(self.views)
        split.addWidget(area)
        split.setSizes([780, 340])
        split.setStretchFactor(0, 1)
        split.setChildrenCollapsible(False)
        return ui.page(head, ui.Line(), split, gap=0)

    def eventFilter(self, watched, event):
        if watched is self.table and event.type() == QEvent.Type.Resize:
            for column, room in ((2, 990), (4, 800)):   # the side panel has them too
                self.table.setColumnHidden(column, event.size().width() < room)
        return super().eventFilter(watched, event)

    # Starting and stopping

    def start(self):
        """Begin to count. It goes on until the window is closed, so that the page has something to show when the user comes back."""
        if self.counter:
            return
        try:
            self.counter = Counter()
        except NoCounter as e:
            self.fail(str(e))
            return
        w = self.window_
        self.traffic = Traffic(w.programs, w.apps, w.load, watch=self.watch)
        self.table.clear()
        self.rows, self.moved = {}, set()
        self.notifier = QSocketNotifier(self.counter.fileno(), QSocketNotifier.Type.Read, self)
        self.notifier.activated.connect(self.arrived)
        self.patience.start()
        self.stack.setCurrentIndex(0)
        self.choose(None, None, None)

    def stop(self):
        self.patience.stop()
        if self.notifier:
            self.notifier.setEnabled(False)
            self.notifier.deleteLater()
            self.counter.close()
            self.watch.save()
        self.counter = self.notifier = None

    def fail(self, why):
        self.stop()
        self.trouble.setText(why)
        self.stack.setCurrentIndex(1)

    def give_up(self, why):
        """The counter is gone. A recording ends with it, and without a window the whole program does, so the user hears of it first."""
        self.fail(why)      # before the message: while it is read, the window can be opened again and count again
        if self.record and self.keep(self.record.flush):
            self.record = None
            ui.tell(self, "The recording has stopped", why)
        self.show_record()

    def silence(self):
        self.give_up("The traffic counter does not answer. “sudo journalctl -u valcon-traffic” can say why.")

    def showEvent(self, event):
        super().showEvent(event)
        self.start()
        self.asker.start()
        self.ask_network()
        if self.traffic:
            self.refresh()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.asker.stop()

    def arrived(self):
        try:
            second = [self.traffic.take(m) for m in self.counter.read()]
        except NoCounter as e:
            self.give_up(str(e))
            return
        seen = self.isVisible() and self.window_.windowHandle().isExposed()
        if not any(second):
            if seen and 0 < self.traffic.news < 50 and not self.window_.busy:   # a new connection shows before its first second is over
                self.traffic.show_early()
                self.refresh()
            return
        self.patience.start()
        if self.record:
            self.keep(self.record.tick)
        self.traffic.news = 0
        found = self.watch.take()
        if found and not (seen and self.window_.isActiveWindow()):
            self.window_.warn(found)
        if seen:
            self.refresh()

    # Showing

    def refresh(self):
        t = self.traffic
        for w, n in zip(self.now, t.now):
            w.setText(size(n, "/s"))
        if self.views.currentIndex():
            self.history.tick()
        else:
            self.stream.busy = self.window_.busy
            self.stream.show_talks(t.talks, t.beat, self.words)
            self.fill_table()
        self.fill_side()

    def words(self, talk):
        """How the picture names a computer: its name, a note, and whether the note is a warning."""
        if talk.clear():
            return self.traffic.place(talk), "Not encrypted" if talk.seal else "Usually not encrypted", True
        if talk.seal and not talk.seal.safe:
            return self.traffic.place(talk), f"{talk.seal.name}, which is not safe", True
        owner, code = self.owner(talk)
        return self.traffic.place(talk), "  ·  ".join(filter(None, (owner, country(code)))) or talk.service(), False

    def owner(self, talk):
        return self.traffic.owners.find(next(iter(talk.addresses))) if talk.addresses else ("", "")

    def fill_table(self):
        """Update what moved. Rows of quiet talks stay as they are."""
        talks, first = self.traffic.talks, not self.rows
        for talk in talks if first else [t for t in self.traffic.moving | self.moved if t.app.talks.get((t.name, t.incoming)) is t]:
            self.put(talk)
        self.moved = set(self.traffic.moving)
        if len(self.rows) > len(talks):
            for talk in set(self.rows) - set(talks):   # added up with others
                self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(self.rows.pop(talk)))
        if first or len(self.rows) < 300 or self.traffic.beat % 5 == 0:
            self.sort()

    def put(self, talk):
        row = self.rows.get(talk)
        if row is None:
            row = self.rows[talk] = Row(self.table)
            row.setData(0, Role.UserRole, talk)
            row.setIcon(0, ui.program_icon(talk.app.icon))
            for i in (5, 6, 7):
                row.setTextAlignment(i, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        place, (owner, code), service, total = self.traffic.place(talk), self.owner(talk), talk.service(), sum(talk.total)
        seal = self.traffic.encryption(talk)
        lock = "object-unlocked" if talk.clear() or talk.seal and not talk.seal.safe else "object-locked" if talk.tls else ""
        if row.lock != lock:
            row.lock = lock
            row.setIcon(1, QIcon.fromTheme(lock))
        tip = self.sealed(talk) if lock else ""
        if row.toolTip(1) != tip:
            row.setToolTip(1, tip)
        row.show((talk.app.title.casefold(), place, owner, service, seal, *talk.now, total),
                 (talk.app.title, place + (" (it called)" if talk.incoming else ""), owner, service, seal, *(size(n, "/s") if n else "" for n in talk.now), size(total)))
        self.sift(row)

    @staticmethod
    def sealed(talk):
        """How a talk is encrypted, in full."""
        if talk.seal:
            return talk.seal.words
        if talk.tls:
            return "Begins with TLS"
        if talk.clear():
            return "Usually none, so others on the way can read it"
        return "Not known: it did not begin with TLS, SSH or HTTP" if talk.unknown else ""

    def sort(self):
        header = self.table.header()
        self.table.setSortingEnabled(False)
        self.table.sortItems(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def sift(self, row):
        words = self.window_.search.text().casefold().split()
        if words or row.isHidden():
            talk = row.data(0, Role.UserRole)
            hay = " ".join((talk.app.title, talk.name, *self.owner(talk), country(self.owner(talk)[1]), talk.service(), *list(talk.addresses)[:50])).casefold()
            row.setHidden(not all(w in hay for w in words))

    def search(self):
        for row in self.rows.values():
            self.sift(row)
        if self.views.currentIndex():
            self.history.fill()

    # What the user selected

    def row_chosen(self, row, _old=None):
        if row:
            talk = row.data(0, Role.UserRole)
            self.choose(talk.app, talk.name, talk.incoming)

    def choose(self, app, name, incoming):
        self.pick, self.look_back = (app, name, incoming), None
        self.stream.select(app, name)
        mine = self.selected()
        self.table.blockSignals(True)
        self.table.setCurrentItem(self.rows.get(mine[0]) if app and name is not None and mine else None)
        self.table.blockSignals(False)
        if mine and any(self.pick[:2]) and mine[0] in self.rows:
            self.table.scrollToItem(self.rows[mine[0]])
        self.fill_side()

    def selected(self):
        """The talks that the side is about, the biggest first."""
        app, name, incoming = self.pick
        found = [t for t in (app.talks.values() if app else self.traffic.talks)
                 if (name is None or t.name == name) and (incoming is None or t.incoming == incoming)]
        return sorted(found, key=lambda t: sum(t.total), reverse=True)

    def fill_side(self):
        if self.views.currentIndex() and self.history.day:
            self.fill_past()
            return
        t, (app, name, _), talks = self.traffic, self.pick, self.selected()
        if not talks and any(p is not None for p in self.pick):   # it was added up with others
            self.choose(None, None, None)
            return
        whole = app is None and name is None
        self.chart.show()
        self.chart.show_values(t.history(None if whole else talks))
        first = talks[0] if talks else None
        self.title.setText("This computer" if whole else t.place(first) if name is not None else app.title)
        self.note.setText(f"Since {clock(t.began)}" if whole else app.note if app and name is None else "")
        facts = dict.fromkeys(FACTS, "")
        if whole:
            received, sent = t.total
        else:
            received, sent = (sum(talk.total[way] for talk in talks) for way in (0, 1))
            facts["First seen"], facts["Last seen"] = clock(min(x.began for x in talks)), clock(max(x.seen for x in talks))
        if app:
            facts["Program"] = app.title if name is not None else ""
            facts["Program file"] = "\n".join(plain(f) for f in list(app.files)[:4])
        if name is not None:
            addresses = [a for talk in talks for a in talk.addresses]
            owner, code = self.owner(first)
            facts["Address"] = ", ".join(addresses[:3]) + (f" and {len(addresses) - 3} more" if len(addresses) > 3 else "")
            facts["Network"], facts["Country"], facts["Service"] = owner, country(code), first.service()
            facts["Encryption"] = self.sealed(first)
            if first.links and not first.others:
                last, beat = first.last[-1] if first.last else None, first.rhythm()
                how = "" if not last else last.fate() or (f"the last took {lasted(last.ended - last.began)}" if last.ended and last.watched else "")
                facts["Connections"] = f"{first.links:,}" + (f", {how[:1].lower() + how[1:]}" if how else "")
                facts["Rhythm"] = f"About every {lasted(beat)}. Programs that report to a server do that, such as mail, and so does malware." if beat else ""
            facts["Began with"] = "The other computer called" if first.incoming else ""
            facts["Goes through"] = ", ".join(sorted({t.card_name(c) for talk in talks for c in talk.cards} - {""}))
        facts["Received"], facts["Sent"] = size(received), size(sent)
        self.fill_facts(facts)
        self.fill_findings(app, name)
        self.fill_most(whole or app is None, talks if not (app and name is not None) else [])
        self.program_button.setVisible(bool(app and app.processes))
        self.all_button.setVisible(not whole)
        self.missed.setVisible(t.missed > 0)
        self.missed.setText(f"{size(t.missed)} passed too fast to tell whose they were.")

    def fill_facts(self, facts):
        for key, (caption, value) in self.facts.items():
            text = plain(facts[key], 600) if key != "Program file" else facts[key]
            if value.text() != text:
                value.setText(text)
            if value.isHidden() != (not text):
                caption.setVisible(bool(text))
                value.setVisible(bool(text))

    def fill_findings(self, app, name):
        """What deserves a look, the newest first. Of what came at the same moment, the most important first, as only a few have room."""
        found = [f for f in reversed(self.watch.findings) if (app is None or f.app is app) and (name is None or f.name == name)]
        found.sort(key=lambda f: (int(f.when), f.urgent), reverse=True)
        learning = self.watch.learning if app is None and name is None else 0
        more = len(found) - len(self.findings)
        note = f"and {more} more" if more > 0 else ""
        if learning:
            note = f"It learns what is usual here for {lasted(learning)} more, and then says when a program does something new."
        self.findings_card.setVisible(bool(found or learning))
        for w, f in zip(self.findings, [*found[:5], *[None] * 5]):
            w.setVisible(f is not None)
            text = f"{clock(f.when)}  {f.words}" if f else ""
            if w.text() != text:
                w.setText(text)
        self.findings_more.setVisible(bool(note))
        self.findings_more.setText(note)

    def fill_past(self):
        """The side for a recorded day, or for one line of it."""
        e, facts = self.look_back, dict.fromkeys(FACTS, "")
        self.chart.hide()
        self.findings_card.hide()
        self.missed.hide()
        self.program_button.hide()
        self.all_button.setVisible(e is not None)
        self.title.setText(plain(e.place, 253) if e else self.history.days.currentText())
        self.note.setText(time.strftime("%Y-%m-%d %H:%M", time.localtime(e.began)) if e else "")
        if e:
            facts |= {"Program": e.program, "Program file": e.file, "Address": e.address, "Network": e.owner, "Country": country(e.country) or e.country,
                      "Service": e.about, "Encryption": e.seal, "Connections": f"{e.count:,} new in this minute" if e.count else "",
                      "Began with": "The other computer called" if e.incoming else ""}
        some, sums = [e] if e else self.history.entries, {}
        facts["Received"], facts["Sent"] = (size(sum(x.bytes[way] for x in some)) for way in (0, 1))
        for x in [] if e else some:
            sums[x.program] = sums.get(x.program, 0) + sum(x.bytes)
        self.fill_facts(facts)
        self.show_most("Programs", sums)

    def fill_most(self, by_app, talks):
        """Who has the most traffic: the programs, or the computers that a program talks to."""
        sums = {}
        for talk in talks:
            key = talk.app.title if by_app else self.traffic.place(talk)
            sums[key] = sums.get(key, 0) + sum(talk.total)
        self.show_most("Programs" if by_app else "Most traffic with", sums)

    def show_most(self, title, sums):
        self.most_card.setVisible(bool(sums))
        self.most_title.setText(title)
        top = sorted(sums.items(), key=lambda s: s[1], reverse=True)
        for (name, value), found in zip(self.most, [*top[:6], *[None] * 6]):
            name.setVisible(found is not None)
            value.setVisible(found is not None)
            if found:
                name.setText(name.fontMetrics().elidedText(plain(found[0], 200), Qt.TextElideMode.ElideMiddle, 200))
                value.setText(size(found[1]))

    # Looking back

    def toggle_history(self):
        """Change between now and what was."""
        on = self.views.currentIndex() == 0 and self.traffic is not None
        self.history_button.setChecked(on)
        self.views.setCurrentIndex(int(on))
        if on:
            self.history.open()
        else:
            self.choose(None, None, None)
            self.refresh()

    def entry_chosen(self, entry):
        """The user selected a line of the history."""
        if isinstance(entry, Entry) or entry is None:
            self.pick, self.look_back = (None, None, None), entry
            self.fill_side()
        else:
            self.choose(entry.app, entry.talk.name, entry.incoming)

    def everything(self):
        self.history.table.setCurrentItem(None)
        self.choose(None, None, None)

    def forget(self):
        if ui.ask(self, "Forget what is usual?", "Task Monitor then learns again which programs use the network and where they go. Recordings stay.", "Forget"):
            try:
                self.watch.forget()
            except OSError as e:
                ui.tell(self, "The file could not be deleted", surface.reason(e))

    def show_program(self):
        app = self.pick[0]
        for pid, started in reversed(list(app.processes.items()) if app else []):
            p = self.window_.programs.find(pid)
            if p and p.started == started:
                self.window_.go_to((pid, started))
                return
        ui.tell(self, f"{app.title} has ended", "It is not in the list of programs anymore.")

    # The network

    def ask_network(self):
        ask = QProcess(self)

        def answered(*_):
            try:
                text = bytes(ask.readAllStandardOutput().data()).decode(errors="replace")
            except RuntimeError:
                return   # the window is closed
            ask.deleteLater()
            self.show_network(networks(text))
        ask.finished.connect(answered)
        ask.errorOccurred.connect(lambda _: ask.deleteLater())
        ask.start("/usr/bin/nmcli", ["-t", "-e", "yes", "-f", "GENERAL,IP4,AP", "device", "show"])

    def show_network(self, nets):
        self.nets = nets
        if self.traffic:
            self.traffic.owners.refresh()
        tunnels = [plain(n[1], 40) for n in nets if n[0] in ("wireguard", "tun", "vpn", "ip-tunnel")]
        real = [n for n in nets if n[0] in ("wifi", "ethernet", "gsm", "cdma", "bluetooth")]
        kind, name, address, signal, security = min(real, key=lambda n: n[0] != "wifi", default=("", "", "", "", None))
        title = {"wifi": f"Wi-Fi “{plain(name, 40)}”", "ethernet": "Wired network", "": "No network"}.get(kind, plain(name, 40))
        open_ = kind == "wifi" and security == ""
        self.net_name.setText(title)
        self.net_note.setText("  ·  ".join(filter(None, (
            f"Signal {signal} %" if signal else "", address, f"VPN “{tunnels[0]}”" if tunnels else "",
            "Open Wi-Fi: anyone nearby can read what is not encrypted" if open_ and not tunnels else ""))))
        icon = QIcon.fromTheme({"wifi": "network-wireless", "": "network-disconnect"}.get(kind, "network-wired"))
        self.net_icon.setPixmap(icon.pixmap(28, 28))

    # Keeping it

    def keep(self, action):
        """Do something with the recording. If that fails, it ends and says so."""
        try:
            action()
            return True
        except OSError as e:
            self.record = None
            ui.tell(self, "The recording has stopped", f"The table could not be written. {surface.reason(e)}.")
            self.show_record()     # last, because the program ends here if its window is closed
            return False

    def toggle_record(self):
        if self.record:
            self.end_record()
        elif self.traffic:
            def begin():
                self.record = Record(self.traffic)
            self.keep(begin)
        self.show_record()

    def end_record(self):
        if self.record:
            self.keep(self.record.flush)
            self.record = None
        self.show_record()

    def show_record(self):
        on = self.record is not None
        self.record_button.setChecked(on)
        self.record_button.setText("Recording" if on else "Record")
        self.record_button.setIcon(QIcon.fromTheme("media-playback-stop" if on else "media-record"))
        self.window_.show_recording(on)

    def open_recordings(self):
        if os.path.isdir(Record.FOLDER):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Record.FOLDER)))
        else:
            ui.tell(self, "There are no recordings yet", "Turn on Record to keep a table of who talks to whom.")

    def save_table(self):
        name = f"Traffic {time.strftime('%Y-%m-%d %H.%M')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Save the traffic", str(Path.home() / name), "Tables (*.csv)")
        if path:
            try:
                with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", newline="") as f:
                    tables.write(f, self.traffic.rows())
            except OSError as e:
                ui.tell(self, "The table could not be saved", surface.reason(e))

    def summary(self):
        """The traffic in words, for work notes."""
        t = self.traffic
        lines = [f"Traffic of {platform.node()}, {time.strftime('%Y-%m-%d %H:%M', time.localtime(t.began))} to {time.strftime('%H:%M')}",
                 "  ·  ".join(filter(None, (self.net_name.text(), self.net_note.text()))), f"{size(t.total[0])} received, {size(t.total[1])} sent"]
        for app in sorted(t.apps.values(), key=lambda a: sum(sum(x.total) for x in a.talks.values()), reverse=True):
            talks = sorted(app.talks.values(), key=lambda x: sum(x.total), reverse=True)
            if not talks:
                continue
            lines += ["", f"{app.title}: {size(sum(x.total[0] for x in talks))} received, {size(sum(x.total[1] for x in talks))} sent"]
            for x in talks[:20]:
                owner, code = self.owner(x)
                about = ", ".join(filter(None, (next(iter(x.addresses), ""), owner, country(code), x.service(), "it called" if x.incoming else "",
                                                ("not encrypted" if x.seal else "usually not encrypted") if x.clear() else x.seal.name if x.seal else "")))
                lines.append(f"  {t.place(x)} ({about}): {size(x.total[0])} received, {size(x.total[1])} sent")
            if len(talks) > 20:
                lines.append(f"  and {len(talks) - 20} more")
        return "\n".join(lines) + "\n"

    def copy_summary(self):
        QApplication.clipboard().setText(self.summary())

    def restyle(self):
        self.stream.restyle()
        self.chart.update()
