# First-start setup

A few questions before the desktop, in Valcon's own look. Nobody answers one twice.

| How Valcon starts | What it asks | What comes next |
| --- | --- | --- |
| Ready-made machine, first start | Language, keyboard, time zone, Wi-Fi if needed, name, user name, password, disk encryption, backup, games | The login screen, with the new account |
| From a USB stick or the ISO | Language, keyboard, time zone, Wi-Fi if needed, then install or try | The installer with these answers chosen, or the desktop |
| Installed with the installer | Nothing: the installer asked | The login screen |

The live system asks at every start, because it keeps nothing. With USB Storage open on the
stick, it asks once, without the last question, and keeps the answers there. "Try" can lock the
session with a password.

## Files

| File | Purpose |
| --- | --- |
| `background.py` | Draws the picture behind the window: the feathers of the desktop's wallpaper, a little darker |
| `includes/usr/lib/valcon-setup/window` | The questions. Runs without rights of its own |
| `.../apply` | Checks the answers again and saves them, as root |
| `.../disk.py` | Encrypts and grows the disk of a ready-made machine |
| `.../rules.py`, `languages.tsv` | What is accepted, and the languages offered |
| `.../enable` | Puts the setup in front of the desktop. The machine's build and the live system's start call it |
| `.../session`, `.../after-login` | Run the window, and open the installer or the backup, or say in a small message where Steam is, at the first login. In Chinese, Japanese, Korean and Vietnamese it also opens the keyboard settings once, to install what typing needs |
| `includes/usr/lib/live/config/9994-valcon-setup` | Turns it on in the live system |

The window follows `../STYLE.md` and draws with `surface.py`. Its header shows a picture of light for
each question, and the list at the left shows how far one is. Below a width of 820 px the list goes
away. In the list of choices Enter switches nothing, because people press it to go on.

`session` starts the window first and KWin when the window has loaded, because KWin shows black
until its first window is there. The window still needs a moment to draw itself, so `session` also starts
`valcon-loading --until` (see `../README.md`, "Startup"): the lit falcon of the startup stays in front
until the window writes that it has been drawn.

`apply` takes no arguments, and the account that runs the window may start nothing else as
root. In a ready-made machine that account, `valcon-setup`, has no password and is deleted at
the end, together with its right.

`valcon.nosetup` on the kernel's command line skips the setup of the live system.

## Encryption of a ready-made machine

Everybody downloads the same disk, so it can't be encrypted with a secret beforehand, and
encrypted data would double the download. Instead:

1. The download has 16 empty MiB in front of the root file system. At the first start,
   `vm/includes/.../local-top/valcon-disk` puts a LUKS2 header there, with the `null` cipher. The
   data stays as it is, and the key is public.
2. `disk.py` adds the owner's password and makes the start files ask for it.
3. `cryptsetup reencrypt` writes the partition again with AES-256 in XTS mode, while the system runs. The
   new key is made on this machine, and only the owner's password opens it.
4. Then the partition grows to the whole disk. The space it gains never held plain data.

The power may go off at any moment. The disk then opens by itself or with the password, and the setup goes on
where it stopped, or starts over if it had not come to step 3. What this needs:

- `valcon-disk` makes the header again if it was cut off in that. It does so only while the file system behind
  the header is still plain.
- `disk.py` puts each new initramfs on the disk completely before it takes the old one's name, because GRUB
  doesn't read the journal of `/boot`.
- `cryptsetup reencrypt` (2.7.5) deletes the old keys before it notes that it is done, which takes seconds. After
  a cut in there no password opens the disk, or going on encrypts everything twice. `local-top/valcon-disk-finish`
  writes that note before the password is asked. Never run `cryptsetup reencrypt --resume-only` without it.
- `cryptsetup` also doesn't wait for the checksums of the old data before it notes on which part of the disk it works.
  The same script then goes back to the second copy of the header, before anything else reads the header.
- The setup ends only when everything is on the disk. If it came back, it would delete the owner's new account.

`/boot` stays readable, as on an installed system.

Encryption is a choice, and off unless the owner turns it on. Without it the disk opens by itself. Encrypting it later is not
offered: it would write the whole disk, and the virtual disk's file would grow to its full 64 GB.
Whoever adds it must also delete the saved systems of `valcon-undo`, because their start files
still expect the old key.

The owner chooses any password, for the login and for the disk. The setup only refuses an empty one
and, for the disk, letters outside ASCII, because the boot screen may not be able to type them.
Whoever has a copy of the disk can guess its password without end, so a short one protects little.
Each guess at the disk takes 1 GB of memory, a fixed
amount, because cryptsetup would measure less on a machine that is busy with its first start.

While encryption is off, `/etc/valcon-disk/key` stays on the disk. `lsblk` calls such a disk
"crypt" as well, so programs that show whether the disk is encrypted must look for that file.

A forgotten password can't be recovered.

## Languages

`languages.tsv` lists them, for the setup and for Settings. The choice applies to KDE's programs,
dates and numbers. The setup itself and Valcon's own apps are in English so far, from left to right.
Languages without a font in the image are left out. Firefox needs a package for each language: choosing one
in Settings installs it with the spelling, and after the setup a small message at the first login says so.

For keyboards with another script, such as Arabic or Russian, the US layout comes first, because
user names, passwords and commands need its letters. Alt+Shift changes between the two.

Not translated yet, so they are in English in every language:

- this setup, Settings and Valcon's own apps, which also stay left to right
- Valcon's own words in the desktop: the Start menu, the bar, the controls and the names of its widgets
- the notes before the installer, its pictures while it copies, and its texts for Valcon
- in Malay, all of the installer: Calamares has no Malay. The installed system is in Malay all the same

## Test

    python3 tests/test_setup.py                                        # the rules
    tests/vm_test.py vmware --work /tmp/vm                             # a ready-made machine
    tests/vm_test.py vmware --power-cut --work /tmp/vm                 # switched off while encrypting
    tests/vm_test.py vmware --no-encrypt --work /tmp/vm
    sudo python3 tests/encrypt_power_test.py --base /tmp/undo/base --image DIR --work lab/encrypt   # the power goes off at many moments
    tests/setup_test.py --work /tmp/live                               # the live system

`encrypt_power_test.py` records every write of a first start on a small disk and cuts the power at each change of the
header and the start files, and at many other moments. `undo_base.sh` makes `--base`, `--image` is an unpacked
`filesystem.squashfs`, and `power_cut.py` says what `lab` is. It needs 5 GB there, and grub-fstest and unmkinitramfs.
Without KVM all of it takes about four hours. `--parts 2 --again` runs one of its four parts with the last recording.
