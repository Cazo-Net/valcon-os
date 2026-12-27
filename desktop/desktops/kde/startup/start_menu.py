#!/usr/bin/env python3
"""Draw the start menu, a theme for GRUB and the first thing Valcon shows.

Normally nobody sees the menu itself. GRUB only shows the mark, in the place where the boot
screen shows it too. The picture names no key for the menu, because GRUB has read the keys when it
appears. GRUB's letters are coarse, and with Secure Boot it even falls back to its built-in thin
ones, so each entry that is known beforehand has its text as part of its icon. When an installed
system has an entry that nobody knows, /etc/grub.d/45_valcon lets GRUB write all of them.

usage: start_menu.py LOGO_SVG INSTALLED_DIR LIVE_DIR
"""
import io
import pathlib
import subprocess
import sys
import tempfile
import tomllib

import numpy as np
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageDraw

import scene
from pictures import HERE, INK, LETTERS, font, levels, ramp
from drawing import falcon_color, mix   # pictures knows where it is

LOOKS = {path.stem: tomllib.loads(path.read_text()) for path in sorted((HERE.parent / "themes").glob("*.toml"))}
THEMES = {slug: falcon_color(look) for slug, look in LOOKS.items()}
PLUME = LOOKS["plume"]["ui"]        # The menu has the colors of this theme.
SCENE = scene.Scene(sys.argv[1])
QUIET, ACCENT = PLUME["muted"], PLUME["accent"]
LINE, CHOSEN = mix(PLUME["window"], PLUME["text"], .2), PLUME["button"]
ROW, WIDTH, GAP, ROWS = 62, 556, 4, 8
EDGE, ROUND = 14, 11           # what GRUB does not stretch of the chosen row, and how round it is
WORDS = 410                   # of the icon with words. GRUB wants room for a few letters beside it.
SIZES = {"virtual": (1280, 800), "screen": (1920, 1080)}  # bootloader/config.cfg says which is for what

# Icons on a grid of 24 lines
ICONS = {
    "start": "M7 4.5v15l12-7.5z",
    "install": "M12 3v11M7.5 10l4.5 4.5 4.5-4.5M4 16v4h16v-4",
    "login": "M12 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM5 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1",
    "console": "M4 6l6 6-6 6M12 18h8",
    "nothing": "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
    "screen": "M4 5h16v11H4zM8 20h8M12 16v4M15 8l-6 5",
    "firmware": "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
    "older": "M4 10h11a5 5 0 0 1 0 10H9M8 5.5L3.5 10 8 14.5",
    "off": "M12 3v9M7 6.2a8 8 0 1 0 10 0",
    "undo": "M4 10h11a5 5 0 0 1 0 10H9M8 5.5L3.5 10 8 14.5",
    "windows": "M4 5h7v6H4zM13 5h7v6h-7zM4 13h7v6H4zM13 13h7v6h-7z",
    "os": "M4 5h16v11H4zM8 20h8M12 16v4",
    "list": "M4 6h16M4 12h16M4 18h10",
    "up": "M12 20V4M5.5 10.5L12 4l6.5 6.5",      # on the keys. The font has no arrows.
    "down": "M12 4v16M5.5 13.5L12 20l6.5-6.5",
}
LIVE = {
    "start": ("Start Valcon OS", "Nothing on this computer changes"),
    "install": ("Install Valcon OS", "On a disk of this computer"),
    "login": ("Login screen", "Start with a login instead of the desktop"),
    "console": ("Start messages", "Everything as text, also on a serial port"),
    "nothing": ("Keep nothing", "Start without the storage of this USB stick"),
    "screen": ("If the screen stays black", "Start without a graphics driver"),
    "older": ("Older Linux", "For a computer where the newest one fails"),
    "firmware": ("Firmware settings", "Start order, Secure Boot and more"),
    "off": ("Power off", "Turn this computer off"),
}
# What an installed system can start, by the first of GRUB's classes.
KNOWN = {
    "valcon": ("start", "Valcon OS", "Start this computer"),
    "screen": ("screen", "If the screen stays black", "Start without a graphics driver"),
    "advanced": ("list", "Advanced options for Valcon OS", "An older kernel, or start messages"),
    "undo": ("undo", "Undo an update", "Go back to the system before it"),
    "windows": ("windows", "Windows", "The other system on this computer"),
    "firmware": ("firmware", "UEFI firmware settings", "Start order, Secure Boot and more"),
}
INSTALLED = {"valcon": "start", "advanced": "list"} | {name: name for name in ("undo", "screen", "windows", "os", "firmware")}  # where GRUB writes the text


