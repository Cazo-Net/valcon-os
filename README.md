# Valcon OS

Valcon OS is a desktop operating system by CAZO NET for security testers and gamers, for x86_64.
It is Debian 13 with a KDE Plasma desktop in Valcon's own look, an installer, Valcon's own apps and
settings, and updates that can be undone. Everything about it is in [`desktop/`](desktop/README.md):
how to build the image, install it and test it. Ready-made machines for VMware and VirtualBox are
made from the same image, see [`desktop/vm/`](desktop/vm/README.md).

The `VERSION` file says 0.2.0, which is being prepared and is not released yet. The system
has been tested only in virtual machines, almost all of it in QEMU. It has been installed on one real laptop,
but no test result from there is written down.
[DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) lists what was tested and what is still open.

**To use Valcon, read [the guide](docs/guide.md):** installing it, the first steps, games, updates and help.

    cd desktop
    sudo ./build.sh    # builds the image in output-desktop/
    ./run-qemu.sh      # starts it in a virtual machine

## The small Buildroot system

The repository also holds a much smaller system, built with [Buildroot](https://buildroot.org):
Linux with a text console and Python, without a desktop or an installer. It is built apart from the
desktop, and is tested only in QEMU. The `make` commands, the login below and `external/`,
`scripts/`, `upstream.env` and `tests/boot_test.py` belong to it.

You need a Linux host with about 20 GB of free disk. `make deps` checks for the tools
and names any that are missing.

    make build         # fetches the pinned Buildroot, then builds everything
    make test          # boots the image in QEMU and checks it
    make run           # boots it for you to use; Ctrl-A X quits

In this small system, log in as `valcon` with the password `valcon`. An installed desktop has no such
password: its owner chooses one in the installer or at the first start. Use `sudo` for administration; root
has no password login. The password `valcon` is public, so change it before you expose the
small system to any network.

`make run` discards disk changes on exit. To keep them, run
`VALCON_PERSIST=1 make run`.

These build and test scripts only write inside this directory. They never touch the
host's bootloader or disks.

## Layout

| Path | Contents |
| --- | --- |
| `VERSION` | The Valcon OS version, used for all branding |
| `desktop/` | [The desktop](desktop/README.md): the Debian 13 image, its installer, apps, settings and tests |
| `cli/` | [The `valcon` command](cli/README.md), which controls the system from the terminal. Its `scan` asks a CAZO server to scan a domain |
| `packaging/` | [Updates between images](packaging/README.md): builds the packages that bring them, and collects the image's source code |
| `tests/` | `checks/run.py` runs the tests that need no virtual machine, and GitHub runs it for every pull request ([docs/testing.md](docs/testing.md)). `boot_test.py` is the boot test of the Buildroot system, with its last log and results in `tests/results/`. The desktop's tests are in `desktop/tests/` |
| `docs/` | [The guide](docs/guide.md) for people who use Valcon, [decisions](docs/decisions.md) about Valcon, [draft release notes](docs/releases/0.2.0.md), how the tests are run, and design notes of the Buildroot system |
| `lab/` | [Valcon Lab](lab/README.md), an early test that is not part of Valcon |
| `upstream.env` | The pinned Buildroot version and commit |
| `external/` | Our Buildroot external tree: configuration, board files, packages |
| `scripts/` | For the Buildroot system: dependency check, Buildroot fetch, QEMU launch, reproducibility check |
| `core/`, `ui/`, `runtime/` | Reserved, not implemented yet |

Buildroot is fetched into `upstream/` and is never modified or committed here.

## Check a download

Every Valcon download comes with a list of checksums and a signature. The signature is made
with Valcon's archive signing key, so you can tell that a download really comes from CAZO,
even if someone takes over the website. The key's fingerprint is:

```
EAE5 9066 814E 8F90 3B6D  C82A 115A 75FF 920E 3C6E
```

The download page explains the steps. Check this fingerprint against the one the website
shows as well, because this repository and the website are two separate places: a forger
would have to change both. The private half of the key is never in this repository, on the
server, or in a chat.

## Licenses

Each upstream component keeps its own license. For the desktop image,
`packaging/collect-sources.py IMAGE.iso OUTPUT_DIR` collects the source code of everything in the image,
to publish next to it: Debian's packages in the versions that the image has, the parts from elsewhere
that `packaging/extra-sources.txt` lists, and this repository at the image's commit. It needs the `built-from.txt` that
the build leaves beside the image, and stops when a source can't be found. For the Buildroot system, `make legal-info` collects the license texts and sources
in `output/legal-info/`.

Valcon OS's own code, artwork and documentation in this repository are free software: you can
redistribute and modify them under the terms of version 3 of the GNU General Public License,
in [`LICENSE`](LICENSE). They come without any warranty. Copyright 2026 CAZO NET.

CAZO's website and update server are not part of the operating system. They are in a private
repository, and CAZO NET keeps all rights to them, also to the older copies of `server/` in
this repository's history.

These files are by others and keep their own licenses:

- `desktop/desktops/kde/includes/usr/share/valcon/krohnkite-LICENSE`: the MIT license of
  Krohnkite, which the build downloads.
- `desktop/desktops/kde/krohnkite.patch`: changes to Krohnkite, under the same MIT license.
- `desktop/desktops/kde/app-start/*.patch`: changes to KDE's Breeze, KIconThemes, plasma-integration and
  xdg-desktop-portal-kde, each under that project's own license. The files that the patches add name theirs: the GPL 2
  or later in Breeze, and the LGPL 2, the LGPL 3 or a later one that KDE accepts in plasma-integration.
- `desktop/desktops/kde/ksvg/*.patch`: changes to KDE's KSvg, under its license, the LGPL 2 or later.
- `desktop/desktops/kde/kpipewire/*.patch`: a change to KDE's KPipeWire, under its license, the LGPL 2.1 or 3.
- `desktop/desktops/kde/apps/*/window.patch`: changes to KDE's programs, each under the license of its program.
- `desktop/gaming/includes/usr/share/valcon-gaming/anticheat-games.json`: made from the list of Are We Anti-Cheat Yet, under its
  license, the MIT license (`anticheat-games-LICENSE` beside it).
- `desktop/settings/kdeconnect/*.patch`: changes to KDE Connect, under its license, the GPL 2 or 3.
- `desktop/recon/x11/*.patch`: changes to xwayland-satellite, under its license, the MPL 2.0.
- `desktop/tools/metasploit-gems.patch`: a change to the list of Ruby libraries of Metasploit (`Gemfile.lock`).
  `desktop/tools/tools.list` names Metasploit's license as BSD-3-Clause and others.
- `desktop/desktops/kde/icons/brands/`: the official icons of programs by others, listed there with their
  licenses. They belong to their makers, and the GPL does not cover them. In an installed Valcon the
  notices are in `/usr/share/doc/valcon/copyright`; the license texts that Debian does not have are beside it.
- `desktop/desktops/kde/includes/usr/share/valcon/lines/`: mostly Tabler Icons, under the MIT license (`LICENSE` there).
- `desktop/desktops/kde/screencast/` and `screenshot/`: made from parts of KDE's KWin, under its licenses, the GPL 2 and the
  LGPL 2, or later ones. Each file names its own.
- `desktop/common/includes/usr/share/alsa/ucm2/valcon-soundwire/`: from ALSA, under a BSD license (`LICENSE` there).
- `desktop/apps/includes/usr/lib/valcon-apps/valcon_store/art/`: logos of the featured apps, which belong to their makers.
  `/usr/share/doc/valcon/copyright` names the license of each.
- `desktop/tests/results/`: screenshots, which also show programs and icons by others.

The license does not give permission to use the names CAZO and Valcon or their logos as
trademarks. A changed version that you publish needs its own name and logo.
