#!/usr/bin/env python3
"""Tests of the store's list of apps, its safety checks and what it says about access: python3 test_store.py

Needs python3-yaml. It uses made-up lists and neither installs anything nor goes online.
"""
import configparser
import gzip
import json
import os
import pathlib
import subprocess
import re
import sys
import tempfile
import time
import types
import unittest
from unittest import mock
from xml.etree import ElementTree
import urllib.parse

LIB = pathlib.Path(__file__).resolve().parents[1] / "includes/usr/lib/valcon-apps"
sys.path.insert(0, str(LIB if LIB.is_dir() else "/usr/lib/valcon-apps"))
home = tempfile.TemporaryDirectory()
os.environ["HOME"] = home.name
os.environ.pop("XDG_CACHE_HOME", None)
os.environ.pop("XDG_DATA_HOME", None)

try:
    import gi  # noqa: F401
except ImportError:  # the parts tested here don't use flatpak's library itself
    gi = types.ModuleType("gi")
    gi.require_version = lambda *_: None
    gi.repository = types.ModuleType("gi.repository")
    for n in ("Flatpak", "Gio", "GLib"):
        setattr(gi.repository, n, types.SimpleNamespace())
    sys.modules.update({"gi": gi, "gi.repository": gi.repository})

from valcon_store import catalog, debian, finding, flathub, ratings, trouble, windows

ENTRY = (LIB if LIB.is_dir() else pathlib.Path("/usr/lib/valcon-apps")).parents[1] / "share/applications/valcon-store.desktop"
INCLUDES = ENTRY.parents[3]

DEBIAN = """---
File: DEP-11
Origin: debian-trixie-main
---
Type: desktop-application
ID: org.gimp.GIMP
Package: gimp
Name: {C: GIMP, de: GIMP}
Summary: {C: Create images and edit photographs}
Description: {C: "<p>Edit <em>photos</em>.</p><ul><li>Layers</li></ul>"}
Keywords: {C: [Photoshop, painting]}
Categories: [Graphics]
Icon: {cached: [{name: gimp_gimp.png, width: 48, height: 48}, {name: gimp_gimp.png, width: 64, height: 64}]}
Launchable: {desktop-id: [gimp.desktop]}
Screenshots:
- thumbnails: [{url: g/1.png, width: 752, height: 423}, {url: g/2.png, width: 224, height: 126}]
ProjectLicense: GPL-3.0+
---
Type: desktop-application
ID: evil.desktop
Package: "-o=Dir::Etc=x evil"
Name: {C: Evil}
Summary: {C: Name that apt would read as an option}
---
Type: desktop-application
ID: org.gimp.Second
Package: gimp
Name: {C: Second app in the same package}
Summary: {C: x}
---
Type: font
ID: a.font
Package: fonts-x
Name: {C: A font}
"""
FLATHUB = """<?xml version="1.0"?><components>
<component type="desktop-application"><id>org.gimp.GIMP</id><name>GNU Image Manipulation Program</name><name xml:lang="de">Anders</name>
<summary>Images</summary><bundle type="flatpak">app/org.gimp.GIMP/x86_64/stable</bundle><project_license>GPL-3.0+</project_license>
<screenshots><screenshot><image type="source" width="1920" height="1080">https://dl.flathub.org/media/o.png</image>
<image type="thumbnail" width="1248" height="702">https://dl.flathub.org/media/a.png</image></screenshot>
<screenshot><image type="thumbnail" width="752" height="423">https://dl.flathub.org/media/b.png</image></screenshot>
<screenshot><image type="thumbnail" width="752" height="423">http://plain.example/c.png</image></screenshot></screenshots>
<custom><value key="flathub::verification::verified">true</value></custom></component>
<component type="desktop"><id>com.spotify.Client.desktop</id><name>Spotify</name><summary>Müsic streaming</summary>
<bundle type="flatpak">app/com.spotify.Client/x86_64/stable</bundle><project_license>LicenseRef-proprietary=https://x</project_license>
<categories><category>Audio</category></categories></component>
<component type="runtime"><id>org.kde.Platform</id><name>Runtime</name><bundle type="flatpak">runtime/org.kde.Platform/x86_64/6.9</bundle></component>
</components>"""


class TestCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = pathlib.Path(home.name)
        (d / "c.yml").write_text(DEBIAN)
        catalog.SHIPPED = d / "shipped.db"
        cls.shipped = catalog.build(catalog.SHIPPED, catalog.debian([d / "c.yml"], "/icons"))
        listed = catalog.FLATPAK / "appstream/flathub/x86_64/active/appstream.xml.gz"
        listed.parent.mkdir(parents=True)
        listed.write_bytes(gzip.compress(FLATHUB.encode()))

    def test_1_debian_only(self):
        self.assertEqual(self.shipped, 2)  # not the font, and not the package with a hostile name
        c = catalog.Catalog()
        self.assertEqual(c.path, catalog.SHIPPED)
        gimp = c.search("gim")[0]
        for a in c.rows("SELECT key FROM app"):
            self.assertEqual([o["ref"] for o in c.offers(a["key"])], ["gimp"])  # both can be installed
        self.assertEqual(gimp["about"], "Edit photos.\n\n• Layers")
        self.assertEqual(gimp["icon"], "/icons/gimp_gimp.png")
        self.assertEqual(gimp["launch"], "gimp.desktop")
        self.assertEqual(json.loads(gimp["shots"]), [["https://appstream.debian.org/media/trixie/g/1.png", 752, 423]])

    def test_newer_pictures(self):
        d = pathlib.Path(home.name)
        (d / "new.yml").write_text(DEBIAN.replace("g/1.png", "h/1.png").replace("Package: gimp", "Package: other").replace("{C: GIMP,", "{C: Fake,"))
        new = next(catalog.debian([d / "c.yml"], pictures=d / "new.yml"))
        self.assertIn("trixie/h/1.png", new["shots"])
        self.assertEqual((new["ref"], new["name"]), ("gimp", "GIMP"))  # nothing else comes from the newer list
        self.assertEqual(next(catalog.debian([d / "c.yml"], pictures=d / "missing.yml"))["shots"], "")

    def test_packages_without_the_program(self):
        base = {"source": "debian", "summary": "", "about": "", "keywords": "", "categories": [], "icon": "", "maker": "", "license": "", "free": True, "verified": None,
                "homepage": "", "version": "", "launch": "", "kind": "desktop-application", "shots": ""}
        with tempfile.TemporaryDirectory() as folder:
            catalog.build(f"{folder}/c.db", [{**base, "key": r, "name": r, "ref": r} for r in ("codeblocks-common", "gnome-shell-extension-prefs", "gimp")])
            self.assertEqual([o["ref"] for o in catalog.Catalog(f"{folder}/c.db").rows("SELECT ref FROM offer")], ["codeblocks", "gimp"])

    def test_2_both(self):
        self.assertTrue(catalog.refresh())
        self.assertFalse(catalog.refresh())  # nothing newer
        c = catalog.Catalog()
        self.assertEqual(c.count(), 3)
        gimp = c.search("photoshop")[0]
        self.assertEqual([(o["source"], o["verified"]) for o in c.offers(gimp["key"])], [("debian", None), ("flathub", 1)])
        self.assertEqual([s[0][-5:] for s in json.loads(gimp["shots"])], ["a.png", "b.png"])
        self.assertEqual(catalog.best(c.offers(gimp["key"]), "Graphics")["source"], "flathub")
        self.assertEqual(catalog.best(c.offers(gimp["key"]), "Network Security")["source"], "debian")
        both = [{"source": "debian", "ref": "piper", "verified": None}, {"source": "flathub", "ref": "app/org.freedesktop.Piper/x86_64/stable", "verified": 1}]
        self.assertEqual(catalog.best(both, "Settings")["source"], "debian")
        spotify = c.search("MUSIC")[0]
        o = c.offers(spotify["key"])[0]
        self.assertEqual((spotify["name"], o["verified"], o["free"]), ("Spotify", 0, 0))
        self.assertEqual([a["name"] for a in c.group("Music and video")], ["Spotify"])
        self.assertEqual(c.by_ref("debian", "gimp")["id"], gimp["id"])
        self.assertEqual([a["id"] for a in c.by_keys(["nothing", "org.gimp.gimp"])], [gimp["id"]])

    def test_3_odd_searches(self):
        c = catalog.Catalog()
        for text in ('"', "' OR 1", "a* NEAR(b)", "-", "", "NOT", "name:x", "%_"):
            c.search(text)

    def test_4_damaged(self):
        path = catalog.CACHE / "catalog.db"
        path.write_bytes(b"not a database")
        self.assertEqual(catalog.Catalog().path, catalog.SHIPPED)
        self.assertTrue(catalog.refresh())
        self.assertEqual(catalog.Catalog().count(), 3)
        self.assertEqual(sorted(p.name for p in catalog.CACHE.iterdir()), ["catalog.db", "lock"])

    def test_instead(self):
        known = catalog.picks()["instead"]
        find = lambda text: (catalog.instead_of(text, known) or {}).get("title")
        self.assertEqual(find("Photoshop"), "Adobe Photoshop")
        self.assertEqual(find("adobe photoshop cc"), "Adobe Photoshop")
        self.assertEqual(find("photosh"), "Adobe Photoshop")
        self.assertEqual(find("notepad++"), "Notepad++")
        for text in ("pho", "gimp", "photo", "word", "", "firefox"):
            self.assertIn(find(text), (None, "Adobe Photoshop") if text == "photo" else (None,), text)


