#!/usr/bin/env python3
"""Run the tests that need no virtual machine, each in its own throwaway Debian 13 container without a network.

    tests/checks/run.py                          # every test, and the syntax of all files
    tests/checks/run.py test_vault test_store    # only these
    tests/checks/run.py --native                 # compile the apps in C++ and run their tests

It needs Docker. A new test_*.py or test_*.sh is found by itself. GitHub runs this for every pull request
(.github/workflows/tests.yml). APT_PROXY is an optional HTTP proxy for Debian's packages.
"""
import argparse
import concurrent.futures
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
APPS = ROOT / "desktop/apps"
# Where git keeps the history, which is elsewhere in a second working folder (git worktree)
HISTORY = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

# These need more than a container. The name says which test, the text what it needs.
ELSEWHERE = {
    "test_customize": "needs the finished desktop; desktop/tests/customize_test.py tries it in the image",
    "test_gaming": "installs the real add-on; run desktop/tests/containers.py gaming",
    "test_graphics": "installs the real drivers; run desktop/tests/containers.py graphics",
    "test_machine": "starts a virtual machine inside an installed Valcon",
    "test_phone": "needs the packages that desktop/settings/kdeconnect/build.sh makes",
}
# As root, and what has to come before. All others run as an ordinary user.
AS_ROOT = {
    "test_root_terminal": "",
    "test_automatic_updates": "",
    "test_updates_server": "",
    "test_image_update": "",
    "test_image_list": "for n in 0 1 2 3 4 5 6 7; do [ -e /dev/loop$n ] || mknod /dev/loop$n b 7 $n; done;",
    "test_kernel_updates": "",
    "test_address": "",
    "test_packages": "",
    "test_engines_unity": "",
    "test_disk_check": "mkdir -p /run/log/journal; systemd-machine-id-setup 2>/dev/null; /usr/lib/systemd/systemd-journald & sleep 1;",
}

# Valcon's own files go where the image has them.
PREPARE = """
for part in /repo/desktop/desktops/kde /repo/desktop/*; do
    case $part in */common|*/vm|*/installer) continue ;; esac
    [ ! -d "$part/includes" ] || cp -r --no-preserve=ownership "$part/includes/." /
done
chmod 1777 /tmp; install -d -o worker -m 700 /run/user/1000
export LANG=C.UTF-8
"""
SYSTEM_BUS = "mkdir -p /run/dbus; dbus-daemon --system --fork\n"
WORKER = "setpriv --reuid worker --regid worker --init-groups env HOME=/home/worker USER=worker XDG_RUNTIME_DIR=/run/user/1000"
SCREEN = "dbus-run-session -- xvfb-run -a -s '-screen 0 1600x1000x24'"

SYNTAX = r"""
bad=0; wrong() { echo "WRONG: $1"; bad=1; }
cd /repo
while IFS= read -r file; do
    [ -f "$file" ] && [ ! -L "$file" ] || continue
    first=$(head -c 80 "$file" | tr -d '\0' | head -n 1)
    case "$file:$first" in
    *.py:*|*:'#!'*python*) python3 -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$file" || wrong "$file" ;;
    *:'#!'*bash*) bash -n "$file" && shellcheck -S error "$file" || wrong "$file" ;;
    *.sh:*|*:'#!'*sh*) sh -n "$file" && shellcheck -s sh -S error "$file" || wrong "$file" ;;
    *.json:*) python3 -m json.tool "$file" /dev/null || wrong "$file" ;;
    *.policy:*|*.svg:*|*.xml:*) xmllint --noout --nonet "$file" || wrong "$file" ;;
    */share/applications/*.desktop:*) desktop-file-validate "$file" || wrong "$file" ;;
    esac
done
exit $bad
"""

