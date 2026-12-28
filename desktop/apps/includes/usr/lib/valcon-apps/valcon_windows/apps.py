"""The user's programs for Windows: open one, remember how it runs, put it into the Start menu, and take it away again.

Each has a folder of its own in ~/.local/share/valcon-windows/apps: "home" belongs to the program and is hostile, so nothing here
opens a file in it. "app.json" beside it is what Valcon knows about the program.
"""
import atexit
import contextlib
import fcntl
import json
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

from valcon_apps import launch, progress
from valcon_apps.addon import Problem, plain, span, telling, waiting
from valcon_store import windows

from . import look, seal, support
from .guard import Guard
from .look import clean

APPS = support.PLACE / "apps"
HOME = pathlib.Path.home()
FILES = HOME / "Windows"
LEARNED = support.PLACE / "learned.json"
MENU = support.PLACE.parent / "applications"
MOST = 500
NO_SCREEN = 3   # how inside.py ends then
PREFIX_ERROR = 4   # the runtime could not prepare the Windows prefix
CANT = "This program can't run here"   # what is said above the reason
WAYS = ("Windows 10", "Windows 7", "Windows XP", "Windows 10 without 3D", "Proton")   # the last one is another Wine, so it needs a start of its own
CHOICES = {"wine": "Wine", "proton": "Proton", "best": ""}   # what the user can set for an app. With the last one Valcon chooses
BOTH = "It did not run in Wine, and not with Proton either. Not every program for Windows runs here."
# Folders where all kinds of files lie together, and those that hold a client's files or secrets.
MIXED = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Public", "Templates", "Videos", "Windows")
CLOSED = ("engagements", "Vaults")


def learned():
    """How programs ran, by their names. So the next version of a program starts right the first time."""
    try:
        return {str(name): way for name, way in json.loads(LEARNED.read_text()).items() if way in WAYS}
    except (OSError, ValueError, AttributeError):
        return {}


def learn(name, way):
    known = learned()
    if name and known.get(name, WAYS[0]) != way:
        new = LEARNED.with_suffix(f".{os.getpid()}")
        new.write_text(json.dumps(known | {name: way}, indent=1))
        new.replace(LEARNED)


