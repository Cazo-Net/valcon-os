"""VM archive and report tests using small fixtures, no QEMU or root."""
import contextlib
import hashlib
import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from vm_evidence import archive_info, write_result


def load_vm_test():
    # Import the real test driver without its graphical/VM dependencies.
    desktop = types.ModuleType("desktop_test")
    desktop.KVM, desktop.TOP, desktop.VERSION = False, Path("/unused"), "0.2.0"
    installer = types.ModuleType("install_test")
    installer.HEIGHT, installer.WIDTH, installer.SLOW = 1, 1, 1
    installer.VM, installer.wait_desktop = object, None
    pillow = types.ModuleType("PIL")
    pillow.Image = pillow.ImageStat = None
    with patch.dict(sys.modules, {"desktop_test": desktop, "install_test": installer, "PIL": pillow}):
        return importlib.import_module("vm_test")


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.package = self.root / "valcon-0.2.0-vmware.zip"
        self.package.write_bytes(b"fixture archive")
        self.digest = hashlib.sha256(self.package.read_bytes()).hexdigest()
        self.checksum = self.package.with_suffix(".zip.sha256")
        self.source = self.package.with_suffix(".zip.from")
        self.line = f"{self.digest}  {self.package.name}"
        self.checksum.write_text(self.line + "\n")

    def test_verified_archive_and_source(self):
        self.source.write_text("iso " + "a" * 64 + " valcon-desktop-0.2.0-amd64.iso\n" + self.line + "\n")
        info = archive_info(self.package, True)
        self.assertEqual(info, {"sha256": self.digest, "bytes": len(b"fixture archive"),
                               "checksum_verified": True,
                               "source_iso": {"sha256": "a" * 64, "file": "valcon-desktop-0.2.0-amd64.iso"}})

    def test_unpacked_trial(self):
        self.source.write_text("trial filesystem (no ISO checksum)\n" + self.line + "\n")
        self.assertIsNone(archive_info(self.package)["source_iso"])

    def test_no_checksum_trial_only(self):
        self.checksum.unlink()
        self.assertFalse(archive_info(self.package)["checksum_verified"])
        with self.assertRaises(ValueError):
            archive_info(self.package, True)

    def test_checksum_mismatch_or_ambiguous(self):
        self.checksum.write_text(self.line + "\n" + self.line + "\n")
        with self.assertRaises(ValueError):
            archive_info(self.package)
        self.checksum.write_text(self.line + "\n")
        self.package.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            archive_info(self.package)

    def test_invalid_source_record(self):
        for content in ("iso " + "a" * 64 + " candidate.iso\nwrong\n",
                        "iso wrong candidate.iso\n" + self.line + "\n"):
            with self.subTest(content=content):
                self.source.write_text(content)
                with self.assertRaises(ValueError):
                    archive_info(self.package)

    def test_write_result_replaces_old_record(self):
        write_result(self.root, {"passed": True})
        write_result(self.root, {"passed": False})
        self.assertEqual(json.loads((self.root / "results.json").read_text()), {"passed": False})
        self.assertFalse((self.root / "results.json.tmp").exists())

    def run_driver(self, unpack, vm=None):
        driver = load_vm_test()
        results = self.root / "report"
        args = ["vm_test.py", "vmware", "--file", str(self.package),
                "--require-checksum", "--work", str(self.root / "disk"), "--results", str(results)]
        with patch.object(sys, "argv", args), patch.object(driver, "unpack", side_effect=unpack) as call, \
                patch.object(driver, "VM", side_effect=vm or AssertionError("Must not boot")) as boot, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                driver.main()
        self.assertEqual(error.exception.code, True)
        report = json.loads((results / "results.json").read_text())
        self.assertFalse(report["complete"])
        self.assertFalse(report["passed"])
        self.assertFalse(report["checks"][-1]["passed"])
        return report, call, boot

    def test_driver_does_not_unpack_bad_checksum(self):
        self.package.write_bytes(b"corrupt")
        report, call, boot = self.run_driver(AssertionError("Must not unpack"))
        self.assertIn("does not match", report["checks"][-1]["detail"])
        call.assert_not_called()
        boot.assert_not_called()

    def test_driver_records_unpack_failure(self):
        report, call, boot = self.run_driver(RuntimeError("Unpack failed"))
        self.assertEqual(report["artifact"]["sha256"], self.digest)
        self.assertIn("Unpack failed", report["checks"][-1]["detail"])
        call.assert_called_once()
        boot.assert_not_called()

    def test_driver_refuses_archive_replaced_during_unpack(self):
        def replace(*args):
            self.package.write_bytes(b"changed")
            return self.root / "disk"
        report, _, boot = self.run_driver(replace)
        self.assertIn("archive changed", report["checks"][-1]["detail"])
        boot.assert_not_called()

    def test_driver_records_vm_start_failure(self):
        report, _, boot = self.run_driver(lambda *a: self.root / "disk",
                                          vm=RuntimeError("QEMU startup failed"))
        self.assertIn("QEMU startup failed", report["checks"][-1]["detail"])
        boot.assert_called_once()

    def test_driver_records_interruption(self):
        report, _, boot = self.run_driver(KeyboardInterrupt())
        self.assertIn("KeyboardInterrupt", report["checks"][-1]["detail"])
        boot.assert_not_called()

    def test_old_pass_is_invalidated_before_unpack(self):
        driver = load_vm_test()
        results = self.root / "results/vm-vmware"
        results.mkdir(parents=True)
        write_result(results, {"passed": True, "complete": True})
        work = self.root / "disk"
        work.mkdir()  # A second run must have a new disk folder.
        args = ["vm_test.py", "vmware", "--file", str(self.package), "--work", str(work)]
        with patch.object(sys, "argv", args), patch.object(driver, "__file__", str(self.root / "vm_test.py")), \
                patch.object(driver, "unpack") as unpack, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                driver.main()
        unpack.assert_not_called()
        report = json.loads((results / "results.json").read_text())
        self.assertFalse(report["passed"])
        self.assertFalse(report["complete"])

    def test_failed_connection_reaps_qemu(self):
        driver = load_vm_test()
        proc = Mock()
        proc.poll.return_value = None
        with patch.object(driver.subprocess, "Popen", return_value=proc), \
                patch.object(driver.VM, "connect", side_effect=OSError("No socket"), create=True):
            with self.assertRaises(OSError):
                driver.VM("vmware", self.package, self.root, self.root)
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
