#!/usr/bin/env python3
"""Cut the power during updates and while going back, hundreds of times, without a virtual machine.

    sudo python3 undo_power_test.py --base DIR --work DIR [--cuts 60] [--only update|back|steps|full]

DIR in --base is the small Debian that undo_base.sh makes. See power_cut.py for --work.
Needs grub-editenv.
A system with the files of undo/ runs apt on a recorded disk. After each cut the next start is played
through, with the real script of the initramfs and the real valcon-undo. Whatever the moment, the
system must then be whole, either before or after the update, and the owner's data must be there.
"""
import argparse, pathlib, random, shutil, subprocess, sys, time

from power_cut import MIB, Recording, clone, loops, run

UNDO = pathlib.Path(__file__).resolve().parents[1] / "undo/includes"
BOOT, ROOT = (MIB, 300 * MIB), (301 * MIB, 5000 * MIB)
VOLUMES = {"@": "", "@home": "home", "@cache": "var/cache", "@log": "var/log"}
KERNEL = "6.12-demo"
FILES = 1200


def demo(folder, version):
    """An update as large as a normal one: many files, a kernel, and an initramfs that a script makes."""
    d = folder / f"demo-{version}"
    dice = random.Random(version)
    for n in range(FILES):
        f = d / f"usr/lib/demo/{n % 40}/{n}"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"{version}\n" + "x" * dice.randrange(100, 30000) + "\n")
    (d / "boot").mkdir()
    for kernel in (KERNEL, "6.13-demo")[:version]:
        (d / f"usr/lib/modules/{kernel}").mkdir(parents=True)
    (d / f"boot/vmlinuz-{KERNEL}").write_text(f"{version}\n" + "k" * 3 * MIB)
    if version == 2:
        (d / "boot/vmlinuz-6.13-demo").write_text("2\n")
    (d / "DEBIAN").mkdir()
    (d / "DEBIAN/control").write_text(f"Package: demo\nVersion: {version}\nArchitecture: all\nMaintainer: test\nDescription: test\n")
    (d / "DEBIAN/postinst").write_text(f"""#!/bin/sh
set -e
mkdir -p /var/lib/demo && echo half > /var/lib/demo/state && sync -f /var/lib/demo/state   # as a database would
cd /boot; {{ echo {version}; head -c 9000000 /dev/zero; }} > initrd.img-{KERNEL}.new; mv initrd.img-{KERNEL}.new initrd.img-{KERNEL}
[ {version} = 1 ] || {{ echo 2 > initrd.img-6.13-demo; sleep .3; }}
k=$(ls /boot/vmlinuz-* | sort -V | tail -1); v=${{k#/boot/vmlinuz-}}
printf 'menuentry x {{\\n\\tlinux /vmlinuz-%s root=x ro\\n\\tinitrd /initrd.img-%s\\n}}\\n' $v $v > /boot/grub/grub.cfg.new
sync /boot/grub/grub.cfg.new; mv /boot/grub/grub.cfg.new /boot/grub/grub.cfg
echo {version} > /var/lib/demo/state
""")
    (d / "DEBIAN/postinst").chmod(0o755)
    run("dpkg-deb", "--root-owner-group", "-Znone", "-b", d, folder / f"demo_{version}.deb")
    shutil.rmtree(d)


