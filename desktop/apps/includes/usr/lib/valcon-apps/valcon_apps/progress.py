"""What a start of a program says about itself while it runs, so that Matjon can show it and end it. Programs for Windows and programs
from a file for Linux both use it.

A start writes a small note into the folder "valcon-run" of the user's runtime folder at each of its steps, and takes the note away when it
ends. Nothing runs in the background for this: whoever wants to know reads the folder. A sealed program can't see the folder, but every other
program of the user can write there, so nothing in a note is believed: see read(). And a note counts only if the process that it names is one
of Valcon's own commands that start programs, see launcher(): so "Stop" can never be made to end anything else.
"""
import errno
import json
import os
import stat
import time

SIDES = ("windows", "linux")
LAUNCHERS = ("valcon-windows", "valcon-linux-app", "valcon-open")   # the commands that start a program. Only they write notes
WAYS = ("", "Wine", "Proton")   # what runs a program for Windows, where a step says it
# The steps of a start, and the sentence for each. {support} and {proton} are megabytes, {way} is what runs it, and {before} what did not.
STEPS = {
    "support": "Getting Windows support, {support} MB. This is needed only once.",   # no start does it: the store gets it before one
    "proton": "Getting Proton, {proton} MB. This is needed only once.",
    "net": "Getting Microsoft's .NET. This is needed only once.",
    "vc": "Getting Microsoft's Visual C++ runtime. This is needed only once.",
    "vc-asking": "A message asks whether to get Visual C++ on this possibly limited network.",
    "vc-install": "Installing Visual C++ in this app's Windows environment.",
    "waiting": "Waiting for the connection to the internet. The download goes on by itself.",
    "unpacking": "Unpacking it. This is needed only once.",
    "preparing": "Preparing Windows for it.",
    "starting": "Starting it{way}.",
    "installer": "Starting the installer{way}.",
    "asking": "It did not run in Wine. A message asks whether to get Proton, {proton} MB, because this network may have a limited data plan.",
    "again": "It did not run{before}. Trying it{way}.",
    "open": "Open.",
}
LARGEST = 4096   # bytes of a note
MOST = 200       # notes that are looked at
PAUSE = .25      # seconds between two notes that only say how far a download is
LEFT = 60        # seconds after which half a note is nobody's any more
_stopped = False


def place():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "valcon-run")


def notes(make=False):
    """Open the folder with the notes: the user's own, and never a link to another one. make: if it is not there yet."""
    how = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        at = os.open(place(), how)
    except FileNotFoundError:
        if not make:
            raise
        try:
            os.mkdir(place(), 0o700)
        except FileExistsError:   # another start made it at the same moment
            pass
        at = os.open(place(), how)
    if os.fstat(at).st_uid != os.getuid():
        os.close(at)
        raise PermissionError(errno.EPERM, "The folder belongs to somebody else", place())
    return at


def born(pid):
    """When this process began, as Linux counts it. A later process with the same number has another time. None if it is gone."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as file:
            state, *rest = file.read(4096).rpartition(b")")[2].split()   # its name stands in brackets, and may have blanks and brackets in it
        return None if state in (b"Z", b"X") else int(rest[18])
    except (OSError, ValueError, IndexError):
        return None


def launcher(pid):
    """True if this process is one of the commands that start a program: Python that runs a file with one of their names. Any other process
    can't have written a note, whatever a note says, and is none of this module's business."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as file:
            python, *words = file.read(4096).split(b"\0")
    except OSError:
        return False
    script = next((word for word in words if not word.startswith(b"-")), b"")   # after options such as -I
    return os.path.basename(python).startswith(b"python") and os.path.basename(script).decode(errors="replace") in LAUNCHERS


def clean(text, limit=60):
    """A name from outside for people to read, as clean() of valcon_windows makes it: one line, without signs that steer a terminal or turn the text round."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())[:limit].strip()


def is_key(key):
    """True for the name of an app's folder on both sides: 24 digits out of the checksum of its file."""
    return isinstance(key, str) and len(key) == 24 and not key.strip("0123456789abcdef")


def share(part):
    """A part from 0 to 1, or None for what is no number."""
    try:
        part = float(part)
    except (TypeError, ValueError, OverflowError):
        return None
    return None if part != part else round(min(1.0, max(0.0, part)), 3)


