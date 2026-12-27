#!/usr/bin/env python3
"""Start a ready-made virtual machine for the first time, the way its owner does.

QEMU stands in for VMware and VirtualBox: it uses the disk from the finished download, and
the same kinds of disk and network devices as the machine's settings. The graphics are
QEMU's own, because Linux's driver for VMware's graphics doesn't work with QEMU's copy of
them. It can't show that those programs accept the settings either; for VirtualBox,
VBoxManage opens the machine first, where it is installed. No real disk is attached. Needs
tesseract and Pillow.
Results go to tests/results/vm-<machine>/, or to a new directory with --results.
For a release candidate use --require-checksum and keep each run in its own
results directory. Compare the recorded archive and source ISO hashes against
the candidate. Both "complete" and "passed" must be true.
"""
import argparse, contextlib, json, pathlib, shutil, subprocess, sys, time

from PIL import Image, ImageStat

from desktop_test import KVM, TOP, VERSION
from install_test import HEIGHT, SLOW, VM as InstallVM, WIDTH, wait_desktop
from vm_evidence import archive_info, sha256, write_result

USER, PASSWORD = "robin", "zy-1"  # short: the owner may choose any
DEVICES = {
    "vmware": ["-device", "pvscsi,id=s", "-device", "scsi-hd,drive=d,bus=s.0", "-nic", "user,model=e1000-82545em"],
    "virtualbox": ["-device", "ich9-ahci,id=s", "-device", "ide-hd,drive=d,bus=s.0", "-nic", "user,model=e1000"],
}


SCREEN = 1280, 800


class VM(InstallVM):
    button_area = .5, .7, .9, .92  # in the setup's window, on a smaller screen

    def __init__(self, machine, disk, work, results):
        self.results, self.layout = results, "us"
        self.sock = work / "sock"
        shutil.rmtree(self.sock, ignore_errors=True)
        self.sock.mkdir()
        q, g = self.sock / "qmp", self.sock / "agent"
        self.proc = subprocess.Popen([
            "qemu-system-x86_64", "-m", "4G", "-smp", "4", "-display", "none",
            "-device", f"virtio-vga,xres={SCREEN[0]},yres={SCREEN[1]}",
            *(["-accel", "kvm", "-cpu", "host"] if KVM else ["-accel", "tcg,thread=multi", "-cpu", "Westmere"]),
            "-drive", f"file={disk},if=none,id=d,cache=unsafe", *DEVICES[machine],
            "-audiodev", "none,id=a", "-device", "intel-hda", "-device", "hda-output,audiodev=a", "-usb", "-device", "usb-tablet",
            "-qmp", f"unix:{q},server=on,wait=off", "-device", "virtio-serial",
            "-chardev", f"socket,path={g},server=on,wait=off,id=ga",
            "-device", "virtserialport,chardev=ga,name=org.qemu.guest_agent.0"])
        try:
            self.qmp_file = self.connect(str(q)).makefile("rw")
            self.qmp_file.readline()
            self.qmp("qmp_capabilities")
            self.agent = self.connect(str(g))
        except BaseException:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait()
            raise

    def click(self, x, y):
        super().click(x * WIDTH / SCREEN[0], y * HEIGHT / SCREEN[1])  # this screen is smaller
        self.qmp("input-send-event", events=[{"type": "abs", "data": {"axis": n, "value": 32767}} for n in "xy"])
        # A button under the pointer has a colour that OCR can't read.


