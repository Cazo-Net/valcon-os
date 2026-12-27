"""Finds out which app a Windows installer brings, so that the store can offer it for Valcon.

The file is never run. Only its name is used, and the product name that most installers carry.
Both come from outside: they are searched for, and shown as plain text.
"""
import os
import re
import stat

START = 6 << 20  # the product name stands before the packed files
# Words that say something about the file and not about the app.
ABOUT = set("""setup set up install installer installers online offline full web bootstrapper launcher win win32 win64 win10 win11 windows user system
    machine peruser stable latest release final beta portable standalone package pkg x64 x86 x32 arm64 aarch64 amd64 i386 i686 ia32 bit 32bit 64bit
    linux debian ubuntu current all noarch universal osx macos darwin android
    en us eng english multi multilingual int intl for the version ver app client edition free trial desktop community msvc qt5 qt6""".split())


def product(path):
    """The product name in a program's version information, read as bytes without following the file's structure."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        return ""
    try:
        data = os.read(fd, START) if stat.S_ISREG(os.fstat(fd).st_mode) else b""
        names = os.pread(fd, START, resources(data))
    except OSError:
        return ""
    finally:
        os.close(fd)
    if data[:2] != b"MZ":
        return ""
    name = re.compile("ProductName\0".encode("utf-16-le") + rb"(?:\0\0){0,2}((?:(?!\0\0)..){2,80})\0\0", re.S)
    found = name.search(names) or name.search(data)
    return found[1].decode("utf-16-le", "replace").strip() if found else ""


def resources(data):
    """Where a program's names and icons begin in its file, or 0."""
    pe = int.from_bytes(data[60:64], "little")
    table = pe + 24 + int.from_bytes(data[pe + 20:pe + 22], "little")
    for at in range(table, table + 40 * min(96, int.from_bytes(data[pe + 6:pe + 8], "little")), 40):
        if data[at:at + 5] == b".rsrc":
            return int.from_bytes(data[at + 20:at + 24], "little")
    return 0


def words(name):
    """The words of a file's name, without versions: "VSCodeUserSetup-x64-1.95.3.exe" becomes vs, code, user, setup, x64."""
    name = re.sub(r"\.(exe|msi|appimage|deb|rpm|snap|apk|apkm|apks|xapk|dmg|m?pkg|ipa|msix|appx|msixbundle|appxbundle)$", "", name.strip(), flags=re.I)
    if re.match(r"\d{3}\.\d\d-(desktop|notebook)-", name):  # how NVIDIA names its drivers
        return ["nvidia", "driver"]
    name = re.sub(r"\s*\(\d+\)$", "", name)  # downloaded twice
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=\d)(?=[A-Z][a-z])", " ", name)
    found = [w for w in re.split(r"[\s_\-()\[\],®™©]+|(?<!\+)\+(?!\+)|\.(?!net\b)", name.lower()) if w]
    while found and found[0] in ("install", "installer", "setup", "windows"):
        found.pop(0)
    clean = []
    for n, w in enumerate(found):
        if n and re.fullmatch(r"v?\d+[a-z]{0,3}\d*|[0-9a-f]{7,}", w):
            continue
        clean.append(w if w in ABOUT else re.sub(r"(?<=[a-z])\d+$" if n else r"(?<=[a-z])\d{2,}$", "", w))  # winamp592
    return clean


def flat(text):
    """Only letters and digits, because "OBS Studio", "obs-studio" and "OBSStudio" are the same."""
    return re.sub(r"[^\w+]|_", "", text.lower())


def match(path, apps, picks):
    """What to offer for this installer: (kind, name, entry or keys of apps).

    kind is "same" for the app itself, "known" for an entry of the picks, "like" for apps whose name begins
    the same way, and "" when nothing fits. apps are the keys and names of all apps in the catalog.
    """
    known, named = {}, {}
    for entry in picks["instead"] + picks["aka"]:
        for n in entry["names"]:
            known.setdefault(flat(n), entry)
    for key, name in apps:
        named.setdefault(flat(name), (name, []))[1].append(key)
    tries = [w for w in (words(product(path)), words(os.path.basename(path))) if w]
    for found in tries:
        for n in range(len(found), 0, -1):  # the longest name that fits
            name = flat("".join(found[:n]))
            sure = all(w in ABOUT for w in found[n:])
            if name in known:
                entry = known[name]
                if "title" in entry or "why" in entry:
                    return "known", entry.get("title", ""), entry
                return ("same" if sure else "like"), " ".join(found[:n]), entry["use"]
            if name in named and len(name) > 1:
                return ("same" if sure else "like"), named[name][0], named[name][1]
    # A browser or mirror may lowercase DiscordSetup.exe. Only infer a missing
    # word boundary for a Windows installer and an exact catalog name. Preserve
    # explicit product names, known alternatives and real apps named ...Setup.
    if tries and os.fsdecode(path).lower().endswith((".exe", ".msi")):
        filename = words(os.path.basename(path))
        if filename and all(w in ABOUT for w in filename[1:]):
            joined = re.fullmatch(r"(.{3,})(?:setup|installer)", filename[0])
            if joined and (name := flat(joined[1])) in named and name not in known:
                return "same", named[name][0], named[name][1]
    for found in tries:
        name = flat("".join(w for w in found if w not in ABOUT))
        if len(name) > 3 and (like := [k for f, (_n, keys) in named.items() if f.startswith(name) for k in keys]):
            return "like", " ".join(found), like[:9]
    return "", " ".join(w for w in tries[0] if w not in ABOUT) if tries else "", []