class System:
    """The system on a disk. Each inside() has a /run of its own, as after a start."""

    base = None

    def __init__(self, work, disk):
        self.work, self.disk = work, disk
        self.top = work / "top"
        self.top.mkdir(exist_ok=True)

    def __enter__(self):
        self.context = loops(self.disk, [BOOT, ROOT])
        self.boot, self.root = self.context.__enter__()
        return self

    def __exit__(self, *e):
        self.context.__exit__(*e)

    def inside(self, script, check=True):
        """Run a script in the started system, as in a machine: its root is that of process 1."""
        mounts = "\n".join(f"mount -o subvol={v},noatime,compress=zstd:1 {self.root} {self.top}/{p}" for v, p in VOLUMES.items())
        outer = f"""set -e
{mounts}
mount -o noatime {self.boot} {self.top}/boot
cd {self.top}
mount -t proc proc proc; mount --rbind /dev dev; mount -t tmpfs run run; mount -t tmpfs tmp tmp
mkdir run/valcon-undo; printf valcon > run/valcon-undo/started-by
mkdir -p run/old; pivot_root . run/old; umount -l /run/old
exec env -i PATH=/usr/sbin:/usr/bin LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive bash -c "$1"
"""
        done = subprocess.run(["unshare", "--mount", "--pid", "--fork", "--net", "--propagation", "private", "bash", "-c", outer, "x", script],
                              capture_output=True, text=True)
        if check and done.returncode:
            raise RuntimeError(done.stdout[-2000:] + done.stderr[-2000:])
        return done.stdout + done.stderr

    def look(self, script):
        """Run a script with the top of the disk at $1 and the boot partition at $2, for tests from outside."""
        return subprocess.run(["unshare", "--mount", "--propagation", "private", "bash", "-c", f"""set -e
mkdir -p {self.work}/a {self.work}/b
mount -o subvolid=5 {self.root} {self.work}/a; mount {self.boot} {self.work}/b; set +e
set -- {self.work}/a {self.work}/b; """ + script], capture_output=True, text=True).stdout

    def grubenv(self):
        text = self.look("cat $2/grub/grubenv")
        return dict(l.split("=", 1) for l in text.splitlines() if "=" in l and l[0] != "#")

    def initramfs(self, number, stop=""):
        """The script of the initramfs, with the tools that are there. The power goes before the line that starts with "stop"."""
        text = (UNDO / "usr/share/initramfs-tools/scripts/local-premount/valcon-undo").read_text()
        if stop:
            assert text.count("\n" + stop) == 1, stop
            text = text.replace("\n" + stop, "\nsync; exit 0\n" + stop)
        text = text.replace("/proc/cmdline", "/run/cmdline")
        text = text.replace(". /scripts/functions", f"log_failure_msg() {{ echo \"$1\"; }}; blkid() {{ echo {self.boot}; }}; ROOT={self.root}")
        return subprocess.run(["unshare", "--mount", "--propagation", "private", "sh", "-c", f"""set -e
cd {self.base}; mount --rbind /dev dev; mount -t proc proc proc; mount -t tmpfs run run
echo valcon.undo={number} valcon.boot=x > run/cmdline
exec env -i PATH=/run/bin:/usr/sbin:/usr/bin chroot . busybox sh -c 'mkdir /run/bin; busybox --install -s /run/bin; rm /run/bin/mount /run/bin/umount; eval "$1"' x "$1" """, "x", text],
                              capture_output=True, text=True)

    def start(self, again=None):
        """What the start menu, the initramfs and valcon-undo-finish.service do. Gives the kernel's version, or None without a system."""
        chosen = self.grubenv()
        number = chosen.get("valcon_updating")
        if next_entry := chosen.get("next_entry"):
            number = next_entry.rpartition("-")[2]
            self.look("grub-editenv $2/grub/grubenv unset next_entry; umount $2")
        number = again or number
        if number:
            if f"--id valcon-undo-{number} " not in self.look("cat $2/grub/valcon-undo.cfg"):
                return f"no entry {number} in the menu"
            done = self.initramfs(number)
            if done.returncode or done.stdout or done.stderr:
                return f"initramfs: {done.stdout}{done.stderr}"
        if "yes" not in self.look("[ -d $1/@/usr ] && echo yes"):
            return "no system"
        out = self.inside("[ ! -e /var/lib/valcon-undo/result ] || valcon-undo after-undo")
        return out.strip()


STATE = """
cat /usr/lib/demo/*/* 2>/dev/null | grep -ax '[12]' | sort | uniq -c | tr -s ' ' ; echo --
dpkg-query -W -f '${Version} ${db:Status-Status}\n' demo; dpkg --audit; cat /var/lib/demo/state
for f in /boot/vmlinuz-* /boot/initrd.img-*; do echo ${f#/boot/} $(head -c1 $f) $(stat -c %s $f); done; grep -o 'vmlinuz-[^ ]*' /boot/grub/grub.cfg
echo -- ; cat /home/later /etc/hosts /usr/local/bin/x /var/lib/db/rows 2>&1; getent shadow robin | cut -d: -f2; ls /boot/valcon-undo
"""


