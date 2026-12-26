#!/usr/bin/env python3
"""Undo with odd names, damaged files and a full disk. It changes nothing on this computer.

    python3 undo/tests/test_undo_faults.py
"""
import builtins
import contextlib
import importlib.machinery
import importlib.util
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
TOOL = pathlib.Path(__file__).resolve().parents[1] / "includes/usr/bin/valcon-undo"

LOCKER = TOOL.parents[4] / "settings/includes/etc/grub.d/46_valcon-lock"


def load(name="valcon_undo"):
    loader = importlib.machinery.SourceFileLoader(name, str(TOOL))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


class Faults(unittest.TestCase):
    def setUp(self):
        self.undo = load()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def test_a_disk_with_an_odd_name(self):
        """Else every update says that it can't be undone while such a disk is plugged in."""
        mounts = self.folder / "mountinfo"
        mounts.write_bytes(b"40 1 0:30 / /media/valcon/caf\xe9 rw - vfat /dev/sdb1 rw\n22 1 0:20 /@ / rw - btrfs /dev/vda3 rw\n")
        real = builtins.open
        with mock.patch.object(builtins, "open", lambda path, *a, **k: real(mounts if path == "/proc/self/mountinfo" else path, *a, **k)):
            self.assertEqual(self.undo.mounted("/"), ("/@", "btrfs", "/dev/vda3"))

    def test_a_package_that_is_not_written_in_utf_8(self):
        old, new = self.folder / "old", self.folder / "new"
        info = old / "var/lib/dpkg/info"
        info.mkdir(parents=True)
        (info.parent / "status").write_bytes(b"Package: odd\nStatus: install ok installed\nMaintainer: Ren\xe9\nArchitecture: all\nVersion: 1\n")
        (info / "odd.list").write_bytes(b"/etc\n/opt\n/opt/odd\n/opt/odd/caf\xe9\n")
        self.assertEqual(self.undo.installed(old), {"odd": "1"})
        (old / "etc/hosts").parent.mkdir()
        (old / "etc/hosts").write_text("mine")
        (new / "etc").mkdir(parents=True)
        with mock.patch.object(self.undo, "run", return_value=""), \
                mock.patch.object(self.undo, "copy", lambda source, target: target.write_bytes(source.read_bytes()) if source.is_file() else None):
            self.undo.keep_data(old, new)
        self.assertEqual((new / "etc/hosts").read_text(), "mine")

    def tool(self, *words, **changes):
        """What the command says, with these functions in place of its own."""
        out, err = io.StringIO(), io.StringIO()
        code = f"__name__ = '__main__'\n{TOOL.read_text()}"
        before, after = code.rsplit("\nif __name__", 1)
        space = {}
        exec(compile(before, str(TOOL), "exec"), space)
        space.update(changes)
        with mock.patch.object(sys, "argv", ["valcon-undo", *words]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                exec(compile("if __name__" + after, str(TOOL), "exec"), space)
            except SystemExit as end:
                return str(end.code)
        return out.getvalue()

    def test_a_full_disk_is_said_in_words(self):
        @contextlib.contextmanager
        def disk():
            yield self.folder

        def save(*_, **__):
            raise subprocess.CalledProcessError(1, ["btrfs"], stderr="ERROR: cannot snapshot: No space left on device\n")
        said = self.tool("save", "x", need_root=lambda: None, problem=lambda: None, disk=disk, clean=lambda _: [], save=save)
        self.assertIn("No space left on device", said)
        self.assertNotIn("returned non-zero", said)

    def test_the_boot_menu_sees_an_update_at_once(self):
        """GRUB reads /boot without its journal, so a power cut right after this must find everything in its place."""
        undo, done = self.undo, []
        undo.UPDATING = self.folder / "updating"
        with mock.patch.multiple(undo, problem=lambda: None, updater=lambda: [], disk=lambda: contextlib.nullcontext(self.folder), points=lambda top: [],
                                 clean=lambda top: [], save=lambda *_, **__: 7, write_menu=lambda found: done.append("menu"),
                                 blocked=set, mounted=lambda path: None, run=lambda *command: done.append(" ".join(command))), \
                mock.patch.object(sys, "stdin", io.StringIO("demo 1 - none < 2 - none /x.deb\n")):
            undo.before_apt()
            self.assertEqual(done, ["menu", f"grub-editenv {undo.GRUBENV} set valcon_updating=7", f"sync -f {undo.GRUBENV}"])
            undo.after_apt()
        self.assertEqual(done[-2:], [f"grub-editenv {undo.GRUBENV} unset valcon_updating", f"sync -f {undo.GRUBENV}"])

    def test_the_lock_of_the_start_menu(self):
        """An earlier start menu gets the lock of now: from before the lock, with an older code, and after it was turned off."""
        undo, lock, menu = self.undo, self.folder / "lock", self.folder / "grub.cfg"
        undo.LOCKER = self.folder / "46"
        undo.LOCKER.write_text(LOCKER.read_text().replace('"/etc/valcon-start/lock"', repr(str(lock))))
        undo.LOCKER.chmod(0o755)
        menu.write_bytes(b"menuentry 'Caf\xe9' --class valcon {\n\tlinux\t/vmlinuz-6 root=x ro\n}\n### END\n")
        undo.lock_menu(menu)
        self.assertNotIn(b"password", menu.read_bytes())
        for code in ("grub.pbkdf2.sha512.10000.AA.BB", "grub.pbkdf2.sha512.10000.CC.DD"):
            lock.write_text(code + "\n")
            undo.lock_menu(menu)
            once = menu.read_bytes()
            self.assertEqual(once.count(b"password_pbkdf2 1 "), 1)
            self.assertIn(f"password_pbkdf2 1 {code}\n".encode(), once)
            self.assertIn(b"menuentry 'Caf\xe9' --class valcon --unrestricted {\n\tlinux\t/vmlinuz-6 root=x ro panic=10\n", once)
            undo.lock_menu(menu)
            self.assertEqual(menu.read_bytes(), once)
        self.assertEqual(menu.stat().st_mode & 0o777, 0o600)
        lock.unlink()
        undo.lock_menu(menu)
        self.assertNotIn(b"superusers", menu.read_bytes())
        self.assertIn("etc/valcon-start", undo.OWNERS_DATA)

    def test_a_damaged_list(self):
        (self.folder / "points.json").write_text("")
        self.assertIn("Nothing yet", self.tool("list", problem=lambda: None, planned=lambda: None, STATE=self.folder))


if __name__ == "__main__":
    unittest.main()
