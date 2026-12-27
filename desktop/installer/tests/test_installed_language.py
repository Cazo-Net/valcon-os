#!/usr/bin/env python3
"""The language and the keyboard chosen before and in the installer are those of the installed system."""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parents[1] / "includes/usr"
sys.dont_write_bytecode = True


def finish_module():
    spec = importlib.util.spec_from_file_location("finish", HERE / "lib/calamares/modules/valcon-finish/main.py")
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, libcalamares=types.ModuleType("libcalamares")):
        spec.loader.exec_module(module)
    return module


class Keyboard(unittest.TestCase):
    def finish(self, folder, layout, variant="", options=""):
        """What finish-install makes of the installer's /etc/default/keyboard: that file, and Plasma's."""
        file, plasma = pathlib.Path(folder, "keyboard"), pathlib.Path(folder, "kxkbrc")
        file.write_text(f'XKBMODEL="pc105"\nXKBLAYOUT="{layout}"\nXKBVARIANT="{variant}"\nXKBOPTIONS="{options}"\nBACKSPACE="guess"\n')
        part = re.search(r"(?ms)^\(\n.*?^\)\n", (HERE / "share/valcon/finish-install").read_text())[0]
        part = part.replace("/etc/default/keyboard", str(file)).replace("/etc/xdg/kxkbrc", str(plasma))
        subprocess.run(["sh", "-euc", part], check=True)
        return file.read_text(), plasma.read_text().splitlines()

    def test_the_switch_to_arabic_works(self):
        """KWin reads the options only beside ResetOldOptions=true."""
        with tempfile.TemporaryDirectory() as folder:
            _, plasma = self.finish(folder, "us,ara", ",", "grp:alt_shift_toggle")
            for line in ("LayoutList=us,ara", "Options=grp:alt_shift_toggle", "ResetOldOptions=true"):
                self.assertIn(line, plasma)

    def test_layouts_without_latin_letters_get_the_us_one(self):
        with tempfile.TemporaryDirectory() as folder:
            debian, plasma = self.finish(folder, "iq")
            self.assertIn("LayoutList=us,iq", plasma)
            self.assertIn("Options=grp:alt_shift_toggle", plasma)
            for line in ('XKBLAYOUT="us,iq"', 'XKBOPTIONS="grp:alt_shift_toggle"', 'BACKSPACE="guess"'):
                self.assertEqual(debian.splitlines().count(line), 1, line)
            debian, plasma = self.finish(folder, "de", "nodeadkeys")
            self.assertIn('XKBLAYOUT="de"', debian)
            self.assertIn("VariantList=nodeadkeys", plasma)

    def test_the_live_desktop_gets_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            log = pathlib.Path(folder, "log")
            for name, does in (("kwriteconfig6", f'echo "$6=$8" >> {log}'), ("dbus-send", ":"), ("getent", "echo a:b:c:d:e:/home/a"),
                               ("runuser", 'while [ "$1" != env ]; do shift; done; exec "$@"')):
                pathlib.Path(folder, name).write_text(f"#!/bin/sh\n{does}\n")
                pathlib.Path(folder, name).chmod(0o755)
            env = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "SUDO_USER": "a", "SUDO_UID": "1000"}
            for given, layouts in ((["-layout", "us,ara", "-variant", ",", "-option", "grp:alt_shift_toggle"], "us,ara"), (["-layout", "iq", "-variant", ""], "us,iq")):
                log.unlink(missing_ok=True)
                subprocess.run(["sh", HERE / "share/valcon/installer-bin/setxkbmap", "-model", "pc105", *given], env=env, check=True)
                written = log.read_text().splitlines()
                for line in (f"LayoutList={layouts}", "Options=grp:alt_shift_toggle", "ResetOldOptions=true"):
                    self.assertIn(line, written)


class Language(unittest.TestCase):
    def install(self, chosen, lang):
        """LANG of the installed system, and what ran in it, when the setup and the installer chose these."""
        module, ran = finish_module(), []
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "etc/default").mkdir(parents=True)
            (root / "etc/locale.gen").write_text("# ms_MY.UTF-8 UTF-8\nen_US.UTF-8 UTF-8\n")
            for name in ("etc/default/locale", "etc/locale.conf"):
                (root / name).write_text(f"LANG={lang}\nLC_TIME=ms_MY.UTF-8\n")
            module.ANSWERS = root / "answers.json"
            if chosen:
                module.ANSWERS.write_text(json.dumps({"language": chosen}))
            module.keep_language(root, ran.append)
            texts = {(root / name).read_text() for name in ("etc/default/locale", "etc/locale.conf")}
            self.assertEqual(len(texts), 1)
            return re.search("LANG=(.*)", texts.pop())[1], ran

    def test_malay_stays_malay(self):
        self.assertEqual(self.install("ms_MY", "en_US.UTF-8"), ("ms_MY.UTF-8", [["locale-gen"]]))

    def test_a_language_of_the_installer_is_left_alone(self):
        for chosen, lang in (("ms_MY", "id_ID.UTF-8"), ("ar_EG", "en_US.UTF-8"), ("", "en_US.UTF-8")):
            self.assertEqual(self.install(chosen, lang), (lang, []))


if __name__ == "__main__":
    unittest.main()
