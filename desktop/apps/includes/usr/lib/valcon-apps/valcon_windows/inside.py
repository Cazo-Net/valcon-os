"""Runs behind the seal, next to the program for Windows, and starts it. What it says is believed no more than the program itself.

    inside.py prepare     make the small Windows that each program gets a copy of
    inside.py             read one JSON object per line from standard input, and answer the same way
"""
import base64
import contextlib
import ctypes
import filecmp
import hashlib
import itertools
import json
import os
import pathlib
import queue
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [HERE, os.path.dirname(HERE)]   # -I leaves them out. At the end, so that nothing in them hides a part of Python
import keyboard

HOME = pathlib.Path(os.environ["HOME"])
DRIVE = HOME / ".wine/drive_c"
LOG = HOME / "last.log"
ATTEMPT = threading.local()   # a prefix can run more than one installed program at once
NO_SCREEN = 3
PREFIX_ERROR = 4
EARLY = 20   # seconds; an error after that is the program's own business
LATE = 120   # what ran that long has worked, even if it crashed in the end
LEFT = 10   # how long the helpers of a crashed program may go on without a window
# Name, Windows version, more environment. The first is for nearly all; each other one has helped some program.
WAYS = {"Windows 10": (None, {}), "Windows 7": ("win7", {}), "Windows XP": ("winxp64", {}), "Windows 10 without 3D": (None, {"WINED3D_CONFIG": "renderer=gdi"})}
MENUS = ("users/*/AppData/Roaming/Microsoft/Windows/Start Menu", "ProgramData/Microsoft/Windows/Start Menu", "users/*/Desktop")
HELPERS = re.compile(r"unins|setup|install|redist|dotnet|crash|report|updat|readme|read me|manual|website|web site|license|on the web|release notes|documentation|\bhelp\b|helper|\bfaq\b", re.I)
SERVICES = {b"services", b"winedevice", b"plugplay", b"svchost", b"explorer", b"rpcss", b"tabtip", b"conhost", b"wineboot", b"spoolsv"}
MISSING_DLL = re.compile(r"Library (\S+) \(which is needed by [^\n]*not found")
NO_NET = re.compile(r"aka\.ms/dotnet-core-applaunch\?([\w.&=-]+)")   # the address that a program made with .NET names if it doesn't find it
NOT_PROGRAMS = {".chm", ".hlp", ".htm", ".html", ".ini", ".log", ".md", ".pdf", ".rtf", ".txt", ".url"}
# /dotnet is empty until a program needs it. Newer versions also run what was made for older ones. Without .NET's own window about errors, one is noticed here.
NET_WAY = {"DOTNET_ROOT": r"Z:\dotnet\x64", "DOTNET_ROOT_X86": r"Z:\dotnet\x86", "DOTNET_ROOT(x86)": r"Z:\dotnet\x86", "DOTNET_ROLL_FORWARD": "Major",
           "DOTNET_DISABLE_GUI_ERRORS": "1"}
FONTS = {"Inter": ("Segoe UI", "Segoe UI Light", "Segoe UI Semilight", "Segoe UI Semibold", "Trebuchet MS", "Corbel", "Candara"),
         "Noto Sans": ("Verdana", "Lucida Sans Unicode", "Lucida Grande"), "Carlito": ("Calibri",), "Caladea": ("Cambria", "Constantia"),
         "Cascadia Mono": ("Consolas", "Lucida Console"), "Liberation Sans": ("Arial", "Microsoft Sans Serif", "Franklin Gothic Medium"),
         "Liberation Serif": ("Times New Roman", "Georgia", "Palatino Linotype"), "Liberation Mono": ("Courier New",), "Comic Neue": ("Comic Sans MS",),
         "Noto Sans CJK JP": ("MS Gothic", "MS PGothic", "MS UI Gothic", "Meiryo", "Yu Gothic"), "Noto Sans CJK KR": ("Malgun Gothic", "Gulim"),
         "Noto Sans CJK SC": ("Microsoft YaHei", "Microsoft YaHei UI", "SimSun", "SimHei"), "Noto Sans CJK TC": ("Microsoft JhengHei", "MingLiU", "PMingLiU")}
# Windows has a font of its own for each of these scripts.
FONTS |= {f"Noto Sans {script}": names for script, names in {
    "Devanagari": ("Mangal", "Nirmala UI"), "Bengali": ("Vrinda",), "Gurmukhi": ("Raavi",), "Gujarati": ("Shruti",), "Oriya": ("Kalinga",), "Tamil": ("Latha",),
    "Telugu": ("Gautami",), "Kannada": ("Tunga",), "Malayalam": ("Kartika",), "Sinhala": ("Iskoola Pota",), "Georgian": ("Sylfaen",), "Ethiopic": ("Nyala",),
    "Khmer": ("DaunPenh",), "Lao": ("DokChampa",), "Myanmar": ("Myanmar Text",), "Thaana": ("MV Boli",)}.items()}
# Some programs only look into the folder of fonts and don't ask Windows, such as BleachBit. It is empty in Wine. These are copies, and few:
# with links to Tahoma there, Geany stayed black and Sigil crashed. The third part is the font's own name: Wine takes a font from this folder
# in place of the system's, but leaves it out of the list of fonts that newer programs read, so that Chromium found only slanted letters.
FONT_FILES = {"arial.ttf": ("LiberationSans-Regular.ttf", "Liberation Sans"), "arialbd.ttf": ("LiberationSans-Bold.ttf", "Liberation Sans Bold"),
              "cour.ttf": ("LiberationMono-Regular.ttf", "Liberation Mono"),
              "couri.ttf": ("LiberationMono-Italic.ttf", "Liberation Mono Italic"),   # Lapce crashes if there is no slanted letter at all
              "times.ttf": ("LiberationSerif-Regular.ttf", "Liberation Serif")}
