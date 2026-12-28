"""What a file for Windows is, by its content and not by its name. The file is only read, and all of it is hostile."""
import contextlib
import functools
import itertools
import os
import pathlib
import re
import stat
import struct

from valcon_store import windows

MSI = bytes.fromhex("d0cf11e0a1b11ae1")
# How a game is known: it draws in 3D and also needs what only games are played with, or it comes with a part of what games are made with.
# Such parts are Unity, Unreal, Godot, GameMaker, Ren'Py, RPG Maker, XNA and LÖVE, films and sounds for games, and the shops' own.
DRAWS = re.compile(r"(opengl32|ddraw|d3d(8|9|10(_1|core)?|11|12)|vulkan-1)\.dll")
PLAYS = re.compile(r"(dinput8?|xinput\w+|x(3d)?audio\w+|sdl\d?|openal32|bass|glfw3|allegro[\w.-]*|sfml-[\w-]+)\.dll")
GAMES = re.compile(r"(unityplayer|gameassembly|rgss\w+|love|fna|monogame\.framework|microsoft\.xna\.framework[\w.]*|bink2?w(32|64)|fmod\w*|steam_api(64)?|"
                   r"galaxy(64)?|eossdk-win\d\d-shipping)\.dll|steam_appid\.txt|goggame-\d+\.info|data\.win|renpy|[^/]+\.(pck|rgss\da)")
LARGE = 50   # MB of a game that is worth fetching Proton for, which has twelve times as many


# Only well-known Windows runtime libraries can justify changing engines.
# A missing DLL from the app itself does not justify a large runtime download.
VC_RUNTIME = re.compile(
    r"(?:msvcr(?:70|71|80|90|100|110|120)|msvcp(?:70|71|80|90|100|110|120|140(?:_[12]|_atomic_wait|_codecvt_ids)?)|"
    r"vcruntime140(?:_1|_threads)?|concrt140|vccorlib140|ucrtbase|"
    r"api-ms-win-crt-(?:conio|convert|environment|filesystem|heap|locale|math|multibyte|private|process|runtime|stdio|string|time|utility)-l1-1-0)\.dll",
    re.ASCII | re.IGNORECASE)
GRAPHICS_RUNTIME = re.compile(
    r"(?:d3d(?:8|9|10(?:_1|core)?|11|12(?:core)?)|dxgi|ddraw|opengl32|vulkan-1|"
    r"d3dcompiler_(?:3[3-9]|4[0-7])|d3dx9_(?:2[4-9]|3[0-9]|4[0-3])|d3dx10_(?:3[3-9]|4[0-3])|d3dx11_4[23]|"
    r"xinput1_[1-4]|xinput9_1_0|xaudio2_[0-9]|x3daudio1_[0-7])\.dll",
    re.ASCII | re.IGNORECASE)


# v14 is the only native redistributable in the pinned recovery catalogue.
# Older MSVC releases and OS-owned UCRT components are diagnostic-only.
VC14_DLLS = frozenset(("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll", "msvcp140_codecvt_ids.dll",
                       "vcruntime140.dll", "vcruntime140_1.dll", "vcruntime140_threads.dll", "concrt140.dll", "vccorlib140.dll"))


def vc14_dependency(name):
    return isinstance(name, str) and name.isascii() and name.lower() in VC14_DLLS


def runtime_dependency(name):
    """Classify an exact DLL basename, never a path, URL, or app-supplied command."""
    if not isinstance(name, str):
        return ""
    if VC_RUNTIME.fullmatch(name):
        return "Visual C++"
    if GRAPHICS_RUNTIME.fullmatch(name):
        return "graphics and game runtime"
    return ""


