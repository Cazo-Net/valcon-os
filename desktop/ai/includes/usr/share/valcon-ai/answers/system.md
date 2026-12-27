## Will installing Valcon delete my Windows or my files?
Keywords: erase, wipe, lose files, keep windows, delete everything, overwrite, format, dual boot, dualboot, safe to install, install beside, data loss, alongside, instal
It depends on what you choose in the installer. Back up first in any case.
- "Erase disk" deletes everything on the selected disk, Windows and all files included.
- "Install beside Windows or another system" keeps Windows and its files, and makes its partition smaller.
- "Replace a partition or use free space" deletes the partition that you pick. Free space is safe.
It was tested on virtual disks only, never with a real Windows.

## When does the installer start changing my disk?
Keywords: cancel installation, stop installer, abort, back out, changed my mind, quit setup, point of no return, only looking, just try, close installer, power cut while installing
Only after the summary, when you press Install and confirm. Until then you can go back or cancel, and nothing has changed. After that it can't be cancelled. Don't turn the computer off then: a power cut while it makes room can damage the Windows partition. So plug a laptop in, and have a backup.

## Can my computer run Valcon? What does it need?
Keywords: requirements, minimum, specs, old laptop, old pc, how much ram, memory, gb, space, hardware, compatible, supported, mac, 64 bit, does it work on my computer, how much space, disk space, free space, disk size, install size, storage needed
It needs a 64-bit Intel or AMD processor. The installer asks for at least 2 GB of memory and a disk of 12 GB. Better are 4 GB, or 8 GB with the AI assistant, and 20 GB of disk. Macs with an Apple chip can't run it.
To see which parts work, start Valcon from a stick and choose to install: "Check this computer" opens first, changes nothing, and has a "Not now" button. An installed Valcon has the same under Settings, System, About Valcon, "Check this computer's parts".

## Can I encrypt the disk later?
Keywords: turn on encryption, encrypt after install, bitlocker for valcon, luks, full disk encryption, forgot to encrypt, add encryption, protect laptop, stolen, is my disk encrypted, without reinstalling, reinstall, enable, switch on, installed already
No. You choose it once, while you set Valcon up: "Encrypt system" in the installer, or "Encrypt the disk" at the first start of a ready-made machine. To add it later, back up your files and install again, which deletes what is on the disk.
To see if yours is encrypted, open Settings, Security, Safety check, and look at "Disk". Until then, Lokron can keep single files and notes encrypted.

## How do I change the disk password (passphrase)?
Keywords: change encryption password, change boot code, switch password of the disk, new disk passphrase, luks password, startup password, boot password, old password still asked at start, changed login password, two passwords
The disk's password is separate from your login. If you change the login password, the start still asks for the old disk password. Valcon has no window for this, so use a terminal:
- `lsblk -f` shows the encrypted partition as `crypto_LUKS`.
- `sudo cryptsetup luksChangeKey /dev/NAME`, with its name in place of `NAME`, asks for the old password, then for the new one.
Write the new one down first. Nobody can recover it. Use plain English letters, digits and signs, so that you can type it at the start.

## I forgot the disk password. Can I reset it?
Keywords: lost passphrase, disk password forgotten, forgoten, recover encryption key, unlock disk, forgotten password at boot, locked out, cant start, luks recovery, reset disk password, recovery key
No. Without the passphrase, nobody can open an encrypted disk, CAZO included. Valcon makes no recovery key, unlike BitLocker. Before you give up, check Caps Lock and the keyboard layout: `y`, `z` and signs can be on other keys.
If it stays lost, install Valcon again with "Erase disk". That deletes everything on it. Then connect your backup disk, open Nuskon and restore. That needs the passphrase of the backup, which is another one.

