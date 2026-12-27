#!/usr/bin/env python3
"""Collect the source code of everything in a Valcon image, to publish next to it.

usage: collect-sources.py IMAGE.iso OUTPUT_DIR [--add DIR] [--keyring FILE] [--list]

  --add DIR        also pack the source archives in DIR, for example the sources/ folder of
                   the attack surface tools. A file named NAME-VERSION.tar.xz covers the
                   package NAME
  --keyring FILE   Debian's public keys, if this system's own are older than Debian 13
  --list           only check that every source is available, and show the size

The GPL and similar licences require this source from whoever gives out the image. This
takes the exact versions in the image, and Debian's own signatures protect every file:
the package lists come from Debian's dated archive, for the SNAPSHOT that the image was built with,
or the day of its commit without one. A source that can't be found stops the program.

IMAGE.iso needs built-from.txt beside it, as ../desktop/build.sh leaves it. It names the commit of
Valcon's own source, with the patches and build scripts of the packages that Valcon changes, and that
goes into the archives too. This has to run in a clone of the repository that has the commit.

OUTPUT_DIR gets the archives (2 GB at most each), SOURCES.txt, which says what is where,
and SHA256SUMS. Downloads are kept in OUTPUT_DIR-cache for the next run. Needs git, xorriso, squashfs-tools, gpgv, curl and debian-archive-keyring.
"""
import argparse
import concurrent.futures
import hashlib
import lzma
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

KEYRING = "/usr/share/keyrings/debian-archive-keyring.gpg"
SNAPSHOT = "https://snapshot.debian.org/archive"
# archive, suite, address of the live archive. The last two are read only when the first
# three lack something: the assistant's model server comes from them.
SUITES = [
    ("debian", "trixie", "https://deb.debian.org/debian"),
    ("debian", "trixie-updates", "https://deb.debian.org/debian"),
    ("debian-security", "trixie-security", "https://deb.debian.org/debian-security"),
    ("debian", "trixie-backports", "https://deb.debian.org/debian"),
    ("debian", "forky", "https://deb.debian.org/debian"),
]
COMPONENTS = ("main", "non-free-firmware")
# The boot loader is copied into the image but is not in its package list.
BOOT = ("grub2", "grub-efi-amd64-signed", "shim", "shim-signed")
PART_SIZE = 2_000_000_000
EXTRA = pathlib.Path(__file__).with_name("extra-sources.txt")


def run(*command, **options):
    return subprocess.run(command, check=True, stdout=subprocess.PIPE, **options).stdout


def fetch(url, to=None):
    command = ["curl", "-fsSL", "--retry", "4", "--retry-all-errors", url]
    return run(*command) if to is None else run(*command, "-o", str(to))


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def paragraphs(text):
    """The entries of a Debian control file, as dictionaries."""
    for block in text.split("\n\n"):
        entry, name = {}, None
        for line in block.splitlines():
            if line[:1] in " \t":
                entry[name] += "\n" + line.strip()
            else:
                name, _, value = line.partition(":")
                entry[name] = value.strip()
        if entry:
            yield entry


def read_origin(iso):
    """The commit that the image was built from, and its SNAPSHOT of Debian, or None."""
    path = iso.with_name("built-from.txt")
    if not path.is_file():
        sys.exit(f"{path} is missing. desktop/build.sh writes it beside the image")
    text = path.read_text()
    if f"{sha256(iso)}  {iso.name}" not in text.splitlines():
        sys.exit(f"{path} is about another image than {iso.name}")
    commit = re.search(r"^commit ([0-9a-f]{40})$", text, re.M)
    if not commit:
        sys.exit("The image was built with changes that are in no commit, so its source can't be given")
    snapshot = re.search(r"^DESKTOP=.* SNAPSHOT=(\d{8}T\d{6}Z)$", text, re.M)
    return commit[1], snapshot and snapshot[1]


def own_source(commit, cache):
    """Valcon's repository at that commit, as one file."""
    name = f"valcon-os-{commit[:12]}.tar"
    path = cache / name
    made = subprocess.run(["git", "-C", str(EXTRA.parents[1]), "archive", "--format=tar", f"--prefix={name[:-4]}/",
                           f"--output={path.resolve()}", f"{commit}:"], capture_output=True, text=True)
    if made.returncode:
        sys.exit(f"This repository does not have the image's commit {commit}:\n{made.stderr}")
    digest = sha256(path)
    size = path.stat().st_size
    path.replace(cache / digest)
    return name, digest, size, []


