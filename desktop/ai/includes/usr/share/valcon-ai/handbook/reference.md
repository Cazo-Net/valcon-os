# Keys, folders and more
## All shortcuts
Meta is the Windows key. Meta+/ shows this list on your computer, with a search, and lets you change every one.
### Open something
- Meta: Start menu
- Meta+Space or Alt+Space: Search for anything. It also calculates: `12*7`
- Meta+Return or Ctrl+Alt+T: Terminal
- Meta+E: Files
- Meta+B: Browser
- Meta+C: Customize
- Meta+X: Quick panel
- Meta+Shift+X: Settings
- Meta+/: All shortcuts
### Security work
- Meta+R: Recon
- Meta+N: Vault
- Meta+I: Inspector
- Meta+A: Hakyon
- Meta+S or Meta+Shift+S: Screenshot of an area
- Print: Screenshot of the whole screen
- Meta+Print: Screenshot of the active window
- Meta+Shift+R: Record an area of the screen
- Meta+V: Everything you copied lately
- Meta+Esc: Monitor
- Meta+L: Lock the screen
### Windows
- Alt+Tab or Meta+Tab: Switch between windows
- Meta+W: See all windows
- Meta+Q or Alt+F4: Close the window
- Meta+Shift+Q: Close a frozen app
- Meta+Ctrl+Esc: Close the window that you click, without a question
- Meta+F: Full screen
- Meta+D: Show the desktop
- Meta+← or Meta+→: Fill the left or right half
- Meta+Alt and an arrow: Go to the window on that side
- Meta+T: Put windows side by side, or stop
- Meta+Shift+F: Let this window float, or put it back
- Meta+\: Arrange the windows in another way
- Meta+Shift and an arrow: Move the window to that side
### Workspaces and look
- Meta+1 to Meta+4: Go to a workspace
- Meta+Ctrl+1 to Meta+Ctrl+4: Send the window there
- Meta+Shift+C: Next theme
- Meta++ and Meta+-: Magnifier, with 3D graphics
### In the terminal
- Ctrl+Shift+T: New tab
- Ctrl+Shift+W: Close the tab or the part
- Shift+← and Shift+→: Previous and next tab
- Alt+S: Split it in the direction that fits
- Alt+Shift+S: Split it, with the new part below
- Ctrl+Shift and an arrow: Go to the part on that side
- Ctrl+Shift+E: Enlarge a part, or back
- Ctrl+Shift+C, Ctrl+Shift+V: Copy, paste
- Ctrl+Shift+F: Find
- Ctrl++, Ctrl+-: Larger, smaller
- Ctrl+Shift+K: Clear
## Keys in Valcon's apps
### Files
- Space: Look into the file, without opening it.
- Ctrl+F: Search
- Ctrl+L: Type an address, such as `sftp://server/folder`
- Ctrl+T, Ctrl+W, Ctrl+Shift+T: New tab, close it, open it again
- Alt+←, Alt+→, Alt+↑: Back, forward, the folder above
- Alt+Shift+Home: This computer
- F2, Delete, Ctrl+Z: Rename, move to the trash, undo
- F3: Two folders side by side
- Shift+F5, Shift+F6: Copy or move to the other side
- F4, Shift+F4: Terminal below, or in a window of its own
- Ctrl+Shift+C: Copy the path
- Ctrl+1, Ctrl+2, Ctrl+H: As pictures, as a list, show hidden files
- F9, F11, F10: Places, details, the menu
### Editor
- Ctrl+P: Find a file of the folder by some letters. `:12` goes to line 12
- Ctrl+Shift+F: Search in all files of the folder
- Ctrl+F, Ctrl+H, F3: Search, replace, the next hit
- Ctrl+N, Ctrl+O, Ctrl+Alt+O: New text, open a file, open a folder
- Ctrl+S, Ctrl+Shift+S: Save, save as
- Ctrl+W, Ctrl+Shift+T: Close the text, open it again
- Ctrl+Tab: The next text
- Ctrl+/: Turn lines into comments, and back
- Ctrl+\, F6: Two texts side by side, go to the other one
- F4, F9, F10: Terminal, the files on the left, the menu
### Monitor
- Ctrl+1 to Ctrl+5: Overview, traffic, programs, connections, processor
- Ctrl+F: Search
- Ctrl+R, Ctrl+S, Ctrl+H: On the traffic page: record, save a table, history
- Delete: End the selected program
- Esc: Clear the search
### Store
- Any letter, Ctrl+K: Search
- Enter: Open the first app, then install it
- Ctrl+1 to Ctrl+5: Discover, Create, Develop, Work, Updates
- Esc, Alt+←: Back
### Vault
- Ctrl+N: New entry
- Ctrl+O: Add files
- Ctrl+F: Search
- Ctrl+L: Lock
### Camera
- Space: Take a photo, or start and stop a video
### Games
- Right-Shift+F12: Show or hide the frame counter
## The start menu
Tap F4 from the moment you switch the computer on, on some laptops together with Fn. From a stick, M in place of F4 shows Valcon's messages while it starts.
### From a stick or the image
- Start Valcon OS: The usual start
- Install Valcon OS: Start, and open the installer
- Login screen: Start to the login screen
- Start messages: Show what happens, to see where a start stops
- Keep nothing: Start without the files that you keep on the stick
- If the screen stays black: Leave out the drivers of the graphics card
- Firmware settings, Power off: Open the computer's own settings, or turn it off
- Older Linux: Start with Linux 6.12, when the newest one doesn't run on a computer
### On a disk
On a computer with another system, this menu shows for 10 seconds at every start.
- Valcon OS: The usual start
- Valcon OS with the older Linux: Start with Linux 6.12
- If the screen stays black: Leave out the drivers of the graphics card
- Undo an update: Choose an earlier system
- Advanced options: Choose a Linux by its version, also with start messages, to see where a start stops
- For games with strict anti-cheat: Shows after you set it up in Gaming
- Another system: Windows, if it is on the same computer
### Options for one start
Highlight an entry and press E. Go to the end of the line that starts with `linux`, add a space and the option, and press Ctrl+X. It counts for this start only.
- `valcon.security=off`: Pause security mode, when it locks you out
- `valcon.nowelcome`: Don't open the tour
- `valcon.nosetup`: Skip the questions at the start from a stick
- `valcon.theme=NAME`: Colors of the start
## Where things are
`~` is your home folder. Folders that begin with a dot are hidden: Ctrl+H in Darjon shows them.
- `~/engagements/NAME`: A client: the approved scope, the log, findings, screenshots and reports
- `~/Vaults`: The encrypted vaults
- `~/Pictures/Screenshots`: Your screenshots
- `~/Pictures/Camera`, `~/Videos/Camera`: Photos and videos from the camera
- `~/Downloads/Private browsing`: Downloads from the private browser
- `~/Games`: Windows games from files, in the gaming account
- `~/client`: The client's records, inside a workspace of Client mode
- `~/.config/valcon-ai/config.toml`: Settings of the assistant
- `~/.local/share/valcon-ai/models`: Models that you downloaded
- `~/.local/share/valcon-inspector`: The malware database. Delete the folder to remove it
- `~/.local/share/wallpapers`: Your own wallpapers
- `~/.config/MangoHud/MangoHud.conf`: Frame limit and counter for games
- `/usr/share/seclists`: Word lists
- `/usr/share/nuclei-templates`: The checks for Nuclei
- `/etc/environment`: Settings for every program, one `NAME=value` in each line. They count from the next login
- The disk for backups: One folder, `Valcon Backup`
### The scope file
`~/engagements/NAME/scope.toml` says what a client approved. Recon, the assistant and the network scanner read it before each step. Recon writes it when you start. To change it later, edit the file. For a bug bounty, you can also open the program in Recon again, which brings in its present scope. After a change by hand, `/scope` in the assistant's chat reads it again.
## Programs that come with it
Beside Valcon's own apps and the security tools
- Firefox: Browser, with bookmarks to this documentation
- Konsole: The terminal
- Okular: PDF and other documents
- Gwenview: Pictures
- Haruna: Videos and music
- Spectacle: Screenshots and recordings
- Ark: ZIP, RAR and other archives
- KCalc: Calculator
- Skanpage: Scanner
- KDE Partition Manager: Disks and partitions
- Info Center: Every part of the computer, in full
- Chromium: Only for the pictures of Gowitness. Use Firefox to browse
- In the terminal: Python, Git, nano, vi, curl, dig, traceroute, tcpdump, SSH, rsync, 7z, gdb, BorgBackup, flatpak
Office, mail, chat and other large programs are one click away in Matjon, the store.
## Sizes and limits
- Memory: 4 GB, or 8 GB with the assistant
- Disk: 12 GB or more; 20 GB is better
- USB stick: 8 GB, or 16 GB if it keeps your files
- Password for the login or the disk: Any length
- Passphrase of a stick or a vault: 12 characters or more, and hard to guess
- Undo keeps: The last 6 changes, and one for each of 4 days before
- Backup keeps: Every one of 2 days, then one for each of 14 days, 8 weeks and 24 months
- Network scanner, all ports: About 5 minutes for a device that doesn't answer
- Vault locks after: 10 minutes without use
- Network scanner: Up to 4,096 addresses in a scope
- Recon: Up to 1,024 addresses in one approved network
- Inspector: The first 128 MB of a file
