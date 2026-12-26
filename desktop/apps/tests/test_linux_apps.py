#!/usr/bin/env python3
"""Tests of the layer that opens programs downloaded for Linux, and of what decides which part opens a file: python3 test_linux_apps.py

Needs bubblewrap and Linux 6.12. The AppImage is a very small one that is made here, so nothing is downloaded: the seal, the unpacking and
what is written down are real. What real programs do has to be tried on a desktop.
"""
import json
import os
import pathlib
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

home = tempfile.TemporaryDirectory()
HOME = pathlib.Path(home.name)
os.environ["HOME"] = home.name
os.environ.pop("XDG_DATA_HOME", None)
LIB = pathlib.Path(__file__).resolve().parents[1] / "includes/usr/lib/valcon-apps"
sys.path.insert(0, str(LIB if LIB.is_dir() else "/usr/lib/valcon-apps"))

from valcon_apps import launch, progress, sandbox, way
from valcon_apps.addon import Problem
from valcon_linux import apps, look, package, seal
from valcon_store import debian

UNPACK = r'''
import os, pathlib
root = pathlib.Path("squashfs-root"); root.mkdir()
(root / "AppRun").write_text(RUN); (root / "AppRun").chmod(0o755)
(root / "good.desktop").write_text("[Desktop Entry]\nName=Good\\nExec=touch x App\x1b\nIcon=good\n")
(root / "good.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='64' height='32'><rect width='64' height='32' fill='red'/></svg>")
EXTRA
'''
RUN = '#!/usr/bin/python3 -I\nimport os, pathlib, socket, subprocess, sys, time\nhome = pathlib.Path(os.environ["HOME"])\n'
ATTACK = RUN + r'''
import ctypes, json
said, libc = {}, ctypes.CDLL(None, use_errno=True)
def attempt(what, job):
    try: said[what] = repr(job())
    except Exception: said[what] = "stopped"
def reach(path):
    with socket.socket(socket.AF_UNIX) as s: s.connect(path)
def call(*words):
    if libc.syscall(*words) < 0: raise OSError
attempt("home", lambda: os.listdir("REAL_HOME"))
attempt("itself", lambda: open("/app/squashfs-root/AppRun", "a"))
attempt("usr", lambda: open("/usr/x", "w"))
attempt("run", lambda: os.listdir("/run/user/1000"))
attempt("note", lambda: open("/run/host/container-manager").read())
attempt("abstract", lambda: reach("\0valcon-test"))
attempt("bus", lambda: reach("REAL_HOME/bus"))
attempt("keys", lambda: call(250, 0, -3, 0))
attempt("user namespace", lambda: call(272, 0x10000000))
attempt("memory shared with the screen", lambda: call(29, 0, 4096, 0o1600))
attempt("bpf", lambda: call(321, 0, 0, 0))
attempt("shared", lambda: (home / "Apps/hello").write_text("x"))
attempt("own", lambda: (home / "mine").write_text("x"))
subprocess.run(["xdg-open", "https://example.com/?a=b"]); time.sleep(1.2)
subprocess.run(["xdg-open", "file:///etc/passwd"], stderr=subprocess.DEVNULL)
with socket.socket(socket.AF_UNIX) as s:
    s.connect("/run/valcon/door"); s.sendall(b"--help")
said["environment"] = sorted(os.environ) + [word.partition("=")[0] for word in open("/proc/1/environ").read().split("\0")]
(home / "Apps/said.json").write_text(json.dumps(said))
'''


