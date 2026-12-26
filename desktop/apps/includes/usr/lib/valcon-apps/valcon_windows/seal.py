"""The seal around each program for Windows. Such a program sees a small Windows of its own, the folder "Windows" in the user's home, and
the file that was opened. It sees none of the user's other files, programs or passwords, and nobody else's Windows.

What it shares with the rest is said in the README: the screen's X server, the sound, the network and the game controllers.
"""
import contextlib
import ctypes
import errno
import os
import pathlib
import re
import shutil
import socket
import subprocess
import tempfile

import seccomp

HOME = "/home/windows"   # inside, for everyone: the user's own name is none of a program's business
SHARED = f"{HOME}/Files"
FOLDER, FILE = f"{HOME}/app", f"{HOME}/open"
INSIDE, VULKAN = (["/usr/bin/python3", "-I", f"/usr/lib/valcon-apps/valcon_windows/{name}.py"] for name in ("inside", "vulkan"))
ETC = ("alternatives", "fonts", "hosts", "ld.so.cache", "localtime", "nsswitch.conf", "resolv.conf", "services", "ssl/certs", "vulkan")
# Parts of Linux that no program for Windows needs, and where most holes in the kernel were found.
DENIED = """acct add_key bpf delete_module fanotify_init finit_module fsconfig fsmount fsopen fspick init_module io_uring_enter io_uring_register
    io_uring_setup kexec_file_load kexec_load keyctl mount mount_setattr move_mount open_by_handle_at open_tree perf_event_open pivot_root quotactl
    request_key setns swapoff swapon syslog umount2 unshare userfaultfd vhangup""".split()
FAMILIES = (socket.AF_UNIX, socket.AF_INET, socket.AF_INET6, socket.AF_NETLINK)
DOOR = "/run/valcon/door"
LINK = "/usr/lib/valcon-apps/valcon_windows/link.py"
FONTS = "/usr/share/fonts"
INPUT, UDEV = pathlib.Path("/dev/input"), pathlib.Path("/run/udev/data")
NOTE = "/usr/lib/valcon-apps/valcon_windows/container-manager"
# Noto has a font for each script that was ever written, and Wine reads all of them at every start and lists them in every program. These are the
# ones that people still write in every day.
SCRIPTS = set("""Mono Symbols Symbols2 Math Arabic NaskhArabic NastaliqUrdu Hebrew Thai Devanagari Bengali Gurmukhi Gujarati Oriya Tamil Telugu Kannada
    Malayalam Sinhala Armenian Georgian Ethiopic Khmer Lao Myanmar Thaana Tibetan CJK
    KufiArabic Syriac NKo Tifinagh Mongolian Cherokee CanadianAboriginal""".split())
LIBC = ctypes.CDLL(None, use_errno=True)


def kernel_filters():
    """Two open files with the rules for what may be asked of the kernel, in the form that bubblewrap takes."""
    rules = seccomp.SyscallFilter(seccomp.ALLOW)
    rules.add_arch(seccomp.Arch.X32)
    refuse = seccomp.ERRNO(errno.EPERM)
    for name in DENIED:
        rules.add_rule(refuse, name)
    rules.add_rule(seccomp.ERRNO(errno.ENOSYS), "clone3")   # its options can't be read here, and programs then use clone
    new_user = 0x10000000
    rules.add_rule(refuse, "clone", seccomp.Arg(0, seccomp.MASKED_EQ, new_user, new_user))
    # Memory without a name is what programs share with the X server, which can't see it from out there. Mesa finds that out too late, and its windows
    # stay black. When it can't be had at all, everything takes the way without it.
    rules.add_rule(refuse, "shmget", seccomp.Arg(0, seccomp.MASKED_EQ, 0xFFFFFFFF, 0))
    # TIOCSTI and TIOCLINUX type into a terminal. EVIOCSKEYCODE, in its two sizes, turns a controller's button into a key of a keyboard.
    for code in (0x5412, 0x541C, 0x40084504, 0x40284504):
        rules.add_rule(refuse, "ioctl", seccomp.Arg(1, seccomp.MASKED_EQ, 0xFFFFFFFF, code))
    for family in range(max(FAMILIES)):
        if family not in FAMILIES:
            rules.add_rule(seccomp.ERRNO(errno.EAFNOSUPPORT), "socket", seccomp.Arg(0, seccomp.EQ, family))
    rules.add_rule(seccomp.ERRNO(errno.EAFNOSUPPORT), "socket", seccomp.Arg(0, seccomp.GT, max(FAMILIES)))
    # Wine asks the old way of 32-bit Linux for one thing, when it starts a 32-bit program. Nothing else may be asked like that.
    old = seccomp.SyscallFilter(seccomp.ERRNO(errno.ENOSYS))
    old.add_arch(seccomp.Arch.X86)
    old.remove_arch(seccomp.Arch.X86_64)
    old.add_rule(seccomp.ALLOW, "set_thread_area")
    files = []
    for part in (rules, old):
        part.set_attr(seccomp.Attr.ACT_BADARCH, seccomp.ALLOW)   # that is what the other one is for
        files.append(tempfile.TemporaryFile())
        part.export_bpf(files[-1])
        files[-1].seek(0)
    return files