def icon(name, color=INK, size=24):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}"><path d="{ICONS[name]}" fill="none" '
           f'stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return Image.open(io.BytesIO(subprocess.run(["rsvg-convert"], input=svg.encode(), capture_output=True, check=True).stdout))


def write(picture, words, x, y, color, size, weight):
    """Write on a picture, with the start of the base line at x and y."""
    mask = Image.new("L", (4 * picture.width, 4 * picture.height))
    ImageDraw.Draw(mask).text((4 * x, 4 * y), words, 255, font(size, weight), anchor="ls")
    ink = Image.new("RGBA", picture.size, color)
    ink.putalpha(mask.resize(picture.size, Image.LANCZOS))
    picture.alpha_composite(ink)


def entry(sign, title, explanation):
    picture = Image.new("RGBA", (WORDS, ROW))
    picture.alpha_composite(icon(sign), (25 - EDGE, 19))
    write(picture, title, 70 - EDGE, 28, INK, 19, 500)
    write(picture, explanation, 70 - EDGE, 47, QUIET, 13, 400)
    return picture


def installed_entry(slug):
    picture = Image.new("RGBA", (70 - EDGE, 24))
    picture.alpha_composite(icon(INSTALLED[slug]), (25 - EDGE, 0))
    return picture


def chosen_row():
    """The row the arrow keys are on: a card like those of Valcon's windows."""
    w, h = 4 * WIDTH, 4 * ROW
    big = Image.new("RGB", (w, h))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w - 1, h - 1), 4 * ROUND, CHOSEN, LINE, 4)
    return big.resize((WIDTH, ROW), Image.LANCZOS)


def keys(*hints):
    """What keys do: some keys in frames, and a word."""
    picture, x = Image.new("RGBA", (460, 28)), 0
    for names, does in hints:
        for key in names:
            w = 28 if key in ICONS else round(font(12, 500).getlength(key) / 4) + 16
            frame = Image.new("RGBA", (4 * w, 4 * 24))
            ImageDraw.Draw(frame).rounded_rectangle((2, 2, 4 * w - 3, 4 * 24 - 3), 4 * 6, None, LINE, 4)
            picture.alpha_composite(frame.resize((w, 24), Image.LANCZOS), (x, 2))
            if key in ICONS:
                picture.alpha_composite(icon(key, QUIET, 14), (x + 7, 7))
            else:
                write(picture, key, x + 8, 18, QUIET, 12, 500)
            x += w + 8
        write(picture, does, x, 18, QUIET, 13, 400)
        x += round(font(13, 400).getlength(does) / 4) + 24
    return picture.crop((0, 0, x - 24, 28))


def colored(light, accent):
    return Image.fromarray((ramp(accent)[levels(light)] * 255).round().astype(np.uint8))


def first_picture(size, accent):
    """The falcon at rest, where the boot screen shows it."""
    picture = Image.new("RGB", size)
    x, y = (size[0] - scene.WIDTH) // 2, (size[1] - scene.HEIGHT) // 2
    picture.paste(colored(SCENE.light(0), accent), (x, y))
    return picture.quantize(255)


def falcon():
    """The mark, beside the menu."""
    picture, mark = Image.new("RGB", (576, 429), "black"), colored(SCENE.mark, THEMES["plume"])
    x, y = (picture.width - mark.width) // 2, picture.height // 2 - scene.MARK_Y
    picture.paste(mark, (x, y))
    return picture


