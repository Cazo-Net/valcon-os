#!/usr/bin/env python3
"""Test a finished image from start to end, with one command and one report.

    desktop/tests/image_test.py --iso valcon-desktop-0.2.0-amd64.iso --work /var/tmp/vm

It compares the image with its .sha256, runs desktop_test.py (the live desktop) and install_test.py (installs
to an empty virtual disk, starts from that disk and logs in), and puts all checks and screenshots into
index.html and report.json in --results. It ends with 0 if everything passed, with 1 if something
failed, and with 2 if it could not begin. No real disk is attached.

Without KVM, expect one to two hours. Run nothing else on the computer meanwhile. Needs qemu-system-x86,
qemu-utils, ovmf, tesseract-ocr and python3-pil.
"""
import argparse, datetime, hashlib, html, importlib.util, json, os, pathlib, shutil, signal, subprocess, sys, threading, time

from desktop_test import KVM, TOP

HERE = pathlib.Path(__file__).resolve().parent
OVMF = pathlib.Path("/usr/share/OVMF")
LIVE_UEFI = pathlib.Path("/usr/share/ovmf/OVMF.fd")
HOURS = {"live": 0.5, "install": 1} if KVM else {"live": 2, "install": 5}   # a test that takes longer hangs


def missing(firmware):
    """What this computer lacks for the tests."""
    lacks = [name for name in ("qemu-system-x86_64", "qemu-img", "tesseract") if not shutil.which(name)]
    if not importlib.util.find_spec("PIL"):
        lacks.append("python3-pil")
    # install_test.py copies OVMF's settings with every firmware
    lacks += [str(path) for path in (OVMF / "OVMF_VARS_4M.fd", OVMF / "OVMF_VARS_4M.ms.fd") if not path.exists()]
    if firmware[0] != "bios" and not LIVE_UEFI.exists():
        lacks.append(str(LIVE_UEFI))
    return lacks


def checksum(iso):
    """Whether the image is the one that its build wrote down, and its checksum."""
    with open(iso, "rb") as f:
        found = hashlib.file_digest(f, "sha256").hexdigest()
    try:
        ok = found == iso.with_name(iso.name + ".sha256").read_text().split()[0]
        detail = found if ok else f"{found} is not what {iso.name}.sha256 says"
    except (OSError, IndexError):
        ok, detail = False, f"{iso.name}.sha256 is missing or empty; the image has {found}"
    return {"check": "The image has the checksum of its build", "passed": ok, "detail": detail}, found


def run(name, command, folder, hours):
    """Run one test and return its part of the report. Its output goes to the screen and to log.txt."""
    folder.mkdir(parents=True)
    print(f"\n== {name}", flush=True)
    began, late = time.time(), threading.Event()
    # In a group of its own, so that its virtual machine ends with it.
    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)

    def end():
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def too_late():
        late.set()
        end()

    timer = threading.Timer(hours * 3600, too_late)
    timer.start()
    try:
        with child.stdout, open(folder / "log.txt", "w") as log:
            for line in child.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
        code = child.wait()
    finally:
        timer.cancel()
        end()
    try:
        checks = json.loads((folder / "results.json").read_text())["checks"]
    except (OSError, ValueError, KeyError):
        checks = []
    if late.is_set():
        checks.append({"check": "The test came to its end", "passed": False, "detail": f"stopped after {hours} hours"})
    elif not checks or (code != 0) == all(c["passed"] for c in checks):
        # It crashed, or its result and its checks say different things.
        checks.append({"check": "The test came to its end", "passed": False, "detail": f"it ended with {code}, see log.txt"})
    return {"name": name, "folder": folder.name, "seconds": round(time.time() - began), "checks": checks}


