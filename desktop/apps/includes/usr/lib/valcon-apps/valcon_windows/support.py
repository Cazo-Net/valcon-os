"""Windows support: Wine, and Mono for programs that need .NET. The user gets it with one click, and it is not a part of the image.
Proton, which is Wine with many repairs for games, comes later: with the first large game, or with a program that doesn't run in Wine.

It lies in the user's own folder, so nothing here needs the administrator's password. Both come from their makers on GitHub
and are checked. Wine is the version of winehq.org, built by Kron4ek so that it runs 32-bit programs without a 32-bit Linux.
"""
import contextlib
import fcntl
import functools
import hashlib
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile

from valcon_apps.addon import Problem, download, span, tell

from . import look, seal

PLACE = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local/share") / "valcon-windows"
# Tried together. Change them only after trying some programs.
VERSION = "wine-11.0-1"
WINE = ("https://github.com/Kron4ek/Wine-Builds/releases/download/11.0/wine-11.0-amd64-wow64.tar.xz",
        "39574efa1132c3ca0d5c77dd2eddbe4a49cca0d6cc2c290ff4924493a1c40314")
MONO = ("https://github.com/wine-mono/wine-mono/releases/download/wine-mono-10.4.1/wine-mono-10.4.1-x86.tar.xz",
        "a16606ef0724202e6a6848ece6e0cbba64d11e2f11aefe744af1d93c6d9f99bb")
DOWNLOAD_MB = 113
# GE-Proton, the same as Gaming's in proton.py there. Only the Wine in it is used, behind the same seal, without its container and scripts.
PROTON_VERSION = "GE-Proton11-19"
PROTON = (f"https://github.com/GloriousEggroll/proton-ge-custom/releases/download/{PROTON_VERSION}/{PROTON_VERSION}-x86_64.tar.gz",
          "84f8a906b3bf0597489050ddc709f205ba13668debeb412e26c921675b877f9f")
PROTON_MB = 599
# What only games need, and what only 32-bit Linux needs. Without all of wine/i386-unix it doesn't start.
PROTON_LEAVES = ("files/lib/i386-linux-gnu", "files/lib/wine/d7vk", "files/lib/wine/nv*", "files/lib/wine/icu", "files/share/default_pfx", "files/share/fonts",
                 "files/share/soundfonts", "files/share/espeak-ng-data", "files/share/libtashkeel_model.ort")
# Microsoft's .NET for the programs that need it, which are many of the newer ones. It is free software (MIT), and nuget.org is where Microsoft
# offers its parts one by one. Programs made for .NET 3 to 8 run with version 8, although Microsoft ended its support in November 2026: HandBrake
# breaks with version 10. That one is for programs made for .NET 9 and 10.
NET_VERSIONS = {8: "8.0.34", 10: "10.0.16"}
NET_PARTS = {"netcore": "Microsoft.NETCore.App", "windowsdesktop": "Microsoft.WindowsDesktop.App"}
NET = {
    ("x64", 8): {"netcore": "8924cfef40729b5e5eb75112146626c0b81e45d29436917d32c311c3f795d205",
                  "windowsdesktop": "3f522c10d9fd93f42035bfb9ad8ee8300ad8b634c5d00e409bff99dfbcec548f"},
    ("x86", 8): {"netcore": "46545c708dcdbda4f94853d632958bae57431eb1575181193af7748921830a06",
                  "windowsdesktop": "042f3d117444a9622d12d39e06f27d0524ac53c84b1f04cb17158a9aaa258e4a"},
    ("x64", 10): {"netcore": "e5ecd16b22cc7e7268a7974845e343f893749e17d60a0c5af3913401c534bcfc",
                   "windowsdesktop": "78f2004aa778cd044cdcb0250b4d389ff12c5263eb3be856dd2db9991bd4ecb2"},
    ("x86", 10): {"netcore": "ab57b90dc7e311f60ba0d3ba24bcff7cb0317fffd48d31fa5f19099b66bf495d",
                   "windowsdesktop": "8b43130f8aebc6da6b376b9bc6daaf37594be0b3a22e26a28172f19d69dbf467"},
}
NET_FILES = {"netcore": "coreclr.dll", "windowsdesktop": "System.Windows.Forms.dll", "fxr": "hostfxr.dll"}
NET_LOCATIONS = {**{part: f"shared/{name}" for part, name in NET_PARTS.items()}, "fxr": "host/fxr"}
NET_MB = 78   # each of these, about
FREE_GB, PROTON_FREE_GB = 2.5, 4
MANAGED, RETIRED = ".valcon-runtime-lease-v1", ".valcon-runtime-retired"
TAG = "Signature: 8a477f597d28d172789f06886806bc55\n# Valcon can fetch this again, so backups leave it out.\n"

