#!/usr/bin/env python3
"""Boot a desktop image that was built with AI=1 and check the assistant in QEMU.

Runs the assistant's own tests inside the image, changes the desktop's look through the assistant
and undoes each change, then opens its window, waits for the real model to load and asks it one
question there. Without KVM the processor is emulated and the model
may not finish an answer in time; that check is then recorded as not done, not as passed.
Results go to tests/results-ai/. Exit 0 means all requested checks passed, 1 means failure,
and 2 means incomplete. A --look-only run covers appearance only.
"""
import argparse, base64, pathlib, sys, time, tomllib

import ai_evidence
from desktop_test import DESKTOP_READY, HERE, KVM, TOP, VERSION, VM

TESTS = TOP / "desktop/ai/tests"
PLASMA = "qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript"
# How to see each thing on the running desktop, without the assistant's own code.
SEEN = {
    "theme": "valcon-desktop theme | grep '^[*]' | awk '{print $2}'",
    "accent": "kreadconfig6 --file kdeglobals --group General --key AccentColor",
    "wallpaper": PLASMA + """ 'var d = desktops()[0]; d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"]; print(d.readConfig("Image"))'""",
    "text-size": "kreadconfig6 --file kdeglobals --group General --key font | cut -d, -f2",
    "dock": PLASMA + """ 'for (const p of panels()) { if (p.widgets("com.cazonet.valcon.tasks").length) print(p.location) }'""",
    "workspaces": "qdbus6 org.kde.KWin /VirtualDesktopManager org.kde.KWin.VirtualDesktopManager.count",
}
# The light theme's windows, as KDE writes the color down: red,green,blue
WHITE = ",".join(str(v) for v in bytes.fromhex(tomllib.loads((TOP / "desktop/desktops/kde/themes/light.toml").read_text())["ui"]["window"][1:]))
PICTURE = "/usr/share/plasma/look-and-feel/com.cazonet.valcon.crimson/contents/previews/preview.png"
CHANGES = (("theme", "white", "theme", "light"), ("accent", "pink", "accent", None), ("wallpaper", "~/mine.png", "wallpaper", "mine.png"),
           ("text-size", "bigger", "text-size", None), ("dock", "right", "dock", "right"), ("workspaces", "2", "workspaces", "2"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--iso", type=pathlib.Path, default=TOP / f"output-desktop/valcon-desktop-{VERSION}-amd64.iso")
    p.add_argument("--results", type=pathlib.Path, default=HERE / "results-ai")
    p.add_argument("--memory", default="8G")
    p.add_argument("--newer", type=pathlib.Path, help="newer Customize files laid out as in includes/, checked in a second round")
    p.add_argument("--look-only", action="store_true", help="only the look checks, without the model or the window")
    p.add_argument("--answer-wait", type=int, default=300 if KVM else 1800, help="seconds to wait for an answer")
    a = p.parse_args()
    a.results.mkdir(parents=True, exist_ok=True)
    ai_evidence.begin(a.results, a.look_only)
    slow = 1 if KVM else 6
    checks = []

    def check(name, ok, detail=""):
        """ok is None for a check that could not be done."""
        checks.append({"check": name, "passed": None if ok is None else bool(ok), "detail": detail})
        print({True: "PASS ", False: "FAIL ", None: "NOT DONE "}[checks[-1]["passed"]] + name + (f": {detail}" if detail else ""), flush=True)

    vm = VM(a.iso, a.results, None, memory=a.memory)

    def unlock():
        """The screen locks and goes dark while the slow steps run, and would swallow the question."""
        vm.run("sudo loginctl unlock-sessions")
        vm.key("shift")   # wakes the display
        time.sleep(3 * slow)

    def send(source, path):
        """Copy a file into the machine over the serial line, which takes 4096 characters at a time."""
        data = base64.b64encode(source.read_bytes()).decode()
        vm.run(f": > {path}.b64")
        for i in range(0, len(data), 3000):
            vm.run(f"echo {data[i:i + 3000]} >> {path}.b64")
        vm.run(f"base64 -d {path}.b64 > {path}")

    def look_checks(label=""):
        """Change each thing through the assistant, see it on the desktop, then undo it all."""
        newer = "-newer" if label else ""
        before = {}
        for setting, value, seen, want in CHANGES:
            before[seen] = vm.run(SEEN[seen])[1].strip()
            rc, out = vm.run(f"valcon-ai look {setting} {value}", 120 * slow)
            time.sleep(3 * slow)
            now = vm.run(SEEN[seen])[1].strip()
            ok = rc == 0 and now != before[seen] and (want is None or want in now)
            check(f"The assistant changes the {setting}{label}", ok, f"{before[seen]!r} to {now!r}" if rc == 0 else out)
        time.sleep(10 * slow)
        out = vm.run("kreadconfig6 --file kdeglobals --group Colors:Window --key BackgroundNormal")[1].strip()
        check(f"The desktop is still white after the other changes{label}", out == WHITE, out)
        unlock()
        vm.screenshot("1-look-changed" + newer)
        for setting, _, seen, _ in reversed(CHANGES):
            rc, out = vm.run("valcon-ai undo", 120 * slow)
            time.sleep(3 * slow)
            now = vm.run(SEEN[seen])[1].strip()
            # The wallpaper may come back written a little differently.
            ok = rc == 0 and now.rstrip("/").removeprefix("file://") == before[seen].rstrip("/").removeprefix("file://")
            check(f"Undo puts the {setting} back{label}", ok, f"{now!r}" if rc == 0 else out)
        time.sleep(10 * slow)
        unlock()
        vm.screenshot("2-look-undone" + newer)
        rc, out = vm.run("valcon-ai look theme 'light; id'")
        check(f"A made-up value is refused{label}", rc != 0 and "themes are" in out, out.replace("\n", "; "))

    try:
        vm.serial_console()
        vm.expect(r"valcon login:", 200 * slow)
        vm.serial.sendall(b"valcon\n")
        vm.expect(r"\$ ", 60 * slow)
        vm.serial.sendall(b"export TERM=dumb SYSTEMD_PAGER= PS1='$ '; stty -echo cols 1000\n")
        time.sleep(2)
        for _ in range(60 * slow):
            if vm.run(DESKTOP_READY)[0] == 0:
                break
            time.sleep(5)
        time.sleep(10 * slow)

        if not a.look_only:
            rc, out = vm.run("valcon-ai model")
            check("The model is installed", rc == 0 and "Qwen3 4B" in out, out.replace("\n", "; "))
            rc, out = vm.run("cd /usr/share/valcon-ai/models && sha256sum *.gguf", 3600)
            toml = (TOP / "desktop/ai/includes/usr/share/valcon-ai/models.toml").read_text()
            check("The model file is intact", rc == 0 and out.split()[0] in toml, out)
            for test in ("test_assistant.py", "test_window.py"):
                send(TESTS / test, f"/tmp/{test}")
                rc, out = vm.run(f"python3 /tmp/{test} 2>&1 | tail -3", 600)
                check(f"{test} passes in the image", "\nOK" in "\n" + out, " ".join(out.split()))
        # The settings that programs in the desktop session have. Without XDG_CONFIG_DIRS, a new accent colour is put
        # on the default theme and not on the chosen one, which no program in the session would do.
        vm.run("""for v in $(tr '\\0' '\\n' < /proc/$(pgrep -x plasmashell)/environ | grep -E '^(XDG_|KDE|WAYLAND_|DISPLAY=)'); do export "$v"; done""")
        vm.run("export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus")
        unlock()
        vm.run(f"cp {PICTURE} ~/mine.png")
        look_checks()
        if a.newer:   # commands from a newer Customize, put over the image's own for a second round
            for source in sorted(f for f in a.newer.rglob("*") if f.is_file()):
                path = "/" + str(source.relative_to(a.newer))
                send(source, f"/tmp/{source.name}")
                vm.run(f"sudo install -D -m{755 if path.startswith('/usr/bin/') else 644} /tmp/{source.name} {path}")
            vm.run("rm -f ~/.local/state/valcon-ai/look-undo.json")
            look_checks(" (newer commands)")

        if not a.look_only:
            unlock()
            started = time.time()
            vm.run("(kstart --application valcon-ai >/dev/null 2>&1 &)")
            time.sleep(10 * slow)
            rc, out = vm.run("pgrep -af 'valcon-ai window'; pgrep -a llama-server")
            check("The window starts from its menu entry", "window" in out and "llama-server" in out)
            rc, out = vm.run("P=$(pgrep -x llama-server) && sudo cat /proc/$P/net/dev | tail -n +3 | grep -v ' lo:'; sudo ls -l /proc/$P/ns/net /proc/self/ns/net")
            spaces = [l.split("net:")[-1] for l in out.splitlines() if "net:[" in l]
            check("The model server has no network", len(set(spaces)) == 2, " ".join(spaces))
            health = "curl -s -o /dev/null -w '%{http_code}' --unix-socket $XDG_RUNTIME_DIR/valcon-ai-*/s.sock http://localhost/health"
            ready = False
            while not ready and time.time() - started < (600 if KVM else 3600):
                ready = vm.run(health)[1].strip().endswith("200")
                vm.key("shift")   # keeps the screen awake and unlocked
                time.sleep(5 if KVM else 30)
            check("The model loads", ready, f"{time.time() - started:.0f} s after opening the window")
            time.sleep(20 * slow)
            unlock()
            vm.screenshot("3-window")
            for k in "any failed services":
                vm.key("spc" if k == " " else k)
                time.sleep(0.2)
            vm.key("ret")
            asked = time.time()
            time.sleep(5 * slow)
            vm.screenshot("4-question")
            # The server uses the processor until the answer is complete.
            busy, quiet = False, 0
            while ready and time.time() - asked < a.answer_wait and quiet < 4:
                _, out = vm.run("top -b -d 3 -n 2 -p $(pgrep -x llama-server) | awk '/llama-server/{print $9}' | tail -1")
                load = float(out.split()[-1]) if out else 0
                busy = busy or load >= 50
                quiet = quiet + 1 if busy and load < 10 else 0
                vm.key("shift")
                time.sleep(5 if KVM else 30)
            unlock()
            vm.screenshot("5-answer")
            check("The model finishes an answer in the window", True if quiet >= 4 else None if not KVM else False,
                  f"about {time.time() - asked:.0f} s; look at 5-answer.png" if quiet >= 4 else
                  f"not finished after {time.time() - asked:.0f} s with an emulated processor" if not KVM else "no answer in time")
            rc, out = vm.run("P=$(pgrep -x llama-server); awk '/VmHWM/{print $2/1024 \" MiB\"}' /proc/$P/status; free -m | awk '/Mem:/{print $3\" MiB used of \"$2}'")
            check("Memory in use with the assistant open", rc == 0, out.replace("\n", "; "))
            rc, out = vm.run("systemctl --failed --no-legend --plain; coredumpctl --no-legend 2>/dev/null")
            check("No failed services", not out.strip(), out)
            vm.run("pkill -f 'valcon-ai window'")
            time.sleep(3 * slow)
            rc, _ = vm.run("pgrep -x llama-server")
            check("The model stops with the window", rc != 0)
        vm.serial.sendall(b"sudo poweroff\n")
        rc = vm.proc.wait(180 * slow)
        mode = "desktop appearance only" if a.look_only else "full assistant"
        check("Test finished", rc == 0, f"{mode}, QEMU exit {rc}")
    except Exception as e:
        check("Test finished", False, repr(e))
        vm.screenshot("error")
    finally:
        vm.proc.kill()
    ai_evidence.save(a.results, checks)
    done = [c for c in checks if c["passed"] is not None]
    print(f"{sum(c['passed'] for c in done)} of {len(done)} checks passed, {len(checks) - len(done)} not done")
    sys.exit(ai_evidence.exit_status(checks))


if __name__ == "__main__":
    main()
