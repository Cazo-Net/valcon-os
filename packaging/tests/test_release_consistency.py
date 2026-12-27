"""Small fixtures exercise the release checker without mounting or building an image."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "check-release.py"
spec = importlib.util.spec_from_file_location("check_release", SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class ReleaseConsistency(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.build = self.root / "build"
        self.build.mkdir()
        self.baseline = self.root / "baseline"
        self.baseline.mkdir()
        self.version = "0.2.0"
        self.commit = "a" * 40
        self.settings = "DESKTOP=kde TOOLS=1 AI=1 RECON=1 SNAPSHOT=20261226T000000Z"
        self.iso = self.make_archive("valcon-desktop-0.2.0-amd64.iso")
        self.iso_record = f"iso {check.digest(self.iso)} {self.iso.name}"
        self.vms = {machine: self.make_archive(f"valcon-0.2.0-{machine}.zip")
                    for machine in ("vmware", "virtualbox")}
        for vm in self.vms.values():
            vm.with_suffix(".zip.from").write_text(self.iso_record + "\n" + self.line(vm) + "\n")
        self.pictures = self.build / "pictures.yml.xz"
        self.pictures.write_bytes(b"pictures")
        self.record = self.build / "built-from.txt"
        self.record.write_text(f"commit {self.commit}\n{self.settings}\n{self.line(self.iso)}\n{self.line(self.pictures)}\n")
        self.list = self.baseline / "0.2.0.list"
        self.list.write_text("a release inventory\n")
        self.saved = self.baseline / "0.2.0.from"
        self.saved.write_text(f"{self.iso_record}\nimage-id {'b' * 64}\nlist {check.digest(self.list)}\n"
                              f"commit {self.commit}\n{self.settings}\n{self.line(self.pictures)}\n")

    @staticmethod
    def line(path):
        return f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"

    def make_archive(self, name):
        path = self.build / name
        path.write_text(name + "\n")
        path.with_name(name + ".sha256").write_text(self.line(path) + "\n")
        return path

    def verify(self):
        return check.verify_artifacts(self.build, self.baseline, self.version)

    def test_matching_files(self):
        iso, vms, commit = self.verify()
        self.assertEqual(commit, self.commit)
        self.assertEqual(iso["sha256"], check.digest(self.iso))
        self.assertEqual(set(vms), {"vmware", "virtualbox"})

    def test_iso_changed(self):
        self.iso.write_bytes(b"another image")
        with self.assertRaisesRegex(ValueError, "Checksum file"):
            self.verify()

    def test_replaced_vm_with_valid_new_checksum(self):
        vm = self.vms["vmware"]
        vm.write_bytes(b"another VM")
        vm.with_suffix(".zip.sha256").write_text(self.line(vm) + "\n")
        with self.assertRaisesRegex(ValueError, "not recorded"):
            self.verify()

    def test_vm_from_other_iso(self):
        vm = self.vms["virtualbox"]
        vm.with_suffix(".zip.from").write_text(f"iso {'c' * 64} {self.iso.name}\n{self.line(vm)}\n")
        with self.assertRaisesRegex(ValueError, "not recorded"):
            self.verify()

    def test_trial_vm_refused(self):
        vm = self.vms["vmware"]
        vm.with_suffix(".zip.from").write_text("trial filesystem (no ISO checksum)\n" + self.line(vm) + "\n")
        with self.assertRaisesRegex(ValueError, "not recorded"):
            self.verify()

    def test_baseline_wrong_iso(self):
        self.saved.write_text(self.saved.read_text().replace(self.iso_record, f"iso {'c' * 64} {self.iso.name}"))
        with self.assertRaisesRegex(ValueError, "another ISO"):
            self.verify()

    def test_baseline_inventory_changed(self):
        self.list.write_text("changed\n")
        with self.assertRaisesRegex(ValueError, "saved update list"):
            self.verify()

    def test_pictures_changed(self):
        self.pictures.write_text("changed")
        with self.assertRaisesRegex(ValueError, "pictures archive"):
            self.verify()

    def test_dirty_or_partial_build(self):
        original = self.record.read_text()
        for modified in (original.replace(self.commit, self.commit + " with changes"),
                         original.replace("AI=1", "AI=0")):
            with self.subTest(modified=modified):
                self.record.write_text(modified)
                with self.assertRaises(ValueError):
                    self.verify()

    def test_duplicate_commit_field(self):
        self.record.write_text(self.record.read_text() + f"commit {self.commit}\n")
        with self.assertRaisesRegex(ValueError, "one commit"):
            self.verify()

    def image_report(self, iso):
        parts = [{"folder": folder, "checks": [{"check": "fixture", "passed": True}]}
                 for folder in (None, "live", "install-bios", "install-secureboot")]
        return {"iso": iso["file"], "sha256": iso["sha256"], "result": "passed",
                "not_run": [], "passed": 4, "total": 4, "parts": parts}

    def vm_report(self, iso, vm):
        return {"file": vm["file"], "machine": "vmware", "complete": True, "passed": True,
                "encrypt": True, "power_cut": False, "checks": [{"check": "fixture", "passed": True}],
                "artifact": {"sha256": vm["sha256"], "bytes": vm["bytes"], "checksum_verified": True,
                             "source_iso": {"file": iso["file"], "sha256": iso["sha256"]}}}

    def test_image_report(self):
        iso, _, _ = self.verify()
        path = self.root / "report.json"
        report = self.image_report(iso)
        path.write_text(json.dumps(report))
        check.verify_image_report(path, iso)
        for change in ({"sha256": "c" * 64}, {"not_run": ["Installation"]}, {"passed": 3},
                       {"parts": report["parts"][:-1]}):
            with self.subTest(change=change):
                path.write_text(json.dumps({**report, **change}))
                with self.assertRaises(ValueError):
                    check.verify_image_report(path, iso)

    def test_vm_report(self):
        iso, vms, _ = self.verify()
        vm = vms["vmware"]
        path = self.root / "results.json"
        report = self.vm_report(iso, vm)
        path.write_text(json.dumps(report))
        check.verify_vm_report(path, iso, vm, "vmware")
        for change in ({"complete": False}, {"checks": []}, {"checks": [{"passed": False}]},
                       {"artifact": {**report["artifact"], "sha256": "c" * 64}},
                       {"artifact": {**report["artifact"], "source_iso": None}}):
            with self.subTest(change=change):
                path.write_text(json.dumps({**report, **change}))
                with self.assertRaises(ValueError):
                    check.verify_vm_report(path, iso, vm, "vmware")

    def test_cli_missing_reports_not_claimed(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check.main([str(self.build), str(self.baseline), "--version", self.version]), 0)
        self.assertEqual(output.getvalue().count("NOT CHECKED:"), 3)


if __name__ == "__main__":
    unittest.main()