# Fixed Microsoft CDN URLs and hashes from the two winget-pkgs manifests
# Microsoft.VCRedist.2015+.{x86,x64}, version 14.52.37029.0 (2026-11-06).
# https://github.com/microsoft/winget-pkgs/tree/master/manifests/m/Microsoft/VCRedist/2015%2B
VC_VERSION = "14.52.37029.0"
VC_RELEASE = "https://download.visualstudio.microsoft.com/download/pr/78d061c5-9ef3-42ab-98ed-3309d1095dc4/"
VC_HASHES = {
    "VC_redist.x86.exe": "7b0117e6e20e9e349029c000a8a2715a52cf37c15b6bb697b2908e8bc7066cdf",
    "VC_redist.x64.exe": "9c02c9ed120f671b900e6b9471d890e3b2414117a7e53f4ae2e855466fa2b7c9",
}
VC_LIMIT = 100 << 20   # refuse an unexpected cache file masquerading as a redistributable


def vc_place():
    folder = PLACE / "vcredist"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    (folder / "CACHEDIR.TAG").write_text(TAG)
    version = folder / VC_VERSION
    version.mkdir(exist_ok=True, mode=0o700)
    return version


def vc_verified(path, checksum):
    """Recheck cached bytes, not a marker or a name. Never follow a link or read a pipe."""
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as file:
            about = os.fstat(file.fileno())
            return stat.S_ISREG(about.st_mode) and 0 < about.st_size <= VC_LIMIT and hashlib.file_digest(file, "sha256").hexdigest() == checksum
    except OSError:
        return False


def vc_ready():
    return all(vc_verified(vc_place() / name, checksum) for name, checksum in VC_HASHES.items())


def add_vc():
    """Fetch the two architectures once. Publish only verified, complete files."""
    place = vc_place()
    with locked(place):
        tidy()
        if not vc_ready() and shutil.disk_usage(PLACE).free < 500 * 10**6:
            raise Problem("Visual C++ needs 500 MB of free disk space for setup.")
        for at, (name, checksum) in enumerate(VC_HASHES.items()):
            if vc_verified(place / name, checksum):
                continue
            with fresh() as new:
                file = new / name
                with span(at / len(VC_HASHES), (at + 1) / len(VC_HASHES)):
                    download(f"{VC_RELEASE}{checksum.upper()}/{name}", checksum, file)
                if not vc_verified(file, checksum):
                    raise Problem("Visual C++ download verification failed.")
                file.replace(place / name)
        return tuple(place / name for name in VC_HASHES)


def install_vc(base, home):
    """Run only the pinned installers in the app's own offline seal.
    No screen, shared Windows folder, other downloads, or privileged host command.
    """
    place = vc_place()
    with locked(place, shared=True):
        if not vc_ready():
            raise Problem("Visual C++ download verification failed.")
        files = tuple(place / name for name in VC_HASHES)
        command = seal.command(base, home, [*seal.INSIDE, "vc14"], files=files)
        quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
        with seal.start(command, **quiet) as asked:
            try:
                return asked.wait(300) == 0
            except subprocess.TimeoutExpired:
                asked.kill()
                asked.wait()
                return False


def ready(proton=False):
    """The folder with Wine, or with Proton's, and an untouched Windows, or None. An older version works until the new one is there."""
    kind, version = ("proton", PROTON_VERSION) if proton else ("support", VERSION)
    found = sorted(folder.parent for folder in PLACE.glob(f"{kind}-*/home"))
    return next((folder for folder in found if folder.name == f"{kind}-{version}"), found[-1] if found else None)


def for_games(size):
    """True if a game of so many MB is to open with Proton: it is here, or worth its download and fetched without a question, and can draw on this computer."""
    return bool(size) and bool(ready(proton=True) or size >= look.LARGE and not metered()) and protons_3d()


@functools.cache
def protons_3d(patience=8):
    """True if Proton's way to 3D works with a graphics card of this computer. Else games are better off with Wine, whose way works with older cards too.
    It is asked behind the seal, where a game has to find the card as well."""
    with contextlib.suppress(OSError, subprocess.SubprocessError), tempfile.TemporaryDirectory() as empty:
        os.mkdir(f"{empty}/wine")   # it takes none
        quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
        with seal.start(seal.command(pathlib.Path(empty), empty, seal.VULKAN, screen=True), **quiet) as asked:
            try:
                return not asked.wait(patience)
            except subprocess.TimeoutExpired:   # a driver that hangs
                asked.kill()
    return False


@contextlib.contextmanager
def locked(folder, how=0, *, shared=False):
    """Hold a folder's own lock. It ends with this process, however that ends."""
    lock = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | how)
        yield
    finally:
        os.close(lock)