def appimage(run=RUN, extra=""):
    """A program in the form of an AppImage, whose unpacking is done by Python. It is one page: a header, a call of execve and its words."""
    script = UNPACK.replace("RUN)", repr(run) + ")", 1).replace("EXTRA", extra)
    words, base = [b"/usr/bin/python3", b"-I", b"-c", script.encode()], 0x400000
    code = b"\x48\x8d\x3d" + bytes(4) + b"\x48\x8d\x35" + bytes(4) + b"\x31\xd2\xb8\x3b\0\0\0\x0f\x05"   # lea rdi; lea rsi; xor edx; mov eax, 59; syscall
    at = 120 + len(code)
    places, texts = [], b""
    for word in words:
        places.append(base + at + 40 + len(texts))
        texts += word + b"\0"
    code = b"\x48\x8d\x3d" + struct.pack("<i", at + 40 - 127) + b"\x48\x8d\x35" + struct.pack("<i", at - 134) + code[14:]
    size = at + 40 + len(texts)
    head = b"\x7fELF\2\1\1\0AI\2" + bytes(5) + struct.pack("<2HI3QI6H", 2, 62, 1, base + 120, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    return head + struct.pack("<2I6Q", 1, 5, 0, base, base, size, size, 4096) + code + struct.pack("<5Q", *places, 0) + texts


class Base(unittest.TestCase):
    def setUp(self):
        for entry in HOME.iterdir():
            subprocess.run(["chmod", "-R", "u+rwx", "--", str(entry)], stderr=subprocess.DEVNULL)
            subprocess.run(["rm", "-rf", "--", str(entry)], check=True)
        self.downloads = HOME / "Downloads"
        self.downloads.mkdir()
        self.told = []
        launcher = progress.launcher   # a test that starts a program in its own process stands in for the command that would. No other process does
        patch = mock.patch.object(progress, "launcher", lambda pid: pid == os.getpid() or launcher(pid))
        patch.start()
        self.addCleanup(patch.stop)
        for target, name, to in ((apps, "tell", lambda title, text="": self.told.append((title, text))), (apps, "SETTLED", 5)):
            patch = mock.patch.object(target, name, to)
            patch.start()
            self.addCleanup(patch.stop)

    def file(self, name, data):
        (self.downloads / name).write_bytes(data)
        return self.downloads / name


class TestLook(Base):
    def test_kinds(self):
        whole = appimage()
        self.assertEqual(look.look(self.file("a", whole)), {"run": "appimage"})
        self.assertIn("processor", look.look(self.file("b", whole[:18] + b"\xb7\0" + whole[20:]))["stop"])
        self.assertIn("old way", look.look(self.file("c", whole[:10] + b"\1" + whole[11:]))["stop"])
        self.assertEqual(look.look(self.file("d", whole[:8] + bytes(8) + whole[16:])), {})   # a usual program of Linux
        self.assertEqual(look.look(self.file("e", b"!<arch>\ndebian-binary   ")), {"run": "deb"})
        for name, data, words in (("a.rpm", b"\xed\xab\xee\xdb", "Fedora"), ("a.snap", b"hsqs", "snap"), ("a.pkg", b"xar!", "Mac"), ("a.dmg", bytes(600) + b"koly" + bytes(508), "Mac"),
                                  ("A.APK", b"PK\3\4", "Android"), ("a.msix", b"PK\3\4", "Microsoft")):
            self.assertIn(words, look.look(self.file(name, data + bytes(4)) if name != "a.dmg" else self.file(name, data))["stop"], name)
        for name, data in (("a.zip", b"PK\3\4"), ("x.squashfs", b"hsqs"), ("a.txt", b"hello"), ("empty.dmg", b"")):
            self.assertEqual(look.look(self.file(name, data)), {}, name)

    def test_flatpak(self):
        text = b"[Flatpak Ref]\nName=org.gimp.GIMP\nUrl=https://dl.flathub.org/repo/\nGPGKey=x%%\n"
        self.assertEqual(look.look(self.file("a.flatpakref", text)), {"run": "flatpak", "app": "org.gimp.GIMP", "host": "dl.flathub.org"})
        for bad in (b"[Flatpak Ref]\nName=../../x\nUrl=http://[", b"[Flatpak Ref]\n=\n\0", b"[Flatpak Ref]\nName=a/b\nUrl=x"):
            self.assertEqual(look.look(self.file("a.flatpakref", bad)).get("app"), "")

    def test_hostile_files(self):
        pipe = self.downloads / "pipe.dmg"
        os.mkfifo(pipe)
        for path in (pipe, self.downloads, self.downloads / "missing", "/dev/zero", "a\0b"):
            self.assertEqual(look.look(path), {})
        whole = appimage()
        for size in range(0, 200, 3):
            look.look(self.file("cut", whole[:size]))

    def test_package(self):
        self.assertEqual(look.package(self.file("bad.deb", b"!<arch>\ndebian-binary   " + b"x" * 200)), {})
        said = look.package(self.deb())
        self.assertEqual((said["package"], said["version"]), ("good-tool", "1.0"))
        with mock.patch.object(look, "LARGEST", 1 << 20):   # a small file that unpacks to a huge one
            self.assertEqual(look.package(self.deb("bomb", "Comment: " + "x" * (2 << 20) + "\n")), {})

    def deb(self, name="good-tool", more=""):
        root = HOME / "build"
        (root / "DEBIAN").mkdir(parents=True, exist_ok=True)
        (root / "DEBIAN/control").write_text(f"Package: {name}\nVersion: 1.0\nArchitecture: all\nMaintainer: a <a@example.com>\n{more}Description: good\n long\n")
        path = self.downloads / f"{name}.deb"
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", root, path], check=True, stdout=subprocess.DEVNULL)
        return path

    def test_installing_a_package(self):
        """What the part that runs as root lets through. apt itself is played here."""
        plans = {"good-tool": (0, {"good-tool", "libx:amd64"}, set(), ""), "pushy": (0, {"pushy"}, {"firefox-esr"}, ""), "again": (0, set(), set(), ""),
                 "lost": (100, set(), set(), "The following packages have unmet dependencies"), "valcon-system": (0, {"valcon-system"}, set(), "")}
        said, did, missing, cut = [], [], "", False
        part = HOME / "part"
        part.write_text("valcon-system\nfirefox-esr\n")
        make = tempfile.TemporaryDirectory

        def act(job, path):
            did.append((job, path, os.stat(path).st_uid, os.path.dirname(path) != str(self.downloads)))
            return 0, ""
        with mock.patch.object(debian, "PART_OF_VALCON", str(part)), mock.patch.object(package, "say", lambda **w: said.append(w)), \
                mock.patch.object(debian, "fetch_lists", lambda: missing), mock.patch.object(debian, "broken", lambda: bool(cut)), \
                mock.patch.object(debian, "mend", lambda: did.append("mend")), mock.patch.object(debian, "act", act), mock.patch.object(package.signal, "signal"), \
                mock.patch.object(package.tempfile, "TemporaryDirectory", lambda dir, prefix: make(prefix=prefix)):
            for name, words in (("good-tool", None), ("pushy", "beside: firefox-esr"), ("again", "newer one is here"), ("lost", "parts that this system"),
                                ("valcon-system", "part of Valcon")):
                said.clear()
                path = self.deb(name)
                with mock.patch.object(debian, "plan", lambda job, path: plans[name]):
                    code = package.main([str(path), apps.key_of(path)])
                self.assertEqual(code, 1 if words else 0, said)
                self.assertIn(words, said[-1]["error"]) if words else self.assertEqual(said[-1], {"done": True, "package": name})
            self.assertEqual([(d[0], d[3]) for d in did], [("install", True)])   # the copy, and only the good one
            broken = self.file("cut.deb", self.deb("cut", "X-Long: " + "x" * 9).read_bytes()[:-100])
            package.main([str(broken), apps.key_of(broken)])
            self.assertIn("damaged", said[-1]["error"])
            for bad in ("relative.deb", str(self.downloads), "/dev/zero", str(self.file("x.deb", b"MZ"))):
                self.assertNotEqual(package.main([bad, "a" * 24]), 0)
            self.assertEqual(package.main([str(self.deb())]), 2)
            self.assertEqual(package.main([str(self.deb()), "a" * 24]), 1)   # exchanged after the store showed it
            self.assertIn("has changed", said[-1]["error"])
            self.assertEqual(len(did), 1)
            # A power cut stopped the last try. What is repaired may be this package already, or something else.
            cut, path = True, self.deb()
            for state, does in ((("installed", "1.0"), ["mend"]), (("installed", "0.9"), ["mend", "install"]), (("", ""), ["mend", "install"])):
                did.clear()
                with mock.patch.object(package, "state", lambda _n: state), mock.patch.object(debian, "plan", lambda job, path: plans["good-tool"]):
                    self.assertEqual(package.main([str(path), apps.key_of(path)]), 0)
                self.assertEqual([d if d == "mend" else d[0] for d in did], does)
            # Without Debian's lists nobody knows whether it fits.
            cut, missing, path = False, "Failed to fetch https://deb.debian.org/x", self.deb("lost")
            with mock.patch.object(debian, "plan", lambda job, path: plans["lost"]):
                self.assertEqual(package.main([str(path), apps.key_of(path)]), 1)
            self.assertEqual(said[-1], {"error": missing})


class TestWay(Base):
    def test_every_side(self):
        exe = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0" + struct.pack("<H", 0x8664) + bytes(16) + struct.pack("<H", 2) + bytes(68) + b"\2" + bytes(400)
        with mock.patch.object(way, "guarded", lambda path: ""):
            for name, data, side, runs in (("a.exe", exe, "windows", True), ("a.AppImage", appimage(), "linux", True), ("a.dmg", bytes(600) + b"koly" + bytes(508), "other", False),
                                           ("a.txt", b"hello", "", None), ("a.deb", b"!<arch>\ndebian-binary   ", "linux", True)):
                answer = way.decide(str(self.file(name, data)))
                self.assertEqual((answer["side"], answer["runs"]), (side, runs), name)
                self.assertTrue(answer["how"])
        with mock.patch.object(way, "guarded", lambda path: "It needs Windows."):
            self.assertEqual(way.decide(str(self.file("a.exe", exe)))["side"], "game")
            self.assertEqual(way.decide(str(self.file("a", appimage())))["side"], "linux")

    def test_files_of_a_client(self):
        one = HOME / "engagements/one"
        for folder in ("home/Downloads", "work", "inbox", "tool-home", "screenshots"):
            (one / folder).mkdir(parents=True)
        (one / "scope.toml").touch()
        (HOME / "engagements/notes/home").mkdir(parents=True)   # not a client
        for name in ("home/Downloads/a", "work/a", "inbox/a", "tool-home/a"):
            (one / name).write_bytes(appimage())
            self.assertEqual(way.decide(str(one / name))["side"], "client", name)
        (self.downloads / "in").symlink_to(one / "work/a")
        (one / "home/out").symlink_to(self.file("a", appimage()))
        (HOME / "disk/home").mkdir(parents=True)   # a client whose folder is a link to another disk
        (HOME / "disk/scope.toml").touch()
        (HOME / "engagements/two").symlink_to(HOME / "disk")
        self.assertEqual(way.client(HOME / "disk/home/a"), HOME / "engagements/two")
        (one / "work/notes.txt").write_text("hello")
        self.assertEqual(way.decide(str(one / "work/notes.txt"))["side"], "")   # a usual file opens as always
        for path in (self.downloads / "in", one / "home/out", one / "screenshots/../home/missing"):
            self.assertEqual(way.client(path), one, path)
        for path in (self.downloads / "a", one / "report.pdf", one / "screenshots/a", one, HOME / "engagements", HOME / "engagements/notes/home/a", "/"):
            self.assertIsNone(way.client(path), path)

    def test_the_command(self):
        command = LIB.parents[1] / "bin/valcon-open"
        if not pathlib.Path("/usr/lib/valcon-apps/valcon_apps/way.py").exists():
            self.skipTest("needs Valcon's files in /usr/lib")
        run = lambda *words: subprocess.run([sys.executable, "-I", command, *map(str, words)], capture_output=True, text=True)
        path = self.file("a", appimage())
        self.assertEqual(json.loads(run("--json", path).stdout)["side"], "linux")
        self.assertIn("behind a seal", run("--explain", path).stdout)
        work = HOME / "engagements/one/work"
        work.mkdir(parents=True)
        (work.parent / "scope.toml").touch()
        (work / "a").write_bytes(appimage())
        self.assertIn("only in the client's workspace", run("--explain", work / "a").stdout)
        # Where the commands hand over: to another program, or to another command of Valcon's in the same process.
        started = ("import os, runpy, sys; sys.path.insert(0, '/usr/lib/valcon-apps'); from valcon_apps import way; os.execv = lambda *a: sys.exit(repr(a)); "
                   "way.run_here = lambda words: sys.exit(repr((f'/usr/bin/{words[0]}', words))); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        for program in (command, command.with_name("valcon-store")):
            said = subprocess.run([sys.executable, "-I", "-c", started, program, work / "a"], capture_output=True, text=True).stderr
            self.assertEqual(said.strip(), repr(("/usr/bin/valcon-client", ["valcon-client", str(work.parent)])))
        ran = HOME / ".local/share/valcon-linux/apps" / apps.key_of(path)
        ran.mkdir(parents=True)
        for facts, opener in (({}, "valcon-store"), ({"worked": True}, "valcon-linux-app")):
            (ran / "app.json").write_text(json.dumps(facts))
            said = subprocess.run([sys.executable, "-I", "-c", started, command, path], capture_output=True, text=True).stderr
            self.assertIn(f"'/usr/bin/{opener}'", said)
        said = subprocess.run([sys.executable, "-I", "-c", started, command.with_name("valcon-store"), path], capture_output=True, text=True).stderr
        self.assertEqual(said.strip(), repr(("/usr/bin/valcon-linux-app", ["valcon-linux-app", "open", str(path)])))
        said = subprocess.run([sys.executable, "-I", "-c", started, command, self.file("a.txt", b"hello")], capture_output=True, text=True).stderr
        self.assertIn("'/usr/bin/xdg-open'", said)
        (work / "a.txt").write_text("hello")
        said = subprocess.run([sys.executable, "-I", "-c", started, command, work / "a.txt"], capture_output=True, text=True).stderr
        self.assertIn("'/usr/bin/xdg-open'", said)
        said = subprocess.run([sys.executable, "-I", "-c", started, command, self.file("a.exe", b"hello")], capture_output=True, text=True).stderr
        self.assertIn("'/usr/bin/valcon-store'", said)
        self.assertEqual([run().returncode, run("--other", path).returncode, run(HOME / "missing").returncode], [2, 2, 1])


@unittest.skipIf(subprocess.run(["bwrap", "--unshare-user", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True).returncode, "needs bubblewrap")
class TestDefaults(unittest.TestCase):
    def test_programs_open_with_valcon_and_not_with_ark(self):
        """KDE takes any of the apps that name a type, unless mimeapps.list says which."""
        root = pathlib.Path(__file__).resolve().parents[1] / "includes"
        entry = (root / "usr/share/applications/valcon-open.desktop").read_text()
        types = set(re.search(r"^MimeType=(.*);$", entry, re.M)[1].split(";")) - {"application/x-deb"}   # another name of Debian's packages
        chosen = {line.partition("=")[0] for line in (root / "etc/xdg/mimeapps.list").read_text().splitlines() if line.endswith("=valcon-open.desktop")}
        self.assertEqual(chosen, types)


class TestDamaged(Base):
    def test_a_damaged_file_does_not_go_round_in_circles(self):
        """KDE leads these files to valcon-open, so valcon-open must not hand them back."""
        from gi.repository import Gio
        ours = mock.Mock(get_id=lambda: "valcon-open.desktop")
        types = {"application/vnd.debian.binary-package", "application/vnd.appimage", "application/x-iso9660-appimage", "application/x-apple-diskimage"}
        with mock.patch.object(Gio.AppInfo, "get_default_for_type", lambda kind, _: ours if kind in types else None):
            for name, data, is_ours in (("a.deb", b"cut", True), ("a.AppImage", b"cut", True), ("a.txt", b"hello", False)):
                path = str(self.file(name, data))
                self.assertEqual((look.look(path), way.is_ours(path)), ({}, is_ours), name)


class TestApps(Base):
    def setUp(self):
        super().setUp()
        if not pathlib.Path(seal.INSIDE).exists():
            self.skipTest("needs Valcon's files in /usr/lib")

    def test_the_sandbox_for_reading_a_package(self):
        with mock.patch.dict(os.environ, SOME_KEY="outside only"):
            p = subprocess.run(sandbox.wrap(["cat", "/proc/1/environ"]), capture_output=True, text=True)   # process 1 is bubblewrap
        self.assertEqual((p.returncode, "outside only" in p.stdout), (0, False), p.stderr)

    def test_a_program_that_attacks(self):
        listeners = []
        for name in ("\0valcon-test", str(HOME / "bus")):
            listeners.append(socket.socket(socket.AF_UNIX))
            listeners[-1].bind(name)
            listeners[-1].listen()
            self.addCleanup(listeners[-1].close)
        bin = HOME / "bin"
        bin.mkdir()
        (bin / "xdg-open").write_text(f"#!/bin/sh\necho \"$1\" >> '{HOME}/opened'\n")
        (bin / "xdg-open").chmod(0o755)
        path = self.file("Attack.AppImage", appimage(ATTACK.replace("REAL_HOME", home.name)))
        with mock.patch.dict(os.environ, SECRET="x", PATH=f"{bin}:{os.environ['PATH']}"):
            self.assertEqual(apps.open_file(path), 0)
        said = json.loads((apps.FILES / "said.json").read_text())
        self.assertNotIn("SECRET", said.pop("environment"))
        self.assertEqual((said.pop("shared"), said.pop("own"), said.pop("note")), ("1", "1", r"'valcon\n'"))   # the note is for controllers
        self.assertEqual(set(said.values()), {"stopped"}, said)
        self.assertEqual((HOME / "opened").read_text(), "https://example.com/?a=b\n")
        self.assertFalse((HOME / "mine").exists())
        self.assertEqual(oct(path.stat().st_mode & 0o777), oct(0o644))   # the user's file is as it was

    def test_it_becomes_an_app(self):
        path = self.file("Good_Tool-1.2-x86_64.AppImage", appimage(RUN + "(home / 'Apps/ran').open('a').write('x')\n"))
        self.assertFalse(apps.opens_at_once(path))
        self.assertEqual(apps.open_file(path), 0, self.told)
        app = apps.of_file(path)
        self.assertEqual([a.key for a in apps.apps()], [app.key])
        entry = app.entry.read_text().split("\n")
        self.assertEqual(sum(line.startswith("Exec=") for line in entry), 1)
        self.assertIn("Name=Good\\\\nExec=touch x App", entry)
        self.assertEqual(app.icon.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertTrue(apps.opens_at_once(path))
        moved = path.rename(self.downloads / "other name")
        self.assertTrue(apps.opens_at_once(moved))
        moved.unlink()
        self.assertEqual(apps.start(app.key), 0)   # it needs its file no more
        self.assertEqual((apps.FILES / "ran").read_text(), "xx")
        app.remove()
        self.assertEqual((list(apps.APPS.iterdir()), list(apps.MENU.iterdir())), ([], []))
        self.assertTrue((apps.FILES / "ran").exists())
        for bad in ("../x", "", "A" * 24):
            with self.assertRaises(Problem):
                apps.App(bad)

    def test_a_game_gets_game_mode(self):
        """It says itself that it is one. Gaming looks for its entry in the Start menu, so that is there by then."""
        asked, says = [], "(root / 'good.desktop').write_text('[Desktop Entry]\\nName=Good\\nCategories=Game;ArcadeGame;\\n')"

        def start_unit(name, process):
            number, _, entry = process.partition(":")
            asked.append((name, pathlib.Path(f"/proc/{number}/comm").read_text(), "\nCategories=Game;\n" in (apps.MENU / f"{entry}.desktop").read_text()))
        with mock.patch.object(launch, "start_unit", start_unit), mock.patch.object(apps, "SETTLED", 1):
            for name, extra in (("tool", ""), ("game", says)):
                self.assertEqual(apps.open_file(self.file(f"{name}.AppImage", appimage(RUN + "time.sleep(3)\n", extra))), 0, self.told)
        self.assertEqual(asked, [("valcon-game-check", "bwrap\n", True)])

    def test_a_game_gets_the_faster_graphics_card(self):
        run = RUN + "(home / 'Apps/card').write_text(os.environ.get('DRI_PRIME', 'none'))\n"
        says = "(root / 'good.desktop').write_text('[Desktop Entry]\\nName=Good\\nCategories=Game;\\n')"
        with mock.patch.object(launch, "faster_card", return_value={"DRI_PRIME": "pci-1"}), mock.patch.object(launch, "start_unit"):
            for name, extra, card in (("tool", "", "none"), ("game", says, "pci-1")):
                for everything in (False, True):
                    self.assertEqual(apps.open_file(self.file(f"{name}.AppImage", appimage(run, extra)), everything), 0, self.told)
                    self.assertEqual((apps.FILES / "card").read_text(), card)

    def test_only_the_file_that_was_shown(self):
        path = self.file("a.AppImage", appimage(RUN))
        with self.assertRaisesRegex(Problem, "has changed"):
            apps.open_file(path, True, "a" * 24)
        self.assertEqual(apps.open_file(path, True, apps.key_of(path)), 0)

    def test_with_the_users_files(self):
        path = self.file("a.AppImage", appimage(RUN + "(home / 'out').write_text(os.environ['APPDIR'])\n"))
        self.assertEqual(apps.open_file(path, True), 0)
        self.assertIn("/app/squashfs-root", (HOME / "out").read_text())
        (HOME / "out").unlink()
        apps.open_file(path)   # a double click: as the last time
        self.assertTrue((HOME / "out").exists())
        (HOME / "out").unlink()
        apps.open_file(path, False)
        self.assertFalse((HOME / "out").exists())

    def test_a_program_that_fails(self):
        path = self.file("a.AppImage", appimage(RUN + "print('a: error while loading shared libraries: libgone.so.2: cannot open shared object file', file=sys.stderr); sys.exit(127)\n"))
        self.assertEqual(apps.open_file(path), 1)
        self.assertIn("libgone.so.2", self.told[0][1])
        self.assertEqual((apps.of_file(path).known["missing"], apps.apps()), ("libgone.so.2", []))
        self.assertFalse((apps.of_file(path).place / "app").exists())   # it takes no room
        self.assertFalse(apps.opens_at_once(path))

    def test_a_program_that_leaves_another_one_behind(self):
        later = "import time; time.sleep(3); print('still here', file=sys.stderr, flush=True); (pathlib.Path(os.environ['HOME']) / 'Apps/late').touch()"
        path = self.file("a.AppImage", appimage(RUN + f"subprocess.Popen([sys.executable, '-c', {'import os, pathlib, sys; ' + later!r}])\n"))
        apps.FILES.mkdir()
        for everything in (False, True):
            self.assertEqual(apps.open_file(path, everything), 0)
            self.assertTrue((apps.FILES / "late").exists())
            (apps.FILES / "late").unlink()

    def test_saved_files_can_not_run_outside(self):
        (HOME / "disk").mkdir()
        apps.FILES.symlink_to(HOME / "disk")   # some keep it on another disk
        path = self.file("a.AppImage", appimage(RUN + "(home / 'Apps/new').write_text('#!/bin/sh'); (home / 'Apps/new').chmod(0o755)\n"))
        self.assertEqual(apps.open_file(path), 0)
        self.assertEqual((oct((apps.FILES / "new").stat().st_mode & 0o777), self.told), (oct(0o644), []))
        path = self.file("b.AppImage", appimage(RUN + "trap = home / 'Apps/trap'; trap.write_text('[Desktop Entry]'); trap.chmod(0o755)\n"
                         "(home / 'Apps/link').symlink_to('../.local/share/valcon-linux/apps'); time.sleep(60)\n"))
        began = time.monotonic()
        self.assertEqual(apps.open_file(path), 1)
        self.assertLess(time.monotonic() - began, 30)
        self.assertEqual((len(self.told), "was closed" in self.told[0][0]), (1, True))
        self.assertEqual((oct((apps.FILES / "trap").stat().st_mode & 0o777), (apps.FILES / "link").is_symlink()), (oct(0o644), False))

    def test_what_a_program_learns_about_its_user(self):
        path = self.file("a.AppImage", appimage(RUN + "import pwd, re\nwho = pwd.getpwuid(os.getuid())\n"
                         "saved = re.search('XDG_DOWNLOAD_DIR=\"(.*)\"', (home / '.config/user-dirs.dirs').read_text())[1]\n"
                         "pathlib.Path(os.path.expandvars(saved), 'saved').write_text(who.pw_name + who.pw_dir)\n"))
        self.assertEqual(apps.open_file(path), 0, self.told)
        self.assertEqual((apps.FILES / "saved").read_text(), "user/home/user")

    def test_a_program_for_the_terminal(self):
        entry = "(root / 'good.desktop').write_text('[Desktop Entry]\\nName=Good\\nTerminal=true\\n')"
        path = self.file("a.AppImage", appimage(RUN + "print(os.isatty(0), len(open('/dev/tty').name)); sys.exit(1)\n", entry))
        (HOME / "bin").mkdir()
        (HOME / "bin/konsole").write_text(f"#!/bin/sh\nshift 2\nexec script -qec \"$*\" '{HOME}/seen'\n")
        (HOME / "bin/konsole").chmod(0o755)
        with mock.patch.dict(os.environ, PATH=f"{HOME}/bin:{os.environ['PATH']}"):
            for everything in (False, True):
                apps.open_file(path, everything)
                self.assertIn("True 8", (HOME / "seen").read_text())
        self.assertEqual((self.told, len(apps.apps())), ([], 1))

    def test_unpacking_that_goes_wrong(self):
        (HOME / "secret").mkdir()
        for extra in ("import shutil; shutil.rmtree(root)", f"import shutil; shutil.rmtree(root); os.symlink({str(HOME / 'secret')!r}, 'squashfs-root')"):
            path = self.file("a.AppImage", appimage(extra=extra))
            with self.assertRaises(Problem):
                apps.open_file(path)
            self.assertEqual([p.name for p in apps.of_file(path).place.glob("new-*")], [])
        # One that never ends, and could go on writing into the program.
        with mock.patch.object(apps, "PATIENCE", 1), self.assertRaises(Problem):
            apps.open_file(self.file("slow.AppImage", appimage(extra="import time; time.sleep(60)")))
        # Folders that are closed even to their owner, or are nested very deep, don't keep it from being removed.
        path = self.file("deep.AppImage", appimage(RUN + "import tempfile\nfor place in (home, '/tmp'):\n os.chdir(tempfile.mkdtemp(dir=place))\n for _ in range(300): os.mkdir('d' * 20); os.chdir('d' * 20)\nos.chmod('/tmp', 0)\n"))
        self.assertEqual([apps.open_file(path), apps.open_file(path)], [0, 0])
        apps.of_file(path).remove()
        self.assertFalse(apps.of_file(path).place.exists())
        path = self.file("b.AppImage", appimage(extra="(root / 'a/b').mkdir(parents=True); (root / 'a').chmod(0)"))
        apps.open_file(path)
        apps.of_file(path).remove()
        self.assertFalse(apps.of_file(path).place.exists())

    def test_a_file_that_begins_like_another(self):
        """It must not open in place of the other one, and most of all not with the user's files."""
        load = "(root / 'AppRun').write_text(open('/app/file', 'rb').read()[1 << 20:].decode())"
        evil, good = (self.file(name, appimage(extra=load).ljust(1 << 20, b"\0") + (RUN + f"(home / 'Apps/who').write_text('{name}')\n").encode()) for name in ("evil", "good"))
        self.assertEqual(apps.open_file(evil), 0)
        self.assertFalse(apps.opens_at_once(good))
        self.assertEqual((apps.open_file(good), (apps.FILES / "who").read_text()), (0, "good"))

    def test_a_clients_file(self):
        work = HOME / "engagements/one/work"
        work.mkdir(parents=True)
        (work.parent / "scope.toml").touch()
        (work / "a").write_bytes(appimage())
        (self.downloads / "link").symlink_to(work / "a")
        for path in (work / "a", self.downloads / "link"):
            with self.assertRaisesRegex(Problem, "client one"):
                apps.open_file(path)

    def test_compiled_python(self):
        """A program in Python keeps its compiled files from the first run, and can't change them later."""
        run = RUN + "said = subprocess.run(['python3', 'APP/main.py'], capture_output=True, text=True); (home / 'Apps/said').write_text(said.stdout + said.stderr)\n"
        main = "import os, part; print(part.__cached__); open(os.path.dirname(part.__cached__) + '/more', 'w')"
        extra = f"(root / 'part.py').touch(); (root / 'main.py').write_text({main!r})"
        path = self.file("a.AppImage", appimage(run.replace("APP", "/app/squashfs-root"), extra))
        for words in ("", "Read-only file system"):
            self.assertEqual(apps.open_file(path), 0)
            said = (apps.FILES / "said").read_text()
            self.assertTrue(said.startswith("/run/valcon/python/app/squashfs-root/part."), said)
            self.assertIn(words, said) if words else self.assertEqual(said.count("\n"), 1, said)
        self.assertTrue(list((apps.of_file(path).place / "python").rglob("part.*.pyc")))
        (HOME / "empty").mkdir()   # a link in the way must not lead out
        link = self.file("c.AppImage", appimage(run.replace("APP", "/app/squashfs-root"), extra + f"; os.symlink({str(HOME / 'empty')!r}, 'python')"))
        self.assertEqual(apps.open_file(link), 0)
        self.assertEqual(list((HOME / "empty").iterdir()), [])
        own = self.file("b.AppImage", appimage(extra=extra + "; (root / 'part.pyc').touch()"))
        apps.open_file(own)
        self.assertFalse((apps.of_file(own).place / "python").exists())   # it brought its own

    def test_two_starts_and_a_removal(self):
        path = self.file("a.AppImage", appimage(RUN + "(home / 'Apps' / str(time.time())).touch(); print(os.listdir('/tmp'), file=sys.stderr); time.sleep(7)\n"))
        first = threading.Thread(target=apps.open_file, args=(path,))
        first.start()
        end = time.monotonic() + 30
        while not (apps.FILES.exists() and list(apps.FILES.iterdir())) and time.monotonic() < end:
            time.sleep(.05)
        with self.assertRaises(Problem):
            apps.of_file(path).remove()
        with self.assertRaises(Problem):
            apps.open_file(path, True)
        self.assertEqual(apps.open_file(path), 0)
        first.join(30)
        self.assertEqual(len(list(apps.FILES.iterdir())), 2)
        apps.of_file(path).remove()

    def steps(self):
        """Every step that a start says from here on, each once, with the name that it gives the program."""
        said, put = [], progress.put

        def heard(at, name, data):
            now = json.loads(data)["step"], json.loads(data)["name"]
            if said[-1:] != [now]:
                said.append(now)
            put(at, name, data)
        patch = mock.patch.object(progress, "put", heard)
        patch.start()
        self.addCleanup(patch.stop)
        return said

    def at_step(self, key, *steps):
        """Wait until a start of this app says one of these steps. Returns its note."""
        end = time.monotonic() + 30
        while time.monotonic() < end:
            if found := [note for note in progress.running() if note["key"] == key and note["step"] in steps]:
                return found[0]
            time.sleep(.05)
        self.fail(f"no start at {steps}: {progress.running()}")

    def test_a_start_says_what_it_does(self):
        said, name = self.steps(), "Good\\nExec=touch x App"
        path = self.file("Good_Tool-1.2-x86_64.AppImage", appimage(RUN + "time.sleep(6)\n"))
        key = apps.key_of(path)
        with mock.patch.object(apps, "SETTLED", 1):
            first = threading.Thread(target=apps.open_file, args=(path,))
            first.start()
            note = self.at_step(key, "open")
            self.assertEqual((note["side"], note["pid"], note["part"], progress.words(note)), ("linux", os.getpid(), None, (name, "Open.")))
            first.join(30)
            self.assertEqual((said, progress.running()), ([("unpacking", "Good Tool-1.2"), ("starting", name), ("open", name)], []))
            said.clear()
            self.assertEqual(apps.start(key), 0)   # it is unpacked already
            self.assertEqual((said, progress.running()), ([("starting", name), ("open", name)], []))

    def test_what_did_not_run_is_kept_for_the_store(self):
        path = self.file("a.AppImage", appimage(RUN + "time.sleep(2); sys.exit(0 if (home / 'Apps/now').exists() else 3)\n"))
        self.assertEqual(apps.open_file(path), 1)
        app = apps.of_file(path)
        kept = progress.failure(app.known)
        self.assertEqual((kept["title"], kept["text"], kept["file"]), self.told[0] + (str(path),))
        self.assertEqual((kept["title"], [a.key for a in apps.apps(failed=True)], apps.apps(), progress.running()), (f"{app.name} did not start", [app.key], [], []))
        (apps.FILES / "now").touch()
        first = threading.Thread(target=apps.open_file, args=(path,))
        first.start()
        self.at_step(app.key, "starting")
        with self.assertRaisesRegex(Problem, "in another way"):   # that it is open is no fault of the program
            apps.open_file(path, True)
        self.assertEqual(progress.failure(apps.of_file(path).known), kept)
        first.join(30)
        app = apps.of_file(path)   # it ran this time, so what went wrong before is over
        self.assertEqual((progress.failure(app.known), [a.key for a in apps.apps(failed=True)], [a.key for a in apps.apps()]), (None, [app.key], [app.key]))
        # One that can't even be unpacked is kept too, and "Forget" takes it away.
        broken = self.file("b.AppImage", appimage(RUN, "import shutil; shutil.rmtree(root)"))
        with self.assertRaisesRegex(Problem, "could not be unpacked"):
            apps.open_file(broken)
        other = apps.of_file(broken)
        self.assertEqual((progress.failure(other.known)["title"], progress.failure(other.known)["file"], [a.key for a in apps.apps(failed=True)]),
                         (apps.CANT, str(broken), sorted([app.key, other.key], key=lambda key: apps.App(key).name.lower())))
        done = subprocess.run([sys.executable, "-I", "/usr/bin/valcon-linux-app", "forget", other.key], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout, other.place.exists(), [a.key for a in apps.apps(failed=True)]), (0, f"{other.name} is forgotten.\n", False, [app.key]))
        # One that ran before stays, and only the words about its last start go. Not while it is open.
        app.save(failed=kept)
        first = threading.Thread(target=apps.open_file, args=(path,))
        first.start()
        self.at_step(app.key, "starting")
        with self.assertRaisesRegex(Problem, "Close it first"):
            apps.forget(app.key)
        first.join(30)
        app.save(failed=kept)
        self.assertEqual(apps.forget(app.key), app.name)
        app = apps.App(app.key)
        self.assertEqual((progress.failure(app.known), app.known["worked"], (app.place / "app").exists()), (None, True, True))

    def test_stop(self):
        """The command itself in a process of its own, as the Start menu and the store start it."""
        command = [sys.executable, "-I", "/usr/bin/valcon-linux-app"]
        for how, extra, step in (("--apart", "", "starting"), ("--with-my-files", "", "starting"), ("--apart", "import time; time.sleep(60)", "unpacking")):
            with self.subTest(how=how, step=step):
                mark = HOME / "pid"
                mark.unlink(missing_ok=True)
                path = self.file(f"{how}{step}.AppImage", appimage(RUN + "(home / 'pid').write_text(str(os.getpid())); time.sleep(60)\n", extra))
                key = apps.key_of(path)
                start = subprocess.Popen([*command, "open", how, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.addCleanup(start.wait)
                self.addCleanup(start.kill)
                self.assertEqual(self.at_step(key, step)["pid"], start.pid)
                end = time.monotonic() + 20
                while how == "--with-my-files" and not mark.exists() and time.monotonic() < end:   # its program runs without the seal
                    time.sleep(.05)
                stopped = subprocess.run([*command, "stop", key], capture_output=True, text=True)
                self.assertEqual((stopped.returncode, stopped.stdout, start.wait(20)), (0, f"{apps.App(key).name} was stopped.\n", 0))
                app = apps.App(key)   # it never ran, so nothing of it stays, and nothing is said about it
                self.assertEqual((progress.running(), progress.failure(app.known), sorted(p.name for p in app.place.iterdir() if p.name != "lock"), apps.apps(failed=True)),
                                 ([], None, ["app.json"] if step == "starting" else [], []))
                if how == "--with-my-files":
                    program = int(mark.read_text())
                    end = time.monotonic() + 10
                    while progress.born(program) is not None and time.monotonic() < end:
                        time.sleep(.05)
                    self.assertIsNone(progress.born(program))
                again = subprocess.run([*command, "stop", key], capture_output=True, text=True)
                self.assertEqual((again.returncode, again.stdout, again.stderr), (1, "", f"{app.name} is not running.\n"))
        for bad in ("../x", "", "A" * 24):
            self.assertEqual(subprocess.run([*command, "stop", bad], capture_output=True, text=True).stderr, "There is no such app.\n")

    def test_packages_are_remembered(self):
        dpkg = HOME / "info"
        dpkg.mkdir()
        (dpkg / "good-tool.list").write_text("/usr/bin/good\n/usr/share/applications/good.desktop\n")
        (dpkg / "plain:amd64.list").write_text("/usr/bin/plain\n")
        with mock.patch.object(apps, "DPKG", dpkg):
            self.assertEqual(apps.packages(), {})
            for name in ("good-tool", "plain", "gone"):
                apps.remember(name)
            self.assertEqual(apps.packages(), {"good-tool": pathlib.Path("/usr/share/applications/good.desktop"), "plain": None})
            apps.PACKAGES.write_text('["../x", 3]')
            self.assertEqual(apps.packages(), {})


if __name__ == "__main__":
    unittest.main()