def read_image(iso, work):
    """The image's packages, the time of its commit, and the GRUB version in its boot loader."""
    run("xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/live/filesystem.squashfs", f"{work}/system",
        "-extract", "/.disk/info", f"{work}/info", "-extract", "/EFI/boot/grubx64.efi", f"{work}/grub",
        stderr=subprocess.DEVNULL)
    status = run("unsquashfs", "-cat", f"{work}/system", "var/lib/dpkg/status").decode()
    day, clock = re.search(r"(\d{8})-(\d\d:\d\d)", pathlib.Path(work, "info").read_text()).groups()
    grub = re.search(rb"grub\.debian,\d+,Debian,grub2,([^,]+),", pathlib.Path(work, "grub").read_bytes())
    installed = [p for p in paragraphs(status) if p["Status"].split()[2] == "installed"]
    return installed, f"{day}T{clock.replace(':', '')}00Z", grub[1].decode()


def needed_sources(installed):
    """{(source, version): packages}: what was compiled, and what was built into it."""
    needed = {}
    for package in installed:
        source = re.fullmatch(r"(\S+)(?: \((.+)\))?", package.get("Source", package["Package"]))
        needed.setdefault((source[1], source[2] or package["Version"]), set()).add(package["Package"])
        for field in ("Built-Using", "Static-Built-Using"):
            for name, version in re.findall(r"(\S+) \(= (\S+)\)", package.get(field, "")):
                needed.setdefault((name, version), set()).add(package["Package"])
    return needed


def read_suite(archive, suite, live, date, keyring, work):
    """A suite's source packages on that date, after checking Debian's signature."""
    base = f"{SNAPSHOT}/{archive}/{date}"
    signed = pathlib.Path(work, f"{suite}.InRelease")
    fetch(f"{base}/dists/{suite}/InRelease", signed)
    check = subprocess.run(["gpgv", "--keyring", keyring, "--output", "-", signed], capture_output=True)
    if check.returncode:
        sys.exit(f"Debian's signature on {suite} could not be checked:\n{check.stderr.decode()}")
    release = check.stdout.decode()
    sums = dict(reversed(line.split()[::2]) for line in release.partition("\nSHA256:")[2].splitlines() if line[:1] == " ")
    sources = {}
    for component in COMPONENTS:
        name = f"{component}/source/Sources.xz"
        if name not in sums:
            continue
        data = fetch(f"{base}/dists/{suite}/{name}")
        if hashlib.sha256(data).hexdigest() != sums[name]:
            sys.exit(f"{suite} {name} does not match Debian's signed list")
        for entry in paragraphs(lzma.decompress(data).decode()):
            files = [line.split() for line in entry["Checksums-Sha256"].split("\n") if line]
            sources[entry["Package"], entry["Version"]] = [
                (name, digest, int(size), [f"{root}/{entry['Directory']}/{name}" for root in (live, base)])
                for digest, size, name in files]
    return sources


def read_extra():
    """{part: [(file name, checksum, address)]} from extra-sources.txt."""
    extra = {}
    for line in EXTRA.read_text().splitlines():
        if line and not line.startswith("#"):
            part, digest, name, url = (field.strip() for field in line.split("|"))
            extra.setdefault(part, []).append((name, digest, url))
    return extra


def download(file, folder):
    """Fetch one file into the folder, from the first address that has the right contents."""
    name, digest, _, urls = file
    path = folder / digest
    if path.is_file() and sha256(path) == digest:
        return
    for url in urls:
        try:
            fetch(url, path)
        except subprocess.CalledProcessError:
            continue
        if sha256(path) == digest:
            return
        path.unlink()
    sys.exit(f"Could not download {name} with the right checksum from {' or '.join(urls)}")


def pack(sources, cache, output, image):
    """Write the archives, and return the archive that holds each source."""
    parts, where, used = [[]], {}, 0
    for key in sorted(sources):
        size = sum(file[2] for file in sources[key][1])
        if used and used + size > PART_SIZE:
            parts.append([])
            used = 0
        used += size
        parts[-1].append(key)
    for number, keys in enumerate(parts, 1):
        archive = output / f"{image}-sources-{number}of{len(parts)}.tar"
        with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT) as tar:
            for name, version in keys:
                where[name, version] = archive.name
                for file, digest, *_ in sources[name, version][1]:
                    info = tar.gettarinfo(cache / digest, f"{image}-sources/{name}_{version.replace(':', '%3a')}/{file}")
                    info.uid = info.gid = info.mtime = 0
                    info.uname = info.gname = "root"
                    info.mode = 0o644
                    with open(cache / digest, "rb") as data:
                        tar.addfile(info, data)
    return where