def prune_retired(base):
    """With the cache root locked, remove only a retired, lease-aware generation that nobody is using."""
    if base.is_symlink() or not (base / MANAGED).is_file() or not (base / RETIRED).is_file():
        return
    with contextlib.suppress(FileNotFoundError, BlockingIOError), locked(base, fcntl.LOCK_NB):
        shutil.rmtree(base)


@contextlib.contextmanager
def use(base, proton=False):
    """Pin the runtime before copying its prefix or binding it into a sandbox.
    Publication and lease acquisition share the root lock, so a selected path cannot vanish between them.
    """
    with contextlib.ExitStack() as stack:
        with locked(PLACE):
            if not base.is_dir():
                base = ready(proton=proton)
            if base is None or not base.is_dir():
                raise Problem("The Windows runtime is no longer here. Get Windows support in Matjon again.")
            stack.enter_context(locked(base, shared=True))
            kind, version = ("proton", PROTON_VERSION) if proton else ("support", VERSION)
            if base.name == f"{kind}-{version}":
                (base / RETIRED).unlink(missing_ok=True)   # explicitly selecting this version again, e.g. rollback
        try:
            yield base
        finally:
            stack.close()   # release the shared lease before trying exclusive cleanup
            # Cleanup is opportunistic; a failed cleanup must not obscure an app's result.
            with contextlib.suppress(OSError), locked(PLACE):
                prune_retired(base)


def publish(new, kind, version):
    """Publish a prepared generation atomically, without touching runtimes mounted by applications."""
    target = PLACE / f"{kind}-{version}"
    (new / MANAGED).touch()
    with locked(PLACE):
        if target.exists() or target.is_symlink():
            if not target.is_symlink() and (target / "home").is_dir() and (target / "wine").is_dir():
                (target / RETIRED).unlink(missing_ok=True)
                return   # same version already installed; never overwrite its live files
            raise Problem("Windows support has an incomplete runtime. Remove Windows support in Matjon and try again.")
        new.rename(target)
        for other in PLACE.glob(f"{kind}-*"):
            # Older Valcon versions never took leases. We cannot prove those runtimes are idle,
            # especially during an OS update, so preserve them until explicit removal.
            if other != target and not other.is_symlink() and (other / MANAGED).is_file():
                with contextlib.suppress(OSError):
                    (other / RETIRED).touch()
                    prune_retired(other)


@contextlib.contextmanager
def fresh():
    """A new folder for a download. Its lock tells tidy() that it is in use."""
    with contextlib.ExitStack() as stack:
        with locked(PLACE):   # so tidy() never sees it without its lock
            new = stack.enter_context(tempfile.TemporaryDirectory(dir=PLACE, prefix="new-"))
            stack.enter_context(locked(new))
        yield pathlib.Path(new)


def tidy():
    """Delete what a download left that was cut off, such as by switching the computer off."""
    with locked(PLACE):
        for left in PLACE.glob("new-*"):
            with contextlib.suppress(FileNotFoundError, BlockingIOError), locked(left, fcntl.LOCK_NB):   # it is gone, or still in use
                shutil.rmtree(left, ignore_errors=True)
        for kind in ("support", "proton"):
            for previous in PLACE.glob(f"{kind}-*"):
                with contextlib.suppress(OSError):
                    prune_retired(previous)