## I forgot my login password and I am the only user
Keywords: forgot password, reset password, lost password, cant log in, locked out, root password, administrator password, sudo password, recover account, passwort vergessen, forgoten
Your files are safe. Check Caps Lock and the keyboard layout first. Another administrator can help: `sudo passwd NAME`.
Otherwise start Valcon from its stick, choose to try it, and open the terminal:
- `lsblk -f` lists the parts of your disk. Yours says `btrfs`. Its name replaces `PART` below.
- If it says `crypto_LUKS`: `sudo cryptsetup open /dev/PART disk`, with the disk's password. `PART` is `mapper/disk` then.
- `sudo mount -o subvol=@ /dev/PART /mnt`
- `sudo passwd -R /mnt NAME`, with your login name. Then restart without the stick.
Passwords that KDE saved stay locked with the old one. Without disk encryption, anyone with a stick can do this.

## Where are my Windows files and drives in Valcon?
Keywords: c drive, d drive, c:, d:, windows partition, open windows disk, access windows files, my computer, this pc, explorer, second hard drive, ntfs, find drives, mount
Press Meta+E for Darjon. Its first page, "This computer", lists the disks. Click one to connect it. Valcon has no letters such as C: or D:. On a Windows disk, your files are in `Users` and then your name.
To copy everything at once, use the app "Move from Windows". It opens the disk read-only, also one locked with BitLocker if you have the password or recovery key.

## I can't save or change files on the Windows disk
Keywords: read only, read-only, write protected, permission, cannot copy to windows drive, ntfs, fast startup, hibernated, cant delete, d drive locked, drive wont mount
Windows was probably not shut down completely. Fast Startup keeps it half open on the disk, so the disk can be read but not changed. Don't force it, because that can damage your files.
Start Windows, hold Shift and choose Shut down. If it comes back, turn Fast Startup off in Windows: Control Panel, Power Options, Choose what the power buttons do. "Move from Windows" always opens the disk read-only, on purpose.

## Do my Windows programs and passwords come along?
Keywords: transfer, migrate, move from windows, switch from windows, saved passwords, chrome bookmarks, programs, apps, settings, onedrive, outlook, copy files, new system, import
Files and bookmarks yes, programs, settings and saved passwords no. Open "Move from Windows", choose the disk and tick what should come: documents, pictures, desktop, downloads, music, videos, OneDrive and browser bookmarks. Nothing on the Windows disk changes.
- Passwords: sign in to your browser's sync, or export them in Windows and import the file in Firefox.
- Programs: look for the same or a similar app in Matjon.
- Files that are only in OneDrive's cloud: get them at onedrive.com.

## How do I choose Windows or Valcon at the start?
Keywords: dual boot, dualboot, boot menu, switch to windows, go back to windows, start windows, default system, select operating system, grub, reboot to windows, bootmenu
With both on one computer, the start menu shows for 10 seconds at every start. Pick Windows or Valcon with the arrow keys and Enter. Without a key, Valcon starts.
- Windows once, without the menu: `sudo valcon-gaming windows`, then restart. This needs a computer with UEFI.
- Windows always first: put Windows at the top of the start order in the computer's firmware settings.

## Is there a factory reset?
Keywords: reset everything, start over, restore defaults, clean install, fresh start, reinstall, reset pc, wipe computer, sell laptop, give away, default settings, new again, setup again, factory settings, reset computer, reset my pc
No button does that. Choose what you need:
- Only the look: `valcon-desktop reset` brings back the colors and the bar that Valcon came with. Your files stay.
- Programs and system settings: go back to an earlier state in Settings, Security, Updates.
- Everything new: start Valcon from the stick and install with "Erase disk". This deletes all files on that disk, so back up first.

## Can I install Valcon again without losing my files?
Keywords: reinstall, re-install, keep home folder, keep my data, repair install, new version, install over, upgrade install, fix system keep files, clean install
No. The installer has no option to keep them: your home folder is on the same partition as the system, and that is made new. First make a backup with Nuskon on a USB disk. After the installation, open Nuskon, choose that disk and enter its passphrase. Restore the home folder, log out and in, and get your apps from the store again.
If only the system is broken, try "Undo an update" in the start menu first. It keeps your files.

