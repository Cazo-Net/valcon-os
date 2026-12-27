"""Decide if a program that just opened a window is a game, and start game mode with it if it is.

The window manager calls this for programs that fill the screen, and for those that are games in the menu. It passes the
process number and the app's name, as "1234:org.example.Game". Other programs never get here.
"""
import os
import pathlib
import re
import sys

sys.path[:0] = ["/usr/lib/valcon-apps", "/usr/lib/valcon-gaming"]

import games
import library
from valcon_apps.launch import start_unit

# What games are made with. A video player or a browser has a menu entry, so it was told apart before this is asked.
ENGINES = re.compile(r"/(UnityPlayer|libSDL[23]?-|libSDL[23]\.|libsteam_api|libEOSSDK|libopenal|libfmod|libbass|libglfw|liballegro|libmonosgen|libGameAssembly|GameAssembly)")
STEAM = "app-flatpak-com.valvesoftware.Steam-"
# The folder of a program from Matjon's hub. What started it and the seal around it have this among their words.
HUB = re.compile(r"/valcon-(windows|linux)/apps/([0-9a-f]{24})/")


def read(process, name):
    try:
        return pathlib.Path(f"/proc/{process}/{name}").read_text(errors="replace")
    except OSError:
        return ""


def program(process):
    try:
        return os.readlink(f"/proc/{process}/exe")
    except OSError:
        return ""


def from_the_hub(process):
    """The names in the Start menu of the program from Matjon's hub that this process belongs to. Its window has another name, and its
    file is one inside the seal, so what started it is asked."""
    for _ in range(50):
        if found := HUB.search(read(process, "cmdline")):
            return sorted(path.stem for path in library.MENU.glob(f"valcon-{found[1]}-{found[2]}*.desktop"))
        above = read(process, "stat").rpartition(")")[2].split()  # its own name can have spaces and brackets
        if len(above) < 2 or int(above[1]) <= 1:
            break
        process = int(above[1])
    return []


def is_game(process, app):
    if STEAM in read(process, "cgroup"):
        return False  # Valcon asks Steam itself, which knows it a little earlier
    if not library.entry(app) and (hub := from_the_hub(process)):
        if said := [answer for name in hub if (answer := library.chosen(name)) is not None]:
            return any(said)
        # An AppImage says itself if it is a game. A program for Windows doesn't, and it fills the screen, or it would not be here.
        return hub[0].startswith("valcon-windows-") or library.is_game(library.entry(hub[0]))
    if not library.entry(app):
        app = library.started_by(read(process, "cmdline").partition("\0")[0])
    if app in library.LAUNCHERS:
        return False
    if (chosen := library.chosen(app)) is not None:
        return chosen
    if entry := library.entry(app):
        return library.is_game(entry)
    path = program(process)
    if re.search(r"/(wine|wine64|wine-preloader|wine64-preloader)$", path):
        return True  # it fills the screen, or it would not be here
    if path.startswith(("/usr/", "/app/")) and not path.startswith(("/usr/games/", "/usr/local/")):
        return False  # an installed program that is a game says so in the menu
    return bool(ENGINES.search(read(process, "maps")))


def main(what):
    process, _, app = what.partition(":")
    if games.game_mode() and is_game(int(process), app):
        start_unit("valcon-game", int(process))


if __name__ == "__main__":
    main(sys.argv[1])
