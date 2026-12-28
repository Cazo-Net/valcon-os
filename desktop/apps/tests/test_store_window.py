#!/usr/bin/env python3
"""Tests of the store's window: python3 test_store_window.py [folder for screenshots].

Needs a display and python3-pyside6. It uses a made-up list, and stand-ins for the programs
that install apps, so nothing on the system changes.
"""
import contextlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

home = tempfile.TemporaryDirectory()
os.environ["HOME"] = home.name
for name in ("XDG_CACHE_HOME", "XDG_DATA_HOME"):
    os.environ.pop(name, None)
LIB = pathlib.Path(__file__).resolve().parents[1] / "includes/usr/lib/valcon-apps"
sys.path.insert(0, str(LIB if LIB.is_dir() else "/usr/lib/valcon-apps"))
sys.path.append(str(LIB.parents[4] / "desktops/kde/includes/usr/lib/valcon"))     # what all of Valcon's windows are made of
SHOTS = pathlib.Path(sys.argv.pop()) if len(sys.argv) > 1 and not sys.argv[-1].startswith(("-", "Test")) else None

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter
from PySide6.QtWidgets import QApplication, QLabel

from valcon_apps import progress
from valcon_store import catalog, hub, look, pictures, window

app = QApplication([])
FAKE = pathlib.Path(home.name) / "fake.py"
FAKE.write_text("""import json, pathlib, sys, time
say = lambda **k: print(json.dumps(k), flush=True)
kind, job, *refs = sys.argv[1:]
log = pathlib.Path(sys.argv[0]).with_name("log")
with log.open("a") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
if "frozen" in "".join(refs): say(percent=30); say(waiting=True); time.sleep(1); say(waiting=False); time.sleep(1)
if "slow" in "".join(refs): say(percent=10); time.sleep(3 if "short" in refs[0] else 20)
if "broken" in "".join(refs): say(error="<b>Something odd</b>"); sys.exit(1)
if "refused" in "".join(refs): say(error="This app doesn't fit beside: chat", final=True); sys.exit(1)
if job == "updates" and log.with_name("offline").exists(): say(error="No such ref", offline=True); sys.exit(1)
if "unsaved" in "".join(refs) and job == "remove" and "--close" not in refs: say(error="It is still open.", open=True); sys.exit(1)
if "failing" in "".join(refs) and job == "launch": say(error="no runtime"); sys.exit(1)
if "failing" in "".join(refs) and job == "update": say(error="Hash sum mismatch"); sys.exit(1)
if "dismissed" in "".join(refs): print("Error executing command as another user: Not authorized", file=sys.stderr); sys.exit(127)
if "nobody" in "".join(refs): print("Error executing command as another user: No authentication agent found.", file=sys.stderr); sys.exit(127)
if job == "updates": say(done=True, updates=["app/a.Music/x86_64/stable", "runtime/b.B/x86_64/1"])
elif job == "about": say(done=True, download=5e6, installed=2e9, permissions=[[True, "Can read all your files"]], old="")
elif kind == "package": say(done=True, package="good-tool")
else: say(percent=50, bytes=5e6); say(done=True)
""")


def pause(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(.005)
    app.processEvents()


def press_mouse(button):
    """A click as a mouse does it: the button gets the keyboard first."""
    button.setFocus(Qt.FocusReason.MouseFocusReason)
    button.click()


def press_key(widget, key):
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        app.sendEvent(widget, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))


def entry(key, name, source="debian", ref="", verified=None, free=True, categories=("Network",), **more):
    return {"key": key, "source": source, "ref": ref or key, "name": name, "summary": f"About {name}", "about": "", "keywords": "",
            "categories": list(categories), "icon": "", "maker": "", "license": "", "free": free, "verified": verified, "homepage": "", "version": "",
            "launch": f"{key}.desktop", "kind": "desktop-application", "shots": "", **more}


SHOTS_OF = json.dumps([["https://dl.flathub.org/media/1.png", 752, 408], ["https://dl.flathub.org/media/2.png", 600, 600]])
ENTRIES = [entry("chat", "Chat", shots=SHOTS_OF), entry("chat", "Chat", "flathub", "app/a.Chat/x86_64/stable", True), entry("dismissed", "Dismissed"), entry("nobody", "Nobody"),
           entry("music", "Music", "flathub", "app/a.Music/x86_64/stable", False, False, ["Audio"], homepage="file:///etc/passwd", about="<b>bold</b> text"),
           entry("broken", "Broken"), entry("refused", "Refused"), entry("slow", "Slow", "flathub", "app/a.slow/x86_64/stable", True), entry("org.gimp.gimp", "GIMP", categories=["Graphics"]),
           entry("short", "Short", "flathub", "app/a.slowshort/x86_64/stable", True), entry("plain", "Plain"),
           entry("open", "Open one", "flathub", "app/a.unsaved/x86_64/stable", True), entry("failing", "Failing", "flathub", "app/a.failing/x86_64/stable", True), entry("frozen", "Frozen", "flathub", "app/a.frozen/x86_64/stable", True),
           entry("org.openrgb.openrgb", "OpenRGB", "flathub", "app/org.openrgb.OpenRGB/x86_64/stable", True),
           *(entry(f"game{n}", f"Game {n:02}", categories=["Game"]) for n in range(25))]


LAUNCH = window.Window.launch  # the tests put another one in its place
# The least that counts as a program for Windows, and as an AppImage.
PROGRAM = b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + bytes([0x4C, 1]) + bytes(16) + bytes([2, 1]) + bytes(68) + b"\2" + bytes(400)
APPIMAGE = b"\x7fELF\2\1\1\0AI\2".ljust(18, b"\0") + b"\x3e\0" + bytes(100)
READY = lambda proton=False: None if proton else pathlib.Path("/x")  # Windows support is here, and Proton is not


