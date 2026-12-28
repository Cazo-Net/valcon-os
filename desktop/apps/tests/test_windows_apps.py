#!/usr/bin/env python3
"""Tests of the layer that runs programs for Windows: python3 test_windows_apps.py

Needs bubblewrap, a display and Linux 6.12. Wine is played by a script here, so nothing is downloaded: the seal, the order of the
tries and what is written down are real. What real programs do has to be tried in a virtual machine.
"""
import ctypes
import errno
import hashlib
import io
import json
import os
import pathlib
import runpy
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
import zlib
from unittest import mock

home = tempfile.TemporaryDirectory()
HOME = pathlib.Path(home.name)
os.environ["HOME"] = home.name
os.environ.pop("XDG_DATA_HOME", None)
LIB = pathlib.Path(__file__).resolve().parents[1] / "includes/usr/lib/valcon-apps"
sys.path.insert(0, str(LIB if LIB.is_dir() else "/usr/lib/valcon-apps"))

from valcon_apps import addon, launch, progress
from valcon_apps.addon import Problem
from valcon_windows import apps, guard, inside, look, seal, support, vulkan

SHOW = r'''
def show(name, number):
    """Open a window, say about it what Wine says, and list it as the desktop does. It is there as long as what this returns."""
    import ctypes
    x, long = ctypes.CDLL("libX11.so.6"), ctypes.c_ulong
    x.XOpenDisplay.restype, x.XInternAtom.restype, x.XDefaultRootWindow.restype, x.XCreateSimpleWindow.restype = ctypes.c_void_p, long, long, long
    screen = ctypes.c_void_p(x.XOpenDisplay(None))
    root, kind, many, rest, listed = x.XDefaultRootWindow(screen), long(), long(), long(), ctypes.POINTER(long)()
    atom = lambda what: long(x.XInternAtom(screen, what, 0))
    x.XGetWindowProperty(screen, long(root), atom(b"_NET_CLIENT_LIST_STACKING"), long(0), long(999), 0, long(0), *map(ctypes.byref, (kind, ctypes.c_int(), many, rest, listed)))
    while (window := x.XCreateSimpleWindow(screen, long(root), 0, 0, 9, 9, 0, long(0), long(0))) in listed[:many.value]:
        pass   # no desktop takes the closed ones off the list here, and one with such a number would not be new
    for of, what, kind, size, add, value in ((window, b"WM_CLASS", 31, 8, 0, f"{name}\0{name}\0".encode()), (window, b"_NET_WM_PID", 6, 32, 0, (long * 1)(number)),
                                             (root, b"_NET_CLIENT_LIST_STACKING", 33, 32, 2, (long * 1)(window))):
        x.XChangeProperty(screen, long(of), atom(what), long(kind), size, add, value, len(value))
    x.XSync(screen, 0)
    return lambda: x.XCloseDisplay(screen)
'''
WINE = r'''#!/usr/bin/python3 -I
"""Plays Wine. What it does depends on the name of the program."""
''' + SHOW + r'''
import os, pathlib, socket, struct, subprocess, sys, time
home, words = pathlib.Path(os.environ["HOME"]), sys.argv[1:]
drive = home / ".wine/drive_c"
if words[:2] == ["reg", "add"]:
    if "Version" in words: (home / "version").write_text(words[-2])
    sys.exit()
if words[:2] == ["reg", "delete"]:
    (home / "version").unlink(missing_ok=True); sys.exit()
if words[0] == "wineconsole":
    words[-1] = words[-1][2:].replace("\\", "/")
if words[0] == "regedit" and "settings" in words[-1]:
    if (home / "Files/order").exists(): (home / "Files/order").open("a").write("settings ")
    sys.exit()
if words[0] == "wineboot":
    (home / "Files/boots").open("a").write("shown " if "DISPLAY" in os.environ else "unseen ")
    if (home / "Files/boot-fail").exists():
        (home / ".wine/broken").write_text("half updated")
        sys.exit(5)
    (home / ".wine/.update-timestamp").write_text("%d\n" % os.stat("/wine/share/wine/wine.inf").st_mtime); sys.exit()
if pathlib.Path(words[0]).name in ("VC_redist.x86.exe", "VC_redist.x64.exe"):
    assert words[1:] == ["/install", "/quiet", "/norestart"]
    assert "DISPLAY" not in os.environ and not (home / "Files/private").exists()
    is64 = "x64" in words[0]
    folder = drive / "windows" / ("system32" if is64 else "syswow64")
    folder.mkdir(parents=True, exist_ok=True)
    dll = bytearray(512); dll[:2] = b"MZ"; struct.pack_into("<I", dll, 60, 128)
    dll[128:132] = b"PE\0\0"; struct.pack_into("<H", dll, 132, 0x8664 if is64 else 0x14c)
    struct.pack_into("<H", dll, 150, 0x2000)
    for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        (folder / name).write_bytes(dll)
    sys.exit()
name = pathlib.Path(words[-1]).name
if "only7" in name:
    sys.exit(0 if (home / "version").exists() and (home / "version").read_text() == "win7" else 1)
if "onlyproton" in name:
    if not os.path.isdir("/wine/lib/wine/i386-unix"): sys.exit(1)
    (home / "Files/proton").write_text(" ".join(os.environ.get(n, "-") for n in ("WINEARCH", "WINEDLLPATH")) + " " + os.readlink(drive / "users/steamuser"))
if "onlywine" in name and os.path.isdir("/wine/lib/wine/i386-unix"):
    (home / "Files/tries").open("a").write("x"); sys.exit(1)
if "needsvc" in name and not os.path.isdir("/wine/lib/wine/i386-unix") and not (drive / "windows/system32/vcruntime140_1.dll").is_file():
    print("0024:err:module:import_dll Library VCRUNTIME140_1.dll (which is needed by L'x.exe') not found", file=sys.stderr); sys.exit(53)
if "needsdx" in name and os.path.isdir("/wine/lib/wine/i386-unix"):
    print("0024:err:module:import_dll Library d3dcompiler_47.dll (which is needed by L'x.exe') not found", file=sys.stderr); sys.exit(53)
if "lonely" in name:
    print("0024:err:module:import_dll Library help.dll (which is needed by L\"Z:\\\\x.exe\") not found", file=sys.stderr); sys.exit(53)
if "made for" in name and not os.path.exists("/dotnet/x64/host/fxr/" + ("8.0.34" if " 8" in name else "10.0.16")):
    print("0024:err:eventlog:ReportEventW L\"https://aka.ms/dotnet-core-applaunch?framework=Microsoft.NETCore.App&framework_version="
          + ("8" if " 8" in name else "9") + ".0.0&arch=x64&rid=win-x64&os=win10\\n\"", file=sys.stderr); sys.exit(131)
if "portable" in name:
    for file in ("Good Portable/Good.exe", "Good Portable/App/larger.exe"):
        (pathlib.Path(words[-1]).parent / file).parent.mkdir(parents=True, exist_ok=True)
        (pathlib.Path(words[-1]).parent / file).write_bytes(bytes(len(file)))
    sys.exit()
if "deep" in name:   # a game whose data lies beside its program's folder. It counts its starts beside itself
    here, said = pathlib.Path(words[-1]).parent, []
    for job in (lambda: (here / "../data/level").read_text(), lambda: (here / "starts").open("a").write("x"), lambda: (here / "starts").read_text()):
        try: said.append(job())
        except OSError: said.append("no")
    (home / "Files/deep").write_text(__import__("json").dumps(said))
if "several" in name:
    (home / "Files/several").write_text(" ".join(sorted(os.listdir(pathlib.Path(words[-1]).parent))))
if "setup" in name or "later" in name:
    menu = drive / "ProgramData/Microsoft/Windows/Start Menu/Programs"
    menu.mkdir(parents=True, exist_ok=True)
    for entry in ("Good App", "Uninstall Good App", "Evil\nExec=touch x\n[Desktop Action a]"):
        (menu / f"{entry}.lnk").write_bytes(b"L\0\0\0" + bytes(72))
    sys.exit()
if "shown" in name and not os.path.exists("/tmp/shown"):   # a second start behind the same seal only tells the first one
    held = __import__("mmap").mmap(os.open(words[-1], os.O_RDONLY), 0, prot=1)   # as Wine holds it
    open("/tmp/shown", "w"); show(name.lower(), os.getpid()); time.sleep(1)
elif "shown" in name:
    sys.exit()
if "quiet" in name:
    sys.exit()
if "crash" in name and "VALCON_ROOM" not in os.environ:
    print("wine: Unhandled page fault on read access to 00122000 at address 7A501581", file=sys.stderr); sys.exit(5)
if "saves" in name:
    (drive / "users/windows/Desktop").mkdir(parents=True, exist_ok=True)
    for place in ("Desktop/picture.png", "Desktop/x.ini", "Desktop/Trip/day 1/photo.png", "Desktop/Tools/a.url"):
        (drive / "users/windows" / place).parent.mkdir(parents=True, exist_ok=True)
        (drive / "users/windows" / place).write_text("x")
if "link." in name:   # not "links.exe": its start has no stand-in for xdg-open, and a real browser would write into the home that the next test empties
    for asked in [subprocess.Popen(["xdg-open", "https://example.com/a?b=1"]) for n in range(20)]: asked.wait()
    print(sorted(os.listdir("/usr/share/fonts")), file=(home / "Files/fonts").open("w"))
if "trap" in name:
    trap = home / "Files/sub/letter.pdf.desktop"
    trap.parent.mkdir(exist_ok=True); trap.write_text("# x\n[Desktop Entry]"); trap.chmod(0o755)
    time.sleep(20)
    (home / "Files/late").touch()
if "tool" in name:
    tool = home / "Files/tool.exe"
    tool.write_text("MZ"); tool.chmod(0o755)
    time.sleep(1)
if "links" in name:
    (home / "Files/photos").symlink_to("../.local/share/valcon-windows/apps")
    (home / "Files/letter").symlink_to("/proc/self/root/etc/passwd")
    (home / "Files/later").symlink_to("/proc/999999999/root/etc/passwd")
    (home / "Files/good").symlink_to("hello")
if "slow" in name:
    time.sleep(4)
if "long" in name:
    time.sleep(60)
if "attack" in name:
    said = {}
    def attempt(what, job):
        try: said[what] = repr(job())
        except Exception as error: said[what] = "stopped"
    def reach(path):
        with socket.socket(socket.AF_UNIX) as s: s.connect(path)
    libc = __import__("ctypes").CDLL(None, use_errno=True)
    def call(*words):
        if libc.syscall(*words) < 0: raise OSError
    out = pathlib.Path(words[-1]).parent
    attempt("home", lambda: os.listdir(words[-1] and "REAL_HOME"))
    attempt("wine", lambda: open("/wine/x", "w"))
    attempt("usr", lambda: open("/usr/x", "w"))
    attempt("own file", lambda: open(words[-1], "a"))
    attempt("run", lambda: sorted(os.listdir("/run")))
    attempt("abstract", lambda: reach("\0valcon-test"))
    attempt("bus", lambda: reach("BUS"))
    attempt("keys", lambda: call(250, 0, -3, 0))
    attempt("user namespace", lambda: call(272, 0x10000000))
    attempt("bpf", lambda: call(321, 0, 0, 0))
    attempt("vsock", lambda: socket.socket(40, 1))
    attempt("beside", lambda: (out / "neighbor.txt").read_text())
    attempt("change", lambda: (out / "neighbor.txt").write_text("changed"))
    attempt("processes", lambda: len([p for p in os.listdir("/proc") if p.isdigit()]) < 12)
    attempt("shared", lambda: (home / "Files/hello").write_text("x"))
    def ask(code):
        try: return __import__("fcntl").ioctl(open("/dev/null"), code, bytes(40))
        except OSError as error: return error.errno
    said["buttons"] = [ask(code) for code in (0x40084504, 0x40284504, 0x80044501)]
    said["environment"] = sorted(os.environ)
    (home / "Files/said.json").write_text(__import__("json").dumps(said))
sys.exit()
'''


def program(machine=0x14C, flags=0x102, subsystem=2, needs=(), more=b"", product=""):
    """A small file in the form of a program for Windows, which does nothing."""
    head = bytearray(b"MZ" + bytes(58) + struct.pack("<I", 64))
    optional = bytearray(224)
    struct.pack_into("<H", optional, 0, 0x10B)
    struct.pack_into("<H", optional, 68, subsystem)
    names = b"".join(name.encode() + b"\0" for name in needs)
    at, table = 0x1000 + 20 * (len(needs) + 1), b""
    for name in needs:
        table += struct.pack("<5I", 1, 0, 0, at, 1)
        at += len(name) + 1
    body = table + bytes(20) + names
    if product:
        body += "ProductName\0".encode("utf-16-le") + product.encode("utf-16-le") + b"\0\0\0\0"
    struct.pack_into("<2I", optional, 104, 0x1000, len(body))
    section = b".rsrc\0\0\0" + struct.pack("<4I", len(body), 0x1000, len(body), 512) + bytes(16)
    data = bytes(head) + b"PE\0\0" + struct.pack("<2H3I2H", machine, 1, 0, 0, 0, 224, flags) + bytes(optional) + section
    return data.ljust(512, b"\0") + body + more


GAME = {"needs": ("KERNEL32.dll", "OPENGL32.dll", "SDL2.dll")}   # what makes a program one


def shortcut(opens):
    """An entry of the Start menu that opens this program."""
    base = opens.encode() + b"\0"
    return b"L\0\0\0".ljust(20, b"\0") + struct.pack("<I", 2) + bytes(52) + struct.pack("<5I", 28 + len(base), 28, 1, 0, 28) + bytes(8) + base


class Base(unittest.TestCase):
    def setUp(self):
        for entry in HOME.iterdir():
            subprocess.run(["rm", "-rf", "--", str(entry)], check=True)
        shutil.rmtree(progress.place(), ignore_errors=True)   # the notes of the starts of the test before
        launcher = progress.launcher   # a test that starts a program in its own process stands in for the command that would. No other process does
        patch = mock.patch.object(progress, "launcher", lambda pid: pid == os.getpid() or launcher(pid))
        patch.start()
        self.addCleanup(patch.stop)
        self.downloads = HOME / "Downloads"
        self.downloads.mkdir()
        self.told = []
        patch = mock.patch.object(apps, "tell", lambda title, text="", icon="": self.told.append((title, text)))
        patch.start()
        self.addCleanup(patch.stop)
        ask = self.with_proton = apps.with_proton   # without it, Proton would be fetched from the network, or a question would wait for an answer
        patch = mock.patch.object(apps, "with_proton", lambda app, lock, title, text: ask(app, lock, title, text) if support.ready(proton=True) else self.told.append((title, text)))
        patch.start()
        self.addCleanup(patch.stop)

    def file(self, name, folder=None, **how):
        path = (folder or self.downloads) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(program(more=name.encode(), **how))
        return path

    def app(self, key="a" * 24, **known):
        app = apps.App(key)
        app.place.mkdir(parents=True)
        app.save(**{"worked": True, "name": "file", **known})
        return app


class TestLook(Base):
    def test_shared_runtime_dependencies_are_exact_names(self):
        for name in ("VCRUNTIME140_1.DLL", "msvcp140_atomic_wait.dll", "msvcr120.dll", "api-ms-win-crt-runtime-l1-1-0.dll"):
            self.assertEqual(look.runtime_dependency(name), "Visual C++")
        for name in ("d3d12core.dll", "d3dcompiler_47.dll", "d3dx9_43.dll", "vulkan-1.dll", "xinput1_3.dll"):
            self.assertEqual(look.runtime_dependency(name), "graphics and game runtime")
        for name in ("help.dll", "UnityPlayer.dll", "vcruntime140.exe", "https://example.com/vcruntime140.dll",
                     "../vcruntime140.dll", "vcruntime140.dll ", "vcruntime140.dll\n", None, 9):
            self.assertEqual(look.runtime_dependency(name), "")

    def test_kinds(self):
        self.assertEqual(look.look(self.file("a.exe")), {"run": "exe", "bits": 32, "console": False})
        self.assertEqual(look.look(self.file("b.exe", machine=0x8664, subsystem=3)), {"run": "exe", "bits": 64, "console": True})
        for how, words in (({"machine": 0xAA64}, "processor"), ({"flags": 0x2102}, "part of a program"), ({"subsystem": 1}, "driver")):
            self.assertIn(words, look.look(self.file("c.exe", **how))["stop"])
        old = self.downloads / "old.exe"
        old.write_bytes(b"MZ" + bytes(100))
        self.assertIn("DOS", look.look(old)["stop"])
        old.write_bytes(b"MZ" + bytes(58) + struct.pack("<I", 64) + b"NE" + bytes(200))
        self.assertIn("Windows 3", look.look(old)["stop"])
        old.write_bytes(b"\x7fELF" + bytes(100))
        self.assertEqual(look.look(old), {})
        msi = self.downloads / "x.msi"
        msi.write_bytes(look.MSI + bytes(100))
        self.assertEqual(look.look(msi), {"run": "msi"})

    def test_hostile_files(self):
        """Nothing makes it wait or fail: a pipe, a folder, a cut or damaged file."""
        pipe = self.downloads / "pipe.exe"
        os.mkfifo(pipe)
        for path in (pipe, self.downloads, self.downloads / "missing.exe", "/dev/zero", "a\0b"):
            self.assertEqual(look.look(path), {})
        whole = program(needs=("a.dll",))
        path = self.downloads / "cut.exe"
        for size in range(0, len(whole), 7):
            path.write_bytes(whole[:size])
            look.look(path), look.imports(path), look.beside(path), look.product(path)
        for at in range(60, 420, 3):
            path.write_bytes(whole[:at] + b"\xff\xff\xff\xff" + whole[at + 4:])
            look.look(path), look.imports(path), look.product(path)

    def test_what_is_an_installer(self):
        for name, more, expected in (("thing.exe", b"Nullsoft", True), ("Thing Portable 1.2.exe", b"Nullsoft", False), ("ThingPortable_1.paf.exe", b"", True),
                                     ("Thing-setup-portable.exe", b"", True), ("thing.exe", b"", False)):
            path = self.downloads / name
            path.write_bytes(program(more=more))
            self.assertIs(look.installs(path), expected, name)

    def test_what_lies_beside(self):
        game = self.file("game.exe", HOME / "Games/One", needs=("KERNEL32.dll", "Help.dll"))
        self.assertEqual(look.imports(game), {"kernel32.dll", "help.dll"})
        self.assertEqual(look.beside(game), "")
        (game.parent / "help.DLL").touch()
        self.assertEqual(look.beside(game), "help.DLL")
        big = self.file("big.exe", HOME / "Games/Three")
        (big.parent / "bin").mkdir()
        (big.parent / "bin/Big.dll").touch()
        self.assertEqual(look.beside(big), "bin/Big.dll")
        ventoy = self.file("Ventoy2Disk.exe", HOME / "Games/Four")
        (ventoy.parent / "ventoy").mkdir()
        self.assertEqual(look.beside(ventoy), "ventoy")
        unity = self.file("Ship.exe", HOME / "Games/Two")
        (unity.parent / "Ship_Data").mkdir()
        self.assertEqual(look.beside(unity), "Ship_Data")
        for name, near in (("Five", "data.win"), ("Six", "renpy"), ("Seven", "Data1.cab")):
            (HOME / "Games" / name / near).mkdir(parents=True)
            self.assertEqual(look.beside(self.file("any.exe", HOME / "Games" / name)), near)

    def test_what_is_a_game(self):
        """By what it needs and by what lies beside it. An ordinary program may draw in 3D too, or read a gamepad."""
        for needs, game in ((GAME["needs"], True), (("D3D9.dll", "dinput8.dll"), True), (("d3d11.dll", "XINPUT1_3.dll"), True), (("DDRAW.dll", "DINPUT.dll"), True),
                            (("UnityPlayer.dll",), True), (("steam_api64.dll",), True), (("opengl32.dll",), False), (("d3d11.dll", "dxgi.dll"), False), (("SDL2.dll",), False),
                            (("KERNEL32.dll", "xsdl2.dll", "opengl32.dll.x"), False), ((), False)):
            with self.subTest(needs=needs):
                self.assertIs(look.is_game(self.file("a.exe", needs=needs)), game)
        for n, (name, near, game) in enumerate((("Ship.exe", ("Ship_Data",), True), ("Ship.exe", ("Other_Data",), False), ("Ship.exe", ("Engine", "Ship"), True), ("Ship.exe", ("Engine",), False),
                                                ("Ship-Win64-Shipping.exe", (), True), ("Shipping.exe", (), False), ("a.exe", ("data.win",), True), ("a.exe", ("Other.pck",), True), ("a.exe", ("Renpy",), True),
                                                ("Game.exe", ("RGSS301.dll",), True), ("a.exe", ("goggame-1207658924.info",), True), ("a.exe", ("Steam_API.dll",), True), ("a.exe", ("binkw32.dll",), True),
                                                ("a.exe", ("Microsoft.Xna.Framework.Game.dll",), True), ("a.exe", ("qt6core.dll", "python311.dll", "data"), False))):
            with self.subTest(name=name, near=near):
                path = self.file(name, HOME / f"Games/{n}")
                for other in near:
                    (path.parent / other).touch()
                self.assertEqual((look.is_game(path), look.is_game(path, beside=False)), (game, game and "Shipping" in name))
        path = self.downloads / "godot.exe"   # one that has its data in itself has a part with that name
        path.write_bytes(program()[:400] + b"pck\0\0\0\0\0" + bytes(9000))
        self.assertTrue(look.is_game(path))
        for path in (self.downloads / "missing.exe", self.downloads):
            self.assertFalse(look.is_game(path))

    def test_how_large_a_game_is(self):
        path = self.file("fun.exe", HOME / "Games/Fun", **GAME)
        self.assertEqual((look.game(path), look.game(path, [path.parent]), look.game(self.file("tool.exe"))), (1, 1, 0))
        (path.parent / "data/deep").mkdir(parents=True)
        for name, size in (("data/a", 3), ("data/deep/b", 4)):
            with (path.parent / name).open("wb") as file:
                file.truncate(size * 10**6)
        (path.parent / "elsewhere").symlink_to(self.downloads)   # what a link leads to is not its own
        (path.parent / "large").symlink_to("/proc/kcore")
        with (self.downloads / "large").open("wb") as file:
            file.truncate(10**9)
        self.assertEqual((look.game(path), look.game(path, [path.parent]), look.weight([path.parent / "elsewhere"])), (1, 7, 1))
        (path.parent / "large").unlink()
        with (path.parent / "large").open("wb") as file:
            file.truncate(10**9)
        self.assertEqual(look.game(path, [path.parent]), look.LARGE)

    def test_an_installer_in_several_files(self):
        """Only what is named after it, and is a file: no other installer's, and nothing that points elsewhere."""
        setup = self.file("setup_game_1.0_(64bit).exe")
        self.assertEqual(look.parts(setup), [])
        mine = [self.downloads / f"setup_game_1.0_(64bit)-{end}" for end in ("1.bin", "2.BIN", "10a.bin")]
        for path in (*mine, *(self.downloads / name for name in ("setup_game-1.bin", "setup_game_1.0_(64bit).bin", "setup_game_1.0_(64bit)-x.bin", "setup_game_1.0_(64bit)-1.bin.part", "a.txt"))):
            path.touch()
        (self.downloads / "setup_game_1.0_(64bit)-3.bin").symlink_to("a.txt")
        (self.downloads / "setup_game_1.0_(64bit)-4.bin").mkdir()
        self.assertEqual(look.parts(setup), sorted(map(str, mine)))
        self.assertEqual(look.parts("/nowhere/a.exe"), [])

    def test_the_next_version_has_the_same_name(self):
        one, two = self.file("x1.exe", product="Good Paint 1.2"), self.file("x2.exe", product="Good-Paint 2.0.1")
        self.assertEqual((look.product(one), look.product(two)), ("goodpaint", "goodpaint"))
        self.assertEqual(look.product(self.file("GoodPaintSetup-3.1-x64.exe")), "goodpaint")
        self.assertEqual(look.product(self.file("setup.exe")), "")
        self.assertNotEqual(look.key(one), look.key(two))
        moved = self.downloads / "renamed.exe"
        key = look.key(one)
        one.rename(moved)
        self.assertEqual(look.key(moved), key)