def read(path, size):
    """The first bytes of a usual file. A pipe or a device would make the store wait forever."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        about = os.fstat(fd)
        if not stat.S_ISREG(about.st_mode):
            raise OSError("not a file")
        return file.read(size), about.st_size


def key(path):
    """The same program is known again after it was moved or renamed. All of the file counts, or another one that begins like it would open in its place."""
    about = os.stat(path)   # a file that was read in this process and has not changed since is not read once more, by whichever path it is named
    return whole(os.path.realpath(path), about.st_dev, about.st_ino, about.st_size, about.st_mtime_ns, about.st_ctime_ns)


@functools.lru_cache(20)
def whole(path, *_state):
    import hashlib   # here and in old_key(), because it takes 4 ms, and to say what a file is takes no key
    with open(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise OSError("not a file")
        return hashlib.file_digest(file, "sha256").hexdigest()[:24]


def old_key(path):
    """How Valcon knew a program before, so that what is installed is found once more."""
    import hashlib
    start, size = read(path, 1 << 20)
    return hashlib.sha256(start + str(size).encode()).hexdigest()[:24]


def look(path):
    """A dictionary with "run" ("exe" or "msi"). "stop" says in words why it can't run here. Empty if it isn't for Windows."""
    try:
        head, _size = read(path, 1 << 16)
    except (OSError, ValueError):
        return {}
    if head[:8] == MSI and str(path).lower().endswith(".msi"):
        return {"run": "msi"}
    if head[:2] != b"MZ":
        return {}
    facts = {"run": "exe"}
    at = struct.unpack_from("<I", head, 60)[0] if len(head) >= 64 else 0
    header = head[at:at + 400]
    if header[:2] == b"NE":
        return {**facts, "stop": "It is made for Windows 3. Windows itself can't run such programs any more."}
    if header[:4] != b"PE\0\0" or len(header) < 120:
        return {**facts, "stop": "It is made for DOS. The app DOSBox can run it."}
    machine, flags, subsystem = (struct.unpack_from("<H", header, place)[0] for place in (4, 22, 24 + 68))
    if machine not in (0x14C, 0x8664):
        return {**facts, "stop": "It is made for another kind of processor."}
    if flags & 0x2000:
        return {**facts, "stop": "It is only a part of a program. Open the program itself."}
    if subsystem == 1:
        return {**facts, "stop": "It is a driver, and drivers for Windows work only in Windows."}
    facts["bits"], facts["console"] = 32 if machine == 0x14C else 64, subsystem == 3
    return facts


def clean(text, limit=60):
    """A name that a program gave itself, for people to read."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())[:limit].strip()


def same_name(title):
    """Only letters and digits, because a program's next version writes its name a little differently."""
    return re.sub(r"[^\w+]|_", "", title.lower())


def product(path):
    """The name of the program, which its next version has too."""
    names = (windows.words(name) for name in (windows.product(path), os.path.basename(path)))
    return next(filter(None, (same_name(" ".join(word for word in name if word not in windows.ABOUT)) for name in names)), "")


