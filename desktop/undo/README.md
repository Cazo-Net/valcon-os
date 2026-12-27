# Undo an update

Valcon keeps the system as it was before every update, installation and removal. If something
breaks, go back. This also works when Valcon no longer starts.

## Go back

From the running system, open Settings, choose **Security**, then **Updates**, and press
**Go back** beside the update. In a terminal:

    valcon-undo list          # what you can go back to
    sudo valcon-undo back     # before the last change, or give a number from the list
    sudo reboot

When Valcon doesn't start, restart the computer. After a start that failed, the boot menu
stays for 30 seconds: choose **Valcon did not start? Undo an update**, then the update. At any
other time the entry is called **Undo an update**. If the menu doesn't show, tap F4 from the
moment you switch the computer on.

If the computer goes off during an update, its next start goes back to before it by itself.

| Goes back | Stays as it is now |
| --- | --- |
| Programs from packages, and the kernel | Home folders, `/root`, `/srv` and logs |
| The system's settings in `/etc` | Accounts, passwords and groups |
| Everything not in the other column | Wi-Fi, VPN and Bluetooth connections, printers, `/etc/hosts`, the computer's name, crontabs, and whether updates install by themselves |
| | What keeps others out: the settings of the firewall, SSH and Samba, the VPN block, the security mode, and the limits of the gaming account. A firewall that is on stays on, and so does the lock of the start menu. SSH, Samba and the search for printers stay off if they are off |
| | Databases and other data of services, containers, virtual machines, and web pages in `/var/www` |
| | Flatpak apps, and what you put in `/usr/local` yourself |
| | Folders that you made yourself, such as `/data`, `/opt/tool` or `/usr/share/wordlists` |

An update that you undo doesn't return by itself; the next newer version installs as usual.
Going back can be undone too: the system you left is in the list.

| Command | What it does |
| --- | --- |
| `valcon-undo cancel` | Don't go back at the next restart after all |
| `valcon-undo save "before my test"` | Keep the system now, for example before you change `/etc` |
| `valcon-undo delete 3` | Remove one entry of the list |
| `valcon-undo allow` | Let undone updates install again |

## Limits

- It needs the disk layout that the installer makes: Btrfs for the system, and `/boot` as a
  separate ext4 partition of 2 GiB. On another layout Valcon works without undo, and
  `valcon-undo list` says so.
- It is not a backup. The earlier systems are on the same disk.
- `dpkg -i` bypasses it. Use `apt install ./file.deb`.
- An update of the boot loader itself (GRUB) stays in place.
- The boot menu of another Linux may not find Valcon, as most don't look inside Btrfs. When it
  does start Valcon, undo is off until Valcon's own menu starts it again.
- Going back from the boot menu while the computer is hibernated gives up what was
  open: that session can't be woken any more. Hibernate is back after the next restart.
- It keeps the last 6 changes, and the first change of each of 4 days before those. When less
  than 10% of the disk is free (on a large disk, 10 GB), or `/boot` fills up, the oldest go.
- An earlier system also has its old security holes. Install the next updates soon.
- About once a year Firefox gets a new main version. When you go back from that, the older
  Firefox refuses your profile and offers an empty one. Quit it and run
  `firefox-esr --allow-downgrade` once to go on with yours. Mozilla warns that this can damage
  bookmarks and history, so make a backup first.
- A key or password that you delete from `/etc` is still in the earlier systems, until
  `valcon-undo delete` or time removes them.

## How it works

1. Before dpkg changes anything, apt runs `valcon-undo before-apt`. It takes a read-only
   snapshot of the system's subvolume, and links the kernels into `/boot/valcon-undo/N`.
2. `/boot/grub/valcon-undo.cfg` lists what there is. Each entry starts the kernel of that time
   with `valcon.undo=N`.
3. The initramfs then puts a copy of the snapshot in the system's place and exchanges the
   kernels, before anything of the system runs. The system that was there joins the list. The
   exchange is a rename, so a power cut leaves the one or the other.
4. Early in that start, `valcon-undo-finish.service` brings over accounts, connections and
   the other data in the table. It also blocks the undone versions, in
   `/etc/apt/preferences.d/00-valcon-undo`, and clears caches that belong to the newer programs.