class App:
    def __init__(self, key):
        if not re.fullmatch(r"[0-9a-f]{24}", key):
            raise Problem("There is no such app.")
        self.key, self.place = key, APPS / key
        self.home, self.note = self.place / "home", self.place / "app.json"
        self.known = {}
        self.proton, self.orders, self.trouble = False, 0, None   # about this run: if Proton runs it, how much was started, and what to say if that failed
        self.proton_unavailable = False   # a failed download is not repeated during the same launch
        self.vc_needed, self.vc_attempted = "", False   # one native prerequisite repair per launch
        self.runtime_trial = None   # a different runtime has not yet proved that it can start the installed program
        self.setup_way = None   # a setup window is not evidence that a program was installed
        self.both = False   # and if this is the second try of the run, after the one with the other of Wine and Proton
        self.others = set()   # the numbers of programs that run with the other one only because something of the app was open with that
        self.process = None   # and the process that ends with the last of its programs
        self.steps, self.stopped, self.opened = progress.SILENT, False, ()   # and for Matjon: where it says its steps, if the user ended it, and its file and folder
        with contextlib.suppress(OSError, ValueError):
            self.known = json.loads(self.note.read_text())

    @property
    def name(self):
        """What its Start menu entry says, or the name of its file."""
        programs = self.known.get("programs", [])
        return programs[self.first]["name"] if programs else self.known.get("name", "App")

    @property
    def first(self):
        """Which of its Start menu entries is the program itself, and not one of its helpers: the one named like the whole."""
        product, names = self.known.get("product") or "", [look.same_name(program["name"]) for program in self.known.get("programs", [])]
        return min(range(len(names)), key=lambda n: (names[n] != product, not product or product not in names[n], len(names[n]) if product in names[n] else n), default=0)

    def save(self, **changes):
        self.known.update(changes)
        new = self.note.with_suffix(".new")
        new.write_text(json.dumps(self.known, indent=1))
        new.replace(self.note)

    def way(self, name, of):
        """How to run a program with this name: what the user chose, or what Valcon does by itself. of: what is known about it, which for one that an
        installer added is its own."""
        if choice := self.known.get("choice"):
            return choice if choice == "Proton" else None if of.get("way") == "Proton" else of.get("way")
        return self.own_way(name, of)

    def own_way(self, name, of):
        """How it ran the last time, or how its other versions ran. A game that never ran begins with Proton, and so does what an installer added together
        with it: the small Windows that they share needs seconds to change between the two. Everything else begins with Wine."""
        if way := self.ran(name, of):
            return way
        added = self.known.get("programs", [])
        games = [p["game"] for p in added if p.get("game") and of in added and self.ran(look.same_name(p["name"]), p) in (None, "Proton")]
        return "Proton" if support.for_games(max([of.get("game", 0), *games])) else None

    def ran(self, name, of):
        return of.get("way") or learned().get(name) or ("Proton" if self.known.get("way") == "Proton" else None)

    def order(self, name, of):
        """What an order says about that. Proton has only one try with a game that never ran, because Wine is next, and is more help than Proton's other ways."""
        return {"way": (way := self.way(name, of)), "tries": 1 if way == "Proton" and not self.known.get("choice") and not self.ran(name, of) else None}

    def counts(self, name, of, number=None):
        """True if a run says something about what Valcon itself would choose. One that the user moved to the other Wine doesn't, so "best" can go back, and
        neither does one that went with the other Wine because that was open."""
        return number not in self.others and (not self.known.get("choice") or
                                              self.proton == (self.own_way(name, of) == "Proton" or bool(self.known.get("proton"))))

    def offers(self):
        """What the user can change about that: words of CHOICES, and how to say them."""
        other = "wine" if self.proton_next() else "proton"
        return {other: CHOICES[other]} | ({"best": "what Valcon chooses"} if self.known.get("choice") else {})

    def proton_next(self, product="", game=0):
        """True if its main program opens with Proton the next time. If it never ran: what its file calls itself, and how large the game is, if it is one."""
        if programs := self.known.get("programs"):
            return self.way(look.same_name(programs[self.first]["name"]), programs[self.first]) == "Proton"
        return self.way(self.known.get("product") or product, {"game": game} | self.known) == "Proton"

    def icon(self, number):
        return self.place / f"{number}.png"

    def entry(self, number):
        return MENU / f"valcon-windows-{self.key}-{number}.desktop"

    def as_game(self, number):
        """For launch.py: the name in the Start menu of the program with this number, or of the app itself, and how large a game it is, if it is one."""
        programs = self.known.get("programs", [])
        mine = isinstance(number, int) and 0 <= number < len(programs)
        return self.entry(number if mine else 0).stem, (programs[number] if mine else self.known).get("game")

    def make(self, base):
        """Its own small Windows. On Valcon's disk (Btrfs) a copy takes no room until something in it changes."""
        if self.home.exists():
            return
        self.steps.say("preparing")
        with tempfile.TemporaryDirectory(dir=self.place, prefix="new-") as new:
            if subprocess.run(["cp", "--archive", "--reflink=auto", "--", base / "home", f"{new}/home"]).returncode:
                raise Problem("There is not enough room on the disk for this app.")
            os.rename(f"{new}/home", self.home)
        self.save(runtime_base=base.name)

    def got_programs(self, programs):
        """An installer has added programs. Their names and pictures come from it, so they are cut down to what is harmless."""
        import base64   # here, as html and zlib below: a program that only starts needs none of them
        kept = []
        for program in programs[:40] if isinstance(programs, list) else []:
            name, path = clean(program["name"]), str(program["path"])
            if name and len(path) < 1000:
                game = program.get("game")
                kept.append({"name": name, "path": path, "way": next((p.get("way") for p in self.known.get("programs", []) if p["path"] == path), None),
                             "game": game if type(game) is int and 0 < game <= look.LARGE else 0})
                pixels = base64.b64decode(program.get("icon") or "")
                if len(pixels) == 128 * 128 * 4:
                    self.icon(len(kept) - 1).write_bytes(png(pixels, 128))
                else:
                    self.icon(len(kept) - 1).unlink(missing_ok=True)
        self.save(programs=kept)
        self.show()

    def show(self):
        MENU.mkdir(parents=True, exist_ok=True)
        wanted, programs, actions = {}, self.known.get("programs", []), self.offers()
        if not programs and self.known.get("worked") and self.known.get("alone"):   # it needs no installer
            programs = [{"name": self.name, "game": self.known.get("game")}]
        for number, program in enumerate(programs):
            icon = self.icon(number)
            # In these files a backslash starts a special sign. TryExec hides the entry on a Valcon that went back to before it had this.
            wanted[self.entry(number)] = ("[Desktop Entry]\nType=Application\nName={}\nComment=A program for Windows\n"
                                          "TryExec=/usr/bin/valcon-windows\nExec=/usr/bin/valcon-windows start {} {}\n"
                                          "Icon={}\nCategories={};\nKeywords=windows;\nStartupNotify=true\nActions={};\n").format(
                                              program["name"].replace("\\", "\\\\"), self.key, number, icon if icon.exists() else "application-x-executable",
                                              "Game" if program.get("game") else "Utility", ";".join(actions)) + "".join(
                                              f"\n[Desktop Action {word}]\nName=Open with {says} from now on\nExec=/usr/bin/valcon-windows start --with {word} {self.key} {number}\n"
                                              for word, says in actions.items())
        for old in MENU.glob(f"valcon-windows-{self.key}-*.desktop"):
            if old not in wanted:
                old.unlink()
        for entry, text in wanted.items():
            if not entry.exists() or entry.read_text() != text:   # the desktop reads all of them again after each change
                entry.write_text(text)

    def changes(self, file, folder):
        """Where all goes that a program writes into its own folder, which is never changed itself. "inside" in its notes says how deep it lay in the most that
        it saw of that. If it sees more now, what it wrote moves deeper by as much, so that it finds its settings where it left them."""
        place, now, before = self.place / "changes", file.relative_to(folder).parts[:-1], self.known.get("inside", [])
        if self.known.get("programs"):   # an installer, once more or of a newer version: it starts afresh, and the app itself lives in its own Windows
            shutil.rmtree(place / "new", ignore_errors=True)
        elif more := now[:max(0, len(now) - len(before))]:
            if (place / "new").is_dir():
                shutil.rmtree(place / "next", ignore_errors=True)   # of a start that was cut short here
                (place / "next").joinpath(*more[:-1]).mkdir(parents=True)
                (place / "new").rename((place / "next").joinpath(*more))
                (place / "next").rename(place / "new")
            self.save(inside=now)
        return place

    def remove(self):
        with held(self) as lock:
            if not lock:
                raise Problem(f"{self.name} is open. Close it first.")
            self.delete()

    def delete(self):
        for entry in MENU.glob(f"valcon-windows-{self.key}-*.desktop"):
            entry.unlink(missing_ok=True)
        for closed in self.place.glob("changes/work/*"):   # the kernel's own folder there has no rights at all
            closed.chmod(0o700)
        for _ in range(20):
            shutil.rmtree(self.place, ignore_errors=True)
            if not self.place.exists():
                return
            time.sleep(.25)   # its last program is still ending
        raise Problem("Some of its files could not be deleted.")