def main():
    parser = argparse.ArgumentParser(usage=__doc__.split("usage: ")[1].splitlines()[0])
    parser.add_argument("iso", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    parser.add_argument("--add", type=pathlib.Path)
    parser.add_argument("--keyring", type=pathlib.Path, default=KEYRING)
    parser.add_argument("--list", action="store_true")
    options = parser.parse_args()
    image = options.iso.stem
    options.output.mkdir(parents=True, exist_ok=True)
    cache = options.output.with_name(options.output.resolve().name + "-cache")
    cache.mkdir(exist_ok=True)

    extra = read_extra()
    added = sorted(options.add.iterdir()) if options.add else []
    sources = {}    # (name, version): (packages, [(file name, sha256, size, addresses)])
    commit, snapshot = read_origin(options.iso)
    with tempfile.TemporaryDirectory() as work:
        installed, date, grub = read_image(options.iso, work)
        # The image carries the time of its commit. Its packages are from the snapshot, which can be of another day.
        date = snapshot or date
        needed = needed_sources(installed)
        debian = {}
        for archive, suite, live in SUITES:
            if suite == "trixie-backports" and all(key in debian for key in needed):
                break
            for key, files in read_suite(archive, suite, live, date, options.keyring, work).items():
                debian.setdefault(key, files)
        # The image names its GRUB version. For the others, take every version of that day.
        needed.setdefault(("grub2", grub), set()).add("boot loader")
        for name in BOOT:
            versions = [key for key in debian if key[0] == name]
            if not versions:
                sys.exit(f"Debian's list for {date} has no {name}")
            for key in versions if name != "grub2" else ():
                needed.setdefault(key, set()).add("boot loader")

    # A tool that Valcon packs has its makers' name, which can be the name of a package of Debian's. Its source is not Debian's.
    made = {package["Package"] for package in installed if package.get("Maintainer", "").startswith("CAZO NET <")}
    missing = []
    for (name, version), packages in needed.items():
        if (name, version) in debian and not packages <= made:
            sources[name, version] = packages, debian[name, version]
            continue
        if f"{name} {version}" in extra:
            continue
        for package in sorted(packages):
            own = [file for file in added if file.name.startswith(f"{package}-")]
            if own:
                for file in own:
                    (cache / sha256(file)).write_bytes(file.read_bytes())
                sources[package, version] = {package}, [(f.name, sha256(f), f.stat().st_size, []) for f in own]
            elif package not in extra:
                missing.append(f"{package} (source {name} {version})")
    if missing:
        sys.exit("No source found for:\n  " + "\n  ".join(sorted(missing))
                 + f"\nAdd it to {EXTRA.name}, or pass --add.")
    notes = []
    sources["valcon-os", commit] = {"Valcon's own parts, and its changes to the packages of others"}, [own_source(commit, cache)]
    names = {package["Package"] for package in installed} | {"image"}
    for name, version in needed:
        if f"{name} {version}" in extra and (name, version) not in sources:
            sources[name, version] = needed[name, version], [(file, digest, 0, [url]) for file, digest, url in extra[f"{name} {version}"]]
    for part in sorted(names & extra.keys()):
        for name, digest, url in extra[part]:
            if digest == "-":
                notes.append(f"{part}: {url}")
            else:
                sources[part, name] = {part}, [(name, digest, 0, [url])]

    files = [file for _, listed in sources.values() for file in listed]
    total = sum(file[2] for file in files)
    print(f"{image}: {len(installed)} packages from {len(sources)} sources, {total / 1e9:.1f} GB, Debian of {date}")
    if options.list:
        return
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for _ in pool.map(lambda file: download(file, cache), files):
            pass
    where = pack(sources, cache, options.output, image)

    with open(options.output / "SOURCES.txt", "w") as out:
        print(f"Source code for {image}.iso\n\n"
              "Every program in the image that comes from someone else, with the exact version, the\n"
              "archive that holds its source code, and the packages made from it.\n", file=out)
        for name, version in sorted(sources):
            print(f"{name} {version} | {where[name, version]} | {', '.join(sorted(sources[name, version][0]))}", file=out)
        for note in notes:
            print(f"{note}", file=out)
    with open(options.output / "SHA256SUMS", "w") as out:
        for path in sorted(options.output.glob("*.tar")) + [options.output / "SOURCES.txt"]:
            print(f"{sha256(path)}  {path.name}", file=out)
    print(f"Wrote {len(set(where.values()))} archives to {options.output}")


if __name__ == "__main__":
    main()
