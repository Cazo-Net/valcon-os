# Valcon OS 0.2.0: a guide for people who use it

The short way through Valcon: install it, find your way around, and get help. Each part ends with a link to the chapter
that says more. The chapters are the handbook that comes with Valcon, and Hakyon, the assistant, answers from them too.

Version 0.2.0 is being prepared and is not released yet. Almost all tests so far ran in virtual machines. Valcon has been
installed on one real laptop, but nobody has written down what worked there. So try it in a virtual machine first, and
don't install it yet on a computer that matters to you.

## Install it

You need a computer with a 64-bit Intel or AMD processor and 4 GB of memory, or 8 GB if you want to use the assistant.
A Mac with an Apple chip can't run it.

| Way | Good for | What you need |
| --- | --- | --- |
| Virtual machine | A safe first look, inside the system that you have | VMware Workstation 16 or VirtualBox 7.1.4, or newer, and 40 GB of free disk |
| USB stick | Trying it on a computer without changing its disk | A stick of 8 GB, or 16 GB to keep your files on it |
| On the disk | Daily work | A disk of 12 GB; 20 GB or more is better |

**If you have 0.1.0-alpha**, install 0.2.0 anew. There is no update from one to the other. Copy your files to another disk first.

**Check the download.** Compare it with the list of checksums before you use it. [How to do that](../desktop/ai/includes/usr/share/valcon-ai/handbook/start.md#check-the-download)

### In a virtual machine

1. Unzip the machine for your program into a folder that can stay there.
2. In VMware, choose **File**, **Open**, and the file `Valcon.vmx`. In VirtualBox, choose **Machine**, **Add**, and the file `Valcon.vbox`.
3. Start it. Valcon asks for your language, keyboard and time zone, then for your name and a password.
4. Decide about **Encrypt the disk**. You can't add it to this machine later, and nobody can recover a lost password.

The assistant needs 8 GB, and the machine comes with 4 GB. To use it, give the machine more memory in its settings.

### From a USB stick

1. Write the ISO file to the stick, for example with balenaEtcher. This erases the stick.
2. Restart the computer and open its start menu, often with F12, F9, F8 or Esc. Choose the stick. If it is listed twice,
   take the entry that begins with "UEFI".
3. Choose **Try Valcon without installing**. Your disk stays as it is.

Everything you do is forgotten at shutdown. To keep your files, open **USB Storage** from the Start menu and choose a passphrase.

### On the disk

1. **Copy your files to another disk.** A mistake in the next steps can delete them.
2. Start from the stick, as above, and choose **Install Valcon on this computer**. A window first shows which parts of the
   computer work with Valcon.
3. Choose the disk. **Erase disk** deletes everything on it. **Install beside Windows or another system** keeps Windows.
4. Choose whether to turn on **Encrypt system**. Without it, anyone who has the disk can read your files.
5. Type your name and a password. It is the only password on the system.

Before you install beside Windows, shut Windows down completely: hold Shift while you choose **Shut down**. If your Windows disk
uses BitLocker, read [the steps for that](../desktop/ai/includes/usr/share/valcon-ai/handbook/start.md#beside-windows) first. This
has been tested with made-up Windows disks, not with a real Windows.

More: [Try and install](../desktop/ai/includes/usr/share/valcon-ai/handbook/start.md)

## Your first steps

A short tour opens at the first login. Press Escape to skip it. **Help** in the Start menu opens it again.

The Meta key is the Windows key on most keyboards. These shortcuts are enough to begin with:

| Keys | What they do |
| --- | --- |
| Meta | Open the Start menu. Type to find apps, files and settings |
| Meta+X | Wi-Fi, volume, brightness and other quick settings |
| Meta+Shift+X | Open Settings |
| Meta+E | Open your files |
| Meta+B | Open the browser |
| Meta+Shift+S | Take a screenshot of an area |
| Meta+Shift+Q | Close an app that hangs |
| Meta+/ | See every shortcut |

**Get apps** from Matjon, the store. It has apps from Debian and Flathub. You can also double-click a program that you downloaded:

- **For Windows** (`.exe`, `.msi`): Matjon first shows the same app for Valcon, if there is one. **Run the Windows version**, or **Run it** where there is
  no such app, starts the file. The first time, that downloads Windows support. Many programs run, but not all: the newest Office and Adobe's programs don't.
- **For Linux** (AppImage, `.deb`): this works the same way. Matjon can't open packages for Fedora or snaps.

**Make a backup.** Connect a USB disk and open Nuskon. It copies your files there, encrypted, once a day.

Valcon's own apps have names of their own:

| Name | What it is | Name | What it is |
| --- | --- | --- | --- |
| Matjon | Store | Nazron | Recon, for security tests |
| Darjon | Files | Shabkon | Network scanner |
| Kalmon | Text editor | Fahson | Checks a suspicious file |
| Nuskon | Backup | Ramlon | Throwaway sandbox |
| Lakton | Camera | Lokron | Encrypted notes and evidence |
| Hakyon | Assistant | | |

More: [Valcon's own apps](../desktop/ai/includes/usr/share/valcon-ai/handbook/apps.md) and [Settings](../desktop/ai/includes/usr/share/valcon-ai/handbook/settings.md)

## Plume, the desktop

Plume is the look that Valcon 0.2.0 comes with: dark, warm colors, and one bar at the bottom in three pieces.

- **Left:** the falcon, which opens the Start menu, and your apps.
- **Middle:** the date and time.
- **Right:** sound, network and power.

In the Start menu, right-click an app to pin it, to keep it in the bar or to put it on the desktop. **All apps** shows the rest.

Windows arrange themselves side by side. If you don't want that, press Meta+T. A bar that has gone is usually only hidden
behind a window of full size: move the mouse to the lower edge.

**Change the look** with Meta+C, which opens Customize. There are seven themes: Plume, Dark, Light, Arctic, Forest, Violet and Crimson.
You can also choose your own picture and color, or move the bar to the left or right. On an older computer, turn on the performance
mode there. To go back to the look that Valcon came with, type `valcon-desktop reset` in a terminal.

More: [The desktop](../desktop/ai/includes/usr/share/valcon-ai/handbook/desktop.md)

## Hakyon, the assistant

Press Meta+A and ask, for example "What uses my memory?", "How do I back up my files?" or "Make it white".

- **It stays on your computer.** The model runs without a network, so nothing that you ask is sent anywhere.
- **It asks first.** Every command that it suggests waits for your yes. No setting turns that off. To answer a question about your computer,
  it can look things up by itself, which changes nothing, and it shows you what it ran.
- **It makes mistakes.** It is a small model. Check what matters, above all commands.
- **It can be slow.** Without a graphics card, an answer takes from 20 seconds to 2 minutes on a computer with 4 processor cores.

**Effort**, beside the question, trades speed for care: low, medium or high. The settings in Hakyon's window have three models:

| Model | Memory | Good for |
| --- | --- | --- |
| Qwen3 4B, included | 8 GB | Most computers |
| Qwen3.5 2B, a download of 1.3 GB | 4 GB | Less memory. Quicker, with more wrong answers |
| Qwen3 8B, a download of 5 GB | 16 GB | Better answers, but slower |

Only that download needs the internet. You can also add a model file of your own.

More: [Hakyon](../desktop/ai/includes/usr/share/valcon-ai/handbook/apps.md#hakyon-an-assistant-that-stays-on-your-computer)

## Games

Games are the least tested part. No game has been tried on a real graphics card with Valcon yet.

1. Install Valcon on the disk. Steam can't be added while Valcon runs from the stick, and most Windows games don't start in a virtual machine.
2. Choose **Steam** in the Start menu, then **Get Steam**. It is a download of 2 GB and needs 8 GB of free space.
3. With an NVIDIA card, open **Graphics** and add its driver. AMD and Intel cards usually need nothing more.
4. Sign in to Steam and install a game. Steam runs Windows games by itself, with Proton.

**Look up online games before you buy them.** Some refuse Linux because of their protection against cheating, such as Battlefield 6, Apex
Legends, PUBG and the newest Call of Duty. Valcon can't change that. **Does my game run?** in Gaming tells you about a game, and shows the allowed ways to play it.

- **Epic, GOG, Amazon and Battle.net:** open Gaming and set up **A separate account for games**. These stores run there.
- **A game that came as a file:** open Matjon, choose **Hub** and drop the file or its folder there.
- **Game mode** starts and ends with each game. It gives full power, keeps the screen on and lets backups wait.

More: [Steam and Gaming](../desktop/ai/includes/usr/share/valcon-ai/handbook/apps.md#steam-and-gaming) and
[problems with games](../desktop/ai/includes/usr/share/valcon-ai/handbook/troubleshooting.md#graphics-cards-and-games)

## Updates

Debian's security updates install by themselves every day. Valcon never restarts by itself. For everything else:

1. Open Settings, **Security**, **Updates**.
2. Press **Check now**, then **Install all**.
3. If it says **Restart needed**, restart when it suits you.

`valcon update` in a terminal does the same. Apps from Flathub have updates of their own, in Matjon under **Updates**.

**If an update breaks something,** press **Go back** beside it on the same page, then restart. Your files, accounts and passwords stay.
If Valcon doesn't start any more, restart the computer and choose **Valcon did not start? Undo an update** in the menu that opens. If no
menu opens, tap F4 from the moment you switch the computer on.

Going back is not a backup, because the earlier states are on the same disk. It doesn't work on a USB stick.

More: [Updates](../desktop/ai/includes/usr/share/valcon-ai/handbook/start.md#updates)

## Get help

1. **No sound, internet or Bluetooth?** Open that page in Settings and press **Fix it**.
2. **An app hangs?** Press Meta+Shift+Q.
3. **Something else?** Ask Hakyon, or look in [Troubleshooting](../desktop/ai/includes/usr/share/valcon-ai/handbook/troubleshooting.md). It covers
   a black screen, a lost password, slow machines and more.
4. **Still stuck?** [Open an issue on GitHub](https://github.com/Cazo-Net/valcon-os/issues). Say what you did, what you expected and what you
   saw. Add the text from **Copy these details** in Settings, **System**, **About Valcon**.

Everyone can read an issue, so leave out names, addresses and passwords. If you found a security hole, don't open an issue:
[report it privately](../SECURITY.md).

Nobody can recover the passphrase of an encrypted disk, a vault, a backup or a USB stick, not even CAZO. Keep a copy in a safe place.
