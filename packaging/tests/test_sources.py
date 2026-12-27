#!/usr/bin/env python3
"""Check collect-sources.py and extra-sources.txt, and the archives that it made.

usage: test_sources.py [OUTPUT_DIR]

It runs collect-sources.py on made-up packages without a source, to check that it stops, and checks that
extra-sources.txt has the version of each package that the build scripts here take from Debian and change.
That needs no network and no archives.

With OUTPUT_DIR it also checks the archives there. Every line in SOURCES.txt must have its source in the archive it names. For a Debian source,
the .dsc file must be for that name and version, and every file it lists must be there with
the right checksum.
"""
import contextlib
import hashlib
import importlib.util
import io
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile
from unittest import mock

TOP = pathlib.Path(__file__).resolve().parents[2]
script = TOP / "packaging/collect-sources.py"
spec = importlib.util.spec_from_file_location("collect_sources", script)
collect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect)


def check_archives(output):
    found = {}    # archive: {folder: {file: sha256}}
    descriptions = {}
    for line in (output / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        assert collect.sha256(output / name) == digest, name
    for path in sorted(output.glob("*.tar")):
        with tarfile.open(path) as tar:
            for member in tar:
                _, folder, name = member.name.split("/")
                data = tar.extractfile(member).read()
                found.setdefault((path.name, folder), {})[name] = hashlib.sha256(data).hexdigest()
                if name.endswith(".dsc"):
                    descriptions[path.name, folder] = data.decode()
    listed = 0
    for line in (output / "SOURCES.txt").read_text().splitlines():
        if line.count(" | ") != 2:
            continue
        source, archive, _ = line.split(" | ")
        name, version = source.split(" ", 1)
        key = archive, f"{name}_{version.replace(':', '%3a')}"
        assert key in found, line
        listed += 1
        if key in descriptions:
            text = descriptions[key]
            assert re.search(rf"^Source: {re.escape(name)}$", text, re.M), line
            assert re.search(rf"^Version: {re.escape(version)}$", text, re.M), line
            sums = text.partition("Checksums-Sha256:")[2].split("\n")[1:]
            for entry in sums:
                if not entry.startswith(" "):
                    break
                digest, _, file = entry.split()
                assert found[key].get(file) == digest, f"{file} of {source}"
    assert listed == len(found), f"{len(found)} sources in the archives, {listed} in SOURCES.txt"
    print(f"PASS  {listed} sources, {len(descriptions)} of them checked against their Debian description")


def check_refusal():
    def attempt(package, *options):
        # Debian has a package with the name of the tool, in a version that ours could have one day.
        debian = {("grub2", "2"): [], ("shim", "1"): [], ("shim-signed", "1"): [], ("grub-efi-amd64-signed", "1"): [], ("gitleaks", "8.30.1-2"): []}
        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(collect, "read_image", return_value=([package], "20260101T000000Z", "2")), \
                mock.patch.object(collect, "read_suite", return_value=debian), \
                mock.patch.object(collect, "read_origin", return_value=("a" * 40, None)), \
                mock.patch.object(collect, "own_source", return_value=("valcon-os.tar", "0" * 64, 1, [])), \
                mock.patch.object(sys, "argv", ["collect", "x.iso", work, "--list", *options]):
            collect.main()

    maker = "CAZO NET <https://github.com/Cazo-Net/valcon-os>"
    made_up = {"Package": "gowitness", "Version": "3.2.2-2", "Maintainer": maker}
    for package in made_up, {"Package": "gitleaks", "Version": "8.30.1-2", "Maintainer": maker}:
        try:
            attempt(package)
        except SystemExit as stop:
            assert f"{package['Package']} (source" in str(stop)
        else:
            raise AssertionError("a package without a source was accepted")
    attempt({"Package": "gitleaks", "Version": "8.30.1-2", "Maintainer": "Debian Go Packaging Team <x@debian.org>"})     # Debian's own
    with tempfile.TemporaryDirectory() as folder:
        pathlib.Path(folder, "gowitness-3.2.2.tar.xz").write_bytes(b"source")
        attempt(made_up, "--add", folder)
        try:
            attempt({"Package": "gowit", "Version": "1", "Maintainer": maker}, "--add", folder)
        except SystemExit:
            pass
        else:
            raise AssertionError("another package's source was accepted")
    print("PASS  stops when a package has no source")


def refused(call, *arguments):
    try:
        call(*arguments)
    except SystemExit:
        return True
    return False


def check_origin():
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        iso, about = folder / "valcon.iso", folder / "built-from.txt"
        iso.write_bytes(b"image")
        assert refused(collect.read_origin, iso), "an image without built-from.txt was accepted"
        commit, digest = "0123456789" * 4, hashlib.sha256(b"image").hexdigest()

        def write(commit_line, options, checksum=digest):
            about.write_text(f"commit {commit_line}\nDESKTOP=kde {options}\n\n{checksum}  valcon.iso\n")

        write(commit, "TOOLS=1 SNAPSHOT=20261224T000000Z")
        assert collect.read_origin(iso) == (commit, "20261224T000000Z")
        write(commit, "TOOLS=1 SNAPSHOT=")
        assert collect.read_origin(iso) == (commit, None)
        write(f"{commit} with changes", "SNAPSHOT=")
        assert refused(collect.read_origin, iso), "an image with changes that are in no commit was accepted"
        write(commit, "SNAPSHOT=", "0" * 64)
        assert refused(collect.read_origin, iso), "the built-from.txt of another image was accepted"

        assert refused(collect.own_source, "0" * 40, folder), "a commit that is not there was accepted"
        head = subprocess.run(["git", "-C", str(TOP), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        name, digest, size, _ = collect.own_source(head, folder)
        assert (folder / digest).stat().st_size == size and collect.sha256(folder / digest) == digest
        with tarfile.open(folder / digest) as tar:
            assert f"{name[:-4]}/packaging/collect-sources.py" in tar.getnames()
    print("PASS  finds the commit of an image, and packs Valcon's own source")


def check_versions():
    extra = {file for files in collect.read_extra().values() for file, *_ in files}
    scripts = subprocess.run(["git", "-C", str(TOP), "grep", "-l", "^[^#]*apt-get source", "--", "*.sh"],
                             check=True, capture_output=True, text=True).stdout.split()
    count = 0
    for script in scripts:
        text = (TOP / script).read_text()
        # The scripts write it as source=VERSION, as "ark) source=VERSION" or as: build NAME VERSION. ClamAV has Debian 13's
        # packaging around newer source.
        versions = dict(re.findall(r"^\s*(?:(\S+)\) )?(?:source|llama)=([^$\s]+-[^$\s]+)", text, re.M)[::-1]) | dict(re.findall(r"^build (\S+) (\S+-\S+) ", text, re.M))
        assert versions, f"{script}: no version found"
        packaging = re.search(r"^packaging=(\S+)", text, re.M)
        names = re.findall(r"apt-get source \"([\w.+-]+)=", text)
        for name, version in versions.items():
            name = name or names[0]
            version = version.split(":")[-1]
            around = packaging[1] if packaging else version
            for file in f"{name}_{version.rsplit('-', 1)[0]}.orig.tar", f"{name}_{around}.debian.tar":
                assert any(have.startswith(f"{file}.") for have in extra), f"extra-sources.txt lacks {file}, which {script} takes"
            count += 1
    x11 = re.search(r"^version=(\S+)-", (TOP / "desktop/recon/x11/build.sh").read_text(), re.M)[1]
    assert f"xwayland-satellite-{x11}.tar.gz" in extra, f"extra-sources.txt lacks xwayland-satellite {x11}"
    print(f"PASS  extra-sources.txt has the versions of {count + 1} programs that Valcon changes")


if len(sys.argv) > 2:
    sys.exit(__doc__)
check_refusal()
check_origin()
check_versions()
if len(sys.argv) == 2:
    check_archives(pathlib.Path(sys.argv[1]))