5. GRUB marks every start of Valcon. `valcon-undo-started.service` removes the mark when the
   login screen or the desktop has been there for 15 seconds. If the mark is still there at the
   next start, the menu shows itself.

Going back works on a full disk too. Btrfs then has no place for even the smallest file, so
`@undo/room` holds 128 MB for it, taken while there is still space. The initramfs deletes it, and
a later start with enough free space takes it again.

dpkg normally waits for the disk after every file, so that a power cut can't leave half a
system. Here the earlier system is already safe on the disk. So dpkg doesn't wait, and
`valcon-undo after-apt` writes everything out at the end. If the power goes before that, the
next start goes back. The scripts in the packages still wait, and so does an update of GRUB,
because going back needs GRUB.

Snapper would take the snapshots as well. It doesn't cover a separate `/boot`, the entry in
the boot menu, or the accounts, and those are most of this folder.

## Speed

Measured on 22 December 2026 with 431 packages, in a container on a cloud computer. Times to
install are the average of two runs, with the snapshots included.

| | ext4, without undo | Btrfs, with undo |
| --- | --- | --- |
| Install the packages | 43.5 s | 32.5 s |
| Install them again over themselves | 48.6 s | 41.4 s |
| Read all of `/usr`, nothing cached | 7.5 to 8.3 s | 7.6 to 8.3 s |
| Disk space for them | 2.3 GB | 1.5 GB |
| Disk space of an installed Valcon | 4.9 GB | 3.1 GB |

Undo adds about 0.2 seconds to each run of apt.

Everyday work with files, the middle of three runs, on a disk that writes 1.4 GB a second:

| | ext4 | Btrfs, in a home folder |
| --- | --- | --- |
| Write a file of 1 GB | 0.8 s | 1.1 s |
| Read it, nothing cached | 0.6 s | 0.7 s |
| Read 4,700 small files, nothing cached | 0.9 s | 1.1 s |
| Save a database 500 times | 0.8 s | 0.7 s |

Starting Valcon doesn't get slower. The same installed system started twice from both disks, side
by side in QEMU without KVM, where everything takes many times longer than on a computer:

| | ext4, without undo | Btrfs, with undo |
| --- | --- | --- |
| Until the login screen | 94 and 98 s | 95 and 85 s |
| From the password to the window manager | 38 and 39 s | 35 and 34 s |
| Read from the disk until the desktop is there | 403 and 381 MB | 315 and 316 MB |

Reading the 2,964 files that such a start needs, by itself and with nothing cached (the middle of
five and of nine runs, outside QEMU):

| | ext4: 672 MB | Btrfs: 335 MB |
| --- | --- | --- |
| A disk that gives 500 MB a second, like a SATA SSD | 1.3 s | 1.0 s |
| A disk that gives as much as the processor takes | 0.7 s | 1.0 s |

So a slower disk gains from the compression, and the fastest ones lose a third of a second, spread
over the whole start.

Home folders and virtual machines are marked with `chattr +C`, so that Btrfs changes their files
in place. That keeps games, databases and virtual disks fast. It keeps no checksums of these
files then, just like ext4.

## Test it

`tests/undo_test.py` installs a small Debian on this layout in QEMU and breaks it: updates that
leave no init system and no working kernel, power cuts during an update and while going back,
a full disk. It needs root, and about 40 minutes without KVM:

    sudo tests/undo_base.sh /tmp/undo/base
    sudo python3 tests/undo_test.py --base /tmp/undo/base --work /tmp/undo/bios
    sudo python3 tests/undo_test.py --base /tmp/undo/base --work /tmp/undo/uefi --firmware uefi --encrypt

`tests/undo_power_test.py` cuts the power at many more moments, without a virtual machine, in about
four minutes: during an update, while going back, and at each step of the switch. After every cut the
system must be whole, and going back must keep the owner's files, accounts and settings. It also goes
back on a disk without a free byte:

    sudo python3 tests/undo_power_test.py --base /tmp/undo/base --work lab/undo    # see power_cut.py for lab

`tests/install_test.py` goes back in the full Valcon, after installing it with the installer.
The results are in `tests/results/`.
