"""The store's window. It decides what happens; look.py paints it."""
import getpass
import json
import os
import pwd
import re
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QMimeDatabase, QProcess, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from valcon_apps import ui
from valcon_apps import way as ways_to_run
from valcon_apps.awake import Awake
from valcon_linux import apps as for_linux
from valcon_linux import look as linux_file
from valcon_windows import apps as for_windows
from valcon_windows import look as windows_file
from valcon_windows import support

from . import catalog, devices, finding, hub, identity, look, pictures, ratings, trouble, windows
from .debian import KEEP

HERE = Path(__file__).parent


def helper(name):
    """The command that runs this part of the store as a program of its own."""
    return ["/usr/bin/python3", "-I", "-c", f"import sys; sys.path.insert(0, sys.argv.pop(1)); from valcon_store.{name} import main; sys.exit(main(sys.argv[1:]))", str(HERE.parent)]


WORKER = helper("flathub")
UNPACK = helper("archive")
ROOT = ["/usr/bin/pkexec", "/usr/lib/valcon-apps/valcon_store/debian.py"]
WINDOWS = ["/usr/bin/valcon-windows"]
LINUX = ["/usr/bin/valcon-linux-app"]
PACKAGE = [ROOT[0], "/usr/lib/valcon-apps/valcon_linux/package.py"]
GAMING = ways_to_run.GAMING
DEVICES = [ROOT[0], "/usr/lib/valcon-apps/valcon_store/devices.py"]
LIVE = Path("/run/live/medium")
PROGRAMS = Path("/usr/share/applications")
PART_OF_VALCON = Path("/usr/share/valcon-store/part-of-valcon")
DAY = 86400
TABS = ("Discover", "Create", "Develop", "Work", "Hub", "Updates")
FETCHING = "Still fetching the full list of apps. What it has shows up here by itself."
WINDOWS_ICON = "/usr/share/icons/ValconDark/files/application-x-ms-dos-executable.svg"
REACH = "Your folder “Windows”, the internet, sound and the microphone, and what you see and type in other apps for Windows and a few older ones for " \
        "Linux. Not your other files, and not a client's."
PORTION = 36  # cards that are made at once; more follow while the user scrolls
# The word on an app's card, for the first of these AppStream categories that it has.
TAGS = (("Security", "Security"), ("Game", "Game"), ("Development", "Developer"), ("IDE", "Developer"), ("Audio", "Audio"), ("Video", "Media"),
        ("AudioVideo", "Media"), ("Graphics", "Creativity"), ("Photography", "Creativity"), ("Office", "Office"), ("Chat", "Chat"), ("InstantMessaging", "Chat"),
        ("Network", "Internet"), ("Education", "Learning"), ("Science", "Science"), ("System", "System"), ("Settings", "System"))


def size(count):
    return f"{count / 1e9:.1f} GB" if count >= 1e9 else f"{max(1, round(count / 1e6))} MB"


def app_id(ref):
    return ref.split("/")[1]


def tag_of(app):
    if app["kind"] == "package":
        return "Package"
    has = set(app["categories"].split())
    if {"Audio", "Video"} <= has:
        return "Media"
    if {"Network", "Monitor"} <= has:
        return "Network"
    return next((word for category, word in TAGS if category in has), "Tool")


class Job:
    """One thing for the store to do: a program that prints JSON lines."""

    def __init__(self, argv, kind="", item=None, offer=None, then=None):
        self.argv, self.kind, self.item, self.offer, self.then = argv, kind, item, offer, then
        self.percent, self.waiting, self.stopping, self.answer, self.process, self.rest = 0, False, False, {}, None, b""

    def can_stop(self):
        return self.argv[0] != ROOT[0] and self.kind in ("install", "unpack")  # apt must not be cut off halfway


class Item:
    """An app as the store shows it, with the places that it can come from."""

    def __init__(self, app, offers, icon, name="", words=""):
        self.app, self.offers, self.icon, self.key = dict(app), offers, icon, app["key"]
        self.name, self.summary = ui.plain(name or app["name"], 80), ui.plain(words or app["summary"], 200)
        self.tag, self.verified, self.rating = tag_of(app), False, None


