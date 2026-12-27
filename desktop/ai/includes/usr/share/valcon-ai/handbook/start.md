# Try and install
## Three ways to use it
- Virtual machine : The safest first look, inside the system you have now: Yes
- USB stick : Trying Valcon on a PC without changing its disk: If you want, encrypted on the stick
- Installed on a disk : Daily work, once it has been tried on physical computers: Yes
All three are tested in virtual machines. So far, Valcon has been installed on one real laptop.
## What you need
- A computer with a 64-bit Intel or AMD processor. Macs with an Apple chip can't run it.
- 4 GB of memory for Valcon, or 8 GB with the AI assistant. In a virtual machine, that is what you give the machine.
- A USB stick of 8 GB or more, or of 16 GB if it should keep your files. An installation needs a disk of 12 GB or more; 20 GB is better.
## Check the download
### Windows, in PowerShell
```
Get-FileHash valcon-0.2.0-vmware.zip
```
Use the name of the file you downloaded. Compare the result with the list of checksums. If they differ, download the file again.
### Linux
Put the list of checksums in the same folder as the file, and run
```
sha256sum -c --ignore-missing valcon-0.2.0.sha256
```
It should print the file's name, then `OK`.
## In a virtual machine
For VMware and VirtualBox there is a ready-made machine, so you don't install anything. Open it, start it, and answer a few questions. The download page has the steps for each. Both machines passed their checks in QEMU, a third program of this kind. The VMware machine has also run in VMware itself, for a first short time. The other one has not been started in VirtualBox yet.
### In QEMU, or another virtual machine program
Use the original image as the CD of a virtual machine for 64-bit Debian, with 4 GB of memory and 4 processors. This starts it in QEMU on Linux, without access to any of your disks
```
qemu-system-x86_64 -accel kvm -cpu host -m 4G -smp 4 \
  -cdrom valcon-desktop-0.2.0-amd64.iso -boot d \
  -device virtio-vga,xres=1920,yres=1080 \
  -device virtio-tablet-pci \
  -nic user,model=virtio-net-pci
```
## From a USB stick
- Write the original image to the stick. The download page has the steps for Windows, Mac and Linux. This erases everything on the stick.
- Restart the PC and open its start menu. The key is often F12, F9, F8 or Esc.
- Choose the stick. If it is listed twice, take the entry that begins with UEFI. Valcon starts by itself.
Trying it installs nothing. Take the stick out and restart to get your usual system back.
### Keep your files on the stick
Without this, everything is gone after a shutdown. Open USB Storage from the Start menu and choose a passphrase. From the next start on, your files, settings, networks and added apps stay on the stick, encrypted.
- Use a stick of 16 GB or more, written with balenaEtcher.
- Choose a passphrase that is hard to guess. It needs at least 12 characters. Four or more unrelated words work well. Nobody can recover it.
- Valcon asks for it at every start. To start without your files, press Enter without typing it.
Keep a copy of important files somewhere else too, because sticks wear out and get lost. No physical stick has been tried yet.
## On a disk
Start Valcon from the stick or the image, and choose Install Valcon on this computer. If you try it first, Install Valcon OS on the desktop does the same later. First you see which parts of your computer work with Valcon. Then the installer asks for the disk, your name and a password. It doesn't need a network.
- Encryption is your choice. Turn on Encrypt system, and the disk asks for a passphrase each time you start. Without it, anyone who has the disk can read your files. Adding it later means installing again. Nobody can recover the passphrase, so keep it safe.
- You choose the only password. Any password works, and a long one is harder to guess. An installed Valcon has no default one.
- “Erase disk” deletes everything on the disk you select. Look twice at which disk that is.
The installer has passed its tests in virtual machines only. Don't use it yet on a computer that matters to you.
### Beside Windows
Valcon can share a disk with Windows. You then choose between the two at every start. Do three things first
- Back up Windows. A mistake with a disk can cost you all your files.
- Shut Windows down completely. Hold Shift while you choose Shut down. If Windows is only half closed, the installer stops before it changes anything.
- With BitLocker, make room in Windows. Save your recovery key first. Then free at least 30 GB with Shrink Volume in Windows' Disk Management.
Then start the installer and choose Install beside Windows or another system. Click the Windows partition and drag the divider to share the space. With BitLocker, choose Replace a partition or use free space instead, and click the space that you freed.
The first time you start Windows afterwards, it checks its disk. That is normal. With BitLocker, it can ask for the recovery key once.
This was tested on virtual disks laid out like those of a Windows computer, one of them with the marks of BitLocker. It has not been tried with a real Windows or on a physical computer yet. Don't install Valcon beside another Debian yet, because their start menus would get in each other's way.
## The first start
Valcon asks a few questions before the desktop opens.
### In VirtualBox and VMware
- Where you are. Your language, keyboard and time zone.
- Your account. Your name and any password you like.
- Your files. Turn on Encrypt the disk if you want it. It takes a few minutes, once, and you can't add it to this machine later. Your password then opens the disk too, so choose one that is hard to guess. Backups are on unless you turn them off.
- Games. If you want, Valcon adds Steam and the driver for your graphics card after you log in. Gaming is still in testing.
After that you log in with your own name. `sudo` asks for the same password. Nobody can recover it, so keep it safe.
### From the original image
It asks for your language, keyboard and time zone, then whether to install Valcon or try it. If you try it, the desktop opens by itself, as the user `valcon`. You can choose a password for the lock screen there. It lasts until you shut down.
## Add software
Debian's packages work as usual
```
sudo apt update
sudo apt install tmux
```
In a virtual machine or on a disk, added software stays. When Valcon runs from the original image, it is gone after a shutdown, unless you keep your files on the stick.
Matjon, the store, finds, installs and removes apps with a click.
## Updates
Valcon gets its updates from two places.
- Debian updates the base system, the desktop and Firefox. An installed Valcon gets Debian's security updates by itself every day. You install the rest in Settings, Security, Updates, with Install all, or with `sudo apt update && sudo apt upgrade` in a terminal. It never restarts by itself.
- CAZO updates Valcon's own parts, because Debian doesn't carry them. Each update is signed, so your computer refuses anything that CAZO did not make. To get them, open Settings, Security, Updates, and press Check now, then Install all. `valcon update` in a terminal does both. The documentation describes the newest update, so install it if something here is missing on your computer.
From 0.1.0-alpha to 0.2.0 there is no update. The two differ too much. Copy your files to another disk, then install 0.2.0 from its image, or use its ready-made machine. Later updates of 0.2.0 install as described here.
On a USB stick, Valcon updates itself only when it keeps your files there. Otherwise you get newer software by writing a newer image.
### Undo an update
Valcon keeps the system as it was before every update. If something breaks, open Settings, then Security and Updates, and press Go back beside the update. Then restart. Your files, accounts and passwords stay as they are now.
- If Valcon doesn't start any more, restart the computer. After a start that failed, a menu opens. Choose Valcon did not start? Undo an update.
- In a terminal, `sudo valcon-undo back` does the same.
- If the power fails during an update, the next start goes back to before it by itself.
Undo works in the ready-made machines and in an installed Valcon, but not on a USB stick. It is not a backup, because the earlier systems are on the same disk.
## See what is running
In a terminal, `valcon-info` prints the version, the Debian base, the kernel and the memory in use.
## If something goes wrong
Troubleshooting has the answers, from a black screen to a slow virtual machine.