class TestApps(Base):
    def test_default_wine_is_a_different_engine_from_proton(self):
        for running, requested, expected in ((True, None, True), (True, "Windows 7", True), (True, "Proton", False), (False, None, False), (False, "Proton", True)):
            self.assertEqual(apps.other_engine({"way": requested}, running), expected)
        self.assertFalse(apps.other_engine({}, True))

    def test_engine_migration_rolls_back_failed_prefix_and_shortcuts(self):
        app = self.app(runtime_base="old-wine", choice="Proton", programs=[{"name": "App", "path": "app.exe", "way": "Windows 10", "game": 0}])
        app.home.mkdir()
        old = app.home / "registry"
        old.write_text("before")
        base = HOME / "new-proton"
        base.mkdir()
        order = {"path": "app.exe", "program": 0, "way": "Proton"}
        def look_after(app, *args):
            self.assertTrue((app.place / "runtime-recovery/home/registry").exists())
            old.write_text("broken")
            apps.heard(app, {"event": "programs", "programs": []}, None, None)
            self.assertEqual(app.known["programs"][0]["path"], "app.exe")
            app.proton = True
            apps.heard(app, {"event": "failed", "program": 0, "missing": []}, None, None)
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                mock.patch.object(apps, "look_after", side_effect=look_after):
            apps.run(app, order)
        self.assertEqual(old.read_text(), "before")
        self.assertEqual(app.known["runtime_base"], "old-wine")
        self.assertEqual(app.known["programs"][0]["path"], "app.exe")
        self.assertTrue(progress.failure(app.known))
        self.assertFalse((app.place / "runtime-recovery").exists())

    def test_engine_migration_keeps_new_prefix_only_after_worked(self):
        app = self.app(runtime_base="old-wine", programs=[{"name": "App", "path": "app.exe", "way": "Windows 10", "game": 0}])
        app.home.mkdir()
        registry = app.home / "registry"
        registry.write_text("before")
        base = HOME / "new-proton"
        base.mkdir()
        order = {"path": "app.exe", "program": 0, "way": "Proton"}
        def look_after(app, *args):
            registry.write_text("converted")
            apps.heard(app, {"event": "programs", "programs": [{"name": "App", "path": "new.exe"}]}, None, None)
            self.assertEqual(app.known["programs"][0]["path"], "app.exe")
            app.proton = True
            apps.heard(app, {"event": "worked", "program": 0, "way": "Windows 10"}, None, None)
            self.assertFalse((app.place / "runtime-recovery").exists())
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                mock.patch.object(apps, "look_after", side_effect=look_after):
            apps.run(app, order)
        self.assertEqual(registry.read_text(), "converted")
        self.assertEqual(app.known["runtime_base"], "new-proton")
        self.assertEqual(app.known["programs"][0]["path"], "new.exe")
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                mock.patch.object(apps, "look_after", return_value=None), mock.patch.object(apps.RuntimeTrial, "__init__") as copy:
            apps.run(app, order)
        copy.assert_not_called()   # no large copy on ordinary starts

    def test_native_prerequisite_does_not_download_on_declined_metered_network(self):
        app = self.app(worked=False)
        with mock.patch.object(support, "vc_ready", return_value=False), mock.patch.object(support, "metered", return_value=True), \
                mock.patch.object(apps, "wanted", return_value=False) as ask, mock.patch.object(support, "add_vc") as get, \
                mock.patch.object(support, "install_vc") as install:
            self.assertFalse(apps.repair_vc(app, HOME, {}))
        self.assertEqual(ask.call_args.args[2], "Get Visual C++")
        get.assert_not_called()
        install.assert_not_called()

    def test_native_prerequisite_retry_accepts_or_restores_existing_prefix(self):
        for success in (True, False):
            with self.subTest(success=success):
                app = self.app(key=("a" if success else "b") * 24, runtime_base="engine",
                               programs=[{"name": "App", "path": "app.exe", "way": "Windows 10", "game": 0}])
                app.home.mkdir()
                registry = app.home / "registry"
                registry.write_text("before")
                base = HOME / "engine"
                base.mkdir(exist_ok=True)
                order = {"path": "app.exe", "program": 0, "way": None}
                def launch(app, *args, prepared=False):
                    app.orders, app.trouble, app.vc_needed = 1, None, ""
                    if not prepared or not success:
                        apps.heard(app, {"event": "failed", "program": 0, "missing": ["VCRUNTIME140_1.dll"]}, None, None)
                    else:
                        self.assertTrue((app.place / "runtime-recovery/home/registry").is_file())
                        apps.heard(app, {"event": "worked", "program": 0, "way": "Windows 10"}, None, None)
                def install(*args):
                    self.assertTrue((app.place / "runtime-recovery/home/registry").is_file())
                    registry.write_text("repaired")
                    return True
                with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                        mock.patch.object(apps, "look_after", side_effect=launch) as start, mock.patch.object(support, "vc_ready", return_value=True), \
                        mock.patch.object(support, "add_vc") as get, mock.patch.object(support, "install_vc", side_effect=install) as repair, \
                        mock.patch.object(apps, "with_proton", return_value=False):
                    apps.run(app, order)
                self.assertEqual(start.call_count, 2)
                self.assertTrue(start.call_args.kwargs["prepared"])
                get.assert_called_once()
                repair.assert_called_once()
                self.assertEqual(registry.read_text(), "repaired" if success else "before")
                self.assertEqual(app.known.get("vc14"), [support.VC_VERSION, base.name] if success else None)
                self.assertFalse((app.place / "runtime-recovery").exists())

    def test_file_run_with_a_different_engine_invalidates_the_prefix_record(self):
        app = self.app(runtime_base="old-wine", alone=True)
        app.home.mkdir()
        base = HOME / "new-proton"
        base.mkdir()
        order = {"path": "/open/App.exe", "way": "Proton"}
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                mock.patch.object(apps, "look_after", return_value=None):
            apps.run(app, order, file=self.file("App.exe"))
        self.assertEqual(app.known["runtime_base"], "")

    def test_engine_recovery_can_resume_an_interrupted_rollback(self):
        app = self.app()
        app.home.mkdir()
        original = app.home / "registry"
        original.write_text("before")
        trial = apps.RuntimeTrial(app, HOME / "new")
        original.write_text("broken")
        app.home.rename(trial.place / "failed-home")
        # Simulate the runner dying between the two renames. The original
        # prefix is still in the trusted checkpoint and is restored next time.
        apps.RuntimeTrial.recover(app)
        self.assertEqual(original.read_text(), "before")
        self.assertFalse(trial.place.exists())
        apps.RuntimeTrial.recover(app)   # idempotent

    def test_engine_copy_failure_does_not_change_existing_prefix(self):
        app = self.app()
        app.home.mkdir()
        original = app.home / "registry"
        original.write_text("before")
        result = subprocess.CompletedProcess([], 1)
        with mock.patch.object(subprocess, "run", return_value=result), self.assertRaises(Problem):
            apps.RuntimeTrial(app, HOME / "new")
        self.assertEqual(original.read_text(), "before")
        self.assertFalse((app.place / "runtime-recovery").exists())

    def test_one_setup_per_prefix(self):
        first = {"installer": True, "source": "a" * 24, "path": "/open/setup.exe", "quiet_msi": False, "way": None}
        self.assertEqual(apps.setup_request(first, dict(first)), "ok")
        for different in ({"source": "b" * 24}, {"path": "/open/other.exe"}, {"quiet_msi": True}, {"way": "Proton"}, {"installer": False}):
            self.assertEqual(apps.setup_request(first, first | different), "no")
        self.assertEqual(apps.setup_request({"program": 0}, first), "no")
        self.assertEqual(apps.setup_request({"program": 0}, {"program": 1}), "pass")

    def test_setup_completed_before_the_second_click_got_the_lock(self):
        path = self.file("setup.exe")
        key = look.key(path)
        stale = apps.App(key)
        current = self.app(key, files=[key], programs=[{"name": "App", "path": "app.exe"}], setup_run=1)
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer") as layer:
            self.assertEqual(apps.run(stale, {"installer": True, "source": key}), 0)
            current.save(programs=[], setup_run=2, failed=progress.failed("Setup failed", "Try again.", path, None))
            self.assertEqual(apps.run(stale, {"installer": True, "source": key}), 0)
        layer.assert_not_called()

    def test_setup_only_teaches_after_program_discovery(self):
        for discovered in (False, True):
            with self.subTest(discovered=discovered):
                app = self.app(("a" if discovered else "b") * 24, worked=False, product="tool", alone=False)
                file = self.file("Tool setup.exe")

                def looked(app, *args):
                    apps.heard(app, {"event": "worked", "way": "Windows 7"}, file, None)
                    self.assertEqual(apps.learned(), {})
                    if discovered:
                        apps.heard(app, {"event": "programs", "programs": [{"name": "Tool", "path": "Tool.exe"}]}, file, None)

                with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(HOME, {})), \
                        mock.patch.object(apps.App, "make"), mock.patch.object(apps, "look_after", side_effect=looked):
                    apps.run(app, {"installer": True, "source": look.key(file)}, file=file)
                if discovered:
                    self.assertEqual(apps.learned(), {"tool": "Windows 7"})
                    self.assertIsNone(progress.failure(app.known))
                    apps.LEARNED.unlink()
                else:
                    self.assertEqual(apps.learned(), {})
                    self.assertIn("has added no program", progress.failure(app.known)["title"])

    def test_failed_proton_download_is_not_repeated_in_the_same_launch(self):
        app = self.app(worked=False)
        def fail_in_wine(app, *args):
            app.trouble = ("App did not start", "It did not run in Wine.")
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(support, "ready", side_effect=lambda proton=False: None if proton else HOME), \
                mock.patch.object(apps, "get_proton", side_effect=Problem("Download failed")) as get, \
                mock.patch.object(apps, "with_proton") as again, mock.patch.object(apps.App, "make"), mock.patch.object(apps, "look_after", side_effect=fail_in_wine):
            apps.run(app, {"way": "Proton"})
        get.assert_called_once()
        again.assert_not_called()
        self.assertIn("Proton could not be fetched", progress.failure(app.known)["text"])

    def test_names_from_a_program_are_harmless(self):
        app = self.app()
        app.got_programs([{"name": "Evil\nExec=touch x\n[Desktop Action a]\x1b[31m\u202e" + "x" * 200, "path": "a.lnk", "icon": ""},
                          {"name": "\n", "path": "b.lnk", "icon": ""}, {"name": "Back\\nslash", "path": "c.lnk", "icon": "AAAA"}])
        entries = sorted(apps.MENU.iterdir())
        self.assertEqual(len(entries), 2)
        first = entries[0].read_text().split("\n")
        self.assertEqual([line for line in first if line.startswith(("Exec=", "["))],
                         ["[Desktop Entry]", f"Exec=/usr/bin/valcon-windows start {app.key} 0", "[Desktop Action proton]", f"Exec=/usr/bin/valcon-windows start --with proton {app.key} 0"])
        self.assertIn("TryExec=/usr/bin/valcon-windows", first)
        self.assertIn("Name=Back\\\\nslash", entries[1].read_text())
        app.got_programs([{"name": "Other", "path": "c.lnk", "icon": ""}])
        self.assertEqual(len(list(apps.MENU.iterdir())), 1)
        for bad in ("../x", "", "A" * 24, "a" * 23, "a" * 24 + "/.."):
            with self.assertRaises(Problem):
                apps.App(bad)

    def test_pictures(self):
        made = apps.png(bytes(range(256)) * 256, 128)
        self.assertEqual(made[:8], b"\x89PNG\r\n\x1a\n")
        size = struct.unpack(">I", made[33:37])[0]
        rows = zlib.decompress(made[41:41 + size])
        self.assertEqual((len(rows), rows[0], rows[1:5]), (128 * 513, 0, b"\0\1\2\3"))

    def test_which_folders_a_program_may_see(self):
        for path, may in (("Games/One/a.exe", True), ("Games/a.exe", True), ("Downloads/One/a.exe", True), ("a.exe", False), ("Downloads/a.exe", False),
                          ("Desktop/a.exe", False), ("engagements/acme/a.exe", False), ("Vaults/v/a.exe", False), (".config/x/a.exe", False), ("Games/.x/a.exe", False)):
            self.assertEqual(apps.may_show_folder(HOME / path), may, path)
        self.assertFalse(apps.may_show_folder("/etc/a.exe"))
        (HOME / ".config").mkdir()   # a desktop in German
        (HOME / ".config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Heruntergeladenes"\nXDG_DOCUMENTS_DIR="$HOME/Data/Dokumente"\n'
                                                      f'XDG_MUSIC_DIR="/run/media/{HOME.name}/Disk/Music"\n')
        self.assertFalse(apps.may_show_folder(f"/run/media/{HOME.name}/Disk/Music/a.exe"))
        self.assertTrue(apps.may_show_folder(f"/run/media/{HOME.name}/Disk/Tools/a.exe"))
        for path, may in (("Heruntergeladenes/a.exe", False), ("Heruntergeladenes/One/a.exe", True), ("Data/Dokumente/a.exe", False), ("Data/a.exe", True)):
            self.assertEqual(apps.may_show_folder(HOME / path), may, path)
        (HOME / "engagements/acme").mkdir(parents=True)
        (HOME / "Games").symlink_to(HOME / "engagements/acme")
        self.assertFalse(apps.may_show_folder(HOME / "Games/a.exe"))

    def test_the_folder_that_a_program_was_picked_with(self):
        """All of it, as long as nothing else lies there. Of the folder for downloads only the part that is the program's."""
        for folder, path, sees in (("Games/One", "Games/One/bin/x64/a.exe", "Games/One"), ("Downloads", "Downloads/One/bin/a.exe", "Downloads/One"), ("", "Games/One/bin/a.exe", "Games"),
                                   ("Downloads", "Downloads/a.exe", None), ("engagements/acme", "engagements/acme/One/a.exe", None), ("Games/Two", "Games/One/a.exe", None)):
            self.assertEqual(apps.picked_with(HOME / path, HOME / folder), sees and HOME / sees, path)
        media = pathlib.Path("/run/media", HOME.name, "Stick")
        self.assertEqual(apps.picked_with(media / "One/bin/a.exe", media), media / "One")   # the stick itself may hold anything

    def test_it_learns(self):
        apps.APPS.mkdir(parents=True)
        apps.learn("tool", "Windows 10")
        self.assertEqual(apps.learned(), {})   # that is how everything starts anyway
        apps.learn("tool", "Windows 7")
        apps.learn("", "Windows 7")
        self.assertEqual(apps.learned(), {"tool": "Windows 7"})
        apps.learn("tool", "Windows 10")
        self.assertEqual(apps.learned(), {"tool": "Windows 10"})
        apps.LEARNED.write_text('{"tool": "rm -rf", "x": ["y"]}'.replace('["y"]', '"y"'))
        self.assertEqual(apps.learned(), {})
        apps.LEARNED.write_text("[")
        self.assertEqual(apps.learned(), {})

    def test_wine_or_proton(self):
        for n, (choice, way, learned, expected) in enumerate((("", None, None, None), ("", "Windows 7", "Proton", "Windows 7"), ("", None, "Proton", "Proton"), ("", "Proton", None, "Proton"),
                                               ("Wine", "Proton", "Proton", None), ("Wine", "Windows 7", None, "Windows 7"), ("Proton", "Windows 7", None, "Proton"))):
            with self.subTest(choice=choice, way=way, learned=learned), mock.patch.object(apps, "learned", lambda: {"tool": learned} if learned else {}):
                app = self.app(f"{n:024x}", choice=choice)
                self.assertEqual(app.order("tool", {"way": way}), {"way": expected, "tries": None})
                with mock.patch.object(support, "for_games", bool):   # that it is a game only counts where nothing else says how it is to run
                    first = not (choice or way or learned)
                    self.assertEqual(app.order("tool", {"way": way, "game": 9}), {"way": "Proton" if first else expected, "tries": 1 if first else None})
        app = self.app(way="Windows 10", product="tool")
        app.proton = False
        apps.heard(app, {"event": "worked", "way": "Proton"}, "x.exe", None)   # a program can't have itself moved there
        self.assertEqual(app.known["way"], "Windows 10")

    def test_an_installed_game(self):
        """Its installer runs in Wine, and it begins with Proton itself. What came with it goes with it, so that nothing changes between the two each time."""
        app, orders = self.app(product="fun"), []
        apps.heard(app, {"event": "programs", "programs": [{"name": "Fun", "path": "a.lnk", "game": 3}, {"name": "Editor", "path": "b.lnk", "game": 0},
                                                           *({"name": f"Bad {n}", "path": f"{n}.lnk", "game": game} for n, game in enumerate((True, -5, 10**9, "9", 2.5, None)))]}, None, None)
        self.assertEqual([program["game"] for program in app.known["programs"]], [3] + [0] * 7)
        fun, editor = app.known["programs"][:2]

        def started(number, **known):
            app.save(**known)
            apps.start(app.key, number)
            return orders[-1]["way"], orders[-1]["tries"]
        with mock.patch.object(support, "ready", lambda proton=False: HOME), mock.patch.object(support, "protons_3d", lambda: True), \
                mock.patch.object(apps, "run", lambda app, order, *more: orders.append(order)):
            self.assertEqual((app.proton_next(), list(app.offers())), (True, ["wine"]))
            self.assertEqual([started(0), started(1)], [("Proton", 1)] * 2)
            self.assertEqual([started(0, choice="Wine"), started(1)], [(None, None)] * 2)
            self.assertEqual([started(0, choice="", programs=[fun | {"way": "Proton"}, editor]), started(1)], [("Proton", None), ("Proton", 1)])
            self.assertEqual([started(0, programs=[fun | {"way": "Windows 7"}, editor]), started(1)], [("Windows 7", None), (None, None)])   # what ran in Wine stays there
            self.assertEqual([started(0, programs=[fun, editor | {"way": "Windows 7"}]), started(1)], [("Proton", 1), ("Windows 7", None)])
            self.assertEqual(started(0, programs=[editor]), (None, None))
            apps.learn("fun", "Windows 7")   # another version of the game ran in Wine
            self.assertEqual([started(0, programs=[fun, editor]), started(1)], [("Windows 7", None), (None, None)])
            apps.LEARNED.unlink()
            with mock.patch.object(look, "installs", lambda path: path.stem == "installer"):
                for name, order in (("installer", (None, None)), ("itself", ("Proton", 1))):
                    apps.open_file(self.file(f"{name}.exe", **GAME))
                    self.assertEqual((orders[-1]["way"], orders[-1]["tries"]), order)

    def test_the_main_program_names_the_app(self):
        for product, names, main in (("peazip", ["Add to archive...", "PeaZip"], "PeaZip"), ("scribus", ["Scribus 1.6 (console)", "Scribus 1.6"], "Scribus 1.6"),
                                     ("", ["B", "A"], "B"), ("other", ["B", "A"], "B")):
            app = self.app(product=product, programs=[{"name": name, "path": name} for name in names])
            self.assertEqual(app.name, main)
            app.remove()

    def test_an_app_from_before_is_found_once(self):
        """Its key came from the start of the file only."""
        path = self.file("a.exe")
        app = self.app(look.old_key(path), files=[look.old_key(path)])
        self.assertEqual(apps.of_file(path).key, app.key)
        with mock.patch.object(support, "ready", lambda: HOME):
            self.assertFalse(apps.opens_at_once(path))
            with mock.patch.object(apps, "run", lambda app, order, facts, *more: app.save(**facts)):
                apps.open_file(path)
            self.assertTrue(apps.opens_at_once(path))
        app = apps.App(app.key)
        self.assertEqual(app.known["files"], [look.key(path)])
        long, other = self.downloads / "long.exe", self.downloads / "other.exe"
        long.write_bytes(program(more=bytes(1 << 20)))
        other.write_bytes(long.read_bytes()[:-1] + b"x")
        self.assertNotEqual(look.key(long), look.key(other))

    def test_an_update_goes_into_the_app(self):
        first, second = self.file("a.exe", product="Good Paint 1.0"), self.file("b.exe", product="Good Paint 2.0")
        app = self.app(look.key(first), product="goodpaint", files=[look.key(first)], programs=[{"name": "Good App", "path": "a.lnk"}])
        self.assertEqual(apps.older(second).key, app.key)
        self.assertIsNone(apps.older(first))
        self.assertIsNone(apps.older(self.file("c.exe", product="Another")))
        # A program that lies ready in a folder of its own is no update, and an installer in one is.
        self.assertIsNone(apps.older(self.file("Good Paint.exe", HOME / "Games/Good", product="Good Paint 2.0")))
        self.assertEqual(apps.older(self.file("setup.exe", HOME / "Games/New", product="Good Paint 2.0")).key, app.key)
        app.save(files=[look.key(first), look.key(second)])
        self.assertEqual(apps.of_file(second).key, app.key)
        self.assertIsNone(apps.older(second))

    def test_the_words_of_the_command(self):
        """What the store and the Start menu say to it, and what comes of that."""
        ran, key = [], "a" * 24

        def command(*words):
            with mock.patch.object(sys, "argv", ["valcon-windows", *words]), mock.patch.object(progress, "unwind_on_stop"), mock.patch("sys.stderr", new=io.StringIO()), \
                    mock.patch.object(apps, "open_file", lambda *how: ran.append(how)), mock.patch.object(apps, "choose", lambda *how: ran.append(how)), \
                    mock.patch.object(apps, "start", lambda *how: ran.append(how)), self.assertRaises(SystemExit) as end:
                runpy.run_path("/usr/bin/valcon-windows")
            return end.exception.code
        if not os.path.exists("/usr/bin/valcon-windows"):
            self.skipTest("needs Valcon's files in /usr")
        file, one = str(HOME / "Games/One/a.exe"), str(HOME / "Games/One")
        for words, expected in (((), (None, None, "", None)), (("--with-folder",), (one, None, "", None)), (("--from", str(HOME / "Games")), (str(HOME / "Games"), None, "", None)),
                                (("--key", "k", "--update", "u", "--from", one), (one, "u", "k", None)), (("--with", "proton", "--key", "k", "--with-folder"), (one, None, "k", "proton"))):
            self.assertEqual((command("open", *words, file), ran), (None, [(file, *expected)]), words)
            ran.clear()
        self.assertEqual((command("start", key, "1"), command("start", "--with", "best", key, "0"), ran), (None, None, [(key, 1), (key, "best"), (key, 0)]))
        ran.clear()
        for bad in (("open",), ("open", "--with", "magic", file), ("open", "--from", file), ("start", "--key", "k", key, "0"), ("start", key, "x"), ("start", "--with", "magic", key, "0")):
            self.assertEqual((command(*bad), ran), (2, []), bad)

    def test_the_last_message_arrives(self):
        """What starts a program may end everything it started, as systemd does, so the message has to be out before."""
        bin = HOME / "bin"
        bin.mkdir()
        (bin / "notify-send").write_text(f"#!/bin/sh\nsleep 1\necho \"$5\" > '{HOME}/told'\n")
        (bin / "notify-send").chmod(0o755)
        code = f"import sys; sys.path.insert(0, {str(pathlib.Path(apps.__file__).parents[1])!r}); from valcon_windows import apps; apps.tell('<b> is ready', '<i>')"
        subprocess.run([sys.executable, "-c", code], env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}"}, stderr=subprocess.DEVNULL, check=True)
        self.assertEqual((HOME / "told").read_text(), "&lt;i&gt;\n")

    def test_missing_shared_dependency_uses_bounded_other_engine(self):
        app = self.app(worked=False)
        failure = {"event": "failed", "program": None, "tried": ["Windows 10"], "missing": ["VCRUNTIME140_1.dll"]}
        apps.heard(app, failure, None, None)
        self.assertIn("Visual C++", app.trouble[1])
        self.assertIsNone(progress.failure(app.known))
        app.both = True
        apps.heard(app, failure, None, None)
        self.assertIn("VCRUNTIME140_1.dll", progress.failure(app.known)["text"])
        self.assertIn("not with Proton either", progress.failure(app.known)["text"])

    def test_missing_dll_does_not_override_choice_or_retry_another_open_program(self):
        for choice, orders, name in (("Wine", 1, "d3dcompiler_47.dll"), ("", 2, "d3dcompiler_47.dll"), ("", 1, "help.dll"),
                                     ("", 1, "../vcruntime140.dll")):
            with self.subTest(choice=choice, orders=orders, name=name):
                app = apps.App("a" * 24)
                app.place.mkdir(parents=True, exist_ok=True)
                app.save(choice=choice, worked=False)
                app.orders = orders
                apps.heard(app, {"event": "failed", "program": None, "tried": [], "missing": [name]}, None, None)
                self.assertIsNone(app.trouble)
                self.assertIn(name, progress.failure(app.known)["text"])

    def test_words_from_inside_are_not_believed(self):
        app = self.app(programs=[{"name": "Good App", "path": "a.lnk"}])
        for word in ({"event": "worked", "way": "rm", "program": 0}, {"event": "worked", "way": "Windows 7", "program": 99}, {"event": "programs", "programs": "x"},
                     {"event": "failed", "program": -1, "tried": [], "missing": ["\n<b>" + "x" * 500]}):
            apps.heard(app, word, pathlib.Path("/x"), None)
        self.assertNotIn("way", app.known["programs"][0] if app.known["programs"] else {})
        self.assertLessEqual(len(app.known["missing"]), 60)
        self.assertNotIn("\n", app.known["missing"])


