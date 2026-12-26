#!/usr/bin/env python3
"""Break a small Debian system with bad updates in QEMU, and go back.

    sudo python3 undo_test.py --base DIR --work DIR [--encrypt] [--firmware uefi] [--locked]

DIR in --base is an unpacked Debian 13 with a kernel and GRUB; undo_base.sh makes it. A
first virtual machine installs it on a virtual disk, laid out from the installer's own
mount.conf, so nothing on this computer is mounted. The checks talk to the system through
its guest agent, and to the boot menu through a serial line. With --locked, everything runs
with the start menu locked, after a look at the lock itself. install_test.py checks the full image.
"""
import argparse, json, os, pathlib, re, shutil, subprocess, sys, threading, time

import yaml

import install_test

HERE = pathlib.Path(__file__).resolve().parent
DESKTOP = HERE.parent
MOUNTS = DESKTOP / "installer/includes/etc/calamares/modules/mount.conf"
PASSPHRASE = "open sesame 77"
MENU_TITLE = "Undo an update"


def run(*command, **options):
    return subprocess.run([str(c) for c in command], check=True, capture_output=True, text=True, **options).stdout.strip()


def package(folder, name, version, files, postinst="", depends=""):
    """Build a small .deb."""
    d = folder / f"{name}_{version}"
    (d / "DEBIAN").mkdir(parents=True)
    (d / "DEBIAN/control").write_text(f"Package: {name}\nVersion: {version}\nArchitecture: all\nMaintainer: test\n"
                                      f"{depends}Description: test\n")
    for path, text in files.items():
        (d / path).parent.mkdir(parents=True, exist_ok=True)
        (d / path).write_text(text)
    if postinst:
        (d / "DEBIAN/postinst").write_text("#!/bin/sh\nset -e\n" + postinst)
        (d / "DEBIAN/postinst").chmod(0o755)
    run("dpkg-deb", "--root-owner-group", "-b", d, folder)
    shutil.rmtree(d)


def repository(target):
    """Packages with good and bad versions. 'publish' in the guest offers the next ones."""
    for stage in ("1", "2", "3"):
        repo = target / "opt/repo" / stage
        repo.mkdir(parents=True)
        package(repo, "demo-app", f"{stage}.0", {"usr/share/demo-app/version": stage + "\n"},
                "waits() { grep -q eatmydata /proc/$1/maps && echo no || echo yes; }\n"
                "echo \"dpkg waits: $(waits $PPID), its scripts: $(waits $$)\" > /usr/share/demo-app/waits\n"
                "while [ -e /run/wait ]; do sleep 1; done\n")
        package(repo, "demo-tool", f"{stage}.0", {"usr/share/demo-tool/x": stage})
        if stage == "2":  # an update after which nothing starts: no init, and a broken newer kernel
            package(repo, "demo-boot", "2.0", {"usr/share/demo-boot/x": "2"},
                    "cp /boot/vmlinuz-6* /boot/vmlinuz-9.9.9-bad\ntruncate -s 3M /boot/vmlinuz-9.9.9-bad\n"
                    "echo broken > /boot/initrd.img-9.9.9-bad\nrm -f /boot/initrd.img-6*\n"
                    "mv /usr/lib/systemd/systemd /usr/lib/systemd/systemd.bad\nupdate-grub\n")
        else:
            package(repo, "demo-boot", f"{stage}.0", {"usr/share/demo-boot/x": stage})
        run("sh", "-c", "apt-ftparchive packages . > Packages && "
            "apt-ftparchive -o APT::FTPArchive::Release::Origin=Demo -o APT::FTPArchive::Release::Suite=demo release . > Release", cwd=repo)
    (target / "etc/apt/apt.conf.d").mkdir(parents=True)
    (target / "etc/apt/sources.list").write_text("deb [trusted=yes] file:/opt/repo/now ./\n")
    (target / "etc/apt/apt.conf.d/52demo").write_text(
        '#clear Unattended-Upgrade::Origins-Pattern;\nUnattended-Upgrade::Origins-Pattern { "origin=Demo"; };\n')


