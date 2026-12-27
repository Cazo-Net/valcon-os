"""Identify the archive used in a VM test and write its result record."""
import hashlib
import json
import re


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive_info(package, require_checksum=False):
    digest = sha256(package)
    checksum = package.with_name(package.name + ".sha256")
    expected = f"{digest}  {package.name}"
    verified = checksum.exists()
    if verified:
        if checksum.read_text().splitlines() != [expected]:
            raise ValueError(f"{package.name} does not match {checksum.name}")
    elif require_checksum:
        raise ValueError(f"Missing {checksum.name}")

    # New VM builds also record the ISO from which they were made. A trial
    # can lack the record, or have been made from an unpacked filesystem.
    source = package.with_name(package.name + ".from")
    iso = None
    if source.exists():
        lines = source.read_text().splitlines()
        if len(lines) != 2 or lines[1] != expected:
            raise ValueError(f"{source.name} does not describe this archive")
        if lines[0] != "trial filesystem (no ISO checksum)":
            match = re.fullmatch(r"iso ([0-9a-f]{64}) (.+)", lines[0])
            if not match:
                raise ValueError(f"Invalid ISO record in {source.name}")
            iso = {"file": match[2], "sha256": match[1]}

    return {"sha256": digest, "bytes": package.stat().st_size,
            "checksum_verified": verified, "source_iso": iso}


def write_result(folder, record):
    """Replace the report in one operation so readers never see half a JSON file."""
    temporary = folder / "results.json.tmp"
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(folder / "results.json")