class TestInside(unittest.TestCase):
    def test_native_vc_needs_a_real_dll_of_the_right_architecture(self):
        with tempfile.TemporaryDirectory() as folder:
            dll = pathlib.Path(folder) / "vcruntime140.dll"
            dll.write_bytes(program(machine=0x8664, flags=0x2102))
            self.assertTrue(inside.native_vc(dll, 0x8664))
            self.assertFalse(inside.native_vc(dll, 0x14c))
            dll.write_bytes(program(machine=0x8664, flags=0x102))
            self.assertFalse(inside.native_vc(dll, 0x8664))
            data = bytearray(program(machine=0x8664, flags=0x2102))
            data[64:80] = b"Wine builtin DLL"
            dll.write_bytes(data)
            self.assertFalse(inside.native_vc(dll, 0x8664))
            self.assertFalse(look.vc14_dependency("msvcr120.dll"))
            self.assertFalse(look.vc14_dependency("ucrtbase.dll"))
            self.assertFalse(look.vc14_dependency("../vcruntime140.dll"))
            self.assertTrue(look.vc14_dependency("VCRUNTIME140_1.DLL"))

    def test_concurrent_launch_diagnostics_are_separate(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "HOME", pathlib.Path(folder)), \
                mock.patch.object(inside, "LOG", pathlib.Path(folder) / "last.log"):
            both = threading.Barrier(2)
            starter = inside.Starter.__new__(inside.Starter)
            request = "https://aka.ms/dotnet-core-applaunch?framework=Microsoft.NETCore.App&framework_version=8.0.0&arch=x64"
            def launch(text, crashed):
                with inside.launch_log():
                    inside.current_log().write_text(text)
                    starter.crashed = crashed
                    both.wait(5)
                    answer = (starter.lacks_net(), starter.crashed, inside.log_end())
                    both.wait(5)
                    return answer
            with ThreadPoolExecutor(2) as pool:
                one = pool.submit(launch, request, True)
                two = pool.submit(launch, "other program", False)
                self.assertEqual(one.result(5), (("x64", 8, ".NET"), True, request))
                self.assertEqual(two.result(5), (None, False, "other program"))
            self.assertEqual(list(pathlib.Path(folder).glob(".valcon-launch-*.log")), [])
            self.assertIn(inside.LOG.read_text(), (request, "other program"))
            stale = pathlib.Path(folder) / ".valcon-launch-interrupted.log"
            stale.touch()
            inside.clear_launch_logs()
            self.assertFalse(stale.exists())
            self.assertTrue(inside.LOG.exists())

    def test_shared_dependency_stops_repeating_windows_profiles(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "LOG", pathlib.Path(folder) / "log"), mock.patch.object(inside, "wine"):
            starter = inside.Starter.__new__(inside.Starter)
            starter.say, starter.quiet = mock.Mock(), []
            def missing(command, more, *rest):
                inside.current_log().write_text("Library vcruntime140.dll (which is needed by app.exe) not found\nLibrary app.dll (which is needed by second.exe) not found")
                return ""
            starter.attempt = mock.Mock(side_effect=missing)
            starter.start({"path": str(pathlib.Path(folder) / "app.exe")})
            starter.attempt.assert_called_once()
            starter.say.assert_called_once_with(event="failed", program=None, tried=["Windows 10"], missing=["vcruntime140.dll"])

    def test_slow_dependency_failure_is_not_success(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.multiple(inside, LOG=pathlib.Path(folder) / "log", EARLY=.01, running=set):
            starter = inside.Starter.__new__(inside.Starter)
            starter.windows, starter.drawn_by_the_processor = dict, lambda: False
            inside.LOG.touch()
            for installer in (True, False):
                command = ["sh", "-c", "sleep .1; echo 'Library d3dcompiler_47.dll (which is needed by app.exe) not found'; exit 1"]
                self.assertEqual(starter.attempt(command, {}, folder, lambda: None, installer=installer), "")

    def test_wineboot_error_is_not_a_prepared_prefix(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "HOME", pathlib.Path(folder)):
            stamp = inside.HOME / ".wine/.update-timestamp"
            stamp.parent.mkdir()
            stamp.write_text("1")
            real_stat = os.stat
            def stat(path, *args, **kw):
                if path == "/wine/share/wine/wine.inf":
                    return types.SimpleNamespace(st_mtime=2)
                return real_stat(path, *args, **kw)
            with mock.patch.object(os, "stat", side_effect=stat), mock.patch.object(inside, "wine", return_value=5) as boot, \
                    mock.patch.object(subprocess, "run") as server:
                self.assertFalse(inside.change_over())
                boot.assert_called_once()
                self.assertNotIn("DISPLAY", boot.call_args.kwargs["env"])
                server.assert_called_once_with(["wineserver", "-k"])
                boot.reset_mock()
                boot.return_value = 0
                self.assertTrue(inside.change_over())
                stamp.write_text("2")
                boot.reset_mock()
                self.assertTrue(inside.change_over())
                boot.assert_not_called()
                self.assertTrue(inside.change_over(force=True))
                boot.assert_called_once()
            with mock.patch.object(os, "stat", side_effect=FileNotFoundError), mock.patch.object(inside, "wine", return_value=5) as boot, \
                    mock.patch.object(subprocess, "run"):
                self.assertFalse(inside.change_over())
                boot.assert_called_once()

    def test_per_user_installation_without_shortcuts(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "DRIVE", pathlib.Path(folder)):
            root = inside.DRIVE / "users/windows/AppData"

            def make(name, data=None):
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(program() if data is None else data)
                return file

            first = make("Local/Good App/GoodApp.EXE")
            second = make("Roaming/Vendor/Second/Second.exe")
            make("Local/Temp/Trash/Trash.exe")
            make("Local/SquirrelTemp/Installer/Installer.exe")
            make("Local/Other/NoMatch.exe")
            make("Roaming/Ambiguous/Ambiguous.exe")
            make("Local/Ambiguous/Ambiguous.exe")
            make("Local/Bad/Bad.exe", b"not PE")
            make("Local/Driver/Driver.exe", program(subsystem=1))
            (root / "Local/Linked").symlink_to(root / "Roaming/Vendor/Second")
            (root / "Local/LinkApp").mkdir()
            (root / "Local/LinkApp/LinkApp.exe").symlink_to(first)
            self.assertEqual(inside.user_programs(), {"GoodApp": first, "Second": second})
            self.assertEqual(inside.user_programs(limit=2), {})
            # The final scan (not each polling tick) registers these apps.
            starter = inside.Starter.__new__(inside.Starter)
            starter.known, starter.say = [], mock.Mock()
            with mock.patch.object(inside, "icon", return_value=""), mock.patch.object(inside, "game", return_value=0), \
                    mock.patch.object(inside, "HOME", pathlib.Path(folder) / "home"):
                starter.programs()
                starter.say.assert_not_called()
                starter.programs(thorough=True)
            self.assertEqual({item["name"] for item in starter.say.call_args.kwargs["programs"]}, {"GoodApp", "Second"})

    def test_the_log(self):
        """Only its end counts, and a part of .NET that Valcon has not is called by its name."""
        ask = "https://aka.ms/dotnet-core-applaunch?framework=Microsoft.{}.App&framework_version=8.0.0&arch=x64&rid=win-x64 "
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "LOG", pathlib.Path(folder) / "log"):
            for text, lacks in ((ask.format("NETCore"), ("x64", 8, ".NET")), (ask.format("AspNetCore"), ("", 8, "ASP.NET Core")), (ask.format("NETCore") + "x" * 200000, None)):
                inside.LOG.write_text(text)
                self.assertEqual(inside.Starter.lacks_net(None), lacks)

    def test_which_fonts_are_shown(self):
        for name, needless in (("NotoSans-Bold.ttf", False), ("NotoSansCJK-Regular.ttc", False), ("NotoSerifHebrew-Bold.ttf", False), ("Inter-Regular.otf", False),
                               ("NotoColorEmoji.ttf", True), ("NotoSansInscriptionalParthian-Regular.ttf", True)):
            self.assertEqual(seal.needless(name), needless, name)

    def test_saved_files_come_out(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "HOME", pathlib.Path(folder)), \
                mock.patch.object(inside, "DRIVE", pathlib.Path(folder) / ".wine/drive_c"):
            files, mine = pathlib.Path(folder) / "Files", inside.DRIVE / "users/windows"
            for place in (files, mine / "Pictures/Screenshots", mine / "Music"):
                place.mkdir(parents=True)
            (files / "song.mp3").write_text("mine")
            (mine / "Music/song.mp3").write_text("new")
            (mine / "Music/desktop.ini").touch()
            inside.folders()
            inside.folders()
            self.assertTrue(all((mine / name).readlink() == files for name in ("Documents", "Downloads", "Music", "Pictures", "Videos")))
            self.assertEqual({file.name: file.read_text() for file in files.iterdir()}, {"song.mp3": "mine", "song (2).mp3": "new"})

    def test_icons_and_shortcuts(self):
        names = "C:\\Program Files\\A\\a.exe".encode("utf-16-le")
        link = b"L\0\0\0".ljust(20, b"\0") + struct.pack("<I", 0x40 | 0x80) + bytes(52) + struct.pack("<H", len(names) // 2) + names
        self.assertEqual(inside.target(link), ("", "C:\\Program Files\\A\\a.exe"))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "DRIVE", pathlib.Path(folder)):
            path = pathlib.Path(folder) / "program files/a/A.EXE"
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertEqual(inside.on_disk("C:\\Program Files\\A\\a.exe"), path)
            self.assertIsNone(inside.on_disk("C:\\missing\\a.exe"))
            self.assertIsNone(inside.on_disk("D:\\a.exe"))
            shortcut = pathlib.Path(folder) / "x.lnk"
            for opens, document in (("C:\\Program Files\\A\\a.exe", False), ("C:\\Program Files\\A", True), ("C:\\Program Files\\A\\Help.CHM", True),
                                    ("C:\\gone\\a.exe", False)):
                base = opens.encode() + b"\0"
                shortcut.write_bytes(b"L\0\0\0".ljust(20, b"\0") + struct.pack("<I", 2) + bytes(52) + struct.pack("<5I", 28 + len(base), 28, 1, 0, 28) + bytes(8) + base)
                self.assertEqual(inside.target(shortcut.read_bytes())[0], opens)
                self.assertEqual(inside.only_a_document(shortcut), document, opens)
            shortcut.write_bytes(b"L")
            self.assertFalse(inside.only_a_document(shortcut))


    def test_a_game_behind_a_shortcut(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "DRIVE", pathlib.Path(folder)):
            place = pathlib.Path(folder) / "GOG Games/Fun/Fun.exe"
            place.parent.mkdir(parents=True)
            place.write_bytes(program())
            for name, size in (("windows/large", 90), ("Program Files/Common Files/a", 5)):   # Windows itself doesn't count
                (pathlib.Path(folder) / name).parent.mkdir(parents=True)
                with (pathlib.Path(folder) / name).open("wb") as file:
                    file.truncate(size * 10**6)
            entry = pathlib.Path(folder) / "Fun.lnk"
            entry.write_bytes(shortcut("C:\\GOG Games\\Fun\\fun.EXE"))
            self.assertEqual((inside.game(entry), inside.game(place)), (0, 0))
            (place.parent / "UnityPlayer.dll").touch()
            self.assertEqual((inside.game(entry), inside.game(place)), (5, 5))
            place.unlink()
            self.assertEqual((inside.game(entry), inside.game(place)), (0, 0))
            entry.write_bytes(b"L")
            self.assertEqual(inside.game(entry), 0)

    def test_protons_way_to_3d(self):
        """DXVK asks for a newer graphics card than Wine's own way does, which takes its place on an older one."""
        for processor, code, how in ((True, 1, "n,b"), (False, 0, "n,b"), (False, 1, "b")):
            with self.subTest(processor=processor, code=code), tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "DRIVE", pathlib.Path(folder)), \
                    mock.patch.dict(os.environ, {"WINEDLLOVERRIDES": "a=d"}), mock.patch.object(inside.Starter, "drawn_by_the_processor", staticmethod(lambda: processor)), \
                    mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], code)) as asked:
                inside.for_proton()
                self.assertEqual(os.environ["WINEDLLOVERRIDES"], f"a=d;d3d10core,d3d11,d3d12,d3d12core,d3d8,d3d9,dxgi={how};icu,icuin,icuuc=n")
                self.assertEqual(asked.call_count, 0 if processor else 1)
        self.assertTrue(os.path.isfile(asked.call_args.args[0][-1]))

    def test_protons_graphics_probe_falls_back_on_driver_timeout(self):
        for failure in (subprocess.TimeoutExpired("vulkan", 8), OSError("unavailable")):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "DRIVE", pathlib.Path(folder)), \
                    mock.patch.dict(os.environ, {"WINEDLLOVERRIDES": "a=d"}), mock.patch.object(inside.Starter, "drawn_by_the_processor", staticmethod(lambda: False)), \
                    mock.patch.object(subprocess, "run", side_effect=failure) as probe:
                inside.for_proton()
                self.assertEqual(probe.call_args.kwargs["timeout"], 8)
                self.assertIn("d3d8,d3d9,dxgi=b", os.environ["WINEDLLOVERRIDES"])

    def test_what_single_programs_need(self):
        """By the name of the file, or of the entry in the Start menu, and also when another way is tried."""
        with tempfile.TemporaryDirectory() as folder:
            place, got = pathlib.Path(folder), []
            starter = inside.Starter.__new__(inside.Starter)
            starter.quiet, starter.say = [], lambda **what: None
            starter.attempt = lambda command, more, *rest: got.append(more) or ""
            for name in ("GnuCash.lnk", "MuseScore4.exe", "other.exe"):
                (place / name).touch()
                with mock.patch.object(inside, "LOG", place / "log"), mock.patch.object(inside, "wine"):
                    starter.start({"path": place / name})
            # They were found with Wine's own way to 3D and to letters.
            with mock.patch.object(inside, "LOG", place / "log"), mock.patch.object(inside, "wine"), mock.patch.object(inside, "proton", lambda: True):
                starter.start({"path": place / "GnuCash.lnk"})
        self.assertEqual(got.pop(), {})
        self.assertEqual(got, [{"PANGOCAIRO_BACKEND": "fc"}, *({"QSG_RHI_BACKEND": "opengl", **more} for _version, more in inside.WAYS.values()),
                               *(more for _version, more in inside.WAYS.values())])

    def test_as_many_tries_as_the_order_says(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "LOG", pathlib.Path(folder) / "log"), mock.patch.object(inside, "wine"):
            starter, got = inside.Starter.__new__(inside.Starter), []
            starter.say, starter.crashed = lambda **what: got.append(what["tried"]), False
            starter.attempt = lambda command, *rest: ""
            for order in ({"tries": 1}, {"tries": None}, {}):
                starter.start({"path": f"{folder}/a.exe", **order})
        self.assertEqual(got, [["Windows 10"], list(inside.WAYS), list(inside.WAYS)])

    def test_what_is_said_to_single_programs(self):
        """ImageGlass, a setup by Squirrel, and others."""
        with tempfile.TemporaryDirectory() as folder:
            place, got = pathlib.Path(folder), []
            starter = inside.Starter.__new__(inside.Starter)
            starter.quiet, starter.say = [], lambda **what: None
            starter.attempt = lambda command, *rest: got.append(command) or "worked"
            for name, content in (("ImageGlass.lnk", ""), ("systeminformer-3-setup.exe", ""), ("SystemInformer.exe", ""), ("Setup.exe", "%LocalAppData%\\SquirrelTemp")):
                (place / name).write_bytes(b"MZ" + content.encode("utf-16-le"))
                with mock.patch.object(inside, "LOG", place / "log"), mock.patch.object(inside, "wine"):
                    starter.start({"path": place / name})
                    starter.start({"path": place / name, "console": True})
        self.assertEqual([command[command.index(next(word for word in command if folder in word)) + 1:] for command in got[::2]],
                         [["/ShouldUseExplorerSortOrder=false"], ["-install", "-silent"], [], ["--silent"]])
        self.assertTrue(all(folder.replace("/", "\\") in command[-1] for command in got[1::2]))

    def test_quiet_msi_is_a_single_attempt(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "LOG", pathlib.Path(folder) / "log"):
            path = str(pathlib.Path(folder) / "A setup[64].msi")
            starter = inside.Starter.__new__(inside.Starter)
            starter.attempt, starter.say, starter.quiet = mock.Mock(return_value=""), mock.Mock(), []
            starter.start({"path": path, "quiet_msi": True, "installer": True})
            self.assertEqual(starter.attempt.call_count, 1)
            self.assertEqual(starter.attempt.call_args.args[0], ["wine", "msiexec", "/i", path, "/qn", "REBOOT=ReallySuppress"])
            self.assertEqual(len(starter.quiet), 1)
            starter.say.assert_not_called()
            starter.attempt.return_value = "worked"
            starter.start({"path": path})
            self.assertEqual(starter.attempt.call_args.args[0], ["wine", "msiexec", "/i", path])

    def test_temporary_installer_is_still_running(self):
        with subprocess.Popen([r"C:\Temp\is-123.TMP", "10"], executable="/bin/sleep") as child:
            try:
                self.assertIn(str(child.pid), inside.running())
            finally:
                child.terminate()

    def test_slow_missing_runtime_repaired_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "Setup.exe"
            path.touch()
            starter = inside.Starter.__new__(inside.Starter)
            starter.windows, starter.drawn_by_the_processor = dict, lambda: False
            starter.say, starter.quiet = mock.Mock(), []
            starter.get_net = mock.Mock(return_value=True)
            request = "https://aka.ms/dotnet-core-applaunch?framework=Microsoft.NETCore.App&framework_version=8.0.0&arch=x64"
            real = subprocess.Popen
            commands = iter([["sh", "-c", f"sleep .1; echo '{request}'; exit 1"], ["sleep", ".1"]])
            with mock.patch.multiple(inside, LOG=path.parent / "log", EARLY=.01, running=set), mock.patch.object(
                    subprocess, "Popen", side_effect=lambda argv, **kw: real(next(commands), **kw)):
                starter.start({"path": path, "installer": True})
            starter.get_net.assert_called_once_with(("x64", 8, ".NET"))
            self.assertEqual(len(starter.quiet), 1)
            starter.say.assert_not_called()

    def test_slow_installer_needs_a_window_or_installed_program(self):
        with tempfile.TemporaryDirectory() as folder:
            log = pathlib.Path(folder) / "log"
            log.touch()
            starter = inside.Starter.__new__(inside.Starter)
            starter.windows, starter.drawn_by_the_processor = dict, lambda: False
            with mock.patch.multiple(inside, LOG=log, EARLY=.01, LATE=.05, running=set):
                for code in (0, 1):
                    result = starter.attempt(["sh", "-c", f"sleep .1; exit {code}"], {}, folder, None, installer=True)
                    self.assertEqual(result, "quiet")
                self.assertEqual(starter.attempt(["sleep", ".1"], {}, folder, None), "worked")
                self.assertEqual(starter.attempt(["sleep", ".1"], {}, folder, None, console=True, installer=True), "worked")

    def test_a_crash_is_no_success(self):
        """Wine's own window about a crash stays for a while, and a program's helpers can stay for ever. Neither means that it worked."""
        with tempfile.TemporaryDirectory() as folder:
            place = pathlib.Path(folder)
            starter = inside.Starter.__new__(inside.Starter)
            starter.windows, starter.drawn_by_the_processor = dict, lambda: False
            crash = "echo 'wine: Unhandled stack overflow at address 1 (thread 2), starting debugger...'"
            with mock.patch.object(inside, "LOG", place / "log"), mock.patch.object(inside, "EARLY", .5), mock.patch.object(inside, "LEFT", .5), \
                    mock.patch.object(inside, "running", set):
                inside.LOG.write_text("")
                ends = [(starter.attempt(["sh", "-c", script], {}, folder, None), starter.crashed) for script in
                        (f"{crash}; sleep 1", "sleep 1", f"{crash}; exit 3", "sleep 1; exit 3", "exit 3", "true")]
                self.assertEqual(ends, [("", True), ("worked", False), ("", True), ("worked", False), ("", False), ("quiet", False)])
                # What an earlier try wrote doesn't count for the next one.
                self.assertEqual((starter.attempt(["sleep", "1"], {}, folder, None), starter.crashed), ("worked", False))
                with mock.patch.object(inside, "LATE", .7):
                    self.assertEqual(starter.attempt(["sh", "-c", f"sleep 1; {crash}"], {}, folder, None), "worked")
                helper = subprocess.Popen(["sleep", "30"])
                with mock.patch.object(inside, "running", mock.Mock(side_effect=[set()] + [{str(helper.pid)}] * 999)):
                    began = time.monotonic()
                    self.assertEqual((starter.attempt(["sh", "-c", crash], {}, folder, None), starter.crashed), ("", True))
                self.assertEqual(helper.wait(5), -9)
                self.assertLess(time.monotonic() - began, 5)
                helper = subprocess.Popen(["sleep", "30"])   # without a crash they are waited for, as before
                with mock.patch.object(inside, "running", mock.Mock(side_effect=[set()] + [{str(helper.pid)}] * 4 + [set()] * 99)):
                    self.assertEqual(starter.attempt(["true"], {}, folder, None), "worked")
                self.assertIsNone(helper.poll())
                helper.kill()
                helper.wait()

    def test_only_its_own_windows_count(self):
        """The screen shows the windows of all apps. Behind each seal the processes are counted from 1 again, so their numbers alone say nothing."""
        with tempfile.TemporaryDirectory() as folder:
            place = pathlib.Path(folder)
            (place / "Mapped.exe").write_bytes(bytes(5000))
            # As Wine runs a program: its file is mapped, and the first word is what it was started with. Many installers go on as a .tmp file.
            code = "import mmap, os, time; held = mmap.mmap(os.open(os.listdir()[0], os.O_RDONLY), 0, prot=mmap.PROT_READ); print(flush=True); time.sleep(60)"
            process = subprocess.Popen(["C:\\is-1.tmp\\İΟΔΟΣ Ü.tmp", "-c", code], executable=sys.executable, cwd=folder, stdout=subprocess.PIPE)
            self.addCleanup(lambda: (process.kill(), process.communicate()))
            process.stdout.readline()
            own, other = ("İοδοσ ü.tmp".encode(), process.pid), (b"other.exe", process.pid)   # small letters as Wine 11 makes them
            self.assertEqual([inside.runs_here(*of) for of in (own, (b"mapped.exe", process.pid), other, (b"", process.pid), (own[0], 1), (own[0], 0))],
                             [True, True, False, False, False, False])
            wines = subprocess.Popen(["C:\\windows\\system32\\wineboot.exe", "-c", code], executable=sys.executable, cwd=folder, stdout=subprocess.PIPE)
            self.addCleanup(lambda: (wines.kill(), wines.communicate()))
            wines.stdout.readline()
            self.assertEqual([inside.runs_here(name, wines.pid) for name in (b"wineboot.exe", b"mapped.exe")], [False, True])   # it says that Wine is not ready yet
            starter = inside.Starter.__new__(inside.Starter)
            starter.drawn_by_the_processor, starter.to_front = lambda: False, mock.Mock()
            with mock.patch.object(inside, "LOG", place / "log"), mock.patch.object(inside, "running", set), mock.patch.object(inside.Starter, "lacks_net", lambda _self: None):
                inside.LOG.touch()
                for before, *later, end in (({1: other}, "quiet"), ({}, {1: other}, "quiet"), ({1: own}, "worked"), ({}, {1: own}, "worked"),
                                            ({1: other}, {1: other, 2: own}, "worked"), ({1: other}, {}, {1: own}, "worked")):   # the last one got the number of one that closed
                    with self.subTest(before=before, later=later):
                        shown, said = iter([before, *later]), []
                        starter.windows = lambda: next(shown, [before, *later][-1])
                        self.assertEqual(starter.attempt(["sleep", ".7"], {}, folder, lambda: said.append(1)), end)
                        self.assertEqual(len(said), int(any(own in windows.values() for windows in later)))
            starter.to_front.assert_called_once_with()   # for the second start of what is open

    def test_when_nothing_is_open_any_more(self):
        """What has a window is open. What has none is waited for, because a program that was just closed needs some seconds to end."""
        starter, now = inside.Starter.__new__(inside.Starter), [0]
        clock = mock.Mock(monotonic=lambda: now[0], sleep=lambda seconds: now.append(now.pop() + seconds))
        for windows, ends, over, after in (({}, 0, True, 0), ({}, 2, True, 2), ({}, 99, False, 5), ({1: (b"other.exe", 2)}, 1, True, 1),
                                           ({1: (b"other.exe", 2), 2: (b"own.exe", 2)}, 99, False, 0), ({2: (b"own.exe", 2)}, 0, False, 0)):
            with self.subTest(windows=windows, ends=ends), mock.patch.object(inside, "time", clock), mock.patch.object(inside, "runs_here", lambda name, _number: name == b"own.exe"), \
                    mock.patch.object(inside, "running", lambda ends=ends: {"9"} if now[0] < ends else set()):
                now[0], starter.windows = 0, lambda windows=windows: windows
                self.assertEqual(starter.over(), over)
                self.assertAlmostEqual(now[0], after, delta=.5)

    def test_settings_are_written_once(self):
        with tempfile.TemporaryDirectory() as folder:
            place, written, note = pathlib.Path(folder), [], [""]
            (place / "windows/Fonts").mkdir(parents=True)
            with mock.patch.multiple(inside, HOME=place, DRIVE=place, wine=lambda *words: written.append(pathlib.Path(words[-1]).read_text())), \
                    mock.patch.object(inside.keyboard, "noted", lambda *_: note[0]):
                self.assertTrue(inside.settings())
                note[0] = written[0].partition('"Valcon settings"="')[2].partition('"')[0]
                self.assertFalse(inside.settings())
        self.assertEqual((len(written), len(note[0])), (1, 64))
        self.assertIn('[HKEY_LOCAL_MACHINE\\System\\CurrentControlSet\\Services\\winebus]\n"DisableHidraw"=dword:00000001\n', written[0])   # else a DualSense does nothing

    def test_fonts_that_valcon_adds_are_listed(self):
        """Wine leaves a font in its own folder out of the list that newer programs read. Without it, Chromium drew every letter slanted."""
        with tempfile.TemporaryDirectory() as folder:
            place, written = pathlib.Path(folder), []
            (place / "ours.ttf").write_bytes(b"ours")
            (place / "drive/windows/Fonts").mkdir(parents=True)
            (place / "drive/windows/Fonts/theirs.ttf").write_bytes(b"the real one")
            files = {"mine.ttf": (f"../../..{place}/ours.ttf", "Ours"), "theirs.ttf": (f"../../..{place}/ours.ttf", "Ours Bold"),
                     "none.ttf": (f"../../..{place}/missing.ttf", "Missing")}
            with mock.patch.object(inside, "HOME", place), mock.patch.object(inside, "DRIVE", place / "drive"), mock.patch.object(inside, "FONT_FILES", files), \
                    mock.patch.object(inside.keyboard, "noted", lambda *_: ""), \
                    mock.patch.object(inside, "wine", lambda *words: written.append(pathlib.Path(words[-1]).read_text())):
                inside.settings()
            self.assertEqual((place / "drive/windows/Fonts/mine.ttf").read_bytes(), b"ours")
            self.assertEqual((place / "drive/windows/Fonts/theirs.ttf").read_bytes(), b"the real one")
        for key in inside.FONT_LISTS:
            self.assertIn(f'[{key}]\n"Ours (TrueType)"="mine.ttf"\n\n', written[0])
        self.assertNotIn("Ours Bold", written[0])
        self.assertNotIn("Missing", written[0])
        self.assertEqual(len(inside.FONT_LISTS), 2)