class RuntimeTrial:
    """A recovery copy of an installed app's private Windows, before using a
    different Wine/Proton build. On Btrfs the large files are reflinks; on a
    disk without reflinks cp makes a normal copy or fails before the switch.

    The running program sees only home, never the recovery copy. The caller
    holds the app lock. No shared user files or downloaded installers are
    copied, reverted, or deleted here.
    """

    def __init__(self, app, base):
        self.app, self.base, self.programs = app, base, None
        self.place = app.place / "runtime-recovery"
        app.steps.say("preparing")
        if app.home.is_symlink() or not app.home.is_dir() or self.place.exists():
            raise Problem("The Windows environment can not be checkpointed. Its previous files have been kept.")
        # Publish the recovery copy only once cp has finished. If the copy
        # fails, the original has not been opened for writing by another engine.
        with tempfile.TemporaryDirectory(dir=app.place, prefix="runtime-new-", ignore_cleanup_errors=True) as new:
            saved = pathlib.Path(new) / "saved"
            saved.mkdir(mode=0o700)
            if subprocess.run(["cp", "--archive", "--reflink=auto", "--", app.home, saved / "home"], stdin=subprocess.DEVNULL).returncode:
                raise Problem("There is not enough room, or the Windows environment could not be copied. The previous runtime has been kept.")
            saved.rename(self.place)

    @staticmethod
    def retire(place):
        """Mark the checkpoint as no longer needed before deleting its copy.
        An interrupted deletion must never later be mistaken for a rollback."""
        discard = place.with_name(f"runtime-discard-{time.time_ns()}")
        place.rename(discard)
        shutil.rmtree(discard, ignore_errors=True)

    @classmethod
    def recover(cls, app):
        """Finish a rollback, including one interrupted after either rename.
        The good copy is never deleted before it has been put back."""
        place = app.place / "runtime-recovery"
        if place.is_symlink() or place.exists() and not place.is_dir():
            raise Problem("The Windows recovery folder is not valid. Its files have been kept.")
        if place.is_dir():
            saved, failed = place / "home", place / "failed-home"
            if saved.is_symlink() or saved.exists() and not saved.is_dir():
                raise Problem("The previous Windows environment could not be restored. Its recovery folder has been kept.")
            if saved.is_dir():
                if app.home.exists() or app.home.is_symlink():
                    if failed.exists() or failed.is_symlink():
                        raise Problem("The previous Windows environment could not be restored. Both copies have been kept.")
                    app.home.rename(failed)
                saved.rename(app.home)
            elif not failed.is_dir() or not app.home.is_dir() or app.home.is_symlink():
                raise Problem("The previous Windows environment could not be restored. Its recovery folder has been kept.")
            cls.retire(place)
        # A process may have ended while copying, or after accepting a trial.
        # These are never the authoritative recovery copy.
        for pattern in ("runtime-new-*", "runtime-discard-*"):
            for left in app.place.glob(pattern):
                if left.is_dir() and not left.is_symlink():
                    shutil.rmtree(left, ignore_errors=True)

    def accept(self):
        # Retire before recording the new runtime. An interrupted note write
        # causes an extra checkpoint later, not a false claim that a reverted
        # prefix belongs to the new engine.
        self.retire(self.place)
        self.app.save(runtime_base=self.base.name)


def png(pixels, width):
    """Write plain RGBA pixels as a PNG picture."""
    import zlib

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + pixels[at:at + width * 4] for at in range(0, len(pixels), width * 4))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">2I5B", width, len(pixels) // width // 4, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


def apps(failed=False):
    """The apps that ran here. failed: and those whose last start came to nothing, which Matjon shows with what was said about it."""
    found = [App(place.name) for place in APPS.glob("*") if re.fullmatch(r"[0-9a-f]{24}", place.name)]
    return sorted((app for app in found if app.known.get("worked") or failed and progress.failure(app.known)), key=lambda app: app.name.lower())


def of_file(path, old=True):
    """The app that this file belongs to. A newer installer may have been used to update an app that was here before.
    old: also one that is still known in the way that did not look at the whole file."""
    key, here = look.key(path), apps()
    found = next((app for app in here if key in app.known.get("files", [])), None)
    if not found and old:
        before = look.old_key(path)
        found = next((app for app in here if before in app.known.get("files", [])), None)
    return found or App(key)


def older(path):
    """An installed app that this installer seems to be another version of, by the name that both give themselves."""
    if may_show_folder(path) and not look.installs(path):   # a program that lies ready in a folder of its own
        return None
    name, mine = look.product(path), of_file(path)
    return next((app for app in apps() if name and app.key != mine.key and app.known.get("programs") and app.known.get("product") == name), None)


def named_folders():
    """The user's folders for downloads and such, which have other names in other languages. Their list is a small file of xdg-user-dirs."""
    try:
        text = (HOME / ".config/user-dirs.dirs").read_text("utf-8", "replace")
    except OSError:
        return set()
    return {(HOME / name).resolve() for name in re.findall(r'^XDG_\w+_DIR="(?:\$HOME(?=/)/)?([^"\n]+)"', text, re.M)}   # one on another disk has its whole path


def may_show_folder(path):
    """True if a program may see the folder that it lies in, once the user says so."""
    return may_show(pathlib.Path(path).resolve().parent)


def picked_with(path, folder):
    """What a program sees that the user picked with this folder, which can be some levels above it: all of the folder. If other things lie there
    too, the part that is the program's. None if there is none."""
    above = [place for place in pathlib.Path(path).resolve().parents if place.is_relative_to(pathlib.Path(folder).resolve())]
    return next(filter(may_show, reversed(above)), None)


def may_show(folder):
    """True if programs may see this folder at all: never one with all kinds of files, or a client's."""
    if folder in named_folders():
        return False
    for base in (HOME.resolve(), pathlib.Path("/run/media") / HOME.name, pathlib.Path("/media") / HOME.name):
        if folder.is_relative_to(base):
            parts = folder.relative_to(base).parts
            return bool(parts) and not any(part.startswith(".") for part in parts) and (
                len(parts) > 1 if base != HOME.resolve() else parts[0] not in CLOSED and (len(parts) > 1 or parts[0] not in MIXED))
    return False