def unpack(machine, package, work):
    """The disk inside the download."""
    subprocess.run(["unzip", "-q", package, "-d", work], check=True)
    if machine == "vmware":
        return work / "Valcon/Valcon.vmdk"
    if shutil.which("VBoxManage"):
        # Takes the machine into VirtualBox's list and out again. Opens the disk, but doesn't start it.
        settings = str(work / "Valcon/Valcon.vbox")
        subprocess.run(["VBoxManage", "registervm", settings], check=True)
        try:
            subprocess.run(["VBoxManage", "showmediuminfo", "disk", str(work / "Valcon/Valcon.vdi")], check=True)
            info = subprocess.run(["VBoxManage", "showvminfo", "Valcon OS", "--machinereadable"],
                                  check=True, capture_output=True, text=True).stdout
        finally:
            subprocess.run(["VBoxManage", "unregistervm", "Valcon OS"], check=True)
        if 'VMState="poweroff"' not in info or "Valcon.vdi" not in info:
            raise SystemExit("VirtualBox can't use this machine:\n" + info)
    return work / "Valcon/Valcon.vdi"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("machine", choices=DEVICES)
    p.add_argument("--file", type=pathlib.Path, help="default: the one in output-desktop/")
    p.add_argument("--no-encrypt", dest="encrypt", action="store_false", help="leave encryption off in the setup")
    p.add_argument("--power-cut", action="store_true", help="switch the machine off while its disk is encrypted")
    p.add_argument("--work", type=pathlib.Path, required=True, help="new folder for the virtual disk")
    p.add_argument("--results", type=pathlib.Path, help="new folder for this run's results and screenshots")
    p.add_argument("--require-checksum", action="store_true", help="refuse an archive without its .sha256")
    a = p.parse_args()
    package = a.file or TOP / f"output-desktop/valcon-{VERSION}-{a.machine}.zip"
    results = a.results or pathlib.Path(__file__).resolve().parent / f"results/vm-{a.machine}{'' if a.encrypt else '-plain'}{'-power-cut' if a.power_cut else ''}"
    results.mkdir(parents=True, exist_ok=a.results is None)
    checks = []
    artifact, vm, complete = None, None, False
    started = time.time()

    def report():
        write_result(results, {
            "file": package.name, "artifact": artifact, "machine": a.machine,
            "encrypt": a.encrypt, "power_cut": a.power_cut, "kvm": KVM,
            "seconds": round(time.time() - started), "complete": complete,
            "passed": complete and all(c["passed"] for c in checks),
            "checks": checks if checks else [
                {"check": "The test ran to the end", "passed": False, "detail": "Not completed"}],
        })

    # A previous passing result must not survive an interrupted new attempt.
    report()

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    def drawn(timeout=120):
        """Wait for the desktop's wallpaper. The display is black until then."""
        end, shot = time.time() + timeout * SLOW, str(vm.sock / "eyes.png")
        while time.time() < end:
            vm.qmp("screendump", filename=shot, format="png")
            if ImageStat.Stat(Image.open(shot).convert("L")).mean[0] > 10:
                return True
            time.sleep(2)
        return False

    def log_in(number):
        for _ in range(100 * SLOW):
            if vm.sh("pgrep -f sddm-greeter")[0] == 0:
                break
            time.sleep(2)
        vm.wait_text("Password", timeout=60)  # until then the startup's animation plays
        time.sleep(3 * SLOW)
        vm.screenshot(f"{number}-login")
        vm.type(PASSWORD)
        vm.key("ret")
        ok = wait_desktop(vm, USER) and drawn()
        time.sleep(10 * SLOW)
        vm.screenshot(f"{number + 1}-desktop")
        return ok

    def header(vm):
        return " ".join(vm.sh("cryptsetup luksDump /dev/sda2 | grep -E '^Version|cipher:'")[1].split())

    def open_disk(number):
        """The boot screen asks for the disk's password."""
        vm.wait_text("Enter the passphrase for this disk", timeout=180)
        vm.screenshot(f"disk-password-{number}")
        vm.type(PASSWORD)
        vm.key("ret")

    try:
        artifact = archive_info(package, a.require_checksum)
        report()
        a.work.mkdir(parents=True)
        disk = unpack(a.machine, package, a.work)
        if sha256(package) != artifact["sha256"]:
            raise ValueError("The archive changed while unpacking")
        boot_started = time.time()
        vm = VM(a.machine, disk, a.work, results)
        vm.wait_agent()
        vm.wait_text("Welcome to Valcon", timeout=120)
        check("The setup opens before the desktop", True, f"{time.time() - boot_started:.0f} s after power on")
        vm.screenshot("1-region")
        rc, out = vm.sh("getent shadow | grep -v ':[!*]'; getent passwd 1000")
        check("Nobody can log in before that", not out, out)
        old = header(vm)
        check("The disk is ready to be encrypted", "cipher_null" in old, old)

        # Language, keyboard, time zone
        for _ in range(2):
            vm.key("tab")
        vm.key("ctrl", "a")
        vm.type("kuala")
        time.sleep(1 * SLOW)
        vm.key("down")
        vm.key("ret")
        time.sleep(1 * SLOW)
        vm.screenshot("2-region-chosen")
        vm.press("Next")

        # The account
        vm.wait_text("Make your account", timeout=30)
        vm.type("Robin Tester")
        vm.key("tab")
        vm.key("tab")
        vm.type(PASSWORD)
        vm.key("tab")
        vm.type(PASSWORD)
        time.sleep(1 * SLOW)
        vm.screenshot("3-account")
        vm.key("ret")

        # The disk
        vm.wait_text("Last choices", timeout=30)
        time.sleep(1 * SLOW)
        vm.screenshot("4-protect")
        if a.encrypt:
            vm.key("spc")  # it is off unless turned on
            time.sleep(1 * SLOW)
            vm.screenshot("4-protect-encrypted")
        size = int(vm.sh("lsblk -bdno SIZE /dev/sda2")[1])
        asked = time.time()
        vm.press("Set up Valcon")
        if a.encrypt:
            vm.wait_text("Encrypting the disk", timeout=300)  # makes the start files of both Linux versions first
            vm.screenshot("5-encrypting")
        if a.power_cut:
            time.sleep(30 * SLOW)
            vm.sh("sync")
            vm.proc.kill()
            vm.proc.wait()
            vm = VM(a.machine, disk, a.work, results)
            open_disk(1)
            vm.wait_agent()
            vm.wait_text("Finish protecting the disk", timeout=120)
            check("After a power cut, the password opens the disk and the setup goes on", True)
            vm.screenshot("6-after-power-cut")
            vm.type(PASSWORD)
            vm.key("ret")
        text, _ = vm.wait_text("Valcon is yours", "did not work", timeout=900)
        check("The setup finishes", text == "Valcon is yours", f"{time.time() - asked:.0f} s, the disk part had {size / 2**30:.1f} GiB")
        vm.screenshot("7-ready")
        new = header(vm)
        if a.encrypt:
            check("The disk is encrypted with AES and a new key", "aes-xts-plain64" in new and "null" not in new
                  and vm.sh("printf valcon | cryptsetup open --test-passphrase --key-file - /dev/sda2")[0] != 0
                  and vm.sh(f"printf %s '{PASSWORD}' | cryptsetup open --test-passphrase --key-file - /dev/sda2")[0] == 0, new)
            rc, out = vm.sh("cryptsetup luksDump --dump-json-metadata /dev/sda2")
            slots = json.loads(out)["keyslots"]
            check("One password opens it, with a slow key derivation", [s["kdf"]["type"] for s in slots.values()] == ["argon2id"])
        vm.key("ret")

        check("The owner logs in with the new password", log_in(8))
        if vm.sh("command -v valcon-backup")[0] == 0:
            window = f"pgrep -u {USER} -f '^/usr/bin/python3 -I /usr/bin/valcon-backup$'"
            early = vm.sh(window)[0] == 0
            vm.sh("pkill -f '^/usr/bin/python3 /usr/bin/valcon-welcome'")
            for _ in range(30 * SLOW):
                if opened := vm.sh(window)[0] == 0:
                    break
                time.sleep(2)
            time.sleep(8 * SLOW)
            vm.screenshot("9-backup")
            check("The backup opens after the welcome tour", opened and not early and vm.find("Backup"))
        check("The time zone is the chosen one", vm.sh("date +%Z%z; readlink /etc/localtime")[1].endswith("Asia/Kuala_Lumpur"))
        rc, left = vm.sh("ls -d /etc/sudoers.d/valcon-setup /etc/sddm.conf.d/90-* /etc/valcon-disk/state /run/valcon-setup-keys/* "
                         "/usr/share/wayland-sessions/valcon-* /etc/calamares /usr/lib/live /var/lib/valcon-setup 2>/dev/null; "
                         "getent passwd valcon-setup valcon")
        check("The setup, its account and the installer are gone", not left, left)
        rc, out = vm.sh("echo '{}' | /usr/lib/valcon-setup/apply 2>&1")
        check("The setup refuses to run again", rc != 0 and "finished already" in out, out)
        check("Administration needs the password", vm.sh("sudo -n true", user=USER)[0] != 0
              and vm.sh(f"echo {PASSWORD} | sudo -S -p '' id -u", user=USER)[1].endswith("0"))
        rc, out = vm.sh("nmcli -g STATE general; ping -c1 -W5 10.0.2.2 >/dev/null && echo reachable")
        check("The network works", "connected" in out and "reachable" in out, out.replace("\n", " "))
        check("Updates write the boot menu to this disk",
              vm.sh("debconf-show grub-pc | grep install_devices:")[1].endswith("/dev/sda") and
              vm.sh("findmnt -no SOURCE /boot")[1] == "/dev/sda1", vm.sh("findmnt -no SOURCE,SIZE / /boot")[1])
        rc, out = vm.sh("df --output=size -BG / | tail -1")
        check("The system has the whole disk", int(out.strip(" G")) > 55, out)
        rc, failed = vm.sh("systemctl --failed --plain --no-legend")
        check("No service failed", not failed, failed)
        rc, out = vm.sh("ss -Hltun | grep -v '127\\.0\\.0\\.\\|\\[::1\\]'")
        check("Nothing listens on the network, apart from address setup", all(":68 " in l or ":546 " in l or ":5353 " in l
              for l in out.splitlines()), out)
        check("Security updates install by themselves", vm.sh(
            "systemctl is-enabled unattended-upgrades apt-daily-upgrade.timer && grep 'Unattended-Upgrade \"1\"' /etc/apt/apt.conf.d/20auto-upgrades")[0] == 0)
        rc, first = vm.sh("cat /etc/machine-id; lspci -k | grep -A3 VGA; cat /sys/class/drm/*/modes | head -1; systemd-detect-virt")
        (results / "system.txt").write_text(first + "\n")

        vm.sh("echo kept > ~/kept.txt; sync", user=USER)
        for start in (2, 3):  # what is wrong at the second start may not show at the first
            if start == 3:  # and with this one the system goes back to how it was a moment ago
                rc, out = vm.sh("valcon-undo save test && touch /etc/changed-later && valcon-undo back")
                check("Undo keeps the system as it is", rc == 0, out)
            vm.sh("(sleep 1; systemctl reboot) >/dev/null 2>&1 &")
            time.sleep(10 * SLOW)
            if a.encrypt:
                open_disk(start)
            vm.wait_agent()
            check(f"Start {start} asks for the password and opens the desktop", log_in(6 + 2 * start))
        # The check that can stand still in a slow machine is off at every start, also from the entries for going back.
        starts = vm.sh("journalctl -q --no-pager -o cat -k -b all | grep '^Command line:'")[1].splitlines()
        now = vm.sh("cat /proc/cmdline")[1]
        entries = vm.sh("grep -h '^[[:space:]]*linux[[:space:]]' /boot/grub/grub.cfg /boot/valcon-undo/*/grub.cfg")[1].splitlines()
        off = "tsc=nowatchdog"
        check("Every start leaves out the kernel's check of its clocks", all(off in l for l in [now, *starts, *entries]) and entries,
              f"{len(starts)} starts in the journal, {len(entries)} entries in the start menus")
        rc, out = vm.sh("journalctl -q --no-pager -o cat | grep '[t]o break ordering cycle' | sort | uniq -c")
        check("No service was left out because its order is a loop", not out, out)
        check("Files are still there after a restart", vm.sh("cat ~/kept.txt", user=USER)[1] == "kept")
        rc, out = vm.sh("cat /var/lib/valcon-undo/last.json; ls /etc/changed-later")
        check("Undo took the system back", rc != 0 and '"ok": true' in out and '"problems": []' in out, out)
        rc, out = vm.sh("stat -c %a /root /var/tmp")  # both are subvolumes of their own
        check("Private and shared folders have the right permissions", out.split() == ["700", "1777"], out)
        vm.sh("(sleep 1; systemctl poweroff) >/dev/null 2>&1 &")
        vm.proc.wait(timeout=90 * SLOW)
        check("It shuts down", True)
        complete = True
    except (Exception, SystemExit, KeyboardInterrupt) as error:
        check("The test ran to the end", False, repr(error))
        if vm is not None and vm.proc.poll() is None:
            with contextlib.suppress(Exception):
                vm.screenshot("failed")
    finally:
        try:
            if vm is not None and vm.proc.poll() is None:
                vm.proc.kill()
                vm.proc.wait()
        finally:
            report()
    sys.exit(not (complete and all(c["passed"] for c in checks)))


if __name__ == "__main__":
    main()