def page(report, results):
    """The report as a page: what failed, then each part with its checks and screenshots."""
    e = html.escape

    def rows(checks):
        return "".join(f'<tr class="{"ok" if c["passed"] else "bad"}"><td>{"Passed" if c["passed"] else "Failed"}<td>{e(c["check"])}<td>{e(str(c["detail"]))}'
                       for c in checks)
    failed = [dict(c, check=f"{part['name']}: {c['check']}") for part in report["parts"] for c in part["checks"] if not c["passed"]]
    text = [f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{e(report["iso"])}: {report["result"]}</title><style>
body {{ font: 16px/1.5 sans-serif; max-width: 1200px; margin: 2em auto; padding: 0 1em; background: #fff; color: #222 }}
table {{ border-collapse: collapse; width: 100% }} td {{ border-top: 1px solid #ddd; padding: .3em .6em; vertical-align: top; overflow-wrap: anywhere }}
td:first-child {{ font-weight: bold; color: #176b2c }} .bad td:first-child {{ color: #b3261e }} td:last-child {{ color: #555; font-size: .85em; width: 45% }}
.shots {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 1em }} figure {{ margin: 0 }} img {{ width: 100% }}
</style><h1>{e(report["iso"])}: {report["result"]}</h1>
<p>{report["passed"]} of {report["total"]} checks passed. {e(report["started"])}, {report["seconds"] // 60} minutes, QEMU with {e(report["accelerator"])}.
<br>SHA-256 {report["sha256"]}<br>Tests of commit {e(report["commit"])}</p>"""]
    if failed:
        text.append(f"<h2>What failed</h2><table>{rows(failed)}</table>")
    if report["not_run"]:
        text.append(f"<p><b>Not run:</b> {e(', '.join(report['not_run']))}</p>")
    for part in report["parts"]:
        text.append(f"<h2>{e(part['name'])}</h2><table>{rows(part['checks'])}</table>")
        if part["folder"]:
            shots = sorted((results / part["folder"]).glob("*.png"))
            text.append('<div class="shots">' + "".join(
                f'<figure><a href="{e(part["folder"])}/{e(s.name)}"><img loading="lazy" src="{e(part["folder"])}/{e(s.name)}" alt="{e(s.stem)}"></a>'
                f"<figcaption>{e(s.stem)}</figcaption></figure>" for s in shots) + "</div>")
    return "\n".join(text) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--iso", type=pathlib.Path, required=True, help="the image, with its .sha256 beside it")
    p.add_argument("--work", type=pathlib.Path, required=True, help="folder for the virtual disk, with 30 GB free")
    p.add_argument("--results", type=pathlib.Path, help="new folder for the report; default: a new one in output-image-test/")
    p.add_argument("--firmware", nargs="+", choices=("bios", "uefi", "secureboot"), default=["bios"],
                   help="install once with each of these; the live desktop starts with the first")
    p.add_argument("--only", choices=("live", "install"), help="leave the other part out")
    p.add_argument("--whole", action="store_true", help="also update, undo, break and repair the installed system; needs a network")
    a = p.parse_args(argv)
    if not a.iso.is_file():
        p.error(f"no such image: {a.iso}")
    if lacks := missing(a.firmware):
        p.error("this computer lacks " + ", ".join(lacks))
    iso, started = a.iso.resolve(), datetime.datetime.now().astimezone()
    results = (a.results or TOP / "output-image-test" / started.strftime("%Y-%m-%d-%H%M%S")).resolve()
    if results.exists():   # an earlier run's screenshots must not pass for this one's
        p.error(f"{results} is there already")
    a.work.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(a.work).free < 30e9:
        p.error(f"{a.work} has less than 30 GB free")
    results.mkdir(parents=True)

    todo = []
    if a.only != "install":
        todo.append(("Live desktop", "live", ["desktop_test.py", "--iso", iso, *(["--uefi", LIVE_UEFI] if a.firmware[0] != "bios" else [])]))
    if a.only != "live":
        for firmware in dict.fromkeys(a.firmware):
            todo.append((f"Installation, {firmware}", f"install-{firmware}",
                         ["install_test.py", firmware, "--iso", iso, "--work", a.work.resolve(), "--firmware", firmware, *([] if a.whole else ["--first-start"])]))

    began = time.time()
    print("Checking the image...", flush=True)
    check, sha256 = checksum(iso)
    print(("PASS " if check["passed"] else "FAIL ") + f"{check['check']}: {check['detail']}", flush=True)
    parts = [{"name": "Image", "folder": None, "seconds": round(time.time() - began), "checks": [check]}]
    while todo and check["passed"]:   # what a damaged image does says nothing
        name, folder, (script, *options) = todo.pop(0)
        parts.append(run(name, [sys.executable, str(HERE / script), *map(str, options), "--results", str(results / folder)],
                         results / folder, HOURS[folder.split("-")[0]]))

    checks = [c for part in parts for c in part["checks"]]
    passed = sum(c["passed"] for c in checks)
    good = passed == len(checks) and not todo
    commit = subprocess.run(["git", "-C", str(HERE), "describe", "--always", "--dirty", "--abbrev=12"], capture_output=True, text=True).stdout.strip()
    report = {"result": "passed" if good else "failed", "iso": iso.name, "sha256": sha256, "started": started.isoformat(timespec="seconds"),
              "seconds": round(time.time() - began), "accelerator": "KVM" if KVM else "software emulation (no KVM)", "commit": commit or "unknown",
              "passed": passed, "total": len(checks), "not_run": [name for name, *_ in todo], "parts": parts}
    (results / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (results / "index.html").write_text(page(report, results))
    print(f"\n{report['result'].upper()}: {passed} of {len(checks)} checks passed")
    for part in parts:
        for c in part["checks"]:
            if not c["passed"]:
                print(f"  {part['name']}: {c['check']}: {c['detail']}")
    if todo:
        print("  Not run: " + ", ".join(report["not_run"]))
    print(f"Report: {results / 'index.html'}")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
