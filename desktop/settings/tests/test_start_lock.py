#!/usr/bin/env python3
"""The lock of the start menu, on made-up menus. tests/undo_test.py --locked tries it in virtual machines."""
import importlib.machinery
import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve()
FILES = HERE.parents[1] / "includes"
FILES = FILES if FILES.exists() else pathlib.Path("/")
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("start_lock", str(FILES / "usr/lib/valcon-settings/start-lock"))
s = importlib.util.module_from_spec(importlib.util.spec_from_loader("start_lock", loader))
loader.exec_module(s)

MENU = """set timeout=0
menuentry 'Valcon OS' --class valcon $menuentry_id_option 'gnulinux-simple-1' {
\tload_video
\tlinux\t/vmlinuz-7.3.4 root=/dev/mapper/luks ro quiet splash valcon.theme=$valcon_theme
\tinitrd\t/initrd.img-7.3.4
}
submenu 'Advanced options' $menuentry_id_option 'gnulinux-advanced-1' {
\tmenuentry 'Valcon OS, with Linux 6.12' --class valcon $menuentry_id_option 'gnulinux-6.12' {
\t\tlinux\t/vmlinuz-6.12 root=/dev/mapper/luks ro
\t}
}
menuentry 'Windows' --class windows $menuentry_id_option 'osprober-efi-1' {
\tchainloader /EFI/Microsoft/Boot/bootmgfw.efi
}
"""


class StartLock(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.lock, self.menu = self.folder / "etc/lock", self.folder / "grub.cfg"
        script = (FILES / "etc/grub.d/46_valcon-lock").read_text()
        self.script = self.folder / "46"
        self.script.write_text(script.replace('"/etc/valcon-start/lock"', repr(str(self.lock))))
        for name, value in (("LOCK", self.lock), ("MENU", self.menu), ("UNDO", self.folder / "undo")):
            patch = mock.patch.object(s, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def make(self):
        """As grub-mkconfig does it: every script writes on into the same file."""
        subprocess.run(["sh", "-ec", f'exec > "$1"; cat "$2"; "{sys.executable}" -I "$3"; echo "### END"', "sh", self.menu, self.folder / "before", self.script], check=True)
        return True

    def test_on_and_off(self):
        (self.folder / "before").write_text(MENU)
        with mock.patch.object(s, "make_menu", self.make):
            code = s.turn(True)
            text = self.menu.read_text()
            self.assertRegex(code, r"^\d{12}$")
            self.assertTrue(s.locked(text))
            self.assertEqual(text.count(" --unrestricted {\n"), 4)
            self.assertEqual(text.count(" panic=10\n"), 2)
            self.assertTrue(text.endswith("export valcon_lock\n### END\n"))
            self.assertNotIn("\0", text)
            self.assertNotIn(code, text)
            self.assertEqual(self.lock.stat().st_mode & 0o777, 0o600)
            self.assertNotEqual(s.turn(True), code)
            self.assertIsNone(s.turn(False))
            self.assertEqual(self.menu.read_text(), MENU + "### END\n")
            self.assertFalse(self.lock.exists())

    def test_a_menu_that_fails_changes_nothing(self):
        self.menu.write_text(MENU)
        with mock.patch.object(s, "make_menu", return_value=False), self.assertRaises(SystemExit):
            s.turn(True)
        self.assertFalse(self.lock.exists())

    def test_the_menus_of_earlier_systems(self):
        """If they can't get the lock, there is none: going back would open the menu again."""
        (self.folder / "before").write_text(MENU)
        with mock.patch.object(s, "make_menu", self.make):
            s.UNDO.write_text(f"#!/bin/sh\necho $1 >> {self.folder}/called\n")
            s.UNDO.chmod(0o755)
            s.turn(True)
            s.turn(False)
            self.assertEqual((self.folder / "called").read_text(), "lock-menus\n" * 2)
            s.UNDO.write_text("#!/bin/sh\nexit 1\n")
            with self.assertRaises(SystemExit):
                s.turn(True)
            self.assertFalse(self.lock.exists())
            self.assertFalse(s.locked(self.menu.read_text()))

    def test_an_entry_that_asks_is_no_lock(self):
        self.assertFalse(s.locked("password_pbkdf2 1 grub.x\n" + MENU))

    @unittest.skipUnless(shutil.which("grub-mkpasswd-pbkdf2"), "needs grub-common")
    def test_the_hash_is_grubs(self):
        known = subprocess.run(["grub-mkpasswd-pbkdf2"], input="123456789012\n" * 2, capture_output=True, text=True).stdout.split()[-1]
        self.assertEqual(s.hashed("123456789012", bytes.fromhex(known.split(".")[4])), known)


if __name__ == "__main__":
    unittest.main()
