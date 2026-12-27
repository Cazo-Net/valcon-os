"""Start a program that needs all the speed this computer has, such as a game."""
import contextlib
import os
import pathlib
import shutil
import subprocess

DEVICES = pathlib.Path("/sys/bus/pci/devices")
CALLED_GAMES = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "valcon/games/yes"   # Gaming's library.py writes it
# How the drivers of NVIDIA and of Mesa (AMD, Intel) are told which card draws, as switcheroo-control does it.
CHOOSES_CARD = "__NV_PRIME_RENDER_OFFLOAD", "__GLX_VENDOR_LIBRARY_NAME", "__VK_LAYER_NV_optimus", "DRI_PRIME"
NVIDIA, AMD, INTEL = "0x10de", "0x1002", "0x8086"


def start_unit(name, process):
    """Start a user unit that runs until this process ends."""
    subprocess.run(["systemctl", "--user", "start", "--no-block", f"{name}@{process}.service"])


def is_game(app, game):
    """If a program from the hub is a game: what the user said about it, or else what Valcon found. app: its name in the Start menu."""
    return (CALLED_GAMES / app).exists() or bool(game) and not (CALLED_GAMES.with_name("no") / app).exists()


def game_mode(process, app, game):
    """Start game mode with a program from the hub, if it is a game. It ends with this process. app: its name in the Start menu. game: what Valcon found.
    The window manager notices only a game that fills the screen. With one in a window, the screen would go dark while someone plays with a controller."""
    if is_game(app, game):
        start_unit("valcon-game-check", f"{process}:{app}")


def told(card, what):
    """What Linux says about a graphics card, or nothing."""
    with contextlib.suppress(OSError):
        return (card / what).read_text().strip()
    return ""


def on_the_faster_one():
    """True if the screen's graphics card is the faster one already, as in most desktop computers."""
    cards = [device for device in DEVICES.glob("*") if told(device, "class").startswith("0x03")]
    main = next((card for card in cards if told(card, "boot_vga") == "1"), None)
    if not main:
        return False

    def memory(card):
        return int(told(card, "mem_info_vram_total") or 0)  # only AMD's driver says it

    def slower(card):
        maker = told(card, "vendor")
        # Intel's part in a processor is always on the first bus. AMD's can be anywhere, but has less memory of its own than a card.
        return maker == INTEL and card.name.startswith("0000:00:") or maker == AMD and 0 < memory(card) < memory(main)
    return told(main, "vendor") == NVIDIA or all(slower(card) for card in cards if card != main)


def fastest(*command):
    """The command that runs this on the faster one, if the computer has two graphics cards, as some laptops do."""
    # switcherooctl takes the card that the screen is not on. In a desktop computer, that is the slow one in the processor.
    return ["switcherooctl", "launch", *command] if shutil.which("switcherooctl") and not on_the_faster_one() else [*command]


def faster_card():
    """What tells the graphics drivers to draw on the faster card, for a program behind a seal, which gets nothing of this by itself. Empty if there is
    only one card, or the screen is on the faster one."""
    command = fastest("env", "--null")
    if len(command) == 2:
        return {}
    try:
        told = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=5).stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError):   # the game then starts on the other card
        return {}
    said = dict(line.split("=", 1) for line in told.split("\0") if "=" in line)
    return {name: said[name] for name in CHOOSES_CARD if name in said}
