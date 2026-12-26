"""Change how the desktop looks.

The model only picks a setting and a value. Valcon checks both and builds the commands itself.
These commands run outside the sandbox, because they talk to the running desktop, so nothing
here passes on free text except the name of a picture file and values it has checked.
Every change records what was there before, so it can be undone.
"""
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

DESKTOP = "/usr/bin/valcon-desktop"
TERMINAL = "/usr/bin/valcon-terminal"   # only in images with the terminal settings
WALLPAPERS = Path("/usr/share/wallpapers")
PACKAGE = "com.cazonet.valcon."
UNDO_KEEP = 20

THEMES = {"plume": "warm black, the standard one", "dark": "plain black and silver", "light": "white, warm ivory", "arctic": "dark, ice blue",
          "crimson": "dark, red", "forest": "dark, green", "violet": "dark, purple"}
ALIASES = {"white": "light", "bright": "light", "day": "light", "black": "dark", "night": "dark", "amber": "dark",
           "blue": "arctic", "ice": "arctic", "red": "crimson", "green": "forest", "purple": "violet"}
ACCENTS = ("black", "blue", "brown", "coral", "crimson", "cyan", "gold", "gray", "green", "grey", "indigo", "lime",
           "magenta", "maroon", "navy", "olive", "orange", "orchid", "pink", "purple", "red", "salmon", "silver",
           "tan", "teal", "tomato", "turquoise", "violet", "white", "yellow", "hotpink", "skyblue", "seagreen")
HEX = dict(zip(ACCENTS, (
    "#000000", "#0000ff", "#a52a2a", "#ff7f50", "#dc143c", "#00ffff", "#ffd700", "#808080", "#008000", "#808080",
    "#4b0082", "#00ff00", "#ff00ff", "#800000", "#000080", "#808000", "#ffa500", "#da70d6", "#ffc0cb", "#800080",
    "#ff0000", "#fa8072", "#c0c0c0", "#d2b48c", "#008080", "#ff6347", "#40e0d0", "#ee82ee", "#ffffff", "#ffff00",
    "#ff69b4", "#87ceeb", "#2e8b57")))
DOCK = {"bottom": "bottom", "left": "left", "right": "right"}
HIDING = {"never": "none", "none": "none", "always-visible": "none", "show": "none", "always": "autohide", "autohide": "autohide",
          "hide": "autohide", "when-covered": "dodgewindows", "dodgewindows": "dodgewindows"}
ONOFF = {"on": "on", "true": "on", "yes": "on", "off": "off", "false": "off", "no": "off"}
PAGES = {"fonts": "kcm_fonts", "icons": "kcm_icons", "pointer": "kcm_cursortheme", "colors": "kcm_colors",
         "wallpaper": "kcm_wallpaper", "sounds": "kcm_soundtheme", "effects": "kcm_kwin_effects"}
TERMINAL_NAMES = ("colors", "background", "text", "accent", "font", "font-size", "line-spacing", "margin", "opacity",
                  "blur", "cursor", "cursor-blink", "prompt", "greeting", "tab-bar", "tab-position", "scroll-bar")
FONT_KEYS = (("General", "font"), ("General", "menuFont"), ("General", "toolBarFont"),
             ("General", "smallestReadableFont"), ("WM", "activeFont"))
PICTURES = {".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8",), ".jpeg": (b"\xff\xd8",), ".webp": (b"RIFF",),
            ".bmp": (b"BM",), ".svg": (b"<",)}

WALLPAPER_NOW = ('var d = desktops()[0]; d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"];'
                 ' print(d.readConfig("Image"))')
DOCK_NOW = ('for (const p of panels()) { if (p.widgets("com.cazonet.valcon.tasks").length) '
            '{ print(p.location + " " + p.hiding); } }')

SETTINGS = ("theme", "accent", "wallpaper", "text-size", "dock", "dock-hiding", "tiling", "gaps", "workspaces",
            "settings", "reset", "undo")


def available():
    return os.path.exists(DESKTOP)


def has(word):
    """Whether this image's valcon-desktop has a command. Not every version has the same."""
    try:
        return bool(re.search(rf"valcon-desktop {word}(?![\w-])", Path(DESKTOP).read_text(errors="replace")))
    except OSError:
        return False


def settings():
    found = [s for s in SETTINGS if s not in ("dock", "dock-hiding") or has(s)]
    return tuple(found[:-2] + (["terminal"] if os.path.exists(TERMINAL) else []) + found[-2:])