def start(command, **options):
    """Start a command from below with all of the seal.

    bubblewrap gets no environment either: it stays as the first process inside, where the program can read what it was started with.
    """
    at, files = command.index("--"), kernel_filters()
    numbers = [file.fileno() for file in files]
    try:
        return subprocess.Popen([*command[:at], *(word for n in numbers for word in ("--add-seccomp-fd", str(n))), *command[at:]],
                                pass_fds=numbers, preexec_fn=close_sockets_and_keys, env={}, **options)
    finally:
        for file in files:
            file.close()


def close_sockets_and_keys():
    """Keep the program from sockets without a file, which no mount can hide, and from keys that this session has in the kernel.

    Landlock does the first, from Linux 6.12 on. This runs between fork and exec, and an error stops the start.
    """
    if LIBC.syscall(250, 1, None) < 0:   # keyctl, KEYCTL_JOIN_SESSION_KEYRING: a new and empty one
        raise OSError(ctypes.get_errno(), "keyring")
    rules = (ctypes.c_uint64 * 3)(0, 0, 1)   # no file rules, no network rules, LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET
    f = LIBC.syscall(444, rules, ctypes.sizeof(rules), 0)
    if f < 0 or LIBC.prctl(38, 1, 0, 0, 0) or LIBC.syscall(446, f, 0):
        raise OSError(ctypes.get_errno(), "Landlock")
    os.close(f)


def needless(name):
    """True for a font that programs for Windows are better off without: a rare script, or small pictures that Wine can't draw, and that end programs made
    with Qt 5."""
    script = re.match(r"Noto(?:Sans|Serif)?([A-Za-z0-9]*)", name)
    return bool(script and script[1] and script[1] not in SCRIPTS)


def fonts():
    """Show a folder with links to the others in place of all fonts. Wine takes every file that it finds there, and no setting changes that."""
    args, seen = ["--ro-bind-try", FONTS, "/fonts", "--tmpfs", FONTS], set()
    for folder, _folders, files in sorted(os.walk(FONTS)):
        for name in sorted(files):
            if name.lower().endswith((".ttf", ".otf", ".ttc")) and name not in seen and not needless(name):   # two folders may have a font of the same name
                seen.add(name)
                args += ["--symlink", f"/fonts/{os.path.relpath(folder, FONTS)}/{name}", f"{FONTS}/{name}"]
    return args if len(args) < 6000 else []   # bubblewrap takes 9000 words