def imports(path):
    """The libraries that a program names as needed, in small letters."""
    with open(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb", buffering=0) as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise OSError("not a file")

        def part(place, size):
            return os.pread(file.fileno(), size, place)
        return imported(part)


def imported(part):
    """The same, from a function that reads a part of the file. Some programs have all that they need in one file of hundreds of MB."""
    data = part(0, 1 << 16)
    try:
        pe = struct.unpack_from("<I", data, 60)[0]
        sections, optional = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
        wide = struct.unpack_from("<H", data, pe + 24)[0] == 0x20B
        table = [struct.unpack_from("<4I", data, pe + 24 + optional + 40 * n + 8) for n in range(min(sections, 96))]

        def offset(address):
            return next(raw + address - start for size, start, raw_size, raw in table if start <= address < start + max(size, raw_size))
        at, found = offset(struct.unpack_from("<I", data, pe + 24 + (112 if wide else 96) + 8)[0]), set()
        for n in range(300):
            if not (name := struct.unpack("<I", part(at + 20 * n + 12, 4))[0]):
                break
            found.add(part(offset(name), 100).partition(b"\0")[0].decode("ascii", "replace").lower())
        return found
    except (struct.error, StopIteration, OverflowError):
        return set()


def beside(path):
    """What lies beside a program and belongs to it, such as a library that it needs. An empty text if it stands alone."""
    path, near = pathlib.Path(path), {}
    try:
        with os.scandir(path.parent) as entries:
            for entry in entries:
                near[entry.name.lower()] = entry.name
                if len(near) > 3000:
                    break
        needed = imports(path)
        near |= {f"bin/{name.lower()}": f"bin/{name}" for name in (os.listdir(path.parent / "bin")[:3000] if "bin" in near else ())}
    except OSError:
        return ""
    stem = path.stem.lower()
    own = [f"{stem}_data", f"{stem}.dll", f"{stem}.runtimeconfig.json", f"{stem}.exe.config", f"{stem}.pak", f"{stem}.pck", f"{stem}.dat", f"{stem}.ini",
           f"bin/{stem}.dll", "data.win", "renpy", "data1.cab", "cab1.cab"]   # the last ones: games made with GameMaker and Ren'Py, and what installers unpack
    found = next((near[name] for name in [*sorted(needed), *own] if name in near), "")
    # Libraries that it only opens later, and a folder that has its name, such as "ventoy" beside Ventoy2Disk.exe.
    return found or next((near[name] for name in sorted(near) if name.endswith(".dll") or
                          len(name) > 4 and stem.startswith(name) and (path.parent / near[name]).is_dir()), "")


def game(path, places=()):
    """How many MB a game takes, or 0 if the program seems to be none. places: the folders with all that belongs to it. Without one it stands alone."""
    return weight(places or [path]) if is_game(path, bool(places)) else 0


def is_game(path, beside=True):
    """True if a program seems to be a game. beside: what lies there is its own."""
    path, near = pathlib.Path(path), set()
    try:
        if beside:
            with os.scandir(path.parent) as entries:
                near = {entry.name.lower() for entry in itertools.islice(entries, 3000)}
        needed, head = imports(path), read(path, 4096)[0]
    except OSError:
        return False
    stem = path.stem.lower()
    # Unity's data, the two folders beside the starter of a game made with Unreal and the name of the game itself, and Godot's data in the program.
    return (f"{stem}_data" in near or {"engine", stem} <= near or bool(re.search(r"-win\w+-shipping$", stem)) or b"pck\0\0\0\0\0" in head or
            any(map(GAMES.fullmatch, near | needed)) or any(map(DRAWS.fullmatch, needed)) and any(map(PLAYS.fullmatch, needed)))


def weight(places):
    """How many MB these files have, with all that lies in these folders: at least 1, and LARGE for all from there on. It follows no link."""
    def files():
        for place in places:
            yield place
            for folder, _folders, names in () if os.path.islink(place) else os.walk(place):
                yield from (os.path.join(folder, name) for name in ("", *names))
    size = 0
    for path in itertools.islice(files(), 5000):
        with contextlib.suppress(OSError):
            about = os.lstat(path)
            size += about.st_size if stat.S_ISREG(about.st_mode) else 0
        if size >= LARGE * 10**6:
            return LARGE
    return max(1, size // 10**6)


def parts(path):
    """The other files of an installer that came as several, as those of large games do: setup_game-1.bin beside setup_game.exe, and so on."""
    path, found = pathlib.Path(path), []
    name = re.compile(re.escape(path.stem) + r"-\d{1,3}[a-z]?\.bin", re.I)
    with contextlib.suppress(OSError), os.scandir(path.parent) as entries:
        found = sorted(entry.path for entry in entries if name.fullmatch(entry.name) and entry.is_file(follow_symlinks=False))
    return found[:200]


def installs(path):
    """True if the file seems to be an installer, by its name or by the program that made it."""
    name = f"{os.path.basename(path)} {windows.product(path)}"
    if str(path).lower().endswith((".msi", ".paf.exe")) or re.search(r"setup|install", name, re.I):
        return True
    if re.search("portable", name, re.I):   # some are packed with the same tools as installers
        return False
    try:
        start, _size = read(path, 2 << 20)
    except OSError:
        return False
    return any(maker in start for maker in (b"Inno Setup", b"Nullsoft", b"InstallShield", b"WixBurn", b".wixburn"))