class TestVulkan(unittest.TestCase):
    """The library of Vulkan is played here. With Mesa's real drivers this was tried by hand."""
    def works(self, *cards, instance=0):
        """cards: the version of Vulkan, the kind of card, and what its driver has."""
        def count(_instance, number, places):
            number._obj.value = len(cards)
            for n in range(len(places or ())):
                places[n] = n + 1
            return 0

        def device(card, wanted, _own, _device):
            wanted, (*_, has) = wanted._obj, cards[card.value - 1]
            names = ctypes.cast(wanted.field8, ctypes.POINTER(ctypes.c_char_p))[:wanted.field7]
            features = ctypes.cast(wanted.field9, ctypes.POINTER(ctypes.c_uint32))[:55]
            self.assertEqual([n for n, on in enumerate(features) if on], [40, 41])
            return 0 if set(names) <= set(has) else -7
        library = types.SimpleNamespace(vkCreateInstance=lambda create, *_: self.assertEqual(create._obj.field0, 1) or instance, vkEnumeratePhysicalDevices=count, vkCreateDevice=device,
                                        vkGetPhysicalDeviceProperties=lambda card, about: struct.pack_into("<5I", about, 0, cards[card.value - 1][0], 0, 0, 0, cards[card.value - 1][1]))
        with mock.patch.object(ctypes, "CDLL", return_value=library):
            return vulkan.works()

    def test_which_card_will_do(self):
        old, usual, new, everything = 1 << 22 | 2 << 12, 1 << 22 | 3 << 12 | 278, 1 << 22 | 4 << 12 | 305, (*vulkan.EXTENSIONS, b"VK_KHR_swapchain")
        for cards, works in (((), False), (((new, 2, everything),), True), (((new, 1, everything),), True), (((usual, 1, everything),), True), (((old, 1, everything),), False),
                             (((new, 4, everything),), False), (((usual, 2, everything[1:]),), False), (((old, 1, ()), (new, 4, everything), (new, 2, everything)), True)):
            with self.subTest(cards=cards):
                self.assertIs(self.works(*cards), works)
        self.assertIs(self.works((new, 2, everything), instance=-9), False)   # there is no driver at all


class TestControllers(unittest.TestCase):
    """What a program is shown of /dev/input. Devices that every Linux has stand in for those there, and a file that is locked for a keyboard."""

    @unittest.skipIf(os.getuid() == 0, "root can open everything")
    def test_controllers_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as folder:
            place, known = pathlib.Path(folder, "input"), pathlib.Path(folder, "data")
            for one in (place, known):
                one.mkdir()

            def add(name, device, *kinds):
                (place / name).symlink_to(f"/dev/{device}")
                number = os.stat(place / name).st_rdev
                (known / f"c{os.major(number)}:{os.minor(number)}").write_text("I:1\n" + "".join(f"E:ID_INPUT{kind}=1\n" for kind in ("", *kinds)))

            def shown():
                link, note, target, *rest = seal.controllers()
                self.assertEqual((link, target, (LIB / "valcon_windows" / pathlib.Path(note).name).read_text()), ("--symlink", "/run/host/container-manager", "valcon\n"))
                self.assertEqual(rest, [word for path in rest[1::3] for word in ("--dev-bind-try", path, path)])
                return [pathlib.Path(path).name for path in rest[1::3]]
            with mock.patch.multiple(seal, INPUT=place, UDEV=known):
                (keyboard := place / "event0").write_text("")
                keyboard.chmod(0)
                self.assertEqual(shown(), ["input"])   # also without a controller, because one may come later
                add("event1", "null", "_JOYSTICK")
                add("js0", "zero", "_JOYSTICK")
                add("js1", "full", "_KEY")   # everybody may read what Linux makes of a keyboard's wheel
                self.assertEqual(shown(), ["input"])
                for mode in (0o400, 0o200):   # someone in the group "input" could read what is typed, or type
                    keyboard.chmod(mode)
                    self.assertEqual(shown(), ["event1", "js0"])
                keyboard.chmod(0)
                self.assertEqual(shown(), ["input"])
                add("event2", "random", "_JOYSTICK", "_KEYBOARD")   # a keyboard that also passes for a controller
                self.assertEqual(shown(), ["event1", "js0"])
            with mock.patch.multiple(seal, INPUT=place / "none", UDEV=known / "none"):
                self.assertEqual(shown(), ["none"])