class TestWindows(unittest.TestCase):
    """Real names of installers, so that a change to the rules can't silently lose one."""
    APPS = [(n.lower(), n) for n in ("Firefox", "OBS Studio", "KeePassXC", "VLC", "Prism Launcher", "Prism", "1Password", "Notion", "Discord", "Krita", "Invoice Ninja")]

    def match(self, path):
        return windows.match(path, self.APPS, catalog.picks())

    def test_names(self):
        for file, name in {"Firefox Setup 146.0.exe": "Firefox", "OBS-Studio-31.0.3-Windows-Installer.exe": "OBS Studio", "KeePassXC-2.7.9-Win64.msi": "KeePassXC",
                           "vlc-3.0.21-win64 (1).exe": "VLC", "PrismLauncher-Windows-MSVC-Setup-9.1.exe": "Prism Launcher", "1PasswordSetup-latest.exe": "1Password",
                           "DiscordSetup.exe": "Discord", "krita-x64-5.2.6-setup.exe": "Krita"}.items():
            self.assertEqual(self.match("/x/" + file)[:2], ("same", name), file)
        self.assertEqual(self.match("/x/Discord Bot Maker.exe")[0], "like")
        self.assertEqual(self.match("/x/invoice.exe"), ("like", "invoice", ["invoice ninja"]))
        for file in ("setup.exe", "installer.exe", ".exe", "", "x.exe", "LINE Setup.exe", "a" * 250 + ".exe", "\udcff<b>.exe"):
            self.assertEqual(self.match("/x/" + file)[0], "", file)

    def test_joined_installer_names(self):
        for file in ("discordsetup.exe", "DISCORDSETUP.EXE", "discordsetup (1).exe", "discordinstaller-x64.msi"):
            with self.subTest(file=file):
                self.assertEqual(self.match("/x/" + file), self.match("/x/DiscordSetup.exe"))
        self.assertEqual(self.match("/x/firefoxsetup.exe")[:2], ("same", "Firefox"))
        for file in ("discordsetup-bot.exe", "discordsetuphelper.exe", "discordsetup.deb"):
            self.assertNotEqual(self.match("/x/" + file)[0], "same", file)
        catalog_apps = self.APPS + [("other", "DiscordSetup")]
        self.assertEqual(windows.match("/x/discordsetup.exe", catalog_apps, catalog.picks())[2], ["other"])
        with mock.patch.object(windows, "product", return_value="Krita"):
            self.assertEqual(self.match("/x/discordsetup.exe")[:2], ("same", "Krita"))

    def test_known(self):
        for file, title in {"npp.8.7.Installer.x64.exe": "Notepad++", "7z2409-x64.exe": "The 7-Zip window", "iTunes64Setup.exe": "iTunes", "ccsetup631.exe": "CCleaner",
                            "winamp592_10042_final_full_en-us.exe": "This player", "CrystalDiskInfo9_5_0.exe": "CrystalDiskInfo", "Install VALORANT.exe": "VALORANT",
                            "566.36-desktop-win10-win11-64bit-international-dch-whql.exe": "The NVIDIA program for Windows"}.items():
            kind, name, entry = self.match("/x/" + file)
            self.assertEqual((kind, name), ("known", title), file)
            self.assertTrue(entry["use"] or entry["why"])
        self.assertEqual(self.match("/x/ChromeSetup.exe")[2], ["com.google.chrome"])
        self.assertEqual(self.match("/x/tsetup-x64.5.9.0.exe")[2], ["org.telegram"])

    def test_product_name(self):
        """The name inside the file counts more than the file's own, and files that aren't programs are left alone."""
        field = lambda text: "ProductName\0\0".encode("utf-16-le") + text.encode("utf-16-le") + b"\0\0"
        base = pathlib.Path(tempfile.mkdtemp())
        for name, data, says in (("a.exe", b"MZ" + bytes(900) + field("OBS Studio") + bytes(50), "OBS Studio"), ("b.exe", b"MZ" + bytes(901) + field("Krita"), "Krita"),
                                 ("c.exe", field("Krita"), ""), ("d.exe", b"MZ" + field(""), ""), ("e.exe", b"MZ" + "ProductName\0".encode("utf-16-le"), ""), ("f.exe", b"", "")):
            (base / name).write_bytes(data)
            self.assertEqual(windows.product(base / name), says, name)
        self.assertEqual(self.match(base / "a.exe")[:2], ("same", "OBS Studio"))
        os.mkfifo(base / "pipe.exe")
        for name in ("pipe.exe", "missing.exe", "."):
            self.assertEqual(windows.product(base / name), "")
        (base / "big.exe").write_bytes(b"MZ" + "ProductName\0".encode("utf-16-le") * 250_000)
        start = time.monotonic()
        windows.product(base / "big.exe")
        self.assertLess(time.monotonic() - start, 2)

    def test_picks(self):
        """No name stands in two entries, and every entry has something to say."""
        picks, seen = catalog.picks(), {}
        for e in picks["instead"] + picks["aka"]:
            self.assertTrue(e.get("use") or e.get("why"), e)
            for n in e["names"]:
                self.assertIs(seen.get(windows.flat(n), e), e, n)
                seen[windows.flat(n)] = e
        # The store's menu entry names the same kinds of files, or a double-click would not come here.
        entry = next(line for line in ENTRY.read_text().splitlines() if line.startswith("MimeType="))
        kinds = [t for e in picks["opens"] for t in e["types"]]
        self.assertEqual(entry.rstrip(";").split(";")[-len(kinds):], kinds)
        self.assertTrue(all(e["use"] for e in picks["opens"]))
        # KDE doesn't put an app before the store by itself: without a line here it is one or the other, by chance.
        defaults = configparser.ConfigParser(delimiters="=", interpolation=None)
        defaults.optionxform = str
        defaults.read(INCLUDES / "etc/xdg/mimeapps.list")
        other = {a.get("type"): kind.get("type") for kind in ElementTree.parse(INCLUDES / "usr/share/mime/packages/valcon-office.xml").getroot()
                 for a in kind.findall("{*}alias")}
        for e in picks["opens"]:
            for t in e["types"]:
                self.assertTrue(t == t.lower() or other.get(t) == t.lower(), f"KDE finds no app for {t}")
                first = defaults["Default Applications"].get(t.lower(), "").lower()
                self.assertNotIn("valcon-store", first)
                self.assertTrue(all(app in first for app in e["use"][:1]), t)
        # The command takes each of these links for a link, not for the name of a file.
        command = (ENTRY.parents[2] / "bin/valcon-store").read_text()
        whole = {"re": re, "os": os, "urllib": urllib}
        exec(command[command.index("def whole"):command.index("if not sys.argv")], whole)
        for scheme in [t.partition("/")[2] for t in kinds if t.startswith("x-scheme-handler/")]:
            self.assertEqual(whole["whole"](scheme + ":x?y=1"), scheme + ":x?y=1")
        for e in picks["instead"]:
            self.assertIn("title", e)
            self.assertRegex(e.get("own", "valcon-"), "^valcon-")


