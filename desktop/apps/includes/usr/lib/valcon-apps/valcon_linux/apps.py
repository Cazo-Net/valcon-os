"""The user's AppImages: unpack one, run it, put it into the Start menu, and take it away again.

Each has a folder of its own in ~/.local/share/valcon-linux/apps. "app" is the unpacked program, "home" and "tmp" belong to it while it
runs. "python" has the compiled files of some programs. All four are hostile, so nothing here follows a path in them. "app.json" beside them
is what Valcon knows about it.
"""
import contextlib
import fcntl
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

from valcon_apps import launch, progress, way
from valcon_apps.addon import Problem, plain
from valcon_windows.guard import Guard
from valcon_windows.look import clean

from . import look, seal

DATA = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share")
PLACE = DATA / "valcon-linux"
APPS, MENU = PLACE / "apps", DATA / "applications"
FILES = pathlib.Path.home() / "Apps"
PACKAGES = PLACE / "packages.json"
DPKG = pathlib.Path("/var/lib/dpkg/info")
KEY = re.compile(r"[0-9a-f]{24}")
PATIENCE = 600    # seconds that unpacking may take
SETTLED = 8        # seconds after which a program counts as one that works
FACTS = 1 << 20    # its name and its icon take less
CANT = "This program can't run here"   # what is said above the reason


class Busy(Problem):
    """Something else has the app at the moment. That is no fault of the program, so nothing is kept about it."""


class App:
    def __init__(self, key):
        if not KEY.fullmatch(key):
            raise Problem("There is no such app.")
        self.key, self.place, self.known = key, APPS / key, {}
        self.icon, self.entry = self.place / "icon.png", MENU / f"valcon-linux-{key}.desktop"
        self.steps, self.opened = progress.SILENT, None   # for Matjon, about this start: where it says its steps, and its file
        with contextlib.suppress(OSError, ValueError):
            self.known = json.loads((self.place / "app.json").read_text())

    @property
    def name(self):
        return self.known.get("name") or "App"

    def save(self, **changes):
        self.known.update(changes)
        new = self.place / f"app.json.{os.getpid()}-{threading.get_ident()}"   # two starts of the app may save at the same moment
        new.write_text(json.dumps(self.known, indent=1))
        new.replace(self.place / "app.json")

    def show(self):
        """Its place in the Start menu. The name is the program's own, so it is cut down to what is harmless."""
        MENU.mkdir(parents=True, exist_ok=True)
        name = self.name.replace("\\", "\\\\")   # in these files a backslash starts a special sign
        self.entry.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nComment=A program from a file\nTryExec=/usr/bin/valcon-linux-app\n"
                              f"Exec=/usr/bin/valcon-linux-app start {self.key}\nIcon={self.icon if self.icon.exists() else 'application-x-executable'}\n"
                              f"Categories={'Game' if self.known.get('game') else 'Utility'};\nStartupNotify=true\n")

    @contextlib.contextmanager
    def use(self, alone=False):
        """Hold the app while it runs. alone: nobody else may have it open, and None is given if somebody does."""
        path, how = self.place / "lock", (fcntl.LOCK_EX if alone else fcntl.LOCK_SH) | fcntl.LOCK_NB
        while True:   # a removal may take the folder away at any moment, and a lock in a deleted folder holds nobody off
            seal.folder(self.place)
            with contextlib.suppress(FileNotFoundError), path.open("w") as lock:
                try:
                    fcntl.flock(lock, how)
                except BlockingIOError:
                    yield None
                    return
                if os.path.samestat(os.fstat(lock.fileno()), path.stat()):
                    held = os.dup(lock.fileno())
                    break
        try:
            yield True
        finally:
            os.close(held)

    def remove(self):
        with self.use(alone=True) as mine:
            if not mine:
                raise Problem(f"{self.name} is open. Close it first.")
            self.entry.unlink(missing_ok=True)
            delete(self.place)