class TestProgress(Base):
    """What a start says about itself while it runs, and how little of it the one who reads it believes."""
    KEY = "a" * 24

    def setUp(self):
        super().setUp()
        self.place = pathlib.Path(progress.place())

    def note(self, called=None, **changes):
        """A note as a start in this very process writes it, with something changed."""
        about = {"side": "windows", "key": self.KEY, "name": "7-Zip", "step": "starting", "part": None, "way": "Wine",
                 "pid": os.getpid(), "born": progress.born(os.getpid()), "time": time.time(), **changes}
        self.place.mkdir(mode=0o700, exist_ok=True)
        path = self.place / (called or f"{about['side']}-{about['key']}-{about['pid']}.json")
        path.write_text(json.dumps(about))
        return path

    def launcher(self, body, side="windows", command=None):
        """Another process that says a step, and then does what the body says. It is called like the command that starts programs of its side."""
        code = f"import os, signal, sys, time; sys.path.insert(0, {str(pathlib.Path(apps.__file__).parents[1])!r}); from valcon_apps import progress\n" \
               f"steps = progress.Progress({side!r}, {self.KEY!r}, '7-Zip')\n{body}"
        script = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()), {"windows": "valcon-windows", "linux": "valcon-linux-app"}[side])
        script.write_text(code)
        child = subprocess.Popen(command or [sys.executable, "-I", str(script)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.assertEqual(child.stdout.readline(), "ready\n")
        return child

    def test_a_start_says_its_steps(self):
        with progress.Progress("windows", self.KEY, "7-Zip") as steps:
            self.assertEqual((progress.running(), self.place.exists()), ([], False))   # nothing is written before the first step
            steps.say("starting", way="Wine")
            (note,) = progress.running()
            self.assertEqual(note, {"side": "windows", "key": self.KEY, "name": "7-Zip", "step": "starting", "part": None, "way": "Wine",
                                    "pid": os.getpid(), "born": progress.born(os.getpid()), "time": note["time"]})
            self.assertAlmostEqual(note["time"], time.time(), delta=60)
            self.assertEqual((stat.S_IMODE(self.place.stat().st_mode), [(path.name, stat.S_IMODE(path.stat().st_mode)) for path in self.place.iterdir()]),
                             (0o700, [(f"windows-{self.KEY}-{os.getpid()}.json", 0o600)]))
            self.assertEqual(progress.words(note), ("7-Zip", "Starting it with Wine."))
            steps.name = "7-Zip 24"   # the program has said its own name meanwhile
            steps.say("open", way="Wine")
            self.assertEqual(progress.words(progress.running()[0]), ("7-Zip 24", "Open."))
        self.assertEqual((progress.running(), list(self.place.iterdir())), ([], []))
        steps.say("starting")   # it has ended, and says nothing more
        steps.end()
        self.assertEqual(list(self.place.iterdir()), [])
        for error in (ZeroDivisionError, SystemExit, KeyboardInterrupt):   # however it ends
            with self.assertRaises(error), progress.Progress("linux", self.KEY, "x") as steps:
                steps.say("unpacking")
                self.assertEqual(len(progress.running()), 1)
                raise error
            self.assertEqual(list(self.place.iterdir()), [])

    def test_a_download_does_not_write_all_the_time(self):
        clock, written, put = [1000.0], [], progress.put
        fake = types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: 5000 + clock[0])
        with mock.patch.object(progress, "time", fake), mock.patch.object(progress, "put", lambda *about: (written.append(about[1]), put(*about))), \
                progress.Progress("windows", self.KEY, "7-Zip") as steps:
            steps.say("proton")
            for piece in range(1, 641):   # 64 pieces in a second, for ten seconds
                clock[0] += 1 / 64
                steps.say("proton", piece / 640)
            self.assertEqual(len(written), 41)   # four in a second
            note = progress.running()[0]
            self.assertEqual((note["part"], note["time"], progress.words(note)[1]), (1.0, 6000.0, f"Getting Proton, {support.PROTON_MB} MB. This is needed only once."))
            for part, kept in ((.5, .5), (7, 1.0), (-1, 0.0), (1e400, 1.0), ("half", None), (.25, .25), (float("nan"), None), (.123456, .123), ([], None)):
                clock[0] += 1
                steps.say("proton", part)
                self.assertEqual(progress.running()[0]["part"], kept)
            clock[0] += 1
            steps.say("proton", None)   # the same as before, so nothing is written
            steps.say("starting", way="Proton")
            self.assertEqual((len(written), progress.running()[0]["time"], progress.running()[0]["part"]), (51, 6020.0, None))

    def test_a_download_is_heard(self):
        heard = []
        with addon.telling(heard.append):
            addon.tell(.5, "Downloading")
            with addon.span(.5, 1), addon.telling(lambda share: heard.append(-share)):
                addon.tell(.5, "Unpacking")
            addon.tell(1, "Unpacking")
        addon.tell(.3, "Downloading")
        self.assertEqual(heard, [.5, -.75, 1])

    def test_nothing_it_is_told_stops_a_start(self):
        for side, key in (("windows", "x"), ("mac", self.KEY), ("windows", None), (None, self.KEY), ("linux", "A" * 24), ("linux", "../" * 8), ("linux", self.KEY + "\n")):
            with progress.Progress(side, key, "x") as steps:
                steps.say("starting")
        self.assertFalse(self.place.exists())
        with progress.Progress("windows", self.KEY, "x") as steps:
            for step in ("dancing", "", None, 7, ["starting"]):
                steps.say(step)
            self.assertFalse(self.place.exists())
            steps.say("starting", way="Vodka")
            self.assertEqual(progress.running()[0]["way"], "")
            steps.name = None
            steps.say("open", way=7)
            self.assertEqual(progress.words(progress.running()[0]), ("None", "Open."))
        progress.SILENT.say("starting")
        progress.SILENT.end()
        self.assertEqual(list(self.place.iterdir()), [])

    def test_a_place_that_can_not_be_written(self):
        """The start goes on without its notes."""
        def start():
            with progress.Progress("windows", self.KEY, "x") as steps:
                steps.say("starting", way="Wine")
                steps.say("open", way="Wine")
                return progress.running()
        for name in ("other", "linked", "taken", "shut", "closed/valcon-run"):
            (HOME / name).mkdir(parents=True)
        (HOME / "file").write_text("x")
        (HOME / "linked/valcon-run").symlink_to(HOME / "other")
        (HOME / "taken/valcon-run").write_text("x")
        for name in ("shut", "closed/valcon-run"):
            (HOME / name).chmod(0o500)
            self.addCleanup((HOME / name).chmod, 0o700)
        for place in ("missing", "file", "linked", "taken", "shut", "closed", "/dev/null", "/proc/1"):
            with self.subTest(place=place), mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(HOME / place)):
                self.assertEqual((start(), progress.stop("windows", self.KEY), progress.ended("windows", self.KEY, 0)), ([], None, True))
        self.assertEqual((list((HOME / "other").iterdir()), (HOME / "taken/valcon-run").read_text()), ([], "x"))   # and no link is followed
        with mock.patch.dict(os.environ):
            del os.environ["XDG_RUNTIME_DIR"]   # then it is where the system has it for this user
            self.assertEqual((len(start()), progress.place()), (1, f"/run/user/{os.getuid()}/valcon-run"))

    def test_a_note_is_whole_or_the_one_before(self):
        with progress.Progress("windows", self.KEY, "x") as steps:
            steps.say("starting", way="Wine")
            with mock.patch.object(os, "write", return_value=5):   # the disk is full
                steps.say("net")
            self.assertEqual([note["step"] for note in progress.running()], ["starting"])
            with mock.patch.object(os, "write", side_effect=OSError(28, "No space left on device")):
                steps.say("again", way="Proton")
            self.assertEqual(([note["step"] for note in progress.running()], len(list(self.place.iterdir()))), (["starting"], 2))
            steps.say("open", way="Proton")
            self.assertEqual([note["step"] for note in progress.running()], ["open"])
        self.assertEqual(list(self.place.iterdir()), [])   # and the half one is gone too

    def test_a_reader_believes_nothing(self):
        me, mine = os.getpid(), progress.born(os.getpid())
        with subprocess.Popen(["true"]) as over:
            pass
        # No running start can be behind these, so they go.
        for why, changes in (("its process has ended", {"pid": over.pid}), ("another process has its number now", {"born": mine + 1}), ("born", {"born": str(mine)}),
                             ("born", {"born": mine + .5}), ("born", {"born": None}), ("born", {"born": -1}), ("born", {"born": True}), ("pid", {"pid": str(me)}),
                             ("pid", {"pid": True}), ("pid", {"pid": 0}), ("pid", {"pid": -me}), ("pid", {"pid": 1 << 22}), ("pid", {"pid": float(me)}),
                             ("the name says another side", {"side": "linux", "called": f"windows-{self.KEY}-{me}.json"}), ("no side", {"side": "mac"}),
                             ("the name says another program", {"key": "b" * 24, "called": f"windows-{self.KEY}-{me}.json"}), ("no key", {"key": "B" * 24}),
                             ("the name says another process", {"called": f"windows-{self.KEY}-{over.pid}.json"}), ("no name", {"called": "x.json"}),
                             ("more in the name", {"called": f"windows-{self.KEY}-{me}-1.json"}), ("more in the name", {"called": f"windows-{self.KEY}-0{me}.json"})):
            with self.subTest(why=why, changes=changes):
                path = self.note(**changes)
                self.assertEqual((progress.running(), path.exists()), ([], False))
        for why, text in (("empty", b""), ("cut off", b'{"side": "windows", "key"'), ("a list", b"[]"), ("nothing", b"null"), ("text", b'"windows"'), ("no letters", b"\xff\xfe\x00"),
                          ("very deep", b"[" * 4000), ("too large", self.note().read_bytes().ljust(progress.LARGEST + 1)), ("far too large", bytes(1 << 20))):
            with self.subTest(why=why):
                path = self.note()
                path.write_bytes(text)
                self.assertEqual((progress.running(), path.exists()), ([], False))
        # A start may be behind these, perhaps one of a newer Valcon: they stay, and are not shown.
        for changes in ({"step": "dancing"}, {"step": 7}, {"step": None}, {"step": ["starting"]}, {"way": "Vodka"}, {"way": None}, {"way": 1}, {"part": "half"}, {"part": 2}, {"part": -.1},
                        {"part": True}, {"part": float("nan")}, {"part": [.5]}, {"name": 7}, {"name": None}, {"name": ["7-Zip"]}, {"time": "now"}, {"time": -1}, {"time": float("nan")},
                        {"time": float("inf")}, {"time": 1e12}, {"time": True}, {"time": None}):
            with self.subTest(changes=changes):
                path = self.note(**changes)
                self.assertEqual((progress.running(), path.exists()), ([], True))
        # And these are right.
        for changes in ({"part": 0}, {"part": 1}, {"part": .5}, {"way": ""}, {"way": "Proton"}, {"time": 0}, {"more": "of a newer Valcon"}, {"step": "open"}):
            with self.subTest(changes=changes):
                (note,) = (self.note(**changes), progress.running())[1]
                self.assertEqual(note, {"side": "windows", "key": self.KEY, "name": "7-Zip", "step": "starting", "part": None, "way": "Wine", "pid": me, "born": mine,
                                        "time": note["time"], **{word: value for word, value in changes.items() if word != "more"}})
        path = self.note()
        path.write_bytes(path.read_bytes().ljust(progress.LARGEST))
        self.assertEqual(len(progress.running()), 1)

    def test_a_reader_follows_no_link_and_waits_for_nothing(self):
        real, elsewhere = self.note(), HOME / "note.json"
        elsewhere.write_bytes(real.read_bytes())
        real.unlink()
        real.symlink_to(elsewhere)
        self.assertEqual((progress.running(), real.is_symlink(), json.loads(elsewhere.read_text())["step"]), ([], False, "starting"))
        os.mkfifo(real)
        self.assertEqual((progress.running(), real.exists()), ([], False))
        real.mkdir()
        (real / "inside").touch()
        self.assertEqual((progress.running(), (real / "inside").exists()), ([], True))
        # What is no note is left alone, except half a note that nobody finishes any more.
        (self.place / "words.txt").write_text("x")
        fresh, old = self.place / f"linux-{self.KEY}-1.json.new", self.place / f"linux-{self.KEY}-2.json.new"
        for path in (fresh, old):
            path.write_text("{")
        os.utime(old, (time.time() - 3600,) * 2)
        self.assertEqual((progress.running(), sorted(path.name for path in self.place.iterdir())), ([], sorted([real.name, "words.txt", fresh.name])))
        # A whole folder of them is not read to the end.
        shutil.rmtree(self.place)
        for number in range(progress.MOST + 5):
            self.note(key=f"{number:024x}")
        self.assertEqual(len(progress.running()), progress.MOST)

    def test_a_name_from_outside_is_cleaned(self):
        self.note(name="7-Zip\x1b[31m\u202e\u200f\nfor\tyou\x00\ud83d " + "x" * 100)
        (note,) = progress.running()
        self.assertEqual((note["name"], progress.words(note)[0]), (("7-Zip [31m for you " + "x" * 100)[:60],) * 2)
        self.note(name=" \n\x00 ")
        self.assertEqual(progress.words(progress.running()[0]), ("App", "Starting it with Wine."))
        self.assertEqual(progress.words({"name": "a\x1b]0;b\x07\nc", "step": "open"}), ("a ]0;b c", "Open."))

    def test_the_oldest_first_and_only_the_living(self):
        other = self.launcher("print('ready', flush=True); time.sleep(60)")
        self.note(key="b" * 24)
        later = self.note(pid=other.pid, born=progress.born(other.pid))
        self.assertEqual([(note["pid"], note["key"]) for note in progress.running()], [(os.getpid(), "b" * 24), (other.pid, self.KEY)])
        other.kill()
        os.waitid(os.P_PID, other.pid, os.WEXITED | os.WNOWAIT)   # it has ended, and nobody has asked yet how
        self.assertEqual(([note["pid"] for note in progress.running()], later.exists(), progress.born(other.pid)), ([os.getpid()], False, None))

    def test_only_a_command_that_starts_programs_is_one(self):
        """Every program of the user that is not sealed can write into the folder, and so can name any process in a note. A note counts only if
        that process is one of the commands that start programs: nothing else is shown as a start, and nothing else is ever told to end."""
        folder = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        sleep = "import time; print('ready', flush=True); time.sleep(60)"
        for name in (*progress.LAUNCHERS, "valcon-windows.py", "my-valcon-windows", "valcon-store", "notes.py"):
            (folder / name).write_text(sleep)
        command = str(folder / "valcon-windows")

        def process(words, **how):
            child = subprocess.Popen(words, stdout=subprocess.PIPE, text=True, **how)
            for tidy in (child.stdout.close, child.wait, child.kill):
                self.addCleanup(tidy)
            return child
        for words in (["sleep", "60"], ["tail", "-f", command],   # any program, and one that only has the command's file open
                      [sys.executable, "-c", sleep, command], [sys.executable, str(folder / "notes.py"), command],   # Python that runs something else
                      [sys.executable, "-I", "-c", sleep], [sys.executable, "-I", str(folder / "valcon-windows.py")],
                      [sys.executable, str(folder / "my-valcon-windows")], [sys.executable, str(folder / "valcon-store")]):
            with self.subTest(words=words):
                other = process(words)
                if words[0] == sys.executable:
                    self.assertEqual(other.stdout.readline(), "ready\n")
                self.assertFalse(progress.launcher(other.pid))
                note = self.note(pid=other.pid, born=progress.born(other.pid))
                self.assertEqual((progress.running(), note.exists()), ([], False))   # no start can have written it, so it goes
                self.note(pid=other.pid, born=progress.born(other.pid))
                self.assertEqual((progress.stop("windows", self.KEY, patience=0), progress.ended("windows", self.KEY, 0), other.poll()), (None, True, None))
                other.kill()
        for words, how in (([sys.executable, "-I", command], {}), ([sys.executable, command, "open", "x.exe"], {}), ([sys.executable, "valcon-windows"], {"cwd": folder}),
                           ([sys.executable, "-I", str(folder / "valcon-linux-app")], {}), ([sys.executable, "-I", str(folder / "valcon-open")], {})):
            with self.subTest(words=words):
                other = process(words, **how)
                self.assertEqual(other.stdout.readline(), "ready\n")
                self.assertTrue(progress.launcher(other.pid))
                self.note(pid=other.pid, born=progress.born(other.pid))
                self.assertEqual([note["pid"] for note in progress.running()], [other.pid])
                self.assertEqual((progress.stop("windows", self.KEY, patience=5), other.wait()), (True, -signal.SIGTERM))
        self.assertEqual((progress.launcher(other.pid), progress.launcher(0), progress.launcher(1 << 22), progress.launcher("x")), (False,) * 4)   # one that is gone, and none

    def test_words(self):
        for step in progress.STEPS:
            for way in progress.WAYS:
                title, text = progress.words({"name": "7-Zip", "step": step, "way": way})
                self.assertEqual((title, text[-1], "!" in text, "{" in text, "\n" in text, text[0].isupper()), ("7-Zip", ".", False, False, False, True), text)
        said = {(step, way): progress.words({"name": "7-Zip", "step": step, "way": way})[1] for step, way in (("proton", ""), ("starting", "Wine"), ("starting", "Proton"),
                                                                                                                   ("starting", ""), ("again", "Proton"), ("open", "Wine"), ("support", ""))}
        self.assertEqual(said, {("proton", ""): f"Getting Proton, {support.PROTON_MB} MB. This is needed only once.", ("starting", "Wine"): "Starting it with Wine.",
                                ("starting", "Proton"): "Starting it with Proton.", ("starting", ""): "Starting it.", ("again", "Proton"): "It did not run in Wine. Trying it with Proton.",
                                ("open", "Wine"): "Open.", ("support", ""): f"Getting Windows support, {support.DOWNLOAD_MB} MB. This is needed only once."})
        for odd in ({}, {"step": "dancing"}, {"step": None, "name": None}, {"step": ["open"], "way": ["Wine"]}):
            self.assertEqual(progress.words(odd)[1], "")
        self.assertEqual(progress.words({"step": "starting", "way": "Vodka"}), ("App", "Starting it."))

    def test_one_form_of_key_on_both_sides(self):
        from valcon_linux import apps as linux
        for key in ("a" * 24, "0123456789abcdef01234567", "A" * 24, "a" * 23, "a" * 25, "g" * 24, "a" * 23 + "\n", "a" * 24 + "\n", "\uff10" * 24, "", " " * 24, "../" * 8):
            good = []
            for side in (apps, linux):
                try:
                    good.append(bool(side.App(key)))
                except Problem:
                    good.append(False)
            self.assertEqual(good, [progress.is_key(key)] * 2, key)
        self.assertEqual([progress.is_key(key) for key in (None, 7, b"a" * 24, ["a"] * 24)], [False] * 4)

    def test_what_is_kept_of_a_failure(self):
        kept = progress.failed("7-Zip\ndid not start\x1b[0m", "It needs help.dll,\twhich is not here. " + "x" * 500, pathlib.Path("/home/a/7z.exe"))
        self.assertEqual((kept["title"], kept["text"], kept["file"], type(kept["time"])), ("7-Zip did not start [0m", ("It needs help.dll, which is not here. " + "x" * 500)[:400], "/home/a/7z.exe", int))
        self.assertAlmostEqual(kept["time"], time.time(), delta=60)
        self.assertEqual((progress.failure({"failed": kept}), progress.failed("a", "b")["file"]), (kept, ""))
        self.assertEqual((kept["folder"], progress.failed("a", "b", "/home/a/b/c.exe", pathlib.Path("/home/a"))["folder"]), ("", "/home/a"))
        for odd in (7, None, "x" * 5000):   # an older Valcon did not keep it
            self.assertEqual(progress.failure({"failed": {**kept, "folder": odd}}), kept)
        self.assertEqual(progress.failure({"failed": {word: kept[word] for word in ("title", "text", "time", "file")}}), kept)
        self.assertEqual(json.loads(json.dumps(kept)), kept)
        self.assertEqual(progress.failure({"failed": {**kept, "title": "a\u202eb\nc", "more": 1}}), {**kept, "title": "a b c"})
        for odd in (None, [], {}, {"failed": None}, {"failed": "words"}, {"failed": {}}, {"failed": {**kept, "title": 7}}, {"failed": {**kept, "text": None}}, {"failed": {**kept, "time": "now"}},
                    {"failed": {**kept, "time": -1}}, {"failed": {**kept, "time": True}}, {"failed": {**kept, "time": float("nan")}}, {"failed": {**kept, "file": 7}},
                    {"failed": {**kept, "file": "x" * 5000}}, {"failed": [kept]}):
            self.assertIsNone(progress.failure(odd), odd)

    def test_stop_lets_a_start_tidy_up(self):
        body = "progress.unwind_on_stop()\nwith steps:\n    steps.say('preparing')\n" \
               "    try:\n        print('ready', flush=True)\n        time.sleep(60)\n    finally: print('tidied', progress.stopped(), flush=True)\n"
        self.assertEqual((progress.stop("windows", self.KEY), progress.ended("windows", self.KEY, 0), progress.stopped()), (None, True, False))
        one, two = self.launcher(body), self.launcher(body)   # the same program twice, as one for Linux may run
        self.assertEqual(([note["step"] for note in progress.running()], progress.ended("windows", self.KEY, 0), progress.stop("linux", self.KEY)), (["preparing"] * 2, False, None))
        self.assertIs(progress.stop("windows", self.KEY), True)
        self.assertEqual(list(self.place.iterdir()), [])   # each took its own note away
        self.assertEqual([(child.wait(), child.stdout.read()) for child in (one, two)], [(0, "tidied True\n")] * 2)
        self.assertEqual((progress.stop("windows", self.KEY), progress.ended("windows", self.KEY, 0)), (None, True))

    def test_stop_ends_one_that_does_not_listen(self):
        child = self.launcher("signal.signal(signal.SIGTERM, signal.SIG_IGN); steps.say('starting'); print('ready', flush=True); time.sleep(60)")
        self.assertIs(progress.stop("windows", self.KEY, patience=.2), True)
        self.assertEqual((child.wait(), len(list(self.place.iterdir())), progress.running(), list(self.place.iterdir())), (-signal.SIGKILL, 1, [], []))

    def test_the_second_order_to_end_does_not_cut_the_tidying_short(self):
        flag = HOME / "flag"
        child = self.launcher(f"progress.unwind_on_stop(); steps.say('starting')\ntry: print('ready', flush=True); time.sleep(60)\nfinally:\n    print('tidying', flush=True)\n"
                              f"    while not os.path.exists({str(flag)!r}): time.sleep(.01)\n    steps.end(); print('tidied', flush=True)")
        child.send_signal(signal.SIGTERM)
        self.assertEqual(child.stdout.readline(), "tidying\n")
        child.send_signal(signal.SIGTERM)
        flag.touch()
        self.assertEqual((child.stdout.readline(), child.wait(), list(self.place.iterdir())), ("tidied\n", 0, []))

    def test_stop_ends_nothing_that_is_not_surely_the_start(self):
        other = self.launcher("print('ready', flush=True); time.sleep(60)")
        real = progress.born(other.pid)
        self.note(pid=other.pid, born=real + 1)   # another process has got the number of a start that is over
        mine = self.note()   # and this one names the very process that asks
        self.assertEqual((progress.stop("windows", self.KEY, patience=0), other.poll(), progress.ended("windows", self.KEY, 0)), (None, None, True))
        mine.unlink()
        self.note(pid=other.pid, born=real)
        answers = iter((real, real + 1))   # and here it gets the number between the look at the note and the order to end
        with mock.patch.object(progress, "born", lambda pid: next(answers)):
            self.assertIsNone(progress.stop("windows", self.KEY, patience=0))
        answers = iter((True, False))   # and here that number belongs to something else than a start by then
        with mock.patch.object(progress, "launcher", lambda pid: next(answers)):
            self.assertIsNone(progress.stop("windows", self.KEY, patience=0))
        self.assertEqual((other.poll(), len(progress.running())), (None, 1))


class TestDownloads(Base):
    def test_vc_cache_rechecks_bytes_and_downloads_each_architecture_once(self):
        from concurrent.futures import ThreadPoolExecutor
        payloads = {name: name.encode() for name in support.VC_HASHES}
        hashes = {name: hashlib.sha256(data).hexdigest() for name, data in payloads.items()}
        def download(url, checksum, target):
            self.assertEqual(checksum, hashes[target.name])
            self.assertEqual(url, support.VC_RELEASE + checksum.upper() + "/" + target.name)
            target.write_bytes(payloads[target.name])
        with mock.patch.object(support, "VC_HASHES", hashes), mock.patch.object(support, "download", side_effect=download) as get:
            with ThreadPoolExecutor(2) as pool:
                one, two = pool.submit(support.add_vc), pool.submit(support.add_vc)
                self.assertEqual(one.result(5), two.result(5))
            self.assertEqual(get.call_count, 2)
            self.assertTrue(support.vc_ready())
            damaged = support.vc_place() / next(iter(hashes))
            damaged.write_bytes(b"not verified")
            self.assertFalse(support.vc_ready())
            support.add_vc()
            self.assertEqual(get.call_count, 3)
            damaged.unlink()
            damaged.symlink_to("/dev/null")
            self.assertFalse(support.vc_ready())
            support.add_vc()
            self.assertTrue(support.vc_ready())
            self.assertFalse(damaged.is_symlink())
            self.assertEqual(get.call_count, 4)

    def test_vc_execution_uses_only_verified_files_and_offline_seal(self):
        payload = b"test"
        hashes = {name: hashlib.sha256(payload).hexdigest() for name in support.VC_HASHES}
        with mock.patch.object(support, "VC_HASHES", hashes):
            for name in hashes:
                (support.vc_place() / name).write_bytes(payload)
            process = mock.MagicMock()
            process.__enter__.return_value = process
            process.wait.return_value = 0
            with mock.patch.object(seal, "command", return_value=["sealed"]) as command, mock.patch.object(seal, "start", return_value=process):
                self.assertTrue(support.install_vc(HOME / "engine", HOME / "prefix"))
                self.assertEqual(command.call_args.args[2], [*seal.INSIDE, "vc14"])
                self.assertEqual(set(command.call_args.kwargs), {"files"})
                self.assertEqual({f.name for f in command.call_args.kwargs["files"]}, set(hashes))
                process.wait.assert_called_once_with(300)
                (support.vc_place() / next(iter(hashes))).write_bytes(b"corrupt")
                with self.assertRaisesRegex(Problem, "verification"):
                    support.install_vc(HOME / "engine", HOME / "prefix")
                command.assert_called_once()

    def test_vc_rejects_unverified_download(self):
        with mock.patch.object(support, "download", side_effect=lambda url, checksum, path: path.write_bytes(b"wrong bytes")), self.assertRaisesRegex(Problem, "verification"):
            support.add_vc()
        self.assertFalse(support.vc_ready())
        self.assertFalse(list(support.vc_place().glob("*.exe")))

    def generation(self, name, managed=False):
        base = support.PLACE / name
        (base / "home").mkdir(parents=True)
        (base / "wine").mkdir()
        (base / "wine/engine").write_text(name)
        if managed:
            (base / support.MANAGED).touch()
        return base

    def test_publish_keeps_live_runtime_until_last_lease(self):
        for kind, proton in (("support", False), ("proton", True)):
            with self.subTest(kind=kind):
                old = self.generation(f"{kind}-old", managed=True)
                legacy = self.generation(f"{kind}-legacy")
                staged = self.generation(f"candidate-{kind}")
                with support.use(old, proton=proton), mock.patch.object(support, "VERSION" if not proton else "PROTON_VERSION", "new"):
                    with support.use(old, proton=proton):
                        support.publish(staged, kind, "new")
                        self.assertTrue((old / support.RETIRED).is_file())
                        self.assertEqual((old / "wine/engine").read_text(), old.name)
                        self.assertEqual(support.ready(proton=proton).name, f"{kind}-new")
                        support.tidy()
                        self.assertTrue(old.exists())
                    self.assertTrue(old.exists())
                self.assertFalse(old.exists())
                self.assertTrue(legacy.exists())
                with mock.patch.object(support, "VERSION" if not proton else "PROTON_VERSION", "new"):
                    with support.use(old, proton=proton) as selected:
                        self.assertEqual(selected.name, f"{kind}-new")

    def test_same_version_cannot_replace_a_running_generation(self):
        base = self.generation("support-version", managed=True)
        candidate = self.generation("candidate")
        with support.use(base):
            support.publish(candidate, "support", "version")
            self.assertEqual((base / "wine/engine").read_text(), base.name)
        self.assertTrue(candidate.exists())
        self.assertTrue(base.exists())

    def test_app_keeps_its_runtime_while_a_new_one_is_published(self):
        base = self.generation("support-old", managed=True)
        candidate = self.generation("candidate")
        app = self.app(runtime_base=base.name, programs=[{"name": "App", "path": "app.exe", "way": "Windows 10", "game": 0}])
        app.home.mkdir()
        order = {"path": "app.exe", "program": 0, "way": None}
        def look_after(app, this, running, *args):
            self.assertEqual(running, base)
            support.publish(candidate, "support", "new")
            self.assertTrue((running / support.RETIRED).is_file())
            self.assertTrue((running / "wine/engine").is_file())
        with mock.patch.object(apps, "ask", return_value=None), mock.patch.object(apps, "layer", return_value=(base, order)), \
                mock.patch.object(apps, "look_after", side_effect=look_after) as running:
            apps.run(app, order)
        running.assert_called_once()
        self.assertFalse(base.exists())

    def test_tidy_reclaims_retired_generation_after_launcher_dies(self):
        base = self.generation("support-old", managed=True)
        candidate = self.generation("candidate")
        code = f"import sys, time; sys.path.insert(0, {str(pathlib.Path(apps.__file__).parents[1])!r}); from valcon_windows import support\n" \
               "with support.use(support.PLACE / 'support-old'): print('ready', flush=True); time.sleep(60)"
        with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE) as other:
            self.assertEqual(other.stdout.readline().strip(), b"ready")
            try:
                support.publish(candidate, "support", "new")
                support.tidy()
                self.assertTrue(base.exists())
            finally:
                other.kill()
        support.tidy()
        self.assertFalse(base.exists())

    def test_wine_download_is_single_flight(self):
        entered, finish = threading.Event(), threading.Event()
        def fetch():
            entered.set()
            self.assertTrue(finish.wait(5))
            self.generation(f"support-{support.VERSION}")
        with mock.patch.object(support, "fetch_wine", side_effect=fetch) as get:
            first = threading.Thread(target=support.add)
            second = threading.Thread(target=support.add)
            first.start()
            try:
                self.assertTrue(entered.wait(5))
                second.start()
            finally:
                finish.set()
                first.join(5)
                second.join(5)
            self.assertFalse(first.is_alive() or second.is_alive())
            get.assert_called_once()

    def test_one_that_was_cut_off_goes_away(self):
        code = f"import sys, time; sys.path.insert(0, {str(pathlib.Path(apps.__file__).parents[1])!r}); from valcon_windows import support\n" \
               "with support.fresh() as new: (new / 'part').touch(); print(flush=True); time.sleep(60)"
        support.PLACE.mkdir(parents=True)
        with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE) as other:
            other.stdout.readline()
            support.tidy()   # it is still in use
            self.assertEqual(len(list(support.PLACE.glob("new-*/part"))), 1)
            other.kill()
        self.assertEqual(len(list(support.PLACE.glob("new-*/part"))), 1)
        with mock.patch.object(support, "download", side_effect=support.Problem("cut off")), self.assertRaises(support.Problem):
            support.add_proton()
        self.assertEqual([path.name for path in support.PLACE.iterdir()], ["proton.lock"])


