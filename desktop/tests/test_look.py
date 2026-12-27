#!/usr/bin/env python3
"""Check that the parts of the desktop's look agree with each other: python3 test_look.py

Reads the source files only. It needs no screen, no Plasma and no other packages.
"""
import ast
import json
import pathlib
import re
import tomllib
import unittest

DESKTOP = pathlib.Path(__file__).resolve().parents[1]
KDE = DESKTOP / "desktops/kde"
SHARE = KDE / "includes/usr/share"
WIDGETS = SHARE / "plasma/plasmoids"
MODULE = next((KDE / "includes/usr/lib").glob("*/qt6/qml/com/cazonet/valcon"))
TOOL = (KDE / "includes/usr/bin/valcon-desktop").read_text()
THEMES = {path.stem: tomllib.loads(path.read_text()) for path in sorted((KDE / "themes").glob("*.toml"))}
DEFAULT = re.search(r'^DEFAULT = "(\w+)"', TOOL, re.M)[1]


def brightness(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= .04045 else ((p + .055) / 1.055) ** 2.4 for p in parts)
    return .2126 * red + .7152 * green + .0722 * blue


def contrast(a, b):
    """How well a color can be read on another, from 1 to 21, as the web's rules measure it."""
    dark, bright = sorted((brightness(a), brightness(b)))
    return (bright + .05) / (dark + .05)


def files(pattern):
    return [path for path in DESKTOP.rglob(pattern) if not {"tests", "downloads"} & set(path.parts)]


class Themes(unittest.TestCase):
    def test_every_theme_has_all_colors(self):
        for name, theme in THEMES.items():
            for group, keys in (("ui", ("window", "view", "button", "text", "muted", "accent", "on_accent")),
                                ("ansi", ("red", "green", "yellow", "blue", "magenta", "cyan"))):
                for key in keys:
                    self.assertRegex(theme[group].get(key, "none"), "^#[0-9A-F]{6}$", f"{name}: {group}.{key}")
            self.assertRegex(theme["ui"].get("mark", "#000000"), "^#[0-9A-F]{6}$", name)
            self.assertEqual(theme["dark"], brightness(theme["ui"]["window"]) < .18, name)
            self.assertTrue(theme["name"] and theme["description"] and theme["wallpaper"]["name"], name)

    def test_text_can_be_read(self):
        for name, theme in THEMES.items():
            ui = theme["ui"]
            for text, ground, least in (("text", "window", 7), ("text", "view", 7), ("text", "button", 7),
                                        ("muted", "window", 4.5), ("muted", "view", 4.5), ("on_accent", "accent", 4.5)):
                with self.subTest(theme=name, text=text, ground=ground):
                    self.assertGreaterEqual(round(contrast(ui[text], ui[ground]), 2), least)

    def test_quiet_text_can_be_read(self):
        """The small words of Valcon's apps. The apps mix their color themselves, so the shares come from there."""
        source = (KDE / "includes/usr/lib/valcon/surface.py").read_text()
        dark, light = map(float, re.search(r"self\.quiet = mix\(self\.window, self\.text, ([\d.]+) if self\.dark else ([\d.]+)\)", source).groups())
        for name, theme in THEMES.items():
            ui, share = theme["ui"], dark if theme["dark"] else light
            pairs = [[int(ui[k][i:i + 2], 16) for i in (1, 3, 5)] for k in ("window", "text")]
            quiet = "#" + "".join(f"{round(a + (b - a) * share):02X}" for a, b in zip(*pairs))
            for ground in ("window", "view"):
                with self.subTest(theme=name, ground=ground):
                    self.assertGreaterEqual(round(contrast(quiet, ui[ground]), 2), 4.5)

    def test_new_users_and_the_login_start_with_the_default_theme(self):
        self.assertIn(DEFAULT, THEMES)
        scheme = "Valcon" + THEMES[DEFAULT]["name"]
        system = (KDE / "includes/etc/xdg/kdeglobals").read_text()
        self.assertIn(f"ColorScheme={scheme}\n", system)
        self.assertIn(f"LookAndFeelPackage=com.cazonet.valcon.{DEFAULT}\n", system)


class Bar(unittest.TestCase):
    layout = (SHARE / "plasma/layout-templates/com.cazonet.valcon.bar/contents/layout.js").read_text()
    pieces = ast.literal_eval(re.search(r"^PIECES = (.*)", TOOL, re.M)[1])

    def test_every_part_counts_the_same_pieces(self):
        made = [part.split(";")[0] for part in re.split(r'(?=\bpiece\(")', self.layout)[1:]]
        self.assertEqual(len(made), len(self.pieces))
        # Each piece has one widget by which valcon-desktop finds it.
        for name in self.pieces:
            self.assertEqual(self.layout.count(f'"com.cazonet.valcon.{name}"'), 1, name)
        # The loading screen waits for this many bars at the first login.
        loading = (KDE / "startup/loading.c").read_text()
        self.assertEqual(int(re.search(r"if \(!file\)\s+return (\d+);", loading)[1]), len(self.pieces))

    def test_its_widgets_are_there(self):
        there = {json.loads(path.read_text())["KPlugin"]["Id"] for path in files("metadata.json") if "plasmoids" in path.parts}
        there |= {"com.cazonet.valcon.clock"}     # made from Plasma's clock, see the hooks
        for name in re.findall(r'addWidget\("(com\.cazonet\.[\w.]+)"\)', self.layout):
            self.assertIn(name, there)