def add():
    if (old := ready()) and old.name == f"support-{VERSION}":
        return
    PLACE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (PLACE / "wine.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (old := ready()) or old.name != f"support-{VERSION}":
            fetch_wine()


def fetch_wine():
    tidy()
    if shutil.disk_usage(PLACE).free < FREE_GB * 10**9:
        raise Problem(f"Windows support needs {FREE_GB} GB of free disk space.")
    with fresh() as new:
        new = new / "support"
        wine = new / "wine"
        (wine / "share/wine/mono").mkdir(parents=True)
        (new / "CACHEDIR.TAG").write_text(TAG)
        file = new / "download"
        with span(0, .45):
            download(*WINE, file)
        tell(.45, "Unpacking")
        # Without what is only for building programs.
        unpack(file, wine, "--strip-components=1", "--exclude=*/include", "--exclude=*.a")
        with span(.55, .75):
            download(*MONO, file)
        tell(.75, "Unpacking")
        unpack(file, wine / "share/wine/mono")
        file.unlink()
        prepare(new, "support", VERSION)


def metered(patience=2):
    """False only if the network says that data is not limited on it. Where it is limited or costs money, as on a phone's connection, nothing large
    is fetched without a question, and neither where nothing says how it is: no answer in time, or none that is known."""
    try:
        said = subprocess.run(["busctl", "--system", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                               "org.freedesktop.NetworkManager", "Metered"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=patience)
    except (OSError, subprocess.SubprocessError):
        return True
    return bool(said.returncode) or said.stdout.split() not in (["u", "2"], ["u", "4"])   # all but "it is not" and "NetworkManager guesses that it is not"


def add_proton():
    PLACE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (PLACE / "proton.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # two programs may need it at the same time
        if not (old := ready(proton=True)) or old.name != f"proton-{PROTON_VERSION}":
            fetch_proton()


def fetch_proton():
    tidy()
    if shutil.disk_usage(PLACE).free < PROTON_FREE_GB * 10**9:
        raise Problem(f"Proton needs {PROTON_FREE_GB} GB of free disk space.")
    with fresh() as new:
        new = new / "support"
        (new / "wine").mkdir(parents=True)
        (new / "CACHEDIR.TAG").write_text(TAG)
        file = new / "download"
        with span(0, .75):
            download(*PROTON, file)
        tell(.75, "Unpacking")
        top = f"{PROTON_VERSION}-x86_64/"
        unpack(file, new / "wine", "--strip-components=2", *(f"--exclude={top}{part}" for part in PROTON_LEAVES), f"{top}files")
        file.unlink()
        prepare(new, "proton", PROTON_VERSION)


def prepare(new, kind, version):
    """Make the untouched Windows for this Wine, and publish the verified generation."""
    tell(.82, "Preparing Windows")
    (new / "home").mkdir()
    code = seal.start(seal.command(new, new / "home", [*seal.INSIDE, "prepare"]), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).wait()
    if code or not all((new / "home/.wine" / part).is_file() for part in ("system.reg", "drive_c/windows/syswow64/kernel32.dll")):
        raise Problem("Windows support could not be prepared.")
    publish(new, kind, version)


def net():
    """The folder that every program sees as /dotnet. It is empty until one of them needs .NET."""
    folder = PLACE / "dotnet"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    (folder / "CACHEDIR.TAG").write_text(TAG)
    return folder


def net_missing(kind, wanted):
    """Which versions a program lacks that was made for this version of .NET. kind is x64 or x86. Empty if there is no better one.

    A program takes the lowest version that is not older than its own. So 8 is always there, or programs made for it would take 10.
    """
    fits = [version for version in NET_VERSIONS if version >= wanted]
    versions = [version for version in NET_VERSIONS if fits and version <= fits[0] and (kind, version) in NET]
    return [version for version in versions if not net_ready(kind, version)]


def net_ready(kind, version):
    root, number = net() / kind, NET_VERSIONS[version]
    return all((root / NET_LOCATIONS[part] / number / name).is_file() for part, name in NET_FILES.items())


def add_net(kind, version):
    """One verified download per architecture/version, even when several apps need it at once."""
    if (kind, version) not in NET:
        raise Problem("This .NET runtime is not supported.")
    with (net() / f".{kind}-{version}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not net_ready(kind, version):
            fetch_net(kind, version)


def fetch_net(kind, version):
    """Get all parts before publishing. The host, which discovers the other parts, is published last."""
    import zipfile   # here, because only this needs it, and every start of a program loads this module
    number, place = NET_VERSIONS[version], net()
    tidy()
    if shutil.disk_usage(place).free < 10**9:
        raise Problem("It needs 1 GB of free disk space.")
    with fresh() as new:
        for at, part in enumerate(NET_PARTS):
            file, package = new / "download", f"microsoft.{part}.app.runtime.win-{kind}"
            with span(at / len(NET_PARTS), (at + 1) / len(NET_PARTS)):
                download(f"https://api.nuget.org/v3-flatcontainer/{package}/{number}/{package}.{number}.nupkg", NET[kind, version][part], file)
            with zipfile.ZipFile(file) as archive:
                for entry in archive.namelist():
                    if entry.startswith((f"runtimes/win-{kind}/lib/", f"runtimes/win-{kind}/native/")):
                        place = new / ("fxr" if (name := os.path.basename(entry)) == "hostfxr.dll" else part)
                        place.mkdir(exist_ok=True)
                        (place / name).write_bytes(archive.read(entry))
        if not all((new / part / name).is_file() for part, name in NET_FILES.items()):
            raise Problem("The .NET download did not contain all required parts.")
        for part, place in NET_LOCATIONS.items():
            target = net() / kind / place / number
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                (new / part).rename(target)
            else:
                # Repair a partial cache without replacing files that other apps may have mapped.
                for file in (new / part).iterdir():
                    with contextlib.suppress(FileExistsError):
                        os.link(file, target / file.name)
        if not net_ready(kind, version):
            raise Problem("The .NET runtime could not be prepared.")


def unpack(archive, target, *options):
    if subprocess.run(["tar", "--extract", "--no-same-owner", "--file", archive, "--directory", target, *options]).returncode:
        raise Problem("The download could not be unpacked. Is the disk full?")