class TestNet(Base):
    def test_which_version(self):
        for kind, wanted, versions in (("x64", 3, [8]), ("x64", 8, [8]), ("x86", 9, [8, 10]), ("x64", 11, []), ("arm64", 8, [])):
            self.assertEqual(support.net_missing(kind, wanted), versions)

    def test_two_apps_share_one_dependency_download(self):
        from concurrent.futures import ThreadPoolExecutor
        entered, finish = threading.Event(), threading.Event()
        def fetch(kind, version):
            entered.set()
            self.assertTrue(finish.wait(5))
            for part, name in support.NET_FILES.items():
                path = support.net() / kind / support.NET_LOCATIONS[part] / support.NET_VERSIONS[version] / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
        with mock.patch.object(support, "fetch_net", side_effect=fetch) as get, ThreadPoolExecutor(2) as pool:
            one = pool.submit(support.add_net, "x64", 10)
            try:
                self.assertTrue(entered.wait(5))
                two = pool.submit(support.add_net, "x64", 10)
            finally:
                finish.set()
            one.result(timeout=5)
            two.result(timeout=5)
            get.assert_called_once_with("x64", 10)
        self.assertEqual(support.net_missing("x64", 9), [8])

    def test_its_parts_land_where_programs_look(self):
        def package(url, checksum, target):
            self.assertIn(checksum, support.NET["x86", 8].values())
            self.assertRegex(url, r"^https://api\.nuget\.org/v3-flatcontainer/microsoft\.(netcore|windowsdesktop)\.app\.runtime\.win-x86/")
            with zipfile.ZipFile(target, "w") as archive:
                for name in (f"runtimes/win-x86/lib/net8.0/{support.NET_FILES['netcore' if 'netcore' in url else 'windowsdesktop']}", "runtimes/win-x86/lib/net8.0/A.dll", "runtimes/win-x86/native/hostfxr.dll", "LICENSE.TXT", "runtimes/win-x86/lib/../../../../evil"):
                    archive.writestr(name, "x")
        number = support.NET_VERSIONS[8]
        # A previous interrupted/partial cache with just the host must not appear ready.
        host = support.net() / "x86" / "host/fxr" / number / "hostfxr.dll"
        host.parent.mkdir(parents=True)
        host.write_text("keep")
        self.assertEqual(support.net_missing("x86", 8), [8])
        with mock.patch.object(support, "download", side_effect=package) as get:
            support.add_net("x86", 8)
            support.add_net("x86", 8)
            self.assertEqual(get.call_count, 2)
            # Repair a missing component, retaining the files already in place.
            desktop = support.net() / "x86" / support.NET_LOCATIONS["windowsdesktop"] / number / support.NET_FILES["windowsdesktop"]
            desktop.unlink()
            self.assertEqual(support.net_missing("x86", 8), [8])
            support.add_net("x86", 8)
            self.assertEqual(get.call_count, 4)
        self.assertEqual(host.read_text(), "keep")
        found = {str(path.relative_to(support.net() / "x86")) for path in (support.net() / "x86").rglob("*") if path.is_file()}
        version = support.NET_VERSIONS[8]
        self.assertEqual(found, {f"host/fxr/{version}/hostfxr.dll"} | {f"shared/{name}/{version}/{file}" for part, name in support.NET_PARTS.items() for file in ("A.dll", "evil", support.NET_FILES[part])})
        self.assertEqual([path.name for path in support.PLACE.iterdir()], ["dotnet"])
        self.assertEqual(support.net_missing("x86", 9), [10])