## What do the entries in the start menu (F4) do?
Keywords: start menu entries, boot menu options, grub menu, advanced options, recovery mode, safe mode, abgesicherter modus, which one to choose, boot options, f8, nomodeset
Valcon has no "safe mode" as in Windows. The start menu (tap F4 when you switch on) has these instead:
- "Valcon OS": the usual start.
- "Undo an update": go back to an earlier system.
- "If the screen stays black": without the graphics driver, slow and basic.
- "Valcon OS with the older Linux": when the newest Linux doesn't work on your computer.
- "Advanced options": each Linux by its version, also with start messages, to see where a start stops.
They keep your files. Undo is missing while there is nothing to go back to.

## What is the older Linux, and when do I use it?
Keywords: kernel, old kernel, kernel version, choose kernel, downgrade kernel, kernel panic, new kernel broke, linux 6.12, wifi stopped after update, uname, lts, previous kernel
It is Debian 13's own kernel, version 6.12. Valcon normally starts a newer one, for new hardware and games. Use the older one if Valcon doesn't start or a part stopped working after a kernel update: tap F4 when you switch on, and choose "Valcon OS with the older Linux" ("Older Linux" on a stick). It counts for this start only.
NVIDIA's driver isn't built for it, so an NVIDIA card shows a basic picture there. `uname -r` prints which kernel runs now.

## Can I change my mind after I went back?
Keywords: undo the undo, cancel going back, redo update, rollback mistake, return to newest, went back too far, wrong restore point, revert, forward again, cancel rollback
Yes, before and after the restart.
- Before it: press "Cancel going back" in Settings, Security, Updates, or run `sudo valcon-undo cancel`.
- After it: the system that you left is in the same list, as "As it was before going back". Press "Go back" beside it and restart.
Updates that you undid stay away until a newer version comes. "Allow again" on that page, or `sudo valcon-undo allow`, lets them install. Your files stay in every case.

## Do I lose files or programs when I undo an update?
Keywords: go back, rollback, system restore, restore point, will my documents be deleted, apps gone after undo, settings lost, what is kept, time machine, wiederherstellungspunkt
Your files don't change. Home folders, accounts, passwords, Wi-Fi and VPN connections, and apps from Flathub stay as they are now. Programs from packages and system settings in `/etc` return to that day, so a program that you installed later is gone and must be installed again.
So undo can't bring back a deleted document. For that you need Nuskon.

## Can I make a restore point myself?
Keywords: system restore, create restore point, snapshot, save state, before i change something, checkpoint, btrfs snapshot, manual save, timeshift, wiederherstellungspunkt
Yes. Open Settings, Security, Updates, turn on "Advanced settings", and press "Keep" beside "Keep today's state". In a terminal: `sudo valcon-undo save "before my change"`.
It keeps the system and its settings, not your documents. Valcon also makes one by itself before each installation, update or removal with apt. It keeps the last 6, and one for each of 4 days before. When the disk gets full, the oldest go first.

## Undo says that it is not available
Keywords: valcon-undo not available, restore point missing, no go back button, undo missing, nothing to go back to, cannot roll back, undo does not work, snapshots missing, manual partitioning, ext4
`valcon-undo list` tells you why. The usual reasons:
- Valcon runs from a stick. Undo needs an installed Valcon.
- You partitioned by hand. Undo needs Btrfs for the system and a separate `/boot` of 2 GiB with ext4. "Erase disk" makes both.
- The start menu of another Linux started Valcon. Start it from Valcon's own menu.
"Nothing yet" means that no update or installation has happened so far. Without undo, Valcon works as usual, so make backups.

## Can I turn the computer off during an update?
Keywords: power cut, power failure, battery died while updating, interrupted update, shut down while updating, crash during update, update stuck, half installed, switched off, stromausfall
Better not, but an installed Valcon can recover from it. If the power goes during an update, the next start goes back to the system from before it, by itself. Your files stay, and you can install the update again. An update of the start menu program itself (GRUB) can't be undone, so keep a laptop plugged in.
A setup with manual partitions may have no undo. There, `sudo dpkg --configure -a` finishes an interrupted update.

