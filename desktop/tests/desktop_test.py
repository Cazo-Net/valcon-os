#!/usr/bin/env python3
"""Boot the Valcon OS desktop ISO in QEMU and check that it works.

Boots through the ISO's own GRUB menu, picks the serial console entry, waits for the
Plasma session, checks it over the serial console, takes screenshots of the real virtual
display and powers off. No host disk is attached. Results go to tests/results/.
"""
import argparse, base64, json, os, pathlib, re, shlex, socket, subprocess, sys, tempfile, textwrap, time

HERE = pathlib.Path(__file__).resolve().parent
TOP = HERE.parent.parent
VERSION = (TOP / "VERSION").read_text().strip()
KVM = os.access("/dev/kvm", os.W_OK)

# Plasma runs and its loading screen is over. That starts a moment after Plasma, so look twice.
# Plasma runs for a while before the loading screen opens. Its power service starts only after that has closed.
DESKTOP_READY = "pgrep -x org_kde_powerde && pgrep -x plasmashell && ! pgrep -x ksplashqml && sleep 10 && ! pgrep -x ksplashqml"


class VM:
    def __init__(self, iso, results, uefi, memory="4G", extra=()):
        self.results, self.log = results, open(results / "serial.log", "wb")
        self.dir = tempfile.TemporaryDirectory()
        q, s = f"{self.dir.name}/qmp", f"{self.dir.name}/serial"
        self.proc = subprocess.Popen(self.command(iso, uefi, q, s, memory) + list(extra))
        self.qmp_file = self.connect(q).makefile("rw")
        self.qmp_file.readline()
        self.qmp("qmp_capabilities")
        self.serial = self.connect(s)
        self.buf = b""

    def command(self, iso, uefi, qmp, serial, memory):
        cmd = ["qemu-system-x86_64", "-m", memory, "-smp", str(min(4, os.cpu_count() or 1)),
               "-cdrom", str(iso), "-boot", "d", "-display", "none", "-no-reboot",
               "-device", "virtio-vga,xres=1920,yres=1080", "-device", "virtio-tablet-pci",
               "-nic", "user,model=virtio-net-pci",
               "-qmp", f"unix:{qmp},server=on,wait=off",
               "-serial", f"unix:{serial},server=on,wait=off"]
        cmd += ["-accel", "kvm", "-cpu", "host"] if KVM else \
               ["-accel", "tcg,thread=multi", "-cpu", "Nehalem"]  # emulated AVX2 crashes Mesa
        if uefi:
            cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={uefi}"]
        return cmd

    @staticmethod
    def connect(path):
        for _ in range(100):
            try:
                c = socket.socket(socket.AF_UNIX)
                c.connect(path)
                return c
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("QEMU did not start")

    def qmp(self, command, **args):
        self.qmp_file.write(json.dumps({"execute": command, "arguments": args}) + "\n")
        self.qmp_file.flush()
        while True:
            reply = json.loads(self.qmp_file.readline())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            if "return" in reply:
                return reply["return"]

    def key(self, *names):
        self.qmp("send-key", keys=[{"type": "qcode", "data": n} for n in names])

    def point(self, x, y):
        """Put the pointer somewhere at once. The virtual tablet reports places, like VMware's pointer."""
        self.qmp("input-send-event", events=[{"type": "abs", "data": {"axis": axis, "value": round(at * 32767 / size)}}
                                             for axis, at, size in (("x", x, 1919), ("y", y, 1079))])

    def screenshot(self, name):
        self.qmp("screendump", filename=str(self.results / f"{name}.png"), format="png")
        print(f"screenshot {name}.png", flush=True)

    def rows(self, left=0, top=0, right=1919, bottom=1079):
        """Part of the display as a list of pixel rows, without the last line on the right and at
        the bottom. KDE shows this display at 105%, and without 3D Qt then draws one line too
        little, so what was there before shines through.
        """
        path = f"{self.dir.name}/screen.ppm"
        self.qmp("screendump", filename=path)
        data = pathlib.Path(path).read_bytes()
        head = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
        width, start = int(head[1]) * 3, head.end()
        return [data[start + y * width + left * 3:start + y * width + right * 3] for y in range(top, min(bottom, int(head[2])))]

    def black(self):
        """What rows() returns while nothing is on the display."""
        return [bytes(len(row)) for row in self.rows()]

    @staticmethod
    def differ(a, b):
        # A blinking cursor covers about 25 rows and does not count.
        return sum(x != y for x, y in zip(a, b)) > 40 or len(a) != len(b)

    @staticmethod
    def same(a, b):
        # A shade or two of difference does not count.
        return all(x == y or all(abs(i - j) < 8 for i, j in zip(x, y)) for x, y in zip(a, b)) and len(a) == len(b)

    def wait_for_change(self, before, timeout, **part):
        """Wait until the display, or the given part of it, no longer looks like it did before."""
        end = time.time() + timeout
        while time.time() < end:
            if self.differ(before, self.rows(**part)):
                return True
            time.sleep(1)
        return False

    def settle(self, timeout, **part):
        """Wait until the display has not changed for a while: longer without KVM, where one
        window can take seconds to follow another."""
        end, before, since = time.time() + timeout, self.rows(**part), time.time()
        while time.time() < end:
            time.sleep(1.5)
            now = self.rows(**part)
            if self.differ(before, now):
                before, since = now, time.time()
            elif time.time() - since > (1 if KVM else 8):
                return True
        return False

    def expect(self, pattern, timeout):
        end, rx = time.time() + timeout, re.compile(pattern.encode())
        while not (m := rx.search(self.buf)):
            left = end - time.time()
            if left <= 0:
                raise TimeoutError(f"no {pattern!r} within {timeout} s; last output: {self.buf[-300:]!r}")
            self.serial.settimeout(left)
            try:
                data = self.serial.recv(65536)
            except TimeoutError:
                continue
            if not data:
                raise RuntimeError("the virtual machine stopped")
            self.log.write(data)
            self.log.flush()
            self.buf += data
        self.buf = self.buf[m.end():]
        return m

    def start_menu(self, seconds):
        """Open the start menu. Its key is tapped from power-on until GRUB has surely read it."""
        for _ in range(5 * seconds):
            time.sleep(0.2)
            self.key("f4")
        time.sleep(1)

    def serial_console(self):
        """Choose "Start messages" in the start menu, which also opens a serial console. Its key
        works before the menu shows, and this presses it until the kernel answers."""
        for _ in range(240):
            self.key("m")
            try:
                return self.expect("Linux version", 0.3)
            except TimeoutError:
                pass
        raise TimeoutError("the start menu did not take the key")

    def run(self, command, timeout=300):
        """Run a shell command (echo is off) and return (exit status, output)."""
        self.buf = b""
        self.serial.sendall(f"echo '@@'start; eval {shlex.quote(command)}; echo '@@'end$?\n".encode())
        self.expect(r"@@start", timeout)
        status = int(self.expect(r"@@end(\d+)", timeout)[1])
        self.log.flush()
        out = (self.results / "serial.log").read_bytes()
        out = out[out.rindex(b"@@start") + 7:out.rindex(b"@@end")]
        out = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\r", b"", out).decode(errors="replace")
        return status, "\n".join(l.removeprefix("$ ") for l in out.split("\n")).strip(" $\n")

    def wait(self, command, timeout):
        """Run a shell command until it succeeds. Returns its last (exit status, output)."""
        end = time.time() + timeout
        while True:
            status, out = self.run(command)
            if status == 0 or time.time() > end:
                return status, out
            time.sleep(2)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--iso", type=pathlib.Path,
                   default=TOP / f"output-desktop/valcon-desktop-{VERSION}-amd64.iso")
    p.add_argument("--results", type=pathlib.Path, default=HERE / "results")
    p.add_argument("--uefi", help="path to an OVMF firmware image, to test UEFI boot")
    a = p.parse_args()
    a.results.mkdir(parents=True, exist_ok=True)
    slow = 1 if KVM else 6
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    started = time.time()
    vm = VM(a.iso, a.results, a.uefi)
    try:
        vm.start_menu(8 if KVM else 16)
        vm.screenshot("1-boot-menu")
        vm.serial_console()
        vm.expect(r"valcon login:", 200 * slow)
        check("Boots to a login prompt", True, f"{time.time() - started:.0f} s after power on")
        vm.serial.sendall(b"valcon\n")
        vm.expect(r"\$ ", 60 * slow)
        check("The live user needs no password", True)
        vm.serial.sendall(b"export TERM=dumb SYSTEMD_PAGER= PS1='$ '; stty -echo cols 1000\n")
        time.sleep(2)

        rc, out = vm.run("valcon-info")
        check("Identifies as Valcon OS", f"Valcon OS {VERSION}" in out and "CAZO NET" in out, out.replace("\n", "; "))

        # Wait for the desktop: shell and compositor running, splash gone.
        rc, _ = vm.wait("systemctl --user is-active plasma-workspace.target && pgrep -x plasmashell && pgrep -x kwin_wayland && ! pgrep -x ksplashqml", 300 * slow)
        check("Plasma session starts", rc == 0, f"{time.time() - started:.0f} s after power on")
        vm.wait_for_change(vm.black(), 60 * slow)   # until the wallpaper is drawn
        time.sleep(5 * slow)
        vm.settle(30 * slow)
        vm.screenshot("2-desktop")
        check("The desktop shows", vm.differ(vm.rows(), vm.black()))
        # The wallpaper, and the piece of the bar with the applications. The clock and the status icons change.
        desktop = [(part, vm.rows(**part)) for part in (dict(bottom=990), dict(right=520, top=1000))]

        rc, out = vm.run("loginctl show-session $(loginctl | awk '/seat0/{print $1; exit}') -p Type -p State -p Name")
        check("Session is Wayland, user valcon", "Type=wayland" in out and "Name=valcon" in out, out.replace("\n", "; "))
        rc, out = vm.run("kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage; kreadconfig6 --file kdeglobals --group General --key ColorScheme")
        check("Valcon theme is active", "com.cazonet.valcon" in out and "Valcon" in out.split("\n")[-1], out.replace("\n", "; "))
        rc, out = vm.run("systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain")
        failed = [l for l in out.splitlines() if l]
        note = ""
        if not KVM and failed and all(l.startswith("plasma-ksplash.service") for l in failed):
            # The splash has a fixed 40 s start limit, which software emulation can exceed.
            failed, note = [], "except plasma-ksplash, which timed out under software emulation"
        check("No failed services", not failed, "; ".join(failed) or note)
        rc, out = vm.run("systemctl show -P ConditionResult ldconfig.service systemd-journal-catalog-update.service; "
                         "systemctl is-enabled networking.service; ls /usr/lib/locale/locale-archive")
        check("Startup repeats no setup work", out.split()[:3] == ["no", "no", "disabled"] and rc == 0, " ".join(out.split()))
        rc, out = vm.run("diff /etc/skel/.config/kconf_updaterc ~/.config/kconf_updaterc")
        check("Login repeats no conversion of old settings", rc == 0, out[:200])
        # Everything that starts by itself after the password has to wait for the bars, or they come later.
        rc, out = vm.run("systemctl --user show -P After 'app-valcon\\x2dwelcome@autostart.service' plasma-powerdevil.service")
        check("Other programs start after the desktop is drawn", out.count("plasma-ksplash.service") == 2, out[:300])
        # Applications and security tools must start when they are opened, not with the system.
        expected = {"accounts-daemon", "bluetooth", "cron", "dbus", "NetworkManager", "polkit", "rtkit-daemon", "sddm", "switcheroo-control",
                    "serial-getty@ttyS0", "systemd-journald", "systemd-logind", "systemd-udevd", "udisks2", "upower",
                    "user@1000", "wpa_supplicant", "qemu-guest-agent", "spice-vdagentd", "getty@tty1", "open-vm-tools", "vgauth",
                    "power-profiles-daemon", "systemd-timesyncd", "ModemManager", "firewalld",
                    "cups"}  # Plasma's printer list starts cups at login; it ends by itself when nobody prints
        rc, out = vm.run("systemctl list-units --type=service --state=running --no-legend --plain | cut -d' ' -f1")
        extra = {unit.removesuffix(".service") for unit in out.split()} - expected
        check("Only known services run in the background", rc == 0 and not extra, " ".join(sorted(extra)))
        # These would take the processor away from the login screen. A Debian update can move them back.
        # An installed system has eight: automatic updates are off in the live system.
        rc, out = vm.run("systemctl is-active valcon-background.target firewalld; ls /etc/systemd/system/valcon-background.target.wants | wc -l; "
                         "ls /etc/systemd/system/multi-user.target.wants /etc/systemd/system/graphical.target.wants"
                         " | grep -E 'ModemManager|accounts|e2scrub|power-prof|switcheroo|thermald|udisks|unattended'")
        check("Services that can wait start after the login screen", out.split() == ["active", "active", "7"], " ".join(out.split()))
        # Without these, some laptops stay silent, and no virtual machine shows it.
        rc, out = vm.run("test -x /usr/sbin/alsactl && test -e /usr/lib/systemd/system/sound.target.wants/alsa-restore.service"
                         " && dpkg-query -W alsa-ucm-conf libasound2t64")
        check("Sound cards are set up at the start, with the newest tables", rc == 0 and out.count("~bpo13+") == 2, out[:200])
        rc, out = vm.run("journalctl --user -b -o cat -u plasma-ksplash.service")
        check("The loading screen stays until the bars are there", rc == 0 and "Finished" in out and "bars came in time" not in out, out[-200:])
        # A desktop that redraws itself while nothing happens fills a processor and empties a battery.
        ticks = "cat /proc/$(pgrep -x kwin_wayland | tail -1)/stat /proc/$(pgrep -x plasmashell)/stat | awk '{s += $14 + $15} END {print s}'"
        for _ in range(12):
            rc, out = vm.run(f"a=$({ticks}); sleep 6; echo $(($({ticks}) - a))")
            if rc == 0 and int(out) < 60:
                break
            time.sleep(5)
        check("The idle desktop leaves the processor alone", rc == 0 and int(out) < 60, f"{int(out) / 6:.0f}% of one processor")
        rc, out = vm.run(". /etc/os-release; echo $VERSION_CODENAME; . /usr/lib/os-release.debian; echo $VERSION_CODENAME")
        names = out.split()
        check("Debian's update tools recognize the system", len(names) == 2 and names[0] == names[1], " ".join(names))
        # Debian loads the AppArmor profiles on installed systems only, not in a live session.
        rc, out = vm.run("systemctl is-active systemd-timesyncd; systemctl is-enabled apparmor; cat /sys/module/apparmor/parameters/enabled")
        check("The clock service runs and AppArmor is ready for an installed system",
              out.split() == ["active", "enabled", "Y"], out.replace("\n", "; "))
        rc, out = vm.run("PATH=$PATH:/usr/sbin; for c in ssh man kcalc haruna mkfs.exfat mkfs.ntfs; do command -v $c || echo missing $c; done;"
                         " fc-list :lang=zh family | grep -q CJK || echo missing Chinese font; ls /usr/share/hunspell/en_US.dic")
        check("Everyday basics are installed", rc == 0 and "missing" not in out, out.replace("\n", "; "))
        rc, out = vm.run("grep '^x-scheme-handler/mailto=' /usr/share/applications/mimeinfo.cache")
        check("Firefox and GTK apps know which app opens what", "valcon-store.desktop" in out, out)
        rc, out = vm.run("sudo -n ss -tulnH")
        check("No program accepts network connections", rc == 0 and not out, out)
        rc, out = vm.run("nmcli -t -f DEVICE,STATE device; ip -4 -br addr show scope global; ping -c1 -W5 10.0.2.2")
        check("Network is up", rc == 0 and ":connected" in out, " ".join(out.split("\n")[:3]))
        rc, out = vm.run("sudo -n true && python3 -c 'print(6*7)'")
        check("sudo and Python work", rc == 0 and "42" in out)
        rc, out = vm.run("free -m | awk '/Mem:/{print $3\" MiB used of \"$2\" MiB\"}'")
        check("Memory in use on the idle desktop", rc == 0, out)
        # KDE's programs load the whole 3D library to test it, unless a setting says that it works. A Debian or KDE
        # update can bring that back, or the large memory blocks that Debian gives to every program.
        rc, out = vm.run("cat /sys/kernel/mm/transparent_hugepage/enabled; tr '\\0' '\\n' </proc/$(pgrep -x plasmashell)/environ"
                         " | sed -n 's/^VALCON_GRAPHICS=//p'; for p in $(pgrep -u 1000);"
                         " do ! grep -q libLLVM /proc/$p/maps 2>/dev/null || cat /proc/$p/comm; done")
        blocks, drawing, *holders = out.splitlines() + [""]
        extra = set(filter(None, holders)) - {"kwin_wayland", "Xwayland"}
        check("Programs hold no memory that they don't need", "[madvise]" in blocks and (drawing != "software" or not extra),
              " ".join(sorted(extra)) or blocks)

        vm.run("export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0 XDG_CURRENT_DESKTOP=KDE KDE_SESSION_VERSION=6; systemctl --user import-environment WAYLAND_DISPLAY")
        # Applications: start each in the session, then look at it. The bar shows at once that
        # an application is starting, so only the middle of the display tells when its window is there.
        middle = dict(left=400, top=200, right=1500, bottom=850)
        # Without 3D, KWin's magnifier would stop the picture here, and nothing below could be seen.
        vm.key("meta_l", "equal")
        rc, out = vm.run("qdbus6 org.kde.KWin /Effects org.freedesktop.DBus.Properties.Get org.kde.kwin.Effects activeEffects")
        check("The magnifier can't stop the picture", rc == 0 and (drawing != "software" or "zoom" not in out), out)
        vm.key("meta_l", "0")
        before = vm.rows(**middle)
        vm.run("(kstart -- konsole --hold -e valcon-info >/dev/null 2>&1 &)")
        rc, _ = vm.wait("pgrep -x konsole", 30 * slow)
        check("Terminal opens", vm.wait_for_change(before, 30 * slow, **middle) and rc == 0)
        vm.settle(20 * slow)
        vm.screenshot("3-terminal")
        beside = dict(right=300, top=360, bottom=980)   # where the menu is, below the terminal's first lines
        before = vm.rows(**beside)
        vm.key("meta_l")
        opened = vm.wait_for_change(before, 30 * slow, **beside)
        vm.settle(20 * slow)
        vm.screenshot("4-menu")
        launcher = dict(right=730, top=350, bottom=900)
        before = vm.rows(**launcher)
        for k in "kate":   # what KDE's editor is called finds Valcon's as well
            vm.key(k)
            time.sleep(0.3)
        found = vm.wait_for_change(before, 30 * slow, **launcher)
        vm.settle(20 * slow)
        vm.screenshot("4-search")
        # In a column of pixels beside the names, the first result is lighter than the card below it.
        column = [sum(p) for p in vm.rows(left=460, top=345, right=461, bottom=900)]
        lit = [y for y, light in enumerate(column) if light > column[-1] + 40]
        check("Launcher selects the best result", 40 < len(lit) < 70 and lit[-1] < 100, f"{len(lit)} lit rows")
        vm.key("ret")
        rc, _ = vm.wait("pgrep -x valcon-editor", 30 * slow)
        check("Launcher finds and starts an application", opened and found and rc == 0)
        vm.run("pkill -x valcon-editor")
        # It finds files by name too, but none of a client.
        vm.run("mkdir -p ~/Documents ~/engagements/acme; touch ~/Documents/falconnotes.txt ~/engagements/acme/secretnotes.txt")
        before = vm.rows(**beside)
        vm.key("meta_l")
        vm.wait_for_change(before, 30 * slow, **beside)
        for name in ("secretnotes", "falconnotes"):
            vm.key("ctrl", "a")
            for k in name:
                vm.key(k)
                time.sleep(0.3)
            vm.settle(20 * slow)
            vm.screenshot("4-" + name)
            vm.key("ret")
        rc, _ = vm.wait("pgrep -f falconnotes", 30 * slow)
        _, out = vm.run("pgrep -af 'notes.txt'")
        check("Launcher finds and opens a file, but none of a client", rc == 0 and "secretnotes" not in out, out)
        vm.run("pkill -x valcon-editor")
        vm.settle(20 * slow)
        middle_top = dict(left=660, top=200, right=1260, bottom=330)
        before = vm.rows(**middle_top)
        vm.key("meta_l", "spc")
        opened = vm.wait_for_change(before, 30 * slow, **middle_top)
        for k in "monitor":
            vm.key(k)
            time.sleep(0.3)
        vm.settle(20 * slow)
        vm.screenshot("4-search-window")
        vm.key("ret")
        rc, _ = vm.wait("pgrep -f valcon-monitor", 30 * slow)
        check("Meta+Space searches in the middle of the display", opened and rc == 0)
        vm.run("pkill -f valcon-monitor")
        rc, out = vm.run("qdbus6 org.kde.KWin /KWin supportInformation | grep -E '^Plugin: |^Compositing Type'")
        check("Windows use the Valcon decoration", "com.cazonet.valcon" in out, out.replace("\n", "; "))
        rc, out = vm.run("journalctl --user -b --no-pager -o cat | grep -E 'com.cazonet.valcon.*(Error|error|not a type|not installed)'")
        check("No errors from the Valcon launcher", rc == 1, out[:300])
        # Serve a page over HTTP, so the browser check covers its network path too.
        vm.run("pkill konsole; mkdir -p /tmp/www; echo '<h1>Valcon OS browser test</h1>' > /tmp/www/index.html; "
               "(python3 -m http.server -d /tmp/www 8000 >/tmp/http.log 2>&1 &)")
        vm.run("(kstart -- firefox-esr http://localhost:8000/ >/dev/null 2>&1 &)")
        rc, out = vm.wait("grep 'GET / ' /tmp/http.log", 60 * slow)
        check("Browser opens and loads a page", rc == 0, out)
        # A downloaded AppImage hands its own libraries on. Here they are broken, as an older Qt is for KDE.
        rc, _ = vm.run("/usr/sbin/ldconfig -p | grep -q 'libfuse.so.2 '")
        check("AppImages find the library they start with", rc == 0)
        vm.run("mkdir -p /tmp/own; : > /tmp/own/libQt6Core.so.6; "
               "(KDE_SESSION_VERSION=6 APPIMAGE=/tmp/x LD_LIBRARY_PATH=/tmp/own xdg-open http://localhost:8000/?appimage >/tmp/open.log 2>&1 &)")
        rc, out = vm.wait("grep 'GET /?appimage ' /tmp/http.log", 60 * slow)
        check("An AppImage can open a web page in the browser", rc == 0, out or vm.run("cat /tmp/open.log")[1][:300])
        vm.settle(30 * slow)
        vm.screenshot("5-browser")
        head = tuple(vm.rows(left=1400, top=24, right=1401, bottom=25)[0])
        check("The browser has the colors of the theme from the start", max(head) < 30, str(head))
        row = vm.rows(left=100, top=24, right=1200, bottom=25)[0]   # through the tabs, above their names
        lit = sum(row[i] > head[0] + 25 for i in range(0, len(row), 3))
        check("The browser wears Valcon's look", 100 < lit < 400, f"the open tab is lit over {lit} pixels")

        # Customization: themes, snapped windows, workspaces and the shortcuts for them.
        vm.run("pkill firefox; pkill konsole; sleep 2")
        for n in (1, 2):
            vm.key("meta_l", "ret")
            vm.wait(f"[ $(pgrep -xc konsole) = {n} ]", 20 * slow)
        rc, out = vm.run("pgrep -xc konsole")
        check("Meta+Return opens a terminal", out == "2", f"{out} open")
        vm.run("cat > /tmp/w.js <<< 'const w = workspace.windowList().filter(w => w.resourceClass == \"org.kde.konsole\");"
               " print(\"GEOM \" + w.map(w => [w.x, w.y, w.width, w.height].map(Math.round).join(\",\")).join(\" \"));'")
        for _ in range(12):  # a terminal takes a while to show its window without KVM
            rc, out = vm.run("s=org.kde.kwin.Scripting; qdbus6 org.kde.KWin /Scripting $s.unloadScript geometry >/dev/null;"
                             " qdbus6 org.kde.KWin /Scripting $s.loadScript /tmp/w.js geometry >/dev/null;"
                             " qdbus6 org.kde.KWin /Scripting $s.start; sleep 3;"
                             " journalctl --user -b --no-pager -o cat | grep GEOM | tail -1")
            boxes = [tuple(map(int, g.split(","))) for g in re.findall(r"-?\d+,-?\d+,\d+,\d+", out)]
            tiled = len(boxes) == 2 and (boxes[0][0] + boxes[0][2] <= boxes[1][0] or boxes[1][0] + boxes[1][2] <= boxes[0][0])
            if tiled:
                break
            time.sleep(5)
        check("Windows snap side by side", tiled, out)
        vm.settle(20 * slow)
        vm.screenshot("6-snapped")
        # The lit row in the middle of the display, from one edge of the list to the other. KWin has a plain
        # switcher of its own, which it shows when Valcon's has a fault.
        # First Alt and then Tab, as fingers do: KWin drops the list when both come in the same moment.
        def press(key, down):
            vm.qmp("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": key}}}])
            time.sleep(0.5)
        press("alt", True)
        press("tab", True)
        press("tab", False)
        end, switcher = time.time() + 5 * slow, False
        while time.time() < end and not switcher:
            two = vm.rows(left=640, top=485, right=1281, bottom=595)   # the rows of the two terminals
            switcher = all(25 < sum(sum(row[3 * x:3 * x + 3]) > 150 for row in two) < 85 for x in (15, 360, 620))
            time.sleep(0.5)
        vm.screenshot("6-switcher")
        press("alt", False)
        check("Alt+Tab lists the open windows", switcher)
        time.sleep(3 * slow)
        vm.key("meta_l", "t")
        rc, _ = vm.wait("[ $(kreadconfig6 --file kwinrc --group Plugins --key krohnkiteEnabled) = false ]", 20 * slow)
        check("Meta+T stops the snapping", rc == 0)
        vm.settle(20 * slow)
        vm.run("qdbus6 org.kde.kglobalaccel /component/kwin invokeShortcut 'Window Minimize'")
        end, seen = time.time() + 8 * slow, set()
        while time.time() < end and len(seen) < 5:   # the window, the way into its icon, and what was below it
            seen.add(b"".join(vm.rows(left=500, top=300, right=1400, bottom=900)))
        check("A minimized window flows into its icon", len(seen) >= 5, f"{len(seen)} different pictures")
        workspace = "[ $(qdbus6 org.kde.KWin /KWin org.kde.KWin.currentDesktop) = %d ]"
        vm.key("meta_l", "2")
        rc, _ = vm.wait(workspace % 2, 20 * slow)
        check("Meta+2 goes to workspace 2", rc == 0)
        vm.settle(20 * slow)
        before = vm.rows(**middle)
        vm.key("meta_l", "c")
        rc, _ = vm.wait("pgrep -f valcon-customize", 20 * slow)
        check("Meta+C opens Customize", vm.wait_for_change(before, 60 * slow, **middle) and rc == 0)
        vm.settle(20 * slow)
        vm.screenshot("7-customize")
        vm.run("pkill -f valcon-customize")
        vm.key("meta_l", "1")
        vm.wait(workspace % 1, 20 * slow)
        bar = {}
        for name in ("light", "arctic", "forest", "violet", "crimson"):
            vm.key("shift")  # the screen locks after five idle minutes
            rc, out = vm.run(f"valcon-desktop theme {name}")
            time.sleep(3 * slow)   # the panel and the other windows follow one by one
            vm.settle(30 * slow)
            rc2, scheme = vm.run("kreadconfig6 --file kdeglobals --group General --key ColorScheme; valcon-desktop theme | grep '^\\*'")
            check(f"Theme switches to {name}", rc == 0 and name in scheme, out)
            vm.screenshot(f"theme-{name}")
            seen = list(vm.rows(957, 1012, 958, 1013)[0])   # above the time in the bar
            own = vm.run("kreadconfig6 --file kdeglobals --group Colors:Window --key BackgroundNormal")[1]
            bar[name] = f"{seen} of {own}", max(abs(a - int(b)) for a, b in zip(seen, own.split(","))) < 3
        check("The bar takes the color of each theme", all(right for _, right in bar.values()), bar)
        vm.key("meta_l", "shift", "c")
        rc, out = vm.wait("valcon-desktop theme | grep '^\\*' | grep -v crimson", 30 * slow)
        check("Meta+Shift+C switches to the next theme", rc == 0, out)
        rc, out = vm.run("valcon-desktop reset; valcon-desktop theme | grep '^\\*'; valcon-desktop tiling toggle; valcon-desktop tiling toggle")
        check("Reset returns to the defaults", "plume" in out and out.endswith("Tiling on"), out.replace("\n", "; "))

        state = ("; valcon-desktop performance status; qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.isEffectLoaded blur;"
                 " kreadconfig6 --file kdeglobals --group KDE --key AnimationDurationFactor;"
                 " kreadconfig6 --file baloofilerc --group 'Basic Settings' --key Indexing-Enabled --default unset")
        rc, before = vm.run("true" + state)
        rc, out = vm.run("valcon-desktop performance on >/dev/null" + state)
        check("Performance mode turns effects and indexing off", out.split("\n") == ["Performance mode is on", "false", "0", "false"],
              out.replace("\n", "; "))
        vm.key("shift")
        time.sleep(3 * slow)
        vm.screenshot("performance")
        rc, out = vm.run("valcon-desktop performance on >/dev/null; valcon-desktop performance off >/dev/null" + state)
        check("Performance mode puts the settings back", out == before, out.replace("\n", "; "))

        # What small programs load when they open. The script goes over the serial line in short pieces.
        vm.key("shift")
        vm.run("rm -f /tmp/start.b64")
        for piece in textwrap.wrap(base64.b64encode((HERE / "start_session.py").read_bytes()).decode(), 1000):
            vm.run(f"echo {piece} >> /tmp/start.b64")
        rc, out = vm.run("base64 -d /tmp/start.b64 > /tmp/start_session.py && systemd-run --user --quiet --pipe --wait"
                         " python3 /tmp/start_session.py 2>/tmp/start.err", 900)
        for line in out.splitlines():
            if line.startswith("{"):
                found = json.loads(line)
                check(found["check"], found["passed"], found["detail"])
        check("The look at what programs load came to its end", rc == 0, "" if rc == 0 else vm.run("tail -4 /tmp/start.err")[1][-300:])

        # A job that was started by a timer stands in for a running backup.
        quiet = "systemctl --user is-active valcon-quiet.service"
        # KDE must hold off sleep, five seconds after it is asked. systemd must not, because it would refuse the Sleep button too.
        agent = "org.kde.Solid.PowerManagement.PolicyAgent"
        rc, out = vm.run("systemd-run --user --quiet --unit=job sleep 600; valcon-quiet sh -c 'sleep 15; " + quiet +
                         f"; busctl --user call {agent} /{agent.replace('.', '/')} {agent} ListInhibitions | grep -c \\\"Valcon\\\""
                         "; systemd-inhibit --list | grep -c Valcon; exit 7'; echo $?; sleep 5; " + quiet +
                         "; systemctl --user is-active job; systemctl --user stop job")
        check("Background work waits while a scan runs, and carries on afterwards",
              out.split() == ["active", "1", "0", "7", "inactive", "active"], out.replace("\n", "; "))
        # systemd-run starts it with its full path.
        rc, out = vm.run("(valcon-quiet sleep 600 & sleep 15; " + quiet + "; pkill -KILL -fx '/usr/bin/sleep 600';"
                         " for n in $(seq 60); do [ $(" + quiet + ") = inactive ] && break; sleep 1; done; " + quiet + ") 2>/dev/null")
        check("Background work carries on after a crash", out.split() == ["active", "inactive"], out.replace("\n", "; "))
        rc, out = vm.run("systemctl show -P Nice -P CPUWeight apt-daily-upgrade.service; systemctl is-enabled apt-daily-upgrade.timer")
        check("Security updates give way, and still run", sorted(out.split()) == ["19", "20", "enabled"], out.replace("\n", "; "))

        # Turn automatic login off and log in at the login screen. The live user has no password.
        pictures = "stat -c '%i %n' ~/.cache/plasma_theme_*.kcache"
        _, stored = vm.run(pictures)
        vm.run("pkill konsole; sudo sed -i 's/^User=.*/User=/' /etc/sddm.conf; sudo systemctl restart sddm")
        vm.wait("pgrep sddm-greeter", 60 * slow)
        time.sleep(5 * slow)
        vm.settle(30 * slow)
        _, out = vm.run("ps -u sddm -o comm= | sort -u")
        helpers = set(out.split()) - {"(sd-pam)", "dbus-daemon", "sddm-greeter-qt", "systemd"}
        check("The login screen starts no other programs", "sddm-greeter-qt" in out and not helpers, " ".join(sorted(helpers)))
        # Earlier, this check could hold the graphics card just when the display server needs it: no login screen.
        rc, out = vm.wait("grep . /run/valcon-drawing && systemctl is-enabled valcon-drawing", 60 * slow)
        check("The check for 3D graphics waits for the login screen", out.split() in (["gpu", "static"], ["software", "static"]), out)
        rc, _ = vm.run("pgrep plasmashell")
        vm.screenshot("8-login")
        vm.key("ret")
        rc2, _ = vm.wait("systemctl --user is-active plasma-workspace.target && pgrep plasmashell && ! pgrep ksplashqml", 60 * slow)
        check("Login at the login screen", rc != 0 and rc2 == 0)
        vm.key("shift")  # the screen locks after five idle minutes
        end = time.time() + 60 * slow
        while not (same := all(vm.same(vm.rows(**part), before) for part, before in desktop)) and time.time() < end:
            time.sleep(2)
        vm.screenshot("9-after-login")
        check("The desktop looks the same after login", same)
        rc, out = vm.run(pictures)
        check("The bars use their stored pictures again", rc == 0 and out == stored, out)

        asked = time.time()
        vm.serial.sendall(b"sudo systemctl poweroff\n")
        try:
            vm.proc.wait(90 * slow)
            check("Shuts down cleanly", vm.proc.returncode == 0, f"{time.time() - asked:.0f} s")
        except subprocess.TimeoutExpired:
            check("Shuts down cleanly", False, "still running")
            vm.screenshot("failure")
    except (TimeoutError, RuntimeError) as e:
        check("Test run completed", False, str(e))
        try:
            vm.screenshot("failure")
        except Exception:
            pass
    finally:
        if vm.proc.poll() is None:
            vm.proc.kill()
        vm.log.close()

    (a.results / "results.json").write_text(json.dumps({
        "iso": a.iso.name, "version": VERSION, "accelerator": "kvm" if KVM else "tcg (no KVM)",
        "firmware": "uefi" if a.uefi else "bios", "seconds": round(time.time() - started), "checks": checks}, indent=2) + "\n")
    failed = [c for c in checks if not c["passed"]]
    print(f"{len(checks) - len(failed)} of {len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
