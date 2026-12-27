"""Exercise the VM build's input check and output staging without a virtual disk."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BUILD = (Path(__file__).resolve().parents[1] / "vm/build-vm.sh").read_text()
SOURCE = BUILD[BUILD.index("source_record() {"):BUILD.index('[ "$(id -u)"')]
OUTPUT = BUILD[BUILD.index("pack() {"):]
HARNESS = r'''
set -eu
out=$PWD/out
work=$out/vm
version=example
iso=$PWD/valcon-desktop-example-amd64.iso
machines="vmware virtualbox"
'''
STUBS = r'''
disk_vmware() {
    [ "${ALTER_SOURCE:-0}" != 1 ] || printf changed > "$iso"
    [ "${FAIL_DISK:-0}" != 1 ]
}
disk_virtualbox() { sleep 0.05; touch "$work/other-disk-finished"; }
pack_vmware() { pack vmware; }
pack_virtualbox() { pack virtualbox; }
zip() {
    # Simulate a partial archive being written before the command fails.
    printf 'new %s\n' "$2" > "$2"
    case "$2" in
        *-"$FAIL_MACHINE".zip) return 17 ;;
    esac
}
'''


class VMBuildOutput(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.iso = self.root / "valcon-desktop-example-amd64.iso"
        self.iso.write_bytes(b"example image")
        self.sum = hashlib.sha256(self.iso.read_bytes()).hexdigest()
        self.sidecar = self.iso.with_suffix(".iso.sha256")
        self.sidecar.write_text(f"{self.sum}  {self.iso.name}\n")
        self.out = self.root / "out"
        self.work = self.out / "vm"
        self.work.mkdir(parents=True)
        (self.work / "disk.raw").touch()
        for machine in ("vmware", "virtualbox"):
            d = self.work / machine / "Valcon"
            d.mkdir(parents=True)
            (d / "settings").touch()

    def shell(self, body, fail=""):
        return subprocess.run(["/bin/sh", "-c", HARNESS + body],
                              cwd=self.root, env=dict(os.environ, FAIL_MACHINE=fail),
                              capture_output=True, text=True, timeout=15)

    def check_source(self, extra=""):
        return self.shell(SOURCE + "\n" + extra + "\nsource_record\n")

    def build(self, fail="", extra=""):
        return self.shell(SOURCE + "\nsource=$(source_record)\n" + extra + "\n"
                          + STUBS + OUTPUT, fail)

    def paths(self):
        return [self.out / f"valcon-example-{m}.zip{s}"
                for m in ("vmware", "virtualbox") for s in ("", ".sha256", ".from")]

    def test_matching_checksum(self):
        result = self.check_source()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"iso {self.sum} {self.iso.name}")

    def test_modified_iso(self):
        self.iso.write_bytes(b"corrupt")
        self.assertNotEqual(self.check_source().returncode, 0)

    def test_missing_release_checksum(self):
        self.sidecar.unlink()
        self.assertNotEqual(self.check_source().returncode, 0)

    def test_trial_without_checksum(self):
        self.iso.rename(self.root / "trial.iso")
        result = self.check_source('iso=$PWD/trial.iso')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"iso {self.sum} trial.iso")

    def test_unpacked_trial(self):
        result = self.check_source('iso=$PWD/out')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "trial filesystem (no ISO checksum)")

    def test_success(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        for archive, digest, record in (self.paths()[:3], self.paths()[3:]):
            expected = hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name
            self.assertEqual(digest.read_text().strip(), expected)
            self.assertEqual(record.read_text().splitlines(), [f"iso {self.sum} {self.iso.name}", expected])

    def test_pack_failure_preserves_previous_pair(self):
        for machine in ("vmware", "virtualbox"):
            with self.subTest(machine=machine):
                before = {p: p.name.encode() for p in self.paths()}
                for path, content in before.items():
                    path.write_bytes(content)
                result = self.build(fail=machine)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                for path, content in before.items():
                    self.assertEqual(path.read_bytes(), content)
                # Recreate the raw disk and empty the staged archives for a separate run.
                (self.work / "disk.raw").touch()
                for path in (self.work / "archives").iterdir():
                    path.unlink()
                (self.work / "archives").rmdir()

    def test_single_machine_trial_does_not_replace_other(self):
        old = self.out / "valcon-example-virtualbox.zip"
        old.write_bytes(b"previous")
        result = self.build(extra='machines=vmware')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(old.read_bytes(), b"previous")
        self.assertTrue(self.paths()[2].is_file())

    def test_conversion_failure_waits_for_other_machine(self):
        result = self.build(extra="FAIL_DISK=1")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.work / "other-disk-finished").exists())
        self.assertFalse(any(path.exists() for path in self.paths()))

    def test_source_changed_during_conversion(self):
        result = self.build(extra="ALTER_SOURCE=1")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse(any(path.exists() for path in self.paths()))


if __name__ == "__main__":
    unittest.main()