class Progress:
    """The steps of one start. The start makes one, says each step and ends it, which "with" does by itself however the start ends.
    Nothing here raises an error: a note that can't be written is left out, and the start goes on."""

    def __init__(self, side, key, name):
        self.name, self.step, self.way, self.part = name, "", "", None   # the name can still be changed: the next note has it
        self.about = {"side": side, "key": key, "pid": os.getpid()}
        self.note = f"{side}-{key}-{os.getpid()}.json" if side in SIDES and is_key(key) else None   # without one it says nothing
        self.began, self.wrote = 0, None   # when this step began by the clock on the wall, and when the last note was written by the one that only goes on

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        self.end()

    def say(self, step, part=None, way=""):
        """The start is at this step now, one of STEPS. part: how much of a download is here, from 0 to 1. way: "Wine" or "Proton", where one of them runs it."""
        if not self.note or not isinstance(step, str) or step not in STEPS:
            return
        part, way, now = share(part), way if isinstance(way, str) and way in WAYS else "", time.monotonic()
        if (step, way) != (self.step, self.way):
            self.began = round(time.time(), 3)
        elif part == self.part or now - self.wrote < PAUSE:   # a download says how far it is many times a second
            return
        self.step, self.way, self.part, self.wrote = step, way, part, now
        self.write()

    def write(self):
        if "born" not in self.about:
            self.about["born"] = born(self.about["pid"])
        if self.about["born"] is None:   # nobody could tell this note from one that a start left behind
            return
        data = json.dumps({**self.about, "name": clean(self.name) or "App", "step": self.step, "part": self.part, "way": self.way, "time": self.began}).encode()
        try:
            at = notes(make=True)
            try:
                put(at, self.note, data)
            finally:
                os.close(at)
        except OSError:
            pass

    def end(self):
        """The start is over, however it ended: its note goes, and nothing is said after that."""
        note, self.note = self.note, None
        if not note or self.wrote is None:   # nothing was said, so there is nothing to take away
            return
        try:
            at = notes()
        except OSError:
            return
        for name in (note, f"{note}.new"):
            try:
                os.unlink(name, dir_fd=at)
            except OSError:
                pass
        os.close(at)


SILENT = Progress("", "", "")   # for an app that nobody runs at the moment


def put(at, name, data):
    """Write a file in this folder so that whoever reads it finds all of the old one or all of the new one."""
    new = f"{name}.new"
    file = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=at)
    try:
        whole = os.write(file, data) == len(data)
    finally:
        os.close(file)
    if not whole:
        raise OSError(errno.ENOSPC, "There is no room for the note")
    os.replace(new, name, src_dir_fd=at, dst_dir_fd=at)


def running():
    """The starts that run now, the oldest first. Each is a dictionary with side, key, name, step, part, way, pid, born and time.
    Notes that no running start can have written are deleted on the way."""
    try:
        at = notes()
    except OSError:
        return []
    try:
        found = [note for note in (read(at, name) for name in sorted(os.listdir(at))[:MOST]) if note]
    except OSError:
        found = []
    finally:
        os.close(at)
    return sorted(found, key=lambda note: (note["born"], note["pid"]))


def read(at, name):
    """One note of the folder, or None. It counts only if it is a usual file of this user, small, and names a process that still runs, is the same one as
    then and is a launcher(). Without that no running start can be behind it, and it is deleted. If only the rest of it is odd, it is left out and stays:
    its start may be of a newer Valcon than this reader."""
    if not name.endswith(".json"):
        if name.endswith(".new"):
            leftover(at, name)
        return None
    try:
        file = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=at)
    except OSError as error:
        if error.errno == errno.ELOOP:   # a link, which no start makes
            drop(at, name)
        return None
    try:
        about = os.fstat(file)
        if about.st_uid != os.getuid():
            return None
        data = os.read(file, LARGEST + 1) if stat.S_ISREG(about.st_mode) and about.st_size <= LARGEST else b""
    except OSError:
        return None
    finally:
        os.close(file)
    note = written(name, data)
    if note is None or born(note["pid"]) != note["born"] or not launcher(note["pid"]):
        drop(at, name, about)
        return None
    return whole(note)


def written(name, data):
    """What a note says, if a start can have written it under this name: its side, key and process are those of the name. Else None."""
    side, _, rest = name.removesuffix(".json").partition("-")
    key, _, pid = rest.partition("-")
    try:
        note = json.loads(data) if 0 < len(data) <= LARGEST else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(note, dict) or side not in SIDES or not is_key(key) or type(note.get("pid")) is not int or type(note.get("born")) is not int:
        return None
    if (note.get("side"), note.get("key"), str(note["pid"])) != (side, key, pid) or not 0 < note["pid"] < 1 << 22 or note["born"] < 0:
        return None
    return note


def whole(note):
    """The note with its nine parts, each of the kind and in the range that a start writes, and the name fit to be shown. Else None."""
    name, step, part, way, at = (note.get(word) for word in ("name", "step", "part", "way", "time"))
    if type(name) is not str or type(step) is not str or step not in STEPS or type(way) is not str or way not in WAYS:
        return None
    if part is not None and not (type(part) in (int, float) and 0 <= part <= 1) or type(at) not in (int, float) or not 0 <= at < 1e11:
        return None
    return {"side": note["side"], "key": note["key"], "name": clean(name) or "App", "step": step, "part": part, "way": way,
            "pid": note["pid"], "born": note["born"], "time": at}