def describe():
    """What the model may put in value."""
    words = {"theme": ", ".join(f"{n} ({d})" for n, d in THEMES.items()), "accent": "a colour name or #RRGGBB, or default",
             "wallpaper": "a theme name, or the full path of the user's own picture", "text-size": "a number like 12, bigger or smaller",
             "dock": "bottom, left, right (the bar with the apps, the clock and the status icons, also called taskbar or panel)",
             "dock-hiding": "never, always, when-covered (hides that bar; when-covered: only below a window of full size)",
             "tiling": "on, off (snaps windows side by side)", "gaps": "pixels", "workspaces": "1 to 10",
             "settings": "opens a page: " + ", ".join(PAGES)}
    text = " ".join(f"{name}: {words[name]}." for name in settings() if name in words) + " reset, undo: empty."
    if os.path.exists(TERMINAL):
        text += " terminal: a name and a value, such as 'font-size 15', 'opacity 85' or 'cursor bar'."
    return text


def run(command):
    """Run one fixed command on the desktop and return what it printed."""
    try:
        p = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"{Path(command[0]).name} did not run: {e}") from None
    if p.returncode:
        raise ValueError((p.stderr.strip() or p.stdout.strip() or f"{Path(command[0]).name} failed")[-300:])
    return p.stdout.strip()


@dataclass
class Change:
    title: str          # "theme: light"
    commands: list      # argument lists

    @property
    def words(self):
        """The title for people: what the settings call a dock is the bar."""
        return self.title.replace("dock-hiding: ", "hiding the bar: ").replace("dock: ", "place of the bar: ")