def make_disk(a):
    """A disk like the installer makes it, with the base system and the files of undo/ on it."""
    config = yaml.safe_load(MOUNTS.read_text())
    options = next(",".join(o["options"]) for o in config["mountOptions"] if o["filesystem"] == "btrfs")
    volumes = config["btrfsSubvolumes"]
    extra = a.work / "src"
    shutil.rmtree(extra, ignore_errors=True)
    extra.mkdir()
    shutil.copytree(DESKTOP / "undo", extra / "undo")
    repository(extra / "system")
    for path in ("etc/grub.d/46_valcon-lock", "usr/lib/valcon-settings/start-lock"):
        (extra / "system" / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DESKTOP / "settings/includes" / path, extra / "system" / path)
    # Stands in for the VPN block of valcon-privacy, which looks for the owner's choice early in the start.
    block = extra / "system/usr/lib/systemd/system/valcon-privacy-block.service"
    block.parent.mkdir(parents=True)
    block.write_text("[Unit]\nDefaultDependencies=no\nAfter=local-fs.target\nConditionPathExists=/etc/valcon-privacy/block.json\n"
                     "[Service]\nType=oneshot\nExecStart=/usr/bin/touch /run/blocked\n[Install]\nWantedBy=multi-user.target\n")
    # And these for a firewall, SSH and Samba. Each leaves a mark when it starts.
    for name in ("firewalld", "smbd", "ssh"):
        block.with_name(f"{name}.service").write_text(f"[Service]\nType=oneshot\nExecStart=/usr/bin/touch /run/started-{name}\n"
                                                      "RemainAfterExit=yes\n[Install]\nWantedBy=multi-user.target\n")
    first = "size=300M,type=uefi" if a.firmware == "uefi" else "size=2M,type=21686148-6449-6E6F-744E-656564454649"
    grub = "grub-install --target=i386-pc /dev/vdb" if a.firmware == "bios" else \
        "grub-install --target=x86_64-efi --no-nvram --force-extra-removable; mkdir -p /boot/efi/EFI/debian; cp -n /boot/efi/EFI/*/grub.cfg /boot/efi/EFI/debian/ || true"
    (extra / "install.sh").write_text(f"""set -ex
export PATH=/usr/sbin:/usr/bin LC_ALL=C.UTF-8
printf 'label: gpt\n{first}\nsize=2G\n,\n' | sfdisk /dev/vdb
udevadm settle
root=/dev/vdb3 mapper=
if [ {int(a.encrypt)} = 1 ]; then
	printf '{PASSPHRASE}' | cryptsetup luksFormat -q --type luks2 --pbkdf-memory 65536 --pbkdf-force-iterations 4 $root -
	printf '{PASSPHRASE}' | cryptsetup open $root undo-test -d -
	mapper=$(blkid -s UUID -o value $root) root=/dev/mapper/undo-test
fi
mkfs.btrfs -q $root; mkfs.ext4 -q /dev/vdb2
t=/mnt; mount $root $t
for v in {' '.join(v['subvolume'] for v in volumes)}; do btrfs subvolume create $t$v; done
umount $t
device=$root; [ -n "$mapper" ] || device=UUID=$(blkid -s UUID -o value $root)
while read -r point volume; do
	mkdir -p $t$point
	mount -o subvol=$volume,{options} $root $t$point
	echo "$device $point btrfs subvol=$volume,{options} 0 0" >> /tmp/fstab
done <<-EOF
{chr(10).join(v['mountPoint'] + ' ' + v['subvolume'] for v in volumes)}
EOF
mkdir $t/boot; mount /dev/vdb2 $t/boot
echo "UUID=$(blkid -s UUID -o value /dev/vdb2) /boot ext4 defaults,noatime 0 2" >> /tmp/fstab
if [ {a.firmware} = uefi ]; then
	mkfs.vfat /dev/vdb1; mkdir $t/boot/efi; mount /dev/vdb1 $t/boot/efi
	echo "UUID=$(blkid -s UUID -o value /dev/vdb1) /boot/efi vfat umask=0077 0 2" >> /tmp/fstab
fi
tar -C / --one-file-system --exclude=./src --exclude=./tmp/* --exclude=./var/log/journal -cf - . | tar -C $t -xf -
cp -r /src/undo/includes/. /src/system/. $t
cp /tmp/fstab $t/etc/fstab
[ -z "$mapper" ] || echo "undo-test UUID=$mapper none luks" > $t/etc/crypttab
echo undotest > $t/etc/hostname
cat > $t/etc/default/grub <<-EOF
	GRUB_DISTRIBUTOR="Valcon OS"
	GRUB_TIMEOUT=0
	GRUB_TIMEOUT_STYLE=hidden
	GRUB_CMDLINE_LINUX_DEFAULT="quiet"
	GRUB_CMDLINE_LINUX="console=ttyS0,115200"
	GRUB_TERMINAL="serial console"
	GRUB_SERIAL_COMMAND="serial --speed=115200"
	GRUB_DISABLE_OS_PROBER=true
EOF
for d in dev proc sys; do mount --bind /$d $t/$d; done
cp /src/undo/hooks/*.chroot $t/tmp/hook
cat > $t/tmp/setup <<-'EOF'
	set -ex
	sh /tmp/hook
	systemctl enable valcon-privacy-block ssh
	useradd -m -s /bin/bash -G audio robin
	echo robin:first-password | chpasswd
	ln -s 1 /opt/repo/now
	apt-get update
	apt-get install -y demo-app demo-boot demo-tool
	grep 'dpkg waits: yes' /usr/share/demo-app/waits
	{grub}
	update-initramfs -u -k all
	update-grub
	systemctl disable apt-daily.timer apt-daily-upgrade.timer
EOF
chroot $t sh /tmp/setup
sync
umount -R $t
[ -z "$mapper" ] || cryptsetup close undo-test
""")
    base = a.work / "base.img"
    base.unlink(missing_ok=True)
    run("truncate", "-s", "3G", base)
    tree = a.work / "tree"
    shutil.rmtree(tree, ignore_errors=True)
    run("cp", "-al", a.base, tree)
    shutil.move(extra, tree / "src")
    run("mkfs.ext4", "-q", "-d", tree, base)
    kernel, initrd = (next((a.base / "boot").glob(n)) for n in ("vmlinuz-*", "initrd.img-*"))
    a.disk.unlink(missing_ok=True)
    run("truncate", "-s", "12G", a.disk)
    vm = VM(a, ["-kernel", str(kernel), "-initrd", str(initrd), "-append", "root=/dev/vda rw quiet console=ttyS0",
                "-drive", f"file={base},if=virtio,format=raw,cache=unsafe"])
    try:
        vm.wait_agent()
        rc, out = vm.sh("sh /src/install.sh > /src/log 2>&1; echo $?; tail -n 40 /src/log", timeout=1500)
        if not out.startswith("0"):
            raise RuntimeError(out)
        vm.sh("(sleep 1; systemctl poweroff) >/dev/null 2>&1 &")
        vm.proc.wait(300)
    finally:
        vm.proc.kill()
        vm.proc.wait()
        base.unlink()
        shutil.rmtree(tree)