class TestWindow(unittest.TestCase):
    def setUp(self):
        base = pathlib.Path(home.name)
        catalog.build(base / "test.db", ENTRIES)
        (base / "log").unlink(missing_ok=True)
        fake = [sys.executable, str(FAKE)]
        self.launched = []
        launcher = progress.launcher   # a test that says the steps of a start itself stands in for the command that would. No other process does
        for target, name, to in ((progress, "launcher", lambda pid: pid == os.getpid() or launcher(pid)), (window, "WORKER", [*fake, "flathub"]), (window, "ROOT", ["/usr/bin/env", *fake, "root"]), (window, "DEVICES", ["/usr/bin/env", *fake, "devices"]), (window.Window, "freshen", lambda w: None),
                                 (window.Window, "launch", lambda w, item, o: self.launched.append(o["ref"])), (pictures, "fetch", lambda url: url),
                                 (pictures, "decode", self.decode), (window.Window, "ask_apt", lambda w, ref: w.got_facts(ref, {"version": "7.1", "download": 9e6, "installed": 2e7}))):
            p = mock.patch.object(target, name, to)
            p.start()
            self.addCleanup(p.stop)
        self.pictures = True
        with mock.patch.object(window.Window, "read_installed", lambda w: setattr(w, "installed", set())):
            self.w = window.Window(base / "test.db")
        self.w.read_installed = lambda: None
        self.w.show()
        pause(50)
        self.addCleanup(self.end)

    def end(self):
        self.w.queue.clear()
        if self.w.job:
            self.w.job.process.kill()
            self.wait()
        self.w.leaving = False
        self.w.close()

    def decode(self, _url):
        if not self.pictures:
            raise ValueError("damaged")
        picture = QImage(752, 408, QImage.Format.Format_RGB888)
        picture.fill(QColor("#3060A0"))
        return 752, 408, bytes(picture.constBits())

    def wait(self, limit=30):
        self.until(lambda: not self.w.job and not self.w.queue, limit)

    def until(self, true, limit=90):
        """Wait for an answer. A slow computer needs seconds only to start Python."""
        end = time.time() + limit
        while not true() and time.time() < end:
            pause(20)
        self.assertTrue(true())

    def shot(self, name):
        if SHOTS:
            pause(600)
            self.w.grab().save(str(SHOTS / f"store-{name}.png"))

    def log(self):
        p = pathlib.Path(home.name) / "log"
        return p.read_text().split("\n")[:-1] if p.exists() else []

    @property
    def page(self):
        return self.w.stack.currentWidget()

    def words(self):
        pause(50)
        return "\n".join(x.text() for x in self.page.findChildren(QLabel) if x.isVisible())

    def pills(self):
        return [b.text() for b in self.page.findChildren(look.Pill) if not b.isHidden()]

    def pill(self, text):
        return next(b for b in self.page.findChildren(look.Pill) if b.text() == text and not b.isHidden())

    def cards(self):
        return {c.item.name: c for c in self.page.findChildren(look.Card)}

    def type(self, text):
        self.w.find.setText(text)
        self.w.find.textEdited.emit(text)
        pause(200)

    def open(self, name):
        self.w.find.setText(name)
        self.w.find.textEdited.emit(name)
        press_key(self.w.find, Qt.Key.Key_Return)
        self.assertEqual((self.page.tab, self.w.item.name), ("app", name))
        pause(200)  # the pause after typing must not bring the list back
        self.assertEqual(self.page.tab, "app")

    def test_tabs(self):
        self.assertEqual((self.page.tab, list(self.cards())), ("Discover", ["GIMP"]))  # the only suggestion that this list has
        self.assertIsNone(self.w.hero)
        self.w.tabs.tabs["Create"].click()
        self.assertEqual((self.page.tab, sorted(self.cards())), ("Create", ["GIMP", "Music"]))
        self.assertEqual(len(self.page.findChildren(look.Card)), 2)  # nothing twice
        self.w.back()
        self.assertEqual(self.page.tab, "Discover")
        self.pill("See all tools →").click()
        self.assertEqual(self.page.tab, "group")
        self.w.back()
        self.assertEqual((self.page.tab, self.w.stack.count()), ("Discover", 1))

    def test_featured(self):
        catalog.build(pathlib.Path(home.name) / "test.db", [
            *ENTRIES, entry("com.obsproject.studio", "OBS Studio", "flathub", "app/com.a.Obs/x86_64/stable", True, version="33.0"), entry("org.kde.krita", "Krita")])
        self.w.freshened(window.Job([]))
        self.assertIsNone(self.w.hero)  # it didn't work, so nothing changes
        job = window.Job([])
        job.answer = {"done": True}
        self.w.freshened(job)
        self.w.feature(0)
        self.until(lambda: "5 MB" in self.w.hero.facts)
        self.assertEqual((self.w.hero.item.name, self.w.hero.facts, self.w.hero.item.verified), ("OBS Studio", ["v33.0", "5 MB", "Open Source"], True))
        self.shot("discover")
        self.w.hero.dots[1].click()
        self.assertEqual((self.w.hero.item.name, self.w.hero.facts, self.w.hero.item.verified), ("Krita", ["v7.1", "9 MB", "Open Source"], False))
        self.w.hero.get.click()
        self.wait()
        self.assertIn("root install org.kde.krita", self.log())
        self.w.hero.more.click()
        self.assertEqual((self.page.tab, self.w.item.name), ("app", "Krita"))
        for f in catalog.picks()["featured"]:
            self.assertTrue((look.ART / f"{f['art']}.webp").exists(), f["art"])

    def test_ratings(self):
        self.w.show_tab("Create")
        self.assertIsNone(self.cards()["GIMP"].item.rating)
        job = window.Job([])
        job.answer = {"done": True}
        with mock.patch.object(window.ratings, "read", lambda: {"org.gimp.gimp": [3.86, 728]}):
            self.w.freshened(job)  # they come while the page is open
        self.assertEqual({n: c.item.rating for n, c in self.cards().items()}, {"GIMP": [3.86, 728], "Music": None})
        self.w.open_app(self.cards()["GIMP"].item)
        self.shot("rated")

    def test_search(self):
        self.type("mus")
        self.assertEqual((self.page.tab, list(self.cards())), ("search", ["Music"]))
        self.type("photoshop")
        self.assertEqual(list(self.cards()), ["GIMP"])
        self.assertIn("isn't made for Linux", self.words())
        self.type("nothing of the kind")
        self.assertFalse(self.cards())
        self.assertIn("Nothing has this name.", self.words())
        self.assertEqual(self.w.stack.count(), 2)  # each letter's list replaces the last one
        self.w.back()
        self.assertEqual((self.page.tab, self.w.find.text()), ("Discover", ""))
        self.type("chat")
        self.type("")
        self.assertEqual(self.page.tab, "Discover")

    def test_long_lists_grow(self):
        page = look.Page("group")
        grid = self.w.grid(page, self.w.catalog.group("Games"), portion=6)
        self.assertEqual(len(grid.cards), 6)
        for _ in range(9):
            page.near_end.emit()
        self.assertEqual(len({c.item.key for c in grid.cards}), 25)
        page.deleteLater()

    def test_keyboard(self):
        self.type("game")
        card = list(self.cards().values())[1]
        press_key(card, Qt.Key.Key_Return)
        self.assertEqual((self.page.tab, self.w.item.name), ("app", card.item.name))
        app.sendEvent(self.page, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"))
        pause(200)
        self.assertEqual((self.w.find.text(), self.page.tab, list(self.cards())), ("m", "search", ["Music"]))
        self.w.back()
        self.assertEqual((self.page.tab, self.w.item.name), ("app", card.item.name))  # back through every page
        self.w.back()
        self.w.back()
        self.assertEqual(self.page.tab, "Discover")

    def test_pictures(self):
        self.open("Chat")
        self.until(lambda: len(self.w.shots.full) == 2)
        self.shot("app")
        self.w.resize(look.px(640), look.px(700))
        self.until(lambda: self.w.shots.long > 0)    # the window is smaller now, and there is more to see
        self.w.shots.turn(1)
        self.until(lambda: self.w.shots.at.value > 0)
        self.pictures = False
        self.open("Game 01")
        self.open("Chat")
        self.until(lambda: self.w.shots.isHidden())  # no empty frames, and it can still be installed
        self.assertIn("Install", self.pills())

    def test_install_from_a_card(self):
        self.type("chat")
        card = self.cards()["Chat"]
        self.assertTrue(card.item.verified)
        card.pill.click()
        self.assertNotIn("Install", self.pills())
        self.wait()
        self.assertEqual(self.log()[0], "flathub install app/a.Chat/x86_64/stable")  # the maker's own comes first
        self.assertIn("Chat is ready", self.w.notice.words)
        self.w.installed = {("flathub", "app/a.Chat/x86_64/stable")}
        self.w.show_states()
        self.shot("ready")
        self.assertEqual(card.pill.text(), "Open")
        card.pill.click()
        self.w.notice.pill.click()
        self.assertEqual(self.launched, ["app/a.Chat/x86_64/stable"] * 2)

    def test_nothing_warns_or_asks_on_the_way(self):
        self.open("Music")
        self.assertFalse(self.w.item.verified)  # no badge, because nobody has confirmed its maker
        for text in (*self.pills(), *self.w.head.facts, self.words().replace(self.w.item.app["about"], "")):
            self.assertNotRegex(text.lower(), "verif|warn|trust|communit|risk")
        self.w.stack.currentWidget().go.click()
        self.wait()
        self.assertIn("flathub install app/a.Music/x86_64/stable", self.log())

    def test_about_tells_the_truth(self):
        self.open("Music")
        self.pill("About this app").click()
        self.until(lambda: "Looking this up" not in self.words())
        for part in ("Packaged by the community", "not confirmed", "Not open source", "Can read all your files", "2.0 GB", "<b>bold</b> text"):
            self.assertIn(part, self.words())
        self.assertNotIn("Open Source", self.w.head.facts)
        self.assertNotIn("Open its website", self.pills())  # it is not a web address
        self.shot("about")
        self.pill("About this app").click()
        pause(50)
        self.assertNotIn("Packaged by", self.words())

    def test_other_source(self):
        self.open("Chat")
        self.pill("About this app").click()
        self.until(lambda: "own maker" in self.words())
        self.pill("Use Debian's version").click()
        pause(50)
        self.assertIn("Packaged by Debian", self.words())
        self.assertFalse(self.w.item.verified)
        self.page.go.click()
        self.wait()
        self.assertIn("root install chat", self.log())

    def test_valcons_own_way(self):
        self.w.catalog.db.close()
        catalog.build(pathlib.Path(home.name) / "test.db", [entry("com.valvesoftware.steam", "Steam", "flathub", "app/com.a.Steam/x86_64/stable", False)])
        self.w.catalog = catalog.Catalog(pathlib.Path(home.name) / "test.db")
        self.type("steam")
        self.assertEqual({n: c.pill.text() for n, c in self.cards().items()}, {"Steam": "Install"})  # without Gaming in the image
        self.w.installed = {("valcon", "valcon-gaming")}
        self.type("steam")
        self.assertEqual({n: c.pill.text() for n, c in self.cards().items()}, {"Gaming": "Open", "Steam": "Set up"})
        self.cards()["Steam"].pill.click()
        self.assertEqual((self.launched, self.log()), (["valcon-gaming"], []))
        self.w.open_app(self.cards()["Steam"].item)
        self.pill("About this app").click()
        self.assertIn("Set up by Gaming", self.words())
        self.assertNotIn("Remove", self.pills())

    def test_failures(self):
        self.open("Broken")
        self.page.go.click()
        self.wait()
        self.assertEqual((self.w.notice.words, self.w.notice.more), ("Broken couldn't be installed", "<b>Something odd</b>"))
        self.assertFalse(self.w.notice.timer.isActive())  # it stays until it is read
        self.shot("failed")
        self.w.notice.pill.click()
        self.wait()
        self.assertEqual(self.log().count("root install broken"), 2)
        self.w.notice.shut.click()
        self.assertTrue(self.w.notice.isHidden())
        self.open("Refused")
        self.page.go.click()
        self.wait()
        self.assertEqual((self.w.notice.more, self.w.notice.pill.isHidden()), ("This app doesn't fit beside: chat", True))  # trying again would not help
        self.w.notice.shut.click()
        self.open("Dismissed")
        self.page.go.click()
        self.wait()
        self.assertTrue(self.w.notice.isHidden())  # closing the password box is not an error
        self.assertEqual(self.page.go.text(), "Install")
        self.open("Nobody")
        self.page.go.click()
        self.wait()
        self.assertIn("couldn't be installed", self.w.notice.words)  # but it is one if no box can open
        self.assertIn("question for your password", self.w.notice.more)

    def test_a_failed_update_is_tried_again(self):
        self.w.installed = {("flathub", "app/a.failing/x86_64/stable")}
        self.w.updates, self.w.looked = ["app/a.failing/x86_64/stable"], True
        self.open("Failing")
        self.page.go.click()
        self.wait()
        self.until(lambda: not self.w.looking)
        self.w.updates = ["app/a.Music/x86_64/stable"]  # even if the list says something else by now
        self.w.notice.pill.click()
        self.wait()
        self.assertEqual((self.log().count("flathub update app/a.failing/x86_64/stable"), self.launched), (2, []))

    def test_queue_and_stop(self):
        self.open("Slow")
        go = self.page.go
        go.click()
        self.until(lambda: go.text() == "10 %")
        self.open("Plain")
        self.page.go.click()
        self.assertEqual(self.page.go.text(), "Waiting")
        self.assertFalse([l for l in self.log() if "plain" in l])
        self.page.go.click()
        self.assertEqual((self.page.go.text(), self.w.queue), ("Install", []))  # taken off the list
        self.page.go.click()
        self.open("Slow")
        self.assertEqual((self.page.go.text(), self.page.go.stops), ("10 %", True))
        self.page.go.click()
        self.wait()
        self.assertEqual(self.page.go.text(), "Install")
        self.assertIn("root install plain", self.log())
        self.assertIn("Plain is ready", self.w.notice.words)

    def test_a_second_start_shows_this_window(self):
        self.w.showMinimized()
        self.w.come("", "")
        self.assertFalse(self.w.isMinimized())
        self.w.leaving = True  # it was closed while it installed something, and opened again before that was over
        self.w.come("", "")
        self.assertFalse(self.w.leaving)
        self.assertIn("single=True", (pathlib.Path(look.__file__).parents[3] / "bin/valcon-store").read_text())

    def test_another_app_asks_for_a_search(self):
        self.w.come("updates")
        self.assertEqual(self.w.stack.currentWidget().tab, "Updates")
        self.w.come("find=Slow")
        self.assertEqual((self.w.place(), self.w.find.text()), ("search", "Slow"))

    def test_what_people_type(self):
        for text in ("musci", "music app", "MUSIC!"):
            self.type(text)
            self.assertEqual(next(iter(self.cards()), None), "Music", text)
        self.type("netflix")
        self.assertIn("Open netflix.com", self.pills())

    def test_a_tool_that_no_list_of_apps_has(self):
        def ask(_w, argv, done):
            done(["hydra", "chat", "hydra-gtk", "musci"] if argv[1] == "pkgnames" else [f"{argv[-1][1:-1]} - very fast network logon cracker"] if argv[-1] in ("^hydra$", "^musci$") else [])
        with mock.patch.object(window.Window, "ask", ask):
            self.type("hydra")
            self.assertEqual(next(iter(self.cards())), "hydra")
            self.assertNotIn("Nothing has this name.", self.words())
            self.type("chat")
            self.assertEqual(list(self.cards()).count("chat"), 0)  # the app has it already
            self.type("musci")  # not a misspelled "music" then
            self.assertEqual(list(self.cards()), ["musci"])
            self.assertNotIn("Nothing is called", self.words())
            self.type("hydra")
            self.cards()["hydra"].pill.click()
            self.wait()
        self.assertIn("root install hydra", self.log())
        self.assertEqual((self.w.notice.words, self.w.notice.more), ("hydra is ready", "It works in the terminal."))

    def test_updates_without_the_internet(self):
        offline = pathlib.Path(home.name) / "offline"
        offline.touch()
        self.addCleanup(lambda: offline.unlink(missing_ok=True))
        self.w.installed = {("flathub", "app/a.Music/x86_64/stable")}
        self.w.show_tab("Updates")
        self.until(lambda: "can't be reached" in self.page.words)
        self.assertNotIn("up to date", self.words())
        offline.unlink()
        self.w.show_tab("Discover")
        self.w.show_tab("Updates")
        self.until(lambda: "Update all" in self.pills())

    def test_updates_that_nobody_can_look_for(self):
        self.w.installed = {("flathub", "app/a.Music/x86_64/stable")}
        self.w.updates, self.w.looking, self.w.looked = ["app/a.Music/x86_64/stable"], True, True
        job = window.Job([])
        job.answer = {"error": "Could not get lock"}
        self.w.found_updates(job)
        self.assertEqual(self.w.updates, ["app/a.Music/x86_64/stable"])  # what was known stays
        self.w.updates = None
        self.w.show_tab("Updates")
        self.assertIn("Looking for updates didn't work. Another program", self.page.words)
        self.until(lambda: "Update all" in self.pills())  # it looks again by itself
        self.w.installed, self.w.looked = {("debian", "chat")}, False
        self.w.show_tab("Updates")
        self.w.show_tab("Updates")
        self.assertNotIn("up to date", self.page.words)  # Debian's apps weren't looked at

    def test_an_app_that_valcon_needs(self):
        base = pathlib.Path(home.name)
        (base / "part").write_text("chat plain valcon-tools")
        gone = {"chat": ["Remv valcon-tools [1]", "Remv chat [1]"], "plain": ["Remv plain [1]"]}
        self.w.installed = {("debian", "chat"), ("debian", "plain")}
        with mock.patch.object(window, "PART_OF_VALCON", base / "part"), mock.patch.object(window.Window, "ask", lambda _w, argv, done: done(gone.get(argv[-1], []))):
            self.open("Chat")
            self.assertNotIn("Remove", self.pills())
            self.w.back()
            self.open("Plain")
            self.assertIn("Remove", self.pills())

    def test_a_search_before_the_list_is_here(self):
        base = pathlib.Path(home.name)
        catalog.build(base / "short.db", [e for e in ENTRIES if e["source"] == "debian"])
        self.w.catalog = catalog.Catalog(base / "short.db")
        self.w.come("find=OpenRGB")
        self.assertIn(window.FETCHING, self.words())
        job = window.Job([])
        self.w.freshened(job)                # no internet
        self.assertIn("Most apps need the internet", self.words())
        job.answer = {"done": True}
        self.w.freshened(job)                # the whole list came
        self.assertIn("OpenRGB", self.cards())

    def test_the_list_changes_under_a_page(self):
        """A card must keep to its app, whatever number that has in the new list."""
        base = pathlib.Path(home.name)
        old = self.w.catalog.by_keys(["music", "chat"])
        catalog.build(base / "new.db", [e for e in reversed(ENTRIES) if e["key"] != "chat"])
        self.w.catalog = catalog.Catalog(base / "new.db")
        self.assertEqual([(i.name, i.offers[0]["ref"]) for i in self.w.items(old)], [("Music", "app/a.Music/x86_64/stable")])

    def test_the_first_start_without_the_internet(self):
        with mock.patch.object(window.Window, "has_flathub", lambda _w: False):
            self.w.fetch()
            self.w.finish = lambda *_a: None
            self.w.freshened(window.Job([]))
            self.assertTrue(self.w.later.isActive())
            self.type("chat")
            self.assertFalse(self.w.fetching)  # it has just tried
            with mock.patch.object(window.QTimer, "remainingTime", lambda _t: 0):
                self.type("cha")
            self.assertTrue(self.w.fetching)

    def test_enter_opens_what_is_shown(self):
        self.type("game")
        first = self.page.grid.cards[0].item.key
        with mock.patch.object(self.w, "search", side_effect=AssertionError):
            self.w.first_result()
        self.assertEqual((self.page.tab, self.w.item.key), ("app", first))

    def test_a_long_name_stays_inside(self):
        self.w.resize(look.px(620), look.px(480))
        self.type("w" * 90)
        pause(50)
        self.assertLessEqual(self.page.widget().width(), self.page.viewport().width())

    def test_a_damaged_package(self):
        path = pathlib.Path(home.name) / "tool.deb"
        path.write_text("<html>Not found</html>")
        self.w.come(f"open={path}")
        self.assertIn("This file is damaged", self.words())
        self.assertNotIn("Windows", self.words())

    def test_a_download_that_is_no_program(self):
        """A file that is called .exe and holds the words of a server that did not have it: nobody is told to look for an app, or offered to run it."""
        for name, content in (("zzsetup.exe", b"Not Found"), ("zzsetup.msi", b""), ("zzsetup.EXE", b"<html>" + bytes(3000))):
            with self.subTest(name):
                path = pathlib.Path(home.name) / name
                path.write_bytes(content)
                self.w.come(f"open={path}")
                self.assertIn("This file is damaged. Download it again.", self.words())
                self.assertNotIn("knows no app", self.words())
                self.assertEqual(self.pills(), ["Inspect this file"])
        self.w.come(f"open={home.name}/zzgone.exe")   # of a file that is not there, nobody knows that much
        self.assertNotIn("damaged", self.words())
        path = pathlib.Path(home.name) / "zzsetup.exe"   # and a real program of that name is still one
        path.write_bytes(PROGRAM)
        self.w.come(f"open={path}")
        self.assertNotIn("damaged", self.words())
        self.assertIn("Run it", self.pills())

    def test_the_internet_goes_away(self):
        self.open("Frozen")
        go = self.page.go
        go.click()
        self.until(lambda: go.text() == "No internet")
        self.assertTrue(go.stops)
        self.until(lambda: go.text() == "30 %")
        self.wait()
        self.assertEqual(self.w.notice.words, "Frozen is ready")

    def test_a_double_click_does_not_stop(self):
        self.open("Slow")
        go = self.page.go
        with mock.patch.object(look.Pill, "underMouse", lambda _p: True):
            go.click()
            go.click()
            self.assertTrue(self.w.job and not self.w.job.stopping)
            app.sendEvent(go, QEvent(QEvent.Type.Leave))
            go.click()  # the mouse has come back for it
            self.assertTrue(self.w.job.stopping)

    def test_updates(self):
        self.w.installed = {("debian", "chat"), ("flathub", "app/a.Music/x86_64/stable"), ("flathub", "app/a.slowshort/x86_64/stable")}
        self.w.show_tab("Updates")
        self.assertIn("Looking for updates", self.page.words)
        self.until(lambda: "Update all" in self.pills())
        self.assertIn("1 app has a new version", self.words())
        self.assertEqual((list(self.cards()), self.w.tabs.count), (["Music", "Short", "Chat"], 1))  # what the user added comes first
        self.assertEqual(self.cards()["Music"].pill.text(), "Update")
        self.shot("updates")
        self.cards()["Music"].pill.click()
        self.wait()
        self.assertIn("flathub update app/a.Music/x86_64/stable", self.log())
        self.until(lambda: "Update all" in self.pills())
        self.pill("Update all").click()
        self.assertIn("Updating your apps", self.page.words)
        self.wait()
        self.assertIn("flathub update", self.log())
        self.assertEqual(self.w.notice.words, "Everything is up to date")

    def test_remove(self):
        self.w.installed = {("debian", "chat")}
        self.open("Chat")
        self.assertIn("Open", self.pills())
        self.pill("Remove").click()
        self.assertFalse([l for l in self.log() if "remove" in l])  # one click could be a slip
        self.pill("Yes, remove it").click()
        self.wait()
        self.assertIn("root remove chat", self.log())
        self.assertEqual(self.w.notice.words, "Chat is removed")

    def test_remove_an_app_that_is_open(self):
        self.w.installed = {("flathub", "app/a.unsaved/x86_64/stable")}
        self.open("Open one")
        self.pill("Remove").click()
        self.pill("Yes, remove it").click()
        self.wait()
        self.assertEqual((self.w.notice.words, self.w.notice.pill.text()), ("Open one is still open", "Remove it anyway"))
        self.w.notice.pill.click()
        self.wait()
        self.assertEqual(self.w.notice.words, "Open one is removed")
        self.assertIn("flathub remove --close app/a.unsaved/x86_64/stable", self.log())

    def test_an_app_that_does_not_start(self):
        self.open("Failing")
        LAUNCH(self.w, self.w.item, self.w.item.offers[0])
        self.assertEqual(self.w.notice.words, "Opening Failing")
        self.until(lambda: self.w.notice.words == "Failing didn't start")
        self.assertEqual((self.w.notice.more, self.w.notice.pill.text()), ("no runtime", "Try again"))

    def test_closing_finishes_the_work(self):
        self.open("Short")
        self.page.go.click()
        pause(300)
        with mock.patch.object(QApplication, "quit") as quit_:
            self.assertFalse(self.w.close())
            self.assertFalse(self.w.isVisible())
            self.wait()
            quit_.assert_called_once()

    def test_still_when_idle(self):
        self.type("game")
        self.page.setFocus()
        painted = []

        def quiet():
            painted.clear()
            pause(700)
            return not painted
        with mock.patch.object(look, "brush", lambda widget: painted.append(widget) or QPainter(widget)):
            self.until(quiet, 15)

    def test_without_animations(self):
        with mock.patch.object(look, "moves", lambda _w: False):
            self.open("Chat")
            self.assertTrue(self.w.fade.isHidden())
            self.page.scroll.to(0)
            self.assertFalse([m for m in self.w.findChildren(look.Move) if m.state() == look.Move.State.Running])

    def test_sizes(self):
        self.open("Chat")
        for w, h in ((620, 480), (900, 700), (1920, 1080), (1130, 800)):
            self.w.resize(look.px(w), look.px(h))
            pause(60)
            for b in (*self.w.top.findChildren(look.Pressed), self.w.find):
                self.assertTrue(b.parent().rect().contains(b.geometry()), (w, h, b.accessibleName()))
            self.assertFalse(self.w.find.geometry().intersects(self.w.tabs.geometry()), (w, h))
            inside = self.page.inside
            for b in self.page.findChildren(look.Pill):
                if b.isVisible():
                    self.assertTrue(inside.rect().contains(b.rect().translated(b.mapTo(inside, b.rect().topLeft()))), (w, h, b.text()))
        self.w.show_group("Games")
        for w in (620, 900, 1920):
            self.w.resize(look.px(w), look.px(800))
            pause(60)
            last = list(self.cards().values())[-1]
            self.assertLessEqual(last.geometry().bottom(), last.parent().height())

    def test_a_file_that_needs_an_app(self):
        """A Word file and the like: the store shows what opens it."""
        page = self.w.stack.currentWidget
        with mock.patch.dict(self.w.picks, opens=[{"types": ["application/msword"], "use": ["org.gimp.gimp"]}, {"types": ["model/stl"], "use": ["not.there"]},
                                                 {"types": ["x-scheme-handler/mailto"], "use": ["org.gimp.gimp"]}]):
            self.w.come("open=/nowhere/letter.doc")
            pause(500)
            self.assertEqual([c.item.key for c in page().findChildren(look.Card)], ["org.gimp.gimp"])
            self.assertEqual(page().words, "Files like this need this app. Install it, then open the file again.")
            for fetching, says in ((True, "Still fetching"), (False, "Connect to the internet")):
                with mock.patch.object(self.w, "fetching", fetching):
                    self.w.come("open=/nowhere/part.stl")
                    self.assertIn(says, page().words)
            self.w.come("open=mailto:<b>me</b>@example.org")
            self.assertEqual(page().words, "Links like this need this app. Install it, then open the link again."
                                           " Do you read your mail on a website? Choose Gmail or Outlook in Settings, under Apps.")
            self.assertFalse([b for b in page().findChildren(look.Pill) if "Inspect" in b.text()])
            self.w.come("open=/nowhere/letter.exe")
            self.assertIn("for Windows", page().words)

    def test_windows_installer(self):
        """Opening an installer for Windows shows the app for Valcon, never runs the file, and gives way to a search."""
        said = lambda: self.w.stack.currentWidget().words
        titles = lambda: [l.text() for l in self.w.stack.currentWidget().findChildren(QLabel)]
        self.w.come("open=/nowhere/ChatSetup-x64.exe")
        pause(500)
        self.assertEqual(self.w.place(), "search")
        self.assertEqual([c.item.key for c in self.w.stack.currentWidget().findChildren(look.Card)], ["chat"])
        self.assertIn("Here is the app", said())
        self.w.come("open=/nowhere/Photoshop_Set-Up.exe")
        pause(500)
        self.assertEqual([c.item.key for c in self.w.stack.currentWidget().findChildren(look.Card)], ["org.gimp.gimp"])
        self.assertEqual(said(), "Adobe Photoshop isn't made for Linux. This is the closest.")
        self.w.come("open=/nowhere/Install VALORANT.exe")
        self.assertIn("only runs on Windows", said())
        self.w.installed = {("valcon", "valcon-graphics")}
        self.w.come("open=/nowhere/NVIDIA_app_v11.0.1.189.exe")
        self.assertEqual([c.item.key for c in self.w.stack.currentWidget().findChildren(look.Card)], ["valcon-graphics"])
        self.w.come("open=/nowhere/<b>unknown</b> thing.exe")
        pause(500)
        self.assertIn("knows no app", said())
        self.assertTrue(any("<b>unknown" in t or "&lt;b&gt;" in t for t in titles()) or any("thing.exe" in t for t in titles()))
        job = mock.Mock(answer={"done": True})
        self.w.freshened(job)  # a new list came: look again
        self.assertIn("knows no app", said())
        with mock.patch.object(window.QProcess, "startDetached") as start:
            next(b for b in self.w.stack.currentWidget().findChildren(look.Pill) if "Inspect" in b.text()).click()
        self.assertEqual(start.call_args[0], ("/usr/bin/valcon-inspector", ["/nowhere/<b>unknown</b> thing.exe"]))
        self.w.find.setText("game")
        self.w.search()
        self.assertEqual(self.w.stack.currentWidget().installer, "")
        for page in ("open=relative.exe", "open=", "other", ""):
            self.w.come(page)
            self.assertEqual(self.w.stack.currentWidget().installer, "")

    def test_start_an_app_for_windows(self):
        with mock.patch.object(window.for_windows, "App", return_value=mock.Mock(first=1)), mock.patch.object(window.QProcess, "startDetached") as start, \
                mock.patch.dict(os.environ):
            os.environ.pop("VALCON_CLIENT", None)
            LAUNCH(self.w, mock.Mock(**{"name": "A"}), {"source": "windows", "ref": "a" * 24})
        command, arguments = start.call_args[0]
        self.assertEqual((command, arguments[-4:]), ("/usr/bin/systemd-run", ["/usr/bin/valcon-windows", "start", "a" * 24, "1"]))

    def test_what_a_card_says_of_an_app_for_windows(self):
        """An installer that was cancelled is no program, and its card doesn't say that it is one."""
        icon = mock.Mock(exists=lambda: False)
        here = [mock.Mock(key=name * 24, known=known, first=0, icon=lambda _number: icon, **{"name": name}) for name, known in
                (("a", {"programs": [{"name": "A"}]}), ("b", {"alone": True}), ("c", {}))]
        for app, name in zip(here, "abc"):
            app.name = name
        with mock.patch.object(window.for_windows, "apps", return_value=here), mock.patch.object(window.support, "ready", return_value=True):
            self.assertEqual({a["name"]: a["summary"] for a in window.Window.for_windows()},
                             {"a": "A program for Windows", "b": "A program for Windows", "c": "Its installer added no program", "Windows support": "Runs programs for Windows"})

    def test_run_a_program_for_windows(self):
        """Opening a program itself: what the store says and offers, and that it gets Windows support first."""
        place = pathlib.Path(home.name) / "Games/One/Thing.exe"
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + bytes([0x4C, 1]) + bytes(16) + bytes([2, 1]) + bytes(68) + b"\2" + bytes(400))
        said = lambda: self.page.words
        started = []
        fake = [sys.executable, str(FAKE), "windows"]
        with mock.patch.object(window, "WINDOWS", fake), mock.patch.object(window, "GAMING", ["/nowhere"]), \
                mock.patch.object(window.QProcess, "startDetached", lambda *words: started.append(words) or (True, 123)):
            self.w.come(f"open={place}")
            self.assertIn("113 MB", said())
            self.assertEqual(self.pills(), ["Run it", "Run it with its folder", "Inspect this file"])
            self.pill("Run it").click()
            # The hub says what happens from here on, as it does for what is picked there.
            row = self.page.rows["windows", window.windows_file.key(place)]
            self.assertEqual((self.page.tab, row.name, row.words, started), ("Hub", "Thing", "Getting Windows support, 113 MB. This is needed only once.", []))
            self.until(lambda: started)
            self.assertEqual(self.log(), ["windows add"])
            self.assertEqual(started[0][1][-4:], ["open", "--key", window.windows_file.key(place), str(place)])
            self.assertEqual((self.w.notice.words, self.page.rows["windows", window.windows_file.key(place)].words), ("", "Getting ready."))
            (place.parent / "Thing_Data").mkdir()
            self.w.come(f"open={place}")
            self.assertIn("“Thing_Data” beside it", said())
            self.assertEqual(self.pills(), ["Run it", "Inspect this file"])
            with mock.patch.object(window.support, "ready", lambda proton=False: None if proton else pathlib.Path("/x")):
                started.clear()
                self.assertNotIn("Proton", said())   # nothing says that data is not limited here
                with mock.patch.object(window.windows_file, "LARGE", 1), mock.patch.object(window.support, "metered", lambda: False), mock.patch.object(window.support, "protons_3d", lambda: True):
                    self.w.come(f"open={place}")   # by what lies beside it, it is a game
                    self.assertIn("Proton is 599 MB, and is downloaded once.", said())
                self.pill("Run it").click()
                self.assertEqual(started[0][1][-5:], ["open", "--key", window.windows_file.key(place), "--with-folder", str(place)])
                app = window.for_windows.App(window.windows_file.key(place))
                app.place.mkdir(parents=True)
                app.save(proton=True)   # it did not run in Wine
                self.w.come(f"open={place}")
                self.assertIn("Proton is 599 MB", said())
                started.clear()
                self.pill("Run it with Proton").click()
                self.assertEqual(started[0][1][-7:], ["open", "--with", "proton", "--key", window.windows_file.key(place), "--with-folder", str(place)])
                app.save(worked=True, name="thing", programs=[{"name": "Good <b>App</b>", "path": "x.lnk"}])
                self.w.come(f"open={place}")
                self.assertEqual(self.pills(), ["Open Good <b>App</b>", "Install it again", "Inspect this file"])
                started.clear()
                self.pill("Open Good <b>App</b>").click()
                self.assertEqual((started[0][1][-3:], self.page.tab, self.page.rows["windows", app.key].name), (["start", app.key, "0"], "Hub", "Good <b>App</b>"))
                # A newer installer of it: an update keeps the settings, and runs as the app that is here.
                app.save(product=window.windows_file.product(place))
                newer = place.with_name("Thing-Setup-2.0.exe")
                newer.write_bytes(place.read_bytes() + b"2")
                new = window.windows_file.key(newer)
                for sees in ([], ["--with-folder"]):   # the second time with a part of it beside it
                    self.w.come(f"open={newer}")
                    self.assertEqual((self.pills(), "It needs “data1.cab” beside it." in said(), "your folders “One”" in said()),
                                     (["Update Good <b>App</b>", "Install it separately", "Inspect this file"], bool(sees), bool(sees)))
                    for words, order, runs in (("Update Good <b>App</b>", ["open", "--key", new, "--update", app.key, *sees, str(newer)], app.key),
                                               ("Install it separately", ["open", "--key", new, *sees, str(newer)], new)):
                        self.w.come(f"open={newer}")
                        self.w.picked.clear()
                        started.clear()
                        self.pill(words).click()
                        self.assertEqual((started[0][1][-len(order):], list(self.w.picked)), (order, [("windows", runs)]))
                    (place.parent / "data1.cab").touch()
                (place.parent / "data1.cab").unlink()
                newer.unlink()
                self.w.come(f"open={place}")
                # It is one of the user's apps, and can be opened and removed there.
                type(self.w).read_installed(self.w)
                self.w.show_tab("Updates")
                self.assertIn("Windows support", self.cards())
                self.w.open_app(self.cards()["Good <b>App</b>"].item)
                self.assertIn("Remove", self.pills())
                # What runs it is the user's choice.
                self.w.show_about()
                self.pill("Open it with Proton from now on").click()
                self.until(lambda: "Open it with what Valcon chooses from now on" in self.pills())
                self.shot("windows-proton")
                self.assertEqual(window.for_windows.App(app.key).known["choice"], "Proton")
                self.pill("Open it with what Valcon chooses from now on").click()
                self.until(lambda: "Open it with Proton from now on" in self.pills())
                self.w.start_removing(self.w.item, self.w.item.offers[0])
                self.wait()
                self.assertEqual(self.log()[-1], f"windows remove {app.key}")
            # A protected game is left to Gaming.
            gaming = pathlib.Path(home.name) / "gaming"
            gaming.write_text("#!/bin/sh\n[ \"$2\" = --json ] || exit 10\necho '{\"answer\": \"no\", \"title\": \"<b>This game\", \"text\": \"It needs Windows.\"}'\n")
            gaming.chmod(0o755)
            with mock.patch.object(window, "GAMING", [str(gaming), "can-run"]), mock.patch.object(window.support, "ready", READY):
                self.w.come(f"open={place}")
                self.assertIn("<b>This game. It needs Windows.", said())
                self.assertEqual(self.pills(), ["See how to play it", "Inspect this file"])
                # Gaming shows the ways to play it. Whoever wants to try it here anyway sees in the hub how that goes.
                started.clear()
                self.pill("See how to play it").click()
                self.until(lambda: started, 30)
                self.assertEqual((started[0][1][-5:], self.page.tab), (["open", "--key", window.windows_file.key(place), "--with-folder", str(place)], "Hub"))

    def test_a_program_downloaded_for_linux(self):
        """An AppImage, a package and things for other systems: what the store says and offers, and what the buttons start."""
        place = pathlib.Path(home.name) / "Downloads"
        place.mkdir(exist_ok=True)
        app, started = b"\x7fELF\2\1\1\0AI\2".ljust(18, b"\0") + b"\x3e\0" + bytes(100), []

        def come(name, data):
            (place / name).write_bytes(data)
            self.w.come(f"open={place / name}")
            return self.page.words
        with mock.patch.object(window.QProcess, "startDetached", lambda *words: started.append(words) or (True, 123)), \
                mock.patch.object(window, "PACKAGE", ["/usr/bin/env", sys.executable, str(FAKE), "package"]):
            said = come("GIMP-3.0-x86_64.AppImage", app)
            self.assertIn("keeps it up to date", said)
            self.assertEqual((list(self.cards()), self.pills()), (["GIMP"], ["Install", "Run it", "Run it with your files", "Inspect this file"]))
            self.shot("appimage")
            mine = window.for_linux.key_of(str(place / "GIMP-3.0-x86_64.AppImage"))
            self.pill("Run it").click()   # the hub says what happens from here on, as it does for what is picked there
            self.assertEqual((self.page.tab, self.page.rows["linux", mine].name, self.page.rows["linux", mine].words), ("Hub", "GIMP-3.0", "Getting ready."))
            come("GIMP-3.0-x86_64.AppImage", app)
            self.pill("Run it with your files").click()
            self.assertEqual([s[1][-5:] for s in started], [["open", "--key", mine, how, str(place / "GIMP-3.0-x86_64.AppImage")] for how in ("--apart", "--with-my-files")])
            self.assertEqual((self.page.tab, self.w.notice.words), ("Hub", ""))
            said = come("Unheard_1.0.AppImage", app)
            self.assertNotIn("up to date", said)
            self.assertEqual(self.cards(), {})
            for name, data, words in (("gimp.rpm", b"\xed\xab\xee\xdb", "Fedora"), ("Gimp.apk", b"PK\3\4", "Android")):
                self.assertIn(words, come(name, data))
                self.assertEqual((list(self.cards()), self.pills()), (["GIMP"], ["Install", "Inspect this file"]))
            ref = "[Flatpak Ref]\nName=a.Music\nUrl=https://{}/repo/\n"
            come("music.flatpakref", ref.format("dl.flathub.org").encode())
            self.assertEqual(list(self.cards()), ["Music"])
            self.assertIn("comes from evil.example", come("music.flatpakref", ref.format("evil.example").encode()))
            self.assertEqual(self.cards(), {})
            self.assertIn("damaged", come("x.deb", b"!<arch>\ndebian-binary   "))
            self.assertEqual(self.pills(), ["Inspect this file"])
            with mock.patch.object(window.linux_file, "package", lambda path: {"package": "good<b>tool", "version": "1.0"}):
                self.assertIn("installs good<b>tool 1.0", come("x.deb", b"!<arch>\ndebian-binary   "))
                self.shot("deb")
                with mock.patch.object(window.for_linux, "remember") as remember:
                    self.pill("Install this file").click()
                    self.wait()
                    remember.assert_called_with("good-tool")
                self.assertEqual(self.log()[-1], f"package {place / 'x.deb'} {window.for_linux.key_of(place / 'x.deb')}")
        # They are among the user's apps, and can be removed there.
        mine = window.for_linux.App("a" * 24)
        mine.place.mkdir(parents=True)
        mine.save(worked=True, name="Good App")
        with mock.patch.object(window.for_linux, "packages", lambda: {"good-tool": None}), \
                mock.patch.object(window, "LINUX", [sys.executable, str(FAKE), "linux"]):
            type(self.w).read_installed(self.w)
            self.w.show_tab("Updates")
            self.w.open_app(self.cards()["good-tool"].item)
            self.w.toggle_about()
            self.assertIn("From a package file", self.words())
            self.w.start_removing(self.w.item, self.w.item.offers[0])
            self.wait()
            self.assertEqual(self.log()[-1], "root remove good-tool")
            self.w.show_tab("Updates")
            self.w.open_app(self.cards()["Good App"].item)
            self.assertIn("Remove", self.pills())
            self.w.start_removing(self.w.item, self.w.item.offers[0])
            self.wait()
            self.assertEqual(self.log()[-1], f"linux remove {mine.key}")

    def test_lights_need_the_system_too(self):
        """An app for lights gets its access with the install, and loses it when it goes."""
        self.type("openrgb")
        item = self.cards()["OpenRGB"].item
        self.w.install(item, item.offers[0])
        self.until(lambda: "ready" in self.w.notice.words)
        self.w.start_removing(item, item.offers[0])
        self.until(lambda: "removed" in self.w.notice.words)
        self.assertEqual(self.log(), ["flathub install app/org.openrgb.OpenRGB/x86_64/stable", "devices allow org.openrgb.OpenRGB",
                                      "flathub remove app/org.openrgb.OpenRGB/x86_64/stable", "devices forbid org.openrgb.OpenRGB"])

    def test_lights_without_the_password(self):
        with mock.patch.object(window, "DEVICES", ["/bin/false"]):
            self.type("openrgb")
            item = self.cards()["OpenRGB"].item
            self.w.install(item, item.offers[0])
            self.until(lambda: "can't reach your devices yet" in self.w.notice.words)

    # The hub: someone picks a program, and the store does the rest.

    def program(self, name, data=PROGRAM):
        """A program in the user's folder: the least that counts as one, and no two alike."""
        place = pathlib.Path(home.name) / name
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(data + name.encode())
        return str(place)

    @contextlib.contextmanager
    def hub(self, started, *slow):
        """Stand-ins for what runs programs. What would start is written into the list. slow: getting Windows support takes three seconds."""
        fake = [sys.executable, str(FAKE)]
        with mock.patch.object(window, "WINDOWS", [*fake, "windows", *slow]), mock.patch.object(window, "LINUX", [*fake, "linux"]), \
                mock.patch.object(window, "GAMING", ["/nowhere"]), mock.patch.object(window.QProcess, "startDetached", lambda *words: started.append(words) or (True, 123)):
            yield

    def known(self, side, key, **known):
        """An app that is here already, with what is known about it. It goes when the test is over."""
        app = (window.for_windows if side == "windows" else window.for_linux).App(key)
        app.place.mkdir(parents=True, exist_ok=True)
        app.save(**known)
        self.addCleanup(shutil.rmtree, app.place, True)
        return app

    def rows(self):
        return self.page.findChildren(hub.Row)

    def pick(self, path):
        """Pick a file or a folder in the hub, and wait until the hub has read it."""
        self.w.pick(path)
        self.until(lambda: not self.w.looking, 30)

    def test_hub_reports_a_launcher_that_never_started(self):
        path = self.program("Hub/Downloads/ZonaSetup64[WMgsQ].exe")
        key = window.windows_file.key(path)
        with self.hub([]), mock.patch.object(window.support, "ready", READY), mock.patch.object(
                window.QProcess, "startDetached", side_effect=[(False, 0), (True, 123)]) as launch:
            self.w.hub_run("windows", key, "Zona", ["open", "--key", key, path])
            self.assertNotIn(("windows", key), self.w.picked)
            self.assertEqual(self.w.notice.words, "Zona could not start")
            self.w.notice.pill.click()
            self.assertIn(("windows", key), self.w.picked)
            self.assertEqual(launch.call_count, 2)
            self.assertEqual(launch.call_args.args[1][-4:], ["open", "--key", key, path])

    def test_hub_starts_what_is_picked(self):
        """A program that is picked starts without a question, after Windows support if that is missing, and its line says what its start says."""
        key, started = window.windows_file.key, []
        with self.hub(started, "add", "slowshort"):
            one, two = self.program("Hub/One/Thing.exe"), self.program("Hub/Two/Other.exe")
            self.pick(one)
            self.pick(two)
            row = self.page.rows["windows", key(one)]
            self.assertEqual((self.page.tab, row.name, row.words), ("Hub", "Thing", "Getting Windows support, 113 MB. This is needed only once."))
            self.assertEqual(self.pills()[:4], ["Choose a file", "Choose a folder", "Stop", "Stop"])
            self.until(lambda: self.page.rows["windows", key(two)].part == .1)   # as far as the store's download is
            self.assertEqual((self.w.notice.words, started), ("", []))
            row.pills[0].click()   # one that is stopped while it waits never starts
            self.assertEqual(list(self.page.rows), [("windows", key(two))])
            self.until(lambda: started)
            pause(300)
            self.assertEqual((self.log(), [words[1][-4:] for words in started]), (["windows add slowshort add"], [["open", "--key", key(two), two]]))
            self.assertEqual(self.page.rows["windows", key(two)].words, "Getting ready.")
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            self.w.picked.clear()
            started.clear()
            three = self.program("Hub/Three/Third.exe")
            (pathlib.Path(three).parent / "Third_Data").mkdir()   # what it needs beside it comes along
            self.pick(three)
            self.assertEqual((self.log()[1:], started[0][1][-5:]), ([], ["open", "--key", key(three), "--with-folder", three]))
            row = self.page.rows["windows", key(three)]
            self.assertEqual((row.name, row.words, row.part), ("Third", "Getting ready.", None))
            note = progress.Progress("windows", key(three), "Third")
            note.say("proton", part=.5)
            self.w.hub_refresh()
            self.assertEqual((row.words, row.part), ("Getting Proton, 599 MB. This is needed only once.", .5))
            note.say("again", way="Proton")
            self.w.hub_refresh()
            self.assertEqual((row.words, row.part), ("It did not run in Wine. Trying it with Proton.", None))
            self.assertIs(self.page.rows["windows", key(three)], row)   # the page stands still while only words change
            note.end()
            self.w.hub_refresh()
            self.assertEqual((self.page.rows, self.w.picked, self.pills()), ({}, {}, ["Choose a file", "Choose a folder"]))
            # What ran before opens as it did. What an installer has added opens itself, and not the installer once more.
            app = self.known("windows", key(three), worked=True, name="Third", folder=str(pathlib.Path(three).parent))
            started.clear()
            self.pick(three)
            self.assertEqual(started[0][1][-4:], ["open", "--key", key(three), three])
            app.save(programs=[{"name": "Good <b>App</b>", "path": "x.lnk"}], product=window.windows_file.product(three))
            started.clear()
            self.pick(three)
            self.assertEqual((started[0][1][-3:], self.page.rows["windows", app.key].name), (["start", app.key, "0"], "Good <b>App</b>"))
            # A newer installer of it could be anything with that name, and would get all that the app keeps. So it is not started by itself.
            newer = self.program("Hub/Three/Third-Setup-2.0.exe")
            started.clear()
            self.pick(newer)
            self.assertEqual((started, self.page.installer, self.pills()[:2]), ([], newer, ["Update Good <b>App</b>", "Install it separately"]))
            self.assertIn("only update with a file from its makers", self.page.words)
            self.w.show_tab("Hub")
            # A program for Linux in one file runs apart from the user's files, until the user said otherwise.
            tool = self.program("Hub/Tool-x86_64.AppImage", APPIMAGE)
            mine = window.for_linux.key_of(tool)
            started.clear()
            self.pick(tool)
            self.assertEqual((started[0][1][-5:], self.page.rows["linux", mine].name), (["open", "--key", mine, "--apart", tool], "Tool"))
            self.known("linux", mine, worked=True, name="Tool", everything=True)
            started.clear()
            self.pick(tool)
            self.assertEqual(started[0][1][-5:], ["open", "--key", mine, "--with-my-files", tool])

    def test_hub_asks_where_someone_has_to_decide(self):
        """What the store has itself, what is protected against cheating, and what is no program: the hub starts none of it by itself."""
        started = []
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            self.pick(self.program("Hub/ChatSetup-x64.exe"))   # the store has this app
            self.assertEqual((self.page.tab, list(self.cards()), started), ("search", ["Chat"], []))
            self.assertIn("Run the Windows version", self.pills())
            self.pick(self.program("Hub/GIMP-3.0-x86_64.AppImage", APPIMAGE))
            self.assertEqual((self.page.tab, list(self.cards()), started), ("search", ["GIMP"], []))
            alone = self.program("Downloads/Thing.exe")   # it needs what lies beside it, among all kinds of files
            (pathlib.Path(alone).parent / "Thing_Data").mkdir()
            self.pick(alone)
            self.assertIn("Move both into a folder of their own first", self.page.words)
            self.pick(self.program("Hub/tool.deb", b"!<arch>\ndebian-binary   "))   # a package wants the password
            self.assertEqual((self.page.tab, started), ("search", []))
            gaming = pathlib.Path(home.name) / "gaming"
            gaming.write_text("#!/bin/sh\necho '{\"answer\": \"no\", \"title\": \"This game\", \"text\": \"It needs Windows.\"}'\n")
            gaming.chmod(0o755)
            with mock.patch.object(window, "GAMING", [str(gaming), "can-run"]):
                self.pick(self.program("Hub/Shooter/Shooter.exe"))
                self.assertEqual((self.pills(), started), (["See how to play it", "Inspect this file"], []))
            self.pick(self.program("Hub/zzbroken.exe", b"Not Found"))   # a download that came to nothing: named so, and nothing to run
            self.assertEqual((self.page.tab, self.pills(), started), ("search", ["Inspect this file"], []))
            self.assertIn("This file is damaged. Download it again.", self.words())
            notes = self.program("Hub/notes.txt", b"words")
            self.w.show_tab("Hub")
            self.pick(notes)
            self.assertEqual((self.page.tab, self.w.notice.words, self.w.notice.pill.text(), started), ("Hub", "This is not a program", "Open it", []))
            self.w.notice.pill.click()
            self.assertEqual(started, [("/usr/bin/valcon-open", [notes])])
            # A client's program opens in that client's workspace, and nowhere else.
            client = pathlib.Path(home.name) / "engagements/acme"
            (client / "work").mkdir(parents=True)
            (client / "scope.toml").write_text("")
            started.clear()
            self.pick(self.program("engagements/acme/work/Thing.exe"))
            self.assertEqual((started, self.w.notice.words), ([("/usr/bin/valcon-client", [str(client)])], "It belongs to the client acme"))

    def test_hub_shows_what_did_not_run(self):
        """What a start said when it came to nothing stays until the program runs, or the user has it forgotten."""
        key, started = window.windows_file.key, []
        file = self.program("Hub/Bad/Faulty.exe")
        bad = self.known("windows", key(file), name="Faulty <b>thing</b>", failed={
            **progress.failed("Faulty <b>thing</b> did not start", "It needs msvcp140.dll, which is not here.", file), "time": 1000})
        old = self.known("linux", "b" * 24, name="Tool", worked=True, failed={
            **progress.failed(window.for_linux.CANT, "The file has changed.\x1b[31m Open it again.", "/nowhere/tool"), "time": 2000})
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            self.w.come("hub")
            self.assertEqual([(row.name, row.words, [pill.text() for pill in row.pills]) for row in self.rows()], [
                ("Tool", "This program can't run here. The file has changed. [31m Open it again.", ["Forget"]),   # the newest first
                ("Faulty <b>thing</b> did not start", "It needs msvcp140.dll, which is not here.", ["Try again", "Forget"])])
            self.rows()[1].pills[0].click()
            self.until(lambda: started)
            self.assertEqual(started[0][1][-4:], ["open", "--key", key(file), file])
            started.clear()
            saw = str(pathlib.Path(file).parents[1])   # one that saw more than itself sees it again
            bad.save(failed={**bad.known["failed"], "folder": saw})
            self.w.picked.clear()
            self.w.redraw_hub()
            self.rows()[1].pills[0].click()
            self.until(lambda: started)
            self.assertEqual(started[0][1][-6:], ["open", "--key", key(file), "--from", saw, file])
            # This time it runs. One program has one line: what was said the last time makes room as soon as the start is seen, and goes when the program is open.
            note = progress.Progress("windows", bad.key, "Faulty thing")
            self.addCleanup(note.end)
            note.say("starting", way="Wine")
            self.w.hub_refresh()
            self.assertEqual([row.name for row in self.rows()], ["Faulty thing", "Tool"])
            kept = bad.known.pop("failed")
            bad.save()
            note.say("open", way="Wine")
            self.w.hub_refresh()
            self.assertEqual([(row.name, row.words) for row in self.rows()], [("Faulty thing", "Open."), ("Tool", "This program can't run here. The file has changed. [31m Open it again.")])
            bad.save(failed=kept)
            note.end()
            self.w.hub_refresh()
            self.assertEqual([row.name for row in self.rows()], ["Tool", "Faulty <b>thing</b> did not start"])
        real = lambda name: [sys.executable, "-I", f"/usr/bin/{name}"]
        with mock.patch.object(window, "WINDOWS", real("valcon-windows")), mock.patch.object(window, "LINUX", real("valcon-linux-app")):
            self.w.picked.clear()
            self.w.show_tab("Hub")
            self.rows()[1].pills[1].click()   # what never ran goes with all that it left
            self.until(lambda: len(self.rows()) == 1)
            self.assertFalse(bad.place.exists())
            self.rows()[0].pills[0].click()   # what ran before only loses the words
            self.until(lambda: not self.rows())
            self.assertEqual(window.for_linux.App(old.key).known, {"name": "Tool", "worked": True})

    def test_quiet_setup_requires_an_explicit_choice(self):
        path = self.program("Hub/Example.msi", window.windows_file.MSI + bytes(128))
        with self.hub([]), mock.patch.object(window.support, "ready", READY), mock.patch.object(self.w, "hub_run") as run:
            self.w.open_installer(path)
            run.assert_not_called()
            self.pill("Install quietly").click()
            self.assertEqual(run.call_args.args[-1], ("open", "--key", window.windows_file.key(path), "--quiet-msi", path))

    def test_linux_copy_intercepts_windows_installer(self):
        path = self.program("Hub/ChatSetup64.exe")
        key = window.windows_file.key(path)
        self.w.installed = {("flathub", "app/a.Chat/x86_64/stable")}
        with self.hub([]), mock.patch.object(self.w, "hub_launch") as launch:
            self.w.hub_run("windows", key, "Chat", ["open", "--key", key, path])
            launch.assert_not_called()
            self.assertIn("Linux version", self.page.words)
            self.pill("Open existing").click()
            self.assertEqual(self.launched, ["app/a.Chat/x86_64/stable"])
            self.pill("Manage").click()
            self.assertEqual(self.w.chosen(self.w.item)["source"], "flathub")
            self.assertFalse(self.w.sure)
            self.assertEqual(self.log(), [])

    def test_waiting_windows_installer_rechecks_newly_installed_linux_copy(self):
        path = self.program("Hub/ChatSetup64.exe")
        key = window.windows_file.key(path)
        words = ["open", "--key", key, path]
        started = []
        with self.hub(started), mock.patch.object(window.support, "ready", return_value=None), mock.patch.object(self.w, "start"):
            self.w.hub_run("windows", key, "Chat", words)
            self.assertEqual(self.w.picked["windows", key]["waits"], words)
            self.assertEqual(started, [])
            self.w.installed = {("flathub", "app/a.Chat/x86_64/stable")}
            job = window.Job([], "windows")
            job.answer = {"done": True}
            self.w.hub_supported(job)
            self.assertEqual(started, [])
            self.assertNotIn(("windows", key), self.w.picked)
            self.assertIn("Linux version", self.page.words)

    def test_cross_platform_pending_file_launch_prevents_second_copy(self):
        linux = self.program("Hub/Chat.AppImage", APPIMAGE)
        windows = self.program("Hub/ChatSetup64.exe")
        first, second = "a" * 24, window.windows_file.key(windows)
        started = []
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            self.w.hub_run("linux", first, "Chat", ["open", "--key", first, "--apart", linux])
            self.assertEqual(self.w.picked["linux", first]["candidate"], linux)
            self.w.hub_run("windows", second, "Chat", ["open", "--key", second, "--with-folder", windows])
            self.assertEqual(len(started), 1)
            self.assertNotIn(("windows", second), self.w.picked)
            self.assertIn("Linux app is starting", self.w.notice.words)
            self.w.picked.clear()
            self.w.hub_run("windows", second, "Chat", ["open", "--key", second, "--with-folder", windows])
            self.assertEqual(self.w.picked["windows", second]["candidate"], windows)
            self.assertNotIn("setup", self.w.picked["windows", second])
            with mock.patch.object(self.w, "start") as job:
                self.w.install_package("/tmp/chat.deb", "chat", "b" * 24)
                job.assert_not_called()
                self.assertIn("Windows app is starting", self.w.notice.words)

    def test_windows_copy_intercepts_package_and_store(self):
        key = "b" * 24
        self.known("windows", key, name="Chat", worked=True, programs=[{"name": "Chat", "path": "Chat.lnk"}])
        with mock.patch.object(window.support, "ready", READY):
            self.w.windows = self.w.for_windows()
        self.w.installed = {("windows", key)}
        with mock.patch.object(self.w, "start") as start:
            self.w.install_package("/tmp/chat.deb", "chat", "a" * 24)
            self.assertIn("Windows version", self.page.words)
            self.pill("Open existing").click()
            self.assertEqual(self.launched, [key])
            self.pill("Manage").click()
            with mock.patch.object(self.w, "open_installer") as review:
                removed = window.Job([], "remove", self.w.item, self.w.item.offers[0])
                removed.answer = {"done": True}
                with mock.patch.object(self.w, "look_for_updates"):
                    self.w.changed(removed)
                review.assert_not_called()
                self.w.notice.pill.click()
                review.assert_called_once_with("/tmp/chat.deb")
            item = self.w.items(self.w.catalog.by_keys(["chat"]))[0]
            self.w.install(item, item.offers[0])
            self.assertIn("Windows version", self.page.words)
            self.assertIsNone(self.w.existing_copy("package", "chat-canary", {"chatcanary"}))
            start.assert_not_called()

    def test_stalled_setup_switches_only_after_stop_and_consent(self):
        path = self.program("Hub/Downloads/ZonaSetup64[WMgsQ].exe")
        key, started = window.windows_file.key(path), []
        with self.hub(started), mock.patch.object(window.support, "ready", READY), mock.patch.object(self.w, "hub_ask") as ask:
            self.w.hub_run("windows", key, "Zona", ["open", "--key", key, path])
            with progress.Progress("windows", key, "Zona") as note:
                note.say("installer", way="Wine")
                self.assertIsNone(self.w.setup_retry("windows", key, progress.running()[0]))
                with mock.patch.object(hub, "SLOW_SETUP", -1):
                    self.w.hub_refresh()
                    self.assertIn("No window", self.page.rows["windows", key].words)
                    self.w.stop_start("windows", key)
                    self.assertEqual(ask.call_args.args[:2], ("windows", ["stop", key]))
            ask.call_args.args[2](0)
            self.assertEqual(len(started), 1)
            self.assertEqual(self.w.notice.pill.text(), "Try Proton")
            self.w.notice.pill.click()
            self.assertEqual(len(started), 2)
            self.assertEqual(started[-1][1][-6:], ["open", "--with", "proton", "--key", key, path])

    def test_hub_stops_a_start(self):
        """Stop ends a start, whatever it is doing, and its line goes with it."""
        code = ("import sys, time\nsys.path.insert(0, sys.argv[1])\nfrom valcon_apps import progress\nprogress.unwind_on_stop()\n"
                "with progress.Progress('linux', 'c' * 24, 'Sleeper') as steps:\n    steps.say('unpacking')\n    time.sleep(60)\n")
        command = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()), "valcon-linux-app")   # called as the command that starts such programs is
        command.write_text(code)
        sleeper = subprocess.Popen([sys.executable, "-I", str(command), sys.path[0]])
        self.addCleanup(lambda: (sleeper.kill(), sleeper.wait()))
        with mock.patch.object(window, "LINUX", [sys.executable, "-I", "/usr/bin/valcon-linux-app"]):
            self.w.show_tab("Hub")
            self.assertTrue(self.w.hub_timer.isActive())
            self.until(lambda: ("linux", "c" * 24) in self.page.rows)   # the hub sees it by itself
            row = self.page.rows["linux", "c" * 24]
            self.assertEqual((row.name, row.words), ("Sleeper", "Unpacking it. This is needed only once."))
            row.pills[0].click()
            self.assertEqual((row.pills[0].text(), row.pills[0].isEnabled()), ("Stopping", False))
            self.until(lambda: sleeper.poll() is not None)
            self.until(lambda: not self.page.rows)
            self.assertEqual(self.w.notice.words, "")
        self.w.show_tab("Discover")
        self.assertFalse(self.w.hub_timer.isActive())   # it only looks while it is in front

    def test_hub_stops_one_program_at_a_time(self):
        """When the line of the first one goes, the next one's button lies under the mouse. The second half of a double click is not meant for it."""
        first, second = (progress.Progress("windows", letter * 24, name) for letter, name in (("c", "First"), ("d", "Second")))
        for note in (first, second):
            self.addCleanup(note.end)
            note.say("open", way="Wine")
        with mock.patch.object(self.w, "hub_ask") as ask:
            self.w.show_tab("Hub")
            self.assertEqual([row.name for row in self.page.rows.values()], ["First", "Second"])
            first.end()
            self.w.hub_refresh()
            (stop,), = (row.pills for row in self.page.rows.values())
            stop.setAttribute(Qt.WidgetAttribute.WA_UnderMouse)
            stop.click()
            ask.assert_not_called()
            self.until(lambda: not stop.fresh, 5)
            stop.click()
            self.assertEqual(ask.call_args[0][:2], ("windows", ["stop", "d" * 24]))

    def test_the_ring_is_for_the_keyboard(self):
        """It shows where the Tab key has brought the keyboard. A click with the mouse on a button that goes away puts it nowhere else."""
        self.w.activateWindow()
        self.until(self.w.isActiveWindow)
        ringed = lambda: [b.text() or b.accessibleName() for b in self.w.findChildren(look.Pressed) if b.ringed()]
        with mock.patch.object(self.w, "hub_ask"):   # it goes on stopping
            self.w.picked["windows", "k" * 24] = {"name": "Thing", "when": time.monotonic(), "wall": time.time(), "seen": False, "waits": None}
            self.w.show_tab("Hub")
            stop = self.page.rows["windows", "k" * 24].pills[0]
            press_mouse(stop)
            self.assertEqual((stop.text(), stop.isEnabled(), ringed(), app.focusWidget()), ("Stopping", False, [], self.page))
            self.w.picked.clear()
        self.w.notice.say("Ready", "", "Open it", lambda: self.w.notice.leave())
        press_mouse(self.w.notice.pill)
        self.assertEqual((self.w.notice.isHidden(), ringed()), (True, []))
        choose = self.pill("Choose a file")
        choose.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertEqual(ringed(), ["Choose a file"])
        choose.hide()   # who uses the keyboard sees where it went
        self.assertEqual(len(ringed()), 1)

    def test_hub_takes_a_folder(self):
        """The folder of a game: its one program starts, and the helpers beside it don't count. Of several programs the user says which."""
        key, started = window.windows_file.key, []
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            game = self.program("Hub/Game/Thing.exe")
            folder = pathlib.Path(game).parent
            for helper in ("UnityCrashHandler64.exe", "unins000.exe", "redist/vc_redist.x64.exe", "readme.txt"):
                self.program(f"Hub/Game/{helper}")
            os.symlink(folder.parent, folder / "link")   # no link is followed
            self.pick(str(folder))
            self.assertEqual([words[1][-6:] for words in started], [["open", "--key", key(game), "--from", str(folder), game]])
            editor = self.program("Hub/Game/Editor.exe")
            started.clear()
            self.pick(str(folder))
            self.assertEqual((self.page.tab, [(row.name, [pill.text() for pill in row.pills]) for row in self.rows()], started),
                             ("choice", [("Editor.exe", ["Open"]), ("Thing.exe", ["Open"])], []))
            self.rows()[0].pills[0].click()
            self.until(lambda: started)
            self.assertEqual((self.page.tab, [words[1][-6:] for words in started]), ("Hub", [["open", "--key", key(editor), "--from", str(folder), editor]]))
            for folder, *others in (("Good Thing 1.2", "Good Thing server.exe", "Good Thing32.exe"), ("Pack/good_thing-v3", "config.exe")):   # one is called like its folder
                thing = self.program(f"Hub/{folder}/GoodThing.exe")
                for other in others:
                    self.program(f"Hub/{folder}/{other}")
                started.clear()
                place = pathlib.Path(home.name) / "Hub" / folder.split("/")[0]
                self.pick(str(place))
                self.assertEqual([words[1][-6:] for words in started], [["open", "--key", key(thing), "--from", str(place), thing]])
            deep = self.program("Hub/Deep/bin/x64/Thing.exe")   # as far as this, and no further
            self.program("Hub/Deep/bin/x64/more/Other.exe")
            started.clear()
            place = str(pathlib.Path(home.name) / "Hub/Deep")
            self.pick(place)
            whole = ["open", "--key", key(deep), "--from", place, deep]   # it sees all of the folder that was picked: its data can lie anywhere in there
            self.assertEqual([words[1][-6:] for words in started], [whole])
            # The last time it ran alone and lacked something, which may lie in the folder. If it lacks that with the folder too, the store says what helps.
            app = self.known("windows", key(deep), missing="engine.dll", failed=progress.failed("Thing did not start", "It needs engine.dll, which is not here.", deep))
            started.clear()
            self.pick(place)
            self.assertEqual([words[1][-6:] for words in started], [whole])
            app.save(failed={**app.known["failed"], "folder": place})
            started.clear()
            self.pick(place)
            self.assertEqual((self.page.tab, started), ("search", []))
            self.assertIn("it sees only your folders “Deep”, where it can't change anything, and “Windows”", self.page.words)
            self.assertEqual(self.pills(), ["Run it", "Inspect this file"])
            self.pill("Run it").click()
            self.assertEqual([words[1][-6:] for words in started], [whole])
            app.save(missing="", worked=True, folder=str(pathlib.Path(deep).parent))   # it ran, but saw less
            for pick, order in ((place, whole), (deep, ["open", "--key", key(deep), deep])):   # picked alone it opens as the last time, which the command knows
                started.clear()
                self.pick(pick)
                self.assertEqual([words[1][-len(order):] for words in started], [order])
            # Where all kinds of files lie, an installer is as likely as a program, and the nearest one is no better than the others.
            downloads = pathlib.Path(home.name) / "Downloads"
            shutil.rmtree(downloads, ignore_errors=True)
            setup, other = self.program("Downloads/Paint-Setup.exe"), self.program("Downloads/One/Other.exe")
            started.clear()
            self.pick(str(downloads))
            self.assertEqual((self.page.tab, [row.name for row in self.rows()], started), ("choice", ["Paint-Setup.exe", "Other.exe"], []))
            self.rows()[1].pills[0].click()
            self.until(lambda: started)
            self.assertEqual([words[1][-6:] for words in started], [["open", "--key", key(other), "--from", str(downloads / "One"), other]])   # it sees its part of that
            os.unlink(other)
            started.clear()
            self.pick(str(downloads))
            self.assertEqual([words[1][-4:] for words in started], [["open", "--key", key(setup), setup]])
            self.program("Hub/Only/unins000.exe")   # a folder with nothing but a helper: then that is what was meant
            self.program("Hub/Empty/readme.txt")
            started.clear()
            self.pick(str(pathlib.Path(home.name) / "Hub/Only"))
            self.pick(str(pathlib.Path(home.name) / "Hub/Empty"))
            self.assertEqual((len(started), self.w.notice.words), (1, "No program in this folder"))

    def packed(self, name, *programs, data=PROGRAM):
        """A .zip in the user's folder with these programs, and something that is none."""
        place = pathlib.Path(home.name) / name
        place.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(place, "w") as new:
            new.writestr("Thing/readme.txt", "words")
            for program in programs:
                new.writestr(program, data + program.encode())
        return str(place)

    def test_hub_unpacks_an_archive(self):
        """An archive is unpacked beside itself, and then it is as if that folder had been picked. The second time it is there already."""
        key, started = window.windows_file.key, []

        def ran(folder, program):
            self.until(lambda: started)
            path = f"{folder}/{program}"
            self.assertEqual([words[1][-6:] for words in started], [["open", "--key", key(path), "--from", folder, path]])
            started.clear()
            self.w.picked.clear()
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            game = self.packed("Hub/Packed/Thing 1.2.zip", "Thing/Thing.exe", "Thing/UnityCrashHandler64.exe")
            folder = game.removesuffix(".zip")
            self.w.show_tab("Discover")
            self.w.pick(game)
            self.w.pick(game)   # a second click meanwhile
            self.until(lambda: self.w.job)
            row = self.page.rows["archive", game]
            self.assertEqual((self.page.tab, row.name, row.words, row.part, [pill.text() for pill in row.pills], self.w.queue), ("Hub", "Thing 1.2.zip", "Unpacking it.", 0, ["Stop"], []))
            ran(folder, "Thing/Thing.exe")
            self.assertEqual((self.w.notice.words, self.w.notice.more), ("“Thing 1.2” is unpacked", "Its files are in “Packed”. The archive isn't needed any more."))
            self.assertEqual([side for side, _key in self.page.rows], ["windows"])
            self.w.notice.leave()
            self.w.pick(game)
            ran(folder, "Thing/Thing.exe")
            self.assertEqual((self.w.notice.words, sorted(os.listdir(pathlib.Path(game).parent))), ("", ["Thing 1.2", "Thing 1.2.zip"]))
            deep = self.packed("Hub/Packed/Deep.zip", "Thing/a/b/c/Deep.exe")   # an archive has its folders inside another one
            self.w.pick(deep)
            ran(deep.removesuffix(".zip"), "Thing/a/b/c/Deep.exe")
            self.w.pick(self.packed("Hub/Packed/Both.zip", "One.exe", "Two.exe"))
            self.until(lambda: self.page.tab == "choice")
            self.assertEqual(([row.name for row in self.rows()], started), (["One.exe", "Two.exe"], []))
            self.w.pick(self.packed("Hub/Packed/Old.zip", "OLD.EXE", data=b"MZ" + bytes(100)))   # nothing in it can run here, and the store knows what can
            self.until(lambda: self.page.tab == "search")
            self.assertIn("It is made for DOS.", self.page.words)
            for name, programs, words in (("Photos", (), "No program in this archive"), ("Broken", ("Thing/Thing.exe",), "It can't be unpacked")):
                path = self.packed(f"Hub/Packed/{name}.zip", *programs)
                if name == "Broken":
                    pathlib.Path(path).write_bytes(pathlib.Path(path).read_bytes()[:150])
                self.w.pick(path)
                self.until(lambda: self.w.notice.words == words)
                self.assertEqual((self.page.tab, self.page.rows, self.w.notice.pill.text(), started), ("Hub", {}, "Open it", []))
                self.w.notice.pill.click()   # with the app for archives, which shows what is in it
                self.assertEqual((started, self.w.notice.words), ([("/usr/bin/valcon-open", [path])], ""))
                started.clear()
            client = pathlib.Path(home.name) / "engagements/pack"
            (client / "work").mkdir(parents=True)
            (client / "scope.toml").write_text("")
            self.pick(self.packed("engagements/pack/work/Thing.zip", "Thing.exe"))   # a client's archive is not touched here
            self.assertEqual((started, os.listdir(client / "work")), ([("/usr/bin/valcon-client", [str(client)])], ["Thing.zip"]))

    def test_hub_unpacks_one_archive_at_a_time(self):
        """An archive waits for what the store is doing. It can be stopped, and a window that was closed comes back for it."""
        key, started = window.windows_file.key, []
        slow = [sys.executable, str(FAKE), "archive", "unpack", "slow"]
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            one, two = self.packed("Hub/Turn/One.zip", "One.exe"), self.packed("Hub/Turn/Two.zip", "Two.exe")
            with mock.patch.object(window, "UNPACK", slow):
                self.pick(one)
            self.pick(two)
            self.until(lambda: self.page.rows["archive", one].part == .1)
            self.assertEqual([(row.name, row.words, row.part) for row in self.rows()], [("One.zip", "Unpacking it.", .1), ("Two.zip", "It waits until the store has finished something else.", None)])
            self.page.rows["archive", two].pills[0].click()   # one that waits just goes
            self.assertEqual((list(self.page.rows), self.w.queue), ([("archive", one)], []))
            self.page.rows["archive", one].pills[0].click()
            self.assertEqual(self.page.rows["archive", one].pills[0].text(), "Stopping")
            self.until(lambda: not self.w.job)
            pause(100)
            self.assertEqual((self.page.rows, self.w.notice.words, started), ({}, "", []))
            self.w.pick(two)
            self.until(lambda: self.w.job)
            self.w.close()
            self.assertFalse(self.w.isVisible())
            self.until(lambda: started)
            path = two.removesuffix(".zip") + "/Two.exe"
            self.assertEqual((self.w.isVisible(), self.w.leaving, self.page.tab, started[0][1][-1]), (True, False, "Hub", path))
            self.assertEqual([side for side, _key in self.page.rows], ["windows"])
            self.assertIn(("windows", key(path)), self.page.rows)

    def test_hub_reads_a_file_apart_from_the_window(self):
        """All of a picked file is read before it starts. The window does not wait for that: it says that it is looking, and the user can drop it."""
        import hashlib
        key, started, go, read = window.windows_file.key, [], threading.Event(), []
        digest, of_file = hashlib.file_digest, window.for_windows.of_file

        def counted(file, *how):
            read.append(threading.current_thread() is threading.main_thread())
            return digest(file, *how)

        def slow(path, *how, **more):
            if threading.current_thread() is not threading.main_thread():
                go.wait(30)
            return of_file(path, *how, **more)
        with self.hub(started), mock.patch.object(window.support, "ready", READY), mock.patch.object(hashlib, "file_digest", counted):
            small = self.program("Hub/Read/Small.exe")
            self.w.show_tab("Discover")
            self.pick(small)
            self.assertEqual((read, started[0][1][-4:], self.page.tab), ([False], ["open", "--key", key(small), small], "Hub"))   # read once, and not by the window
            self.assertEqual([row.words for row in self.rows()], ["Getting ready."])   # a file that is read at once has no line about that
            started.clear()
            with mock.patch.object(window.for_windows, "of_file", slow):
                large = self.program("Hub/Read/Large.exe")
                self.w.show_tab("Discover")
                before = threading.active_count()
                self.w.pick(large)
                self.w.pick(large)   # a second click while it is being read
                self.assertEqual((list(self.w.looking), threading.active_count() - before, started), ([large], 1, []))
                self.until(lambda: self.page.tab == "Hub" and ("file", large) in self.page.rows)   # after a moment the hub says so
                row = self.page.rows["file", large]
                self.assertEqual((row.name, row.words, [pill.text() for pill in row.pills]), ("Large.exe", "Looking at it.", ["Stop"]))
                row.pills[0].click()
                self.assertEqual((self.w.looking, ("file", large) in self.page.rows), ({}, False))
                go.set()
                pause(300)
                self.assertEqual((started, self.page.tab), ([], "Hub"))   # what was dropped does not start when its reading ends
                self.pick(large)
                self.assertEqual([words[1][-4:] for words in started], [["open", "--key", key(large), large]])

    def test_hub_takes_a_drop(self):
        """A file that is dropped anywhere on the window is picked. Several at once are not."""
        from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl
        from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
        key, started, held = window.windows_file.key, [], []

        def dragged(kind, *paths):
            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(path) for path in paths]) if paths else data.setText("words")
            held.append(data)
            at = QPoint(60, 300) if kind is QDragEnterEvent else QPointF(60, 300)
            return kind(at, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            one, two = self.program("Hub/One/Thing.exe"), self.program("Hub/Two/Other.exe")
            self.w.show_tab("Hub")
            enter = dragged(QDragEnterEvent, one)
            self.w.dragEnterEvent(enter)
            self.assertTrue(enter.isAccepted() and self.page.drop.over)
            self.w.dragLeaveEvent(QDragLeaveEvent())
            self.assertFalse(self.page.drop.over)
            words = dragged(QDragEnterEvent)
            self.w.dragEnterEvent(words)
            self.assertFalse(words.isAccepted() or self.page.drop.over)
            self.w.show_tab("Discover")   # from any page
            self.w.dropEvent(dragged(QDropEvent, one))
            self.until(lambda: started)
            self.assertEqual((self.page.tab, started[0][1][-4:]), ("Hub", ["open", "--key", key(one), one]))
            started.clear()
            self.w.dropEvent(dragged(QDropEvent, one, two))
            pause(100)
            self.assertEqual((started, self.w.notice.words), ([], "One at a time"))

    def test_hub_fits_and_rests(self):
        """Its lines keep their buttons inside at every size, and nothing is painted while nothing changes."""
        key, started = window.windows_file.key, []
        file = self.program("Hub/Size/Faulty.exe")
        self.known("windows", key(file), name="Faulty", failed=progress.failed("Faulty did not start", "It needs msvcp140.dll, which is not here. " * 3, file))
        mine = self.known("windows", "d" * 24, name="Mine", worked=True, alone=True)
        note = progress.Progress("windows", mine.key, "Mine \u202e\x1b[31m" + "long " * 40)
        note.say("proton", part=.3)
        self.addCleanup(note.end)
        with self.hub(started), mock.patch.object(window.support, "ready", READY):
            type(self.w).read_installed(self.w)
            self.w.show_tab("Hub")
            self.assertEqual(("Mine" in self.cards(), "Windows support" in self.cards(), len(self.rows())), (True, False, 2))   # what runs them is no program of the user's
            self.assertFalse([c for row in self.rows() for c in row.name + row.words if not c.isprintable()])
            for w, h in ((620, 480), (900, 700), (1920, 1080), (1130, 800)):
                self.w.resize(look.px(w), look.px(h))
                pause(60)
                for row in self.rows():
                    self.assertTrue(all(row.rect().contains(pill.geometry()) for pill in row.pills), (w, h, row.name))
                    self.assertGreater(row.room, look.px(62 + 120), (w, h, row.name))   # and its words have room
                for pill in (self.page.drop.file, self.page.drop.folder):
                    self.assertTrue(self.page.drop.rect().contains(pill.geometry()), (w, h, pill.text()))
            painted = []

            def quiet():
                painted.clear()
                pause(1300)   # the hub looks once a second
                return not painted
            with mock.patch.object(look, "brush", lambda widget: painted.append(widget) or QPainter(widget)):
                self.until(quiet, 15)
            self.shot("hub")


class TestPictures(unittest.TestCase):
    def test_addresses(self):
        ok = pictures.ALLOWED.fullmatch
        self.assertTrue(ok("https://dl.flathub.org/media/org/kde/krita/a1/screenshots/image-1_1248x677@1.png"))
        for url in ("http://dl.flathub.org/media/x.png", "https://dl.flathub.org.evil.example/media/x.png", "https://evil.example/media/x.png",
                    "file:///etc/passwd", "https://dl.flathub.org@evil.example/media/x", "https://dl.flathub.org/repo/x", "https://dl.flathub.org/media/x\n"):
            self.assertFalse(ok(url), url)
            with self.assertRaises(ValueError):
                pictures.fetch(url)


if __name__ == "__main__":
    passed = unittest.main(exit=False).result.wasSuccessful()
    home.cleanup()
    sys.stdout.flush()
    os._exit(not passed)  # as ui.start() does it: Python and Qt can crash when they take each other apart