def theme(words, folder=""):
    """GRUB's description of the menu: whether icons say the words, and where the other pictures are."""
    # GRUB's own words then have the color of their background.
    ink, chosen, width, height, space = ("#000000", CHOSEN, WORDS, ROW, 10) if words else (INK, INK, 70 - EDGE, 24, 0)
    # Entries that GRUB writes can be long, such as those of the systems before an update.
    falcon, left = (27, "53%") if words else (24, "48%")
    return f"""# Drawn by startup/start_menu.py
title-text: ""
desktop-color: "#000000"
terminal-font: "Unifont Regular 16"
terminal-left: "0"
terminal-top: "0"
terminal-width: "100%"
terminal-height: "100%"
terminal-border: "0"

+ image {{
	left = {falcon}%-288
	top = 50%-214
	file = "{folder}falcon.png"
}}
+ boot_menu {{
	left = {left}
	top = 50%-{ROWS * (ROW + GAP) // 2}
	width = {WIDTH if words else "50%"}
	height = {ROWS * (ROW + GAP)}
	item_height = {ROW}
	item_spacing = {GAP}
	item_padding = 0
	icon_width = {width}
	icon_height = {height}
	item_icon_space = {space}
	item_font = "Hanken Medium Regular 20"
	item_color = "{ink}"
	selected_item_color = "{chosen}"
	selected_item_pixmap_style = "{folder}chosen_*.png"
	scrollbar = true
	scrollbar_slice = "center"
	scrollbar_width = 4
	scrollbar_left_pad = 10
	scrollbar_frame = "{folder}track_*.png"
	scrollbar_thumb = "{folder}thumb_*.png"
}}
+ image {{
	left = {left}
	top = 50%+{ROWS * (ROW + GAP) // 2 + 26}
	file = "{folder}keys.png"
}}
# Only when the menu waits: on a computer with a second system. The line is full when it starts.
+ progress_bar {{
	id = "__timeout__"
	left = {left}
	top = 50%+{ROWS * (ROW + GAP) // 2 - 2}
	width = {WIDTH if words else "50%"}
	bar_style = "{folder}wait_*.png"
	highlight_style = "{folder}waited_*.png"
}}
"""


def main():
    pictures = {"falcon": falcon(), "keys": keys((("up", "down"), "Choose"), (("Enter",), "Start"), (("E",), "Edit"))}
    row = chosen_row()
    pictures |= {"chosen_w": row.crop((0, 0, EDGE, ROW)), "chosen_c": row.crop((EDGE, 0, 2 * EDGE, ROW)),
                 "chosen_e": row.crop((WIDTH - EDGE, 0, WIDTH, ROW))}
    pictures |= {name: Image.new("RGB", (4, 4), color) for name, color in (("track_c", PLUME["view"]), ("thumb_c", QUIET))}
    for name, color in (("wait_c", LINE), ("waited_c", ACCENT)):    # GRUB makes no bar lower than 28 pixels
        pictures[name] = Image.new("RGB", (4, 28))
        pictures[name].paste(color, (0, 13, 4, 15))
    live = {kind: first_picture(size, THEMES["plume"]) for kind, size in SIZES.items()}
    live |= {f"icons/{slug}": entry(slug, *words) for slug, words in LIVE.items()}
    installed = {f"{kind}-{slug}": first_picture(size, accent) for kind, size in SIZES.items() for slug, accent in THEMES.items()}
    installed |= {f"icons/{slug}": installed_entry(slug) for slug in INSTALLED}
    installed |= {f"names/icons/{slug}": entry(*words) for slug, words in KNOWN.items()}

    with tempfile.NamedTemporaryFile(suffix=".ttf") as medium:
        instantiateVariableFont(TTFont(LETTERS), {"wght": 500}).save(medium.name)
        for folder, own in ((pathlib.Path(sys.argv[2]), installed), (pathlib.Path(sys.argv[3]), live)):
            for file, picture in (pictures | own).items():
                (folder / file).parent.mkdir(parents=True, exist_ok=True)
                picture.save(folder / f"{file}.png", optimize=True)
            (folder / "theme.txt").write_text(theme(own is live))
            subprocess.run(["grub-mkfont", "-n", "Hanken Medium", "-s", "20", "-r", "0x20-0x7E,0xA0-0x17F,0x2013-0x2026",
                            "-o", folder / "hanken-20.pf2", medium.name], check=True)
    (pathlib.Path(sys.argv[2]) / "names/theme.txt").write_text(theme(True, "../"))


if __name__ == "__main__":
    main()