def is_whole(text):
    """1 or 2 for the version of a whole system, or None."""
    files, system, _ = text.split("--\n", 2)
    # Cut off before the switch, the newer system can have the earlier files of a kernel with the same name. It starts with them.
    if files.split() == [str(FILES), "2"] and "vmlinuz-6.13-demo 2" in system:
        system = system.replace(f"-{KERNEL} 1 ", f"-{KERNEL} 2 ")
    for v in (1, 2):
        kernels = [f"vmlinuz-{KERNEL} {v} {3 * MIB + 2}"] + ["vmlinuz-6.13-demo 2 2"] * (v == 2)
        kernels += [f"initrd.img-{KERNEL} {v} 9000002"] + ["initrd.img-6.13-demo 2 2"] * (v == 2)
        want = [f"{v} installed", str(v), *kernels, "vmlinuz-6.13-demo" if v == 2 else f"vmlinuz-{KERNEL}"]
        if files.split() == [str(FILES), str(v)] and system.split("\n")[:-1] == want:
            return v
    return None


def make_disk(a, disk):
    disk.unlink(missing_ok=True)
    run("truncate", "-s", 5400 * MIB, disk)
    packages = a.work / "packages"
    shutil.rmtree(packages, ignore_errors=True)
    packages.mkdir()
    for v in (1, 2):
        demo(packages, v)
    with System(a.work, disk) as s:
        run("mkfs.ext4", "-q", s.boot)
        run("mkfs.btrfs", "-q", s.root)
        top = a.work / "a"
        top.mkdir(exist_ok=True)
        run("mount", s.root, top)
        try:
            for v in VOLUMES:
                run("btrfs", "subvolume", "create", top / v)
            # Not tar: some containers don't let it make links that lead out of the folder.
            run("cp", "-a", "-T", a.base, top / "@")
            run("sh", "-c", f"cd {top}/@ && rm -rf boot/* usr/lib/modules/* var/cache/* var/log/* home/*")
            run("cp", "-r", UNDO, a.work / "undo")
            run("sh", "-c", f"cp -r {a.work}/undo/. {top}/@/; rm -r {a.work}/undo; cp -r {packages} {top}/@home/packages")
        finally:
            run("umount", top)
        s.inside("""set -e
chmod +x /usr/bin/valcon-undo /usr/lib/valcon-undo/dpkg /etc/kernel/preinst.d/valcon-undo; mkdir -p /boot/grub; grub-editenv create; touch /boot/grub/grub.cfg
useradd -M robin; echo 'robin:first' | chpasswd
mkdir -p /var/lib/apt/lists/partial /var/cache/apt/archives/partial; apt-get purge -y 'linux-image-*' initramfs-tools >/dev/null 2>&1; rm -f /boot/vmlinuz* /boot/initrd*
apt-get install -y /home/packages/demo_1.deb
valcon-undo delete 1""")


# What the owner does after the update, before going back
LATER = """echo mine > /home/later; echo 10.0.0.5 target >> /etc/hosts; echo tool > /usr/local/bin/x; echo 'robin:second' | chpasswd
useradd -r db; install -d -o db -m 700 /var/lib/db; echo rows > /var/lib/db/rows; getent shadow robin | cut -d: -f2 > /home/hash; sync
"""


def kept(text, password):
    """Whether the owner's data is there."""
    last = text.split("--\n", 2)[2]
    return last.startswith("mine\n") and "10.0.0.5 target" in last and "\ntool\nrows\n" in last and password in last


def state_of(s, said):
    """What is wrong after the start, or None. Gives the version of the system too."""
    text = s.inside(STATE, check=False) if "no system" not in said else said
    version = is_whole(text) if text.count("--\n") >= 2 else None
    return version, text