class Qml(unittest.TestCase):
    """A type or a property that is gone leaves a whole widget empty, and only the journal says so."""

    # What every item has, besides its handlers, its attached properties and what is its own
    ITEM = {"id", "x", "y", "z", "width", "height", "implicitWidth", "implicitHeight", "anchors", "visible", "enabled", "opacity",
            "scale", "rotation", "clip", "focus", "parent", "layer", "states", "transitions", "transform", "transformOrigin", "smooth"}
    MOUSE = {"hoverEnabled", "acceptedButtons", "cursorShape", "activeFocusOnTab", "containmentMask"}
    types = dict(re.findall(r"^(\w+) 1\.0 (\S+)$", (MODULE / "qmldir").read_text(), re.M))
    system = (KDE / "system/system.cpp").read_text()

    @staticmethod
    def plain(path):
        """The text of a file without comments and without what stands in quotes."""
        return re.sub(r'"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/',
                      lambda m: '""' if m[0][0] in '"`' else "", path.read_text(), flags=re.S)

    @staticmethod
    def given(text, start):
        """The names that are set directly in the braces that open at this place."""
        depth, own = 0, ""
        for sign in text[start:]:
            depth -= sign in "}])"
            if depth == 1 and sign not in "}])":
                own += sign
            depth += sign in "{[("
            if not depth:
                break
        # "readonly property int name: 5" is new here, "name: 5" belongs to the type
        return {name for name in re.findall(r"(?:^|[{;])\s*([a-z]\w*)\s*(?=[:{])", own[1:], re.M) if not re.match("on[A-Z]", name)}

    def test_the_module_is_complete(self):
        self.assertEqual(set(self.types.values()), {path.name for path in MODULE.iterdir()} - {"qmldir"})

    def test_types_and_properties_exist(self):
        own = {}
        for name, file in self.types.items():
            text = self.plain(MODULE / file)
            own[name] = set(re.findall(r"\bproperty\s+(?:alias|\w+)\s+(\w+)", text)) | set(re.findall(r"^function (\w+)", text, re.M)) | self.ITEM
            if "\nMouseArea {" in text:
                own[name] |= self.MOUSE
        shell = self.system[self.system.index("class Shell"):self.system.index("class Line")]
        shell = set(re.findall(r"Q_PROPERTY\(\w+ \*?(\w+)|\b(\w+)\([^()]*\)\s*(?:const\s*)?(?:\{|$)", shell, re.M))
        shell = {name for pair in shell for name in pair if name}
        registered = set(re.findall(r"qmlRegister\w+<\w+>\(uri, 1, 0, \"(\w+)\"", self.system))
        seen = 0
        for path in files("*.qml"):
            text, where = self.plain(path), str(path.relative_to(DESKTOP))
            for name in re.findall(r"\bValcon\.([A-Z]\w*)", text):
                self.assertIn(name, self.types, where)
            for name in re.findall(r"\bSystem\.([A-Z]\w*)", text):
                self.assertIn(name, registered, where)
            for name in re.findall(r"\bSystem\.Shell\.(\w+)", text):
                self.assertIn(name, shell, where)
            for name in re.findall(r"\bValcon\.Apps\.(\w+)", text):
                self.assertIn(name, own["Apps"], where)
            for found in re.finditer(r"\bValcon\.([A-Z]\w*)\s*(?=\{)", text):
                seen += 1
                self.assertLessEqual(self.given(text, found.end()), own[found[1]], f"{where}: Valcon.{found[1]}")
        self.assertGreater(seen, 10)

    def test_line_icons_exist(self):
        lines = {path.name.split(".")[0] for path in (SHARE / "valcon/lines").glob("*.svg")} | {"falcon"}     # prepare.sh makes it
        for path in files("*.qml"):
            for name in re.findall(r'\bline: "([\w-]+)"', path.read_text()):
                self.assertTrue(name in lines, f"{name} in {path.relative_to(DESKTOP)}")


class Fonts(unittest.TestCase):
    """A font that is missing is silently replaced by another."""

    # Those that come from Debian
    PACKAGES = {"Inter": "fonts-inter", "JetBrains Mono": "fonts-jetbrains-mono"}

    def test_every_named_font_is_there(self):
        made = {node.args[0].value for node in ast.walk(ast.parse((KDE / "fonts/generate.py").read_text()))
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "cut"}
        packages = (DESKTOP / "common/packages.list").read_text().split()
        there = made | {name for name, package in self.PACKAGES.items() if package in packages}
        self.assertEqual(len(there), len(made) + len(self.PACKAGES))
        named = {}
        for pattern, ways in (("*.qml", (r'family: "([^"]+)"',)),
                              ("kdeglobals", (r"(?mi)^\w*(?:font|fixed)=([^,\n]+)",)),
                              ("theme.conf", (r"(?mi)^\w*font=([^,\n]+)",)),
                              ("*.cpp", (r'QFont\w*\(QStringLiteral\("([^"]+)"\)', r'setFamil\w+\(\{?(?:QStringLiteral\()?u?"([^"]+)"')),
                              ("*.py", (r'QFont\(\[?"([^"]+)"',)), ("window", (r'QFont\(\[?"([^"]+)"', r'font-family: "([^"]+)"'))):
            for path in files(pattern):
                for way in ways:
                    for name in re.findall(way, path.read_text()):
                        named.setdefault(name, []).append(str(path.relative_to(DESKTOP)))
        self.assertIn("Hanken Valcon", named)
        named.pop("monospace", None)     # whichever there is
        for name, where in named.items():
            self.assertIn(name, there, where)


if __name__ == "__main__":
    unittest.main()
