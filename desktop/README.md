# Valcon OS desktop

A Debian 13 live image with a Valcon-themed KDE Plasma desktop, and an installer that puts
it on a disk. It has no CAZO engines. It has been installed on one real laptop, but
all test results are from virtual machines. The tests here run in QEMU. That is also true for the
[ready-made machines](vm/README.md) for VMware and VirtualBox: their tests start the machine's disk in
QEMU, with the kinds of devices that VMware and VirtualBox give it. This repository has no test results
from VMware or VirtualBox themselves.
It is built separately from the small Buildroot system in the rest of this repository.

Linux itself comes twice. The usual start has the newer Linux from Debian's backports, which was 7.3 in
the image of 24 December 2026, and with it newer firmware and graphics drivers
(`common/archives/valcon-linux.pref`). Debian 13's own Linux 6.12 is installed beside it
(`common/hooks/0510-valcon-older-linux.hook.chroot`), for a computer that doesn't start with the newer
one. The start menu offers it as "Valcon OS with the older Linux", and the live image's as "Older Linux".

Only the system is called Valcon. Its own apps have names of their own, and the parts of the system have plain ones.
They all come from one file, [`names.json`](desktops/kde/includes/usr/lib/valcon/names.json): to change a name, change
its line there and run `scripts/app-names.py`, which writes this table too. Commands, packages and folders keep `valcon-`.

<!-- names -->
| Name | What it is | Called before | Command |
| --- | --- | --- | --- |
| Matjon | Store | Valcon Store | `valcon-store` |
| Darjon | Files | Valcon Files | `valcon-files` |
| Kalmon | Editor | Valcon Editor | `valcon-editor` |
| Lokron | Vault | Valcon Vault | `valcon-vault` |
| Shabkon | Network Scanner | Valcon Network Scanner | `valcon-netscan` |
| Nazron | Recon | Valcon Recon | `valcon-recon` |
| Fahson | Inspector | Valcon Inspector | `valcon-inspector` |
| Ramlon | Sandbox | Valcon Sandbox | `valcon-sandbox` |
| Nuskon | Backup | Valcon Backup | `valcon-backup` |
| Lakton | Camera | Valcon Camera | `valcon-camera` |
| Hakyon | Assistant | Valcon AI | `valcon-ai window` |
| Task Monitor | Task Monitor | Valcon Monitor | `valcon-monitor` |
| Settings | Settings | Valcon Settings | `valcon-settings` |
| Security | Security | Valcon Security | `valcon-security` |
| Privacy | Privacy | Valcon Privacy | `valcon-privacy` |
| Customize | Customize | Valcon Customize | `valcon-customize` |
| Gaming | Gaming | Valcon Gaming | `valcon-gaming` |
| USB Storage | USB Storage | Valcon Storage | `valcon-storage-window` |
| Welcome Tour | Welcome Tour | Valcon Welcome Tour | `valcon-welcome` |
| Setup | Setup | Valcon setup |  |
<!-- /names -->

## Build

You need root, about 12 GB of free disk, `debootstrap` and `debian-archive-keyring`.
`sudo` is used only to make a build chroot; everything is written to `output-desktop/`.

    sudo ./build.sh
    ./run-qemu.sh            # boot the result in a virtual machine

### Build the same image again

Two builds of the same commit give the same image, byte for byte, when Debian's packages come from the same day:

    SNAPSHOT=20261224T000000Z PICTURES=pictures.yml.xz sudo -E ./build.sh