def opens_at_once(path):
    """True if this file ran before, so that a double click opens it. An installer that did its work is not run again unasked."""
    try:
        facts = look.look(path)
        if not facts or "stop" in facts or not support.ready():
            return False
        known = of_file(path, old=False).known
        if not known.get("worked") or known.get("programs"):
            return False
        if folder := known.get("folder"):
            return pathlib.Path(path).resolve().is_relative_to(folder)
        return not (look.beside(path) and may_show_folder(path))   # else that may be why it only showed an error: the store offers both ways then
    except (OSError, ValueError, Problem):
        return False


def door(app):
    return pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / f"valcon-windows-{app.key}"


def ask(app, order):
    """Hand an order to the one that runs this app now. True if it took it, None if nothing runs."""
    with socket.socket(socket.AF_UNIX) as line:
        line.settimeout(5)
        try:
            line.connect(str(door(app)))
            line.sendall(json.dumps(order).encode() + b"\n")
            answer = line.recv(2)
        except OSError:
            return None
    if answer == b"no":
        raise Problem(f"{app.name} is already open from another place. Close it first.")
    return True if answer else None


@contextlib.contextmanager
def held(app, order="here", tries=20):
    """Hold the lock of this app, so that nothing else runs or changes it. Gives None if one that runs it already took the order."""
    app.place.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (app.place / "lock").open("a+") as lock:
        for left in reversed(range(tries)):   # two clicks in a row: one of them runs it, and the other one asks that one
            if ask(app, order):
                yield None
                return
            with contextlib.suppress(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            lock.seek(0)
            if lock.read():   # see layer()
                raise Problem(f"Proton is still being downloaded for {app.name}, which opens when it is here.")
            if left:
                time.sleep(.25)
        else:
            raise Problem(f"{app.name} is still busy. Try again in a moment.")
        lock.truncate(0)
        yield lock


def busy(app):
    try:
        with held(app, tries=1) as lock:
            return not lock
    except Problem:
        return True


told = []


def tell(title, text="", icon="valcon-store"):
    """Say something on the desktop. Its text is HTML, so names in it are made harmless."""
    import html
    print(title, text, sep="\n", file=sys.stderr)
    told.append(subprocess.Popen(["notify-send", "--app-name=Windows apps", f"--icon={icon}", "--", title, html.escape(text)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))


@atexit.register
def finish_telling():
    """Whatever started this process may end its children with it, so the last message gets a moment to arrive. Without a desktop it never would."""
    end = time.monotonic() + 10
    for message in told:
        with contextlib.suppress(subprocess.TimeoutExpired):
            message.wait(max(0, end - time.monotonic()))


def open_file(path, folder=None, into=None, key="", choice=None, quiet_msi=False):
    """Run the program in this file. It sees all that lies in folder, which is its own one or one above that. into is the key of an app that it updates.
    choice is one of CHOICES, if the user said what runs it.
    key: only if it is still the file that the user was shown."""
    shown = key
    from valcon_apps import way   # here, because it needs this file
    if of := way.client(path):
        raise Problem(f"It belongs to the client {clean(of.name)}. Open it in the client's workspace.")
    path = pathlib.Path(path).resolve()
    facts, base = look.look(path), support.ready()
    if not facts or "stop" in facts:
        raise Problem(facts.get("stop") or "This is not a program for Windows.")
    if not base:
        raise Problem("Get Windows support in Matjon, the store, first.")
    app, key, product = App(into) if into else of_file(path), look.key(path), look.product(path)
    if shown and shown != key:
        raise Problem("The file has changed. Open it again.")
    if quiet_msi and (not shown or facts.get("run") != "msi" or into or folder or app.known.get("worked")):
        raise Problem("Quiet setup is only available for a new MSI. Open the file again.")
    if into and not app.known.get("programs"):
        raise Problem("The app to update is not here any more.")
    folder, before = folder and pathlib.Path(folder).resolve(), pathlib.Path(app.known.get("folder") or "/nowhere")
    if path.is_relative_to(before) and not (folder and before.is_relative_to(folder)):   # as the last time, or more, but never less
        folder = before
    if folder and not (path.is_relative_to(folder) and may_show(folder)):
        raise Problem("Programs for Windows can't see this folder, because other files lie there too. Move the program into a folder of its own.")
    files = [*(k for k in app.known.get("files", []) if k not in (key, look.old_key(path))), key][-20:]
    alone = not (into or look.installs(path))
    if choice and CHOICES[choice] != app.known.get("choice", ""):
        if ask(app, "here"):
            raise Problem(f"{app.name} is open. Close it first.")
        app.known["choice"] = CHOICES[choice]
    if not app.known.get("way"):   # an installer is a program like others, also that of a game
        app.known["game"] = look.game(path, [folder] if folder else ()) if alone else 0
    return run(app, {"path": f"{seal.FOLDER}/{path.relative_to(folder)}" if folder else f"{seal.FILE}/{path.name}", **app.order(product, app.known),
                     "quiet_msi": quiet_msi, "installer": not alone, "source": key, "console": facts.get("console"), "icon": alone and not app.icon(0).exists()},
               {"name": app.known.get("name") or name_for(app, path), "product": product, "files": files, "alone": alone, "choice": app.known.get("choice", "")},
               path, folder or None)


def name_for(app, path):
    """The name that a program gives itself, unless another one has it already. Two in the same folder often share it."""
    name = clean(windows.product(path))
    return name if name and all(name != other.name for other in apps() if other.key != app.key) else clean(path.stem)


def start(key, number):
    """Run a program that an installer has put here. If there is none, the file runs again that was opened: a program that needs no installer, or an installer that added nothing."""
    app = App(key)
    programs = app.known.get("programs", [])
    if number == 0 and not programs and (file := app.known.get("file")):
        if not os.path.exists(file):
            raise Problem(f"{app.name} is not here any more: {file}. Open the file from where it is now.")
        if of_file(file).key != app.key:
            raise Problem(f"{app.name} was replaced by another file. Open it in Matjon, the store, once.")
        return open_file(file, key=look.key(file))
    if not support.ready() or not 0 <= number < len(programs):
        raise Problem("This app is not here any more. Open its installer again.")
    return run(app, {"path": programs[number]["path"], **app.order(look.same_name(programs[number]["name"]), programs[number]), "program": number})


def choose(key, choice):
    """The user says what runs this app from now on."""
    app = App(key)
    if not app.known.get("worked"):
        raise Problem("There is no such app.")
    with held(app, tries=4) as lock:   # not for long, because the store's window waits
        if not lock:
            raise Problem(f"{app.name} is open. Close it first.")
        app = App(key)   # as the last run left it
        app.save(choice=CHOICES[choice])
        app.show()


def layer(app, order, lock):
    """The Wine for this order, and the order. Proton is large, so it is only fetched once the first program needs it. If that fails, Wine has its try,
    unless the user has said that it is to be Proton."""
    if order["way"] == "Proton" and not support.ready(proton=True):
        why = "Most games run better with it. " if order.get("tries") else ""
        try:
            get_proton(app, lock, f"{why}{support.PROTON_MB} MB. This is needed only once, and {app.name} opens when it is here.")
        except (Problem, OSError) as error:
            if app.known.get("choice") or stopped(app):
                raise
            tell("Proton could not be fetched", f"{plain(error)} {app.name} opens with Wine now.")
            app.proton_unavailable = True
            order = order | {"way": None, "tries": None}
    return support.ready(proton=order["way"] == "Proton"), order


def get_proton(app, lock, text):
    tell(f"Getting Proton for {app.name}", text)
    app.steps.say("proton")
    lock.write("proton")   # for held()
    lock.flush()
    try:
        with telling(lambda share: app.steps.say("waiting" if waiting() else "proton", share)):
            support.add_proton()
    finally:
        lock.truncate(0)


def with_proton(app, lock, title, text):
    """It did not run in Wine. True if it is to be tried with Proton, which is fetched if it is not here. Where data is limited, or may be, the user is asked first."""
    if support.ready(proton=True):
        tell(f"Trying {app.name} with Proton", "It did not run in Wine.")
        return True
    words, asked = f"{text} Proton is another way to run it, and may help.", support.metered()
    if asked:
        app.steps.say("asking")
        if not wanted(title, words):
            write_down(app, title, words)
            return False
    try:
        get_proton(app, lock, f"{support.PROTON_MB} MB. This is needed only once, and {app.name} opens when it is here." if asked else
                   f"It did not run in Wine. Proton is another way to run it: {support.PROTON_MB} MB, needed only once. {app.name} opens when it is here.")
    except (Problem, OSError) as error:
        gave_up(app, "Proton could not be fetched", f"{app.name} did not run in Wine, and Proton is another way to run it. {plain(error)}")
        return False
    return True


def wanted(title, words, action=None):
    """Ask before a download on a possibly limited network. True if the user pressed the action."""
    import html
    print(title, words, sep="\n", file=sys.stderr)
    try:
        return subprocess.run(["notify-send", "--app-name=Windows apps", "--icon=valcon-store", "--expire-time=60000",
                               f"--action=get={action or f'Get Proton, {support.PROTON_MB} MB'}", "--", title, html.escape(words)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90, text=True).stdout.strip() == "get"
    except (OSError, subprocess.TimeoutExpired):
        return False


def run(app, order, facts=None, file=None, folder=None):
    with held(app, order) as lock, contextlib.ExitStack() as stack:
        if not lock:
            return 0
        RuntimeTrial.recover(app)
        if order.get("installer"):
            # The other caller may have finished between our first read and the
            # acquisition of the lock. Even a failed setup must not be started
            # again by a click that was made while it was already in progress.
            current = App(app.key).known
            if order.get("source") in current.get("files", []) and (
                    current.get("setup_run") != app.known.get("setup_run") or
                    current.get("programs") and not app.known.get("programs")):
                return 0
            facts = (facts or {}) | {"setup_run": time.time_ns()}
        if facts:
            app.save(**facts)
        first_install = order.get("installer") and not app.known.get("programs")
        stack.enter_context(followed(app, file, folder))
        FILES.mkdir(exist_ok=True)
        while order:
            base, this = layer(app, order, lock)
            if base is None:
                raise Problem("The Windows runtime is no longer here. Get Windows support in Matjon again.")
            with support.use(base, proton=this.get("way") == "Proton") as base:
                app.make(base)
                # Installed applications share a private prefix. Try an engine
                # change against a recovery copy, including a new version of the
                # same engine. Ordinary starts on the same build incur no copy.
                if app.known.get("runtime_base") != base.name:
                    if this.get("program") is not None and app.known.get("programs"):
                        app.runtime_trial = RuntimeTrial(app, base)
                    elif app.known.get("runtime_base"):
                        # An installer or standalone file does not use this
                        # installed-program transaction. Do not leave a trusted
                        # engine record for a prefix it may now change.
                        app.save(runtime_base="")
                unconfirmed, before = False, app.known.get("failed")
                try:
                    order = look_after(app, this, base, file, folder)
                    if (not order and app.trouble and app.vc_needed and not app.vc_attempted and not stopped(app)
                            and not this.get("quiet_msi") and not app.both and app.orders == 1
                            and (this.get("program") is not None and app.known.get("programs") or
                                 not app.known.get("worked") and not app.known.get("programs"))
                            and app.known.get("vc14") != [support.VC_VERSION, base.name]):
                        app.vc_attempted = True
                        if repair_vc(app, base, this):
                            order = look_after(app, this, base, file, folder, prepared=True)
                            if not order and not app.trouble and app.runtime_trial is None and app.known.get("worked") and not app.known.get("failed") and not stopped(app):
                                app.save(vc14=[support.VC_VERSION, base.name])
                finally:
                    if app.runtime_trial is not None:
                        unconfirmed = True
                        RuntimeTrial.recover(app)
                        app.runtime_trial = None
            if unconfirmed and not order and not stopped(app):
                if not app.trouble and app.known.get("failed") == before:
                    failed(app, f"{app.name} could not start", "The runtime change did not confirm a start. Its previous Windows environment was restored.")
            if app.trouble and this.get("quiet_msi") and not order and not stopped(app):
                gave_up(app, "Quiet setup did not finish", "Open the MSI again and choose Run it to see the setup questions.")
            elif app.trouble and not order and not stopped(app):
                if app.proton:
                    tell(f"Trying {app.name} with Wine", "It did not run with Proton.")
                    order, app.both = this | {"way": None, "tries": None}, True
                elif app.proton_unavailable:
                    gave_up(app, app.trouble[0], "Wine did not start it, and Proton could not be fetched. Try again when the download is available.")
                    if file:
                        app.save(proton=True)
                elif with_proton(app, lock, *app.trouble):
                    order, app.both = this | {"way": "Proton"}, True
                elif file:   # the store offers it when the file is opened again
                    app.save(proton=True)
                if not app.known.get("worked"):   # what is left of an installer that failed
                    shutil.rmtree(app.home, ignore_errors=True)
        # Only a completed discovery can teach the global engine preference
        # for a new installer. Updating or cancelling a setup is not evidence.
        if first_install and app.setup_way and app.known.get("programs") and not stopped(app) and not app.known.get("failed"):
            learn(app.known.get("product"), app.setup_way)
        app.show()
        if not app.known.get("worked"):   # only what was learned about it stays
            shutil.rmtree(app.home, ignore_errors=True)
            app.save(choice="")
        elif file and not app.known.get("programs"):
            if not app.known.get("alone") and not stopped(app) and not app.known.get("failed"):
                gave_up(app, f"{app.name} has added no program", "Its installer ended before that. Open the file again to repeat it.")
        return 0
    return 0   # the user ended it, and followed() kept back what went wrong after that


@contextlib.contextmanager
def followed(app, file, folder):
    """While a start of this app goes on, it says its steps for Matjon, and what stops it is kept for the store too.
    A start that the user ended is no failure: nothing is said or kept, and nothing of a program stays that never ran."""
    app.opened, over = (file, folder), False
    with progress.Progress("windows", app.key, app.name) as app.steps:
        try:
            yield
            over = True
        except (Problem, OSError) as error:
            if not stopped(app):
                write_down(app, CANT, plain(error))
                raise
        finally:
            if stopped(app) and not over:   # what run() does at its end
                with contextlib.suppress(Exception):
                    app.show()
                    if not app.known.get("worked"):
                        shutil.rmtree(app.home, ignore_errors=True)
                        app.save(choice="")


def stopped(app):
    """True if the user ended this start: by the order at its door, or by the one to end that this whole process got."""
    return app.stopped or progress.stopped()


def stop(key):
    """End this app, whatever its start is doing at the moment: its programs run, or something is fetched or prepared for them. Returns its name."""
    app = App(key)
    heard = ask(app, "stop")   # the one that looks after its programs closes them
    if not (heard and progress.ended("windows", key, 3)):   # or it is not that far yet, or busy with more: then the start itself is told to end
        gone = progress.stop("windows", key)
        if gone is None and not heard:
            raise Problem(f"{app.name} is not running.")
        if gone is False:
            raise Problem(f"{app.name} does not end. Try again in a moment.")
    return app.name


def other_engine(order, proton):
    """None is the default Wine profile, not an unspecified engine."""
    return "way" in order and (order["way"] == "Proton") != proton


def setup_request(active, incoming):
    """Keep one installer in a prefix at a time. A repeated click is an
    acknowledgement, never a second installation. Other starts must wait
    until setup finishes, including an update to an already open program."""
    if not (active.get("installer") or incoming.get("installer")):
        return "pass"
    if active.get("installer") and incoming.get("installer") and active.get("source") and all(
            active.get(name) == incoming.get(name) for name in ("source", "path", "quiet_msi", "way")):
        return "ok"
    return "no"


def look_after(app, order, base, file, folder, fixed=False, prepared=False):
    """Keep the seal open while the app runs, and write down what comes out of it. Returns an order that came when it was closing. fixed: see seal.command()."""
    waiting = []
    step = "again" if app.trouble else "starting"
    if order.get("installer") and not order.get("console") and not app.both and not app.known.get("choice"):
        step = "installer"
    app.steps.say(step, way="Proton" if order["way"] == "Proton" else "Wine")
    app.proton, app.orders, app.trouble, app.vc_needed = order["way"] == "Proton", 0, None, ""
    changes = app.changes(file, folder) if folder and not on_overlay(app.place) else None
    from valcon_linux.apps import Door   # it needs this module itself
    links = Door(door(app).parent)
    files = [file, *look.parts(file)] if file and not folder else []
    card = launch.faster_card() if launch.is_game(*app.as_game(order.get("program"))) else {}
    # Wine's timestamp alone cannot distinguish builds with identical
    # wine.inf mtimes. A known engine change always prepares the prefix.
    words = [*seal.INSIDE, "switch"] if app.runtime_trial is not None and app.known.get("runtime_base") and not prepared else seal.INSIDE
    command = seal.command(base, app.home, words, FILES, files, folder, changes, fixed, screen=True, net=support.net(), door=links.path, card=card)
    place, opened = door(app), order["path"]
    place.unlink(missing_ok=True)
    try:
        sealed = seal.start(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    except subprocess.SubprocessError:
        links.close()
        raise Problem("This Linux can't keep programs for Windows apart from the rest. It takes version 6.12 or newer, with Landlock.") from None
    app.process = sealed.pid

    active_order = order

    def trapped():
        sealed.kill()
        tell(f"{app.name} was closed", "A program left something in your folder Windows that would have run without protection. "
             "It can't run any more. To be safe, all programs for Windows that use this folder were closed.")
    watch = Guard(FILES, support.PLACE, trapped)
    with socket.socket(socket.AF_UNIX) as knocks, sealed:
        knocks.bind(str(place))
        knocks.listen()

        def pass_on(order):
            other = other_engine(order, app.proton)   # if nothing is open any more, it comes back, for a new seal
            (app.others.add if other else app.others.discard)(order.get("program"))
            waiting.append(order)
            app.orders += 1
            sealed.stdin.write(json.dumps(order | ({"way": None} if app.proton else {"tries": None}) | {"other": other}).encode() + b"\n")
            sealed.stdin.flush()

        def answer():
            while True:
                try:
                    line, _ = knocks.accept()
                    with line:
                        line.settimeout(5)
                        order = json.loads(line.makefile().readline(1 << 16))
                        if order == "stop":
                            app.stopped = True
                            sealed.kill()
                        elif order == "here":   # only asks if it runs
                            pass
                        elif str(order["path"]).startswith("/") and order["path"] != opened:
                            line.sendall(b"no")
                            continue
                        elif app.runtime_trial is not None:
                            # A second installed program must not mutate the
                            # unconfirmed prefix or prove success for the first one.
                            same = all(order.get(name) == active_order.get(name) for name in ("path", "program", "way"))
                            line.sendall(b"ok" if same else b"no")
                            continue
                        else:
                            decision = setup_request(active_order, order)
                            if decision != "pass":
                                line.sendall(decision.encode())
                                continue
                            pass_on(order)
                        line.sendall(b"ok")
                except (ValueError, KeyError, TypeError):   # an order that makes no sense
                    continue
                except OSError:
                    if knocks.fileno() < 0 or sealed.poll() is not None:
                        return
        with contextlib.suppress(BrokenPipeError):
            pass_on(order)
        threading.Thread(target=answer, daemon=True).start()
        try:
            for n, line in enumerate(iter(lambda: sealed.stdout.readline(8 << 20), b"")):
                if n > MOST:   # nothing honest says so much
                    continue
                with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):   # whatever a program may have sent instead
                    word = json.loads(line)
                    if word["event"] == "took" and waiting:
                        waiting.pop(0)
                        if fixed and app.known.get("alone") and not app.known.get("fixed"):   # said once, and not of an installer, which puts its program elsewhere
                            app.save(fixed=True)
                            tell(f"{app.name} can't save in its own folder", "That is so on some disks, such as many USB sticks. It opens all the same. "
                                 "If it has to save something there, copy the folder to this computer and open it from there.")
                    elif word["event"] == "needs":
                        got = get_net(app, str(word["kind"]), int(word["version"]), word["late"])
                        sealed.stdin.write(json.dumps({"got": got}).encode() + b"\n")
                        sealed.stdin.flush()
                    else:
                        heard(app, word, file, folder)
            with contextlib.suppress(subprocess.TimeoutExpired):
                sealed.wait(5)
        finally:
            place.unlink(missing_ok=True)
            links.close()
            sealed.kill()
            sealed.wait()
            watch.close()
            with contextlib.suppress(BrokenPipeError):   # an order that came too late for it
                sealed.stdin.close()
    if sealed.returncode == NO_SCREEN:
        raise Problem("The screen could not be reached. Try again in a moment.")
    if sealed.returncode == PREFIX_ERROR:
        failed(app, f"{app.name} could not start", "Its Windows environment could not be prepared for this runtime.")
        return None
    if waiting and sealed.returncode > 0:   # the seal itself could not be made
        if folder and not fixed:   # Linux lays nothing over a folder on some disks, such as sticks with FAT or exFAT
            return look_after(app, order, base, file, folder, fixed=True, prepared=prepared)
        raise Problem("Something in Windows support is broken. Remove it in Matjon, the store, under My apps, and open the file again.")
    return waiting[0] if waiting and sealed.returncode == 0 else None


def repair_vc(app, base, order):
    """After the failed seal has closed, repair only this prefix, then retry once.
    A working installed program's prefix remains recoverable until it proves a start.
    """
    try:
        if not support.vc_ready() and support.metered():
            app.steps.say("vc-asking")
            if not wanted(f"Get Visual C++ for {app.name}?", "Microsoft's redistributables are needed once, on a network that may have a limited data plan.", "Get Visual C++"):
                return False
        app.steps.say("vc")
        tell(f"Getting Visual C++ for {app.name}", "Microsoft's verified redistributables are used only in this app's Windows environment.")
        with telling(lambda share: app.steps.say("waiting" if waiting() else "vc", share)):
            support.add_vc()
        if stopped(app):
            return False
        if order.get("program") is not None and app.runtime_trial is None:
            app.runtime_trial = RuntimeTrial(app, base)
        app.steps.say("vc-install")
        if support.install_vc(base, app.home):
            return not stopped(app)
        if not stopped(app):
            tell("Visual C++ setup did not finish", "The app will try another supported way if available.")
    except (Problem, OSError, subprocess.SubprocessError) as error:
        if not stopped(app):
            tell("Visual C++ could not be prepared", plain(error))
    return False


def get_net(app, kind, wanted, late):
    """A program needs .NET. True if that is here now. It is only ever the one that support.py names, whatever the program says."""
    if not (versions := support.net_missing(kind, wanted)):
        return False
    tell(f"Getting .NET for {app.name}", f"Microsoft's own, {support.NET_MB * len(versions)} MB. This is needed only once.")
    step, way = app.steps.step, app.steps.way
    app.steps.say("net")
    try:
        with telling(lambda share: app.steps.say("waiting" if waiting() else "net", share)):
            for number, version in enumerate(versions):
                with span(number / len(versions), (number + 1) / len(versions)):
                    support.add_net(kind, version)
    except (Problem, OSError) as error:
        tell(".NET could not be fetched", f"{app.name} needs it. {plain(error)}")
        return False
    finally:
        app.steps.say(step, way=way)   # the program goes on from where it was
    if late:
        tell(".NET is here", "Open the program again.")
    return True


def heard(app, word, file, folder):
    number, programs = word.get("program"), app.known.get("programs", [])
    mine = isinstance(number, int) and 0 <= number < len(programs)
    if "way" in word:
        word["way"] = "Proton" if app.proton else word["way"] if word["way"] != "Proton" else ""   # which of the two it is, is not for the program to say
    if word["event"] == "programs" and app.runtime_trial is not None:
        # Until the new engine starts the installed program, keep its current
        # shortcuts, icons and indices. They belong to the recoverable prefix.
        app.runtime_trial.programs = word["programs"]
        return
    if word["event"] == "worked" and word["way"] in WAYS:
        pending = None
        if app.runtime_trial is not None:
            if not mine:
                return
            pending = app.runtime_trial.programs
            app.runtime_trial.accept()
            app.runtime_trial = None
        app.steps.say("open", way="Proton" if app.proton else "Wine")
        if app.known.pop("failed", None):   # what went wrong the last time is over
            app.save()
        if mine:
            name = look.same_name(programs[number]["name"])
            if app.counts(name, programs[number], number):
                programs[number]["way"] = word["way"]
                app.save(programs=programs)
                learn(name, word["way"])
        else:
            if app.counts(app.known.get("product"), app.known):
                if file is not None and app.known.get("alone") is False:
                    app.setup_way = word["way"]
                else:
                    learn(app.known.get("product"), word["way"])
            keep(app, word, file, folder)
            import base64
            pixels = base64.b64decode(word.get("icon") or "")
            if app.known.get("alone") and len(pixels) == 128 * 128 * 4:
                app.icon(0).write_bytes(png(pixels, 128))
            app.show()
        if app.process:
            launch.game_mode(app.process, *app.as_game(number))
        if pending is not None:
            heard(app, {"event": "programs", "programs": pending}, file, folder)
    elif word["event"] == "quiet" and word["way"] in WAYS:   # it ended at once, without an error or a window. Some installers do.
        if not mine and (programs or app.known.get("worked")):
            if file is not None and app.known.get("alone") is False and app.counts(app.known.get("product"), app.known):
                app.setup_way = word["way"]
            keep(app, word, file, folder)
        else:
            failed(app, f"{programs[number]['name'] if mine else app.name} closed again", "It showed no window and did not say why. Not every program for Windows runs here.")
    elif word["event"] == "programs":
        before = {program["path"] for program in programs}
        app.got_programs(word["programs"])
        if new := [program["name"] for program in app.known["programs"] if program["path"] not in before]:
            icon = app.icon(app.first)
            tell(f"{app.name if app.name in new else new[0]} is ready", "You find it in the Start menu.", str(icon) if icon.exists() else "valcon-store")
    elif word["event"] == "failed":
        name = programs[number]["name"] if mine else app.name
        reported = word.get("missing")
        raw = reported[0] if isinstance(reported, list) and reported and isinstance(reported[0], str) else ""
        missing = clean(raw)
        if not mine:
            app.save(missing=missing)
        if family := look.runtime_dependency(raw):
            if look.vc14_dependency(raw):
                app.vc_needed = raw
            text = f"It needs {missing} ({family}), which this runtime did not supply."
            # There is a bounded second engine try for recognized shared
            # libraries; no arbitrary DLL requests and no change to a user's choice.
            failed(app, f"{name} did not start", text, both_text=f"{BOTH} {text}")
        elif missing:
            gave_up(app, f"{name} did not start", f"It needs {missing}, which is not here.{'' if mine else ' Open the file again to see what helps.'}")
        else:
            failed(app, f"{name} did not start", "It also did not run the way older versions of Windows do it. Not every program for Windows runs here.")


def failed(app, title, text, both_text=BOTH):
    """Say it now, or let run() try the other one of Wine and Proton first. That takes a new seal, so not while something else of this app is open."""
    if app.both or app.known.get("choice") or app.orders > 1:
        # After both had their try, the words are about both: what was true of one alone would leave the user wondering about the other.
        gave_up(app, title, both_text if app.both else text)
    else:
        app.trouble = title, text


def gave_up(app, title, text):
    """Say that a start came to nothing, and keep the words for Matjon. Not if the user ended it."""
    if not stopped(app):
        tell(title, text)
        write_down(app, title, text)


def write_down(app, title, text):
    with contextlib.suppress(OSError):   # a full disk is no reason to stop here
        app.save(failed=progress.failed(title, text, *app.opened))


def keep(app, word, file, folder):
    app.known.pop("failed", None)
    way = word["way"] if app.counts(app.known.get("product"), app.known) else app.known.get("way") or ""
    app.save(worked=True, missing="", way=way, proton=app.proton and app.known.get("proton", False), file=str(file), folder=str(folder) if folder else None)


def forget(key):
    """Take an app off the list of those whose last start came to nothing, which Matjon shows. One that never ran goes with all that it
    left here. One that ran before stays, and only the words about its last start go. Returns its name."""
    app = App(key)
    name = app.name
    with held(app) as lock:
        if not lock:
            raise Problem(f"{name} is open. Close it first.")
        app = App(key)   # as it is now that nothing else has it
        if app.known.get("worked") or app.known.get("programs"):
            if app.known.pop("failed", None):
                app.save()
        else:
            app.delete()
    return name


def on_overlay(place):
    """True in a live session, whose disk can't hold a second layer."""
    return subprocess.run(["stat", "--file-system", "--format=%T", "--", place], capture_output=True, text=True).stdout.strip() == "overlayfs"


def remove_all():
    """Windows support and every program in it. The folder "Windows" with the user's own files stays."""
    if is_open := [app.name for app in (App(place.name) for place in APPS.glob("*")) if busy(app)]:
        raise Problem(f"{', '.join(is_open[:3])} is open. Close it first." if len(is_open) == 1 else f"{', '.join(is_open[:3])} are open. Close them first.")
    for place in list(APPS.glob("*")):
        App(place.name).remove()
    shutil.rmtree(support.PLACE, ignore_errors=True)
    if support.PLACE.exists():
        raise Problem("Some files could not be deleted.")