class VM(install_test.VM):
    def __init__(self, a, first=()):
        self.sock = a.work / "sock"
        shutil.rmtree(self.sock, ignore_errors=True)
        self.sock.mkdir()
        q, g, s = (self.sock / n for n in ("qmp", "agent", "serial"))
        cmd = ["qemu-system-x86_64", "-m", "2G", "-smp", "2", "-display", "none", "-nic", "none",
               "-qmp", f"unix:{q},server=on,wait=off", "-serial", f"unix:{s},server=on,wait=off",
               "-device", "virtio-serial", "-chardev", f"socket,path={g},server=on,wait=off,id=ga",
               "-device", "virtserialport,chardev=ga,name=org.qemu.guest_agent.0",
               *first, "-drive", f"file={a.disk},if=virtio,format=raw,cache=unsafe"]
        cmd += ["-accel", "kvm", "-cpu", "host"] if install_test.KVM else ["-accel", "tcg,thread=multi", "-cpu", "Nehalem"]
        if a.firmware == "uefi":
            cmd += ["-machine", "q35", "-drive", f"if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
                    "-drive", f"if=pflash,format=raw,file={a.work}/vars.fd"]
        self.passphrase = PASSPHRASE if a.encrypt else None
        self.proc = subprocess.Popen(cmd)
        self.serial = self.connect(str(s))
        self.seen, self.log = "", open(a.work / "serial.log", "a")
        # Always read it: a full serial line stops the guest.
        threading.Thread(target=self.listen, daemon=True).start()
        self.qmp_file = self.connect(str(q)).makefile("rw")
        self.qmp_file.readline()
        self.qmp("qmp_capabilities")
        self.agent = self.connect(str(g))

    def listen(self):
        while data := self.serial.recv(65536).decode(errors="replace"):
            self.log.write(data)
            self.log.flush()
            self.seen += re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", data)

    def expect(self, *texts, timeout=60):
        """Wait until one of the texts appears on the serial line. Returns it."""
        end = time.time() + timeout * install_test.SLOW
        while time.time() < end:
            for text in texts:
                if text in self.seen:
                    self.seen = self.seen.split(text, 1)[1]
                    return text
            if self.proc.poll() is not None:
                raise RuntimeError("the virtual machine stopped")
            time.sleep(0.2)
        raise TimeoutError(f"{texts} did not appear; last: {self.seen[-300:]!r}")

    def wait_up(self):
        """Until the system answers. True if the boot menu showed itself on the way."""
        shown = False
        if self.passphrase:
            shown = self.expect("Advanced options", "unlock disk") == "Advanced options"
            self.unlock(asked=not shown)
        self.wait_agent()
        return shown or "Advanced options" in self.seen

    def unlock(self, asked=False):
        if self.passphrase:
            asked or self.expect("unlock disk")
            self.serial.sendall(self.passphrase.encode() + b"\n")

    def restart(self):
        self.seen = ""
        self.sh("(sleep 1; systemctl reboot) >/dev/null 2>&1 &")
        self.expect("Restarting system")

    def settled(self):
        """Wait until the start counts as a success."""
        for _ in range(90):
            out = self.sh("systemctl show -P SubState valcon-undo-started; grub-editenv /boot/grub/grubenv list")[1]
            if "valcon_starting" not in out and out.startswith("exited"):
                return True
            if out.startswith("failed"):
                break
            time.sleep(1)
        return False

    def crash(self):
        """The reset button, while the boot loader or a broken system runs."""
        self.qmp("system_reset")
        self.seen = ""

    def choose_undo(self, first="Before "):
        """Pick the first entry under "Undo an update" in a boot menu that is on the screen."""
        time.sleep(3)
        for key in (b"\x0e", b"\x0e", b"\r"):  # down, down, enter
            self.serial.sendall(key)
            time.sleep(1)
        self.expect(first)
        time.sleep(3)
        self.serial.sendall(b"\r")

    def keys(self, *keys):
        """Type slowly: GRUB drops what comes too fast."""
        for key in keys:
            self.serial.sendall(key)
            time.sleep(1)

    def undo_list(self):
        return json.loads(self.sh("valcon-undo list --json")[1])


