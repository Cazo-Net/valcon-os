#!/usr/bin/env python3
"""Check image_test.py's own work: what it runs, when it says passed, and what its report shows.

The two tests with virtual machines are played by small scripts here, so this needs neither QEMU nor an image.
"""
import contextlib, hashlib, io, json, pathlib, sys, tempfile, time, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import image_test

# Writes down how it was called, then does what the file "act" beside it says.
STAND_IN = """
import json, pathlib, subprocess, sys, time
here, args = pathlib.Path(__file__).parent, sys.argv[1:]
results = pathlib.Path(args[args.index("--results") + 1])
with open(here / "calls", "a") as f:
    f.write(json.dumps([pathlib.Path(__file__).name, *args]) + "\\n")
act = (here / "act").read_text() if pathlib.Path(__file__).name == "install_test.py" else "pass"
print("PASS from the stand-in", flush=True)
if act == "crash":
    sys.exit("broken")
if act == "hang":
    child = subprocess.Popen(["sleep", "600"])   # its virtual machine
    (here / "child").write_text(str(child.pid))
    time.sleep(600)
(results / "1-<shot>.png").write_bytes(b"")
bad = act in ("fail", "lie")
(results / "results.json").write_text(json.dumps({"checks": [{"check": "It <works>", "passed": not bad, "detail": "a & b"}]}))
sys.exit(act == "fail")
"""


class ImageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(folder.name)
        for name in ("desktop_test.py", "install_test.py"):
            (self.top / name).write_text(STAND_IN)
        self.act("pass")
        self.iso = self.top / "valcon.iso"
        self.iso.write_bytes(b"image")
        self.sum = self.top / "valcon.iso.sha256"
        self.sum.write_text(hashlib.sha256(b"image").hexdigest() + "  valcon.iso\n")
        for name, value in (("HERE", self.top), ("missing", lambda firmware: [])):
            patch = mock.patch.object(image_test, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(image_test.shutil, "disk_usage", return_value=mock.Mock(free=1e12))
        patch.start()
        self.addCleanup(patch.stop)

    def act(self, what):
        (self.top / "act").write_text(what)

    def start(self, *options):
        """Run it. Returns its exit code and its report."""
        self.results = self.top / "results"
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said):
            code = image_test.main(["--iso", str(self.iso), "--work", str(self.top / "work"), "--results", str(self.results), *options])
        return code, json.loads((self.results / "report.json").read_text())

    def calls(self):
        path = self.top / "calls"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def failed(self, report):
        return [c["check"] for part in report["parts"] for c in part["checks"] if not c["passed"]]

    def test_all_passed(self):
        code, report = self.start()
        self.assertEqual((code, report["result"], report["passed"], report["total"]), (0, "passed", 3, 3))
        live, install = self.calls()
        self.assertEqual((live[0], install[0]), ("desktop_test.py", "install_test.py"))
        self.assertNotIn("--uefi", live)
        self.assertIn("--first-start", install)
        page = (self.results / "index.html").read_text()
        self.assertIn("It &lt;works&gt;", page)
        self.assertIn('src="live/1-&lt;shot&gt;.png"', page)
        self.assertNotIn("What failed", page)
        self.assertIn("PASS from the stand-in", (self.results / "live/log.txt").read_text())

    def test_options(self):
        self.assertEqual(self.start("--firmware", "secureboot", "bios", "--whole")[0], 0)
        live, *installs = self.calls()
        self.assertIn("--uefi", live)
        self.assertEqual([c[c.index("--firmware") + 1] for c in installs], ["secureboot", "bios"])
        self.assertFalse([c for c in installs if "--first-start" in c])

    def test_only_one_part(self):
        self.assertEqual(self.start("--only", "install")[0], 0)
        self.assertEqual([c[0] for c in self.calls()], ["install_test.py"])

    def test_failed_check(self):
        self.act("fail")
        code, report = self.start()
        self.assertEqual((code, report["result"], self.failed(report)), (1, "failed", ["It <works>"]))
        self.assertIn("What failed", (self.results / "index.html").read_text())
        self.assertIn("FAILED: 2 of 3", self.said.getvalue())

    def test_crash_and_contradiction(self):
        for act in ("crash", "lie"):
            with self.subTest(act):
                self.act(act)
                code, report = self.start()
                self.assertEqual(code, 1)
                self.assertIn("The test came to its end", self.failed(report))
                image_test.shutil.rmtree(self.results)

    def test_hang_ends_with_its_machine(self):
        self.act("hang")
        with mock.patch.dict(image_test.HOURS, install=3 / 3600):
            code, report = self.start("--only", "install")
        self.assertEqual((code, self.failed(report)), (1, ["The test came to its end"]))
        process = pathlib.Path("/proc", (self.top / "child").read_text(), "stat")
        for _ in range(50):
            if not process.exists() or process.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return
            time.sleep(0.1)
        self.fail("the virtual machine still runs")

    def test_wrong_image_is_not_started(self):
        for text in ("0" * 64 + "  valcon.iso\n", "", None):
            with self.subTest(text):
                self.sum.unlink() if text is None else self.sum.write_text(text)
                code, report = self.start()
                self.assertEqual((code, report["result"], len(report["not_run"])), (1, "failed", 2))
                self.assertEqual(self.calls(), [])
                image_test.shutil.rmtree(self.results)

    def test_earlier_results_stay(self):
        self.start()
        with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
            self.start()
        self.assertEqual(stop.exception.code, 2)
        self.assertEqual(len(self.calls()), 2)


if __name__ == "__main__":
    unittest.main()