def screen_key():
    """A copy of the X server's key that fits any display number, because a display named by its path has none."""
    try:
        data, at, fields = pathlib.Path(os.environ["XAUTHORITY"]).read_bytes(), 2, []
        for _ in range(4):   # address, number, name, secret
            size = int.from_bytes(data[at:at + 2])
            fields.append(data[at + 2:at + 2 + size])
            at += 2 + size
    except (KeyError, OSError):
        return None
    copy = pathlib.Path(os.environ["XDG_RUNTIME_DIR"]) / "valcon-windows-screen-key"
    new = copy.with_suffix(f".{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "wb") as file:
        file.write(b"\xff\xff" + b"".join(len(part).to_bytes(2) + part for part in (b"", b"", *fields[2:])))
    new.replace(copy)
    return str(copy)


def controllers():
    """Show the game controllers, but no keyboard and no mouse.

    Of what is in this folder, Linux lets the user open the controllers alone. So a program can be shown all of it, and a controller works too that is
    connected later, or that fell asleep and comes back. A user who can open anything else there, as the group "input" can, would lend a program all that
    is typed anywhere. For them, it sees the controllers that are there now, and nothing else.

    What Linux tells everyone about new devices doesn't get through the seal. The note is systemd's way to say so. SDL, which Wine asks too, and Godot look
    for it, and then watch the folder themselves.
    """
    def controller(node):
        with contextlib.suppress(OSError):
            number = os.stat(node).st_rdev
            kinds = (UDEV / f"c{os.major(number)}:{os.minor(number)}").read_text(errors="replace").splitlines()
            return "E:ID_INPUT_JOYSTICK=1" in kinds and "E:ID_INPUT_KEYBOARD=1" not in kinds
        return False
    here = {str(node): controller(node) for node in sorted((*INPUT.glob("event*"), *INPUT.glob("js*")))}
    # What js0 and the like tell are sticks and buttons, never what is typed, and everybody may read them.
    more = any(os.access(node, how) for node, yes in here.items() if not yes and "/event" in node for how in (os.R_OK, os.W_OK))
    shown = [node for node, yes in here.items() if yes] if more else [str(INPUT)]
    return ["--symlink", NOTE, "/run/host/container-manager", *(word for path in shown for word in ("--dev-bind-try", path, path))]


def command(support, home, argv, shared=None, files=(), folder=None, changes=None, fixed=False, screen=False, net=None, door=None, card=None):
    """The command that runs argv behind the seal.

    home is this program's own home folder. files are shown alone, or everything in folder is. What the program writes into that folder
    goes to changes, or is forgotten, but never into the user's folder. fixed: it can't write there at all. net is the folder with Microsoft's .NET.
    What it writes to the door is a wish to open a web page. card is what launch.faster_card() says, for a game.
    """
    bwrap = shutil.which("bwrap", path="/usr/bin:/bin")
    if not bwrap:
        raise OSError("bubblewrap is not installed, so this can't be done safely")
    args = [bwrap, "--unshare-user", "--unshare-all", "--disable-userns", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", str(support / "wine"), "/wine", "--ro-bind-try", str(net or "/nowhere"), "/dotnet", "--bind", str(home), HOME, *fonts()]
    for link in ("bin", "sbin", "lib", "lib64"):
        args += ["--symlink", f"usr/{link}", f"/{link}"]
    for name in ETC:
        args += ["--ro-bind-try", f"/etc/{name}", f"/etc/{name}"]
    environment = {"HOME": HOME, "USER": "windows", "LOGNAME": "windows", "PATH": "/wine/bin:/usr/bin:/bin", "LANG": os.environ.get("LANG", "C.UTF-8"),
                   "WINEPREFIX": f"{HOME}/.wine", "WINEDEBUG": "fixme-all", "XDG_RUNTIME_DIR": "/tmp", "WINEDLLOVERRIDES": "winemenubuilder.exe=d;conpty=d;winedbg.exe=d"}
    # Wine has a console of its own; the ones that programs bring need more of Windows. And without its debugger, a crashed program ends at once:
    # the report that nobody reads took up to a minute, in which nothing showed.
    if door:
        args += ["--ro-bind", str(door), DOOR, "--ro-bind-try", LINK, "/usr/bin/xdg-open"]
    if shared:
        args += ["--bind", str(shared), SHARED]
    if folder and fixed:
        args += ["--ro-bind", str(folder), FOLDER]
    elif folder and changes:
        for part in ("new", "work"):
            (changes / part).mkdir(parents=True, exist_ok=True)
        args += ["--overlay-src", str(folder), "--overlay", str(changes / "new"), str(changes / "work"), FOLDER]
    elif folder:
        args += ["--overlay-src", str(folder), "--tmp-overlay", FOLDER]
    else:
        for file in files:
            args += ["--ro-bind", str(file), f"{FILE}/{pathlib.Path(file).name}"]
    if screen:
        args += ["--share-net"]
        environment |= card or {}
        for device in ("dri", "ntsync", "nvidiactl", "nvidia-modeset", *(f"nvidia{n}" for n in range(4))):
            args += ["--dev-bind-try", f"/dev/{device}", f"/dev/{device}"]
        for part in ("bus", "class", "dev", "devices"):  # where graphics drivers look up the card
            args += ["--ro-bind-try", f"/sys/{part}", f"/sys/{part}"]
        args += ["--ro-bind-try", "/proc/driver/nvidia", "/proc/driver/nvidia", *controllers()]
        display = os.environ.get("DISPLAY", ":0")
        number = display.partition(":")[2].partition(".")[0]
        args += ["--ro-bind-try", f"/tmp/.X11-unix/X{number}", f"/tmp/.X11-unix/X{number}"]
        # By its path: with a number the X libraries try a socket without a file first, and give up where that is forbidden.
        environment["DISPLAY"] = f"unix:/tmp/.X11-unix/X{number}"
        if key := screen_key():
            args += ["--ro-bind", key, "/tmp/screen-key"]
            environment["XAUTHORITY"] = "/tmp/screen-key"
        sound = f"{os.environ.get('XDG_RUNTIME_DIR', '/nowhere')}/pulse/native"
        if os.path.exists(sound):
            args += ["--ro-bind", sound, "/tmp/sound"]
            environment["PULSE_SERVER"] = "unix:/tmp/sound"
    for name, value in environment.items():
        args += ["--setenv", name, value]
    return [*args, "--chdir", HOME, "--", *argv]