class Window(hub.Hub, QMainWindow):
    def __init__(self, path=None):
        super().__init__()
        self.setWindowTitle(ui.names.name("store"))
        QApplication.instance().setProperty("KDE_COLOR_SCHEME_PATH", "/usr/share/color-schemes/ValconPlume.colors")  # for the window's frame
        self.setPalette(look.palette())
        self.resize(look.px(1130), look.px(800))
        self.setMinimumSize(look.px(620), look.px(480))
        self.path = path
        self.catalog = catalog.Catalog(path)
        self.picks, self.ratings, self.finder = catalog.picks(), ratings.read(), None
        self.awake = Awake(ui.names.name("store"))
        self.queue, self.job, self.source, self.facts, self.icons, self.windows = [], None, {}, {}, {}, []
        self.updates, self.looked, self.leaving, self.sure, self.behind = None, False, False, False, []
        self.hero, self.head, self.shots, self.details, self.item = None, None, None, None, None
        self.menu, self.packages, self.stays = finding.menu(PROGRAMS), None, {}
        self.unknown, self.looking = "", False  # why nobody knows if there are updates, and whether the store is finding out

        self.find = look.Search()
        self.tabs = look.Tabs(TABS)
        self.top = look.Top(self.tabs, self.find, look.Face(*self.user(), self.show_mine))
        self.stack = QStackedWidget()
        middle = QWidget()
        rows = QVBoxLayout(middle)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        rows.addWidget(self.top)
        rows.addWidget(self.stack, 1)
        self.setCentralWidget(middle)
        for w in (self, middle):
            w.setAutoFillBackground(True)
        self.fade, self.notice = look.Fade(middle), look.Notice(middle)
        self.tabs.chosen.connect(self.show_tab)
        self.find.textEdited.connect(lambda _t: self.typing.start())
        self.find.returnPressed.connect(self.first_result)
        self.typing = QTimer(self, singleShot=True, interval=130)
        self.typing.timeout.connect(self.search)
        self.unsure = QTimer(self, singleShot=True, interval=4000)
        self.unsure.timeout.connect(self.doubt)
        self.later = QTimer(self, singleShot=True, interval=30_000)
        self.later.timeout.connect(self.fetch)
        self.loader = pictures.Loader(self, lambda number, picture: self.shots and self.shots.came(number, picture))
        for keys, does in (("Ctrl+K", self.to_field), (QKeySequence.StandardKey.Find, self.to_field), (Qt.Key.Key_Escape, self.back), ("Alt+Left", self.back),
                           (Qt.Key.Key_PageDown, lambda: self.leaf(1)), (Qt.Key.Key_PageUp, lambda: self.leaf(-1))):
            QShortcut(QKeySequence(keys), self, does)
        for n, name in enumerate(TABS):
            QShortcut(QKeySequence(f"Ctrl+{n + 1}"), self, lambda name=name: self.show_tab(name))
        self.featured = [f for f in self.picks["featured"] if self.catalog.by_keys([f["key"]])]
        self.turn = int(time.time() // DAY) % max(1, len(self.featured))  # another one every day
        self.read_installed()
        self.hub_start()
        self.show_tab("Discover")
        self.fetching = True  # until freshen() knows better
        QTimer.singleShot(1200, self.freshen)  # after the first picture is there

    @staticmethod
    def user():
        """The user's name, and the picture that they chose for their account."""
        name = getpass.getuser()
        try:
            full = pwd.getpwnam(name).pw_gecos.split(",")[0].strip()
        except KeyError:
            full = ""
        for path in (Path.home() / ".face.icon", Path.home() / ".face", Path("/var/lib/AccountsService/icons") / name):
            if path.is_file():
                picture = QImageReader(str(path))
                picture.setDecideFormatFromContent(True)
                if not (found := QPixmap.fromImage(picture.read())).isNull():
                    return full or name, found
        return full or name, QPixmap()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.notice.fit()

    def keyPressEvent(self, event):
        """Any letter that nobody else wants starts a search."""
        text = event.text()
        if text and text.isprintable() and not text.isspace() and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.find.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.find.setText((self.find.text() if self.place() == "search" else "") + text)
            self.typing.start()
        else:
            super().keyPressEvent(event)

    def to_field(self):
        self.find.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.find.selectAll()

    def leaf(self, way):
        page = self.stack.currentWidget()
        bar = page.verticalScrollBar()
        page.scroll.value = float(bar.value())
        page.scroll.to(max(0, min(bar.maximum(), bar.value() + way * round(page.height() * .85))))

    # What there is, and what is installed.

    def freshen(self):
        """Fetch Flathub's list if it is older than a day. Nothing runs while the store is closed."""
        listed = catalog.FLATPAK / "appstream/flathub/x86_64/.timestamp"
        try:
            old = listed.stat().st_mtime < time.time() - DAY
        except OSError:
            old = True
        have = catalog.Catalog.info(catalog.CACHE / "catalog.db")
        self.fetching = old or have.get("made_from") != catalog.stamp(catalog.sources())
        if self.fetching:
            self.fetch()
        self.look_for_updates()
        pictures.tidy()

    def fetch(self):
        self.later.stop()
        self.fetching = True
        self.run(Job(["/usr/bin/nice", *WORKER, "refresh"], then=self.freshened))

    def freshened(self, job):
        self.fetching = False
        if not job.answer.get("done"):
            self.later.start()  # the internet may not have been there yet
            self.later.setInterval(min(2 * self.later.interval(), 600_000))
            page = self.stack.currentWidget()
            if self.place() == "search" and FETCHING in page.words:
                self.open_installer(page.installer) if page.installer else self.search()
            return
        before = self.discover_keys()
        self.catalog, self.ratings, self.finder = catalog.Catalog(self.path), ratings.read(), None
        for page in (self.stack.currentWidget(), *self.behind):
            for shown in (*page.findChildren(look.Card), getattr(page, "head", None), getattr(page, "hero", None)):
                if shown and shown.item:
                    shown.rate(self.ratings.get(shown.item.key))
        self.featured = [f for f in self.picks["featured"] if self.catalog.by_keys([f["key"]])]
        self.turn %= max(1, len(self.featured))
        if self.place() == "Discover" and not self.behind and before != self.discover_keys():
            self.show_tab("Discover")
        elif self.place() == "search":
            page = self.stack.currentWidget()
            self.open_installer(page.installer) if page.installer else self.search()

    def look_for_updates(self):
        if self.looked or self.looking:
            return
        self.unknown = ""
        if any(s == "flathub" for s, _ in self.installed):
            self.looked = self.looking = True
            self.run(Job([*WORKER, "updates"], then=self.found_updates))
        else:
            self.updates = []

    def found_updates(self, job):
        self.looking = False
        if not self.looked:  # something has changed since this began
            self.look_for_updates()
            return
        if not job.answer.get("done"):
            self.unknown = "The internet can't be reached, so nobody knows if there are updates." if job.answer.get("offline") else \
                f"Looking for updates didn't work. {trouble.words(job.answer)}"
        else:
            # Runtimes that apps share count as one update of their own only when no app has one.
            every = job.answer["updates"]
            self.updates = [r for r in every if r.startswith("app/")] or every[:1]
        self.tabs.badge(len(self.updates or ()))
        self.redraw_updates()

    def read_installed(self):
        """Read what is installed from dpkg's and flatpak's own files, which takes a few milliseconds."""
        found, name = set(), ""
        try:
            with open("/var/lib/dpkg/status", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("Package: "):
                        name = line[9:].strip()
                    elif line == "Status: install ok installed\n" or line == "Status: hold ok installed\n":
                        found.add(("debian", name))
        except OSError:
            pass
        found |= {("valcon", o["key"]) for o in self.menu}
        for base in (catalog.FLATPAK, Path("/var/lib/flatpak")):
            for active in base.glob("app/*/x86_64/*/active"):
                found.add(("flathub", f"app/{active.parts[-4]}/x86_64/{active.parts[-2]}"))
        self.windows = self.for_windows() + self.for_linux()
        self.installed = found | {(offer["source"], offer["ref"]) for a in self.windows for offer in a["offers"]}

    @staticmethod
    def for_linux():
        """The programs that the user has opened or installed from a file, in the form that apps of the catalog have."""
        def one(source, ref, name, icon, launch=""):
            return {"key": f"{source}:{ref}", "name": name, "summary": "From a file that you opened", "about": "", "icon": icon, "launch": launch,
                    "kind": "desktop-application", "categories": "", "shots": "", "offers": [{"source": source, "ref": ref, "maker": "", "license": "", "free": None,
                                                                                              "verified": None, "homepage": "", "version": ""}]}
        return [*(one("file", app.key, app.name, str(app.icon) if app.icon.exists() else "") for app in for_linux.apps()),
                *(one("package", name, name, "", launch.name if launch else "") for name, launch in for_linux.packages().items())]

    @staticmethod
    def for_windows():
        """The user's programs for Windows, and what runs them, in the form that apps of the catalog have."""
        if not support.ready():
            return []

        def one(key, name, summary, icon, about="", usable=True):
            return {"usable": usable, "key": f"windows:{key}", "name": name, "summary": summary, "about": about, "icon": icon, "launch": "", "kind": "desktop-application",
                    "categories": "", "shots": "", "offers": [{"source": "windows", "ref": key, "maker": "", "license": "", "free": None, "verified": None,
                                                              "homepage": "", "version": ""}]}
        return [*(one(app.key, app.name, "A program for Windows" if app.known.get("programs") or app.known.get("alone") else "Its installer added no program",
                      str(app.icon(app.first)) if app.icon(app.first).exists() else "", usable=bool(app.known.get("programs") or app.known.get("alone")))
                 for app in for_windows.apps()),
                one("support", "Windows support", "Runs programs for Windows", WINDOWS_ICON, "Removing it also removes your programs for Windows with their settings. "
                    "Your folder “Windows” stays.")]

    def has(self, offers):
        """The offer that is installed, if any."""
        return next((o for o in offers if (o["source"], o["ref"]) in self.installed), None)

    def chosen(self, item):
        return (next((o for o in item.offers if o["source"] == self.source.get(item.key)), None) or self.has(item.offers)
                or catalog.best(item.offers, item.app["categories"]))

    def items(self, apps):
        """Get apps ready to be shown."""
        found = []
        for a in apps:
            offers = a["offers"] if "offers" in a.keys() else [dict(o) for o in self.catalog.offers(a["key"])] if "id" in a.keys() else [
                {"source": "debian", "ref": a["name"], "maker": "", "license": "", "free": 1, "verified": None, "homepage": "", "version": ""}]
            if not offers:
                continue  # the list was fetched again meanwhile, and doesn't have it any more
            own = next((o for o in self.picks["own"] if a["key"] in (o["key"], *o["apps"]) and ("valcon", o["key"]) in self.installed), None)
            if own and not self.has(offers):  # Valcon's own way brings the right driver along
                offers = [{"source": "valcon", "ref": own["key"], "maker": "", "license": "", "free": None, "verified": None, "homepage": "", "version": "",
                           "here": own.get("here"), "origin": own["origin"] if a["key"] in own["apps"] else "A part of Valcon."}]
            item = Item(a, offers, self.icon(a), self.picks["names"].get(a["key"], ""), self.picks["words"].get(a["key"], ""))
            item.tag = "Windows" if offers and offers[0]["source"] == "windows" else "File" if offers and offers[0]["source"] in ("file", "package") else self.picks["tags"].get(a["key"], item.tag)
            item.rating = self.ratings.get(a["key"])
            item.verified = bool(self.chosen(item)["verified"])
            found.append(item)
        return found

    def icon(self, app):
        path = app["icon"] or app["key"]
        if path not in self.icons:
            pixmap = QPixmap(path) if path.startswith("/") and os.path.exists(path) else \
                QIcon.fromTheme(path).pixmap(128, 128) if app["icon"] and not path.startswith("/") else QPixmap()
            if pixmap.isNull():
                name = "utilities-terminal" if app["kind"] == "package" else app["name"].lower()
                if app["kind"] == "package" and QIcon.hasThemeIcon(f"valcon-tool-{app['name']}"):
                    name = f"valcon-tool-{app['name']}"     # a security tool: Debian has no icon for it, Valcon's theme does
                pixmap = QIcon.fromTheme(name, QIcon.fromTheme("application-x-executable")).pixmap(128, 128)
            self.icons[path] = pixmap
        return self.icons[path]

    # Places. Each is a page; the ones that the user came from wait behind it.

    def place(self):
        page = self.stack.currentWidget()
        return page.tab if page else ""

    def show_page(self, page, keep=False):
        """Show a page. keep: the page before it is where "Back" leads."""
        def change():
            old = self.stack.currentWidget()
            self.stack.addWidget(page)
            self.stack.setCurrentWidget(page)
            if keep and old:
                self.behind.append(old)
                if len(self.behind) > 12:
                    self.drop(self.behind.pop(1))
            else:
                for p in ([old] if old else []) + (self.behind if not keep else []):
                    self.drop(p)
                if not keep:
                    self.behind = []
        self.fade.over(self.stack, change)
        self.arrived()

    def drop(self, page):
        self.stack.removeWidget(page)
        page.deleteLater()

    def arrived(self):
        """Point everything at the page that is now in front."""
        page = self.stack.currentWidget()
        self.hero, self.head, self.shots, self.details, self.item = (getattr(page, n, None) for n in ("hero", "head", "shots", "details", "item"))
        if page.tab in TABS:
            self.tabs.go(page.tab)
        elif page.tab == "search":
            self.tabs.go("")
        self.sure = False
        wanted = self.shots and len(self.shots.full) < sum(x is not None for x in self.shots.sizes)
        self.loader.load([address for address, *_ in page.shown] if wanted else [])
        self.hub_watch()
        self.show_states()

    def back(self):
        if self.typing.isActive():
            self.typing.stop()
        if self.behind:
            def change():
                self.drop(self.stack.currentWidget())
                self.stack.setCurrentWidget(self.behind.pop())
            self.fade.over(self.stack, change)
            self.arrived()
            if self.place() != "search":
                self.find.clear()
        elif self.place() != "Discover":
            self.show_tab("Discover")
        self.stack.currentWidget().setFocus()

    def grid(self, page, apps, even=False, portion=PORTION):
        """Cards for these apps. If there are many, the rest is made while the user scrolls."""
        grid, rest = look.Grid(even), list(apps)

        def more():
            if rest:
                part = [self.card(i) for i in self.items(rest[:portion])]
                del rest[:portion]
                grid.add(part)
                self.show_states(part)
        more()
        page.near_end.connect(more)
        page.add(grid)
        return grid

    def card(self, item):
        return look.Card(item, self.open_app, self.act)

    @staticmethod
    def title(text, *beside, large=False):
        words = look.Line(text)
        words.setFont(look.type_(27 if large else 18, look.Weight.Bold if large else look.Weight.DemiBold))
        row = QHBoxLayout()
        row.addWidget(words)
        row.addStretch(1)
        for b in beside:
            row.addWidget(b)
        return row

    @staticmethod
    def note(text):
        words = ui.label(text)
        words.setFont(look.type_(15))
        words.setForegroundRole(look.Role.PlaceholderText)
        return words

    def discover_keys(self):
        keys = [k for s in self.picks["discover"] for k in s["keys"]] + [f["key"] for f in self.picks["featured"]]
        return [a["key"] for a in self.catalog.by_keys(keys)]

    def show_tab(self, name):
        self.typing.stop()
        self.find.clear()
        page = look.Page(name)
        if name == "Discover":
            self.fill_discover(page)
        elif name == "Updates":
            self.fill_updates(page)
        elif name == "Hub":
            self.fill_hub(page)
        else:
            about = self.picks[name]
            page.add(8, self.title(name, large=True), 4, self.note(about["words"]), 14)
            first = self.catalog.by_keys(about["keys"])
            self.grid(page, first, even=True)
            seen, rest = {a["key"] for a in first}, {}
            for g in about["groups"]:
                rest.update((a["key"], a) for a in self.catalog.group(g) if a["key"] not in seen)
            page.add(26, self.title(f"{len(rest):,} more"), 6)
            self.grid(page, sorted(rest.values(), key=lambda a: a["name"].lower()))
        page.column.addStretch(1)
        self.show_page(page)
        if name == "Discover" and self.hero:
            self.feature(self.turn)
        if name == "Updates":
            if not self.looking:
                self.looked = self.looked and self.updates is not None and not self.unknown
            self.look_for_updates()

    def fill_discover(self, page):
        page.hero = None
        if self.featured:
            page.hero = look.Hero(len(self.featured), lambda: self.act(self.hero.item), lambda: self.open_app(self.hero.item))
            page.hero.turned.connect(self.feature)
            page.add(4, page.hero)
        for s in self.picks["discover"]:
            apps = self.catalog.by_keys(s["keys"])
            if apps:
                page.add(28, self.title(s["title"], look.Pill(f"{s['more']} →", lambda s=s: self.show_group(s["group"]), plain=True)), 4)
                self.grid(page, apps, even=True)

    def feature(self, number):
        """Show one of the featured apps in the large card."""
        self.turn, f = number, self.featured[number]
        item = self.items(self.catalog.by_keys([f["key"]]))[0]
        self.hero.show_(number, f, item)
        self.learn(item)
        self.show_states()

    def show_group(self, name):
        page, apps = look.Page("group"), self.catalog.group(name)
        page.add(self.way_back(), 6, self.title(name, large=True), 4, self.note(f"{len(apps):,} apps"), 12)
        self.grid(page, apps)
        page.column.addStretch(1)
        self.show_page(page, keep=True)

    def way_back(self):
        row = QHBoxLayout()
        row.addWidget(look.Pill("←  Back", self.back, plain=True))
        row.addStretch(1)
        return row

    def search(self):
        self.typing.stop()
        text = self.find.text().strip()
        if not text:
            if self.place() == "search":
                self.back()
            return
        if not self.finder or self.finder.catalog is not self.catalog:
            self.finder = finding.Finder(self.catalog, self.picks, self.ratings, self.has_flathub())
        if self.later.isActive() and self.later.interval() - self.later.remainingTime() > 5000 and not self.has_flathub():
            self.fetch()  # someone needs the list now
        found = self.finder.find(text, self.own())
        note = " ".join(filter(None, (found.note, self.lacking(found))))

        def ways():
            if found.site:
                yield look.Pill(f"Open {found.site}", lambda: QDesktopServices.openUrl(QUrl(f"https://{found.site}")))
            yield look.Pill("Search every Debian package", self.search_debian)
        self.show_found(found.apps, note, *ways())
        self.add_package(text, found, note, ways)

    def has_flathub(self):
        return bool(self.catalog.rows("SELECT 1 FROM offer WHERE source = 'flathub' LIMIT 1"))

    def lacking(self, found):
        """Why a search found nothing or little: the image has only Debian's list, and Flathub's comes over the internet."""
        if self.has_flathub():
            return "" if found.apps or found.note else "Nothing has this name."
        return FETCHING if self.fetching else "Most apps need the internet to show up." if found.apps else "Nothing here has this name. Most apps need the internet to show up."

    def add_package(self, text, found, note, ways):
        """Many tools for the terminal are in no list of apps, but Debian has a package with their name. Show that too."""
        if not found.package:
            return
        page = self.stack.currentWidget()

        def named(rows):
            self.packages = set(rows)
            look_for()

        def look_for():
            has = [o["ref"] for a in found.apps if "id" in a.keys() for o in self.catalog.offers(a["key"])]
            if found.package in self.packages and found.package not in has and not any(a["key"] == f"valcon-{found.package}" for a in found.apps):
                self.ask(["/usr/bin/apt-cache", "search", "--names-only", "--", f"^{re.escape(found.package)}$"], add)

        def add(rows):
            row = next((r.partition(" - ") for r in rows if r.startswith(f"{found.package} - ")), None)
            if row and page is self.stack.currentWidget() and self.find.text().strip() == text:
                found.apps.insert(found.sure, self.package(row[0], row[2]))
                if found.guessed:  # nothing was misspelled
                    found.apps, found.site = found.apps[:1], ""
                self.show_found(found.apps, "" if found.guessed else " ".join(filter(None, (found.note, self.lacking(found)))), *ways())
        if self.packages is None:
            self.ask(["/usr/bin/apt-cache", "pkgnames"], named)
        else:
            look_for()

    @staticmethod
    def package(name, summary):
        """A Debian package that no list of apps has, in the form that apps of the catalog have."""
        return {"key": f"package:{name}", "name": name, "summary": summary, "about": "", "icon": "", "launch": "", "kind": "package", "categories": "", "shots": ""}

    def openers(self, path):
        """The apps for a kind of file or link that nothing in Valcon opens."""
        kind = QMimeDatabase().mimeTypeForFile(path)
        link = "" if path.startswith("/") else "x-scheme-handler/" + path.partition(":")[0]
        return next((e["use"] for e in self.picks["opens"] if (link in e["types"] if link else any(kind.inherits(t) for t in e["types"]))), [])

    def open_installer(self, path):
        """Someone opened an installer for Windows, or a file or link that needs another app: offer it. The file is only read."""
        if facts := linux_file.look(path):
            self.open_linux(path, facts)
            return
        needs, thing = self.openers(path), "file" if path.startswith("/") else "link"
        kind, name, found = ("opens", "", needs) if needs else windows.match(path, self.catalog.rows("SELECT key, name FROM app"), self.picks)
        entry = found if kind == "known" else {}
        apps = [o for o in self.own() if o["key"] == entry.get("own")]
        apps += self.catalog.by_keys(entry.get("use", []) if entry else found)
        if entry:
            note = finding.instead(entry, apps)
        elif needs:
            note = f"{thing.capitalize()}s like this need {'one of these apps. Install one' if len(apps) > 1 else 'this app. Install it'}, then open the {thing} again." if apps else \
                FETCHING if self.fetching else "This needs an app that isn't in the list yet. Connect to the internet and open it again."
            if path.startswith("mailto:"):
                note += " Do you read your mail on a website? Choose Gmail or Outlook in Settings, under Apps."
        elif path.lower().endswith((".deb", ".appimage", ".flatpakref")) or self.hollow(path):  # but nothing in it looks like that
            note = f"This file is damaged. Download it again{', or get the app here' if kind == 'same' else ''}."
        elif not apps:
            note = "This program is for Windows, and the store knows no app that fits. Try its name in the search above."
        elif kind == "same":
            note = "This file is for Windows. Here is the app for Valcon."
        else:
            note = f"This program is for Windows. {'This app has' if len(apps) == 1 else 'These apps have'} a similar name."
        self.typing.stop()
        self.find.clear()
        inspect = [look.Pill("Inspect this file", lambda: QProcess.startDetached("/usr/bin/valcon-inspector", [path]))] if thing == "file" else []
        # "why" says that the Windows version is of no use here, such as a driver.
        facts = windows_file.look(path) if thing == "file" and not needs and not entry.get("why") else {}
        if facts:
            more, ways = self.run_here(path, facts, bool(apps) and kind != "like")
            note, inspect = f"{note.removesuffix(' Try its name in the search above.')} {more}", [*ways, *inspect]
        self.show_found(apps, note, *inspect, title=os.path.basename(path) if inspect else path.removeprefix("mailto:").partition("?")[0], installer=path)

    @staticmethod
    def hollow(path):
        """True if a file is named like a program for Windows, can be read, and holds none: a download that came to nothing, mostly."""
        return path.lower().endswith((".exe", ".msi")) and os.path.isfile(path) and os.access(path, os.R_OK) and not windows_file.look(path)

    def run_here(self, path, facts, better):
        """What to say about running this program itself, and the buttons for it. better: there is an app that was made for Linux."""
        if "stop" in facts:
            return facts["stop"], []
        if guard := self.guarded(path):
            return guard, [look.Pill("See how to play it", lambda: self.play(path))]
        try:
            key = windows_file.key(path)   # before it is read, so that a file that is exchanged later is refused
            app, old = for_windows.of_file(path), for_windows.older(path)
        except (OSError, ValueError):
            return "", []
        ways, says, only, folder = [], [], "itself and your folder “Windows”", None

        def way(words, what, *order, main=False, of=app):
            """A button that starts it. The hub comes to the front and says what happens then, as it does for what is picked there. of: the app that runs."""
            order = (what, *(("--key", key) if what == "open" and "--key" not in order else ()), *order)
            ways.append(look.Pill(words, lambda: self.hub_run("windows", of.key, self.called(of, path), order), main=main))
        if app.known.get("programs"):
            way(f"Open {app.name}", "start", app.key, str(app.first), main=True)
            way("Install it again", "open", path)
            says.append("You have the Windows version already.")
        else:
            part = windows_file.beside(path)
            sees = self.sees(path, part)
            if sees:
                folder = sees[1] if "--from" in sees else os.path.dirname(os.path.realpath(path))
                only = f"your folders “{ui.plain(os.path.basename(folder), 40)}”, where it can't change anything, and “Windows”"
            needs = f" It {'needs' if sees else 'seems to need'} “{ui.plain(part, 40)}” beside it.{'' if sees else ' Move both into a folder of their own first.'}" if part else ""
            if old:
                way(f"Update {old.name}", "open", "--update", old.key, *sees, path, main=not better, of=old)
                way("Install it separately", "open", *sees, path)
                says.append(f"It calls itself a version of {old.name}, which you have. An update keeps its settings, and can see all that {old.name} keeps, "
                            f"such as your sign-in. So only update with a file from its makers.{needs}")
            else:
                words, here = ("Run the Windows version", "The Windows version may run here too.") if better else ("Run it", "The program itself may run here.")
                way(words, "open", *sees, path, main=not better)
                if facts.get("run") == "msi" and not sees and not part and not app.known.get("worked"):
                    way("Install quietly", "open", "--quiet-msi", path)
                    says.append("Quiet installation uses the package defaults without setup questions. Only use it for a trusted MSI.")
                if not sees and for_windows.may_show_folder(path):
                    way("Run it with its folder", "open", "--with-folder", path)
                says.append(here + needs)
                if app.known.get("proton"):   # it did not run in Wine
                    way("Run it with Proton", "open", "--with", "proton", "--key", key, *sees, path, main=not better)
                    says.append("It did not run the usual way. Proton is another way to run it, and may help.")
                if missing := app.known.get("missing"):
                    says.append(f"Last time it did not start: it needs {ui.plain(missing, 40)}. Put that file beside it, both in a folder of their own.")
        says.append(f"It is kept apart from your files: it sees only {only}.")
        if not support.ready():
            says.append(f"The first time, {support.DOWNLOAD_MB} MB are downloaded for it.")
        if not support.ready(proton=True):
            game = 0 if windows_file.installs(path) else windows_file.game(path, [folder] if folder else ())
            if app.known.get("proton") or app.proton_next(windows_file.product(path), game):
                says.append(f"Proton is {support.PROTON_MB} MB, and is downloaded once.")
        return " ".join(says), ways

    @staticmethod
    def guarded(path):
        """What Gaming says about the protection against cheating in this game, if it has one. Such a game needs more than this layer."""
        return ways_to_run.guarded(path, GAMING)

    def play(self, path):
        """Let Gaming show the ways to play a protected game. Its code 10 means that the user wants to try it here anyway."""
        try:
            key, app = windows_file.key(path), for_windows.of_file(path)
        except (OSError, ValueError):
            return
        job, order = QProcess(self), ["open", "--key", key, *self.sees(path, True), path]
        job.finished.connect(lambda code, _how: (job.deleteLater(), code == 10 and self.hub_run("windows", app.key, self.called(app, path), order)))
        job.start(GAMING[0], [*GAMING[1:], path])

    @staticmethod
    def apart(*words):
        """A program gets a unit of its own, so that it doesn't end with the store. A client's workspace has no systemd, and ends its programs itself."""
        if "VALCON_CLIENT" in os.environ:
            return words[0], list(words[1:])
        return "/usr/bin/systemd-run", ["--user", "--quiet", "--collect", "--expand-environment=no", "--slice=app.slice", *words]

    def open_linux(self, path, facts):
        """Someone opened a program that was downloaded for Linux, or one for a system that Valcon can't stand in for."""
        name, run, ways, says = os.path.basename(path), facts.get("run") if "stop" not in facts else "", [], []
        try:   # before it is read, so that a file that is exchanged later is refused
            key = for_linux.key_of(path) if run in ("appimage", "deb") else ""
        except OSError:
            return
        package = linux_file.package(path) if run == "deb" else {}
        if run == "flatpak":
            kind, _name, found = "same", "", [a["key"]] if (a := self.catalog.by_ref("flathub", f"app/{facts['app']}/x86_64/stable")) else []
            if facts["host"] != "flathub.org" and not facts["host"].endswith(".flathub.org"):
                kind, found = "", []
                says.append(f"This app comes from {ui.plain(facts['host'], 60) or 'an unknown place'}. Matjon can only get apps from Flathub and Debian.")
        else:
            kind, _name, found = windows.match(f"/{package['package']}.deb" if package else path, self.catalog.rows("SELECT key, name FROM app"), self.picks)
        entry = found if kind == "known" else {}
        apps = self.catalog.by_keys(entry.get("use", []) if entry else found)
        better = bool(apps) and kind != "like"
        if "stop" in facts:
            says.append(facts["stop"])
        if better:
            says.append("Here is the app for Valcon." if "stop" in facts else "Here is the app from the store, which keeps it up to date.")
        elif apps:
            says.append("This app has a similar name." if len(apps) == 1 else "These apps have similar names.")
        elif "stop" in facts:
            says.append("The store knows no app that fits.")
        elif run == "flatpak" and not says:
            says.append(FETCHING if self.fetching else "The store doesn't have this app in its list.")
        if run == "appimage":
            app = for_linux.App(key)
            says.append(f"The file itself can run here{' too' if better else ''}. It is kept apart: it sees only itself and your folder “Apps”. "
                        "With your files, it can do everything that you can.")
            if missing := app.known.get("missing"):
                says.append(f"Last time it did not start: it needs {ui.plain(missing, 40)}, which is not here.")
            start = lambda how: self.hub_run("linux", app.key, app.known.get("name") or for_linux.name_of(path), ["open", "--key", app.key, how, path])
            ways += [look.Pill("Run it", lambda: start("--apart"), main=not better), look.Pill("Run it with your files", lambda: start("--with-my-files"))]
        elif run == "deb":
            if package:
                title = f"{ui.plain(package['package'], 60)} {ui.plain(package.get('version', ''), 30)}"
                says.append(f"The file installs {title}. A package can change everything on this computer, so only install it if you trust where it is from.")
                if launch := for_linux.packages().get(package["package"]):
                    better = True
                    ways.append(look.Pill("Open it", lambda: self.open_package(launch), main=True))
                ways.append(look.Pill("Install this file", lambda: self.install_package(path, package["package"], key), main=not better))
            else:
                says.append("This package is damaged. Download it again.")
        self.typing.stop()
        self.find.clear()
        ways.append(look.Pill("Inspect this file", lambda: QProcess.startDetached("/usr/bin/valcon-inspector", [path])))
        self.show_found(apps, " ".join(says), *ways, title=name, installer=path)

    def run_linux(self, name, *words):
        QProcess.startDetached(*self.apart(*LINUX, *words))
        self.notice.say(f"Opening {ui.plain(name, 40)}", "The first time takes a little longer." if words[0] == "open" else "")

    def existing_copy(self, source, ref, labels, keys=()):
        """Find an installed edition. The catalog also knows aliases and translated names."""
        self.read_installed()

        def other(kind, value):
            # Local .deb and Debian are the same package manager. An upgrade
            # of an installed package must not be mistaken for a second copy.
            return not (kind == source and value == ref or kind in ("package", "debian") and source in ("package", "debian") and value == ref)

        for app in self.windows:
            offer = app["offers"][0]
            kind, value = offer["source"], offer["ref"]
            if kind == "windows" and (value == "support" or not app.get("usable", True)):
                continue
            if other(kind, value) and identity.matches(labels, keys, app["name"], app["key"]):
                return app, offer
        for key, title, kind, value in self.catalog.rows("SELECT key, name, source, ref FROM app JOIN offer ON app.id = offer.app WHERE kind = 'desktop-application'"):
            if (kind, value) not in self.installed or not other(kind, value):
                continue
            if identity.matches(labels, keys, title, key):
                app = self.catalog.by_ref(kind, value)
                offer = next(dict(o) for o in self.catalog.offers(app["key"]) if (o["source"], o["ref"]) == (kind, value))
                return app, offer
        return None

    def check_copy(self, source, ref, labels, keys=(), review=None):
        for job in (self.job, *self.queue):
            if not job or job.kind not in ("install", "package"):
                continue
            title = job.item.name if job.item else getattr(job, "package_name", "")
            if identity.matches(labels, keys, title, job.item.key if job.item else ""):
                self.notice.say(f"{ui.plain(title, 60)} is already being installed", "Wait for setup to finish.")
                return True
        match = self.existing_copy(source, ref, labels, keys)
        if not match:
            # Do not treat the very same launcher as a competitor, including
            # the recheck after a Windows runtime download. Check both sides
            # and all file-open forms, not just the simple Windows setup form.
            for (side, key), start in self.picked.items():
                if side not in ("windows", "linux") or (side, source) in (("windows", "windows"), ("linux", "file")):
                    continue
                candidate = start.get("candidate") or (start.get("setup") or [""])[-1]
                if not candidate:
                    continue
                if not (identity.matches(labels, (), identity.installer(candidate), "") or identity.matches(labels, (), start.get("name", ""), "")):
                    continue
                if start.get("waits") or time.monotonic() - start["when"] < hub.PATIENCE or any(
                        n["side"] == side and n["key"] == key for n in hub.progress.running()):
                    edition = "Windows" if side == "windows" else "Linux"
                    self.notice.say(f"A matching {edition} app is starting", "Check its progress in the Hub before installing another version.")
                    return True
            return False
        app, offer = match
        # Pin the installed source even when the user has selected another
        # source in About. Open and Remove must both refer to the same copy.
        item = self.items([dict(app, offers=[offer])])[0]
        item.review_after_removal = review
        edition = "Windows" if offer["source"] == "windows" else "Linux"
        note = f"A matching {edition} version is already here. Check the app in Manage before switching. Back up your settings before removal. " \
               "Removing an app can delete its data. Your downloaded file stays where it is."
        actions = [look.Pill("Manage", lambda: self.open_app(item))]
        if self.opens(item, offer):
            actions.insert(0, look.Pill("Open existing", lambda: self.launch(item, offer), main=True))
        self.show_found([], note, *actions, title=f"{item.name} is already installed")
        return True

    def file_copy(self, side, key, words):
        if not words or words[0] != "open" or "--update" in words:
            return False
        path = words[-1]
        kind, apps = self.native(path)
        labels = {identity.installer(path)}
        if side == "windows":
            labels.add(identity.installer(windows.product(path)))
        return self.check_copy("windows" if side == "windows" else "file", key, labels,
                               {a["key"] for a in apps} if kind == "same" else (), lambda: self.open_installer(path))

    def install_package(self, path, name, key):
        if any(j and j.kind == "package" for j in (self.job, *self.queue)):
            return
        native = self.catalog.by_ref("debian", name)
        if self.check_copy("package", name, {identity.name(name), identity.name(native["name"]) if native else ""}, {native["key"]} if native else (), lambda: self.open_installer(path)):
            return
        name = ui.plain(name, 40)

        def done(job):
            if job.answer.get("done"):
                for_linux.remember(job.answer["package"])
                self.read_installed()
                launch = for_linux.packages().get(job.answer["package"])
                self.notice.say(f"{name} is ready until you shut down" if LIVE.exists() else f"{name} is ready", "", "Open" if launch else "",
                                launch and self.again(lambda: self.open_package(launch)))
                if self.place() == "search" and self.stack.currentWidget().installer == path:   # now it offers to open the app
                    self.open_installer(path)
            elif job.answer.get("error"):
                self.notice.say(f"{name} couldn't be installed", trouble.words(job.answer), "" if job.answer.get("final") else "Try again",
                                self.again(lambda: self.install_package(path, name, key)), stay=True)
            else:
                self.notice.leave()
        job = Job([*PACKAGE, path, key], "package", then=done)
        job.package_name = name
        self.start(job)
        self.notice.say(f"Installing {name}", "It asks for your password.", stay=True)

    @staticmethod
    def open_package(launch):
        QProcess.startDetached("/usr/bin/kstart", ["--application", launch.stem])

    @staticmethod
    def plain_word(key):
        """"Files. " before what Darjon does, so that its made-up name says what it is."""
        word = ui.names.ALL.get(key.removeprefix("valcon-"), {}).get("word")
        return f"{word}. " if word else ""

    def own(self):
        """Valcon's own programs and the tools that it brings, in the form that apps of the catalog have."""
        special = {o["key"]: o for o in self.picks["own"]}
        known = {o["key"]: o for o in self.menu} | {k: {"key": k, "words": "", "kind_of": "", "icon": k, "launch": f"{k}.desktop"} for k in special if k not in {
            o["key"] for o in self.menu}}
        icons = "/usr/share/icons/hicolor/scalable/apps"
        return [{**o, "name": s.get("name") or o["name"], "summary": self.plain_word(k) + (s.get("summary") or o["summary"]), "icon": f"{icons}/{k}.svg" if s else o["icon"], "about": "",
                 "kind": "desktop-application", "categories": s.get("categories", "Security" if o["icon"].startswith("valcon-tool-") else "System"), "shots": "",
                 "offers": [{"source": "valcon", "ref": k, "maker": "", "license": "", "free": None, "verified": None, "homepage": "", "version": "",
                             "origin": "A part of Valcon."}]}
                for k, o in known.items() if ("valcon", k) in self.installed and not ((s := special.get(k, {})).get("here") and self.catalog.by_keys(s["apps"]))]

    def show_found(self, apps, note, *below, title="", installer=""):
        page = look.Page("search")
        page.words, page.installer, page.asked = note, installer, "" if installer else self.find.text().strip()
        page.add(8, self.title(f"“{ui.plain(title or self.find.text().strip(), 60)}”", large=True), 4)
        if note:
            page.add(self.note(note))
        page.add(12)
        page.grid = self.grid(page, apps)
        row = QHBoxLayout()
        row.setSpacing(look.px(9))
        for b in below:
            row.addWidget(b)
        row.addStretch(1)
        page.add(18, row)
        page.column.addStretch(1)
        if self.place() == "search":  # another letter: this list takes the place of the last one
            old = self.stack.currentWidget()
            self.stack.addWidget(page)
            self.stack.setCurrentWidget(page)
            self.drop(old)
            self.arrived()
        else:
            self.show_page(page, keep=True)

    def search_debian(self):
        """Look through all of Debian's packages, which also has tools for the terminal."""
        text = self.find.text().strip()

        def done(rows):
            if self.find.text().strip() == text and self.place() == "search":
                found = [l.split(" - ", 1) for l in rows if " - " in l]
                word = text.lower()
                found.sort(key=lambda l: (l[0] != word, not l[0].startswith(word), word not in l[0], l[0]))
                apps = [self.package(name, summary) for name, summary in found[:300]]
                self.show_found(apps, "Many of these are tools for the terminal." if apps else "Debian has nothing about this.")
        self.ask(["/usr/bin/apt-cache", "search", "--", *(re.escape(w) for w in text.split())], done)

    def first_result(self):
        page = self.stack.currentWidget()
        if self.typing.isActive() or page.tab != "search" or page.asked != self.find.text().strip():
            self.search()
            page = self.stack.currentWidget()
        if page.tab == "search" and page.grid.cards:
            self.open_app(page.grid.cards[0].item)

    # Updates, and the user's own apps.

    def show_mine(self):
        self.show_tab("Updates")
        page = self.stack.currentWidget()
        QTimer.singleShot(0, lambda: page is self.stack.currentWidget() and page.verticalScrollBar().setValue(page.mine.geometry().top() - look.px(60)))

    def fill_updates(self, page):
        self.read_installed()   # a program from a file starts apart from the store, which doesn't hear that it is here now
        ready = [r for r in self.updates or () if r.startswith("app/")]
        page.all = look.Pill("Update all", self.update_all, main=True)
        if not self.updates:
            page.all.hide()
        page.add(8, self.title("Updates", page.all, large=True), 4)
        busy = self.job and self.job.kind == "update" and not self.job.item
        page.words = ("Updating your apps." if busy else self.unknown if self.unknown and not self.updates else
                      "Looking for updates." if self.updates is None else "None of your apps gets its updates here." if not any(s == "flathub" for s, _ in self.installed) else "Everything is up to date." if not self.updates else
                      f"{len(ready)} {'apps have' if len(ready) > 1 else 'app has'} a new version." if ready else "Parts that your apps share have a new version.")
        page.add(self.note(page.words), 10)
        apps = {a["key"]: a for r in ready if (a := self.catalog.by_ref("flathub", r))}
        if apps:
            self.grid(page, apps.values())
        mine = {a["key"]: a for s, r in self.installed if s not in ("windows", "file", "package") and (a := self.catalog.by_ref(s, r))}
        # What the user added comes before what the image brought along.
        added = {a["key"] for s, r in self.installed if s == "flathub" and (a := self.catalog.by_ref(s, r))} | {a["key"] for a in self.windows}
        mine |= {a["key"]: a for a in self.windows}
        page.add(26, self.title("My apps"), 2, self.note("Debian's apps and the system have their updates in Settings, under Updates." if mine else "Apps that you install are found here."), 8)
        page.mine = self.grid(page, sorted((a for a in mine.values() if a["key"] not in apps), key=lambda a: (a["key"] not in added, a["name"].lower())))

    def redraw_updates(self):
        """Build the page again where it stands."""
        old = self.stack.currentWidget()
        if old and old.tab == "Updates":
            at = old.verticalScrollBar().value()
            page = look.Page("Updates")
            self.fill_updates(page)
            page.column.addStretch(1)
            self.stack.addWidget(page)
            self.stack.setCurrentWidget(page)
            self.drop(old)
            self.arrived()
            QTimer.singleShot(0, lambda: page is self.stack.currentWidget() and page.verticalScrollBar().setValue(at))

    # One app.

    def open_app(self, item):
        self.typing.stop()
        page = look.Page("app")
        page.item, page.head, page.details = item, look.Head(item), None
        page.shown = json.loads(item.app["shots"] or "[]")
        page.shots = look.Shots([s[1:] for s in page.shown])
        page.go, page.gone, page.more = look.Pill("Get", lambda: self.act(item), main=True, large=True), look.Pill("Remove", self.remove, large=True), \
            look.Pill("About this app", self.toggle_about, large=True)
        row = QHBoxLayout()
        row.setSpacing(look.px(12))
        for b in (page.go, page.more, page.gone):
            row.addWidget(b)
        row.addStretch(1)
        page.add(self.way_back(), 10, page.head, 14, row, 16)
        page.add(page.shots, 20)
        page.panel = QVBoxLayout()
        page.add(page.panel)
        if item.app["about"]:
            page.add(look.Words(item.app["about"][:6000]))
        page.column.addStretch(1)
        self.show_page(page, keep=True)
        self.learn(item)
        page.go.setFocus(Qt.FocusReason.OtherFocusReason)

    def opens(self, item, o):
        return o["ref"] != "support" if o["source"] == "windows" else o["source"] not in ("debian", "package") or bool(item.app["launch"]) and item.app["kind"] != "console-application"

    def job_of(self, item):
        return next((j for j in [self.job, *self.queue] if j and j.item and j.item.key == item.key), None)

    def state(self, item):
        """What an app's button says now: word, how far it is, whether a click stops it, whether it can be clicked."""
        job, o = self.job_of(item), self.chosen(item)
        if job and job is not self.job:
            return "Waiting", 0., True, True
        if job:
            words = "Stopping" if job.stopping else "No internet" if job.waiting else f"{job.percent} %" if job.percent else {"install": "Installing", "remove": "Removing", "update": "Updating"}[job.kind]
            return words, job.percent / 100, job.can_stop() and not job.stopping, job.can_stop() and not job.stopping
        if o["source"] == "valcon" and item.key != o["ref"] and not o.get("here"):
            return "Set up", None, False, True
        if self.has([o]):
            if o["ref"] in (self.updates or ()):
                return "Update", None, False, True
            return ("Open" if self.opens(item, o) else "Installed"), None, False, self.opens(item, o)
        return "Install", None, False, True

    def show_states(self, cards=None):
        """Bring every button on the page up to date."""
        page = self.stack.currentWidget()
        for c in cards if cards is not None else page.findChildren(look.Card):
            c.pill.say(*self.state(c.item), name=c.item.name)
            c.place()
        if cards is not None:
            return
        if self.job and self.job.kind == "windows" and not self.hub_tells():   # the hub says it in the line of the program that waits for it
            self.notice.say("Getting Windows support", f"{self.job.percent} %", stay=True)
        if self.hero and self.hero.item:
            word, *rest = self.state(self.hero.item)
            self.hero.get.say("Get" if word == "Install" else word, *rest, name=self.hero.item.name)
            self.hero.place()
        if self.head:
            word, *rest = self.state(self.item)
            page.go.say(word, *rest, name=self.item.name)
            o = self.chosen(self.item)
            here = o["source"] != "valcon" and self.has([o]) and not self.job_of(self.item)
            page.gone.setVisible(bool(here) and not self.needed(o))
            page.gone.say("Yes, remove it" if self.sure else "Remove", name=self.item.name)
        if page.tab == "Updates" and self.job and self.job.kind == "update" and not self.job.item:
            page.all.show()
            page.all.say("No internet" if self.job.waiting else f"{self.job.percent} %", self.job.percent / 100, enabled=False)

    def act(self, item):
        """The one button of an app: install, stop, update or open."""
        job, o = self.job_of(item), self.chosen(item)
        if job:
            self.stop(job)
        elif not self.has([o]):
            self.install(item, o)
        elif o["ref"] in (self.updates or ()):
            self.update_app(item, o)
        else:
            self.launch(item, o)

    def install(self, item, o):
        if item.app["kind"] == "desktop-application" and self.check_copy(
                o["source"], o["ref"], {identity.name(item.app["name"])}, {item.key}, lambda: self.open_app(item)):
            return
        argv = [*ROOT, "install", o["ref"]] if o["source"] == "debian" else [*WORKER, "install", o["ref"]]
        self.start(Job(argv, "install", item, o, self.changed))

    def update_app(self, item, o):
        self.start(Job([*WORKER, "update", o["ref"]], "update", item, o, self.changed))

    def remove(self):
        if not self.sure:  # a second click, so that a slip doesn't remove anything
            self.sure = True
            self.unsure.start()
            self.show_states()
            return
        self.sure = False
        item, o = self.item, self.chosen(self.item)
        self.start_removing(item, o)

    def start_removing(self, item, o, *more):
        way = {"debian": ROOT, "package": ROOT, "windows": WINDOWS, "file": LINUX}.get(o["source"], WORKER)
        self.start(Job([*way, "remove", *more, "--all" if way is WINDOWS and o["ref"] == "support" else o["ref"]], "remove", item, o, self.changed))

    def doubt(self):
        if self.sure:
            self.sure = False
            self.show_states()

    def needed(self, o):
        """True for an app that came with Valcon and can't go alone. None as long as apt is thinking about it."""
        if o["source"] != "debian":
            return False
        if not self.stays:
            try:
                self.stays = dict.fromkeys(PART_OF_VALCON.read_text().split()) | dict.fromkeys(KEEP, True)
            except OSError:
                self.stays = {"": None}
        name = o["ref"]
        if name in self.stays and self.stays[name] is None:
            self.stays[name] = True

            def told(rows):
                gone = {r.split()[1].partition(":")[0] for r in rows if r.startswith(("Remv ", "Purg "))}
                self.stays[name] = not gone or bool((gone - {name}) & self.stays.keys())
                if self.head and self.chosen(self.item)["ref"] == name:
                    self.show_states()
            self.ask(["/usr/bin/apt-get", "--simulate", "remove", "--", name], told)
        return self.stays.get(name, False)

    def launch(self, item, o):
        if o["source"] == "flathub":
            self.run(Job([*WORKER, "launch", o["ref"]], then=lambda job: self.launched(job, item, o)))
        elif o["source"] == "windows":
            QProcess.startDetached(*self.apart(*WINDOWS, "start", o["ref"], str(for_windows.App(o["ref"]).first)))
        elif o["source"] == "file":
            self.run_linux(item.name, "start", o["ref"])
        else:
            program = o["ref"] if o["source"] == "valcon" else item.app["launch"].removesuffix(".desktop")
            QProcess.startDetached("/usr/bin/kstart", ["--application", program])
        self.notice.say(f"Opening {ui.plain(item.name, 40)}")

    def launched(self, job, item, o):
        if job.answer.get("error"):
            self.notice.say(f"{ui.plain(item.name, 40)} didn't start", trouble.words(job.answer), "Try again", self.again(lambda: self.launch(item, o)), stay=True)

    # What is known about an app.

    def learn(self, item):
        """Find an app's version and size, and show them once they are known."""
        o = self.chosen(item)
        if o["source"] not in ("valcon", "windows", "file", "package") and o["ref"] not in self.facts:
            self.facts[o["ref"]] = None
            if o["source"] == "flathub":
                self.run(Job([*WORKER, "about", o["ref"]], then=lambda j: self.got_facts(o["ref"], j.answer if j.answer.get("done") else {"error": True})))
            else:
                self.ask_apt(o["ref"])
        self.show_facts()

    def ask(self, argv, answer):
        """Run a short command that changes nothing, and hand its lines over."""
        p = QProcess(self)

        def done(*_):
            said = bytes(p.readAllStandardOutput()).decode(errors="replace").splitlines()
            p.deleteLater()
            answer(said)
        p.finished.connect(done)
        p.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and answer([]))
        p.start(argv[0], argv[1:])

    def ask_apt(self, package):
        """A Debian package's version, and the size of everything that would be downloaded for it."""
        facts = {}

        def shown(rows):
            said = dict(l.split(": ", 1) for l in rows if re.match(r"[A-Z][\w-]*: ", l))
            if not said:
                self.got_facts(package, {"error": True})
                return
            facts["version"] = re.sub(r"^\d+:|[+~](dfsg|ds|git|really|repack).*|-[^-]*$", "", said.get("Version", ""))
            self.ask(["/usr/bin/python3", "-I", str(HERE / "debian.py"), "wants", package], wanted)

        def wanted(rows):
            more = json.loads(rows[0])["wants"] if rows else []
            self.ask(["/usr/bin/apt-get", "install", "--print-uris", "-qq", "--", package, *more], listed)

        def listed(rows):
            sizes = [l.split()[2] for l in rows if l.startswith("'") and len(l.split()) > 2]
            self.got_facts(package, {**facts, "download": sum(int(n) for n in sizes if n.isdigit())})
        self.ask(["/usr/bin/apt-cache", "show", "--no-all-versions", "--", package], shown)

    def got_facts(self, ref, facts):
        self.facts[ref] = facts
        self.show_facts()
        if self.details and self.chosen(self.item)["ref"] == ref:
            self.show_about()
        if facts.get("error"):
            del self.facts[ref]  # try again the next time

    def show_facts(self):
        for place, item in ((self.hero, self.hero and self.hero.item), (self.head, self.item)):
            if place and item:
                o = self.chosen(item)
                facts = self.facts.get(o["ref"]) or {}
                version = facts.get("version") or o["version"]
                place.know([w for w in (ui.plain(version if not version[:1].isdigit() else f"v{version}", 24), size(facts["download"]) if facts.get("download") else "",
                                        "Open Source" if o["free"] else "") if w])

    @staticmethod
    def origin(o):
        if o["source"] == "valcon":
            return o["origin"]
        if o["source"] == "windows":
            return "Wine from winehq.org and Mono from its makers, both open source. Installed for you only." if o["ref"] == "support" else "From a file that you opened."
        if o["source"] == "file":
            return "From a file that you opened. It gets no updates by itself. Installed for you only."
        if o["source"] == "package":
            return "From a package file that you installed. It gets updates only if its maker has set that up."
        if o["source"] == "debian":
            return "Packaged by Debian and updated together with the system. Installing asks for your password."
        if o["verified"]:
            return "From the app's own maker, which Flathub has confirmed. Installed for you only."
        return "Packaged by the community on Flathub, which has not confirmed a link to the app's maker. Installed for you only."

    def toggle_about(self):
        page = self.stack.currentWidget()
        if self.details:
            page.details = self.details = self.close_about(page)
        else:
            self.learn(self.item)
            self.show_about()

    @staticmethod
    def close_about(page):
        while page.panel.count():
            part = page.panel.takeAt(0).widget()
            part.hide()
            part.deleteLater()

    def show_about(self):
        page, item, o = self.stack.currentWidget(), self.item, self.chosen(self.item)
        facts = self.facts.get(o["ref"])
        windows = for_windows.App(o["ref"]) if o["source"] == "windows" and o["ref"] != "support" else None
        reach, sizes = "" if o["source"] == "valcon" else "Everything that you can reach yourself, as all apps from Debian", ""
        if o["source"] == "windows":
            folder = windows.known.get("folder") if windows else ""
            reach = (f"What lies in {folder}, without changing it. " if folder else "") + REACH
        if o["source"] == "file":
            reach = "Everything that you can reach yourself" if for_linux.App(o["ref"]).known.get("everything") else REACH.replace("“Windows”", "“Apps”")
        if o["source"] == "flathub":
            reach = "Looking this up" if facts is None else "This could not be looked up. Is the internet connected?" if facts.get("error") else \
                "\n".join(words for _, words in facts["permissions"])
            if app_id(o["ref"]) in devices.APPS:
                reach += "\nThe lights and extra keys of your mice, keyboards and other gear. Installing it asks for your password for that."
        facts = facts or {}
        if facts.get("download"):
            sizes = f"{size(facts['download'])} to download, plus shared parts the first time. {size(facts['installed'])} on disk." if o["source"] == "flathub" else \
                f"{size(facts['download'])} to download, with everything that it needs."
        runs = f"{'Proton' if windows.proton_next() else 'Wine'}, {'your choice' if windows.known.get('choice') else 'chosen by Valcon'}" if windows else ""
        rows = [("Where from", self.origin(o)), ("Runs with", runs), ("Made by", o["maker"]), ("Can reach", reach), ("Size", sizes), ("Version", facts.get("version") or o["version"]),
                ("Licence", o["license"]), ("", "Not open source, so nobody outside its maker can check what it does." if o["free"] == 0 else ""),
                ("", "No longer maintained: " + facts["old"] if facts.get("old") else ""),
                ("App ID", app_id(o["ref"])) if o["source"] == "flathub" else ("Package", "" if o["source"] in ("valcon", "windows", "file") else o["ref"])]     # a part of Valcon has the id of its menu entry there, not a package
        parts = []
        for name, words in rows:
            if words:
                title = ui.label(name, muted=True, wrap=False)
                title.setFixedWidth(look.px(104))
                title.setAlignment(Qt.AlignmentFlag.AlignTop)
                line = ui.box(title, ui.label("\n".join(ui.plain(w, 400) for w in words.split("\n")), select=True), across=True, gap=12)
                line.setStretch(1, 1)
                parts.append(line)
        links = [look.Pill(f"Open it with {says} from now on", lambda word=word: self.choose_layer(windows.key, word))
                 for word, says in (windows.offers() if windows else {}).items()]
        if not self.has(item.offers) and not self.job_of(item):
            for other in item.offers:
                if other is not o:
                    links.append(look.Pill("Use Debian's version" if other["source"] == "debian" else "Use Flathub's version", lambda other=other: self.choose(other)))
        if o["source"] == "flathub" and self.has([o]):
            links.append(look.Pill("Change what it can reach", lambda: QProcess.startDetached("/usr/bin/valcon-settings", ["permissions"])))
        if QUrl(o["homepage"]).scheme() in ("http", "https"):
            links.append(look.Pill("Open its website", lambda: QDesktopServices.openUrl(QUrl(o["homepage"]))))
            links[-1].setToolTip(o["homepage"])
        if links:
            parts.append(ui.box(*links, 1, across=True))
        self.close_about(page)
        page.details = self.details = look.Panel()
        self.details.setLayout(ui.box(*parts, margins=look.px(20), gap=look.px(11)))
        page.panel.addWidget(self.details)
        gap = QWidget()
        gap.setFixedHeight(look.px(20))
        page.panel.addWidget(gap)

    def choose_layer(self, key, word):
        """What runs a program for Windows from now on. A right-click in the Start menu offers it too."""
        try:
            for_windows.choose(key, word)
        except (for_windows.Problem, OSError) as error:
            self.notice.say("This can't be changed now", ui.plain(str(error), 220))
        else:
            if word == "proton" and not support.ready(proton=True):
                self.notice.say("Proton is downloaded when you open it", f"{support.PROTON_MB} MB, only once.")
            QTimer.singleShot(0, self.show_about)   # not while the button that called this is still in use

    def choose(self, offer):
        def change():
            self.source[self.item.key] = offer["source"]
            self.item.verified = bool(offer["verified"])
            self.learn(self.item)
            self.show_about()
            self.show_states()
            self.head.update()
        QTimer.singleShot(0, change)  # not while the button that called this is still in use

    # Jobs.

    def update_all(self):
        self.start(Job([*WORKER, "update"], "update", then=self.updated))
        self.redraw_updates()

    def updated(self, job):
        self.updates, self.looked = None if job.answer.get("done") else self.updates, False
        self.look_for_updates()
        self.redraw_updates()
        if job.answer.get("done"):
            self.notice.say("Everything is up to date")
        elif job.answer.get("error"):
            self.notice.say("The update didn't work", trouble.words(job.answer), "Try again", self.again(self.update_all), stay=True)

    def again(self, action):
        def go():
            self.notice.leave()
            action()
        return go

    def changed(self, job):
        """An install, an update or a removal is over, one way or the other."""
        self.read_installed()
        self.updates, self.looked = None if job.kind == "update" and job.answer.get("done") else self.updates, False
        self.look_for_updates()
        name, answer = ui.plain(job.item.name, 40), job.answer
        if answer.get("done"):
            if job.kind != "update" and job.offer["source"] == "flathub" and app_id(job.offer["ref"]) in devices.APPS:
                self.devices("forbid" if job.kind == "remove" else "allow", job.item, job.offer)
                return
            if job.kind == "remove":
                if review := getattr(job.item, "review_after_removal", None):
                    if self.place() == "app" and self.item is job.item:
                        self.show_tab("Hub")
                    self.notice.say(f"{name} is removed", "Review the replacement before installing it.", "Review", self.again(review), stay=True)
                else:
                    if job.offer["source"] in ("windows", "file", "package") and self.place() == "app" and self.item.key == job.item.key:
                        self.back()   # only its file can bring it back
                    self.notice.say(f"{name} is removed")
            else:
                opens = self.opens(job.item, job.offer)
                self.notice.say(f"{name} is up to date" if job.kind == "update" else f"{name} is ready until you shut down" if LIVE.exists() else f"{name} is ready",
                                "It works in the terminal." if job.item.app["kind"] == "package" and job.kind == "install" else "",
                                "Open" if opens else "", self.again(lambda: self.launch(job.item, job.offer)))
        elif answer.get("open"):
            self.notice.say(f"{name} is still open", "What you haven't saved in it is lost when it is closed.", "Remove it anyway",
                            self.again(lambda: self.start_removing(job.item, job.offer, "--close")), stay=True)
        elif answer.get("error"):
            again = {"install": lambda: self.install(job.item, job.offer), "remove": lambda: self.start_removing(job.item, job.offer),
                     "update": lambda: self.update_app(job.item, job.offer)}[job.kind]
            self.notice.say({"install": f"{name} couldn't be installed", "remove": f"{name} couldn't be removed", "update": f"{name} couldn't be updated"}[job.kind],
                            trouble.words(answer), "" if answer.get("final") else "Try again", self.again(again), stay=True)
        self.redraw_updates()
        self.show_states()

    def devices(self, change, item, o):
        """Some apps talk to lights and keys, and Linux has to let them. Do that with the install, or they'd find nothing."""
        name = ui.plain(item.name, 40)

        def told(job):
            if change == "forbid":
                self.notice.say(f"{name} is removed")
            elif job.answer.get("done"):
                self.notice.say(f"{name} is ready", "", "Open", self.again(lambda: self.launch(item, o)))
            else:
                self.notice.say(f"{name} is here, but can't reach your devices yet", ui.plain(job.answer.get("error", ""), 220), "Let it",
                                self.again(lambda: self.devices(change, item, o)), stay=True)
            self.redraw_updates()
            self.show_states()
        self.run(Job([*DEVICES, change, app_id(o["ref"])], then=told))

    def start(self, job):
        """Run a job after those that are waiting. Only one changes the system at a time."""
        self.queue.append(job)
        self.next()
        self.show_states()

    def next(self):
        if self.job is None and self.queue:
            self.job = self.queue.pop(0)
            self.awake.hold("Unpacking an archive" if self.job.kind == "unpack" else "Installing or removing an app")
            self.run(self.job)
            self.show_states()

    def run(self, job):
        p = job.process = QProcess(self)
        if job.argv[0] != ROOT[0]:
            p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda: self.hear(job))
        p.finished.connect(lambda code, _status: self.finish(job, code))
        p.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and self.finish(job, 127))
        p.start(job.argv[0], job.argv[1:])

    def hear(self, job):
        *said, job.rest = (job.rest + bytes(job.process.readAllStandardOutput())).split(b"\n")
        for line in said:
            try:
                word = json.loads(line)
            except ValueError:
                continue
            if "percent" in word or "waiting" in word:
                job.percent, job.waiting = word.get("percent", job.percent), word.get("waiting", False)
                if job is self.job:
                    self.show_states()
            else:
                job.answer = word

    def finish(self, job, code):
        self.hear(job)
        # pkexec says 126 when the password box was closed, but with KDE's box it is 127 and these words.
        said = bytes(job.process.readAllStandardError()) if job.argv[0] == ROOT[0] else b""
        dismissed = job.argv[0] == ROOT[0] and code == 126 or code == 127 and b"Not authorized" in said
        if not job.answer:
            job.answer = {"stopped": True} if job.stopping or dismissed else {
                "error": "No authentication agent" if b"No authentication agent" in said else "It stopped before it was finished."}
        if job is self.job:
            self.job = None
            self.awake.let_go()
        job.process.deleteLater()
        if job.then:
            job.then(job)
        self.next()
        if self.leaving and not self.job:
            self.close()
            QApplication.quit()

    def stop(self, job):
        if job in self.queue:
            self.queue.remove(job)
            self.show_states()
        elif job is self.job and job.can_stop():
            job.stopping = True
            self.show_states()
            job.process.terminate()
            QTimer.singleShot(60_000 if job.kind == "unpack" else 5000, lambda: job is self.job and job.process.kill())   # what is half unpacked is deleted first

    def come(self, page="", token=""):
        """The store was started again: one window, so that two never install at the same time."""
        self.leaving = False
        if page.startswith("open=/") or page.startswith("open=") and self.openers(page[5:]):
            self.open_installer(page[5:])
        elif page.startswith("find="):
            self.find.setText(page[5:][:100])
            self.search()
        elif page == "updates":
            self.show_mine()
        elif page == "hub":
            self.show_tab("Hub")
        ui.to_front(self, token)

    def closeEvent(self, event):
        """Work that has begun is finished in the background, and then the store ends."""
        if self.job or self.queue:
            self.leaving = True
            self.hide()
            event.ignore()
            return
        self.loader.close()
        self.later.stop()
        for p in self.findChildren(QProcess):
            p.blockSignals(True)
            p.terminate()
            p.waitForFinished(1000)
        event.accept()