NATIVE = f"""
set -e
{PREPARE}
mkdir /build; cp -r /repo/desktop/apps/native /repo/desktop/apps/traffic /build/; cd /build
cp /repo/desktop/desktops/kde/frame/shape.h native/shared/
make -s -C traffic
cmake -G Ninja -S native -B out -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DTESTS=ON
cmake --build out
cmake --install out >/dev/null; ldconfig
failed=0; cd /   # there is no system bus here: the editor's test plays the part of polkit itself
for test in /build/out/tests/*-test; do
    echo "== $test"
    {WORKER} QT_QPA_PLATFORM=offscreen dbus-run-session -- "$test" || failed=1
done
exit $failed
"""


def container(image, script, given=None, limit=900):
    """The return code and what it wrote. Privileged, because the tests make namespaces and disks of their own."""
    name = f"valcon-{os.getpid()}-{time.monotonic_ns()}"
    try:
        done = subprocess.run(["docker", "run", "--rm", "--init", "--interactive", "--name", name, "--privileged", "--network", "none",
                               "--volume", f"{ROOT}:/repo:ro", "--volume", f"{HISTORY}:{HISTORY}:ro", image, "bash", "-c", script],
                              input=given or "", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=limit)
    except subprocess.TimeoutExpired as late:
        subprocess.run(["docker", "rm", "--force", name], stdout=subprocess.DEVNULL)
        return 1, (late.stdout or b"").decode(errors="replace") + f"\nStopped after {limit} seconds."
    return done.returncode, done.stdout


def build(target):
    subprocess.run(["docker", "build", "--quiet", "--target", target, "--tag", f"valcon-{target}", "--build-arg", f"APT_PROXY={os.environ.get('APT_PROXY', '')}",
                    *(["--network", "host"] if os.environ.get("APT_PROXY") else []), "--file", pathlib.Path(__file__).with_name("Dockerfile"), APPS],
                   check=True, stdout=subprocess.DEVNULL)


def tracked():
    return subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def syntax():
    return container("valcon-tests", SYNTAX, given=tracked())


def one(path):
    name = pathlib.Path(path).stem
    program = "bash" if path.endswith(".sh") else "python3 -B"
    start = f"{AS_ROOT[name]} exec" if name in AS_ROOT else f"exec {WORKER}"
    return container("valcon-tests", f"{PREPARE}{SYSTEM_BUS}cd /\n{start} {SCREEN} {program} /repo/{path}")


def say(name, code, text, began):
    skipped = re.search(r"skipped=(\d+)", text)
    print(f"{'FAIL' if code else 'PASS'} {name} ({time.monotonic() - began:.0f} s{', left out: ' + skipped[1] if skipped else ''})", flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tests", nargs="*", help="only these, by name")
    parser.add_argument("--native", action="store_true", help="compile the apps in C++ and run their tests")
    args = parser.parse_args()
    if args.native:
        build("native")
        code, text = container("valcon-native", NATIVE, limit=1500)
        print(text)
        return code

    paths = [path for path in tracked().split() if re.search(r"(^|/)test_[^/]*\.(py|sh)$", path)]
    found = {pathlib.Path(path).stem: path for path in paths}
    if len(found) < len(paths):
        parser.error("two tests have the same name, so one of them would be left out")
    if unknown := set(args.tests) - set(found):
        parser.error(f"no such test: {', '.join(sorted(unknown))}")
    jobs = {name: lambda path=path: one(path) for name, path in found.items() if name not in ELSEWHERE and (not args.tests or name in args.tests)}
    if not args.tests:
        jobs["syntax"] = syntax
    build("tests")

    def run(name):
        began = time.monotonic()
        code, text = jobs[name]()
        return name, say(name, code, text, began), text

    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        failed = [(name, text) for name, code, text in pool.map(run, jobs) if code]
    for name, text in failed:
        print(f"\n===== {name}\n{text}")
    if not args.tests:
        for name, reason in ELSEWHERE.items():
            print(f"NOT RUN {name}: {reason}")
    print(f"\n{len(jobs) - len(failed)} of {len(jobs)} passed.")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