@unittest.skipIf(subprocess.run(["bwrap", "--unshare-user", "--unshare-all", "--ro-bind", "/", "/", "true"], capture_output=True).returncode, "needs bubblewrap")
class TestSeal(Base):
    @classmethod
    def setUpClass(cls):
        try:
            subprocess.run(["true"], preexec_fn=seal.close_sockets_and_keys, check=True)
        except subprocess.SubprocessError:
            raise unittest.SkipTest("needs Linux 6.12") from None

    def setUp(self):
        super().setUp()
        base = support.PLACE / f"support-{support.VERSION}"
        (base / "wine/bin").mkdir(parents=True)
        (base / "home/.wine/drive_c").mkdir(parents=True)
        (base / "wine/share/wine").mkdir(parents=True)
        (base / "wine/share/wine/wine.inf").touch()
        os.utime(base / "wine/share/wine/wine.inf", (5, 5))
        (base / "home/.wine/.update-timestamp").write_text("5\n")
        (HOME / "engagements/acme").mkdir(parents=True)
        self.bus = HOME / "bus"
        with (base / "wine/bin/wine").open("w") as file:
            file.write(WINE.replace("REAL_HOME", home.name).replace("BUS", str(self.bus)))
        (base / "wine/bin/wineserver").write_text("#!/bin/sh\n")
        for name in ("wine", "wineserver"):
            (base / "wine/bin" / name).chmod(0o755)
        if not pathlib.Path(seal.INSIDE[2]).exists():
            self.skipTest("needs Valcon's files in /usr/lib")

    @staticmethod
    def add_proton():
        """The play Wine again, in the form that Proton has."""
        shutil.copytree(support.ready(), base := support.PLACE / f"proton-{support.PROTON_VERSION}")
        (base / "wine/lib/wine/i386-unix").mkdir(parents=True)

    def test_shared_runtime_dependency_can_switch_both_directions(self):
        self.add_proton()
        for name, initial, expected in (("needsvc.exe", None, "Proton"), ("needsdx.exe", "Proton", "Windows 10")):
            with self.subTest(name=name):
                path = self.file(name, subsystem=3, product=name)
                app = apps.of_file(path)
                app.place.mkdir(parents=True, exist_ok=True)
                if initial:
                    app.save(way=initial)
                with mock.patch.object(apps, "repair_vc", return_value=False):
                    apps.open_file(path)
                installed = apps.of_file(path)
                self.assertEqual(installed.known.get("way"), expected)
                self.assertEqual(installed.known.get("missing"), "")
                self.assertIsNone(progress.failure(installed.known))

    def test_pinned_vc_repairs_missing_dependency_in_same_seal(self):
        path = self.file("needsvc.exe", subsystem=3, product="Needs VC")
        payload = b"test-only installer, never Microsoft bytes"
        hashes = {name: hashlib.sha256(payload).hexdigest() for name in support.VC_HASHES}
        def download(url, checksum, target):
            target.write_bytes(payload)
        apps.FILES.mkdir()
        (apps.FILES / "private").write_text("must not be visible to prerequisite setup")
        with mock.patch.object(support, "VC_HASHES", hashes), mock.patch.object(support, "download", side_effect=download) as get, \
                mock.patch.object(support, "metered", return_value=False), mock.patch.object(apps, "with_proton") as switch:
            apps.open_file(path)
            self.assertEqual(get.call_count, 2)
            switch.assert_not_called()
        app = apps.of_file(path)
        self.assertEqual(app.known.get("way"), "Windows 10")
        self.assertEqual(app.known.get("vc14"), [support.VC_VERSION, support.ready().name])
        self.assertIsNone(progress.failure(app.known))
        self.assertTrue((app.home / ".wine/drive_c/windows/system32/vcruntime140_1.dll").is_file())
        self.assertFalse((app.place / "runtime-recovery").exists())

    def test_proton_when_wine_fails(self):
        path = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3)
        with mock.patch.object(support, "add_proton") as get:   # it is large, so the user is asked
            with mock.patch.object(apps, "with_proton", return_value=False) as ask:
                apps.open_file(path)
            ask.assert_called_once()
            get.assert_not_called()
            app = apps.of_file(path)
            self.assertEqual((app.known["proton"], app.home.exists(), apps.apps()), (True, False, []))
            with mock.patch.object(apps, "with_proton", return_value=True):
                get.side_effect = self.add_proton
                apps.open_file(path)
            get.assert_called_once()
        self.assertEqual((apps.FILES / "proton").read_text(), "wow64 /wine/lib/vkd3d:/wine/lib/wine windows")
        self.assertEqual((apps.of_file(path).known["way"], apps.learned()), ("Proton", {"goodtool": "Proton"}))
        self.told.clear()
        apps.open_file(self.file("next onlyproton.exe", product="Good Tool 2.0", subsystem=3))   # the next version starts right
        self.assertEqual(self.told, [])
        # By itself, now that Proton is here.
        apps.open_file(other := self.file("other onlyproton.exe", product="Other 1.0", subsystem=3))
        self.assertEqual(([title for title, *_ in self.told], apps.of_file(other).known["way"]), (["Trying Other 1.0 with Proton"], "Proton"))
        # Nor does Proton run everything.
        self.told.clear()
        apps.open_file(self.file("quiet.exe"))
        self.assertEqual([title for title, *_ in self.told], ["Trying quiet with Proton", "quiet closed again"])
        self.assertEqual((self.told[-1][1], progress.failure(apps.of_file(self.file("quiet.exe")).known)["text"]), (apps.BOTH, apps.BOTH))   # the words are about both
        apps.remove_all()
        self.assertFalse(support.PLACE.exists())

    def test_a_game_begins_with_proton(self):
        """Wine is its second try. What ran stays, and everything that is no game begins with Wine."""
        self.add_proton()
        said = self.steps()
        with mock.patch.object(support, "protons_3d", lambda: True):
            apps.open_file(path := self.file("shown.exe", product="Fun 1.0", **GAME))
            app = apps.of_file(path)
            self.assertEqual((said, self.told, app.known["way"], list(app.offers()), apps.learned()),
                             ([("preparing", ""), ("starting", "Proton"), ("open", "Proton")], [], "Proton", ["wine"], {"fun": "Proton"}))
            said.clear()
            apps.open_file(path := self.file("shown onlywine.exe", product="Other 1.0", **GAME))
            app = apps.of_file(path)
            self.assertEqual((said, self.told), ([("preparing", ""), ("starting", "Proton"), ("preparing", ""), ("again", "Wine"), ("open", "Wine")],
                                                 [("Trying Other 1.0 with Wine", "It did not run with Proton.")]))
            self.assertEqual((apps.FILES / "tries").read_text(), "x")   # Proton's other ways are no help to a game
            self.assertEqual((app.known["way"], list(app.offers()), progress.failure(app.known)), ("Windows 10", ["proton"], None))
            for again in (path, self.file("shown tool.exe")):
                said.clear()
                self.told.clear()
                apps.open_file(again)
                self.assertEqual((said[-2:], self.told), ([("starting", "Wine"), ("open", "Wine")], []))
            apps.open_file(self.file("quiet.exe", **GAME))   # neither of them runs everything
            self.assertEqual(([title for title, *_ in self.told], self.told[-1][1]), (["Trying quiet with Wine", "quiet closed again"], apps.BOTH))
            self.told.clear()
            apps.open_file(path := self.file("next shown onlywine.exe", product="Third 1.0", **GAME), choice="proton")   # what the user says holds
            self.assertEqual([title for title, *_ in self.told], ["Third 1.0 did not start"])
            apps.open_file(path := self.file("last shown.exe", product="Fourth 1.0", **GAME), choice="wine")
            app = apps.of_file(path)
            self.assertEqual((app.proton_next(), list(app.offers()), "fourth" in apps.learned()), (False, ["proton", "best"], False))
            apps.choose(app.key, "best")
            self.assertTrue(apps.App(app.key).proton_next())
        self.assertEqual(progress.words({"name": "x", "step": "again", "way": "Wine"})[1], "It did not run with Proton. Trying it with Wine.")

    def test_a_game_gets_game_mode(self):
        """From its first start on, until the last of its programs ends. Gaming looks for its entry in the Start menu, so that is there by then."""
        asked = []

        def start_unit(name, process):
            number, _, entry = process.partition(":")
            asked.append((name, pathlib.Path(f"/proc/{number}/comm").read_text(), "\nCategories=Game;\n" in (apps.MENU / f"{entry}.desktop").read_text()))
        game = "valcon-game-check", "bwrap\n", True
        with mock.patch.object(launch, "start_unit", start_unit), mock.patch.object(launch, "CALLED_GAMES", HOME / "called"):
            apps.open_file(self.file("shown.exe", **GAME))
            apps.open_file(tool := self.file("shown tool.exe"))
            self.assertEqual(asked, [game])
            (HOME / "called").mkdir()
            (HOME / "called" / apps.of_file(tool).entry(0).stem).touch()   # the user has added it to the games in Settings
            apps.open_file(tool)
            self.assertEqual(asked, [game, (*game[:2], False)])
            app, _ = self.installed("shown a", "shown b")
            app.show()
            for number in range(2):
                apps.start(app.key, number)
            self.assertEqual(asked[2:], [game])

    def test_a_game_gets_the_faster_graphics_card(self):
        """The seal lets nothing of the environment in, so what chooses the card has to be handed to it."""
        with mock.patch.object(launch, "faster_card", return_value={"DRI_PRIME": "pci-1"}), mock.patch.object(launch, "start_unit"), \
                mock.patch.object(launch, "CALLED_GAMES", HOME / "games/yes"), mock.patch.object(seal, "command", side_effect=seal.command) as made:
            def told():
                """If the last start behind the seal that showed a window was told so."""
                return next(call for call in reversed(made.call_args_list) if call.kwargs.get("door")).kwargs["card"]
            apps.open_file(path := self.file("shown.exe", **GAME))
            self.assertEqual(told(), {"DRI_PRIME": "pci-1"})
            (HOME / "games/no").mkdir(parents=True)
            (HOME / "games/no" / apps.of_file(path).entry(0).stem).touch()   # the user says that it is none
            apps.open_file(path)
            self.assertEqual(told(), {})
            apps.open_file(self.file("shown tool.exe"))
            self.assertEqual(told(), {})
            shutil.rmtree(HOME / "games")
        words = seal.command(support.PLACE, HOME, ["x"], screen=True, card={"DRI_PRIME": "pci-1"})
        self.assertEqual(words[words.index("DRI_PRIME") - 1:][:3], ["--setenv", "DRI_PRIME", "pci-1"])

    def test_a_game_that_ran_with_proton_and_fails_now(self):
        self.add_proton()
        path = self.file("shown onlywine.exe", product="Fun 1.0")
        self.app(look.key(path), files=[look.key(path)], alone=True, way="Proton").make(support.ready(proton=True))
        apps.open_file(path)
        self.assertEqual((self.told, (apps.FILES / "tries").read_text(), apps.of_file(path).known["way"]),
                         ([("Trying file with Wine", "It did not run with Proton.")], "xxxx", "Windows 10"))

    def installed(self, *names):
        """An app that an installer has put here, with these programs and their small Windows. They ran in Wine, but the last one is a game and never ran."""
        menu = "ProgramData/Microsoft/Windows/Start Menu/Programs"
        app = self.app(programs=[{"name": name, "path": f"{menu}/{name}.lnk", "way": "Windows 10", "game": 0} for name in names])
        app.known["programs"][-1] |= {"way": None, "game": 1}
        app.save()
        app.make(support.ready())
        drive = app.home / ".wine/drive_c"
        (drive / menu).mkdir(parents=True)
        for name in names:
            (drive / menu / f"{name}.lnk").write_bytes(shortcut(f"C:\\{name}.exe"))
            (drive / f"{name}.exe").write_bytes(program(**(GAME if name == names[-1] else {})))
        return app, lambda: [entry["way"] for entry in apps.App(app.key).known["programs"]]

    def test_a_game_while_something_of_it_is_open(self):
        """It goes with the Wine that is open then, such as its installer's, and that says nothing about it. Once nothing is open any more, it gets Proton,
        also while the last program is still ending."""
        self.add_proton()
        (support.ready() / "wine/bin/wineserver").write_text("#!/bin/sh\nsleep 2\n")   # the real one stays that long after the last program
        (app, ways), said, screen = self.installed("shown a slow", "shown b", "shown c"), self.steps(), inside.Screen()
        with mock.patch.object(support, "protons_3d", lambda: True):
            for number, way in ((0, None), (1, "Proton")):
                first = threading.Thread(target=apps.start, args=(app.key, number))
                first.start()
                self.at_step(app.key, "open")
                while number and b"shown b.lnk" in dict(screen.windows().values()):
                    time.sleep(.05)
                self.assertEqual(apps.start(app.key, 2), 0)
                first.join(30)
                self.assertEqual(ways(), ["Windows 10", "Windows 10", way])
        self.assertEqual((said, self.told), ([("starting", "Wine"), ("open", "Wine")] * 2 + [("preparing", ""), ("starting", "Proton"), ("open", "Proton")], []))

    def test_failed_wineboot_switch_restores_the_installed_prefix(self):
        self.add_proton()
        wine, proton = support.ready(), support.ready(proton=True)
        for made, base in enumerate((wine, proton), 5):
            (base / "wine/share/wine").mkdir(parents=True, exist_ok=True)
            (base / "wine/share/wine/wine.inf").touch()
            os.utime(base / "wine/share/wine/wine.inf", (made, made))
        app, _ = self.installed("shown a", "shown b")
        stamp = app.home / ".wine/.update-timestamp"
        stamp.write_text("5")
        apps.FILES.mkdir()
        (apps.FILES / "boot-fail").touch()
        apps.choose(app.key, "proton")
        apps.start(app.key, 1)
        before = apps.App(app.key)
        self.assertEqual(before.known["runtime_base"], wine.name)
        self.assertEqual(stamp.read_text(), "5")
        self.assertFalse((app.home / ".wine/broken").exists())
        self.assertTrue(progress.failure(before.known))
        self.assertEqual(len(before.known["programs"]), 2)
        self.assertTrue((apps.FILES / "boot-fail").exists())
        (apps.FILES / "boot-fail").unlink()
        apps.start(app.key, 1)
        after = apps.App(app.key)
        self.assertEqual(after.known["runtime_base"], proton.name)
        self.assertEqual(stamp.read_text(), "6\n")
        self.assertIsNone(progress.failure(after.known))

    def test_changing_between_wine_and_proton(self):
        """The small Windows is made to fit before the program starts, because a program that ran for a while has worked. Wine's window about it is not seen."""
        self.add_proton()
        for made, base in enumerate((support.ready(), support.ready(proton=True)), 5):
            (base / "wine/share/wine").mkdir(parents=True, exist_ok=True)
            (base / "wine/share/wine/wine.inf").touch()
            os.utime(base / "wine/share/wine/wine.inf", (made, made))
        app, ways = self.installed("shown a", "shown b")
        (app.home / ".wine/.update-timestamp").write_text("5\n")
        apps.FILES.mkdir()
        (apps.FILES / "boots").touch()
        with mock.patch.object(support, "protons_3d", lambda: True):
            for number, boots in ((0, 0), (1, 1), (1, 1), (0, 2)):
                apps.start(app.key, number)
                self.assertEqual((apps.FILES / "boots").read_text(), "unseen " * boots)
        self.assertEqual(ways(), ["Windows 10", "Proton"])

    def test_settings_are_there_before_the_program(self):
        """Some parts of Windows read them only when Windows starts, such as the one for controllers. So it starts anew once they are written."""
        (support.ready() / "wine/bin/wineserver").write_text('#!/bin/sh\nprintf "server%s " "$1" >> "$HOME/Files/order"\n')
        apps.FILES.mkdir()
        (apps.FILES / "order").touch()
        apps.open_file(self.file("shown.exe"))
        self.assertEqual((apps.FILES / "order").read_text().split(), ["settings", "server-k", "server-w"])

    def test_when_proton_is_fetched_for_a_game(self):
        """Without a question, and only for a large one that can use it: 599 MB are more than most small games have."""
        said = self.steps()
        for name, large, limited, card, way in (("a", 1, False, True, "Proton"), ("b", 50, False, True, "Wine"), ("c", 1, True, True, "Wine"), ("d", 1, False, False, "Wine")):
            with self.subTest(large=large, limited=limited, card=card), mock.patch.object(look, "LARGE", large), mock.patch.object(support, "metered", return_value=limited), \
                    mock.patch.object(support, "protons_3d", return_value=card), mock.patch.object(support, "add_proton", side_effect=self.add_proton) as get:
                apps.open_file(self.file(f"shown {name}.exe", **GAME))
                self.assertEqual((get.call_count, said[-1]), (int(way == "Proton"), ("open", way)))
                if way == "Proton":
                    self.assertEqual((said, self.told), ([("proton", ""), ("preparing", ""), ("starting", "Proton"), ("open", "Proton")], [("Getting Proton for shown a",
                                      f"Most games run better with it. {support.PROTON_MB} MB. This is needed only once, and shown a opens when it is here.")]))
                    shutil.rmtree(support.ready(proton=True))
        self.assertEqual(len(self.told), 1)

    def test_a_game_when_proton_can_not_be_fetched(self):
        """It opens with Wine then, unless the user wants Proton."""
        said, cut = self.steps(), Problem("The download was cut off.")
        with mock.patch.object(look, "LARGE", 1), mock.patch.object(support, "metered", return_value=False), mock.patch.object(support, "protons_3d", return_value=True), \
                mock.patch.object(support, "add_proton", side_effect=cut):
            apps.open_file(path := self.file("shown.exe", product="Fun 1.0", **GAME))
            app = apps.of_file(path)
            self.assertEqual((said, self.told[1:], app.known["way"], progress.failure(app.known)),
                             ([("proton", ""), ("preparing", ""), ("starting", "Wine"), ("open", "Wine")],
                              [("Proton could not be fetched", "The download was cut off. Fun 1.0 opens with Wine now.")], "Windows 10", None))
            with self.assertRaisesRegex(Problem, "cut off"):
                apps.open_file(path, choice="proton")
            self.assertEqual(progress.failure(apps.of_file(path).known)["text"], "The download was cut off.")

    def test_the_card_is_asked_behind_the_seal(self):
        """Only there it is known what a game finds. A driver that hangs or crashes is none."""
        self.addCleanup(support.protons_3d.cache_clear)
        for command, patience, works in ((["/usr/bin/true"], 8, True), (["/usr/bin/false"], 8, False), (["/usr/bin/sleep", "60"], .5, False), (["/usr/bin/python3", "-c", "import os; os.abort()"], 8, False),
                                         (["/usr/bin/test", "-e", str(HOME)], 8, False), (["/usr/bin/test", "-d", "/wine"], 8, True), (["/usr/bin/test", "-w", "/usr"], 8, False)):
            with self.subTest(command=command), mock.patch.object(seal, "VULKAN", command):
                support.protons_3d.cache_clear()
                self.assertIs(support.protons_3d(patience), works)
        support.protons_3d.cache_clear()
        with mock.patch.object(seal, "start", side_effect=OSError):
            self.assertIs(support.protons_3d(), False)
        self.assertTrue(os.path.isfile(seal.VULKAN[-1]))

    def test_a_window_of_another_app(self):
        """It says nothing about this one, though a process with its number runs behind this seal too."""
        exec(SHOW, functions := {})
        self.addCleanup(functions["show"]("other.exe", 2))
        apps.open_file(self.file("quiet.exe"))
        self.assertEqual([title for title, *_ in self.told], ["quiet closed again"])
        self.told.clear()
        apps.open_file(path := self.file("shown quiet.exe"))   # this one ends as soon, but has shown its own
        self.assertEqual((self.told, apps.of_file(path).known["worked"]), ([], True))

    def test_a_second_start_shows_the_window(self):
        """Wine doesn't tell the desktop that a program wants to be in front, and its window could lie behind all others."""
        screen, event = inside.Screen(), (ctypes.c_long * 24)()
        screen.x.XSelectInput(screen.display, screen.root, ctypes.c_long(1 << 19))   # what the desktop is asked for
        first = threading.Thread(target=apps.open_file, args=(path := self.file("shown slow.exe"),))
        first.start()
        self.at_step(look.key(path), "open")
        self.assertEqual(apps.open_file(path), 0)
        end = time.monotonic() + 20
        while not screen.x.XCheckTypedEvent(screen.display, 33, ctypes.byref(event)) and time.monotonic() < end:
            time.sleep(.05)
        self.assertEqual((list(screen.windows())[-1], event[7]), (event[4], 2))   # those of other tests stay on the list
        first.join(20)

    def test_the_user_chooses_proton(self):
        self.add_proton()
        path = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3)
        apps.open_file(path, choice="proton")
        app = apps.of_file(path)
        self.assertEqual((app.known["choice"], app.proton_next(), list(app.offers()), apps.learned()), ("Proton", True, ["wine", "best"], {}))
        entry = app.entry(0).read_text()
        self.assertIn(f"\nActions=wine;best;\n\n[Desktop Action wine]\nName=Open with Wine from now on\nExec=/usr/bin/valcon-windows start --with wine {app.key} 0\n", entry)
        apps.choose(app.key, "wine")
        self.told.clear()
        apps.start(app.key, 0)
        self.assertEqual([title for title, *_ in self.told], ["Good Tool 1.0 did not start"])   # and it is not tried with Proton against the user's word
        self.assertNotIn("Proton", self.told[0][1])   # nor do the words speak of what had no try
        apps.choose(app.key, "best")   # only the user had chosen Proton, so Valcon begins with Wine again, and finds out by itself
        app = apps.of_file(path)
        self.assertEqual((app.proton_next(), list(app.offers())), (False, ["proton"]))
        apps.start(app.key, 0)
        self.assertEqual((apps.App(app.key).proton_next(), apps.learned()), (True, {"goodtool": "Proton"}))
        for word, proton in (("wine", False), ("best", True)):   # what Valcon found stays, whatever the user tries
            apps.choose(app.key, word)
            self.assertEqual(apps.App(app.key).proton_next(), proton)
        # A program that runs in Wine goes back to it.
        apps.open_file(easy := self.file("easy.exe", product="Easy 1.0", subsystem=3), choice="proton")
        apps.choose((app := apps.of_file(easy)).key, "best")
        self.assertEqual((apps.App(app.key).proton_next(), "easy" in apps.learned()), (False, False))

    def test_while_proton_is_fetched(self):
        path, seen = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3), []

        def fetch():
            key = apps.of_file(path).key
            for job in (lambda: apps.open_file(path), lambda: apps.choose(key, "wine"), lambda: apps.App(key).remove(), apps.remove_all):
                try:
                    job()
                except apps.Problem as error:
                    seen.append(str(error))
            self.add_proton()
        app = self.app(look.key(path), files=[look.key(path)], alone=True)
        with mock.patch.object(support, "add_proton", fetch):
            apps.open_file(path, choice="proton")
        self.assertEqual(seen, ["Proton is still being downloaded for file, which opens when it is here."] * 3 + ["file is open. Close it first."])
        self.assertEqual((apps.App(app.key).known["choice"], apps.App(app.key).known["worked"]), ("Proton", True))
        apps.choose(app.key, "wine")   # and afterwards it is free again

    def test_open_and_another_choice(self):
        app = self.app(key := look.key(path := self.file("a.exe")), files=[key])
        with mock.patch.object(apps, "ask", return_value=True), mock.patch.object(support, "ready", lambda: HOME):
            with self.assertRaisesRegex(apps.Problem, "is open. Close it first"):
                apps.open_file(path, choice="proton")
            self.assertEqual(apps.open_file(path), 0)
        self.assertNotIn("choice", apps.App(app.key).known)

    def test_a_program_that_attacks(self):
        listeners = []
        for name in ("\0valcon-test", str(self.bus)):
            listeners.append(socket.socket(socket.AF_UNIX))
            listeners[-1].bind(name)
            listeners[-1].listen()
            self.addCleanup(listeners[-1].close)
        path = self.file("attack.exe", HOME / "Games/One")
        (path.parent / "neighbor.txt").write_text("mine")
        os.environ["SECRET"] = "x"
        for with_folder in (None, path.parent):
            with self.subTest(with_folder=with_folder):
                apps.open_file(path, with_folder)
                said = json.loads((apps.FILES / "said.json").read_text())
                self.assertNotIn("SECRET", said.pop("environment"))
                self.assertEqual((said.pop("shared"), said.pop("processes")), ("1", "True"))
                self.assertEqual(said.pop("run"), "['host', 'valcon']")   # the note for controllers, and the way to ask for a web page
                self.assertEqual(said.pop("buttons"), [errno.EPERM, errno.EPERM, errno.ENOTTY])   # none becomes a key, and all else may be asked
                self.assertEqual(said.pop("beside"), "'mine'" if with_folder else "stopped")
                said.pop("change")   # its own copy, see below
                said.pop("own file") if with_folder else None   # it writes into its own copy
                self.assertEqual(set(said.values()), {"stopped"}, said)
                self.assertEqual((path.parent / "neighbor.txt").read_text(), "mine")
                self.assertEqual(path.read_bytes(), program(more=b"attack.exe"))
                self.assertEqual(sorted(entry.name for entry in path.parent.iterdir()), ["attack.exe", "neighbor.txt"])

    def test_it_finds_the_way_and_keeps_it(self):
        path = self.file("only7.exe", product="Tool 1.0", subsystem=3)
        apps.open_file(path)
        self.assertEqual(apps.of_file(path).known["way"], "Windows 7")
        self.assertEqual(apps.learned(), {"tool": "Windows 7"})
        self.assertTrue(apps.opens_at_once(path))
        self.assertEqual(self.told, [])
        # The next version of it starts right.
        orders = []
        with mock.patch.object(apps, "run", lambda app, order, *more: orders.append(order)):
            apps.open_file(self.file("next only7.exe", product="Tool 2.0"))
        self.assertEqual(orders[0]["way"], "Windows 7")

    def test_a_program_that_fails(self):
        path = self.file("lonely.exe")
        apps.open_file(path)
        self.assertIn("help.dll", self.told[0][1])
        self.assertEqual(apps.of_file(path).known["missing"], "help.dll")
        self.assertFalse(apps.of_file(path).home.exists())   # it takes no room
        self.assertFalse(apps.opens_at_once(path))
        self.assertEqual(apps.apps(), [])

    def test_a_program_that_needs_net(self):
        path = self.file("made for 8.exe", subsystem=3)
        with mock.patch.object(support, "add_net", side_effect=Problem("The download was cut off.")) as get:
            apps.open_file(path)
        get.assert_called_once_with("x64", 8)
        self.assertEqual([title for title, *_ in self.told], ["Getting .NET for made for 8", ".NET could not be fetched", "made for 8 did not start"])
        self.assertEqual(apps.of_file(path).known["missing"], ".NET 8")
        self.told.clear()
        got = []

        def add(kind, version):
            got.append(version)
            for part, name in support.NET_FILES.items():
                path = support.net() / kind / support.NET_LOCATIONS[part] / support.NET_VERSIONS[version] / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
        with mock.patch.object(support, "add_net", add):
            apps.open_file(path)
            self.assertEqual((got, len(self.told)), ([8], 1))
            apps.open_file(path)   # it is here now
            apps.open_file(self.file("made for 9.exe", subsystem=3))
        self.assertEqual((got, len(self.told)), ([8, 10], 2))
        self.assertEqual(apps.of_file(path).known["way"], "Windows 10")

    def test_a_program_without_an_installer(self):
        """It gets its place in the Start menu too, as long as its file stays the same."""
        path = self.file("saves.exe", HOME / "Games/One", product="Good Paint 1.0")
        apps.open_file(path)
        app = apps.of_file(path)
        self.assertEqual(self.told[0][0], "Good Paint 1.0 closed again")   # the play Wine shows no window
        self.assertEqual((sorted(file.name for file in apps.FILES.iterdir()), apps.apps()), (["Trip", "picture.png"], []))
        self.assertTrue((apps.FILES / "Trip/day 1/photo.png").exists())
        app = apps.App(app.key)
        app.save(worked=True, file=str(path))
        app.show()
        self.assertIn("Name=Good Paint 1.0\n", app.entry(0).read_text())
        apps.start(app.key, 0)
        path.write_bytes(path.read_bytes() + b"x")
        with self.assertRaisesRegex(Problem, "replaced"):
            apps.start(app.key, 0)
        path.unlink()
        with self.assertRaisesRegex(Problem, "not here any more"):
            apps.start(app.key, 0)

    def test_an_installer_that_added_nothing(self):
        """The user cancelled it. "Open" on its card runs it once more, and says so if its file is gone."""
        path = self.file("shown install.exe", product="Good Paint 1.0")
        apps.open_file(path)
        app = apps.of_file(path)
        self.assertEqual(([title for title, *_ in self.told], app.known["programs"], list(apps.MENU.iterdir())), (["Good Paint 1.0 has added no program"], [], []))
        apps.start(app.key, 0)
        self.assertEqual([title for title, *_ in self.told], ["Good Paint 1.0 has added no program"] * 2)
        path.unlink()
        with self.assertRaisesRegex(Problem, "not here any more"):
            apps.start(app.key, 0)

    def test_an_exchanged_file(self):
        path = self.file("x.exe")
        key = look.key(path)
        path.write_bytes(path.read_bytes() + b"x")
        with self.assertRaisesRegex(Problem, "has changed"):
            apps.open_file(path, key=key)

    def test_one_that_closes_at_once(self):
        apps.open_file(self.file("quiet.exe"))
        self.assertEqual([title for title, *_ in self.told], ["quiet closed again"])
        self.assertEqual(apps.apps(), [])

    def test_a_crash_is_tried_once_more(self):
        path = self.file("crash setup.exe")
        apps.open_file(path)
        self.assertEqual((apps.of_file(path).known["way"], apps.learned()), ("Windows 10", {}))

    def test_the_guard(self):
        """Folders without end don't stop it, and everybody hears of a trap, whoever finds it."""
        folder, private, heard = HOME / "shared", HOME / "private", []
        folder.mkdir()

        def soon(what, expected):
            end = time.monotonic() + 10
            while what() != expected and time.monotonic() < end:
                time.sleep(.05)
            self.assertEqual(what(), expected)
        guards = [guard.Guard(folder, private, lambda n=n: heard.append(n)) for n in range(3)]
        (folder / "tool.exe").write_text("MZ")
        (folder / "tool.exe").chmod(0o755)
        soon(lambda: (folder / "tool.exe").stat().st_mode & 0o777, 0o644)
        at = os.open(folder, os.O_RDONLY)
        for _ in range(1100):
            os.mkdir("d", dir_fd=at)
            next, _old = os.open("d", os.O_RDONLY, dir_fd=at), os.close(at)
            at = next
        os.close(at)
        time.sleep(.5)
        self.assertEqual(heard, [])
        deep = folder.joinpath(*"d" * 1100) / "deep.desktop"
        deep.write_text("[Desktop Entry]")
        deep.chmod(0o755)
        soon(lambda: (deep.stat().st_mode & 0o777, sorted(heard)), (0o644, [0, 1, 2]))
        late = folder / "late.desktop"
        late.write_text("[Desktop Entry]")
        late.chmod(0o755)
        soon(lambda: (late.stat().st_mode & 0o777, sorted(heard)), (0o644, [0, 1, 2]))
        for one in guards:
            one.close()
        guards = guard.Guard(folder, private, lambda: heard.append("again"))   # the next start works, and is not blamed
        time.sleep(.2)
        guards.close()
        self.assertEqual(sorted(heard), [0, 1, 2])

    def test_the_guard_and_folders_without_rights(self):
        folder, private, heard = HOME / "shared", HOME / "private", []
        for mode in (0, 0o100, 0o200, 0o300, 0o400, 0o444, 0o600):
            inner = folder / oct(mode) / "inner"
            inner.mkdir(parents=True)
            for place in (inner, inner.parent):
                (place / "x.desktop").write_text("[Desktop Entry]")
                (place / "x.desktop").chmod(0o755)
                place.chmod(mode)
        shut = folder / "links"   # nothing can be deleted in it
        shut.mkdir()
        (shut / "out").symlink_to(private)
        shut.chmod(0o500)
        folder.chmod(0)
        one = guard.Guard(folder, private, lambda: heard.append(1))
        try:
            files = list(folder.rglob("x.desktop"))
            self.assertEqual((len(files), {file.stat().st_mode & 0o777 for file in files}), (14, {0o644}))
            self.assertEqual((os.path.lexists(shut / "out"), heard), (False, []))
            later = files[0].parent
            files[0].chmod(0o755)
            later.chmod(0o300)
            end = time.monotonic() + 10
            while not heard and time.monotonic() < end:
                time.sleep(.05)
            self.assertEqual((heard, files[0].stat().st_mode & 0o777), ([1], 0o644))
        finally:
            one.close()
            subprocess.run(["chmod", "-R", "u+rwX", str(folder)], check=True)   # for whoever tidies up

    def test_the_guard_and_very_deep_folders(self):
        """Linux opens no name of more than 4096 signs, but two links can lead there."""
        folder, private = HOME / "shared", HOME / "private"
        folder.mkdir()
        at, name = os.open(folder, os.O_RDONLY), "d" * 200
        for _ in range(40):
            os.mkdir(name, dir_fd=at)
            inner, _old = os.open(name, os.O_RDONLY, dir_fd=at), os.close(at)
            at = inner
        file = os.open("x.desktop", os.O_WRONLY | os.O_CREAT, 0o755, dir_fd=at)
        os.write(file, b"[Desktop Entry]")
        os.fchmod(file, 0o755)
        os.symlink(private / "not-there-yet", "link", dir_fd=at)
        guard.Guard(folder, private, None).close()
        self.assertNotIn("link", os.listdir(at))
        self.assertEqual(os.fstat(file).st_mode & 0o777, 0o644)
        os.close(file), os.close(at)

    def test_the_guard_follows_no_link(self):
        """Even if the shared folder itself becomes one."""
        folder, private, mine, heard = HOME / "shared", HOME / "private", self.file("mine", HOME / "bin"), []
        folder.mkdir()
        mine.chmod(0o755)
        one = guard.Guard(folder, private, lambda: heard.append(1))
        folder.rename(HOME / "gone")
        folder.symlink_to(HOME / "bin")
        end = time.monotonic() + 10
        while not heard and time.monotonic() < end:
            time.sleep(.05)
        one.close()
        self.assertEqual((heard, mine.stat().st_mode & 0o777), ([1], 0o755))

    def test_a_shared_folder_on_another_disk(self):
        disk = HOME / "disk"
        disk.mkdir()
        apps.FILES.symlink_to(disk)
        apps.open_file(self.file("tool.exe"))
        self.assertEqual((disk / "tool.exe").stat().st_mode & 0o777, 0o644)

    def test_fonts_with_the_same_name(self):
        folder = HOME / "fonts"
        for name in ("one/A.ttf", "two/A.ttf", "two/B.otf"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).touch()
        with mock.patch.object(seal, "FONTS", str(folder)):
            links = [word for before, word in zip(seal.fonts(), seal.fonts()[1:]) if before == "--symlink"]
        self.assertEqual(links, ["/fonts/one/A.ttf", "/fonts/two/B.otf"])

    def test_what_it_saves_can_not_run(self):
        apps.FILES.mkdir()
        mine = self.file("mine", HOME / "bin")
        mine.chmod(0o755)
        (apps.FILES / "to mine").symlink_to(mine)
        (apps.FILES / "folder").symlink_to(HOME / "bin")
        apps.open_file(self.file("tool.exe"))
        self.assertEqual((apps.FILES / "tool.exe").stat().st_mode & 0o777, 0o644)
        self.assertNotIn("was closed", str(self.told))
        apps.open_file(self.file("trap.exe"))
        self.assertIn("trap was closed", [title for title, _text in self.told])
        self.assertFalse((apps.FILES / "late").exists())
        self.assertEqual((apps.FILES / "sub/letter.pdf.desktop").stat().st_mode & 0o777, 0o644)
        self.assertEqual(mine.stat().st_mode & 0o777, 0o755)
        apps.open_file(self.file("links.exe"))
        left = {path.name for path in apps.FILES.iterdir() if path.is_symlink()}
        self.assertLessEqual(left, {"to mine", "folder", "good"})
        self.assertLessEqual({"to mine", "folder"}, left)

    def test_without_landlock(self):
        with mock.patch.object(seal, "close_sockets_and_keys", side_effect=OSError(38, "Landlock")), self.assertRaisesRegex(Problem, "6.12"):
            apps.open_file(self.file("x.exe"))

    def test_web_pages_and_fonts(self):
        opened = HOME / "opened"
        bin = HOME / "bin"
        bin.mkdir()
        (bin / "xdg-open").write_text(f"#!/bin/sh\necho \"$1\" >> {opened}\n")
        (bin / "xdg-open").chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": f"{bin}:{os.environ['PATH']}"}):
            apps.open_file(self.file("link.exe"))
        time.sleep(.5)
        links = opened.read_text().splitlines()
        self.assertEqual(set(links), {"https://example.com/a?b=1"})
        self.assertLess(len(links), 10)   # only one a second
        self.assertNotIn("NotoSansCuneiform-Regular.ttf", (apps.FILES / "fonts").read_text())

    def test_a_portable_program(self):
        path = self.file("good portable.exe")
        apps.open_file(path)
        app = apps.of_file(path)
        self.assertEqual([p["name"] for p in app.known["programs"]], ["Good"])
        apps.start(app.key, 0)
        self.assertEqual(app.known["programs"][0]["path"], "../../open/Good Portable/Good.exe")

    def test_an_installer(self):
        path = self.file("good setup.exe", product="Good Paint 1.0")
        apps.open_file(path)
        app = apps.of_file(path)
        self.assertEqual([p["name"] for p in app.known["programs"]], ["Evil Exec=touch x [Desktop Action a]", "Good App"])
        self.assertEqual(len(self.told), 1)
        self.assertFalse(apps.opens_at_once(path))   # it did its work
        later = self.file("later.exe", product="Good Paint 2.0")
        apps.open_file(later, into=app.key)
        self.assertEqual([a.key for a in apps.apps()], [app.key])
        self.assertEqual(apps.of_file(later).key, app.key)
        apps.start(app.key, 1)
        self.assertEqual(self.told[-1][0], "Good App closed again")   # the play Wine shows no window
        (apps.FILES / "mine.txt").write_text("mine")
        apps.App(app.key).remove()
        self.assertEqual((list(apps.MENU.iterdir()), list(apps.APPS.iterdir())), ([], []))
        apps.remove_all()
        self.assertFalse(support.PLACE.exists())
        self.assertEqual((apps.FILES / "mine.txt").read_text(), "mine")

    def deep(self):
        """A program below its data, and what it said about its last start: the data, if it could write beside itself, and how often it has."""
        path = self.file("shown deep.exe", HOME / "Games/One/bin")
        (HOME / "Games/One/data").mkdir()
        (HOME / "Games/One/data/level").write_text("1")
        return path, lambda: json.loads((apps.FILES / "deep").read_text())

    def test_a_program_below_the_folder_that_was_picked(self):
        """Many games keep their program some folders deeper than its data. What it writes there stays, and is still found when it sees more than before."""
        path, said = self.deep()
        game = path.parents[1]
        with tempfile.TemporaryDirectory(dir="/dev/shm") as place, mock.patch.object(apps, "APPS", pathlib.Path(place)):   # the disk of a container holds no second layer
            self.assertFalse(apps.on_overlay(place))
            apps.open_file(path, path.parent)
            self.assertEqual(said(), ["no", 1, "x"])
            apps.open_file(path, game)
            self.assertEqual(said(), ["1", 1, "xx"])
            app = apps.of_file(path)
            self.assertTrue(apps.opens_at_once(path))
            for start in (lambda: apps.start(app.key, 0), lambda: apps.open_file(path), lambda: apps.open_file(path, path.parent)):   # never less than the last time
                start()
            self.assertEqual((said(), apps.App(app.key).known["folder"]), (["1", 1, "xxxxx"], str(game)))
            self.assertEqual({str(file.relative_to(game)) for file in game.rglob("*") if file.is_file()}, {"bin/shown deep.exe", "data/level"})   # its own folder is as it was
            moved = game.rename(HOME / "Games/Two")
            apps.open_file(moved / "bin/shown deep.exe", moved)
            self.assertEqual(said(), ["1", 1, "xxxxxx"])
            # An installer starts afresh each time: what one of an older version wrote there is not for the next.
            setup = self.file("deep setup.exe", HOME / "Games/Setup", product="Good Paint 1.0")
            for _ in range(2):
                apps.open_file(setup, setup.parent)
                self.assertEqual(said(), ["no", 1, "x"])
            newer = self.file("newer deep setup.exe", HOME / "Games/Setup 2", product="Good Paint 2.0")
            apps.open_file(newer, newer.parent, apps.of_file(setup).key)
            self.assertEqual((said(), apps.of_file(newer).key), (["no", 1, "x"], apps.of_file(setup).key))
            for app in apps.apps():
                app.remove()

    def test_a_disk_that_takes_no_layer(self):
        """Linux lays nothing over a folder on a stick with FAT or exFAT. The program runs all the same, but can't write beside itself."""
        path, said = self.deep()
        made, tries = seal.command, []

        def refused(*words, **how):   # as the kernel does it there
            args = made(*words, **how)
            tries.append("--overlay-src" in args)
            if tries[-1]:
                args[args.index("--overlay-src") + 1] = "/nowhere"
            return args
        nothing = lambda *words, **how: [made(*words, **how)[0], "--nonsense", "--"]   # a seal that can't be made at all: only that is said
        with mock.patch.object(seal, "command", nothing), self.assertRaisesRegex(Problem, "Windows support is broken"):
            apps.open_file(path, path.parents[1])
        self.assertEqual(self.told, [])
        with mock.patch.object(seal, "command", refused):
            self.assertEqual(apps.open_file(path, path.parents[1]), 0)
            self.assertEqual((said(), tries, [title for title, *_ in self.told]), (["1", "no", "no"], [True, False], ["shown deep can't save in its own folder"]))
            apps.start(apps.of_file(path).key, 0)
        self.assertEqual((said(), len(tries), len(self.told)), (["1", "no", "no"], 4, 1))   # said once

    def test_an_installer_finds_its_other_files(self):
        """Large games come so: setup.exe, setup-1.bin, setup-2.bin. It sees these, and nothing else that was downloaded."""
        setup = self.file("several setup.exe", product="Good Game 1.0")
        for name in ("several setup-1.bin", "several setup-2.bin", "letter.txt"):
            (self.downloads / name).write_text("x")
        apps.open_file(setup)
        self.assertEqual((apps.FILES / "several").read_text(), "several setup-1.bin several setup-2.bin several setup.exe")
        self.assertTrue(apps.of_file(setup).known["programs"])

    def test_two_starts_and_a_removal(self):
        path = self.file("slow.exe")
        first = threading.Thread(target=apps.open_file, args=(path,))
        first.start()
        end = time.monotonic() + 20
        while not apps.door(apps.of_file(path)).exists() and time.monotonic() < end:
            time.sleep(.05)
        began = time.monotonic()
        self.assertEqual(apps.open_file(path), 0)   # handed over to the one that runs
        self.assertLess(time.monotonic() - began, 3)
        other = self.downloads / "renamed.exe"
        other.write_bytes(path.read_bytes())
        with self.assertRaises(Problem):
            apps.open_file(other)
        with self.assertRaisesRegex(Problem, "Close it first"):   # there may be unsaved work in it
            apps.App(apps.look.key(path)).remove()
        with self.assertRaisesRegex(Problem, "Close it first"):
            apps.remove_all()
        self.assertTrue(apps.ask(apps.App(apps.look.key(path)), "stop"))
        first.join(20)
        apps.App(apps.look.key(path)).remove()
        self.assertFalse(first.is_alive())
        self.assertFalse(apps.of_file(path).place.exists())

    def steps(self):
        """Every step that a start says from here on, each once, with what runs the program."""
        said, put = [], progress.put

        def heard(at, name, data):
            now = json.loads(data)["step"], json.loads(data)["way"]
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
        said = self.steps()
        apps.open_file(path := self.file("good setup.exe", product="Good Paint 1.0"))
        self.assertEqual((said, progress.running()), ([("preparing", ""), ("installer", "Wine")], []))
        said.clear()
        apps.start(apps.of_file(path).key, 1)   # its own small Windows is there already
        self.assertEqual((said, progress.running()), ([("starting", "Wine")], []))
        self.add_proton()
        said.clear()
        apps.open_file(self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3))
        self.assertEqual((said, progress.running()), ([("preparing", ""), ("starting", "Wine"), ("preparing", ""), ("again", "Proton"), ("open", "Proton")], []))

    def test_proton_comes_by_itself(self):
        """Nobody is asked: it is fetched and the program opens. What is said meanwhile is how far the download is."""
        path, seen = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3), []

        def fetch():
            addon.tell(.5, "Downloading")
            seen.extend(progress.running())
            with mock.patch.object(addon, "_waits", True):   # the connection is gone for a while, and the download waits for it
                addon.tell(.5, "Waiting for the connection")
                seen.extend(progress.running())
            addon.tell(.6, "Downloading")
            self.add_proton()
        said = self.steps()
        with mock.patch.object(apps, "with_proton", self.with_proton), mock.patch.object(support, "metered", return_value=False), \
                mock.patch.object(apps, "wanted") as asked, mock.patch.object(support, "add_proton", fetch), mock.patch.object(progress, "PAUSE", 0):
            apps.open_file(path)
        asked.assert_not_called()
        self.assertEqual(said, [("preparing", ""), ("starting", "Wine"), ("proton", ""), ("waiting", ""), ("proton", ""), ("preparing", ""), ("again", "Proton"),
                                ("open", "Proton")])
        note, waits = seen
        self.assertEqual((note["step"], note["part"], progress.words(note)), ("proton", .5, ("Good Tool 1.0", f"Getting Proton, {support.PROTON_MB} MB. This is needed only once.")))
        self.assertEqual((waits["step"], waits["part"], progress.words(waits)[1]), ("waiting", .5, "Waiting for the connection to the internet. The download goes on by itself."))
        app = apps.of_file(path)
        self.assertEqual((app.known["way"], progress.failure(app.known), [title for title, *_ in self.told], progress.running(), [a.key for a in apps.apps(failed=True)]),
                         ("Proton", None, ["Getting Proton for Good Tool 1.0"], [], [app.key]))

    def test_what_counts_as_a_limited_data_plan(self):
        """Only where the network says that data is not limited do 599 MB come without a question. Where nothing says how it is, the user is asked."""
        def says(text, code=0):
            return mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], code, text, ""))
        for text, limited in (("u 1\n", True), ("u 3\n", True), ("u 2\n", False), ("u 4\n", False),   # it is, a guess that it is, it is not, a guess that it is not
                              ("u 0\n", True), ("u 5\n", True), ("u 24\n", True), ("", True), ("s \"no\"\n", True), ("u\n", True), ("u 2 4\n", True)):   # unknown, and no answer of that kind
            with self.subTest(text=text), says(text) as asked:
                self.assertIs(support.metered(), limited)
        self.assertEqual((asked.call_args.args[0][:3], asked.call_args.args[0][-1], asked.call_args.kwargs["timeout"]), (["busctl", "--system", "get-property"], "Metered", 2))
        with says("u 2\n", 1):   # an answer that failed says nothing
            self.assertIs(support.metered(), True)
        for error in (subprocess.TimeoutExpired("busctl", 2), FileNotFoundError(2, "No such file or directory"), PermissionError(13, "Permission denied")):
            with self.subTest(error=error), mock.patch.object(subprocess, "run", side_effect=error):   # nobody answers in time, or nobody is there to be asked
                self.assertIs(support.metered(), True)
        self.assertEqual(progress.words({"name": "x", "step": "asking"})[1],
                         f"It did not run in Wine. A message asks whether to get Proton, {support.PROTON_MB} MB, because this network may have a limited data plan.")

    def test_proton_where_data_is_limited(self):
        """There the user is asked first. Without a yes nothing is fetched, and Matjon keeps what was said."""
        path = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3)
        said = self.steps()
        with mock.patch.object(apps, "with_proton", self.with_proton), mock.patch.object(support, "metered", return_value=True), \
                mock.patch.object(apps, "wanted", return_value=False) as asked, mock.patch.object(support, "add_proton", side_effect=self.add_proton) as get:
            apps.open_file(path)
            asked.assert_called_once()
            get.assert_not_called()
            app = apps.of_file(path)
            kept = progress.failure(app.known)
            self.assertEqual(said, [("preparing", ""), ("starting", "Wine"), ("asking", "")])
            self.assertEqual((kept["title"], kept["file"], app.known["proton"], app.home.exists(), self.told), ("Good Tool 1.0 did not start", str(path), True, False, []))
            self.assertIn("Proton is another way to run it", kept["text"])
            self.assertEqual((apps.apps(), [a.key for a in apps.apps(failed=True)], progress.running()), ([], [app.key], []))
            asked.return_value = True
            apps.open_file(path)
            get.assert_called_once()
        app = apps.of_file(path)   # it ran, so what went wrong before is over
        self.assertEqual((app.known["way"], progress.failure(app.known), [a.key for a in apps.apps(failed=True)]), ("Proton", None, [app.key]))

    def test_proton_that_can_not_be_fetched(self):
        path = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3)
        with mock.patch.object(apps, "with_proton", self.with_proton), mock.patch.object(support, "metered", return_value=False), \
                mock.patch.object(support, "add_proton", side_effect=Problem("The download was cut off. Check your connection and try again.")):
            apps.open_file(path)
        app = apps.of_file(path)
        kept = progress.failure(app.known)
        self.assertEqual(([title for title, *_ in self.told], kept["title"], kept["file"], app.home.exists(), progress.running()),
                         (["Getting Proton for Good Tool 1.0", "Proton could not be fetched"], "Proton could not be fetched", str(path), False, []))
        self.assertIn("The download was cut off.", kept["text"])
        self.add_proton()   # the next time it is there: nothing holds the app, and what was kept goes
        apps.open_file(path)
        self.assertEqual((apps.of_file(path).known["way"], progress.failure(apps.of_file(path).known)), ("Proton", None))
        apps.of_file(path).remove()
        self.assertEqual(apps.apps(failed=True), [])

    def test_nobody_reads_what_the_system_says(self):
        """A Problem keeps its words. Of an error of the system a sentence is said, without its number and without a path."""
        self.assertEqual(addon.plain(Problem("Proton needs 3 GB of free disk space.")), "Proton needs 3 GB of free disk space.")
        with mock.patch("sys.stderr", new=io.StringIO()) as log:
            for error, start in ((OSError(errno.ENOSPC, "No space left on device", "/home/a/b"), "The disk is full."),
                                 (OSError(errno.EDQUOT, "Disk quota exceeded"), "The disk is full."),
                                 (PermissionError(errno.EACCES, "Permission denied", "/home/a/b"), "A file or folder that is needed"),
                                 (OSError(errno.EROFS, "Read-only file system", "/home/a/b"), "A file or folder that is needed"),
                                 (FileNotFoundError(errno.ENOENT, "No such file or directory", "/home/a/b"), "A file that is needed"),
                                 (OSError(errno.EIO, "Input/output error", "/home/a/b"), "The disk that holds the files"),
                                 (ConnectionResetError(errno.ECONNRESET, "Connection reset by peer"), "Something went wrong."), (OSError("anything"), "Something went wrong.")):
                said = addon.plain(error)
                self.assertTrue(said.startswith(start), said)
                self.assertFalse(any(word in said for word in ("Errno", "/home", "reset by peer", "anything")), said)
        self.assertEqual(log.getvalue().count("\n"), 8)   # whoever looks for the cause finds each of them there
        self.assertIn("[Errno 28] No space left on device: '/home/a/b'", log.getvalue())

    def test_what_did_not_run_is_kept_for_the_store(self):
        path = self.file("lonely.exe", product="Lonely 1.0")
        apps.open_file(path)
        app = apps.of_file(path)
        kept = progress.failure(app.known)
        self.assertEqual((kept["title"], kept["text"], kept["file"]), self.told[0] + (str(path),))
        self.assertEqual((kept["title"], apps.apps(), [(a.key, a.name) for a in apps.apps(failed=True)]), ("Lonely 1.0 did not start", [], [(app.key, "Lonely 1.0")]))
        self.assertLess(abs(kept["time"] - time.time()), 60)
        with mock.patch.object(seal, "start", side_effect=subprocess.SubprocessError):   # what stops a start before the program is kept too
            with self.assertRaisesRegex(Problem, "can't keep programs for Windows apart"):
                apps.open_file(other := self.file("x.exe"))
        self.assertEqual([progress.failure(a.known)["title"] for a in apps.apps(failed=True)], ["Lonely 1.0 did not start", apps.CANT])
        self.assertEqual(apps.forget(apps.of_file(other).key), "x")   # "Forget" in Matjon: what never ran goes with all that it left
        # What the system itself says about a disk is for the log. The user reads a sentence, there and in Matjon.
        with mock.patch.object(seal, "start", side_effect=OSError(errno.ENOSPC, "No space left on device", "/home/a/b")), \
                mock.patch("sys.stderr", new=io.StringIO()) as log, self.assertRaises(OSError):
            apps.open_file(full := self.file("y.exe"))
        self.assertEqual(progress.failure(apps.of_file(full).known)["text"], "The disk is full. Make room on it and try again.")
        self.assertIn("No space left on device", log.getvalue())
        apps.forget(apps.of_file(full).key)
        done = subprocess.run([sys.executable, "-I", "/usr/bin/valcon-windows", "forget", app.key], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout, apps.apps(failed=True), list(apps.APPS.iterdir())), (0, "Lonely 1.0 is forgotten.\n", [], []))
        apps.open_file(good := self.file("portable.exe"))   # one that ran before stays, and only the words about its last start go
        app = apps.of_file(good)
        app.save(failed=progress.failed("portable did not start", "Nobody knows why."))
        self.assertEqual([a.key for a in apps.apps(failed=True) if progress.failure(a.known)], [app.key])
        self.assertEqual(apps.forget(app.key), app.name)
        app = apps.App(app.key)
        self.assertEqual((progress.failure(app.known), app.known["worked"], app.home.exists(), [a.key for a in apps.apps(failed=True)]), (None, True, True, [app.key]))

    def test_stop_while_it_runs(self):
        path = self.file("long.exe")
        key = look.key(path)
        first = threading.Thread(target=apps.open_file, args=(path,))
        first.start()
        end = time.monotonic() + 30
        while not apps.door(apps.App(key)).exists() and time.monotonic() < end:
            time.sleep(.05)
        note = self.at_step(key, "starting")
        self.assertEqual((note["side"], note["way"], progress.words(note)), ("windows", "Wine", ("long", "Starting it with Wine.")))
        self.assertEqual(apps.stop(key), "long")
        first.join(30)
        self.assertFalse(first.is_alive())
        app = apps.App(key)   # the user ended it: that is no failure, and nothing stays of a program that never ran
        self.assertEqual((self.told, progress.failure(app.known), app.home.exists(), apps.apps(failed=True), progress.running()), ([], None, False, [], []))
        with self.assertRaisesRegex(Problem, "long is not running"):
            apps.stop(key)

    def test_stop_from_another_process(self):
        """The command itself in a process of its own, as the Start menu and the store start it."""
        command = [sys.executable, "-I", "/usr/bin/valcon-windows"]
        path = self.file("long.exe")
        key = look.key(path)
        start = subprocess.Popen([*command, "open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(start.wait)
        self.addCleanup(start.kill)
        self.assertEqual(self.at_step(key, "starting")["pid"], start.pid)
        stopped = subprocess.run([*command, "stop", key], capture_output=True, text=True)
        self.assertEqual((stopped.returncode, stopped.stdout, start.wait(30)), (0, "long was stopped.\n", 0))
        app = apps.App(key)
        self.assertEqual((progress.failure(app.known), app.home.exists(), apps.apps(failed=True), progress.running()), (None, False, [], []))
        again = subprocess.run([*command, "stop", key], capture_output=True, text=True)
        self.assertEqual((again.returncode, again.stdout, again.stderr), (1, "", "long is not running.\n"))
        for bad in ("../x", "", "A" * 24):
            self.assertEqual(subprocess.run([*command, "stop", bad], capture_output=True, text=True).stderr, "There is no such app.\n")

    def test_stop_while_proton_is_fetched(self):
        """Nothing runs yet that could be closed, so the start itself is told to end. It tidies up and leaves nothing that holds the app."""
        path = self.file("onlyproton.exe", product="Good Tool 1.0", subsystem=3)
        key = look.key(path)
        code = f"import sys, time; sys.path.insert(0, {str(LIB if LIB.is_dir() else '/usr/lib/valcon-apps')!r})\n" \
               "from valcon_apps import addon, progress\nfrom valcon_windows import apps, support\n" \
               "def fetch():\n    for part in range(1, 600):\n        addon.tell(part / 600, 'Downloading'); time.sleep(.1)\n" \
               "support.add_proton, apps.tell = fetch, lambda *words, **more: None\nprogress.unwind_on_stop()\n" \
               "try:\n    apps.open_file(sys.argv[1], choice='proton')\nexcept (addon.Problem, OSError) as error:\n    sys.exit(0 if progress.stopped() else str(error))\n"
        command = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()), "valcon-windows")   # called as the command that starts it is
        command.write_text(code)
        start = subprocess.Popen([sys.executable, str(command), str(path)], stdin=subprocess.DEVNULL)
        self.addCleanup(start.wait)
        self.addCleanup(start.kill)
        end = time.monotonic() + 30
        while not (note := self.at_step(key, "proton"))["part"] and time.monotonic() < end:
            time.sleep(.05)
        self.assertEqual((note["pid"], 0 < note["part"] < 1, progress.words(note)[0]), (start.pid, True, "Good Tool 1.0"))
        with self.assertRaisesRegex(Problem, "Proton is still being downloaded"):
            apps.open_file(path)
        self.assertEqual((apps.stop(key), start.wait(30)), ("Good Tool 1.0", 0))
        app = apps.App(key)
        self.assertEqual((progress.failure(app.known), app.known["choice"], app.home.exists(), apps.apps(failed=True), progress.running()), (None, "", False, [], []))
        self.add_proton()
        self.assertEqual(apps.open_file(path), 0)   # and nothing holds it
        self.assertEqual(apps.of_file(path).known["way"], "Proton")

    def test_a_folder_that_no_program_may_see(self):
        acme = HOME / "engagements/acme"
        for path, folder in ((self.file("attack.exe"), self.downloads), (self.file("x.exe", acme), acme), (self.file("y.exe", acme / "deep/bin"), acme / "deep"),
                             (self.file("z.exe", HOME / "Games/One"), HOME), (self.file("z.exe", HOME / "Games/One"), HOME / "Games/Two")):   # nor one that it does not lie in
            with self.assertRaisesRegex(Problem, "can't see this folder"):
                apps.open_file(path, folder)


if __name__ == "__main__":
    unittest.main()