## Does Valcon restart or update without asking me?
Keywords: automatic updates, forced restart, disable updates, turn off updates, stop auto update, windows update, update settings, updates annoying, unattended, how often update
It never restarts by itself. An installed Valcon does install Debian's security updates every day, and new versions of its kernel and free graphics drivers with them. Everything else waits until you press "Install all" in Settings, Security, Updates.
To stop the automatic ones, turn off "Install security updates by themselves" there. Known security holes then stay open until you install the updates yourself. If "Restart needed" shows, the update counts only after a restart.

## How do I update Valcon on a USB stick?
Keywords: update live usb, new image, new version on stick, upgrade stick, rewrite usb, keep storage, updates gone after restart, live system update, newer iso, will i lose my files
Write a newer image to the same stick with balenaEtcher. Copy your files somewhere else first.
- With USB Storage, the home folder and saved networks normally stay. Programs that you installed and changes to the system are removed.
- A tool that formats the stick or unpacks the image onto it can destroy the storage.
- Without storage, updates are gone after a shutdown. With it, security updates install by themselves, but a newer kernel comes only with a new image.

## Why does USB Storage not work on my stick?
Keywords: no storage here, persistence, stick too small, cannot keep files, valcon storage error, rufus, ventoy, usb persistent, write-protected, valcon did not start directly from a usb stick
USB Storage shows the reason in its window. It needs three things:
- a stick of 16 GB or more, without write protection,
- Valcon started directly from this stick, not from a DVD, a virtual machine's CD or memory,
- free space behind the image. If another partition uses it, write the image again with balenaEtcher. This erases the stick.
On an installed Valcon the app isn't there, because your files are kept anyway.

## Can I see the files of my Valcon stick in Windows?
Keywords: open stick in windows, stick not recognized, explorer shows nothing, usb not showing files, stick looks empty, format disk message, read persistence, share files with windows, usb stick empty, access files on other computer
No. USB Storage is encrypted and has no entry in the stick's partition table, so Windows doesn't show it. Don't format the stick in Windows, or your files can be lost.
To take files along, start Valcon from the stick, type the passphrase, and copy the files to a second stick or disk. Another Linux can open the storage with the passphrase too.

## How do I delete the storage on the stick?
Keywords: remove valcon storage, uninstall storage, wipe stick, erase files on usb, start fresh, forgot stick passphrase, reset storage, new passphrase, clear persistence, delete everything on stick
This deletes all files that the stick keeps, and nobody can bring them back.
- Restart Valcon from the stick. When it asks for the passphrase, press Enter without typing one.
- Open "USB Storage" and choose "Delete storage…", then "Delete everything". In a terminal: `sudo valcon-storage delete`.
Valcon on the stick stays, and you can set up a new storage. This is also the only way on if you forgot the passphrase.

## How do I format a USB stick or disk?
Keywords: format usb, erase stick, fat32, exfat, ntfs, format drive, partition, disk management, diskpart, resize partition, new hard drive, clean usb, make stick usable again, formatieren
Formatting deletes everything on it, and a mistake can't be undone. Look at the name and size twice.
Open Settings, Devices, Storage, and turn on "Advanced settings". Press "Open" beside "Partitions and formatting". KDE Partition Manager opens. Choose the disk at the side, then the partition. Changes happen only when you apply them.
exFAT works in Valcon and in Windows. Leave the disk that Valcon runs from alone.

## How do I remove a USB disk safely?
Keywords: eject, safely remove hardware, unplug, unmount, take out usb, pull out stick, usb busy, disconnect drive, auswerfen, remove external drive, data lost on usb
Copying can still go on after the window says it is done, so eject first or files can be damaged. Open Settings, Devices, Storage, and press "Eject" beside the disk. If it refuses, a program still uses a file on it: close that program and try again.
Never pull out the stick that Valcon itself runs from. Shut the computer down first.

