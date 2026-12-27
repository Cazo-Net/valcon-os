# The command line
## How to use the terminal
Press Meta+Return. Meta is the Windows key. Everything here also has a window, so you never need the terminal. It is faster when you know what you want.
- Tab completes commands, folders and files. `doc` and Tab finds `Documents`.
- Up brings back earlier commands. Ctrl+R searches them.
- Ctrl+C stops a program that is running. Ctrl+D closes the terminal.
- Copy and paste with Ctrl+Shift+C and Ctrl+Shift+V.
- `sudo` in front of a command runs it as administrator. It asks for your own password, and shows nothing while you type it.
- Help: nearly every command explains itself with `--help`. `man ls` opens the manual of `ls`, and Q closes it.
In these examples, words in capitals such as `NAME` or `FILE` stand for your own. Put quotes around names with spaces: `"my file.txt"`.
## Valcon's own commands
### One command for everything
`valcon` alone lists all that it can do. It runs as you, and says so before one step needs an administrator. Tab completes the words. It came with the update of 25 December 2026.
- `valcon status`: Updates, free space, the firewall, and what needs you.
- `valcon update`: Install all updates.
- `valcon undo`: What you can go back to. `valcon undo back` goes back.
- `valcon install gimp`: Install an app. `remove` takes it away, and `find` looks for one in the store.
- `valcon security on`: Turn on security mode. `valcon privacy` is for VPN and Tor.
- `valcon open FILE`: Open a file or a program the right way.
- `valcon admin`: A terminal as administrator. Administrator Terminal in the Start menu is the same.
- `valcon install powershell`: Add Microsoft's PowerShell, if you know it from Windows. Nothing in Valcon needs it.
- `valcon help WORD`: More about one of them.
Most words start one of the programs below: `valcon undo` starts `valcon-undo`.
### The system
- `valcon-info`: The version, the kernel and the memory in use.
- `valcon-settings`: Open Settings. `valcon-settings wifi` opens one page. All page names.
- `valcon-monitor`: See what is running. `--traffic` opens the live traffic, `--memory` the programs that use the most memory.
- `valcon-welcome`: See the tour of the first login again.
- `valcon-rescue desktop`: Restart the bar. Your apps stay open.
- `valcon-rescue close PID`: End a program with everything it started. The number is in Task Monitor.
- `valcon-quiet COMMAND`: Run something heavy, and let backups and indexing wait until it ends.
- `install-valcon`: Install Valcon on a disk. Only when it runs from a stick or the image.
### Undo and storage
- `valcon-undo list`: What you can go back to.
- `sudo valcon-undo back`: Go back to before the last change, at the next restart. Add a number from the list for another one.
- `sudo valcon-undo cancel`: Don't go back after all.
- `sudo valcon-undo save "before my test"`: Keep the system as it is now.
- `sudo valcon-undo delete 3`: Remove one entry.
- `sudo valcon-undo allow`: Let updates that you undid install again.
- `valcon-storage status`: Whether this USB stick keeps your files.
- `sudo valcon-storage create`: Set that up. Also `change-passphrase`, `repair` and `delete`. The last one deletes your files on the stick.
- `valcon-disk-image FILE.iso`: Open an image like a disk that was plugged in. It can only be read.
### Security and privacy
- `valcon-security info`: What security mode changes, and what stops working.
- `sudo valcon-security on`: Turn it on. `off` puts everything back.
- `sudo valcon-security check`: Which parts are really on.
- `sudo valcon-security skip usb`: Leave one part out: `firewall`, `usb`, `lock`, `services`, `kernel` or `browser`. `use usb` brings it back.
- `sudo valcon-security allow-usb 1-2`: Allow a blocked USB device until it is unplugged. `check` shows its number.
- `valcon-privacy status`: Whether your traffic really goes through the VPN.
- `valcon-privacy import FILE.conf`: Add a WireGuard or OpenVPN file. It doesn't connect yet.
- `valcon-privacy on`: Connect. Add a name if you have more than one. `list` shows them, and `remove NAME` removes one.
- `valcon-privacy block on`: Let nothing out beside the VPN.
- `valcon-privacy address`: Your own address in the VPN, for example for a listener.
- `valcon-privacy off`: Disconnect, and end the block.
- `valcon-privacy names quad9`: Look up names encrypted, at Quad9 or `cloudflare`. `off` ends it.
- `valcon-privacy signin`: Open the page of a hotel, train or café network.
- `valcon-privacy browse`: Open the private browser over Tor.
- `valcon-sandbox FILE`: Open a file or an address in a throwaway computer.
### Client work
- `valcon-recon`: Open Nazron. Add a client's folder name to open that client. `--bounty` starts a bug bounty.
- `valcon-client NAME`: Open the sealed workspace of a client.
- `valcon-netscan`: See the devices on a network that you may scan.
- `valcon-vault`: Open the encrypted notes.
- `valcon-inspect FILE`: Print a report on a suspicious file. `--html` or `--json` in front of the file gives another form.
- `valcon-inspect --update-database`: Get the newest names of known malware. `--database` shows how old yours is.
- `valcon-inspect --self-test`: Check that the closed space for hostile files works on this computer.
- `valcon-tools`: List the security tools. How to use them.
- `valcon-tools test`: Check that each tool works, against this computer only.
### The assistant
- `valcon-ai ask "why is my disk full?"`: One question, one answer.
- `valcon-ai`: Start a chat in the terminal. `valcon-ai window` opens the window.
- `valcon-ai new NAME`: Make a client's folder. It asks what the client approved.
- `valcon-ai chat NAME`: Chat inside a client's folder.
- `valcon-ai effort high`: How hard it works: `low`, `medium` or `high`.
- `valcon-ai model list`: The models. `get`, `use` and `remove` with a name, and `add FILE.gguf` for one of your own.
- `valcon-ai look theme light`: Change the look without asking the model. `valcon-ai undo` takes it back.
- `valcon-ai settings`: Every setting with its meaning. `valcon-ai set free_memory 30` changes one.
- model: Which model answers: standard
- effort: How hard it works on an answer: medium
- free_memory: Minutes without a question until it frees the memory. 0 keeps the model loaded: 10
- context: Length of a conversation, 4096 to 262144. More needs more memory: 12288
- threads: Processor cores. 0 uses all: 0
- rate_limit: The most requests a second in a scan: 50
- tool_timeout: Minutes until a command is stopped: 60
- name: What it calls itself: Hakyon
In a chat, these words begin with a slash
- /open NAME, /new NAME: Work in a client's folder, or make one
- /scope: Show what is approved, and read it again after a change
- /runs, /findings: The commands that ran, and the findings
- /report: Write a draft report
- /effort, /model, /settings, /set: Change how it works
- /clear: Forget this conversation
- /help, /quit: Help, and leave
### The look
- `valcon-desktop theme forest`: Change the theme: `plume`, `dark`, `light`, `arctic`, `forest`, `violet`, `crimson`, or `next`.
- `valcon-desktop wallpaper feathers`: Change the picture. Without a name, it lists them. A file of your own works too.
- `valcon-desktop accent '#22CC88'`: The color of buttons and selections. `theme` follows the theme again.
- `valcon-desktop tiling off`: Stop putting windows side by side. `on` starts it again.
- `valcon-desktop gaps 12`: The space between those windows, in pixels.
- `valcon-desktop workspaces 6`: How many workspaces there are.
- `valcon-desktop dock left`: Where the bar is: `bottom`, `left` or `right`.
- `valcon-desktop dock-hiding autohide`: When the bar hides: `none`, `autohide`, or `dodgewindows` below a window of full size.
- `valcon-desktop sound off`: No sound when the desktop opens.
- `valcon-desktop splash off`: No falcon while the desktop opens.
- `valcon-desktop performance on`: Fewer effects, for an older computer.
- `valcon-desktop shortcuts`: Print the shortcuts.
- `valcon-desktop reset`: Everything back to how Valcon came.
### The terminal itself
- `valcon-terminal`: Every setting with its value.
- `valcon-terminal font-size 15`: Change one. `default` in place of the number undoes it.
- `valcon-terminal keys new-tab Ctrl+T`: Change one of its keys.
- `valcon-terminal reset`: Everything back.
- colors, background, text, accent: The colors: From the theme
- font, font-size: The letters: JetBrains Mono, 11.25
- line-spacing, margin: Space between lines, and around the text: 5, 18
- opacity, blur: How solid the background is, and what is behind it: 100, off
- cursor, cursor-blink: Shape of the cursor, and whether it blinks: block, off
- prompt: `valcon`, or `classic` for the usual user@computer: valcon
- run-times: How long each command took: on
- greeting: The falcon in a new terminal: on
- tab-bar, tab-position, split-titles, scroll-bar: What is around the text: always, top, auto, hidden
- history: Lines that it keeps, or `unlimited`: 1000
### Apps, graphics and games
- `valcon-files FOLDER`: Open a folder. `--select FILE` shows a file in its folder.
- `valcon-editor FILE:12`: Open a text at line 12. `--wait` returns when you close it, for programs such as Git.
- `valcon-store --find=drawing`: Search the store. With a Windows program in place of that, it shows the matching app, and can run the file.
- `valcon-open --explain FILE`: What a file is and what would open it, without opening it.
- `valcon-backup`: Open the backup. `valcon-move` brings files from Windows, and `valcon-camera` opens the camera.
- `valcon-graphics status`: Your graphics cards and their drivers.
- `sudo valcon-graphics install nvidia`: Add a driver: `nvidia`, `nvidia-580` or `amd`. `remove` takes it away.
- `valcon-graphics install blender`: Add Blender. This one goes without `sudo`.
- `valcon-engines install unity`: Add Unity Hub from Unity. `valcon-engines install unreal` adds Unreal Engine from Epic's zip file in Downloads. `remove` takes one away, `status` shows both.
- `valcon-graphics explain`: Why the screen shows only a basic picture.
- `valcon-gaming steam`: Open Steam. `--remove` deletes it, with its games.
- `valcon-gaming info`: What the separate account for games would change.
- `sudo valcon-gaming install`: Add that account. `remove` takes it away and keeps the games. `--delete-games` deletes those too.
- `sudo valcon-gaming windows`: Make the next restart one into Windows, if it is on the same computer.
- `sudo valcon-gaming anticheat`: Check this computer and, if it fits, make the next restart one for games with strict anti-cheat. It needs the account for games first.
### CAZO EASM
- `valcon login`: Save your key for CAZO's service.
- `valcon scan example.com --type quick`: Scan a domain from CAZO's servers. Without `--type`, it is a full scan.
- `valcon scan --resume ID`: Wait for a scan that you started earlier.
- `valcon scan example.com --json`: The results for other programs. `--yes` starts without a question.
## Files and folders
- `pwd`: In which folder am I?
- `ls -lah`: What is in it, with sizes and hidden files.
- `cd Documents`: Go into a folder. `cd ..` goes up, and `cd` alone goes home.
- `mkdir -p work/pictures`: Make a folder, and those above it.
- `cp -r FOLDER COPY`: Copy a folder. For one file, leave out `-r`.
- `mv OLD NEW`: Move or rename.
- `rm FILE`: Delete a file. This does not go to the trash. `rm -r FOLDER` deletes a folder with all that is in it, so read the name twice.
- `less FILE`: Read a long text. / searches, Q closes.
- `nano FILE`: Change a text. Ctrl+O saves, Ctrl+X closes.
- `tail -f FILE`: Watch new lines arrive.
- `find ~ -iname "*.pdf"`: Find files by name in your home folder.
- `grep -rin "WORD" FOLDER`: Find a word in all files of a folder.
- `file FILE`: What a file really is.
- `sha256sum FILE`: The fingerprint of a file.
- `chmod +x FILE`: Allow a file to run as a program. Then start it with `./FILE`.
### Pack and unpack
- `7z a pack.zip FOLDER`: Make a ZIP file.
- `7z x FILE.zip`: Unpack ZIP, 7z and many others. `unar FILE.rar` is for RAR.
- `7z a -p -mhe=on safe.7z FOLDER`: Pack with a password. It asks for it, and hides the names too.
- `tar -czf pack.tar.gz FOLDER`: Pack for Linux. `tar -xzf pack.tar.gz` unpacks.
## Software
Programs from the store and these commands are the same packages.
- `sudo apt update`: Look for new versions.
- `sudo apt upgrade`: Install them.
- `apt search WORD`: Find a program. `apt show NAME` tells more about it.
- `sudo apt install NAME/trixie-backports`: Add the newer version from Debian's backports. With `-t trixie-backports` you get Debian 13's version in Valcon.
- `sudo apt install NAME`: Add it. This also works with a file: `sudo apt install ./file.deb`.
- `sudo apt remove NAME`: Remove it. `purge` also removes its settings for the whole computer.
- `sudo apt autoremove`: Remove what nothing needs any more.
- `apt list --upgradable`: What an upgrade would bring.
- `flatpak list --app`: Your apps from Flathub. `flatpak update` updates them.
- `dpkg -S /usr/bin/NAME`: Which package a file comes from.
### Python and Git
- `python3 FILE.py`: Run a Python program.
- `sudo apt install python3-venv python3-pip`: Get what you need for packages from PyPI. It is not included.
- `python3 -m venv env && . env/bin/activate`: Make a separate place for them, and go into it. Then `pip install NAME` works.
- `git clone ADDRESS`: Get a project.
- `git config --global core.editor "valcon-editor --wait"`: Write commit messages in Kalmon.
## Network
- `ip -br a`: Your own addresses.
- `nmcli device wifi list`: Wi-Fi networks in range.
- `nmcli --ask device wifi connect "NAME"`: Join one. It asks for the password.
- `nmcli connection show`: The networks that this computer knows.
- `ping -c 4 debian.org`: Is the internet there?
- `dig +short example.com`: Which address does a name have?
- `traceroute example.com`: Which way does the traffic take?
- `sudo tcpdump -i any -n port 53`: Watch traffic, here the lookups of names. Ctrl+C ends it.
- `curl -I https://example.com`: What does a web server answer?
- `curl -LO ADDRESS`: Download a file.
- `ss -tulpn`: Which programs wait for connections. With `sudo`, also those of the system.
- `ssh USER@SERVER`: Log in to a server. `ssh-keygen -t ed25519` makes a key for it, and `ssh-copy-id USER@SERVER` puts it there.
- `scp FILE USER@SERVER:`: Copy a file to a server. `rsync -avP FOLDER USER@SERVER:` copies a folder, and goes on after a break.
- `python3 -m http.server 8000`: Offer the current folder to other computers. It needs an open port, see below.
### The firewall
It refuses every connection from outside. Settings, Security, Protection has the same as a window.
- `sudo firewall-cmd --list-all`: What is open.
- `sudo firewall-cmd --add-port=8000/tcp`: Open a port until the next restart.
- `sudo firewall-cmd --remove-port=8000/tcp`: Close it again.
- `sudo firewall-cmd --permanent --add-port=8000/tcp`: Open it for good, from the next `sudo firewall-cmd --reload` on.
## The computer
- `free -h`: Memory. Look at "available".
- `df -h`: How full the disks are. `du -h --max-depth=1 | sort -h` shows which folders are big.
- `lsblk -f`: Disks and partitions.
- `top`: The busiest programs. Q closes it.
- `pkill NAME`: End a program by its name. `pkill -9 NAME` ends it if it doesn't react.
- `lscpu`: The processor. `lspci -k` shows the cards with their drivers, and `lsusb` what is on USB.
- `sudo smartctl -a /dev/sda`: The health of a disk. NVMe disks are called `/dev/nvme0`.
- `sudo fwupdmgr get-updates`: Newer firmware for this computer. `update` installs it.
- `timedatectl`: Time and time zone.
- `kscreen-doctor -o`: Displays, with their sizes and speeds.
- `wpctl status`: Speakers and microphones. `wpctl set-volume @DEFAULT_AUDIO_SINK@ 50%` sets the volume.
- `bluetoothctl devices`: Bluetooth devices that it knows.
- `loginctl lock-session`: Lock the screen.
- `passwd`: Change your password. The passphrase of the disk is another one.
- `systemctl poweroff`: Turn the computer off. Also `reboot` and `suspend`.
### Services
A service is a program that works in the background.
- `systemctl --failed`: What did not start.
- `systemctl status NAME`: How one is doing.
- `sudo systemctl restart NAME`: Start it again.
- `sudo systemctl disable --now NAME`: Stop it, also in the future. `enable --now` is the opposite.
- NetworkManager: Networks, Wi-Fi and VPN
- bluetooth: Bluetooth
- cups: Printing
- firewalld: The firewall
- pipewire, wireplumber: Sound. They run for you alone, so write `systemctl --user` without `sudo`
- sddm: The login screen. Restarting it closes everything that is open
### Logs
- `sudo journalctl -b -p err`: Errors since the start.
- `sudo journalctl -b -1 -e`: The end of the time before, for example before a crash.
- `sudo journalctl -u NetworkManager -b`: One service.
- `sudo journalctl -f`: Watch as it happens.
- `sudo dmesg --level=err,warn`: What the kernel complains about, such as a disk.
A log can hold names of networks, clients and people. Read it before you send it to anyone.
## What is not there at first
Some commands that other systems bring are left out to keep Valcon small. `sudo apt install NAME` adds them.
- htop: Like `top`, with colors. Task Monitor shows more
- tmux, screen: Several terminals in one, also on a server
- jq: Read JSON
- wget: Downloads. `curl -LO` does the same
- whois, mtr-tiny: Questions about networks
- netcat-openbsd: The command `nc`
- gcc, g++: Write programs in C. `sudo apt install build-essential` brings both
- vim: The full editor. The small `vi` is there