FONT_LISTS = [rf"HKEY_LOCAL_MACHINE\Software\{part}Microsoft\Windows NT\CurrentVersion\Fonts" for part in ("", "Wow6432Node\\")]
POWERSHELL = r"PowerShell\1\ShellIds\Microsoft.PowerShell"
SETTINGS = {
    r"HKEY_CURRENT_USER\Software\Wine\Fonts\Replacements": {name: ours for ours, names in FONTS.items() for name in names},
    r"HKEY_CURRENT_USER\Control Panel\Desktop": {"FontSmoothingGamma": 1400},   # Java 8 ends if smooth text has none
    r"HKEY_CURRENT_USER\Software\Wine\AppDefaults\msedgewebview2.exe": {"Version": "win7"},   # web pages in a window stay empty otherwise
    r"HKEY_CURRENT_USER\Software\Wine\AppDefaults\marktext.exe\X11 Driver": {"Decorated": "N"},   # it draws its own title, below Wine's
    # Controllers: Wine wants to reach a DualSense, a DualShock 4 and some flight sticks past Linux' own drivers. The seal doesn't show the way to that, so
    # it left them out. With this it takes them like all others.
    r"HKEY_LOCAL_MACHINE\System\CurrentControlSet\Services\winebus": {"DisableHidraw": 1},
    # Some installers only want to know that it is there.
    **{rf"HKEY_LOCAL_MACHINE\Software\{part}Microsoft\{POWERSHELL}": {"Path": r"C:\windows\System32\WindowsPowerShell\v1.0\powershell.exe"} for part in ("", "Wow6432Node\\")},
}
# What single programs need with Wine, by the beginning of their name.
ALONE = {"gnucash": {"PANGOCAIRO_BACKEND": "fc"},   # text: its letters lie on each other
         # Picture: Direct3D makes it crash at some starts. Web pages in it: their faster way ends it without a word at every second start.
         "jabref": {"JAVA_TOOL_OPTIONS": "-Dprism.order=sw -Dcom.sun.webkit.useJIT=false"},
         "jadx": {"JAVA_TOOL_OPTIONS": "-Dflatlaf.useWindowDecorations=false"},   # window: Wine's title bar covers its menu
         "supersonic": {"WINEDLLOVERRIDES": "smtc="},   # sound keys: its part for them wants more of Windows
         "musescore": {"QSG_RHI_BACKEND": "opengl"}}   # picture: it stands still with Direct3D
# Proton brings libraries of its own, and takes the old way to 32-bit programs unless it is told, which the seal refuses.
PROTON = {"WINEARCH": "wow64", "LD_LIBRARY_PATH": "/wine/lib/x86_64-linux-gnu", "WINEDLLPATH": "/wine/lib/vkd3d:/wine/lib/wine", "XLOCALEDIR": "/wine/share/X11/locale",
          "WINEFSYNC": "1", "WINENTSYNC": "1", "WINE_LARGE_ADDRESS_AWARE": "1", "DXVK_LOG_LEVEL": "none", "VKD3D_DEBUG": "none", "VKD3D_SHADER_DEBUG": "none"}
PROTONS_USER = "steamuser"   # its name for the user, whatever the environment says
# Its way to 3D: DXVK and VKD3D turn Microsoft's Direct3D into Vulkan.
PROTONS_3D = [pathlib.Path(f"/wine/lib/wine/{part}/{kind}-windows/{name}.dll") for part, names in
              (("dxvk", ("d3d8", "d3d9", "d3d10core", "d3d11", "dxgi")), ("vkd3d-proton", ("d3d12", "d3d12core"))) for name in names for kind in ("x86_64", "i386")]
WORDS = {"imageglass": ["/ShouldUseExplorerSortOrder=false"],   # it asks Windows' own file manager, which isn't there, and ends
         "systeminformer-": ["-install", "-silent"]}   # the pages of its setup crash
CRASHED = re.compile(r"wine: Unhandled (page fault|exception|stack overflow|illegal instruction|division by zero)")
OWN = {"common files", "internet explorer", "windows media player", "windows nt"}   # what every Windows has


def wine(*command, **more):
    return subprocess.run(["wine", *command], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more).returncode


def setting(key, name, value, kind="REG_SZ"):
    wine("reg", "add", key, "/v", name, "/t", kind, "/d", str(value), "/f")


def keep(note, usual, key, name, value, kind="REG_SZ"):
    """A setting that depends on this computer. usual is what holds without one."""
    if (keyboard.noted(HOME, note) or usual) != str(value):
        setting(key, name, value, kind)
        setting(keyboard.NOTES, f"Valcon {note}", value)


def current_log():
    return getattr(ATTEMPT, "log", LOG)


@contextlib.contextmanager
def launch_log():
    """Separate stderr and retry state for each simultaneous launch in this prefix.

    Keep the most recently finished launch's log for diagnosis, not every log forever.
    """
    with tempfile.NamedTemporaryFile(dir=HOME, prefix=".valcon-launch-", suffix=".log", delete=False) as file:
        path = pathlib.Path(file.name)
    ATTEMPT.log = path
    ATTEMPT.crashed = False
    try:
        yield
    finally:
        del ATTEMPT.log
        ATTEMPT.crashed = False
        with contextlib.suppress(OSError):
            path.replace(LOG)
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def clear_launch_logs():
    """The caller holds the prefix's launch lock. Reap logs from interrupted sessions before starting workers."""
    for path in HOME.glob(".valcon-launch-*.log"):
        with contextlib.suppress(OSError):
            path.unlink()


def log_end(since=0):
    """The last words of this launch, from a place in its log on. Some write hundreds of MB."""
    path = current_log()
    with path.open("rb") as log:
        size = path.stat().st_size
        log.seek(max(since if since <= size else 0, size - 100000))
        return log.read().decode("utf-8", "replace")


def missing_runtime(text):
    """Prefer the actual missing shared runtime to cascading app DLL errors."""
    from valcon_windows import look
    return next((name for name in MISSING_DLL.findall(text) if look.runtime_dependency(name)), "")


