#!/usr/bin/env python3
"""Check that local release files and optional test reports describe one build.

This does not sign, upload, mount or modify anything. It checks consistency of
the supplied files, not whether the build is trustworthy or the tests sufficient.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    require(path.is_file() and path.stat().st_size > 0, f"Missing or empty file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def lines(path):
    return path.read_text().splitlines()


def field(record, prefix):
    found = [line[len(prefix):] for line in record if line.startswith(prefix)]
    require(len(found) == 1, f"Expected one {prefix.strip()} field in the record")
    return found[0]


def checksum_line(record, name):
    found = [line for line in record if line.endswith("  " + name)]
    require(len(found) == 1 and re.fullmatch(r"[0-9a-f]{64}", found[0].split("  ", 1)[0]),
            f"Expected one SHA-256 for {name}")
    return found[0]


def archive(path):
    sha = digest(path)
    expected = f"{sha}  {path.name}"
    require(lines(path.with_name(path.name + ".sha256")) == [expected],
            f"Checksum file does not match {path.name}")
    return {"file": path.name, "sha256": sha, "bytes": path.stat().st_size}


def verify_artifacts(build, baseline, version):
    require(re.fullmatch(r"[0-9][A-Za-z0-9.+~-]*", version), "Invalid version")
    iso = archive(build / f"valcon-desktop-{version}-amd64.iso")
    require(iso["bytes"] < 8 * 2**30, "The ISO must be smaller than 8 GiB")
    iso_line = f'{iso["sha256"]}  {iso["file"]}'
    iso_record = f'iso {iso["sha256"]} {iso["file"]}'

    record = lines(build / "built-from.txt")
    commit = field(record, "commit ")
    require(re.fullmatch(r"[0-9a-f]{40}", commit), "The build must name a clean Git commit")
    settings = "DESKTOP=" + field(record, "DESKTOP=")
    require(re.fullmatch(r"DESKTOP=kde TOOLS=1 AI=1 RECON=1 SNAPSHOT=[0-9]{8}T[0-9]{6}Z", settings),
            "The release build must include KDE and all three parts with a fixed SNAPSHOT")
    require(checksum_line(record, iso["file"]) == iso_line, "The build record names another ISO")
    pictures = build / "pictures.yml.xz"
    picture_line = f"{digest(pictures)}  {pictures.name}"
    require(checksum_line(record, pictures.name) == picture_line, "The pictures archive changed")

    saved_list = baseline / f"{version}.list"
    saved = lines(baseline / f"{version}.from")
    require("iso " + field(saved, "iso ") == iso_record, "The update baseline names another ISO")
    require(field(saved, "commit ") == commit, "The update baseline names another commit")
    require("DESKTOP=" + field(saved, "DESKTOP=") == settings, "The update baseline has other build settings")
    require(checksum_line(saved, pictures.name) == picture_line, "The baseline names other pictures")
    require(field(saved, "list ") == digest(saved_list), "The saved update list changed")
    require(re.fullmatch(r"[0-9a-f]{64}", field(saved, "image-id ")), "The baseline has no valid image ID")

    machines = {}
    for machine in ("vmware", "virtualbox"):
        vm = archive(build / f"valcon-{version}-{machine}.zip")
        vm_line = f'{vm["sha256"]}  {vm["file"]}'
        require(lines(build / (vm["file"] + ".from")) == [iso_record, vm_line],
                f"{vm['file']} was not recorded as built from this ISO")
        machines[machine] = vm
    return iso, machines, commit


def all_checks_pass(checks):
    return isinstance(checks, list) and bool(checks) and all(
        isinstance(check, dict) and check.get("passed") is True for check in checks)


def verify_image_report(path, iso):
    report = json.loads(path.read_text())
    require(report.get("iso") == iso["file"] and report.get("sha256") == iso["sha256"],
            f"{path}: image report is for another ISO")
    require(report.get("result") == "passed" and report.get("not_run") == [],
            f"{path}: image test did not pass")
    parts = report.get("parts", [])
    require(isinstance(parts, list) and bool(parts), f"{path}: no test parts")
    require(all(isinstance(part, dict) and all_checks_pass(part.get("checks")) for part in parts),
            f"{path}: missing or failed image checks")
    folders = {part.get("folder") for part in parts}
    require({"live", "install-bios", "install-secureboot"} <= folders,
            f"{path}: live, BIOS and Secure Boot cases must be present")
    total = sum(len(part["checks"]) for part in parts)
    require(report.get("passed") == total and report.get("total") == total,
            f"{path}: inconsistent image test totals")


def verify_vm_report(path, iso, vm, machine):
    report = json.loads(path.read_text())
    require(report.get("machine") == machine and report.get("file") == vm["file"],
            f"{path}: wrong VM archive")
    require(report.get("complete") is True and report.get("passed") is True
            and all_checks_pass(report.get("checks")), f"{path}: VM test did not pass")
    require(report.get("encrypt") is True and report.get("power_cut") is False,
            f"{path}: expected a regular encrypted first-start test")
    artifact = report.get("artifact")
    require(isinstance(artifact, dict) and artifact.get("sha256") == vm["sha256"]
            and artifact.get("bytes") == vm["bytes"] and artifact.get("checksum_verified") is True,
            f"{path}: VM report does not verify this archive")
    require(artifact.get("source_iso") == {"file": iso["file"], "sha256": iso["sha256"]},
            f"{path}: VM report does not identify this ISO")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="output-desktop with the ISO, ZIPs and their build records")
    parser.add_argument("baseline", type=Path, help="folder with the release's .list and .from files")
    parser.add_argument("--version", default=None, help="default: repository VERSION")
    parser.add_argument("--image-report", type=Path, help="report from image_test.py")
    parser.add_argument("--vmware-report", type=Path, help="results.json from an encrypted VMware test")
    parser.add_argument("--virtualbox-report", type=Path, help="results.json from an encrypted VirtualBox test")
    args = parser.parse_args(argv)
    try:
        version = args.version or (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
        iso, vms, commit = verify_artifacts(args.build, args.baseline, version)
        print(f"PASS: ISO, both VM archives, pictures and update baseline agree for {commit}")
        reports = [("image", args.image_report), ("vmware", args.vmware_report), ("virtualbox", args.virtualbox_report)]
        for machine, path in reports:
            if path is None:
                print(f"NOT CHECKED: {machine} test report")
                continue
            if machine == "image":
                verify_image_report(path, iso)
            else:
                verify_vm_report(path, iso, vms[machine], machine)
            print(f"PASS: {machine} report describes those files")
        print("Local consistency only; native VM, hardware, update, source and signing checks remain separate.")
        return 0
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