def start_again(s, point, again=None):
    """The next start. When it finds no system, the owner chooses the same entry once more."""
    said = s.start(again)
    return s.start(point) if said == "no system" else said


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=pathlib.Path, required=True)
    p.add_argument("--work", type=pathlib.Path, required=True)
    p.add_argument("--cuts", type=int, default=60)
    p.add_argument("--only", choices=("update", "back", "steps", "full"))
    a = p.parse_args()
    a.work, System.base = a.work.resolve(), a.base.resolve()
    a.work.mkdir(exist_ok=True)
    disk, updated, cut_disk = (a.work / n for n in ("disk", "updated", "cut"))
    began, bad = time.time(), 0

    def report(name, faults, number):
        nonlocal bad
        bad += len(faults)
        print(f"{'FAIL' if faults else 'PASS'} {name}: {number - len(faults)} of {number} ({time.time() - began:.0f} s)", flush=True)
        for where, (what, text) in faults.items():
            print("  ", where, what, "\n" + text[:900])

    make_disk(a, disk)

    # During an update, and in the second after it
    with Recording(a.work, disk) as r, System(a.work, r.path) as s:
        r.mark("start")
        s.inside("apt-get install -y /home/packages/demo_2.deb; sleep 1")
        r.mark("done")
    clone(r.live, updated)
    if a.only in (None, "update"):
        faults, found, cuts = {}, {}, r.cuts("start", "done", a.cuts)
        for cut, after in r.disks_after_a_cut(cuts):
            with System(a.work, after) as s:
                undone = "valcon_updating" in s.grubenv()
                said = s.start()
                version, text = state_of(s, said)
            found[undone, version] = found.get((undone, version), 0) + 1
            if said or not version or undone and version != 1:
                faults[cut] = f"version {version}, undone: {undone}, {said}", text
        report("cut during an update: the system is whole", faults, len(cuts))
        print("   " + ", ".join(f"{n} {'undone by itself' if u else 'left alone'}, version {v}" for (u, v), n in found.items()))

    # While going back. The next start goes on by itself, or the owner chooses the same entry again.
    with System(a.work, updated) as s:
        s.inside(LATER + "valcon-undo back")
        point = s.grubenv()["next_entry"].rpartition("-")[2]
        password = s.inside("cat /home/hash").strip()

    def judge(s, said, faults, where):
        version, text = state_of(s, said)
        if said or not version or not kept(text, password):
            faults[where] = f"version {version}, the owner's data is there: {kept(text, password) if version else '?'}, {said}", text

    if a.only in (None, "back"):
        with Recording(a.work, updated) as r, System(a.work, r.path) as s:
            r.mark("start")
            assert not s.start(), "going back without a cut"
            r.mark("done")
        faults, cuts = {}, r.cuts("start", "done", a.cuts)
        for cut, after in r.disks_after_a_cut(cuts):
            clone(after, cut_disk)
            for again in (None, point):
                clone(cut_disk, after)
                with System(a.work, after) as s:
                    judge(s, start_again(s, point, again), faults, (cut, "chosen again" if again else "goes on"))
        report("cut while going back: the system is whole and the owner's data is there", faults, 2 * len(cuts))

    # At each step of the switch, which is too short to be hit by chance. All combinations of two cuts.
    if a.only in (None, "steps"):
        steps = {"before the switch": "if [ -d $top/@ ]; then\n\tmv", "between the two names": "if ! mv $top/@new",
                 "before the start menu": "mv -f $boot/grub/grub.cfg.valcon-undo",
                 "before the kernels": "for f in $boot/vmlinuz-* $boot/initrd.img-* $boot/config-* $boot/System.map-*; do\n\t[ -e",
                 "after the switch": ""}
        faults = {}
        for first in steps:
            for second in (None, *steps):
                clone(updated, cut_disk)
                with System(a.work, cut_disk) as s:
                    s.look("grub-editenv $2/grub/grubenv unset next_entry")
                    s.initramfs(point, steps[first])
                    if second:
                        s.initramfs(point, steps[second])
                    judge(s, start_again(s, point), faults, (first, second))
        report("cut at each step of the switch, once and twice", faults, len(steps) * (len(steps) + 1))

    # Going back when not a byte is free, as after an update that filled the disk. What fills it doesn't get smaller when it is compressed.
    if a.only in (None, "full"):
        clone(updated, cut_disk)
        faults = {}
        with System(a.work, cut_disk) as s:
            s.inside("for n in 1 2 3; do cat /dev/urandom > /home/fill$n; sync; done", check=False)
            free = s.inside("echo x > /etc/probe", check=False)
            if "No space left" not in free:
                faults["filling the disk"] = f"it still takes files: {free}", ""
            judge(s, s.start(), faults, "going back")
        report("going back on a full disk", faults, 1)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