class TestFinding(unittest.TestCase):
    """What people really type, with a small list of apps that has traps in it."""
    APPS = {"com.discordapp.discord": ("Discord", "Chat"), "com.spotify.client": ("Spotify", "Music"), "com.obsproject.studio": ("OBS Studio", "Record and stream"),
            "md.obsidian.obsidian": ("Obsidian", "Notes"), "org.kde.kdenlive": ("Kdenlive", "Video editor"), "org.gimp.gimp": ("GIMP", "Edit images and photos"),
            "com.valvesoftware.steam": ("Steam", "Games"), "org.videolan.vlc": ("VLC", "Media player"), "a.b.quiet": ("Video Editing Helper", "Nobody knows this video editor")}

    @classmethod
    def setUpClass(cls):
        file = pathlib.Path(tempfile.mkdtemp()) / "c.db"
        empty = dict.fromkeys(("about", "keywords", "icon", "maker", "license", "homepage", "version", "shots"), "")
        catalog.build(file, [{**empty, "key": k, "source": "flathub", "ref": f"app/{k}/x86_64/stable", "name": n, "summary": s, "categories": [], "free": True,
                              "verified": True, "launch": "", "kind": "desktop-application"} for k, (n, s) in cls.APPS.items()])
        cls.known = catalog.Catalog(file)

    def find(self, text, here=(), whole=True):
        return finding.Finder(self.known, catalog.picks(), {"com.obsproject.studio": (4, 900)}, whole).find(text, here)

    def test_first_app(self):
        for text, name in {"discrod": "Discord", "spotfy": "Spotify", "obs": "OBS Studio", "obsstudio": "OBS Studio", "video editor": "Kdenlive",
                           "app to edit videos": "Kdenlive", "the best video editor": "Kdenlive", "photo shop": "GIMP", "STEAM": "Steam",
                           "steam app": "Steam", "vlc download": "VLC", "how to use gimp": "GIMP", "obsid": "Obsidian"}.items():
            found = self.find(text)
            self.assertEqual(found.apps[0]["name"] if found.apps else None, name, text)

    def test_whole_wishes_and_other_languages(self):
        for text, name in {"something to cut videos": "Kdenlive", "Videobearbeitung": "Kdenlive", "editar vídeos": "Kdenlive", "محرر فيديو": "Kdenlive", "discord download": "Discord",
                           "what can i use instead of photoshop": "GIMP", "spotify gratis": "Spotify", "record my screen": "OBS Studio", "photoshop alternative": "GIMP"}.items():
            found = self.find(text)
            self.assertEqual(found.apps[0]["name"] if found.apps else None, name, text)

    def test_guesses(self):
        """A guess says so, because a package with exactly this name is the better answer. Numbers and whole words aren't misspelled."""
        for text, guessed in {"discrod": True, "discord": False, "discord download": False, "video editor": False}.items():
            self.assertEqual(self.find(text).guessed, guessed, text)
        self.assertEqual(self.find("discrod").package, "discrod")
        self.assertNotIn("Nothing is called", self.find("sims 4").note)
        self.assertFalse(self.find("photoshop 7 x9").guessed)
        self.assertEqual(self.find("impacket").package, "python3-impacket")

    def test_nothing(self):
        for text in ("", "  ", "'\"*", "qqqqzzzz", "x" * 5000, "\0", "()", "NEAR("):
            self.assertFalse(self.find(text).apps, text[:20])
        self.assertFalse(self.find("discrod", whole=False).apps)  # without the whole list a guess could be wrong

    def test_game_engines_come_from_their_makers(self):
        ours = [o for o in finding.menu(LIB.parents[1] / "share/applications") if o["key"] == "valcon-engines"]
        for text in ("unreal engine", "ue5", "unity hub", "Unity", "unity download"):
            self.assertEqual(self.find(text, ours).apps[0]["key"], "valcon-engines", text)
        self.assertIn("zip file", self.find("unreal", ours).note)

    def test_sites_games_and_packages(self):
        self.assertEqual(self.find("netflix").site, "netflix.com")
        self.assertIn("Steam", self.find("cs2").note)
        self.assertEqual(self.find("cs2").apps[0]["name"], "Steam")
        for text, title in {"sims 4": "The Sims 4", "the sims 4": "The Sims 4", "hogwarts legacy": "Hogwarts Legacy", "sekiro": "Sekiro: Shadows Die Twice"}.items():
            self.assertTrue(self.find(text).note.startswith(f"{title} is a game. You get it in Steam."), text)
        for text in ("fifa", "rocket league", "faceit"):
            self.assertTrue(self.find(text).note, text)
        self.assertEqual((self.find("Hydra").package, self.find("$(id)").package, self.find("-y").package), ("hydra", "", ""))

    def test_what_valcon_has(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        for name, text in {"valcon-tool-nmap": "Name=Nmap\nKeywords=port;scan;", "valcon-hidden": "Name=Hidden\nNoDisplay=true", "valcon-odd": "\0\xff", "other": "Name=Other"}.items():
            (folder / f"{name}.desktop").write_text(f"[Desktop Entry]\n{text}\n[Desktop Action x]\nName=Wrong")
        menu = finding.menu(folder)
        self.assertEqual([o["name"] for o in menu], ["Nmap"])
        self.assertEqual(self.find("nmap", menu).apps[0]["key"], "valcon-tool-nmap")
        self.assertEqual(finding.menu(folder / "missing"), [])


class TestTrouble(unittest.TestCase):
    def test_words(self):
        for raw, part in {"min-free-space-size 500MB would be exceeded": "disk is full", "No such ref 'app/x' in remote flathub": "any more",
                          "While pulling x from remote flathub: While fetching https://dl.flathub.org/repo/a.filez: [56] Failure when receiving": "broke off",
                          "While downloading https://www.maker.example/a.deb: [56] CONNECT failed": "come from maker.example",
                          "Failed to fetch https://deb.debian.org/x  Temporary failure resolving 'deb.debian.org'": trouble.OFFLINE,
                          "Could not get lock /var/lib/dpkg/lock-frontend": "Another program", "Something new": "Something new"}.items():
            self.assertIn(part, trouble.words({"error": raw}))
        self.assertEqual(trouble.words({"error": "No such ref", "offline": True}), trouble.OFFLINE)
        self.assertEqual(trouble.words({"error": "This app doesn't fit beside: signature", "final": True}), "This app doesn't fit beside: signature")


class TestDebian(unittest.TestCase):
    def run_with(self, *plans, act=(0, ""), lists=""):
        """debian.main without apt: what it would answer, and what it called."""
        plans, called, acts = list(plans), [], list(act) if isinstance(act, list) else [act] * 3
        with mock.patch.multiple(debian, PART_OF_VALCON=os.devnull, plan=lambda *a: plans.pop(0), mend=lambda: called.append("mend"),
                                 fetch_lists=lambda: called.append("lists") or lists, wants=lambda _n: [], act=lambda *a: called.append("act") or acts.pop(0),
                                 say=lambda **what: called.append(what)), \
                mock.patch.object(debian.glob, "glob", lambda _p: []), mock.patch.object(debian.signal, "signal"):
            debian.main(["install", "gimp"])
        return called[-1], [c for c in called if isinstance(c, str)]

    def test_after_a_power_cut(self):
        cut = (100, set(), set(), "E: dpkg was interrupted, you must manually run 'dpkg --configure -a' to correct the problem.")
        self.assertEqual(self.run_with(cut, (0, {"gimp"}, set(), "")), ({"done": True}, ["lists", "mend", "act"]))
        fits = (0, {"gimp"}, set(), "")  # often only the real run notices it
        self.assertEqual(self.run_with(fits, fits, act=[(100, cut[3]), (0, "")]), ({"done": True}, ["lists", "act", "mend", "act"]))

    def test_without_the_internet(self):
        gone = "Failed to fetch https://deb.debian.org/x  Could not resolve 'deb.debian.org'"
        answer, _ = self.run_with((100, set(), set(), "E: Unable to locate package gimp"), lists=gone)
        self.assertEqual((trouble.words(answer), "final" in answer), (trouble.OFFLINE, False))
        answer, _ = self.run_with((0, {"gimp"}, set(), ""), lists=gone, act=(100, f"W: odd\nE: {gone}\nE: Unable to fetch some archives"))
        self.assertEqual(trouble.words(answer), trouble.OFFLINE)

    def test_the_best_line(self):
        self.assertEqual(debian.reason("W: odd\nE: broken\nE: Failed to fetch x\n"), "Failed to fetch x")
        self.assertEqual(debian.reason("W: odd\nE: broken\n"), "broken")
        self.assertIn("signed", trouble.words({"error": "Failed to fetch https://deb.debian.org/x  Hash Sum mismatch"}))

    def test_apt_says_a_lot(self):
        """More than a pipe holds, and not only UTF-8."""
        with tempfile.TemporaryDirectory() as folder:
            apt = pathlib.Path(folder) / "apt"
            apt.write_text("#!/bin/sh\nhead -c 300000 /dev/zero | tr '\\0' x >&2\nprintf '\\nE: \\377 broke\\n' >&2\nexit 100\n")
            apt.chmod(0o755)
            with mock.patch.object(debian, "APT", [str(apt)]):
                code, errors = debian.act("install", "gimp")
        self.assertEqual((code, debian.reason(errors)), (100, "\ufffd broke"))

    def test_refused_for_good(self):
        answer, called = self.run_with((0, {"gimp"}, {"plasma-desktop"}, ""))
        self.assertEqual((answer["final"], called), (True, ["lists"]))

    def test_names(self):
        for name in ("gimp", "g++", "libstdc++6", "0ad", "python3.13"):
            self.assertTrue(debian.NAME.fullmatch(name), name)
        for name in ("", "-y", "gimp-", "gimp=1", "gimp/sid", "a b", "Gimp", "./x.deb", "/tmp/x.deb", "x;id", "x*", "gimp\n", "gimp:i386"):
            self.assertFalse(debian.NAME.fullmatch(name), name)

    def test_what_comes_along(self):
        """What Debian recommends and what is missing here, but no mail server and no second Wine."""
        said = {"show": "Package: x\nRecommends: gcc | g++, gdb (>= 1), www-browser, default-mta | mail-transport-agent, wine, apache2 | httpd, only-virtual | real:any, gone\n",
                "--show": "installed\tfirefox-esr\twww-browser, gnome-www-browser (= 1)\ndeinstall\tgdb\t\n",
                "policy": "".join(f"{n}:\n  Installed: (none)\n  Candidate: {v}\n" for n, v in (("gcc", "4"), ("g++", "4"), ("gdb", "1"), ("only-virtual", "(none)"), ("real", "1")))}
        with mock.patch.object(debian, "ask", lambda _p, job, *_a: said[job]):
            self.assertEqual(debian.wants("x"), ["gcc", "gdb", "real"])
        said["show"] = "Package: x\n"
        with mock.patch.object(debian, "ask", lambda _p, job, *_a: said[job]):
            self.assertEqual(debian.wants("x"), [])

    def attempt(self, job, plans, wants=()):
        did = []
        with mock.patch.multiple(debian, plan=lambda job, *names: plans.get((job, *(n for n in names if not n.startswith("-o"))), (0, set(), set(), "")),
                                 wants=lambda _n: list(wants), act=lambda *a: did.append(a) or (0, ""), ask=lambda *a: did.append(a[1:])):
            debian.attempt(job, "ide", {"plasma"})
        return did

    def test_helpers_come_and_go(self):
        alone, both = (0, {"ide", "lib"}, set(), ""), (0, {"ide", "lib", "gcc"}, set(), "")
        self.assertEqual(self.attempt("install", {("install", "ide"): alone, ("install", "ide", "gcc"): both}, ["gcc"]), [("install", "ide", "gcc"), ("auto", "--", "gcc")])
        for bad in ((100, set(), set(), ""), (0, {"ide", "gcc"}, {"plasma"}, "")):  # then the app comes without them
            self.assertEqual(self.attempt("install", {("install", "ide"): alone, ("install", "ide", "gcc"): bad}, ["gcc"]), [("install", "ide")])
        plans = {("remove", "ide"): (0, set(), {"ide"}, ""), ("remove", "--auto-remove", "ide"): (0, set(), {"ide", "lib:amd64", "gcc", "old", "plasma"}, ""),
                 ("autoremove",): (0, set(), {"old"}, ""), ("remove", "ide", "gcc", "lib"): (0, set(), {"ide", "gcc", "lib"}, "")}
        self.assertEqual(self.attempt("remove", plans), [("remove", "ide", "gcc", "lib")])
        plans["remove", "ide", "gcc", "lib"] = (0, set(), {"ide", "gcc", "lib", "other"}, "")
        self.assertEqual(self.attempt("remove", plans), [("remove", "ide")])

    def test_plans(self):
        mine = {"plasma-desktop", "dolphin", "kinfocenter"}
        ok = lambda *a: debian.check(*a, mine)
        ok("install", "gimp", 0, {"gimp", "libgimp"}, set())
        ok("install", "gimp", 0, set(), set())  # already there
        ok("remove", "dolphin", 0, set(), {"dolphin"})
        ok("remove", "gimp", 0, set(), {"gimp", "gimp-extra"})
        for plan in (("install", "x", 100, set(), set()), ("install", "gimp", 0, {"gimp"}, {"plasma-desktop"}), ("install", "g.mp", 0, {"gimp"}, set()),
                     ("remove", "dolphin", 0, set(), {"dolphin", "plasma-desktop"}), ("remove", "a", 0, {"b"}, {"a"})):
            with self.assertRaises(debian.Refused, msg=plan):
                ok(*plan)


class TestFlathub(unittest.TestCase):
    def test_a_download_stands_still(self):
        said, answers = [], [False]
        with mock.patch.multiple(flathub, reachable=lambda: answers[0], say=lambda **what: said.append(what)), mock.patch.object(flathub.Watch, "PATIENCE", .3):
            watch = flathub.Watch()
            watch.start()
            time.sleep(.6)
            watch.moved = time.monotonic()
            time.sleep(.15)
            self.assertEqual(said, [{"waiting": True}, {"waiting": False}])
            answers[0] = True  # a long step on the computer itself is no reason to speak
            time.sleep(.6)
            watch.over.set()
            watch.join()
        self.assertEqual(len(said), 2)

    def test_offline(self):
        """Flatpak says "nothing to update" and "no such app" without a network. The store must not pass that on."""
        home = mock.Mock()
        home.list_installed_refs_for_update.return_value = []
        home.list_installed_refs.return_value = ["app"]
        for answers, job, key in ((True, "updates", "done"), (False, "updates", "offline"), (False, "update", "offline"), (True, "update", "done"), (False, "about", "offline"), (True, "about", "error")):
            home.fetch_remote_ref_sync.side_effect = OSError("No such ref")
            said = {}
            with mock.patch.multiple(flathub, connect=lambda _s: home, run=lambda *_a: 0, reachable=lambda: answers, say=lambda **what: said.update(what)), \
                    mock.patch.object(flathub.signal, "signal"):
                flathub.main([job, *(["app/a.b/x86_64/stable"] if job == "about" else [])])
            self.assertIn(key, said, (answers, job))
            self.assertEqual("offline" in said, not answers)

    def test_starting_an_app(self):
        with tempfile.TemporaryDirectory() as folder:
            menu = pathlib.Path(folder) / "exports/share/applications"
            menu.mkdir(parents=True)
            entry, plain = menu / "a.b.desktop", ["/usr/bin/flatpak", "run", "a.b"]
            with mock.patch.object(catalog, "FLATPAK", pathlib.Path(folder)):
                self.assertEqual(flathub.command("a.b"), plain)
                entry.write_text("[Desktop Entry]\nExec=/usr/bin/flatpak run --command=x --file-forwarding a.b --gui @@u %U @@\n")
                self.assertEqual(flathub.command("a.b"), ["/usr/bin/flatpak", "run", "--command=x", "--file-forwarding", "a.b", "--gui"])
                for bad in ("rm -rf a.b", "/usr/bin/flatpak run other.app", "'"):
                    entry.write_text(f"[Desktop Entry]\nExec={bad}\n")
                    self.assertEqual(flathub.command("a.b"), plain)
            count = pathlib.Path(folder) / "count"
            for script, why, times in (("exit 0", "", 1), ("sleep 5", "", 1), ("exit 3", "It ended right after the start.", 1), ("echo error: no runtime >&2; exit 1", "no runtime", 1),
                                       ("echo error: invalid merge-dirs >&2; exit 1", "invalid merge-dirs", 4)):
                count.write_text("")
                with mock.patch.object(flathub, "command", lambda _n: ["/bin/sh", "-c", f"echo >> {count}; {script}"]):
                    self.assertEqual((flathub.launch("a.b", 1), len(count.read_text())), (why, times), script)

    def test_an_app_that_talks_a_lot(self):
        """What it says must not pile up in memory, and it must be able to go on when the store is gone."""
        with tempfile.TemporaryDirectory() as folder:
            done = pathlib.Path(folder) / "done"
            script = f"sleep 1; head -c 3000000 /dev/zero >&2; echo still here >&2 && echo $$ > {done}; sleep 2"
            files, make = [], tempfile.TemporaryFile
            with mock.patch.object(flathub, "command", lambda _n: ["/bin/sh", "-c", script]), \
                    mock.patch.object(flathub.tempfile, "TemporaryFile", lambda: files.append(make()) or files[-1]):
                self.assertEqual(flathub.launch("a.b", .2), "")
                self.assertTrue(files[0].closed)
                until = time.time() + 10
                while not (done.exists() and done.read_text()) and time.time() < until:
                    time.sleep(.05)
            self.assertTrue(done.exists())
        limited = subprocess.run(flathub.READER, input=b"x" * 3000000, capture_output=True).stdout
        self.assertEqual(len(limited), 65536)

    def test_removing_an_open_app(self):
        opened, said = [True], []
        with mock.patch.multiple(flathub, connect=lambda _s: mock.MagicMock(), run=lambda *_a: 1, running=lambda _n: opened[0], close=lambda n: opened.__setitem__(0, False),
                                 say=lambda **what: said.append(what)), mock.patch.object(flathub.signal, "signal"):
            self.assertEqual(flathub.main(["remove", "app/a.b/x86_64/stable"]), 1)
            self.assertTrue(said[-1]["open"] and opened[0])
            self.assertEqual(flathub.main(["remove", "--close", "app/a.b/x86_64/stable"]), 0)
        self.assertEqual((said[-1], opened), ({"done": True}, [False]))

    def test_refs(self):
        for ref in ("app/org.gimp.GIMP/x86_64/stable", "runtime/org.freedesktop.Platform.VulkanLayer.MangoHud/x86_64/26.08"):
            self.assertTrue(flathub.REF.fullmatch(ref), ref)
        for ref in ("app/../x", "runtime/org.kde.Platform/x86_64/6.9", "--x", "app/a.b/x86_64/stable\n", "app/a.b/aarch64/stable", "app/a.b/x86_64/../../x"):
            self.assertFalse(flathub.REF.fullmatch(ref), ref)

    def test_ratings(self):
        stars = lambda *n: {"star0": 0, **{f"star{i}": c for i, c in enumerate(n, 1)}, "total": sum(n)}
        self.assertEqual(ratings.means({"org.videolan.VLC": stars(1, 0, 0, 0, 9), "org.videolan.vlc.desktop": stars(12, 0, 0, 0, 0), "a.Few": stars(0, 0, 0, 0, 9),
                                        "a.Bad": {"star1": "99"}, "a.Less": stars(-5, 0, 0, 0, 99), "a.List": []}), {"org.videolan.vlc": [1.0, 12]})
        for damaged in ([], None, "x"):
            self.assertEqual(ratings.means(damaged), {})
        self.assertEqual(ratings.read(), {})

    def test_permissions(self):
        say = lambda text: {words: broad for broad, words in flathub.permissions(text)}
        self.assertEqual(say("[Application]\nname=x\n"), {"Has no special access": False})
        self.assertEqual(say("[Context]\nshared=network;ipc;\nfilesystems=xdg-music:ro;!home;xdg-run/pipewire-0;\n"),
                         {"Can use some of your folders: music": False, "Can use the network": False})
        broad = say("[Context]\nsockets=x11;\ndevices=all;\nfilesystems=host;\n[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n")
        self.assertEqual(set(broad.values()), {True})
        self.assertEqual(len(broad), 4)
        self.assertIn("Can read all your files", say("[Context]\nfilesystems=host:ro;\n"))


if __name__ == "__main__":
    unittest.main()
