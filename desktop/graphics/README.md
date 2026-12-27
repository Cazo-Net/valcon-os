# Graphics

Shows the graphics cards in the computer and gets what they need for games and 3D. The image
contains only this tool, the **Graphics** window and its menu entry. Nothing below is on the
computer until its owner chooses it, and each part can be removed again.

    valcon-graphics status                  # the cards, their drivers, and what draws the desktop
    sudo valcon-graphics install nvidia     # or nvidia-580, amd
    sudo valcon-graphics remove nvidia
    valcon-graphics install blender         # without sudo, for one user

**Gaming** installs the right driver by itself. See [../gaming/README.md](../gaming/README.md).

## Which card gets what

| Card | For games | For Blender's final renders |
| --- | --- | --- |
| NVIDIA GTX 16, RTX 20 and newer | `nvidia`, NVIDIA's current driver | The same driver |
| NVIDIA GTX 750 to GTX 1080, TITAN V | `nvidia-580`, which NVIDIA keeps for these cards | The same driver |
| NVIDIA GTX 700 series and older, except the GTX 750 | Only the free driver. NVIDIA no longer looks after one | The processor |
| AMD with the `amdgpu` driver | Ready, with the drivers in the image | `amd`, from RDNA (RX 5000) on |
| AMD with the `radeon` driver, about 2012 to 2015 | Too slow for most new games | The processor |
| Intel | Ready, with the drivers in the image | The processor. Debian 13 lacks the runtime that Blender needs (Intel's compute runtime, build 37435.3 or newer) |

A computer with two kinds of cards, such as a laptop with Intel and NVIDIA, gets both drivers.
Steam, Heroic and Blender start on the second card if the main one is part of the processor, as in laptops.
In a desktop computer whose main card is one of its own, they stay on that one.
The window reads the cards from the PCI bus. For NVIDIA it goes by the device number:
NVIDIA's own lists of supported cards agree with the limits in `cards.py`.

A card that is newer than Valcon's Linux gets a [basic picture](#a-card-without-a-driver). For a new card from
NVIDIA that is enough to get NVIDIA's own driver, which runs it.

## The newest Linux

Valcon is built on Debian 13, but takes these parts from Debian's backports, which hold the versions of
the next Debian. `../common/archives/valcon-linux.pref` limits apt to them:

| Part | Debian 13 | Valcon (December 2026) |
| --- | --- | --- |
| Kernel | 6.12 | 7.3 |
| Firmware for graphics, Wi-Fi, sound | April 2025 | October 2026 |
| Firmware for Intel's sound chips, from Debian's next version (`valcon-firmware.pref`) | January 2025 | September 2026 |
| ALSA's tables of sound chips (`alsa-ucm-conf`), with its library | 1.2.14 | 1.2.16 |
| thermald, which keeps Intel laptops from getting hot | 2.5.9 | 2.5.13 |
| Mesa: the free graphics drivers for the desktop and games | 25.0 | 26.1 |

- **Updates.** New versions come from the same place. They install by themselves together with the security
  updates, because fixes for these parts arrive only there. Debian's security team doesn't look after
  backports, so a fix can take days or weeks longer than for Debian 13's own kernel. A new version can also be a
  larger step, such as from 7.3 to 7.4.
- **Old versions.** Two versions of the newest Linux and one 6.12 stay, always with the running one. Older ones are
  removed. That is about 0.5 GB of the 2 GB in `/boot`, and up to 0.9 GB while a new version comes. If an update has no room
  or the power goes, the start menu goes on with the newest Linux that is complete. The next updates finish it,
  and a message says so if they can't.
- **Nothing else from the backports.** What Valcon has from Debian 13 stays there, also when an automatic update fails or is held
  back. At the login, "updates could not be installed automatically" only counts what is really held back.
- **Two ways back.** The start menu (F4) has **Valcon OS with the older Linux**. That is Debian 13's 6.12, for a
  computer where the newest one doesn't work. After the automatic updates, and after **Install updates** in Settings,
  `/usr/lib/valcon/older-linux` puts Debian's newest 6.12 in the place of the one before it. If you remove it, it stays away. The live image has it too, as **Older Linux**. Undo for updates brings back the kernel from before an
  update.
- NVIDIA's drivers are built for the newest kernel only. With the older one, an NVIDIA card shows a basic picture.

## A card without a driver

Without a driver, a card only shows the picture that the computer's firmware set up: one display, one
resolution, and the processor draws everything. The desktop's window manager can't draw on that, but
the older display server X.Org can. Before the login screen, `valcon-basic-picture.service` looks
whether the firmware's picture is still there. If so, no driver has taken over the card with the display,
and the desktop runs in one window of X.Org that fills the screen. A second card with a driver, such as the
processor's own graphics, only counts if a display is connected to it. A message after the login says
why the screen is slow and opens **Graphics**. The computer doesn't go to sleep then, because only a
driver can turn a card on again. This happens

- on a card that is newer than the kernel,
- when Secure Boot refuses NVIDIA's driver, or when that driver can't be built for a new kernel,
- after choosing **Valcon OS (if the screen stays black)** in the start menu, which leaves all graphics
  drivers out. The live image has the same entry.

As on every desktop with X.Org, a program can then read what the same user types in other windows. The
normal desktop doesn't allow that.

## Where it comes from, and what it means

| Part | Source | Size | Good to know |
| --- | --- | --- | --- |
| `nvidia` | NVIDIA's package source for Debian 13, limited to the driver by a pin | 450 MB to download, 1.6 GB on disk | Updates come with the others. Mostly closed source |
| `nvidia-580` | Files on NVIDIA's site, compared with the SHA-256 checksums in `nvidia-580.list` | 390 MB to download | **No updates of its own**, see below. Closed source |
| `amd` | AMD's package source for ROCm, limited to its runtime | 230 MB to download, 1.2 GB on disk | Whoever is at the screen may use the card for computing |
| `blender` | blender.org, compared with its checksum file | 384 MB to download, 1.2 GB on disk | In the user's home folder. **Update** in the window gets a newer one |

NVIDIA's packages also bring `nvidia-modprobe`, a small program that runs as root for every user.

Both NVIDIA drivers are built on the computer, now and after each kernel update. That needs a
compiler. The build is signed with a key that is made the first time, in `/var/lib/dkms`.

### Secure Boot

If the computer uses Secure Boot, it accepts the driver only after its owner has approved
that key once, at the blue screen of the next start. The window shows the steps and a code.
Someone who gets administrator rights could use the key to load their own code into the
kernel, so removing the driver deletes it. The approval itself stays in the computer's
firmware until `mokutil --delete` takes it back.

Games with a strict anti-cheat refuse a key like that. [`signing/`](signing/README.md) has the tools for a driver
that is signed in advance with one key of Valcon's own. Valcon doesn't use it yet.

### NVIDIA 580

NVIDIA publishes this driver for Debian 12 only, and signs that package source in a way that
Debian 13 refuses. So there is no package source for it. `nvidia-580.list` names every file with
its checksum. NVIDIA fixes security problems in this driver now and then, and those fixes
reach a computer only with an update of Valcon. To make the list again:

    graphics/pin-nvidia-580.py > graphics/includes/usr/share/valcon-graphics/nvidia-580.list

This driver refuses to sleep unless its own services tell it first, and NVIDIA's packages leave those
off. `nvidia-580-sleep.conf` turns them on, and two more files do so for hibernation. There is none for hybrid
sleep, so that is off with this driver. The newer driver doesn't need them.

### Blender

- **Version.** 5.2, which its makers look after until July 2028. From 5.3 on, Blender draws its window with Vulkan. Together
  with Mesa 26.1 on Plasma 6.3 that ends at once on Wayland, and nothing opens. The one on Flathub is a 5.3 and does the same.
  This was seen without a graphics card. NVIDIA's own driver may do better.
  5.2 draws with OpenGL. Leave **Backend** in its preferences there, or it no longer starts. This starts it again:
  `~/.local/share/valcon-graphics/blender/blender --gpu-backend opengl`
- **For other programs.** `~/.local/share/valcon-graphics/blender/blender` stays the same after an update. Godot asks for such a path.
- **What it saves by itself.** Every two minutes, and when it is closed, in `/var/tmp`. `/tmp`, its makers' choice, is in memory here
  and would be empty after a power failure. **File > Recover** finds it. Files that nobody used for 30 days go.
- **The card.** At the first start with a driver, Blender is set to use the card for final renders and for removing their noise. If a large
  scene doesn't fit into the card's memory, turn off **Render > Denoise > Use GPU** in that file first.
- **The first render with an NVIDIA card** can take minutes, because the driver prepares Blender's programs for the card. It keeps them in
  `/var/tmp`, until the next version of Blender or of the driver.

### A laptop's second card on battery

NVIDIA's driver switches an idle card off by itself only from the RTX 30 on. On a laptop with a GTX 16 or RTX 20,
Valcon adds `nvidia-battery.conf`, which asks the driver for the same. The laptop's firmware must support it, or the
driver ignores it. `cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status` says `suspended` while the card is off;
the address can differ. This was read in the driver's code and never tried on a laptop.

## When something goes wrong

If a driver can't be downloaded or built, everything that was added is removed again. An
install or a removal that is cut short, such as by a power failure, is cleaned up by the next
install or by `valcon-graphics remove`. The live image refuses drivers, because it would lose
them at shutdown.

If the display stays black with NVIDIA's driver, restart, tap F4 until the start menu shows,
and choose **Valcon OS (if the screen stays black)**. From there, open **Graphics** and remove
NVIDIA's driver.

## Test

    ../tests/containers.py graphics

This installs and removes every part for real, in throwaway containers, and compares the
system before and after. It also uses the window like a person would, with a script in place of
the commands behind it. Containers have no graphics card. So this shows that the drivers are
built, signed and complete, not that a card works with them.

    ../tests/basic_picture_test.py --iso ISO

This starts the image in QEMU on graphics cards without a driver: a new one, one whose driver was left
out in the start menu, and one next to a second card, with the display on either of them.