- `SNAPSHOT` takes the packages from [Debian's archive of the past](https://snapshot.debian.org). Without it the build
  takes today's, which change with every update of Debian. The finished system gets its updates from Debian's usual
  servers in both cases.
- `PICTURES` is the list of app pictures for Matjon, which Debian changes about once a month without keeping
  old ones. Each build puts the one that it used into `output-desktop/pictures.yml.xz`.
- With `TOOLS=1`, build the tool packages with the same `SNAPSHOT` as well. `tools/build-packages.sh` writes it to
  `output-desktop/tools/snapshot`, and `build.sh` stops when it is not the image's.

`output-desktop/built-from.txt` names all of this for each image, with the checksums. Everything made by the build
carries the time of the commit. To see what differs between two images:

    sudo tests/compare_images.py FIRST.iso SECOND.iso

A few rules keep it that way: a program is always compiled in the same folder, because its name ends up in the
program; nothing in the image may hold today's time, a random number or the order in which a folder lists its files. A file
that a build keeps for the next one, such as the model, must not bring its own date: `build.sh` gives every file it
adds the commit's time.
A kept part is only used again when it is what this build would make: a compiled part when the files it was built
from are the same (`built-from` beside it), the model when it has the checksum in `models.toml`.

A live session first asks for the language, keyboard and time zone, and then whether to install
or to try. Ready-made machines ask for the owner's account at the first start, and
encrypt their disk if the owner turns that on. See [`setup/`](setup/README.md).

The live session logs in as `valcon` by itself. That user has no password: press Enter if
the login screen asks for one, and `sudo` does not ask. An empty password works only at the
computer itself, so if you add an SSH server, leave `PermitEmptyPasswords` off.

## Install it

Click **Install Valcon OS** in the bar of the live desktop, or choose it in the first questions
of the live system, or in the start menu, which opens with F4 while the computer starts.
You need a 12 GB disk and 2 GB of memory; a network is not needed. The installer asks for a
location, a keyboard layout, a disk, and your name and password.

- **Erase disk** deletes everything on the disk you select. **Manual partitioning** and,
  when there is room, installing beside another system are the alternatives.
- **Encrypt system** is your choice, and off unless you turn it on. It protects everything except `/boot` with
  LUKS2. The boot screen asks for the passphrase. It can't be recovered. Any
  passphrase is accepted, but one that is easy to guess protects little. With manual
  partitioning, add an unencrypted `/boot` of 2 GiB, or the installer stops.
  [Undo](undo/README.md) also needs that partition, with ext4, and Btrfs for the system.
- The password you choose is the only one on the system. Any password is
  accepted. The root account has none; use `sudo`.

Before the installer, a window tells what works on this computer, what doesn't, and what it
can't tell. It only reads, and nothing leaves the computer. "Works" means that a driver is in use
or that the part answered; nobody has listened to the speakers or looked at the camera's picture.

**UEFI or BIOS.** Many computers can start the USB stick in both ways, and their start menu then lists it
twice. Choose the entry that begins with "UEFI". Started in the older BIOS way (Legacy, CSM), Valcon can't
start from a disk with a GPT table, which most computers with Windows 10 or 11 have, nor from a disk of more
than 2 TB. The installer then only offers to erase the first kind, and stops before it changes the second.

After copying, the installer looks whether every file arrived. If the stick or the image is damaged, it says so.

### Beside Windows

Back up your files first. Then choose **Install beside Windows or another system**, click the
Windows partition, and drag the divider to share the space. Each start then offers Valcon and
Windows for 10 seconds.

- **BitLocker** (also called device encryption): only Windows can make its partition smaller. Save
  your recovery key from aka.ms/myrecoverykey, free at least 30 GB with Shrink Volume in Disk
  Management, and choose **Replace a partition or use free space** in the installer. Windows can
  ask for the recovery key once after Valcon is installed.
- **Fast Startup** leaves Windows half open on the disk. Hold Shift while you choose Shut down.
  The installer refuses to go on when Windows was not shut down completely, or when its disk has
  errors or waits for a disk check.
- **The EFI partition**, where Windows keeps its start files, needs 10 MB of free space. The installer
  says so before it changes anything.
- **The first start of Windows** after the installation begins with a disk check. That is normal:
  Windows looks at its smaller partition once.
- **Connect the charger.** On its battery, a laptop's installer doesn't make Windows smaller. A power
  cut in the middle should leave every Windows file whole, because each piece of data is on the disk
  before Windows' file table points to it. `tests/ntfs_power_test.py` cuts the power to try this, on
  made-up disks, not on a real Windows. So the backup stays important.
- **If the installation was cut off**, Windows starts as before: Valcon's start menu goes in as the last
  step. Start Windows once and let it check its disk. If its Disk Management shows partitions that the
  installation left, which have no letter and no Windows file system, delete them. Hold Shift while you
  choose Shut down, start the installer again, and choose **Replace a partition or use free space**. If
  nothing was left, choose **Install beside Windows** as before. `tests/partition_power_test.py`,
  `tests/start_power_test.py` and `tests/start_power_bios_test.py` cut the power in the later steps.
- **Secure Boot** can stay on.
- Valcon keeps the clock in local time, as Windows does.

The installed system gets Debian's security updates every day by itself. Run
`sudo apt update && sudo apt upgrade` for the rest of Debian's updates. Valcon's own files get their
updates as packages of their own, such as `valcon-system`, from CAZO's update server. Settings
offers them under Security, Updates, and they are not installed by themselves. Each update is
published by hand, see [`packaging/`](../packaging/README.md). If an update breaks something,
[go back](undo/README.md) to how the system was before it.

The installer is [Calamares](https://calamares.io) with Valcon's settings and look, from
`installer/`. Its last step, `finish-install`, installs GRUB for BIOS or UEFI and removes the
installer and the live system's packages.

## Keep files on the USB stick

The live system forgets everything at shutdown. **USB Storage**, in the launcher, sets up an
encrypted storage on the USB stick instead, for files, settings and applications. If you forget its
passphrase, the files are lost. See [storage/](storage/README.md).

## Attack surface tools

With `TOOLS=1`, the image also gets the tools in [`tools/`](tools/README.md), such as Amass,
Katana, Nuclei and Metasploit. Build their packages first; that page explains how. The ISO
grows from 1.1 GB to 2.0 GB, and the build needs about 25 GB of free disk in total.

## Customize it

Open **Customize** (`Meta+C`; Meta is the Windows key) or use `valcon-desktop` in
a terminal. Both change only your own settings, need no administrator rights, and can be
undone with `valcon-desktop reset`. The window shows each choice as a small picture of your
desktop with it.

    valcon-desktop theme forest      # plume, dark, light, arctic, forest, violet, crimson
    valcon-desktop wallpaper blades   # one of the 11 that "valcon-desktop wallpaper" lists
    valcon-desktop wallpaper ~/Pictures/holiday.jpg
    valcon-desktop accent '#22CC88'  # the color of buttons, selections and the prompt
    valcon-desktop tiling off        # stop snapping windows side by side (Meta+T)
    valcon-desktop dock left         # bottom, left or right
    valcon-desktop dock-hiding autohide   # show the bar only at the edge
    valcon-desktop dock-hiding dodgewindows   # the default: it makes room only for a window of full size
    valcon-desktop performance on    # for older computers
    valcon-desktop shortcuts         # list the shortcuts (Meta+/)

A theme changes the wallpaper, colors and terminal together, but keeps a wallpaper or accent
color that you chose. To follow the theme again, use `theme` as the value. Your own pictures
are copied to `~/.local/share/wallpapers`, so they stay when the original is gone.

Windows snap side by side: each new one takes a part of the free space. `Meta` with an arrow
key moves a window to that side, `Meta+Alt` with an arrow key goes to another one, and
`Meta+Shift+F` lets a window float. Steam, games, System Settings and small windows with a few
choices keep their own size.

`Meta+/` shows every shortcut, with a search field. `Meta` keys control the desktop and
`Ctrl+Shift` keys the terminal. You can change them all from there.

The terminal has its own page in Customize: colors, font, transparency, cursor, prompt,
greeting, tabs, split views and shortcuts. It follows the desktop theme except for what you
change. `valcon-terminal` does the same from a terminal.

    valcon-terminal                  # list the settings
    valcon-terminal font-size 15     # change one; "default" undoes it
    valcon-terminal keys new-tab Ctrl+T
    valcon-terminal reset

The prompt is the folder, the git branch and an arrow in the color of the falcon, which turns red after a
command that failed. As root (`sudo -i`, `sudo -s`, `su`) the word "root" stands in front, and it and the arrow are
red. It keeps to the default style there, because root reads no settings that a user can change.
How long a command took appears at the right, below its output. `valcon-terminal prompt classic`
brings back the usual `user@computer:folder$`, and `valcon-terminal run-times off` hides the times.

`Alt+S` splits the terminal in the direction that fits, and `Alt+Shift+S` puts the new part below.

`Tab` completes commands, folders and files. It finds `Documents` when you type `doc`, and shows
at once what fits if there is more than one. `Shift+Tab` goes through them.

`Meta+Shift+S` takes a screenshot of an area: draw around it and let go. `Print` takes the whole
screen and `Meta+Print` the active window. Each picture is copied, and saved in
`Pictures/Screenshots`. KWin can only do this with 3D graphics, so without them, as in a virtual
machine, Valcon's own [effect](desktops/kde/screenshot/README.md) does it.

`Meta+Shift+R` records an area as a video, and Spectacle, the screenshot tool, also the whole screen
or a window. Browsers and call apps can share the same. All of it works without 3D graphics too,
through [another effect](desktops/kde/screencast/README.md) of Valcon.

The bar at the bottom has three pieces: the falcon with your applications at the left, the clock in
the middle, and the status icons with the power button at the right. A minimized window flows into
its icon there.

The falcon button, or the Meta key, opens the Start menu with the applications you pinned, and with
your folders and settings beside them. **All apps** shows all the others in groups, and typing searches
applications, files and settings. Right-click an application to pin it, to keep it in the bar or to add it to the desktop,
or drag it there. With the keyboard, the arrow keys move and Enter opens. An icon on the
desktop opens with a double-click, moves by dragging and goes away with the Delete key.

`Meta+Space` opens only the search, in the middle of the display. It finds the same, and also
calculates: type `12*7`.

A home folder from an older Valcon still has the bars of that time. It gets the
new one, and the new look of its theme, a few seconds after the first login.

Files and folders are found by name, in your home folder. There is no index and nothing runs in
the background: the names are read when you search and forgotten ten seconds later. In a home
folder with 150,000 files that takes 0.15 seconds. Hidden folders, other disks and the folders of
clients (`~/engagements` and `~/Vaults`) are left out, so that no client's name shows up while
somebody looks at your screen. To search inside files as well, turn on **File Search** in System
Settings, and then the result type of the same name under **Plasma Search**.

### Unlock with a finger

With a fingerprint reader, the lock screen takes a finger beside the password. Add yours in
Settings, under **Security, Users, Fingerprint**, which shows only when there is a
reader. After five wrong fingers only the password opens the screen. Logging in, `sudo` and
changes to the system still ask for the password. It works with the readers that
[libfprint](https://fprint.freedesktop.org/supported-devices.html) knows.

### Performance mode

One switch, on the **Performance** page of Customize, for older computers. It turns
off animations, the blur behind panels, and the background indexing of your files (which is
off unless you turn it on), and it makes the Hakyon assistant use its smaller model if
that is on the computer. It changes only your own settings, no security setting, and turning
it off restores what you had.

During a game or a heavy scan, background work waits by itself: file indexing pauses, no new
backup starts, and the computer does not go to sleep by itself. It carries on when the last one ends,
also after a crash. A backup that is already running finishes. Security updates are never
held back, they only give way to other programs. The heavy scanners and Nazron do this
on their own; for anything else, put `valcon-quiet` in front of the command. A program that
only reports its start and end can start and stop the user unit `valcon-quiet@NAME.target`.

## In a virtual machine

Without 3D acceleration, OpenGL runs on the processor. Valcon checks this while the login
screen waits (`valcon-drawing.service`, never earlier, because the check would take the graphics
card away from the login screen) and then draws the desktop in a lighter way
(`desktops/kde/includes/etc/xdg/plasma-workspace/env/valcon-graphics.sh`): no window shadows,
animations or blur, and a fraction of the processor time. `Meta+W` then lists the open windows
in the search, because KWin cannot draw its overview. KWin's magnifier (`Meta` and `+`) is off,
because it would stop the whole picture (`usr/share/valcon/without-3d/kwinrc`). To choose yourself, put
`VALCON_GRAPHICS=gpu` or `VALCON_GRAPHICS=software` in `/etc/environment` and log in again.

The lighter drawing has two limits with the screen's scale:

- It leaves old pixels at the right and bottom edges when the screen size divided by the
  scale is not a whole number, such as 105 % on 1920x1080. At each login
  `valcon-screen-scale` moves such a scale to the nearest clean one.
- After you change the scale in Settings, the background can keep the wrong size until you
  log out and in again.

open-vm-tools is included, so in VMware the desktop follows the size of the window. The
larger sound buffer that virtual machines need is in `valcon-vm.conf`.

## Use a VPN

The shield in the bar turns your own WireGuard or OpenVPN connection on and off, can block
everything outside it, and opens a separate browser over Tor. A check mark in the shield means that
all traffic goes through the VPN; a filled shield with an exclamation mark is a warning. The bar
comes out for a moment when the shield changes. See [privacy/README.md](privacy/README.md).

## When something freezes or crashes

`Meta+Shift+Q` closes a frozen app and everything it left behind. Crashed parts of the desktop
come back by themselves. See [crash recovery](desktops/kde/rescue/README.md), also for what still
needs a restart.

To ask somebody for help, open Settings, **System**, **About Valcon**, and press **Make a
report**. It writes one text file with the computer's parts, its crashes and the errors of the last
seven days, without names, addresses and clients, and opens it. Nothing is sent. **Check this
computer's parts** on the same page shows what works and what doesn't, as the installer does.

## Welcome tour

At each user's first login a short tour opens: pick a theme, learn the main shortcuts, find
Valcon's apps. It lists only apps and tools that are in the image it runs on. **Skip the
tour** or Escape closes it for good. To open it again, type `tour` in the launcher or run
`valcon-welcome`.

A live system forgets that you have seen it, so there it opens at every start. It stays
closed when you choose the installer in the start menu. To turn it off, add
`valcon.nowelcome` to the kernel command line, as "Start messages" does.

## Add gaming and 3D

Valcon includes neither Steam nor NVIDIA's driver. Both can be added on an installed system, and
removed again:

- **Steam** opens like any app, in a sandbox that keeps your files away from games. **Gaming** gets it with
  one click, sets the frame limit and has an optional account just for games. See [gaming/README.md](gaming/README.md).
- **Graphics** shows the graphics cards, and gets drivers and Blender for 3D work. See
  [graphics/README.md](graphics/README.md).
- **Game Engines** gets Unity Hub and Unreal Engine from their makers. See
  [apps/README.md](apps/README.md#game-engines).

## Test

    python3 tests/image_test.py --iso valcon-desktop-0.2.0-amd64.iso --work /var/tmp/vm

This one command tests a finished image: its checksum, the live desktop, an installation to an empty
virtual disk, and the first start from that disk. It ends with "PASSED" or "FAILED" and puts all checks and
screenshots into `index.html` in a new folder in `output-image-test/`. Add `--firmware bios secureboot` to
install in both ways, and `--whole` to also update, undo, break and repair the installed system. Without KVM
it takes one to two hours. It runs the two tests below, which also work alone:

    python3 tests/desktop_test.py                                # BIOS
    python3 tests/desktop_test.py --uefi /usr/share/ovmf/OVMF.fd # UEFI

The first boots the ISO, checks the desktop over a serial console and saves the results, the
serial log and screenshots of the virtual display in `tests/results/`.
`tests/customize_test.py` does the same for everything that the user can change about the
look, and with `--graphics gpu` for the desktop as it looks with 3D acceleration.
`tests/inspector_test.py` is for Fahson, `tests/privacy_test.py` for Valcon
Privacy, and `tests/welcome_test.py` for the welcome tour. `tests/apps_test.py` goes through
Valcon's own apps, or those that you name. `tests/settings_test.py` works the
controls of Settings and asks the system whether each one took effect.
`tests/fake_reader.py` stands in for a fingerprint reader.
`tests/test_welcome.py` checks the tour without a virtual machine and needs only PySide6.
`tests/test_customize.py` opens every page of Customize in every size that snapping
gives. It runs in a few seconds in the file system of a build.
`tests/test_firefox.py` checks Firefox's bookmarks bar. It needs firefox-esr.
`tests/test_early_start.py` checks that the early start leaves only one device manager.
`tests/rescue_test.py` crashes, freezes and overfills the system.
`tests/security_test.py` attacks an installed system with security mode on and off.
`tests/containers.py` installs and removes the optional parts in Docker, and
`tests/gaming_test.py` does it on the desktop.

    python3 tests/install_test.py bios --work /tmp/vm
    python3 tests/install_test.py secureboot --work /tmp/vm --firmware secureboot --encrypt --layout de
    python3 tests/install_test.py windows --work /tmp/vm --firmware secureboot --windows

This one installs Valcon on a new virtual disk by reading the screen and clicking, restarts
from that disk, logs in, checks the system, updates it and restarts again. Then it goes back
to before the update, breaks the system, and repairs it from the boot menu. It needs
`tesseract-ocr`, `python3-pil`, `ovmf` and a network. Results go to
`tests/results/install-<name>/`. With `--windows`, the disk already holds the partitions of a
Windows computer, with a stand-in for Microsoft's boot file; it also needs `ntfs-3g`, `gdisk`,
`mtools` and `dosfstools`. `--bitlocker` locks that Windows, and Valcon goes into the free space.
`installer/tests/` has tests of the partition check and of the hardware check that need no virtual machine.
`tests/undo_test.py` tries many more ways to break and undo an update, on a small system.

    python3 tests/storage_test.py --work /tmp/vm --newer another-build.iso

This one sets up the storage on a virtual USB stick and starts from it several times.

`boot_time.py` measures how long the desktop takes to start, to compare two images:

    python3 tests/boot_time.py --iso NEW.iso --compare OLD.iso

It fails if startup, idle memory or size got more than 10% worse. Run nothing else on the
machine meanwhile.

## Disk check

Once a month an installed Valcon reads its whole disk and compares it with the checksums that
Btrfs keeps, in the background and only while the computer is plugged in. If something is
damaged, a message says so, and Settings, **Devices**, **Storage** names the files. With one disk
Btrfs can repair its own tables, but not a file: that comes back from a backup. Home folders are kept
without checksums, for speed. There the check finds what can't be read any more, but not a
file that was changed by a fault. `journalctl -u 'valcon-disk-check@*'` shows what it did.

## Lock for the start menu

Settings, Security, Safety check has a switch "Lock the start menu", off at first. `valcon-settings/start-lock`
makes a code of 12 digits, shows it once and keeps only its hash; `/etc/grub.d/46_valcon-lock` puts it into each new
start menu. Starting and going back to before an update need no code. Changing an entry and GRUB's command line do,
and a start that fails restarts the computer.

- It stops someone at the keyboard, not someone who starts another system from a USB stick or takes the disk out.
- The way back in with `valcon.security=off` is typed in the start menu, so with the lock it needs the code too.
- Going back to before the lock was turned on keeps it: `valcon-undo` puts the lock of now into the menus of the
  earlier systems. In a system from before Valcon could do that, the lock stays only until its start menu is made
  again, for example by an update of Linux. Turn it off and on there.

`settings/tests/test_start_lock.py` looks at the files, `tests/undo_test.py --locked` tries it in virtual machines.

## Keep it fast

A live system starts from the same image every time, so anything it sets up at the first
start is set up again at every start. The hooks `0900-valcon-fast-boot` and
`9900-valcon-updated` do that work during the build. `desktop_test.py` fails if it comes
back, or if a new service runs in the background without being on its list. Security
tools and applications must start when they are opened.

`0680-valcon-kde-wallpaper` keeps three of the 20 sizes of KDE's own wallpaper, which saves 33 MB of the image.

`9900-valcon-updated` also compiles the Python files in `/usr/lib/valcon*`. Python never
compares them with their source, so an update that changes the source must delete `__pycache__`
there.

`9910-valcon-qml` compiles the QML files of the bar, which a live system would otherwise do at
every start. Qt takes a `.qmlc` file only while its source has the time that is written in it.

The login screen draws without OpenGL, and its user starts no sound system or other helpers
(`0670-valcon-start`). After the password, the bar starts first. Everything else waits until
the desktop is drawn and the loading screen has closed: programs in `/etc/xdg/autostart` do so
by themselves, and a user service needs
`After=plasma-workspace.target plasma-ksplash.service`, as in the files `50-valcon-start.conf`.

Memory: `zram-generator.conf` adds compressed memory, as large as the computer's own up to
8 GB. It stays in memory and is never written to a disk. With a program filling 3.4 GB of a
4 GB test machine, the desktop answered within 0.6 s; without it the machine hung for minutes.

Programs also hold less than they would on plain Debian. `valcon-memory.conf` gives memory in
blocks of 2 MB only to programs that ask for them, as Ubuntu and Fedora do. `kdeglobals` names
OpenGL for drawing, so that KDE does not load the whole 3D library into each program to test
it: that also opens a terminal about a fifth sooner. Without 3D acceleration, the bar leaves
that library out as well (`valcon-graphics.sh`).

KDE's library KSvg draws the shapes of the bars and menus. `desktops/kde/ksvg/` builds it with
two fixes. At a start, the bars now draw 13 pictures instead of 323 and take the rest from the
store on disk, and they never show a picture in the colors of the previous theme.

## Change it

| Path | Contents |
| --- | --- |
| `common/` | Packages, files and hooks that any desktop needs |
| `installer/` | The installer: its packages, settings, look and last step |
| `storage/` | [USB Storage](storage/README.md), encrypted storage on the live USB stick |
| `desktops/kde/` | Everything specific to KDE Plasma |
| `desktops/kde/themes/` | One file of colors per theme, and the desktop layout |
| `desktops/kde/wallpapers/` | Draws all wallpapers. `themes/*.toml` names the one of each theme, and `/usr/lib/valcon/old-wallpapers` the new one for each name from before |
| `desktops/kde/startup/` | Draws the start menu, the boot screen and the loading screen; see [Startup](#startup) |
| `desktops/kde/decoration/` | Window frames, a KWin plugin in C++ that the build compiles |
| `desktops/kde/rescue/` | [Crash recovery](desktops/kde/rescue/README.md), a KWin plugin in C++ |
| `desktops/kde/ksvg/` | Builds KDE's KSvg library with two fixes, see [Keep it fast](#keep-it-fast) |
| `desktops/kde/kpipewire/` | Builds KDE's KPipeWire library with a fix: ending a screen recording could hang, and the recording was lost |
| `desktops/kde/apps/` | [KDE's programs in Valcon's look](desktops/kde/apps/README.md): Archive Manager, Calculator, Image Viewer, Screenshot |
| `desktops/kde/screenshot/` | [Screenshots without 3D graphics](desktops/kde/screenshot/README.md), a KWin effect in C++ |
| `desktops/kde/icons/` | Writes the icon theme: icons of Valcon's own applications, the status bar and toolbars on top of Breeze. `brands/` has the official icons of the security tools |
| `desktops/kde/files/` | Finds files by name for the launcher, a KRunner plugin in C++ |
| `desktops/kde/plasma-style/` | Writes the Plasma style: shapes of the panels, menus and controls |
| `desktops/kde/includes/usr/share/plasma/plasmoids/` | The launcher and the parts of the bar |
| `desktops/kde/includes/usr/share/kwin/scripts/` | Small scripts for KWin: bringing out all three pieces of a hidden bar together and hiding them again, fitting a dialog that is larger than the screen, showing Okular's slides on the projector, bringing the browser to the front when a link opens in it, and what KWin itself can't do without 3D: the list of windows, the icon at the pointer while an application opens, and the motion of a minimized window |
| `desktops/kde/includes/usr/share/kwin/effects/` | The motion of a window to its new place and size, with 3D |
| `desktops/kde/includes/usr/share/kwin/tabbox/` | The window switcher, Alt+Tab |
| `desktops/kde/includes/usr/share/sddm/themes/` | The login screen |
| `desktops/kde/fonts/` | Cuts "Hanken Valcon", the letters of the desktop, from the font Hanken Grotesk |
| `desktops/kde/build-packages.list` | Packages needed only while building |
| `desktops/kde/downloads.txt` | Files fetched from outside Debian, with their checksums |
| `desktops/kde/krohnkite.patch` | Repairs the snapping of windows; its first lines tell what and why |
| `undo/` | [Going back](undo/README.md) to how the system was before an update |
| `gaming/` | [Gaming](gaming/README.md), Steam, and the optional account for games |
| `graphics/` | [Graphics](graphics/README.md), the optional drivers and Blender |
| `inspector/` | [Fahson](inspector/README.md), the right-click analyzer for suspicious files |
| `sandbox/` | [Ramlon](sandbox/README.md), a throwaway virtual machine for files and web pages you don't trust |
| `settings/` | Settings, the quick panel in the bar, the firewall rules, the [phone link](#phone-link) and the programs that KDE's settings pages need |
| `privacy/` | [Privacy](privacy/README.md), the VPN switch and the private browser |
| `apps/` | [Valcon's own apps](apps/README.md): the encrypted vault, encrypted backup, the app store, the move from Windows, the network scanner, the system monitor, the file manager, the editor, and the base that they share |
| `security/` | [Security mode](security/README.md), one switch for stricter protection, and safe defaults for everyone |
| `bootloader/` | What the live image's start menu does; `desktops/kde/startup/` draws it |
| `vm/` | [Ready-made machines](vm/README.md) for VMware and VirtualBox, made from the image |
| `ai/` | The Hakyon assistant, added with `sudo AI=1 ./build.sh`; see [its README](ai/README.md) |
| `recon/` | Nazron, the scanning dashboard, and Client mode, the sealed workspaces, added with `sudo RECON=1 ./build.sh`; see [its README](recon/README.md) |
| `art/` | Logo and icons, as SVG |

To add a theme, copy a file in `desktops/kde/themes/`, change its name and colors, and
build again. `accent` is for buttons and selections, and `mark` for the falcon and the open windows in
the bar. Window frames, icons and panels take their colors from the theme, so they
need no change.

To give an application a shortcut, put `X-KDE-Shortcuts=Meta+Y` in its `.desktop` file and a
line in `desktops/kde/includes/usr/share/valcon/shortcuts.tsv`, which `Meta+/` shows.

To try another desktop, add `desktops/<name>/` with a `packages.list` and run
`sudo DESKTOP=<name> ./build.sh`.

## Startup

One picture carries the whole start: the Valcon mark, small, flat and sharp, in the middle of a
black screen. It stands in the same place in the start menu's first picture, in the boot screen,
above the question for a disk's passphrase, on the login screen and until the desktop is ready.
Bright points draw the falcon's outline once, and light fills it. From then on it stays lit until the
desktop is there, so the start looks like one start and not like several. While the computer works,
a gleam passes over the falcon every 2.4 seconds. Wherever the computer waits for the user, the falcon
stands still. Nothing else moves.

| Step | Program | Files |
| --- | --- | --- |
| Start menu | GRUB | `bootloader/` for the live image; `/etc/default/grub.d/z-valcon-startup.cfg`, `/etc/grub.d/06_valcon` and `45_valcon` for an installed system |
| Boot screen | Plymouth | `desktops/kde/startup/valcon.script` |
| Until the login screen or the desktop draws | `valcon-boot-end` | `desktops/kde/startup/boot-end.c`, just before SDDM starts. `/usr/libexec/valcon-login-start` runs it again while the login screen loads |
| Login screen, on an installed system | SDDM | `desktops/kde/includes/usr/share/sddm/themes/valcon/`, over the last picture of the boot screen |
| Loading screen after login | `valcon-loading` | `desktops/kde/startup/loading.c`. KDE's own program, with `Splash.qml`, still runs for loading screens that aren't Valcon's. With `--until FILE` it only keeps the lit falcon on the screen until that file is there; the first-start setup uses it while its window loads |
| Shutdown and restart | Plymouth | `desktops/kde/startup/valcon.script` |
| Sound | PipeWire | `desktops/kde/startup/sound.py`; switch it with `valcon-desktop sound on` or `off` |

- **Open the start menu:** tap F4 from the moment the computer starts, on some laptops
  together with Fn. Otherwise Valcon starts without waiting. Esc does the same, but many
  computers and VMware open a menu of their own with it. An installed Valcon beside another
  system shows the menu for 10 seconds at every start.
- **See the messages:** on the live image, press M in place of F4, or choose "Start messages" in the
  start menu. They also go to the first serial port, with a console there. An installed Valcon has them
  under "Advanced options", as the entry "(start messages)" of each Linux. That entry stands where Debian
  has its recovery mode, which needs a password for root.
- **Colors:** the kernel option `valcon.theme=NAME` picks the theme of the boot screen. An
  installed system remembers the last chosen theme in GRUB's environment.
- **The pictures are drawn once.** `scene.py` draws the mark and every step of the animation while the
  image is built. The boot screen puts the colors on when it starts, so all themes together need the space
  of one. The login screen and the loading screen do so for each picture, right before they show it.
- **The boot screen has to end before the desktop can start,** because only one program at a
  time may use the display. Until the desktop draws, `valcon-boot-end` goes on with the light in the
  kernel's own picture, which needs no such right. `/run/valcon-light` says how far it was, for the
  start of the login screen.
- **The light moves in even steps,** 50 pictures per second. A computer that needs longer for a
  picture takes longer steps, and after a delay the light goes on from where it is. It never
  jumps ahead to catch up, because the eye sees that as a stutter.
- **The boot screen leaves the processor to the starting system.** Only the falcon is drawn again,
  132 pixels wide, and its pictures are solid: Plymouth takes several times as long for
  transparent ones.
- **A question for a passphrase stands below the mark.** If the falcon isn't drawn to the end yet,
  that goes on beside the question. Then it waits in full light, and the next gleam says that the
  answer has come.
- **Some services start only when the login screen shows,** such as the disk manager and the
  modem manager. `valcon-background.target` lists them, and a program that asks for one earlier
  gets it at once. Without a login screen they start 45 seconds after the system.
- **The loading screen stays until all three pieces of the bar are on the screen.** Plasma reports itself ready
  earlier, and a slow computer would show a black screen for a while. The KWin script
  `valcon-bar` reports each piece. If one is missing, the loading screen ends some time after
  Plasma's own report.
- **The text console stays hidden** until someone opens one with Ctrl+Alt+F3, so that it can't
  cut into the picture. The kernel option `fbcon=map:9` does that, and `con2fbmap` brings the
  console back: from `getty@.service.d/valcon.conf`, or when a start fails.
- **The mark waits behind everything.** `valcon-boot-end` leaves it in the kernel's own
  picture and as the background of the login screen's X server. SDDM closes the login screen as
  soon as the password is right, some time before the desktop has its first picture.
- **GRUB's "Loading Linux ..." lines** are left out on an installed system. Debian's script that
  writes them is diverted to `/usr/share/valcon/grub/10_linux`, and ours filters what it prints.
- **The start menu shows names as pictures,** because GRUB's letters are coarse, and with Secure
  Boot it uses only the thin ones that it brings along. `start_menu.py` draws a picture for each
  known entry, which finds it by its first `--class`. When an installed system has an entry without
  a picture, such as another Linux, or the same one twice, `45_valcon` lets GRUB write all names.
  The kernels under "Advanced options" are always written by GRUB.

### Shutdown

Shutdown and restart show the same picture, with what the computer does below the line.
`valcon-shutdown-begin` puts the pictures together in the colors of the theme. The system closes
everything meanwhile; `valcon-shutdown-end.service` only keeps a fast computer from switching off
before anyone can read it.

A frozen program can hold up shutdown for 20 seconds, not systemd's usual 90
(`usr/lib/systemd/user.conf.d/valcon.conf`). A user service that needs longer to stop safely
sets its own `TimeoutStopSec`.

## Settings

Settings has eight groups, each with a few tabs. It writes to Plasma's own settings, so
System Settings and Settings always agree. A row marked `advanced=True` shows only in the
advanced view, and search finds it in both. To add a setting, add a row to the page in
`settings/includes/usr/lib/valcon-settings/pages/`. `valcon-settings NAME` opens a page.

Changes that need the administrator go through `settings/includes/usr/lib/valcon-settings/admin`,
which accepts a fixed list of requests and asks for the password.

The firewall refuses every connection from outside. Ports are opened in Security, Protection.

### App permissions

Security, App permissions shows what each app from Flathub can reach, with a switch for the internet,
files, devices, sound and a few more, and only for what the app's maker asked for. The switches are
flatpak's own overrides (`flatpak override --user`), so KDE's page and other tools show the same, and
Reset removes them. `settings/tests/test_permissions.py` tries them with small apps that it builds.

### Timeline

Security, Timeline lists what happened in the last 30 days: programs installed, updated and removed,
USB devices, wrong passwords, new accounts, commands run as administrator, and starts. It keeps no
record of its own. Programs come from apt's record, the rest from the system's journal, which
`settings/includes/usr/lib/valcon-settings/history` reads for an administrator without a password.
Of a command it shows only the name and the first word, because the rest can hold a password.

### Fix it

Sound, Internet and Bluetooth end with a button for when they don't work, which happens on Linux above
all after sleep. `settings/includes/usr/lib/valcon-settings/fixes.py` looks for the cause and says in
plain words what it was: muted sound, an output with nothing plugged in, a network that wants a sign-in,
a DNS server set by hand, a router without internet. Only when none of that explains it, it starts the
service or the adapter again. For the adapters, `repair` does that as root, for an administrator at the
computer without a password. It takes no input but the kind of adapter, and leaves alone what security
mode or a USB rule turned off. To see whether the internet works, it asks Debian's download server.
`settings/tests/test_fixes.py` checks the decisions.

### Hibernate

Power, Hibernate (advanced) saves the memory to the disk and turns the computer off. It is off until
the user turns it on, and the system refuses to hibernate before that
(`settings/includes/usr/lib/systemd/sleep.conf.d/50-valcon.conf`). Without that, a computer with UEFI
would offer it, turn off and start afresh, and whatever was open would be lost: systemd notes in the
firmware where the memory was saved, and Debian's initramfs doesn't read that note.

`settings/includes/usr/lib/valcon-settings/hibernate` makes a swap file as large as the memory plus
some room, on the disk part that undo leaves alone, and adds `resume=` to the start menu. The file is
encrypted when the disk is. Before the computer turns off, `system-sleep/valcon-disks` puts away the
partitions that another system could write to meanwhile. Linux forbids it while Secure Boot is on.

With 5 % of battery left Plasma warns, and a minute later the computer sleeps, or hibernates if that is on. At 2 %
UPower shuts it down or, with hibernation on, saves the memory to the disk and sleeps.

Many laptops forget the charge limit that Plasma sets for the battery when they restart. `valcon-charge-limit.service`
notes it at shutdown and sets it again.

### Gaming mice

Devices, Mouse shows what a gaming mouse keeps in its own memory: sensitivity, reports per second and
lights. `ratbagd` talks to the mouse. It starts when the page opens and ends when nobody asks it
anything. Only an administrator's account may use it, because such a mouse can type commands with
one button, and the account for games must not be able to change that.

Razer's mice are not in `ratbagd`, so `lib/valcon-settings/razer` talks to 67 of their models. OpenRazer, the
usual driver, needs a compiler and a module for the kernel, and lets every program of the user read
the keys of Razer's keyboards. Valcon's tool only sends the few messages about sensitivity, reports
and battery, and `settings/tests/test_razer.py` compares each with what OpenRazer sends. Some mice
forget their settings without power, so `valcon-razer.service` gives them back when one is plugged in.
`settings/tests/usb_mouse.py` plugs a pretended Razer mouse into a test machine.

For the lights of mice, keyboards and headsets, both pages lead to OpenRGB in the store.

### Chinese, Japanese, Korean and Vietnamese

These need more than a keyboard layout. One choice in Devices, Keyboard installs Fcitx 5 with the part
for that language (9 to 48 MB from Debian) and turns it on at once. `Ctrl+Space` changes between it and the usual
letters. KWin starts it and passes the keys through it, so apps need no setting. Fcitx's cloud
suggestions stay off, because they would send what is typed to a server. The lock screen always takes
the plain keys. The code is `lib/valcon-settings/scripts.py`.

### RAR archives, iPhones and foldable laptops

Ark opens RAR archives with Debian's `unar`. That fails on some "solid" archives of RAR 5, so `/usr/local/bin/unar`
stands in front of it and tries those again with libarchive, but never calls an incomplete archive complete.
`usbmuxd` brings the files of an iPhone to Darjon, except for the gaming account. `iio-sensor-proxy` tells
KDE how a foldable laptop or a tablet is held.

### Printers

Printers of the last ten years need no driver. For older ones the image has Debian's free drivers (about 4 MB to
download), and `system-config-printer-udev` sets a USB printer up when it is plugged in, with a message once it is
ready. `settings/tests/usb_printer.py` plugs in a pretended one. Some printers have no free driver, such as
Canon's LBP2900, and some small HP LaserJets also need HP's own plug-in, which Valcon doesn't bring.
`libsane-hpaio` scans with HP's all-in-one devices from before scanning without a driver.

Settings shows what is wrong with a printer, what waits, and adds one by its address. KDE's own page for printers
can't: it asks for root's password, and root has none. So drivers and options open `system-config-printer`, which asks
the owner. CUPS forgets a printer that it only found on the network. When the search is turned off, `admin discovery off`
gives those in use a queue with the name that the router knows them by. Without such a name it is their address (IPv4), which
lasts until the router hands the printer another one. The
scanner of such a printer gets a line in `/etc/sane.d/airscan.d/valcon-*.conf`. `settings/tests/net_scanner.py` is a
pretended one. Text in scans is recognized in English, and in other languages after a choice in Settings.
`lib/valcon-settings/print-watch` waits, with 5 MB, for something to be printed. Then `print-tell` looks at the printer until
nothing waits, and tells the user when it is out of paper, doesn't answer or refuses.

New USB printers are found through Avahi. While "Look for printers on the network" is off, Avahi runs only for them
and stays inside the computer. `libnss-mdns` finds the addresses of printers on the network, which end in `.local`.

### Sound on laptops with SoundWire

Without a sound profile for its chips, such a laptop has neither speakers nor microphone, and Debian 13's
`alsa-ucm-conf` doesn't know many chips since 2025. `common/includes/usr/share/alsa/ucm2/valcon-soundwire` has the
profiles of a newer version, changed for Debian 13's sound library. `common/tests/test_sound_profiles.py` loads
them for pretended sound cards. No real laptop has tried them.

### Clear voice

Sound, Clear voice takes noise and echo out of the microphone for every app that listens to it. PipeWire already
brings WebRTC's clean-up, so nothing is installed and nothing leaves the computer. The switch links
`lib/valcon-settings/clear-voice.conf` into the configuration of PipeWire's filter chain. It follows the
chosen microphone, and works only while an app listens. In QEMU, steady noise got 14 dB quieter while a
voice kept its level, and the sound of the speakers disappeared from the microphone.

### Controllers

Devices, Controllers shows every game controller, wheel and flight stick with its battery. The drawing
lights up what is pressed, so a broken button or a drifting stick is seen at once, and a button makes it
vibrate. The page also says why a controller does nothing: it is connected over Bluetooth but sends
nothing, mostly because its own software is too old; it needs Microsoft's own wireless adapter, for which
Linux has no driver of its own; it is for the Switch 2, which Linux 7.3 doesn't know either; or security mode keeps it off. The Steam
Controller of 2026 moves the mouse until its Start button is held, and only Linux 7.3 knows it, not the older 6.12. Copies of a controller that Steam makes are left out.
`settings/tests/uhid_pad.py` connects pretended controllers to a test machine.

**Steam's own controller settings** is off at first. Turned on, it writes `share/valcon-settings/steam-controllers.rules` to `/etc/udev/rules.d`,
so that the user at the screen may make virtual devices (`/dev/uinput`) and talk directly to the controllers that the
file names: Valve's, Sony's, Nintendo's and the usual ones of 8BitDo, Flydigi and HORI. Steam
needs both for other buttons, motion and touchpads. The price: every program of that user can then type and click in other windows, so
the switch says so and asks for the password. Turned off, the rights end at once, but a program that already opened a device keeps it until it closes.
Security mode doesn't change this switch.

### Graphics card power

Settings, Power limits how many watts a graphics card may take: cooler and quieter, or the most that
its maker allows. `lib/valcon-settings/card-power` asks NVIDIA's own tool or AMD's files in `/sys`, and
takes no value outside their bounds. Drivers forget the limit, so `valcon-card-power.service` sets it
again at the start and after waking up. The row is missing for Intel's cards and for laptops whose
maker keeps the limit to itself. A sleeping card isn't woken. Curves for fans are left to LACT in the
store, because a wrong one can overheat a card. `settings/tests/test_card_power.py` uses pretended cards.

### Phone link

Network, Phone connects a phone through KDE Connect: files both ways, the phone's notifications and
its text messages. It is off until the user turns it on, and then runs only in the networks chosen there:

- Turning it on chooses the networks of that moment. A network that the user gave a firewall zone of its own,
  such as `public`, is left out: its own switch opens the link there, after a question that names the zone.
- A chosen network is in the firewall zone `valcon-phone`, which opens KDE Connect's ports on that
  connection alone. In every other network, and in security mode, KDE Connect does not run
  (`settings/includes/usr/lib/valcon-settings/phone-link`).
- NetworkManager uses one connection for all cable networks. So on a cable the link also remembers the
  router's hardware address (`cables.py`), and stays closed behind any other router. Someone who copies
  that address can pass for the chosen network; pairing still needs the same code on both sides.
- Shared clipboard, touchpad, contacts, commands and unlocking are off for each new phone. The first
  two have a switch, the others are in KDE's own page.
- `settings/kdeconnect/` builds Debian's KDE Connect with fixes. Without them pairing often hangs.

`settings/tests/test_phone.py` tries it with a second KDE Connect in the place of a phone.

## Known gaps

- Versions are not pinned unless the build gets a `SNAPSHOT`: without one, each build takes the current Debian 13 packages.
- Programs by others keep their own icons. Three security tools have none that we know of (gau, Gobuster,
  testssl.sh) and show the terminal's; `desktops/kde/icons/brands/README.md` has the rest.
- Valcon has been installed on one real laptop, but no test result from a physical computer is written down, also none for the
  Wi-Fi and graphics firmware.
- Installing beside Windows has been tested on virtual disks laid out like a Windows computer, one of
  them locked with BitLocker's marks, but not with a real Windows. Replacing a partition that has files
  and manual partitioning are untested.
- What the installer does on a GPT disk or a disk of more than 2 TB when it was started with BIOS, and with a damaged
  stick or a firmware that refuses new entries, was tried part by part in containers, not in a whole installation.
- The hardware check has not seen a physical computer. Its rules are tested on made-up ones.
- USB Storage has not been tried on a physical USB stick.
- Valcon can't be installed beside another Debian on a UEFI computer yet, and the installer says so
  before it changes the disk. The "valcon" start entry would open Debian's boot menu, which doesn't
  find Valcon on Btrfs: Debian's signed GRUB has one fixed place for its settings.
- AppArmor profiles load on an installed system only. Debian skips them in live sessions.
- The pictures of the startup keep their size in pixels, so they look small on a 4K display.
- On a slow computer the display is black for some seconds after the password, until the desktop's window
  manager draws its first picture.
- The phone link has only met another KDE Connect, never a real phone.
- Hibernate has only been tried in virtual machines. A graphics driver can wake up with a black screen
  there or on a real computer: QEMU's virtio graphics does.
- Gaming mice were tried with ratbagd's own pretend mouse and a pretended Razer one, never with a real one.
- Older printers were tried with a pretended USB printer, never with a real one.
- No real iPhone, foldable laptop or tablet was tried.
- Clear voice was tried with made-up sounds, never with a real voice and microphone.
- Typing Chinese, Japanese, Korean and Vietnamese was not tried in apps that still use X11, nor in Electron apps.
- Game controllers were tried with pretended ones for Xbox, PlayStation, 8BitDo and Steam, never with a real one. Steam's own controller settings were
  tried only up to the rights that Steam needs, never in Steam itself.
- The power limit of graphics cards was only tried with pretended cards.
- Settings is not tested with real Wi-Fi, Bluetooth, battery, backlight, touchpad or printer hardware.