def delete(place):
    """Delete a folder in which a program may have closed folders to everyone, itself included, or nested them deeper than a path can be long."""
    for command in (["chmod", "-RP", "u+rwX"], ["rm", "-rf"]):   # neither follows a link in it
        subprocess.run([*command, "--", place], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if place.exists():
        raise Problem("Some of its files could not be deleted.")


def apps(failed=False):
    """The apps that ran here. failed: and those whose last start came to nothing, which Matjon shows with what was said about it."""
    found = [App(place.name) for place in APPS.glob("*") if KEY.fullmatch(place.name)]
    return sorted((app for app in found if app.known.get("worked") or failed and progress.failure(app.known)), key=lambda app: app.name.lower())


def key_of(path):
    """All of the file counts: another program may begin in the same way, and it must not open in place of this one."""
    return look.key(path)


def of_file(path):
    return App(key_of(path))


def opens_at_once(path):
    """True if this file ran before, so that a double click opens it."""
    try:
        facts = look.look(path)
        return facts.get("run") == "appimage" and "stop" not in facts and bool(of_file(path).known.get("worked"))
    except (OSError, ValueError, Problem):
        return False


def tell(title, text=""):
    """Say something on the desktop. Its text is HTML, so names in it are made harmless. Whoever started this may end its children with it."""
    import html
    print(title, text, sep="\n", file=sys.stderr)
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        subprocess.run(["notify-send", "--app-name=Matjon", "--icon=valcon-store", "--", title, html.escape(text)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)


def unpack(app, path):
    """Let the AppImage unpack itself behind the seal. That needs no FUSE, and it starts faster from then on."""
    if (app.place / "app").exists():
        return
    app.steps.say("unpacking")
    if shutil.disk_usage(app.place).free < 5 * os.path.getsize(path) + 10**8:
        raise Problem("There is not enough room on the disk for this app.")
    with tempfile.TemporaryDirectory(dir=app.place, prefix="new-", ignore_cleanup_errors=True) as new:
        # A copy, because the user's own file may not be marked as a program, and nothing should change it. On Btrfs it takes no room.
        if subprocess.run(["cp", "--reflink=auto", "--", path, f"{new}/file"]).returncode or key_of(f"{new}/file") != app.key:
            raise Problem("This file could not be read.")
        os.chmod(f"{new}/file", 0o700)
        sealed = seal.start(seal.command(new, [f"{seal.APP}/file", "--appimage-extract"], writable=True),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.monotonic() + PATIENCE
            while sealed.returncode is None and time.monotonic() < end and shutil.disk_usage(new).free > 10**7:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    sealed.wait(1)
            late = sealed.returncode is None
        finally:   # also when the user ends it meanwhile
            sealed.kill()   # it could write into the program for as long as it runs
            sealed.wait()
        with contextlib.suppress(OSError):   # it may have deleted itself
            os.unlink(f"{new}/file")
        if late or not (os.path.isdir(f"{new}/squashfs-root") and os.path.lexists(f"{new}/squashfs-root/AppRun")):
            raise Problem("This AppImage could not be unpacked. Is the download complete?")
        app.save(**{"name": name_of(path), **facts(app, new, "name")})
        app.steps.name = app.name
        if needs_python_cache(f"{new}/squashfs-root"):
            seal.folder(app.place / "python")   # never inside of "new", where the program could have put a link to somewhere else
        os.chmod(new, 0o700)
        os.rename(new, app.place / "app")
        os.mkdir(new)   # for the end of this block


def name_of(path):
    """What to call a program before it has said its own name: that of its file, without what only says which computer it is for."""
    return clean(re.sub(r"[._-]+(x86_64|amd64|linux|appimage)\b", "", pathlib.Path(path).stem, flags=re.I).replace("_", " ")) or "App"


def needs_python_cache(folder):
    """True if a program in Python comes without its compiled files. It can't write them beside its own, so it would compile itself at every start."""
    kinds = {os.path.splitext(name)[1] for _folder, _folders, files in os.walk(folder) for name in files}
    return ".py" in kinds and ".pyc" not in kinds


def facts(app, folder, what="facts"):
    """What the program says of itself, as the seal tells it: its name, its icon and what kind it is. "name" leaves out the icon, which takes longer."""
    import base64   # here with the picture below, because a program that only starts needs neither
    from valcon_windows.apps import png
    found = {}
    with contextlib.suppress(OSError, ValueError, TypeError, AttributeError, RecursionError, subprocess.TimeoutExpired):
        with seal.start(seal.command(folder, ["/usr/bin/python3", "-I", seal.INSIDE, what]), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL) as sealed:
            late = threading.Timer(60, sealed.kill)
            late.start()
            said = sealed.stdout.read(FACTS).splitlines()
            late.cancel()
            sealed.kill()
        for line in said[:2]:
            word = json.loads(line)
            if name := clean(word.get("name") or ""):
                found = {"name": name}
            found |= {fact: True for fact in ("terminal", "game") if word.get(fact) is True}
            if len(pixels := base64.b64decode(word.get("icon") or "")) == 128 * 128 * 4:
                app.icon.write_bytes(png(pixels, 128))
    return found


class Door:
    """Where the program asks for a web page. It opens in the user's browser: only http and https, and not many in a row."""

    def __init__(self, place):
        self.path, self.last, self.line = place / f"door-{os.getpid()}", 0, socket.socket(socket.AF_UNIX)
        self.path.unlink(missing_ok=True)
        self.line.bind(str(self.path))
        self.line.listen()
        threading.Thread(target=self.answer, daemon=True).start()

    def answer(self):
        while True:
            try:
                knock, _ = self.line.accept()
            except OSError:
                return
            with knock, contextlib.suppress(OSError):
                knock.settimeout(5)
                link = knock.recv(4000).decode("ascii", "replace")
                if time.monotonic() - self.last > 1 and re.fullmatch(r"https?://[!-~]+", link):
                    self.last = time.monotonic()
                    subprocess.Popen(["xdg-open", link], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def close(self):
        self.line.close()
        self.path.unlink(missing_ok=True)


def open_file(path, everything=None, key=""):
    """Run an AppImage. everything: without the seal, so that it can use the user's own files. None: as the last time.
    key: only if it is still the file that the user was shown."""
    if of := way.client(path):
        raise Problem(f"It belongs to the client {clean(of.name)}. Open it in the client's workspace.")
    path = pathlib.Path(path).resolve()
    known = look.look(path)
    if known.get("run") != "appimage" or "stop" in known:
        raise Problem(known.get("stop") or "This is not an AppImage.")
    app = of_file(path)
    if key and key != app.key:
        raise Problem("The file has changed. Open it again.")
    everything = app.known.get("everything", False) if everything is None else everything
    with followed(app, path):
        with app.use(alone=True) as mine:
            if mine:
                for rest in app.place.glob("new-*"):   # the computer went off while one was unpacked
                    delete(rest)
                unpack(app, path)
                app.save(everything=everything)
            elif app.known.get("everything", False) != everything:
                raise Busy(f"{app.name} is already open in another way. Close it first.")
        return run(app)


def start(key):
    app = App(key)
    if not app.known.get("worked"):
        raise Problem("This app is not here any more. Open its file again.")
    with followed(app):
        return run(app)


@contextlib.contextmanager
def followed(app, file=None):
    """While a start of this app goes on, it says its steps for Matjon, and what stops it is kept for the store too.
    A start that the user ended is no failure: nothing is kept, and nothing stays of a program that never ran."""
    app.opened = file
    with progress.Progress("linux", app.key, app.known.get("name") or (name_of(file) if file else "App")) as app.steps:
        try:
            yield
        except Busy:
            raise
        except (Problem, OSError) as error:
            if not progress.stopped():
                write_down(app, CANT, plain(error))
            raise
        finally:
            if progress.stopped() and not app.known.get("worked"):
                with contextlib.suppress(Exception), app.use(alone=True) as mine:
                    if mine:
                        empty(app)


def write_down(app, title, text):
    """Keep what was said about a start that came to nothing, for Matjon."""
    with contextlib.suppress(OSError):   # a full disk is no reason to stop here
        app.save(failed=progress.failed(title, text, app.opened))


def empty(app):
    """A program that never ran takes no room. What was learned about it stays."""
    for part in ("app", "home", "tmp", "python"):
        if (app.place / part).exists():
            delete(app.place / part)


def forget(key):
    """Take an app off the list of those whose last start came to nothing, which Matjon shows. One that never ran goes with all that it
    left here. One that ran before stays, and only the words about its last start go. Returns its name."""
    app = App(key)
    name = app.name
    with app.use(alone=True) as mine:
        if not mine:
            raise Busy(f"{name} is open, or just starting. Close it first.")
        app = App(key)   # as it is now that nothing else has it
        if app.known.get("worked"):
            if app.known.pop("failed", None):
                app.save()
        else:
            app.entry.unlink(missing_ok=True)
            delete(app.place)
    return name


def stop(key):
    """End this app, whatever its starts are doing at the moment: one unpacks it, or its program runs. Returns its name."""
    app = App(key)
    gone = progress.stop("linux", key)
    if gone is None:
        raise Problem(f"{app.name} is not running.")
    if gone is False:
        raise Problem(f"{app.name} does not end. Try again in a moment.")
    return app.name


def end(process, group):
    """End a program that runs without the seal, which does not go with its start by itself: it is asked first. group: with all that it started."""
    for how in (signal.SIGTERM, signal.SIGKILL):
        if process.poll() is None:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, how) if group else process.send_signal(how)
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(4)


def new_home(app):
    """The program's own home folder. What it saves in Downloads, Documents and so on goes to the one folder that the user can see."""
    home = app.place / "home"
    if not home.exists():
        # Without the desktop: Chromium saves nothing where it takes a folder for that.
        settings = seal.folder(seal.folder(home) / ".config")   # nothing ran yet, so these are no traps
        kinds = ("DOCUMENTS", "DOWNLOAD", "MUSIC", "PICTURES", "PUBLICSHARE", "TEMPLATES", "VIDEOS")
        (settings / "user-dirs.dirs").write_text("".join(f'XDG_{kind}_DIR="$HOME/Apps"\n' for kind in kinds))
    return home


def in_terminal(app):
    """A program without a window gets one of the terminal. It stays open at the end, because what the program said is in it."""
    if not app.known.get("worked"):
        app.save(worked=True, missing="")
    app.show()
    return subprocess.run(["konsole", "--hold", "-e", "/usr/bin/valcon-linux-app", "start", app.key], stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def run(app):
    everything, terminal = app.known.get("everything"), app.known.get("terminal", False)
    if terminal and not (sys.stdin.isatty() and sys.stdout.isatty()):
        app.steps.end()   # the start in the terminal's window says its own steps
        return in_terminal(app)
    ways = {} if terminal else {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.PIPE}
    if terminal:
        signal.signal(signal.SIGINT, lambda *_: None)   # Ctrl+C is meant for the program
    with app.use(alone=True) as mine:
        if mine and (app.place / "tmp").exists():   # sockets of a run that is over make some programs wait for it
            delete(app.place / "tmp")
        for door in app.place.glob("door-*") if mine else ():   # of a run that was ended from outside
            door.unlink()
    with app.use() as mine:
        if not mine:
            raise Busy(f"{app.name} is just being removed or prepared. Try again in a moment.")
        if not (app.place / "app").exists():
            raise Problem("This app is not here any more. Open its file again.")
        app.steps.say("starting")
        door, caught = None, threading.Event()
        card = launch.faster_card() if launch.is_game(app.entry.stem, app.known.get("game")) else {}
        if everything:
            root = app.place / "app/squashfs-root"
            process = subprocess.Popen(["/usr/bin/python3", "-I", seal.INSIDE, "run", root / "AppRun"], env={**os.environ, **card, "APPDIR": str(root)},
                                       cwd=pathlib.Path.home(), start_new_session=not terminal, **ways)
        else:
            door, python = Door(app.place), app.place / "python"
            command = seal.command(app.place / "app", ["/usr/bin/python3", "-I", seal.INSIDE, "run", f"{seal.APP}/squashfs-root/AppRun"], new_home(app),
                                   seal.folder(app.place / "tmp"), seal.folder(FILES), door.path, python if python.is_dir() else None, terminal=terminal, card=card)
            process = seal.start(command, **ways)

            def trapped():
                if caught.is_set():   # it may leave more while it is ending
                    return
                caught.set()
                process.kill()
                tell(f"{app.name} was closed", "A program left something in your folder Apps that would have run without protection. "
                     "It can't run any more. To be safe, all apps that use this folder were closed.")
            watch = Guard(FILES, PLACE, trapped)
        said = []

        def listen():
            for line in iter(lambda: process.stderr.readline(4096), b""):
                if len(said) < 400:
                    said.append(line)
        if not terminal:
            threading.Thread(target=listen, daemon=True).start()
        try:
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(SETTLED)
            if terminal or process.returncode in (None, 0, -signal.SIGTERM):   # in a terminal the user reads what went wrong
                failed = app.known.pop("failed", None)   # what went wrong the last time is over
                if not app.known.get("worked"):
                    app.save(worked=True, missing="", **facts(app, app.place / "app"))   # only now, so that the program opens sooner
                elif failed:
                    app.save()
                app.show()
                app.steps.name = app.name
                app.steps.say("open")
                if process.returncode is None:
                    launch.game_mode(process.pid, app.entry.stem, app.known.get("game"))
                process.wait()
                return 0
        finally:
            if door:   # it is sealed
                door.close()
                process.kill()
                process.wait()
                watch.close()
            elif progress.stopped():   # the user ended it
                end(process, not terminal)
    if caught.is_set():
        return 1
    time.sleep(.2)
    missing = re.search(rb"([\w.+-]+): cannot open shared object file", b"".join(said))
    missing = clean(missing[1].decode()) if missing else ""
    app.save(missing=missing)
    if not app.known.get("worked"):
        empty(app)
    title, text = f"{app.name} did not start", (f"It needs {missing}, which is not here. Open the file again to see what helps." if missing else
                                                "It stopped with an error. Open the file again to see what else can be done.")
    tell(title, text)
    write_down(app, title, text)
    return 1


def packages():
    """The .deb files that the user has installed from a file and that are still here: name, and its entry in the Start menu if it has one."""
    found = {}
    with contextlib.suppress(OSError, ValueError, TypeError):
        for name in json.loads(PACKAGES.read_text()):
            files = next((file for file in (DPKG / f"{name}.list", DPKG / f"{name}:amd64.list") if file.exists()), None)
            if files and re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", name):
                entries = [line for line in files.read_text().splitlines() if re.fullmatch(r"/usr/share/applications/[^/]+\.desktop", line)]
                found[name] = pathlib.Path(entries[0]) if entries else None
    return found


def remember(package):
    seal.folder(PLACE)
    new = PACKAGES.with_suffix(".new")
    new.write_text(json.dumps(sorted({package, *packages()})))
    new.replace(PACKAGES)