def proton():
    return os.path.isdir("/wine/lib/wine/i386-unix")


def for_proton():
    """An app can change between Proton and Wine. So both use the same folder for the user."""
    os.environ.update(PROTON)
    # Wine's own way to 3D takes its place on a graphics card that is too old for it. Without any card the processor draws, which can do both.
    fits = Starter.drawn_by_the_processor()
    if not fits:
        # A broken Vulkan driver must not hold the whole sealed launch open.
        # Use Wine's builtin graphics path when the capability check fails.
        try:
            fits = not subprocess.run([sys.executable, "-I", f"{HERE}/vulkan.py"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, timeout=8).returncode
        except (OSError, subprocess.SubprocessError):
            fits = False
    os.environ["WINEDLLOVERRIDES"] += f";{','.join(sorted({file.stem for file in PROTONS_3D}))}={'n,b' if fits else 'b'}"
    # Proton's icu.dll, icuuc.dll and icuin.dll only pass on to files/lib/wine/icu, which support.PROTON_LEAVES does not unpack. .NET 5 and
    # newer finds them, can't use them and ends at once ("Cannot get symbol u_charsToUChars from libicuuc"). Without them it asks Windows
    # itself, as it does in plain Wine, which has no such files. A program's own files of these names still load.
    os.environ["WINEDLLOVERRIDES"] += ";icu,icuin,icuuc=n"
    with contextlib.suppress(OSError):
        (DRIVE / "users/windows").mkdir(parents=True, exist_ok=True)
        (DRIVE / "users" / PROTONS_USER).symlink_to("windows")


def protons_files():
    """Put links to Proton's way to 3D and to its fonts into the small Windows, or take them away for Wine, which then puts its own there again.
    Without Tahoma in that folder, programs made with Electron crash in Proton. In Wine it does harm there, see FONT_FILES."""
    wanted = {}
    if proton():
        wanted = {DRIVE / "windows" / ("system32" if "x86_64" in file.parts[-2] else "syswow64") / file.name: file for file in PROTONS_3D}
        wanted |= {DRIVE / "windows/Fonts" / file.name: file for file in pathlib.Path("/wine/share/wine/fonts").glob("*.ttf") if file.name not in FONT_FILES}
    for folder in ("system32", "syswow64", "Fonts"):
        with contextlib.suppress(OSError):
            for place in list((DRIVE / "windows" / folder).iterdir()):
                if place.is_symlink() and place not in wanted and place.readlink().is_relative_to("/wine"):
                    place.unlink()
    for place, file in wanted.items():
        with contextlib.suppress(OSError):
            if not place.is_symlink() and place.parent.is_dir():
                place.unlink(missing_ok=True)
                place.symlink_to(file)


def change_over(force=False):
    """Prepare this prefix for the current engine before starting the app.
    A failed wineboot must not be followed by a start using half-updated DLLs."""
    try:
        current = int(os.stat("/wine/share/wine/wine.inf").st_mtime)
    except OSError:
        current = None   # some builds do not expose the timestamp in this location
    try:
        previous = int((HOME / ".wine/.update-timestamp").read_text())
    except (OSError, ValueError):
        previous = None
    if current is not None and previous == current and not force:
        return True
    try:
        code = wine("wineboot", "-i", env={name: value for name, value in os.environ.items() if name != "DISPLAY"})
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            subprocess.run(["wineserver", "-k"])
    return code == 0


def prepare():
    if wine("wineboot", "-i"):
        return 1
    protons_files()
    setting(r"HKCU\Software\Wine\WineDbg", "ShowCrashDialog", 0, "REG_DWORD")
    for name, value, kind in (("FontSmoothing", 2, "REG_SZ"), ("FontSmoothingType", 2, "REG_DWORD"), ("FontSmoothingOrientation", 1, "REG_DWORD")):
        setting(r"HKCU\Control Panel\Desktop", name, value, kind)
    for name in ("MS Shell Dlg", "MS Shell Dlg 2"):
        setting(r"HKLM\Software\Microsoft\Windows NT\CurrentVersion\FontSubstitutes", name, "Inter")
    settings()
    subprocess.run(["wineserver", "-w"])
    folders()
    return 0


def folders():
    """What a program saves in "Documents", "Pictures" and so on lands in the folder that the user sees too."""
    for name in ("Documents", "Downloads", "Music", "Pictures", "Videos"):
        place, files = DRIVE / "users/windows" / name, HOME / "Files"
        if place.is_symlink() and place.readlink() == files:
            continue
        with contextlib.suppress(OSError):   # a program can do with these folders what it likes, and that must not keep it from starting
            if place.is_symlink():
                place.unlink()
            elif place.exists():
                move_out(place, files)
                place.rmdir()
            place.symlink_to(files)


def move_out(place, files):
    """Move what was saved in this folder to the user's own. Nothing there is replaced."""
    for entry in list(place.iterdir()):
        if entry.name.lower() == "desktop.ini":
            entry.unlink()
        elif entry.is_dir() and not entry.is_symlink() and not any(entry.iterdir()):
            entry.rmdir()
        else:
            move(entry, files)


def move(entry, files):
    target, n = files / entry.name, 2
    while os.path.lexists(target):
        target, n = files / f"{entry.stem} ({n}){entry.suffix}", n + 1
    shutil.move(entry, target)


def from_the_desktop():
    """Many programs save on their "Desktop" at first, which nobody sees. Shortcuts and programs stay there, and folders with nothing else."""
    def saved(entry):
        return entry.is_file() and not entry.is_symlink() and entry.suffix.lower() not in (".lnk", ".url", ".ini", ".exe")
    with contextlib.suppress(OSError):
        for entry in list((DRIVE / "users/windows/Desktop").iterdir()):
            if saved(entry) or entry.is_dir() and not entry.is_symlink() and any(map(saved, entry.rglob("*"))):
                with contextlib.suppress(OSError):   # one that can't be moved must not keep the others there
                    move(entry, HOME / "Files")


def settings():
    """What the small Windows needs besides. Installed programs get it at their next start: fonts that every Windows has, and what stands in for
    them. Some programs refuse to start without one, and others draw boxes. True if something was new."""
    note = hashlib.sha256(repr((SETTINGS, FONT_FILES)).encode()).hexdigest()
    if keyboard.noted(HOME, "settings") == note:
        return False
    listed = {}
    for name, (ours, title) in FONT_FILES.items():
        file = DRIVE / "windows/Fonts" / name
        for folder in ("", "truetype/liberation/"):   # seal.fonts() has them all in one folder
            with contextlib.suppress(OSError):
                if not file.exists():   # a program may have brought the real one
                    shutil.copyfile(f"/usr/share/fonts/{folder}{ours}", file)
                if filecmp.cmp(f"/usr/share/fonts/{folder}{ours}", file, shallow=False):
                    listed[f"{title} (TrueType)"] = name
                break
    lines = ["REGEDIT4"]
    for key, values in [*SETTINGS.items(), *((key, listed) for key in FONT_LISTS), (keyboard.NOTES, {"Valcon settings": note})]:
        lines += ["", f"[{key}]", *('"{}"={}'.format(name, f"dword:{value:08x}" if isinstance(value, int) else '"{}"'.format(value.replace("\\", "\\\\")))
                                    for name, value in values.items())]
    file = HOME / "settings.reg"
    file.write_text("\n".join([*lines, ""]))
    wine("regedit", "/S", str(file))
    file.unlink()
    return True


def running():
    """The programs that run now, without the services of Windows."""
    found = set()
    for place in pathlib.Path("/proc").glob("[0-9]*/cmdline"):
        try:
            name = place.read_bytes().partition(b"\0")[0].lower().replace(b"/", b"\\").rpartition(b"\\")[2]
        except OSError:
            continue
        # Inno Setup can hand off to a temporary executable and exit before
        # its first window. Keep watching that child just like a regular exe.
        if name.endswith(b".tmp") or (b".exe" in name and name.partition(b".exe")[0] not in SERVICES):
            found.add(place.parent.name)
    return found


def folded(name):
    """The same for capital and small letters. Wine makes the name of a window's program small in its own way, which differs for letters such as "İ"."""
    return "".join(letter for letter in unicodedata.normalize("NFKD", os.fsdecode(name)) if not unicodedata.combining(letter)).casefold()


def runs_here(name, number):
    """True if this process is the program of that name behind this seal. Each app has a seal of its own, and all of them count from 1.
    Wine's own window, which asks to wait while the small Windows changes between Wine and Proton, is not one of the app."""
    place, names, name = pathlib.Path(f"/proc/{number}"), set(), folded(name)
    with contextlib.suppress(OSError):
        names.add((place / "cmdline").read_bytes().partition(b"\0")[0].rpartition(b"\\")[2])
        names |= {line.rpartition(b"/")[2] for line in (place / "maps").read_bytes().splitlines() if b"/" in line}   # it may have been started with other words
    return name not in ("", "wineboot.exe") and name in map(folded, names)


class Screen:
    """Which windows are open, asked from the X server."""

    def __init__(self):
        self.x = x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XInternAtom.restype = x.XDefaultRootWindow.restype = ctypes.c_ulong
        self.quiet = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: 0)   # a window can close while it is asked
        x.XSetErrorHandler(self.quiet)
        self.display = ctypes.c_void_p(x.XOpenDisplay(None))
        if not self.display:
            raise OSError("no screen")
        self.root = ctypes.c_ulong(x.XDefaultRootWindow(self.display))

    def ask(self, window, name):
        kind, form, count, rest, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ubyte)()
        atom = ctypes.c_ulong(self.x.XInternAtom(self.display, name, 0))
        if self.x.XGetWindowProperty(self.display, window, atom, ctypes.c_long(0), ctypes.c_long(1 << 16), 0, ctypes.c_ulong(0), ctypes.byref(kind),
                                     ctypes.byref(form), ctypes.byref(count), ctypes.byref(rest), ctypes.byref(data)) or not data:
            return b""
        found = ctypes.string_at(data, count.value * {8: 1, 16: 2, 32: 8}.get(form.value, 0))
        self.x.XFree(data)
        return found

    def windows(self):
        """All that are open, the topmost last. Of each the name of its program's file, as Wine tells it, and the number of its process."""
        told, found = self.ask(self.root, b"_NET_CLIENT_LIST_STACKING"), {}
        for window in struct.unpack(f"{len(told) // 8}L", told):
            name, number = (self.ask(ctypes.c_ulong(window), what) for what in (b"WM_CLASS", b"_NET_WM_PID"))
            found[window] = name.partition(b"\0")[0], int.from_bytes(number[:4], sys.byteorder)
        return found

    def to_front(self, window):
        """Ask the desktop for it, as its task bar does."""
        event = (ctypes.c_long * 24)(33, 0, 0, 0, window, self.x.XInternAtom(self.display, b"_NET_ACTIVE_WINDOW", 0), 32, 2)   # 33: ClientMessage, 2: the user wants it
        self.x.XSendEvent(self.display, self.root, 0, ctypes.c_long(3 << 19), ctypes.byref(event))   # to who manages the windows
        self.x.XFlush(self.display)

    def scale(self):
        found = re.search(rb"^Xft\.dpi:\s*(\d+)", self.ask(self.root, b"RESOURCE_MANAGER"), re.M)
        return min(480, max(96, int(found[1]))) if found else 96


