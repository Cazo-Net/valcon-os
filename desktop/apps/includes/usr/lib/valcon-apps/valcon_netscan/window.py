"""The scanner's window: approve a network, scan it, and look at its devices."""
import datetime
import ipaddress
import json
import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QProcess, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QLineEdit, QMainWindow,
                               QProgressBar, QSplitter, QStackedWidget)

from valcon_ai.engagement import create
from valcon_ai.scope import Scope, ScopeError
from valcon_apps import sandbox, tables, ui
from valcon_apps.ui import box, button, label, plain, surface

from . import space
from .ports import DEPTHS, KNOWN, looks_like

LIBRARY = Path(__file__).resolve().parents[1]
ENGINE = ["/usr/bin/python3", "-I", "-c", "import runpy, sys; sys.path.insert(0, sys.argv[1]); runpy.run_module('valcon_netscan.engine', "
          "run_name='__main__')", str(LIBRARY)]


def date(text):
    return QLocale().toString(datetime.datetime.fromisoformat(text).astimezone(), QLocale.FormatType.ShortFormat)


def number(port, new):
    """The number of a port, at the end of its row."""
    return ui.page(*([label("New", "note", wrap=False)] if new else []), surface.Tag(str(port)), across=True, gap=10)


class Window(ui.ThemeWatch, QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1120, 720)
        self.net = self.engine = self.shown = None
        self.stopped, self.rest, self.place = False, b"", None
        self.redraw = QTimer(self, singleShot=True, interval=200)   # results come faster than anyone can read
        self.redraw.timeout.connect(self.fill)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.pages.addWidget(self.make_start())
        self.pages.addWidget(self.make_main())
        self.show_start()

    # The approved networks, and a new one

    def make_start(self):
        self.nets = ui.rows("Approved networks", large=True)
        self.nets.itemActivated.connect(lambda i: self.open(i.data(Qt.ItemDataRole.UserRole)))
        self.nets.itemClicked.connect(lambda i: self.open(i.data(Qt.ItemDataRole.UserRole)))
        self.name, self.addresses, self.owner = QLineEdit(), QLineEdit(), QLineEdit()
        self.name.setPlaceholderText("Home, or the client's name")
        self.addresses.setPlaceholderText("192.168.1.0/24")
        self.owner.setPlaceholderText("My own network, or the contract and its date")
        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("Name:", self.name)
        form.addRow("Addresses:", self.addresses)
        form.addRow("Permission:", self.owner)
        self.sure = QCheckBox("This network is mine, or its owner has allowed me to scan it")
        self.problem = label()
        self.problem.hide()
        self.found = label("", "note")
        self.approve_button = button("Approve this network", self.approve, main=True)
        self.form = ui.Sides(
            ui.Card(label("Approve a network", "heading"),
                    label("Scanning a network without its owner's permission is against the law in many countries.", muted=True),
                    form, self.found, self.sure, self.problem, 1, box(1, self.approve_button, across=True), gap=10),
            ui.points(("shield-check", "Only what you approve", "Valcon contacts the addresses in this form and no others."),
                      ("lock", "It logs in nowhere", "A scan opens connections and looks at what answers."),
                      ("history", "It remembers", "A device that was not there last time stands out.")))
        self.new_button = surface.Button("Approve another network", self.show_form, "plus")
        self.known = ui.Card(self.nets, margins=6)
        return ui.Opening("radar", "See what is on your network", "Every device, what it offers, and what is new since the last scan.",
                          self.known, self.form, actions=[self.new_button])

    def show_form(self):
        self.place = space.here()
        self.form.show()
        self.new_button.hide()
        self.found.setText(f"This computer is on {self.place['network']}." if self.place else "This computer is not on a local network now.")
        if self.place and not self.addresses.text():
            self.addresses.setText(self.place["network"])
        self.name.setFocus()

    def show_start(self):
        if self.engine:
            return
        if self.net:
            self.net.close()
            self.net = None
        self.setWindowTitle(ui.names.name("netscan"))
        self.nets.clear()
        saved = space.saved()
        for folder, scope in saved:
            self.nets.addItem(ui.row(scope.client, ", ".join(map(str, space.networks(scope)[:4])), "network", str(folder)))
        self.known.setVisible(bool(saved))
        self.nets.setFixedHeight(min(6, len(saved)) * (self.nets.sizeHintForRow(0) + 2) + 2 if saved else 1)
        self.form.setVisible(not saved)
        self.new_button.setVisible(bool(saved))
        if not saved:
            self.show_form()
        self.pages.setCurrentIndex(0)

    def approve(self):
        name = self.name.text().strip()
        try:
            for text in self.addresses.text().split():
                try:
                    ipaddress.ip_network(text, strict=False)
                except ValueError:
                    raise ScopeError(f"{text} is not a network or an address. Write it like 192.168.1.0/24. Names are scanned with Nazron (Recon).") from None
            if not self.sure.isChecked():
                raise ScopeError("Confirm that you may scan this network.")
            folder = "".join(c if c.isalnum() or c in "-_" else "-" for c in name).strip("-").lower()
            if not folder:
                raise ScopeError("Give the network a name.")
            if not self.owner.text().strip():
                raise ScopeError("Write who allowed the scan, for example “My own network”.")
            space.addresses(Scope(name, self.owner.text(), self.addresses.text().split()))   # before anything is written
            engagement = create(folder, name, self.owner.text(), self.addresses.text(), "", "", "")
        except (ScopeError, OSError) as e:
            self.problem.setText(plain(surface.reason(e)))
            self.problem.show()
            return
        self.problem.hide()
        for f in (self.name, self.addresses, self.owner):
            f.clear()
        self.sure.setChecked(False)
        self.open(engagement.folder)

    def open(self, folder):
        try:
            self.net = space.Network(folder)
        except (ScopeError, OSError, space.Busy) as e:
            ui.tell(self, "This network cannot be opened", plain(surface.reason(e)))
            return
        self.setWindowTitle(plain(self.net.scope.client, 80))
        self.title.setText(plain(self.net.scope.client, 80))
        self.approved.setText("Approved: " + plain(", ".join(map(str, space.networks(self.net.scope))), 100))
        self.shown = None
        self.pages.setCurrentIndex(1)
        self.fill()
        self.scan_button.setFocus()

    # Devices

    def make_main(self):
        self.title, self.approved, self.summary = label("", "title", wrap=False), label("", "note", wrap=False), label("", muted=True, wrap=False)
        self.depth = QComboBox()
        for name, (what, _ports) in DEPTHS.items():
            self.depth.addItem(name)
            self.depth.setItemData(self.depth.count() - 1, what, Qt.ItemDataRole.ToolTipRole)
        self.depth.setToolTip("How many ports to try on each device")
        self.depth.setAccessibleDescription("How many ports to try on each device")
        self.scan_button = button("Scan", self.start_or_stop, main=True, tip="Scan this network (F5)")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(4)
        self.progress.setMaximum(1000)
        keep = self.progress.sizePolicy()       # nothing moves when it comes and goes with a scan
        keep.setRetainSizeWhenHidden(True)
        self.progress.setSizePolicy(keep)
        self.back = button("", self.show_start, "go-previous", tip="All networks")
        top = ui.page(self.back, box(self.title, self.approved, gap=2), 1, self.summary, self.depth, self.scan_button, across=True,
                      margins=(16, 12, 16, 12), gap=12)
        self.list = ui.rows("Devices", large=True)
        self.list.currentItemChanged.connect(lambda item, _old: self.show_device(item.data(Qt.ItemDataRole.UserRole) if item else None))
        self.export_button = button("Save as a table", self.export, "document-save")
        left = ui.page(self.list, box(self.export_button, 1, across=True), margins=12)
        self.details = box(margins=(28, 26, 28, 26), gap=16)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        area = ui.Scroll(ui.page(self.details))
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(area)
        split.setSizes([400, 720])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        page = ui.page(top, self.progress, ui.Line(), split, gap=0)
        page.layout().setStretch(3, 1)
        QShortcut(QKeySequence("F5"), page, lambda: self.engine or self.start_or_stop(), context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return page

    def fill(self):
        """Show the devices, and keep the chosen one."""
        net = self.net
        if not net:
            return
        place, own = space.here(), space.own_addresses(space.networks(net.scope))
        self.gateway = place["gateway"] if place else ""
        self.own = own
        self.list.blockSignals(True)
        spot = self.list.verticalScrollBar().value()
        self.list.clear()
        fresh, silent = 0, "Did not answer" if self.complete() else "Not reached yet"
        for key, d in net.listed():
            ports = net.ports(d)
            gone, new = d["last"] != net.number, net.is_new(d)
            fresh += new
            facts = [d["address"], "New" if new else "", silent if gone else f"{len(ports)} open" if ports else ""]
            item = ui.row(self.name_of(d), "  ·  ".join(f for f in facts if f), looks_like(ports, d["address"] == self.gateway)[1], key)
            self.list.addItem(item)
            if key == self.shown:
                self.list.setCurrentItem(item)
        self.list.verticalScrollBar().setValue(spot)
        self.list.blockSignals(False)
        here = sum(d["last"] == net.number for d in net.devices.values())
        last = f"  ·  {date(net.scans[-1]['started'])}" if net.scans and not self.engine else ""
        self.summary.setText(f"{here} device{'s' * (here != 1)}" + (f", {fresh} new" if fresh else "") + last if net.scans else "Not scanned yet")
        self.export_button.setEnabled(bool(net.devices))
        self.scan_button.setText("Stop" if self.engine else "Scan again" if net.scans else "Scan")
        self.depth.setEnabled(not self.engine)
        self.back.setEnabled(not self.engine)
        self.progress.setVisible(bool(self.engine))
        if not self.engine:
            self.progress.setValue(0)
        self.show_device(self.shown)

    def name_of(self, d):
        return plain(d["label"] or d["name"] or ("This computer" if d["address"] in self.own else "")
                     or ("Router" if d["address"] == self.gateway else "") or (d["maker"] if not d["maker"].startswith("Private") else "")
                     or d["address"], 60)

    def complete(self):
        """Whether the latest scan came to its end. Before that, a device without an answer may not have been asked."""
        return bool(self.net.scans) and self.net.scans[-1]["result"] == "done"

    def show_device(self, key):
        d = self.net.devices.get(key) if self.net else None
        editing = getattr(self, "label_field", None)
        if editing and editing.hasFocus() and key == self.shown and d:
            return   # don't pull the field away while the user types in it
        self.shown, self.label_field = key if d else None, None
        ui.clear(self.details)
        if not d:
            words = ("Choose a device." if self.net and self.net.devices else "Looking for devices…" if self.engine else
                     "No device answered. Check that this computer is connected to this network, then scan again." if self.net and self.complete() else
                     "Scan this network to see its devices. The scan opens connections and logs in nowhere.")
            self.details.addWidget(label(words, muted=True))
            return
        ports = self.net.ports(d)
        guess, icon = looks_like(ports, d["address"] == self.gateway)
        name = surface.words(self.name_of(d), 1.7, 600, "loud")
        self.details.addWidget(ui.page(surface.Badge(icon, 52), box(name, *([label(guess, muted=True)] if guess else []), gap=2), across=True, gap=16))
        field = self.label_field = QLineEdit(d["label"])
        field.setPlaceholderText("For example: Kitchen printer")
        field.setAccessibleName("Your name for it")
        field.setMaxLength(60)
        field.editingFinished.connect(lambda: self.rename(key, field.text()))
        about = ui.Card(label("Your name for it", "strong"), field, ui.Line(), ui.facts(
            ("Address", d["address"]), ("Name", d["name"]), ("Hardware", d["mac"]), ("Maker", d["maker"]), ("Last seen", date(d["seen"]))), gap=12)
        rows = []
        for port, p in ports.items():
            what, note = KNOWN.get(port, ("", ""))
            new = self.net.number > 1 and p["first"] == self.net.number and d["first"] != self.net.number
            row = surface.Row(what or "Unknown service", note, number(port, new))
            if p["text"]:
                row.lines.insertWidget(2, label(plain(p["text"]), muted=True, select=True))   # what the service says about itself
            rows.append(row)
        if not rows:
            rows.append(surface.Row("No open ports found", "The device answered, but it offers nothing on the ports that were tried."
                                    if d["last"] == self.net.number else "The device did not answer in the last scan." if self.complete() else
                                    "The latest scan has not reached this device.", icon="shield-check"))
        found = ui.page(label(f"{len(ports)} open port{'s' * (len(ports) != 1)}" if ports else "Open ports", "heading"), surface.Rows(*rows),
                        label("The kind of device is a guess from its ports. The scan does not test for weaknesses.", "note"), 1, gap=10)
        self.details.addWidget(ui.Sides(found, ui.page(label("About it", "heading"), about, 1, gap=10), (3, 2), least=720, gap=20))

    def rename(self, key, text):
        d = self.net.devices.get(key) if self.net else None
        if d and d["label"] != text.strip():
            d["label"] = text.strip()
            self.keep()
            self.redraw.start()

    def keep(self):
        try:
            self.net.save()
        except OSError as e:
            ui.tell(self, "The results could not be saved", plain(e.strerror))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save the devices as a table", str(Path.home() / "devices.csv"), "Table (*.csv)")
        if path:
            try:
                with open(path, "w", newline="") as f:
                    tables.write(f, self.net.table())
            except OSError as e:
                ui.tell(self, "The table could not be saved", plain(e.strerror))

    # Scanning

    def start_or_stop(self):
        if self.engine:
            self.stopped = True
            self.engine.kill()
            return
        depth = self.depth.currentText()
        place = space.here()
        try:
            job = self.net.job(DEPTHS[depth][1])
            argv = sandbox.wrap(ENGINE, network=True, show=[LIBRARY])
        except (ScopeError, OSError) as e:
            ui.tell(self, "Nothing was scanned", plain(surface.reason(e)))
            return
        if self.net.elsewhere(place) and not ui.ask(
                self, "Is this still the approved network?",
                f"This computer is on another network than before, and it uses the same addresses, {place['network']}. "
                "That happens in hotels, offices and other homes. Scan it only if this network is approved too.", "It is approved, scan it", danger=True):
            return
        self.net.remember(place)
        try:
            self.net.begin(depth)
        except OSError as e:   # a scan that cannot be written down does not run
            ui.tell(self, "Nothing was scanned", plain(e.strerror))
            return
        self.stopped, self.rest, self.done = False, b"", False
        self.engine = QProcess(self)
        self.engine.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        self.engine.readyReadStandardOutput.connect(self.read)
        self.engine.finished.connect(self.ended)
        self.engine.errorOccurred.connect(lambda e: self.ended() if e == QProcess.ProcessError.FailedToStart else None)
        self.engine.start(argv[0], argv[1:])
        self.engine.write(json.dumps(job).encode())
        self.engine.closeWriteChannel()
        self.fill()

    def read(self):
        *lines, self.rest = (self.rest + self.engine.readAllStandardOutput().data()).split(b"\n")
        if len(self.rest) > 1 << 20:
            self.engine.kill()
        for text in lines:
            text = text.decode(errors="replace")
            if self.net.feed(text):
                if not self.redraw.isActive():
                    self.redraw.start()
                continue
            try:
                m = json.loads(text)
                if m["kind"] == "progress":
                    part = min(1.0, m["done"] / max(1, m["of"]))
                    self.progress.setValue(int(200 * part if m["stage"] == "find" else 200 + 800 * part))
                self.done |= m["kind"] == "done"
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                pass

    def ended(self, *_):
        if not self.engine:
            return
        said = bytes(self.engine.readAllStandardError().data()).decode(errors="replace").strip()
        self.engine.deleteLater()
        self.engine = None
        result = "done" if self.done else "stopped" if self.stopped else "failed"
        try:
            self.net.finish(result)
        except OSError as e:
            ui.tell(self, "The results could not be saved", plain(e.strerror))
        self.fill()
        if result == "failed":
            print(said, file=sys.stderr)
            ui.tell(self, "The scan stopped early", plain(said.split("\n")[-1]) or "The scanner ended without a reason.")

    def restyle(self):
        if self.net:
            self.redraw.start()

    def closeEvent(self, event):
        if self.engine:
            self.stopped = True
            self.engine.kill()
            self.engine.waitForFinished(3000)
        if editing := getattr(self, "label_field", None):   # a name that is still being typed
            self.rename(self.shown, editing.text())
        event.accept()
