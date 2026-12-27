# Troubleshooting
## Try this first
- Something hangs? Meta+Shift+Q closes the frozen app. Nothing else closes.
- Sound, internet or Bluetooth? Open that page in Settings and press Fix it. It says what it found.
- It worked before an update? Go back to before the update.
- Still wrong? Restart once. Then look for it below, or ask us.
Before you change a system file, `sudo valcon-undo save "before my change"` keeps a way back.
## Starting and logging in
### Valcon doesn't start
If the start stands still in its very first second, turn the computer off and on once. It then starts normally.
- Restart. After a start that failed, a menu opens by itself. If not, tap F4 from the moment you switch on, on some laptops with Fn.
- Choose Undo an update, then the newest entry.
- If that doesn't help, choose the entry with the older Linux.
- To see where it stops, choose Advanced options, then the entry with start messages. From a stick, press M in place of F4. Take a photo of the last lines.
If Undo is not in the menu, there is nothing to go back to yet, or Valcon runs from a stick.
If nothing helps, your files are still on the disk. Start Valcon from a stick, open the disk in Darjon, and copy them from its folder `@home` to another disk. Install again only after that.
### The screen stays black
- Wait a minute at the very first start. A slow stick takes long.
- Start without the graphics driver: tap F4 and choose If the screen stays black. The picture is basic and slow then, and that is normal.
- After NVIDIA's driver was added: start that way, open Graphics and remove the driver. Then try Secure Boot below.
- In VirtualBox: you need version 7.1.4 or newer, with 3D acceleration off.
### F4 opens nothing
Start tapping before the first picture appears, about twice a second. Some keyboards need Fn+F4. A wireless keyboard can wake up too late, so try one with a cable. In a virtual machine, click into its window first.
### The computer ignores the USB stick
- Open the computer's own start menu, often with F12, F9, F8 or Esc, and choose the stick there.
- Write the stick again, with balenaEtcher. Copying the file onto the stick is not enough.
- Try another USB port, best one directly on the computer.
- Check the download: it may be incomplete.
### I forgot my password
- Login: another administrator of this computer can give you a new one, in Settings under Users, or with `sudo passwd NAME`. If there is none, start Valcon from a stick. `lsblk -f` shows which part of the disk says `btrfs`. Put its name in place of `PART`: `sudo mount -o subvol=@ /dev/PART /mnt`, then `sudo passwd -R /mnt NAME`. An encrypted disk says `crypto_LUKS` and needs `sudo cryptsetup open /dev/PART disk` first, with its passphrase. `PART` is `mapper/disk` then. Your files stay.
- The disk's passphrase, a vault, a backup or files on the stick: nobody can recover these, CAZO included. Without it, the data is lost.
- From the original image: the user `valcon` has no password. Press Enter.
### My password is right, but it is refused
Check Caps Lock and Num Lock, and that the login screen shows your keyboard layout. On another layout, `y`, `z` and signs such as `@` are on other keys. Type it slowly once.
### The login comes back again and again
The disk may be full, so the desktop can't write its files. Press Ctrl+Alt+F3, log in there, and look with `df -h`. `sudo apt clean` makes room, and so does deleting large files from your home folder. Ctrl+Alt+F1 or Ctrl+Alt+F2 brings the desktop back.
### Security mode locks me out
Restart, tap F4, press E, and add `valcon.security=off` to the end of the line that starts with `linux`. Press Ctrl+X. After the login, turn it off in Security.
## The desktop
### An app doesn't react
Press Meta+Shift+Q and confirm. It ends the app and everything it started, and offers to open it again. In Client mode, all windows of that client close.
### The bar is gone or stuck
- The bar may be hidden. Move the mouse to the lower edge.
- Press Meta, type `restart the bar` and press Enter. Your apps stay open.
- `valcon-desktop reset` brings the look back that Valcon came with.
### Nothing reacts any more
- Wait a minute. When memory runs out, Valcon ends the largest program by itself.
- Press Ctrl+Alt+F3. If a text screen opens, log in there and type `systemctl reboot`.
- If the mouse pointer doesn't move for more than a minute, hold the power button. This happens when a graphics driver or the kernel hangs.
Afterwards `sudo journalctl -b -1 -e` shows the last messages before it.
### It is slow
Press Meta+Esc and open Processor. It says what your programs wait for: the processor, memory or the disk.
- Look at what is busy: Meta+Esc.
- Older computer: turn on Performance mode, in Settings under Desktop.
- Basic picture: `valcon-graphics explain` says if the graphics card has no driver.
- From a stick: reading from it takes time. A USB 3 stick in a USB 3 port is faster.
- The assistant uses up to 5 GB of memory while it thinks. `valcon-ai model get light` gets a smaller model.
- In a virtual machine: see below.
### Everything is too small or too large
Settings, Screen, Size of everything. For letters only: Accessibility, Text size.
### Windows arrange themselves, and I don't want that
Meta+T turns that off and on. Meta+Shift+F lets one window float.
### A shortcut does nothing
Meta+/ shows what each key does now. A full-screen game or a virtual machine can keep the keys for itself. Meta+W needs 3D graphics for its overview. Without it, it lists the windows in the search.
### I can't find my screenshot
It is in `Pictures/Screenshots`, and on the clipboard. On the desktop of a client in Client mode, it goes to `~/engagements/NAME/screenshots`.
### The keyboard types the wrong signs
Settings, Keyboard, Add a layout. Remove the one that you don't need.
## Sound, camera and screen
### No sound
- Settings, Sound, Fix it.
- Look at which speaker is chosen. A display with speakers often takes the sound for itself.
- `systemctl --user restart pipewire wireplumber` starts the sound again, without closing anything.
### Nobody hears me
Settings, Sound: choose the microphone and look that it isn't muted. Some headsets have a switch of their own. An app from Flathub also needs the right to it, under App permissions.
### The camera shows nothing
- Close other programs that use it. Only one at a time can.
- Some laptops have a key or a slider for the camera.
- In a virtual machine, the camera belongs to Windows first. In VMware, choose VM, Removable Devices, the camera, Connect. In VirtualBox, Devices, USB, the camera.
- Security mode blocks a camera that you plug in later. Allow it there.
### A second display stays dark
Settings, Screen: turn on Use this screen. Try a lower refresh rate, and another cable. A card without a driver shows a picture on one display only.
### The picture freezes or flickers on a laptop
Settings, Screen: turn off Let the screen rest while nothing moves, then restart. You see this switch only where the computer can do it.
### Others don't see my screen in a call
Valcon asks which screen or window you want to share. If that question didn't come, close the browser and open it again. Some apps from Flathub can share only through their web page.
## Internet, VPN and devices
### No Wi-Fi
- Settings, Internet, Fix it.
- Look at flight mode, in the quick panel with Meta+X. Some laptops also have a key for it.
- `nmcli device` lists the network card. If there is no line with `wifi`, Valcon has no driver for it. A cable or a phone on USB helps meanwhile. Send us the line of `lspci -k` or `lsusb` that names it.
### The network wants a sign-in
Hotels, trains and cafés show a page first. Valcon notices most of them, and a message has a button for the page. If none appears, choose Sign in in Settings, Internet. While the page is open, the VPN and its block rest, for ten minutes at most.
### The Wi-Fi wants a user name, such as eduroam
Settings, Internet, Connect beside the network. Get the file from cat.eduroam.org, for Linux, and choose Use a file. Valcon only reads it. The file says how to recognize the real network, so nobody else gets your password. A company gives you a certificate or the name of its server instead.
### Nothing works in the company's network without a proxy
Turn on Advanced settings, then Internet, Proxy, Change. Turn it off again in other networks.
### The internet is slow
Choose Test beside Slow internet? in Settings, Internet. It says whether the way to your router or the way after it is slow.
### No name is found
With Private name lookups on, some networks block them. Turn them off in the advanced settings of Internet. Names that only your router knows also need that.
### Nothing goes through since I used the VPN
The block may still be on. It stays after a restart, on purpose. Click the shield in the bar and turn it off, or run `valcon-privacy off`. If the VPN's server has moved, turn the switch off and on once.
### The shield shows an exclamation mark
Then not all of your traffic goes through the VPN. Click it: the panel says what is missing. For a VPN that leads into one client's network only, this is normal.
### Another computer can't reach mine
The firewall refuses everything from outside. Open a port in Settings, Security, Protection, with the advanced settings on. Or until the next restart: `sudo firewall-cmd --add-port=4444/tcp`. For an answer to your VPN address, take the address beside the shield. Security mode closes all ports again.
### Bluetooth finds nothing
Settings, Bluetooth, Fix it. Put the device in pairing mode, and remove it from the phone that it was connected with. Security mode turns Bluetooth off.
### The phone doesn't appear
Both must be in the same network, and you must allow that network under Network, Phone. The phone needs the app KDE Connect. Guest networks often keep devices apart.
### A USB device does nothing
- In security mode, new devices stay off until you allow them in Security.
- A disk from Windows that was not shut down completely can be read only. Start Windows, and shut it down with Shift held.
- `sudo dmesg | tail -20` says what the computer sees when you plug it in.
### The printer is not found
On USB, unplug it and plug it in again. In the network, turn on Look for printers on the network in Settings, Printers. Some printers have no free driver, such as Canon's LBP2900.
### A page or a server doesn't open
`ping -c 4 debian.org` tests the internet, and `dig +short example.com` the names. If only names fail, look at DNS servers in the advanced settings of Internet.
## Updates, apps and files
### Something broke after an update
Settings, Security, Updates, Go back beside the update, then restart. Or in a terminal: `sudo valcon-undo back`, then `systemctl reboot`. Your files, accounts and passwords stay as they are now. What goes back.
### Firefox opens empty after I went back
An older Firefox refuses the profile of a newer one. Close it, make a backup, and run this once
```
firefox-esr --allow-downgrade
```
Mozilla warns that this can damage bookmarks and history.
### apt says that it is locked, or that something is broken
- "Could not get lock": another update is running. Wait some minutes.
- "dpkg was interrupted": `sudo dpkg --configure -a`
- "Unmet dependencies": `sudo apt --fix-broken install`
- "Unable to locate package": `sudo apt update` first. Then look for the right name with `apt search`.
### pip says "externally-managed-environment"
Debian keeps its own Python packages apart. Make a separate place for your project.
### "command not found"
The program is not installed. These are left out at first. Some need `sudo`. If `valcon` doesn't know a word from this documentation, install CAZO's updates.
### The store shows nothing, or an install stops
It needs the internet, and the first time it gets a list of about 115 MB. If an install stopped, start it again. When Valcon runs from a stick that keeps nothing, apps are gone after a shutdown.
### The disk is full
- `df -h` shows how full it is. When it is full, Firefox says that its profile is missing or cannot be loaded. Nothing is lost: it starts again once there is room.
- Empty the trash and clear old update files, in Settings under Storage.
- `du -h --max-depth=1 ~ | sort -h` shows your largest folders.
- `flatpak uninstall --unused` removes parts that no app needs.
- Earlier systems need room too. `valcon-undo list` shows them, and `sudo valcon-undo delete NUMBER` removes one.
### A file opens in the wrong app
Right-click it in Darjon, and choose Open With. For all files of a kind: Settings, Apps.
### A Windows program doesn't start
Many run with Matjon, the store, but not all of them. Install CAZO's updates first. If it still doesn't start, take the app for Valcon that the store shows. For games, see below.
### A program downloaded for Linux doesn't start
Double-click it, and the store says why. AppImages and `.deb` files can be used. Packages for Fedora and snaps can't. A program from a client's folder opens only in that client's workspace.
### The backup doesn't run
- Open Nuskon. It says what is missing, mostly the disk or the passphrase.
- During a game or a heavy scan, no backup starts by itself.
- With the VPN's block on, your own server can't be reached.
- If the disk belongs to someone else, make the folder once: `sudo install -d -o "$USER" "/media/$USER/DISK/Valcon Backup"`
### My files on the stick are gone
Did you press Enter without the passphrase, or choose Keep nothing? Then Valcon starts without them. Restart, and type it. If the start reports a damaged file system, `sudo valcon-storage repair` mends it.
### Read the files of my stick on another Linux
You need the passphrase. `lsblk` shows the name of the stick. Put it in place of `sdX`
```
loop=$(sudo losetup -f --show -o 8G /dev/sdX)
sudo cryptsetup open "$loop" valcon-storage
sudo mount /dev/mapper/valcon-storage /mnt
```
Your files are then in `/mnt/home`.
## Security tools and the assistant
### The assistant says that there is too little memory
The usual model needs about 5 GB that is free. Close large programs, or take the smaller one: `valcon-ai model get light`, then `valcon-ai model use light`.
### The assistant is very slow
Without a graphics card, an answer takes 20 seconds to 2 minutes. `valcon-ai effort low` gives shorter answers. A virtual machine needs at least 8 GB and 4 processors for it.
### The assistant is wrong
It is a small model, and it makes mistakes. Check commands and facts before you rely on them. It can't look anything up on the internet.
### A scan finds nothing
- Are the target and today's date in the approved scope? Recon says what it left out.
- Is the VPN to the client's network on?
- A firewall in front of the target may block you after many requests. Scan more slowly.
- Subfinder finds more with keys of your own.
### A reverse shell doesn't arrive
The firewall refuses it. Open the port, and use the address beside the shield if the target sits behind a VPN.
### ZAP or BloodHound doesn't open
Both use port 8080 on this computer. Close one before you open the other: `bloodhound stop`.
### sudo doesn't work in a client's workspace
That is on purpose. Run scans that need an administrator in the usual terminal.
### The sandbox doesn't start
It needs the processor's virtualization, and 2 to 3 GB of free memory. Turn on Intel VT-x or AMD-V in the firmware settings. Inside a virtual machine, turn on nested virtualization in that program.
## Graphics cards and games
### Which driver do I need?
Open Graphics from the Start menu. It names your card and offers what fits. AMD and Intel need nothing more. NVIDIA needs its own driver for games.
### NVIDIA's driver does nothing after the restart
With Secure Boot on, the computer accepts the driver only after you approve it once.
- Open Graphics. It shows a code. If you lost it, `sudo valcon-graphics approve` makes a new one.
- Restart. A blue screen appears. Choose Enroll MOK, Continue, Yes, and type the code.
- If the blue screen went by too fast, do both steps again.
NVIDIA's driver works with the newest Linux only, not with the older one in the start menu.
### A game doesn't start
- Look it up on ProtonDB. It says how well it runs on Linux, and which options help.
- In a virtual machine, most Windows games don't start, because its graphics card lacks Vulkan.
- In Steam, right-click the game, Properties, Compatibility, and try another version of Proton.
### An online game refuses me
Its maker doesn't allow Linux, and nothing in Valcon can change that. Does my game run? in Gaming shows the ways that are allowed: GeForce NOW, or a restart into Windows. Don't try to trick it. That costs you the account.
### The controller does nothing
Turn off security mode, because it blocks new USB devices and Bluetooth. Try a cable. The Xbox wireless adapter has no driver in Valcon, and neither do the controllers of the Switch 2. If Steam should change what buttons do, turn on Steam's own controller settings in Settings, Controllers.
### A game stutters
Give it a frame limit that it can hold, in Gaming. The first minutes of a new game are always rougher, while it prepares its graphics. Look with Right-Shift+F12 at the frame counter.
### Steam doesn't see my files or my second drive
That is on purpose: games can't open your files. For games on another drive, open App permissions in Settings, choose Steam and allow that drive.
### Steam doesn't install
It is a download of about 2 GB and needs 8 GB of free space. If it stopped, open Steam again.
## VMware and VirtualBox
### "Not enough physical memory"
VMware can also say "The paging file is too small" or "Failed to allocate main memory". The machine asks for more memory than Windows can give. Open the machine's settings, choose Memory, and set 8192 MB, or 4096 MB on a computer with 8 GB. Then close large programs, free some space on drive C, and start it again.
### "VERR_DISK_FULL", or an import that stays at 100 %
The drive is full. Free 40 GB or use another drive, then try again.
### VirtualBox says that this machine or disk already exists
This copy is in the list already. Remove the old one first. To have two, clone the first one.
### VirtualBox can't open the machine
You need version 7.1.4 or newer. Update VirtualBox, then try again.
### Valcon is slow in the machine
- Give it 4 processors, and 4 GB of memory or more.
- Turn on Intel VT-x or AMD-V in the computer's firmware settings.
- In VMware, try both ways: Accelerate 3D graphics on and off, under Display. With it on, some computers show a lag while typing.
- Close other virtual machines.
### The screen doesn't fit the window
In VMware, it follows the size of the window. In VirtualBox, choose the size in Settings, Screen.
### A USB device is not there
It belongs to Windows first. Hand it over in the machine's menu, as for the camera.
### QEMU says that it can't access KVM
Add your user to the group `kvm`, then log out and in again: `sudo usermod -aG kvm $USER`
## Installing
### The installer doesn't show my disk
Some computers hide it behind a setting called RAID, Intel RST or VMD. In the firmware settings, that would be AHCI. If Windows is on it, don't change it without a guide for your computer, because Windows may not start afterwards.
### "Windows was not shut down completely"
Start Windows, hold Shift and choose Shut down. If it says that the disk has errors, let Windows check it first: `chkdsk C: /f` in its administrator window, then restart Windows.
### Windows asks for a recovery key
That can happen once after you install Valcon beside it. The key is at `aka.ms/myrecoverykey`, in your Microsoft account. Look it up before you install.
### The computer starts Windows only
Open the computer's firmware settings, and put Valcon at the top of the start order.
### The clock in Windows or Valcon is wrong
Valcon keeps the clock as Windows does. If one of them is still wrong, turn on the time from the internet in both.
## Ask us
Open an issue on GitHub. Say what you did, what you expected and what you saw. These help
- Copy these details in Settings, About Valcon, or the output of `valcon-info`.
- Make a report in Settings, About Valcon. Read the file before you send it.
- The last errors: `sudo journalctl -b -p err | tail -50`
- A photo or a screenshot.
Issues are public. Take out names of clients, addresses, networks and passwords first. Don't write about a weakness in Valcon there: report it.