def drop(at, name, about=None):
    """Delete something of this user in the folder. about: only if it is still the file that was read, and not a new note that took its name meanwhile."""
    try:
        now = os.stat(name, dir_fd=at, follow_symlinks=False)
        if now.st_uid == os.getuid() and (about is None or (now.st_dev, now.st_ino) == (about.st_dev, about.st_ino)):
            os.unlink(name, dir_fd=at)
    except OSError:
        pass


def leftover(at, name):
    """Half a note is in the way for a moment only, unless its start was ended in the middle of writing it."""
    try:
        if time.time() - os.stat(name, dir_fd=at, follow_symlinks=False).st_mtime > LEFT:
            drop(at, name)
    except OSError:
        pass


def words(note):
    """How to say what a start does now: the name of the program as the title, and a sentence. The hub, a message and the command line all say it like this."""
    step, way = note.get("step"), note.get("way")
    sentence = STEPS.get(step, "") if isinstance(step, str) else ""
    sentence = sentence.replace("{way}", f" with {way}" if way in WAYS[1:] else "").replace("{before}", " with Proton" if way == "Wine" else " in Wine")
    if "{" in sentence:
        from valcon_windows import support   # here, because only the one who shows it needs the sizes, and no start does
        sentence = sentence.format(support=support.DOWNLOAD_MB, proton=support.PROTON_MB)
    return clean(note.get("name", "")) or "App", sentence


def failed(title, text, file=None, folder=None):
    """What a start that did not run leaves in the app's own notes (its app.json, as "failed"), for the hub to list until one runs:
    the words that were said, when, and the file that was opened, if it was one, with the folder that it saw."""
    return {"title": clean(title, 120), "text": clean(text, 400), "time": int(time.time()), "file": str(file or ""), "folder": str(folder or "")}


def failure(known):
    """The same out of what is known about an app, as far as it can be believed, or None. Its words name the program, so they are text from outside."""
    note = known.get("failed") if isinstance(known, dict) else None
    if not isinstance(note, dict) or not all(type(note.get(word)) is str for word in ("title", "text", "file")):
        return None
    if type(note.get("time")) not in (int, float) or not 0 <= note["time"] < 1e11 or len(note["file"]) > 4096:
        return None
    folder = note.get("folder")   # an older Valcon did not keep it
    return {"title": clean(note["title"], 120), "text": clean(note["text"], 400), "time": note["time"], "file": note["file"],
            "folder": folder if type(folder) is str and len(folder) <= 4096 else ""}


def unwind_on_stop():
    """From now on this process ends in order when it is told to end (SIGTERM, which stop() sends, and the system when the user logs out):
    as if an error had ended it there, so that everything open is closed and tidied up. Only the first one counts, so that nothing cuts the tidying short."""
    import signal   # here and below, because only a start needs it, which has it already

    def end(*_):
        global _stopped
        _stopped = True
        signal.signal(signal.SIGTERM, lambda *_: None)   # and not "ignore", which programs that are started from now on would take over
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, end)


def stopped():
    """True if this process was told to end. What goes wrong from then on is no failure of the program."""
    return _stopped


def launchers(side, key):
    """A handle for each running start of this program. A handle stays with its process, so a signal through it can't reach another one that got the
    same number later. And each is a launcher(), looked at with the handle in hand: nothing else is ever ended through here."""
    handles = []
    for note in running():
        if (note["side"], note["key"]) == (side, key) and note["pid"] != os.getpid():
            try:
                handle = os.pidfd_open(note["pid"])
            except OSError:   # it has just ended
                continue
            if born(note["pid"]) == note["born"] and launcher(note["pid"]):   # looked at once more with the handle in hand: now it is that start for sure
                handles.append(handle)
            else:
                os.close(handle)
    return handles


def gone(handles, patience):
    """Wait until all of these processes have ended, but no longer than patience seconds. True if they have."""
    import select
    end = time.monotonic() + patience
    return all(select.select([handle], [], [], max(0, end - time.monotonic()))[0] for handle in handles)


def ended(side, key, patience):
    """Wait until no start of this program runs any more, for at most patience seconds. True if none does."""
    handles = launchers(side, key)
    try:
        return gone(handles, patience)
    finally:
        for handle in handles:
            os.close(handle)


def stop(side, key, patience=10):
    """End every start of this program, whatever it is doing. Each is told to end by itself, see unwind_on_stop(). One that still runs after patience
    seconds is ended the hard way: its seal and its locks go with it, and its note at the next look.
    True if they are gone, False if one is still there, and None if none was running."""
    import signal
    handles = launchers(side, key)
    try:
        for how, wait in ((signal.SIGTERM, patience), (signal.SIGKILL, 2)):
            for handle in handles:
                try:
                    signal.pidfd_send_signal(handle, how)
                except OSError:   # gone already
                    pass
            if gone(handles, wait):
                return True if handles else None
        return False
    finally:
        for handle in handles:
            os.close(handle)