## Can I get back a file that I deleted?
Keywords: recover deleted file, undelete, restore file, trash, recycle bin, lost document, papierkorb, recuva, deleted by accident, emptied trash, data recovery, photos gone, overwritten file
Often yes. Try in this order:
- Ctrl+Z in Darjon, right after deleting.
- The trash in Darjon: right-click the file and choose "Put back".
- Nuskon, "Restore files": choose a backup, search for the name, and restore it.
Without a backup, a file deleted for good is hard to get back. Then stop saving to that disk at once. `testdisk` from Debian brings tools for it, but nobody can promise a result. "Undo an update" does not bring files back.

## Does Nuskon save the whole system?
Keywords: full backup, system image, clone disk, disk image, mirror, acronis, macrium, complete backup, are programs included, what is backed up, clonezilla, move to new disk, restore whole system, restore everything, new pc, new computer, new laptop, bare metal
No. It copies your home folder: documents, pictures, settings of your apps. You can add folders with "Add folder". Programs, the system, caches and the trash are not in it. Other people on this computer need a backup of their own.
On a new disk you install Valcon, then restore your home folder and get your apps again. An earlier system is kept by "Undo an update", but on the same disk, so it doesn't help when the disk breaks.

## Can I back up to the cloud, a NAS or a second PC?
Keywords: google drive, onedrive, dropbox, nas, synology, network drive, cloud backup, remote backup, ssh, server, where to back up, smb, share, backup location, online
Nuskon knows two kinds of places: a disk, mostly on USB, and your own server with SSH and BorgBackup 1.2 or newer. A NAS or second PC works only if it has both. It can't use Google Drive, OneDrive, Dropbox or a Windows share.
In the app, choose "My own server", type `name@address`, and press "Allow this computer" the first time. Everything is encrypted before it leaves your computer.

## I lost my backup passphrase
Keywords: forgot backup password, forgotten passphrase, where is my backup password, cannot open backup, recover backup key, backup locked, that passphrase does not open this backup, lost password, restore without password, valcon backup password
Nobody can recover it. But if the computer that makes the backups still works and they start by themselves, it is kept there. In a terminal on that computer:
`cat ~/.config/valcon-backup/passphrase`
Write it down and keep it somewhere else. If the file isn't there, the old backups are lost. Your files on the computer are fine: rename the folder "Nuskon" on the disk. Then choose "More", "Use another disk or server", and take the same disk with a new passphrase.

## Can I install Valcon beside Ubuntu or Debian?
Keywords: dual boot linux, two linux, beside ubuntu, beside debian, mint, kali, other linux, multiboot, triple boot, existing linux, second linux, start program debian
Not beside Debian, or a system that starts the same way, on a computer with UEFI. Their start programs read the same file, so Valcon could not start. The installer notices it and stops. With manual partitioning it stops only after the partitions were made.
Beside other systems, the option is "Install beside Windows or another system", but that has not been tried with another Linux. Try Valcon in a virtual machine instead, which changes no partition.

## Is my disk dying? How do I check it?
Keywords: disk health, smart, chkdsk, scandisk, bad sectors, failing drive, damaged data, ssd health, check disk for errors, hard drive noise, corrupted files, scrub, festplatte defekt
Back up your files first if you have doubts. Then open Settings, Devices, Storage.
- "Look for damaged data", "Check now", reads the whole disk and names damaged files. In home folders it finds only what can't be read any more. An installed Valcon does it once a month by itself. Valcon can't repair a damaged file, so bring it back from a backup.
- With "Advanced settings" on, "Disk health" shows what the disk says about itself.
`chkdsk` is for Windows disks only: run it in Windows.

## pip says "externally-managed-environment"
Keywords: pip install python package module error externally managed environment break system packages pypi venv virtualenv requests pip3
That is on purpose: Debian keeps its own Python packages apart, so that pip can't break the system. Make a separate place for your project:
- Once: `sudo apt install python3-venv python3-pip`
- In the folder of the project: `python3 -m venv env && . env/bin/activate`. Now `pip install NAME` works there.
- Next time, type `. env/bin/activate` again in that folder.
Don't use `--break-system-packages`. Many packages are also in Debian: `sudo apt install python3-requests`.