class Look:
    def __init__(self, folder, run=run):
        self.file, self.run = Path(folder) / "look-undo.json", run

    # What is there now

    def config(self, file, group, key, default=""):
        return self.run(["kreadconfig6", "--file", file, "--group", group, "--key", key, "--default", default])

    def plasma(self, script):
        return self.run(["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script])

    def terminal_saved(self):
        """What the user has changed in the terminal, as valcon-terminal stores it."""
        path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "valcon/terminal.conf"
        found = {}
        if path.is_file():
            for row in path.read_text(errors="replace").splitlines():
                name, sep, value = row.partition("=")
                if sep and not name.startswith("#"):
                    found[name.lower().replace("_", "-")] = value.strip().strip("'\"")
        return found

    def read(self, name):
        """The current value of one thing a change can touch."""
        if name == "theme":
            return self.config("kdeglobals", "KDE", "LookAndFeelPackage")
        if name == "accent":
            return self.run([DESKTOP, "accent"]) if has("accent") else self.config("kdeglobals", "General", "AccentColor")
        if name == "wallpaper":
            if has("wallpaper"):
                return self.run([DESKTOP, "wallpaper", "current"])
            return unquote(self.plasma(WALLPAPER_NOW).removeprefix("file://")).rstrip("/")
        if name == "text-size":
            parts = self.config("kdeglobals", "General", "font").split(",")
            return parts[1] if len(parts) > 1 else "11"
        if name == "terminal":
            return json.dumps(self.terminal_saved(), sort_keys=True)
        if name in ("dock", "dock-hiding"):
            now = self.plasma(DOCK_NOW).split()
            return now[0 if name == "dock" else 1] if len(now) > 1 else ""
        if name == "tiling":
            return "on" if self.config("kwinrc", "Plugins", "krohnkiteEnabled", "false") == "true" else "off"
        if name == "gaps":
            return self.config("kwinrc", "Script-krohnkite", "screenGapLeft", "0")
        if name == "workspaces":
            return self.run(["qdbus6", "org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager.count"])
        if name.startswith("terminal "):
            return self.terminal_saved().get(name.split()[1], "default")
        raise ValueError(f"nothing is called {name}")

    # How to get to a value

    def commands(self, name, value):
        """The fixed commands that set one thing to a value that was checked or read."""
        if name == "theme":
            if value.startswith(PACKAGE):
                return [[DESKTOP, "theme", value.removeprefix(PACKAGE)]]
            return [["plasma-apply-lookandfeel", "--apply", value]] if value else []
        if name == "accent":
            if has("accent"):
                return [[DESKTOP, "accent", value or "theme"]]
            return self.accent(value)
        if name == "wallpaper":
            command = [DESKTOP, "wallpaper"] if has("wallpaper") else ["plasma-apply-wallpaperimage"]
            return [[*command, value]] if value else []
        if name == "text-size":
            found = []
            for group, key in FONT_KEYS:
                parts = self.config("kdeglobals", group, key).split(",")
                if len(parts) < 2:
                    parts = ["Hanken Valcon", "11", "-1", "5", "400", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "1"]
                parts[1] = str(int(value) - 2 if key == "smallestReadableFont" else int(value))
                found.append(["kwriteconfig6", "--file", "kdeglobals", "--group", group, "--key", key, "--notify", ",".join(parts)])
            # Programs that are already open read their fonts again.
            signal = ["dbus-send", "--session", "--type=signal"]
            return found + [[*signal, "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange", "int32:1", "int32:0"],
                            [*signal, "/KDEPlatformTheme", "org.kde.KDEPlatformTheme.refreshFonts"]]
        if name in ("dock", "dock-hiding", "tiling", "gaps", "workspaces"):
            return [[DESKTOP, name, value]] if value else []
        if name.startswith("terminal "):
            return [[TERMINAL, name.split()[1], value]]
        if name == "terminal":   # everything the user had changed, after a reset took it away
            saved = json.loads(value)
            return [[TERMINAL, "keys", key.removeprefix("key-"), v] if key.startswith("key-") else [TERMINAL, key, v]
                    for key, v in sorted(saved.items(), key=lambda item: item[0] != "colors")]   # colors first: it clears single ones
        raise ValueError(f"nothing is called {name}")

    def accent(self, value):
        """The commands for an accent colour where valcon-desktop has none. An empty value is the theme's own."""
        where = ["kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", "AccentColor"]
        if value and "," not in value:   # KDE saves it as red,green,blue
            value = value if not value.startswith("#") else ",".join(str(int(value[i:i + 2], 16)) for i in (1, 3, 5))
        colour = "#" + "".join(f"{int(n):02x}" for n in value.split(",")[:3]) if value else "transparent"
        return [[*where, value or "--delete"], ["plasma-apply-colorscheme", "--accent-color", colour],
                ["dbus-send", "--session", "--type=signal", "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange",
                 "int32:0", "int32:0"]]

    # What the user asked for

    def plan(self, setting, value):
        """Check a request. Returns the Change to show, or raises ValueError with what is allowed."""
        setting, value = setting.strip().lower(), value.strip()
        word = value.lower().replace(" ", "-")
        if setting not in settings():
            raise ValueError(f"setting is one of: {', '.join(settings())}")
        if setting == "theme":
            name = ALIASES.get(word.removeprefix("valcon-"), word.removeprefix("valcon-"))
            if name not in THEMES:
                raise ValueError(f"the themes are: {', '.join(THEMES)}")
            return Change(f"theme: {name}", self.commands("theme", PACKAGE + name))
        if setting == "accent":
            if word in ("default", "reset", "theme"):
                return Change("accent colour: the theme's own", self.commands("accent", ""))
            colour = word.replace("-", "")
            code = HEX.get(colour, colour)
            if not re.fullmatch(r"#[0-9a-f]{6}", code):
                raise ValueError("give a common colour name, such as pink or teal, or #RRGGBB")
            return Change(f"accent colour: {colour}", self.commands("accent", code))
        if setting == "wallpaper":
            if has("wallpaper") and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", word):
                path = "theme" if word in ("default", "reset") else word   # valcon-desktop knows the names
            else:
                path = self.picture(value)
            return Change(f"wallpaper: {path}", self.commands("wallpaper", path))
        if setting == "text-size":
            if word in ("bigger", "larger", "smaller"):
                number = int(self.read("text-size")) + (-1 if word == "smaller" else 1)
            elif word.isdigit():
                number = int(word)
            else:
                raise ValueError("text-size is a number from 8 to 20, or bigger or smaller")
            number = min(20, max(8, number))
            return Change(f"text size: {number}", self.commands("text-size", str(number)))
        if setting in ("dock", "dock-hiding", "tiling"):
            words = {"dock": DOCK, "dock-hiding": HIDING, "tiling": ONOFF}[setting]
            if word not in words:
                raise ValueError(f"{setting} is one of: {', '.join(words)}")
            return Change(f"{setting}: {words[word]}", self.commands(setting, words[word]))
        if setting in ("gaps", "workspaces"):
            low, high = (0, 48) if setting == "gaps" else (1, 10)
            number = word.removesuffix("px").strip("-")
            if not number.isdigit() or not low <= int(number) <= high:
                raise ValueError(f"{setting} is a number from {low} to {high}")
            return Change(f"{setting}: {int(number)}", self.commands(setting, str(int(number))))
        if setting == "terminal":
            name, _, rest = value.partition(" ")
            rest = rest.strip()
            if name not in TERMINAL_NAMES or not re.fullmatch(r"#?[\w.+][\w .+-]{0,59}", rest):
                raise ValueError("for terminal give a name and a value, such as 'font-size 15'. Names: " + ", ".join(TERMINAL_NAMES))
            return Change(f"terminal {name}: {rest}", [[TERMINAL, name, rest]])
        if setting == "settings":
            if word not in PAGES:
                raise ValueError(f"the settings pages are: {', '.join(PAGES)}")
            return Change(f"open the {word} settings", [["systemsettings", PAGES[word]]])
        if setting == "reset":   # newer valcon-desktop resets the accent colour itself
            return Change("reset the look to Valcon's own", [[DESKTOP, "reset"], *([] if has("accent") else self.accent(""))])
        change = self.last()
        if not change:
            raise ValueError("there is nothing to undo")
        return Change(f"undo: {change['title']}", self.back(change["before"]))

    @staticmethod
    def picture(value):
        """A wallpaper by name, or the user's own picture file."""
        word = value.strip().lower().replace(" ", "").removeprefix("valcon").strip("-")
        installed = {p.name.removeprefix("Valcon").lower(): p for p in WALLPAPERS.glob("*") if p.is_dir()}
        found = installed.get(ALIASES.get(word, word))
        if found:
            return str(found.resolve())    # the name of an older picture is a link to a new one
        path = Path(value.strip().strip("'\"")).expanduser()
        if not path.is_absolute():
            path = Path.home() / path
        path = path.resolve()
        names = sorted(name for name, p in installed.items() if not p.is_symlink())
        starts = PICTURES.get(path.suffix.lower())
        if not path.is_file():
            raise ValueError(f"there is no picture {path}. Ask the user for its full path. Built in: {', '.join(names)}")
        with open(path, "rb") as f:
            head = f.read(64).lstrip()
        if not starts or not head.startswith(starts) or any(ord(c) < 32 for c in str(path)):
            raise ValueError(f"{path.name} is not a PNG, JPEG, WebP, BMP or SVG picture")
        return str(path)

    # Doing it, and undoing it

    @staticmethod
    def touched(title):
        """The things a change can alter, so that they can be put back."""
        kind = title.split(":")[0]
        if kind.startswith("terminal "):
            return [kind]
        if kind.startswith("reset "):
            return [name for name in ("theme", "accent", "wallpaper", "tiling", "gaps", "workspaces", "dock", "dock-hiding",
                                      "terminal") if name in settings()]
        return {"theme": ["theme", "wallpaper"], "accent colour": ["accent"], "text size": ["text-size"]}.get(
            kind, [kind] if kind in settings() else [])

    def history(self):
        try:
            changes = json.loads(self.file.read_text())
        except (OSError, ValueError):
            return []
        for change in changes:
            change["before"].pop("bar-hiding", None)   # from the time when there was a bar at the top too
        return [change for change in changes if change["before"]]

    def last(self):
        return (self.history() or [None])[-1]

    def keep(self, history):
        self.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        part = self.file.with_suffix(".new")
        part.write_text(json.dumps(history[-UNDO_KEEP:]))
        part.replace(self.file)

    def back(self, before):
        order = ("theme", "accent", "wallpaper", "terminal")   # a theme brings its own wallpaper, so it goes first
        return [c for name in sorted(before, key=lambda n: order.index(n) if n in order else len(order))
                for c in self.commands(name, before[name])]

    def undo_last(self, commands):
        """Put the newest change back, without letting one failing command block the older ones."""
        history = self.history()
        last = history.pop()
        before = {name: self.read(name) for name in last["before"]}
        failed = None
        for command in commands:
            try:
                self.run(command)
            except ValueError as e:   # go on, so that the rest still comes back
                failed = e
        came_back = failed and any(self.read(name) != value for name, value in before.items())
        if failed and not came_back and not last.get("failed"):   # nothing came back: keep it for one more try
            history.append({**last, "failed": True})
        self.keep(history)
        if failed:
            raise ValueError(f"not everything could be put back: {failed}")

    def apply(self, change):
        """Carry out a planned change and remember how to undo it."""
        if change.title.startswith("undo: "):
            self.undo_last(change.commands)
            return
        if change.title.startswith("open the "):
            if not shutil.which(change.commands[0][0]):
                raise ValueError("System Settings is not installed")
            subprocess.Popen(change.commands[0], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return
        before = {name: self.read(name) for name in self.touched(change.title)}
        try:
            for command in change.commands:
                self.run(command)
        finally:   # record it even if a later step failed, so that the first steps can be undone
            after = {name: self.read(name) for name in before}
            changed = {name: value for name, value in before.items() if after[name] != value}
            if changed:
                self.keep([*self.history(), {"title": change.title, "before": changed}])