class Starter:
    @property
    def crashed(self):
        return getattr(ATTEMPT, "crashed", False)

    @crashed.setter
    def crashed(self, value):
        ATTEMPT.crashed = value

    def __init__(self):
        self.screen, self.lock, self.told, self.known = Screen(), threading.Lock(), threading.Lock(), None
        self.quiet = []   # what ended at once, without an error and without a window
        self.answers, self.getting = queue.Queue(), threading.Lock()

    def say(self, **what):
        with self.told:
            os.write(1, json.dumps(what).encode() + b"\n")

    def windows(self):
        with self.lock:
            return self.screen.windows()

    def to_front(self):
        """Show the window of this app that was used last. Wine doesn't tell the desktop when a program wants that, and it can lie behind all others."""
        with self.lock:
            if own := [window for window, of in self.screen.windows().items() if runs_here(*of)]:
                self.screen.to_front(own[-1])

    def over(self):
        """True if nothing of this app is open any more. What was just closed can take some seconds to end."""
        end = time.monotonic() + 5
        while not any(runs_here(*of) for of in self.windows().values()):
            if not running():
                return True
            if time.monotonic() > end:
                break
            time.sleep(.2)
        return False

    def look_of_text(self):
        """Large text on a sharp screen, as everywhere else in Valcon."""
        keep("scale", "96", r"HKCU\Control Panel\Desktop", "LogPixels", self.screen.scale(), "REG_DWORD")

    @staticmethod
    def drawn_by_the_processor():
        """True without a graphics card that Linux can use for 3D. Wine's newer way to 3D and Qt's web pages leave parts of a window empty then."""
        return not any(pathlib.Path("/dev/dri").glob("renderD*"))

    def look_of_3d(self):
        keep("3D", "Y", r"HKCU\Software\Wine\X11 Driver", "UseEGL", "N" if self.drawn_by_the_processor() else "Y")

    def lacks_net(self):
        """The kind (x64 or x86), the version and the name of the .NET that a program looked for last and did not find, or None."""
        found = NO_NET.findall(log_end())
        facts = dict(part.partition("=")[::2] for part in found[-1].split("&")) if found else {}
        version = (facts.get("framework_version") or facts.get("apphost_version") or "").partition(".")[0]
        if not version.isdecimal():
            return None
        if "AspNetCore" in facts.get("framework", ""):   # a part for web servers that Valcon doesn't fetch
            return "", int(version), "ASP.NET Core"
        return facts.get("arch", ""), int(version), ".NET"

    def get_net(self, lacks, late=False):
        """Have .NET fetched. True once it is here. late: the program is not started again by itself."""
        with self.getting:
            self.say(event="needs", kind=lacks[0], version=lacks[1], late=late)
            return self.answers.get()

    def attempt(self, command, environment, folder, worked, console=False, installer=False):
        """Start it. "worked" if it showed a window or ran for a while, "quiet" if it ended at once without an error, and else nothing.
        self.crashed says whether it crashed without ever showing a window. The screen also shows the windows of other apps, which say nothing about this one."""
        before, others, began, seen, asked = self.windows(), running(), time.monotonic(), False, False
        again, before = any(runs_here(*of) for of in before.values()), set(before)
        logfile = current_log()
        since, ended, self.crashed = logfile.stat().st_size, None, False
        if self.drawn_by_the_processor():
            environment = {"QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu", **environment}
        with logfile.open("ab") as log:
            program = subprocess.Popen(command, cwd=folder, env={**os.environ, **NET_WAY, **environment}, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            # Many programs only start another one and end.
            while program.poll() is None or not seen and running() - others:
                if not seen:
                    now = self.windows()
                    if any(runs_here(*of) for window, of in now.items() if window not in before):
                        seen = True
                        worked()
                    before &= now.keys()   # a new window can get the number of one that closed
                if seen and not asked and (lacks := self.lacks_net()):   # an installer often opens its program at the end
                    asked = True
                    self.get_net(lacks, late=True)
                if logfile.stat().st_size > 50 << 20:
                    os.truncate(logfile, 0)
                    since = 0
                if not seen and ended is None and program.poll() is not None:
                    ended = time.monotonic()
                if not seen and ended and time.monotonic() - ended > LEFT:
                    ended = 0   # look once
                    if CRASHED.search(log_end(since)):   # its helpers would wait for it for ever: programs with a web page of Microsoft's Edge
                        for process in running() - others:
                            with contextlib.suppress(OSError, ValueError):
                                os.kill(int(process), signal.SIGKILL)
                        break
                time.sleep(.3)
        lasted = time.monotonic() - began
        if again and not seen:   # with a window open, a second start only tells the first one
            self.to_front()
        # A bootstrapper may spend minutes unpacking before a runtime fails.
        # A known dependency error with a nonzero exit and no window is not
        # a successful start, regardless of how long it ran.
        if not (seen or again) and program.returncode:
            text = log_end(since)
            if NO_NET.search(text) or missing_runtime(text):
                return ""
        # Never rerun a slow installer solely because it had no window.
        # Its final program scan decides whether anything was installed.
        if installer and not console and not (seen or again) and lasted > EARLY:
            return "quiet"
        if seen or again or lasted > LATE:
            return "worked"
        self.crashed = bool(CRASHED.search(log_end(since)))   # the window that Wine shows about a crash can stay longer than EARLY
        if lasted > EARLY and not self.crashed:
            return "worked"
        return "" if program.returncode or self.crashed else "worked" if console else "quiet"

    def start(self, order):
        """Try the ways to run a program, the one that worked last time first, or only as many as the order says."""
        self.crashed = False
        path, known = str(order["path"]), order.get("way")
        if not path.startswith("/"):
            path = str(DRIVE / path)
        name, kind = os.path.basename(path), path.lower().rpartition(".")[2]
        if kind == "lnk":   # the setting for a Windows version goes by the name of the program itself
            with contextlib.suppress(OSError, ValueError, struct.error):
                name = target(pathlib.Path(path).read_bytes())[0].rpartition("\\")[2]
        ways = sorted(WAYS, key=lambda way: way != known)[:order.get("tries")] if name.lower().endswith(".exe") else ["Windows 10"]
        command = {"exe": ["wine", path], "msi": ["wine", "msiexec", "/i", path]}.get(kind, ["wine", "start", "/wait", "/unix", path])
        if kind == "msi" and order.get("quiet_msi"):
            # One explicit attempt. A silent installer can add its shortcuts
            # after msiexec exits. Let the final scan decide before reporting.
            current_log().write_bytes(b"")
            self.attempt([*command, "/qn", "REBOOT=ReallySuppress"], {}, os.path.dirname(path), lambda: None, installer=True)
            self.quiet.append({"program": order.get("program"), "way": ways[0]})
            return
        if order.get("console"):   # in a window that stays, so that its words can be read
            command = ["wine", "wineconsole", "cmd", "/k", "call", "Z:" + path.replace("/", "\\")]

        def of(table):
            return next((what for start, what in table.items() for title in (name, os.path.basename(path)) if title.lower().startswith(start)), None)
        alone = {} if proton() else of(ALONE) or {}
        if "WINEDLLOVERRIDES" in alone:   # besides the seal's own
            alone = {**alone, "WINEDLLOVERRIDES": ";".join(filter(None, (os.environ.get("WINEDLLOVERRIDES"), alone["WINEDLLOVERRIDES"])))}
        if not order.get("console"):
            command += of(WORDS) or []
            if kind == "exe" and squirrel(path):   # the moving picture that they show crashes with some, and leaves half a program behind
                command.append("--silent")
        current_log().write_bytes(b"")
        tried = []
        for way in ways:
            tried.append(way)
            version, more = WAYS[way][0], {**alone, **WAYS[way][1]}
            if more and proton():
                more = {**more, "WINEDLLOVERRIDES": os.environ["WINEDLLOVERRIDES"].replace("=n,b", "=b")}
            place = rf"HKCU\Software\Wine\AppDefaults\{name}"
            if version:
                setting(place, "Version", version)
            elif way != ways[0] or known not in (None, "Windows 10"):
                wine("reg", "delete", place, "/v", "Version", "/f")
            noted = []

            def worked(way=way, noted=noted):
                if not noted:
                    noted.append(way)
                    self.say(event="worked", program=order.get("program"), way=way, icon=icon(pathlib.Path(path)) if order.get("icon") and kind == "exe" else "")
            rest = os.path.dirname(path), worked, order.get("console"), order.get("installer", False)
            # Only this attempt's output is evidence for its next decision.
            current_log().write_bytes(b"")
            ended = self.attempt(command, more, *rest)
            if ended != "worked" and self.crashed and not missing_runtime(log_end()) and not self.lacks_net():
                # Many installers (electron-builder's until 2026) read past the end of their memory, which goes well or not by the size of the environment.
                current_log().write_bytes(b"")
                ended = self.attempt(command, {**more, "VALCON_ROOM": "x" * 1000}, *rest)
            for _ in range(2):   # it may name another version once there is one
                if ended or not (lacks := self.lacks_net()) or not self.get_net(lacks):
                    break
                current_log().write_bytes(b"")
                ended = self.attempt(command, more, *rest)
            if ended == "worked":
                worked()
            elif ended:
                self.quiet.append({"program": order.get("program"), "way": way})
            if ended:
                return
            if self.lacks_net() or missing_runtime(log_end()):
                # Changing Windows version cannot install a shared library.
                # Let the host consider the other verified runtime instead.
                break
        text = log_end()
        missing = MISSING_DLL.findall(text)
        if lacks := self.lacks_net():
            missing = [f"{lacks[2]} {lacks[1]}"]
        elif shared := missing_runtime(text):
            missing = [shared]
        self.say(event="failed", program=order.get("program"), tried=tried, missing=missing[-1:])

    def programs(self, thorough=False):
        """Say what installers have put into the Start menu, when that changed. thorough: or else the largest programs of the topmost folder."""
        files = {}
        for file in sorted(file for menu in MENUS for folder in DRIVE.glob(menu) if PROTONS_USER not in folder.parts for file in folder.rglob("*.lnk")):
            if not only_a_document(file):
                files.setdefault(file.stem, file)
        # Unless that leaves nothing: a program may be called "Bulk Uninstaller".
        files = {name: file for name, file in files.items() if not HELPERS.search(name)} or {n: f for n, f in files.items() if not n.lower().startswith("unins")}
        # Discord's and many other installers (Squirrel) keep a starter here. They fail to add shortcuts if the maker's name ends with a dot.
        files = files or {file.stem: file for updater in DRIVE.glob("users/windows/AppData/Local/*/Update.exe") if any(updater.parent.glob("app-*"))
                          for file in updater.parent.glob("*.exe") if file != updater and not HELPERS.search(file.stem)}
        if not files and thorough:
            # Portable programs unpack themselves beside their own file, which nobody sees outside.
            found = [file for folder in (*DRIVE.glob("Program Files*"), DRIVE / "users/windows/AppData/Local/Programs", HOME / "open")
                     for file in folder.rglob("*.exe") if file.is_file() and not file.is_symlink() and not HELPERS.search(file.stem) and file.parent != HOME / "open"
                     and not OWN.intersection(part.lower() for part in file.relative_to(folder).parts)]
            top = min((len(file.parts) for file in found), default=0)
            files = {file.stem: file for file in sorted(found, key=lambda file: -file.stat().st_size) if len(file.parts) == top}
            files = dict(list(files.items())[:3]) or user_programs()
        if (now := sorted(map(str, files.values()))) != self.known and (now or thorough):   # while a program is updated, there are none for a moment
            self.known = now
            self.say(event="programs", programs=[{"name": name, "path": os.path.relpath(file, DRIVE), "icon": icon(file), "game": game(file)}
                                                 for name, file in list(files.items())[:40]])


# AppData is also used for caches and transient installers. Only examine a
# small number of entries in a product or vendor/product directory, never a
# symlink or a temporary/cache directory. A matching PE executable is stronger
# evidence than the largest arbitrary executable in the user's profile.
APPDATA_SKIP = {"temp", "tmp", "cache", "caches", "packages", "microsoft", "windows", "wine", "crashdumps", "squirreltemp", "programs"}


def user_programs(limit=2048):
    """Recover per-user installations without Start menu shortcuts.

    Only report unambiguous executable/directory-name matches. Do not choose
    between versions or similarly named executables with no shortcut to say
    which one the installer intended. The caller is inside the existing seal.
    """
    from valcon_windows import look
    root = DRIVE / "users/windows/AppData"
    if any(place.is_symlink() for place in (DRIVE / "users", DRIVE / "users/windows", root)):
        return {}
    found = {}
    remaining = limit

    def entries(place):
        nonlocal remaining
        if remaining <= 0 or place.is_symlink():
            return []
        try:
            with os.scandir(place) as listing:
                batch = list(itertools.islice(listing, remaining + 1))
            remaining -= len(batch)
            if remaining < 0:
                return []
            return batch
        except OSError:
            return []

    def directory(entry):
        try:
            return entry.is_dir(follow_symlinks=False) and entry.name.lower() not in APPDATA_SKIP and not entry.name.startswith(".")
        except OSError:
            return False

    def scan(place, depth):
        for entry in entries(place):
            if directory(entry) and depth:
                scan(pathlib.Path(entry.path), depth - 1)
            elif entry.name.lower().endswith(".exe") and look.same_name(pathlib.Path(entry.name).stem) == look.same_name(place.name):
                try:
                    if not entry.is_file(follow_symlinks=False) or HELPERS.search(entry.name):
                        continue
                    path = pathlib.Path(entry.path)
                    facts = look.look(path)
                    if facts.get("run") == "exe" and not facts.get("stop"):
                        found.setdefault(look.same_name(path.stem), []).append(path)
                except (OSError, ValueError):
                    continue

    for base in (root / "Local", root / "Roaming"):
        for entry in entries(base):
            if directory(entry):
                scan(pathlib.Path(entry.path), 1)
    if remaining <= 0:
        return {}   # an incomplete search cannot tell which matches are unique
    return dict(list((paths[0].stem, paths[0]) for _, paths in sorted(found.items()) if len(paths) == 1)[:3])


def squirrel(path):
    """True for the installers of many programs made with Electron, such as Discord's."""
    with contextlib.suppress(OSError), open(path, "rb") as file:
        return "SquirrelTemp".encode("utf-16-le") in file.read(4 << 20)
    return False


def target(data):
    """What a shortcut opens, or an empty text, and the file with its icon, if it names one (Microsoft's MS-SHLLINK)."""
    flags, at = struct.unpack_from("<I", data, 20)[0], 76
    if flags & 1:
        at += 2 + struct.unpack_from("<H", data, at)[0]
    opens = picture = ""
    if flags & 2:
        size, _header, kinds, _volume, base = struct.unpack_from("<5I", data, at)
        if kinds & 1:
            opens = data[at + base:data.index(b"\0", at + base)].decode("cp1252", "replace")
        at += size
    for bit in (4, 8, 16, 32, 64):
        if flags & bit:
            count, wide = struct.unpack_from("<H", data, at)[0], 2 if flags & 128 else 1
            if bit == 64:
                picture = data[at + 2:at + 2 + count * wide].decode("utf-16-le" if wide == 2 else "cp1252", "replace").rstrip("\0")
            at += 2 + count * wide
    return opens, picture


def only_a_document(shortcut):
    """True if it opens a folder or a manual. The Start menu of Valcon is for programs."""
    try:
        path, _picture = target(shortcut.read_bytes())
        place = on_disk(path)
    except (OSError, ValueError, struct.error):
        return False
    return path.endswith("\\") or os.path.splitext(path)[1].lower() in NOT_PROGRAMS or place is not None and place.is_dir()


def on_disk(path):
    """The file for a path on drive C:, where large and small letters are the same."""
    for name, place in ((r"%ProgramFiles(x86)%", r"C:\Program Files (x86)"), ("%ProgramFiles%", r"C:\Program Files"), ("%SystemRoot%", r"C:\windows"),
                        ("%APPDATA%", r"C:\users\windows\AppData\Roaming"), ("%LOCALAPPDATA%", r"C:\users\windows\AppData\Local")):
        path = path.replace(name, place)
    if path[:3].lower() != "c:\\":
        return None
    place = DRIVE
    for part in path[3:].split("\\"):
        place = next((entry for entry in place.iterdir() if entry.name.lower() == part.lower()), None) if place.is_dir() else None
        if place is None:
            return None
    return place


def game(file):
    """What look.game() says about a program, or about the one that a shortcut opens. All that is not Windows' own came with it."""
    from valcon_windows import look
    try:
        program = on_disk(target(file.read_bytes())[0]) if file.suffix.lower() == ".lnk" else file
        return look.game(program, [entry for entry in DRIVE.iterdir() if entry.name.lower() != "windows"]) if program else 0
    except (OSError, ValueError, struct.error):
        return 0


def icon_file(data):
    """The first icon of a program, as the content of an .ico file."""
    if data[:4] == b"\0\0\1\0":
        return data
    pe = struct.unpack_from("<I", data, 60)[0]
    sections, optional = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    wide = struct.unpack_from("<H", data, pe + 24)[0] == 0x20B
    place = struct.unpack_from("<I", data, pe + 24 + (112 if wide else 96) + 2 * 8)[0]
    # Of each section: its size in memory, its address, its size in the file and its place in the file.
    table = [struct.unpack_from("<4I", data, pe + 24 + optional + 40 * n + 8) for n in range(sections)]

    def offset(address):
        return next(raw + address - start for size, start, raw_size, raw in table if start <= address < start + max(size, raw_size))
    root = offset(place)

    def children(directory):
        named, numbered = struct.unpack_from("<2H", data, root + directory + 12)
        return [struct.unpack_from("<2I", data, root + directory + 16 + 8 * n) for n in range(named + numbered)]

    def content(where):
        for _ in range(4):
            if not where & 0x80000000:
                break
            where = children(where & 0x7FFFFFFF)[0][1]
        address, size = struct.unpack_from("<2I", data, root + where)
        return data[offset(address):offset(address) + size]
    kinds = dict(children(0))
    group, images = content(children(kinds[14] & 0x7FFFFFFF)[0][1]), dict(children(kinds[3] & 0x7FFFFFFF))
    count = struct.unpack_from("<H", group, 4)[0]
    head, body = group[:6], b""
    for n in range(count):
        entry = group[6 + 14 * n:20 + 14 * n]
        image = content(images[struct.unpack_from("<H", entry, 12)[0]])
        head += entry[:8] + struct.pack("<2I", len(image), 6 + 16 * count + len(body))
        body += image
    return head + body


def icon(file):
    """A program's icon as 128 x 128 plain pixels, so that nothing outside has to read a picture that a stranger made."""
    from PySide6.QtCore import QBuffer, QByteArray, Qt
    from PySide6.QtGui import QImage, QImageReader
    try:
        sources = [on_disk(path) for path in reversed(target(file.read_bytes()))] if file.suffix.lower() == ".lnk" else [file]
    except (OSError, ValueError, struct.error):
        return ""
    for source in filter(None, sources):
        try:
            data = QByteArray(icon_file(source.read_bytes()))
        except (OSError, ValueError, KeyError, IndexError, StopIteration, struct.error):
            continue
        buffer = QBuffer(data)
        buffer.open(QBuffer.OpenModeFlag.ReadOnly)
        reader, best = QImageReader(buffer, b"ico"), QImage()
        for n in range(max(1, reader.imageCount())):
            reader.jumpToImage(n)
            image = reader.read()
            if image.width() > best.width() or image.width() == best.width() and image.depth() > best.depth():
                best = image
        if not best.isNull():
            best = best.scaled(128, 128, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
            return base64.b64encode(bytes(best.constBits())).decode()
    return ""


def native_vc(path, machine):
    """A native PE DLL of the expected architecture, not Wine's placeholder."""
    from valcon_windows import look
    try:
        if path.is_symlink():
            return False
        head, _ = look.read(path, 4096)
        if head[:2] != b"MZ" or b"Wine builtin DLL" in head[:256] or b"Wine fake DLL" in head[:256]:
            return False
        at = struct.unpack_from("<I", head, 60)[0]
        return head[at:at + 4] == b"PE\0\0" and struct.unpack_from("<H", head, at + 4)[0] == machine and bool(struct.unpack_from("<H", head, at + 22)[0] & 0x2000)
    except (OSError, ValueError, struct.error):
        return False


def install_vc():
    """Unattended Microsoft prerequisites inside this one prefix, never on Linux."""
    from valcon_windows import look
    try:
        for arch in ("x86", "x64"):
            code = wine(f"{HOME}/open/VC_redist.{arch}.exe", "/install", "/quiet", "/norestart", cwd="/tmp", timeout=120)
            # 3010 (restart required) is truncated to eight bits by Unix.
            # A real Linux reboot is never requested; check the installed DLLs.
            if code not in (0, 3010 & 255):
                return 1
            subprocess.run(["wineserver", "-w"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=True)
        native = set()
        for folder, machine in (("system32", 0x8664), ("syswow64", 0x14c)):
            system = DRIVE / "windows" / folder
            with os.scandir(system) as entries:
                found = {entry.name.lower() for entry in itertools.islice(entries, 10000)
                         if look.vc14_dependency(entry.name) and native_vc(pathlib.Path(entry.path), machine)}
            if not {"msvcp140.dll", "vcruntime140.dll"} <= found:
                return 1
            native |= found
        for name in sorted(native):
            if wine("reg", "add", r"HKCU\Software\Wine\DllOverrides", "/v", name.removesuffix(".dll"), "/t", "REG_SZ", "/d", "native,builtin", "/f"):
                return 1
        return int(bool(subprocess.run(["wineserver", "-w"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20).returncode))
    except (OSError, subprocess.SubprocessError):
        return 1


def main(force=False):
    clear_launch_logs()
    try:
        starter, orders = Starter(), queue.Queue()
    except OSError:
        return NO_SCREEN

    def listen():
        for line in sys.stdin:
            order = json.loads(line)
            starter.answers.put(order["got"]) if "got" in order else orders.put(order)
    threading.Thread(target=listen, daemon=True).start()
    protons_files()
    if not change_over(force):
        return PREFIX_ERROR
    if settings():
        subprocess.run(["wineserver", "-k"])   # some parts of Windows read them only when they start
    folders()
    starter.look_of_text()
    starter.look_of_3d()
    with contextlib.suppress(OSError):
        keyboard.write(starter.screen.x, starter.screen.display, HOME, wine)
    working, first = [], True
    while first or working or not orders.empty():
        try:
            order = orders.get(timeout=1)
            if order.get("other") and starter.over():
                break
            first = False
            starter.say(event="took")

            def run(order=order):
                try:
                    with launch_log():
                        starter.start(order)
                except OSError:
                    # A worker exception otherwise disappears when the thread exits.
                    starter.say(event="failed", program=order.get("program"), tried=[], missing=[])
                    return
                subprocess.run(["wineserver", "-w"])   # what it started may still run, such as the program that an installer opens
            working.append(threading.Thread(target=run))
            working[-1].start()
        except queue.Empty:
            pass
        working = [thread for thread in working if thread.is_alive()]
        starter.programs()
    from_the_desktop()
    starter.known = None   # again, now that every picture is there
    starter.programs(thorough=True)
    for order in starter.quiet:
        starter.say(event="quiet", **order)
    return 0


if __name__ == "__main__":
    if proton():
        for_proton()
    sys.exit(prepare() if sys.argv[1:] == ["prepare"] else install_vc() if sys.argv[1:] == ["vc14"] else main(force=sys.argv[1:] == ["switch"]))