def locked(vm, check):
    """Lock the start menu, try to change an entry, let a start fail, and go back to before the lock."""
    vm.sh("valcon-undo save open")
    rc, code = vm.sh("/usr/lib/valcon-settings/start-lock on")
    check("The start menu locks, and gives a code of 12 digits", rc == 0 and re.fullmatch(r"\d{12}", code), code)
    vm.sh("valcon-undo save works; update-grub")
    rc, out = vm.sh("stat -c %a /boot/grub/grub.cfg /etc/valcon-start/lock; grep -c panic=10 /boot/grub/grub.cfg")
    check("Only an administrator can read the lock, and a new menu keeps it", out.startswith("600\n600\n") and int(out.split()[2]) > 1, out)
    vm.restart()
    check("A locked system starts without a code", not vm.wait_up())
    vm.settled()

    vm.sh("grub-editenv /boot/grub/grubenv set valcon_starting=1; sync")     # the menu shows itself, for longer
    vm.restart()
    vm.expect("Advanced options")
    time.sleep(3)
    for name, keys in (("change an entry", (b"e",)), ("open the command line", (b"c",))):
        vm.seen = ""
        vm.keys(*keys)
        asked = vm.expect("Enter username:", "setparams", "Minimal BASH", timeout=20) == "Enter username:"
        vm.keys(b"1", b"\r", *(b"%d" % n for n in (1, 2, 3)), b"\r")
        vm.expect("Advanced options")       # the menu comes back
        time.sleep(3)
        check(f"Nobody can {name} with a wrong code", asked and "setparams" not in vm.seen and "Minimal BASH" not in vm.seen, vm.seen.strip()[-200:])
    vm.seen = ""
    vm.keys(b"\x0e", b"\x0e", b"\r")
    vm.expect("Before ", "works")
    time.sleep(3)
    vm.seen = ""
    vm.keys(b"e")
    check("Nor in the menu of earlier systems", vm.expect("Enter username:", "setparams", timeout=20) == "Enter username:")
    vm.keys(b"1", b"\r", *(bytes([n]) for n in code.encode()), b"\r")
    check("With the code it opens", vm.expect("setparams", timeout=30))
    vm.crash()
    vm.expect("Advanced options")
    vm.keys(b"\r")
    vm.unlock()
    vm.wait_agent()
    vm.settled()

    # A start that finds no system.
    vm.sh("sed -i 's/ root=[^ ]*/ root=UUID=00000000-0000-0000-0000-000000000000/' /boot/grub/grub.cfg; sync")
    vm.restart()
    vm.unlock()
    check("A start that fails restarts the computer and opens no console",
          vm.expect("Rebooting automatically due to panic", "(initramfs)", timeout=300).startswith("Rebooting"))
    vm.expect("Valcon did not start? Undo an update", timeout=120)
    vm.choose_undo("works")
    vm.unlock()
    vm.wait_agent()
    rc, out = vm.sh("cat /var/lib/valcon-undo/last.json; ls /etc/valcon-start/lock; grep -c 'password_pbkdf2 1' /boot/grub/grub.cfg")
    check("Going back repairs it without the code, and the menu stays locked", rc == 0 and '"ok": true' in out and out.endswith("1"), out)
    vm.settled()

    before = "n=$(valcon-undo list | awk '/ open / {print $1}'); "
    rc, out = vm.sh(before + "grep -c 'password_pbkdf2 1' /boot/valcon-undo/$n/grub.cfg; valcon-undo back $n")
    check("The menu of a system from before the lock got the lock too", rc == 0 and out.startswith("1"), out)
    vm.restart()
    vm.wait_up()
    lock = "cat /etc/valcon-start/lock; grep -o 'grub.pbkdf2.*' /boot/grub/grub.cfg"
    rc, out = vm.sh("grep -c '\"ok\": true' /var/lib/valcon-undo/last.json; " + lock)
    lines = out.split()
    check("Going back to before the lock keeps it", rc == 0 and len(lines) == 3 and lines[1] == lines[2], out)
    rc, out = vm.sh("update-grub 2>/dev/null; " + lock)
    check("And a new menu there has it as well", rc == 0 and out.split()[-2:] == lines[1:], out)
    vm.settled()
    vm.sh("for n in $(valcon-undo list | awk '{print $1}'); do valcon-undo delete $n; done")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=pathlib.Path, required=True)
    p.add_argument("--work", type=pathlib.Path, required=True)
    p.add_argument("--encrypt", action="store_true")
    p.add_argument("--firmware", choices=("bios", "uefi"), default="bios")
    p.add_argument("--locked", action="store_true", help="lock the start menu first")
    p.add_argument("--keep-disk", action="store_true", help="use the disk an earlier run made")
    a = p.parse_args()
    a.base, a.work = a.base.resolve(), a.work.resolve()
    a.work.mkdir(parents=True, exist_ok=True)
    a.disk = a.work / "disk.img"
    (a.work / "serial.log").unlink(missing_ok=True)
    shutil.copy("/usr/share/OVMF/OVMF_VARS_4M.fd", a.work / "vars.fd")
    checks, vm, started = [], None, time.time()

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": str(detail)})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    try:
        if not a.keep_disk:
            make_disk(a)
        print(f"disk ready after {time.time() - started:.0f} s", flush=True)
        vm = VM(a)
        check("The system starts, with the menu hidden", not vm.wait_up())
        check("A good start is recorded", vm.settled(), vm.sh("journalctl -b -u valcon-undo-started --no-pager -o cat | tail -3")[1])
        kernel = vm.sh("uname -r")[1]

        found = vm.undo_list()
        check("Undo is available, and installing the system saved nothing", found["available"] and not found["points"], found)

        if a.locked:
            locked(vm, check)

        # An unwanted update, undone from inside the running system. A snapshot leaves out the subvolume of a container.
        vm.sh("mkdir -p /var/lib/machines; btrfs subvolume create /var/lib/machines/box; echo before > /var/lib/machines/box/x")
        upgrade = "export DEBIAN_FRONTEND=noninteractive; ln -sfn {} /opt/repo/now; apt-get update -qq; "
        rc, out = vm.sh(upgrade.format(2) + "apt-get install -y demo-app 2>&1; valcon-undo list")
        check("The update installs and can be undone", rc == 0 and "Before updating demo-app" in out, out.splitlines()[-1])
        rc, out = vm.sh("cat /usr/share/demo-app/waits; ls -A /run/valcon-undo; grub-editenv /boot/grub/grubenv list")
        check("dpkg does not wait for the disk, and the update counts as finished",
              "dpkg waits: no, its scripts: yes" in out and "updating" not in out, out)
        rc, out = vm.sh("""echo mine > /home/robin/later; echo robin:second-password | chpasswd
useradd -m newcomer; echo newcomer:third-password | chpasswd; usermod -aG video robin
mkdir -p /etc/NetworkManager/system-connections; echo psk > /etc/NetworkManager/system-connections/cafe
mkdir /opt/mine /data /usr/share/words /etc/valcon-privacy; echo tool | tee /opt/mine/x /data/x /usr/share/words/x > /usr/local/bin/x
echo on > /etc/valcon-privacy/block.json; systemctl enable firewalld smbd; systemctl disable ssh
echo after > /var/lib/machines/box/x; mkdir -p /var/cache/apparmor/compiled
useradd -r database; install -d -o database -g database -m 700 /var/lib/database; echo rows > /var/lib/database/t
chown database: /var/lib/database/t; echo 10.0.0.5 target >> /etc/hosts
echo stays > /var/log/later; getent shadow robin newcomer > /home/robin/hashes; echo goes > /etc/later; valcon-undo back""")
        check("'valcon-undo back' prepares it", rc == 0 and "next restart" in out and vm.undo_list()["planned"], out)
        vm.restart()
        vm.wait_up()
        rc, out = vm.sh("cat /usr/share/demo-app/version; dpkg-query -W demo-app; ls /etc/later; cat /var/lib/valcon-undo/last.json")
        check("The restart brings the earlier system back", out.startswith("1\n") and "demo-app\t1.0" in out
              and "No such file" in out and '"ok": true' in out and '"problems": []' in out, out)
        rc, out = vm.sh("cat /home/robin/later /var/log/later /etc/NetworkManager/system-connections/cafe /opt/mine/x /usr/local/bin/x "
                        "/data/x /usr/share/words/x; getent shadow robin newcomer | cmp - /home/robin/hashes && id -nG robin && id newcomer")
        check("Files, own tools, passwords, accounts and Wi-Fi stay as they are now",
              rc == 0 and "mine\nstays\npsk\ntool\ntool\ntool\ntool" in out and "video" in out, out)
        rc, out = vm.sh("cat /var/lib/machines/box/x; stat -c %i /var/lib/machines/box; ls -A /var/cache/apparmor")
        check("A container keeps its subvolume, and AppArmor compiles its rules again", out == "after\n256", out)
        rc, out = vm.sh("cat /var/lib/database/t; stat -c %U:%G:%a /var/lib/database /var/lib/database/t; tail -1 /etc/hosts; pwck -r -q; grpck -r")
        check("So do the data and the account of a service that was added later",
              rc == 0 and out == "rows\ndatabase:database:700\ndatabase:database:644\n10.0.0.5 target", out)
        rc, out = vm.sh("ls /run/blocked; until systemctl -q is-active multi-user.target; do sleep 1; done; ls /run/started-*")
        check("The VPN block and the firewall work from that start on, and SSH stays off",
              out.split() == ["/run/blocked", "/run/started-firewalld"], out)
        before = len(vm.undo_list()["points"])
        rc, out = vm.sh("apt-get update -qq; apt-get -s upgrade | grep ^Inst; unattended-upgrade -v 2>&1 | tail -5; dpkg-query -W 'demo-*'")
        check("The undone version does not come back by itself", "demo-app\t1.0" in out and "Inst demo-app" not in out, out[-300:])
        found = vm.undo_list()
        check("The background updater still installs the others, in small steps that are undone together",
              "demo-boot\t2.0" in out and "demo-tool\t2.0" in out and len(found["points"]) == before + 1
              and {q[0] for q in found["points"][0]["packages"]} == {"demo-boot", "demo-tool"}, found["points"][0])

        # That update broke everything: the default kernel, the init system and the initramfs.
        check("A start is recorded after going back", vm.settled())
        vm.restart()
        time.sleep(15 * install_test.SLOW)
        vm.crash()
        vm.expect("Advanced options", timeout=60)
        check("After a start that failed, the menu shows itself and offers the way back",
              vm.expect("Valcon did not start? Undo an update", timeout=5))
        vm.choose_undo()
        vm.unlock()
        vm.wait_agent()
        rc, out = vm.sh("dpkg-query -W demo-app demo-boot; uname -r; ls /boot; cat /home/robin/later; systemctl --failed --no-legend")
        check("The menu entry repairs a system that no longer starts",
              "demo-boot\t1.0" in out and kernel in out and "9.9.9" not in out and "mine" in out, out)
        check("The repaired start is recorded", vm.settled())
        found = vm.undo_list()
        undone = ["demo-app", "demo-boot", "demo-tool"]
        check("All undone versions are blocked now", found["blocked"] == undone, found["blocked"])
        vm.restart()
        check("The next start is normal, with the menu hidden", not vm.wait_up())
        rc, out = vm.sh("dpkg-query -W demo-boot; ls /boot/vmlinuz*")
        check("It stays repaired", "demo-boot\t1.0" in out and "9.9.9" not in out)

        # The power goes in the middle of an update, before anything was written to the disk for good.
        vm.settled()
        vm.sh(upgrade.format(3) + "touch /run/wait; (apt-get install -y demo-app >/dev/null 2>&1 &)")
        while "half-configured" not in vm.sh("dpkg-query -W -f '${Status}' demo-app")[1]:
            time.sleep(1)
        vm.crash()
        shown = vm.wait_up()
        rc, out = vm.sh("cat /var/lib/valcon-undo/last.json; dpkg-query -W demo-app; dpkg --audit; valcon-undo list --json; "
                        "grub-editenv /boot/grub/grubenv list")
        check("An update that was cut off by a power cut is undone by itself, and may install again",
              not shown and '"interrupted": true' in out and '"problems": []' in out and "demo-app\t1.0" in out
              and f'"blocked": {json.dumps(undone)}' in out and "3.0" not in vm.sh("cat /etc/apt/preferences.d/00-valcon-undo")[1]
              and "valcon_updating" not in out, out)
        vm.settled()
        # The first system that was put aside works, and is needed again below. The two broken
        # ones go, or it would be the next to go, because only the newest 6 stay.
        aside = [q["id"] for q in vm.undo_list()["points"] if q["kind"] == "undo"]
        vm.sh("".join(f"valcon-undo delete {n};" for n in aside[:-1]))

        # Programs such as Discover install updates through PackageKit, at once or during a restart.
        rc, out = vm.sh(upgrade.format(3) + "pkcon refresh force; pkcon -y update demo-tool; dpkg-query -W 'demo-*'", timeout=900)
        found = vm.undo_list()["points"][0]["title"]
        check("Newer versions install as usual, also with PackageKit", "demo-tool\t3.0" in out and "demo-app\t1.0" in out
              and "Before updating demo-tool (" in found, found + "\n" + out[-300:])
        # After a change by apt, PackageKit drops prepared updates every 2 seconds until there is a
        # network. This machine has none, so PackageKit starts anew here.
        rc, out = vm.sh("systemctl stop packagekit; pkcon -y --only-download update; pkcon offline-trigger", timeout=900)
        if rc:
            raise RuntimeError(f"PackageKit did not prepare the updates: {out[-300:]}")
        vm.restart()
        vm.unlock()
        vm.expect("Restarting system", timeout=300)  # by itself, when the updates are in
        shown = vm.wait_up()
        rc, out = vm.sh("dpkg-query -W 'demo-*'; dpkg --audit")
        found = vm.undo_list()
        check("Updates that install during a restart can be undone too", all(f"{n}\t3.0" in out for n in undone) and not shown
              and "and 1 more" in found["points"][0]["title"], found["points"][0]["title"] + "\n" + out)
        check("Nothing is blocked once newer versions are in", not found["blocked"], found["blocked"])

        # Undo the undo: the system that was put aside first.
        rc, out = vm.sh(f"valcon-undo back {aside[-1]}")
        if rc:
            raise RuntimeError(out)
        vm.settled()
        vm.restart()
        vm.wait_up()
        rc, out = vm.sh("dpkg-query -W demo-app; valcon-undo list")
        check("Going back can itself be undone", "demo-app\t2.0" in out, out)
        vm.settled()

        # A power cut in the middle of going back, at the worst moment: the current system is
        # put aside and the earlier one is not in its place yet.
        point = vm.undo_list()["points"][-1]["id"]
        root = "$(findmnt -no SOURCE / | sed 's/\\[.*//')"
        rc, out = vm.sh(f"""set -e; valcon-undo back {point}; echo before-cut > /etc/cut; mount -o subvolid=5 {root} /mnt
old=$(($(ls /mnt/@undo | sort -n | tail -1) + 1)); mkdir /mnt/@undo/$old /boot/valcon-undo/$old
ln /boot/vmlinuz-* /boot/initrd.img-* /boot/valcon-undo/$old; cp /boot/grub/grub.cfg /boot/valcon-undo/$old
echo '{{"time": 1, "kind": "undo", "note": "", "packages": [], "process": []}}' > /mnt/@undo/$old/info.json
btrfs subvolume snapshot /mnt/@undo/{point}/root /mnt/@new; mv /mnt/@ /mnt/@undo/$old/root; sync""")
        vm.crash()
        vm.wait_up()
        rc, out = vm.sh(f"dpkg-query -W demo-app; ls /etc/cut; cat /var/lib/valcon-undo/last.json; mount -o subvolid=5 {root} /mnt; "
                        "ls /mnt; cat /mnt/@undo/*/root/etc/cut; umount /mnt")
        check("Going back survives a power cut in the middle", "demo-app\t1.0" in out and '"ok": true' in out
              and "@new" not in out and "before-cut" in out and "No such file" in out, out)
        vm.settled()

        # A menu entry whose files are gone, and then a login screen that can't start.
        vm.sh("valcon-undo back; sed -i 's/valcon.undo=[0-9]*/valcon.undo=99999/' /boot/grub/valcon-undo.cfg; "
              "printf '[Service]\\nExecStart=/bin/false\\nRestart=always\\nRestartSec=1s\\n' > /etc/systemd/system/display-manager.service")
        vm.restart()
        vm.wait_up()
        rc, out = vm.sh("cat /var/lib/valcon-undo/last.json; dpkg-query -W demo-app")
        check("An incomplete point changes nothing", '"ok": false' in out and "demo-app\t1.0" in out, out)
        rc, out = vm.sh("until systemctl -q is-active multi-user.target; do sleep 1; done; sleep 20; "
                        "systemctl show -P NRestarts display-manager; grub-editenv /boot/grub/grubenv list")
        vm.sh("rm /etc/systemd/system/display-manager.service; systemctl daemon-reload; systemctl stop display-manager; systemctl reset-failed")
        check("A start whose login screen fails counts as failed until that is repaired",
              not out.startswith("0") and "valcon_starting=1" in out and vm.settled(), out)

        rc, out = vm.sh("mount -o subvolid=5 " + root + """ /mnt; btrfs subvolume snapshot /mnt/@ /mnt/@new
for i in $(seq 9); do valcon-undo save test$i; done
ls /mnt | grep -c @new; ls /mnt/@undo | wc -l; umount /mnt; ls /boot/valcon-undo | wc -l; dpkg --audit""")
        titles = [q["title"].split()[0] for q in vm.undo_list()["points"]]
        check("The newest points and the first of the day stay, and nothing that an interrupted going back left behind",
              titles == [f"test{n}" for n in range(9, 2, -1)] + ["Before"] and out.splitlines()[-3:] == ["0", "8", "8"], titles)
        vm.sh("valcon-undo delete $(valcon-undo list | head -1 | awk '{print $1}'); "
              "fallocate -l $(($(df -B1 --output=avail / | tail -1) - 900000000)) /var/tmp/fill; valcon-undo save full")
        titles = [q["title"].split()[0] for q in vm.undo_list()["points"]]
        check("Points can be deleted, and make room when the disk is nearly full", titles == ["full", "test8"], titles)
    except Exception as e:
        check("Test run completed", False, f"{type(e).__name__}: {e}")
    finally:
        if vm and vm.proc.poll() is None:
            vm.proc.kill()
            vm.proc.wait()
    name = "undo" + ("-encrypted" if a.encrypt else "") + ("-uefi" if a.firmware == "uefi" else "") + ("-locked" if a.locked else "")
    (HERE / "results" / f"{name}.json").write_text(json.dumps(
        {"firmware": a.firmware, "encrypted": a.encrypt, "accelerator": "kvm" if install_test.KVM else "tcg (no KVM)",
         "locked": a.locked, "seconds": round(time.time() - started), "checks": checks}, indent=2) + "\n")
    failed = [c for c in checks if not c["passed"]]
    print(f"{len(checks) - len(failed)} of {len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
