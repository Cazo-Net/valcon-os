# Settings
## Find your way
Press Meta+X for the quick panel: Wi-Fi, VPN, flight mode, night light, do not disturb, volume and brightness. Meta+Shift+X opens Settings with everything else.
- Search first. Type what you want to change, such as "font" or "sleep". The search also finds advanced settings.
- Some settings are hidden until you turn on Advanced settings at the bottom left. The tables below name them separately.
- It asks for your password before it changes something for the whole computer.
- Every page has a name. `valcon-settings sound` in a terminal opens it.
Some rows show only when your computer has the part, such as a battery or a touchpad.
## Home
### Overview
`valcon-settings overview`. The state of the network, firewall, updates, battery and disk, switches for Wi-Fi, Bluetooth, night light and do not disturb, and the theme, volume and brightness.
## Desktop and screen
### Desktop
`valcon-settings look`
- Colors, wallpaper, terminal and lock screen: One click on a theme changes them together
- Animations: Short movements when things open
- Snap windows side by side: New windows fill the free space
- Hide the bar: It appears when the mouse reaches the edge
- Large text: Makes everything easier to read
- Place of the bar: Bottom, left or right
- Performance mode: Fewer effects and less work in the background, for slower computers
- Windows and workspaces: Gaps, the number of workspaces, and how windows are arranged
- Terminal: Colors, font, transparency and prompt
Advanced: speed of animations, wallpaper, colors, fonts, icons, pointer, look of the controls and panels, window frames, effects, loading screen, global themes, login screen.
### Screen
`valcon-settings screen`
- Use this screen, main screen: One group for each display. The main one shows the bar
- Resolution, size of everything: Choose a larger size when letters are too small
- Refresh rate, variable refresh rate: Higher is smoother. Variable means that the screen waits for each picture of a game
- Brightness: For laptops, and for displays that allow it
- Night light, warmth, start and end: Warmer colors in the evening
- Graphics and 3D: Opens Graphics for cards and drivers
- Let the screen rest while nothing moves: Saves battery, on computers that can do it. Turn it off if the picture freezes or flickers
Advanced: rotation, arranging several displays, HDR, night light by location, color profiles, touch screen gestures, older programs that look blurred.
## Network
### Internet
`valcon-settings wifi`
- Wi-Fi: The networks in range. Click one to join it
- Flight mode: Turns off Wi-Fi, Bluetooth and mobile data
- Cable: The state of the cable connection
- VPN of a company or university: Cisco AnyConnect, GlobalProtect, FortiClient, Ivanti, F5, IKEv2, L2TP, or a file
- Share, beside the network in use: A code that phones read to join it
- Live traffic: Which programs use the network, and how much
- VPN: Opens Privacy
- Sign in to a network: Opens the page of a hotel, train or café
- No internet?: Fix it looks for the cause, repairs it, and tells you what it was
- Slow internet?: Test says which part is slow, in about 15 seconds. It downloads up to 100 MB
Advanced: hidden network, saved networks, addresses and a fixed one, limited data plan, connect by itself, random hardware address, DNS servers, private name lookups, notice sign-in pages, IPv6, hotspot, proxy, a cable that wants a user name, connection timeouts, web search keywords.
### Bluetooth
`valcon-settings bluetooth`
- Bluetooth: On or off
- New device: Put the device in pairing mode first, then choose it
- Bluetooth does not work?: Fix it looks for the cause
Advanced: visible to others, all Bluetooth options.
### Phone
`valcon-settings phone`. Turn on the phone link, and choose the networks where it may run. More about it.
## Sound
### Sound
`valcon-settings sound`
- Speakers, volume, mute: Which device plays, and how loud
- Test the speakers: Plays a sound
- Microphone, its volume, mute: Which one listens, and how loud
- Volume of each program: Shows while a program plays
- Notification sounds: On or off
- No sound?: Fix it looks for the cause
Advanced: mode of the device (stereo, surround, headset), more than 100 %, a click when the volume changes, channels and balance.
### Notifications
`valcon-settings notifications`
- Do not disturb: Nothing pops up until you turn it off
- How long they stay: 3, 5, 10 or 20 seconds
Advanced: quiet while you share the screen, place on the screen, unimportant ones, urgent ones during do not disturb, and each program by itself.
## Power
### Power and battery
`valcon-settings power`
- Battery: Charge, and the time that is left
- Power mode: Save power, balanced or full power
- Turn off the screen after: Minutes without use
- Sleep after: Minutes without use. Scans and games keep the computer awake
Advanced: dim the screen, what the lid and the power button do, hibernate, charge limit, what opens again after a restart.
### Energy use
`valcon-settings energy`. How much power the computer uses now, the health of the battery, the temperature, and which programs use the most. A virtual machine can't measure power.
## Security
### Safety check
`valcon-settings safety`. What protects this computer and what is missing, on one page: disk encryption, Secure Boot, firewall, updates, screen lock, processor and security mode. A button leads to what you can change.
Lock the start menu. A switch here asks for your account password, then shows a code of 12 digits once. After that, only changing a start entry or the boot command line asks for the code — the name is `1`, the password is the code with no spaces. Starting normally, starting the older Linux and going back to an earlier system need no code. If you lose the code, turn the lock off and on again for a new one. It does not stop someone who starts the computer from a USB stick.
### Protection
`valcon-settings security`
- Security mode: Every protection at once
- Privacy: VPN, private browser, and blocking what goes beside the VPN
- Firewall: On from the start. It refuses connections from outside
- Lock the screen after: Minutes without use
Advanced: open a port, password after sleep, recent files, clipboard after a restart, every firewall rule, look of the lock screen, what the desktop remembers, reports to KDE, file search index, background services.
### App permissions
`valcon-settings permissions`. What each app from Flathub can reach, with a switch for each: internet, files, devices, sound. Reset gives back what its maker asked for.
### Updates
`valcon-settings updates`
- Updates: What is new, and a button to install it
- Go back: Beside each earlier update: undo it
- Restart needed: Shows when an update waits for a restart
- Install security updates by themselves: Fixes for known holes arrive within a day. Nothing restarts by itself
Advanced: keep today's state, as a point that you can go back to.
### Timeline
`valcon-settings timeline`. What changed on this computer in the last 30 days.
### Users
`valcon-settings users`
- Change accounts: Add a person, or change a name, picture or password
- Fingerprint: Shows when there is a reader
- Lock the screen now: The same as Meta+L
Advanced: login screen and automatic login, programs that open again after login.
## Devices
### Keyboard
`valcon-settings keyboard`
- Add a layout: Type the first letters of a language
- Switch layouts with: The keys that change between them
- Repeat speed: How fast a held key repeats
- Valcon's shortcuts: See and change them
Advanced: delay before a key repeats, Num Lock at login, what Caps Lock does, every shortcut, on-screen keyboard.
### Mouse and touchpad
`valcon-settings mouse`
- Pointer speed and size
- Natural scrolling: The page follows your fingers
- Use the touchpad, tap to click
- Sensitivity, reports and lights: For gaming mice that keep them in the mouse
Advanced: no acceleration, left-handed, ignore the touchpad while typing or when a mouse is connected, shake to find the pointer, mouse buttons, gestures, drawing tablets.
### Controllers and more
The latest version adds these
- Controllers. `valcon-settings controllers` shows each controller, and lets you try its sticks and buttons.
- Steam's own controller settings. Off at first. On, Steam can change what buttons do, and use motion and touchpads. Every program of yours can then type and click in other windows, so turn it on only if a game needs it.
- Razer mice. Sensitivity, reports and battery of 67 models.
- Chinese, Japanese, Korean and Vietnamese. One choice under Keyboard installs what typing needs. Ctrl+Space changes between it and the usual letters.
- Power of the graphics card. Under Power, a limit for cooler and quieter, where the card allows it.
- Clear voice. Takes noise and echo out of your microphone, in calls, games and recordings.
### Printers and scanners
`valcon-settings printers`
- Add a printer: USB printers set themselves up when you plug them in
- Look for printers on the network: While it is on, other devices can see this computer's name
- Scan a page: Opens the scanner program
Advanced: options and queue of each printer.
### Storage
`valcon-settings storage`. How full each disk is, and what the trash holds, with a button to empty it.
Look for damaged data reads the whole disk and names damaged files. In home folders it finds only what can't be read any more. Valcon does this by itself once a month, while the computer is plugged in. It needs an installed Valcon.
Advanced: small previews, downloaded update files, partitions and formatting, health of the disks, what happens when a disk is connected, Thunderbolt.
## System
### About Valcon
`valcon-settings about`. The version, the kernel, the processor, memory and graphics card, and the name of this computer. Copy these details puts them on the clipboard for someone who helps you.
Make a report writes the crashes and errors of the last seven days into one text file, without names, addresses and clients. Nothing is sent.
Check this computer's parts shows what works with Valcon and what doesn't. It changes and sends nothing.
### Apps
`valcon-settings apps`
- Browser, email, files, texts, pictures, PDF, video, music, terminal: Which app opens them
- Start with the desktop: Which programs open after the login
Advanced: edit the Start menu, every file type, own scripts at the start, what the Start menu searches, spelling, folders for downloads and documents.
### Games
`valcon-settings games`
- Game mode: Starts and ends with each game: full power, the screen stays on, and backups wait
- Say when it starts: A small message that goes away by itself
- Frame limit, frame counter: For games in Steam. The limits fit your monitors. Right Shift+F12 shows and hides the counter
- Your games: The games that Valcon found. You can add an app or a file yourself
- Does my game run?: Looks up the anti-cheat of a game that you play online
Steam, the account just for games and the graphics driver open from here too.
### Time and language
`valcon-settings language`
- Time zone: Type a city
- Set the clock from the internet: On from the start
- Clock in the bar: 12 hours, 24 hours, or as usual in your language
- Language: It changes at the next login. Valcon's own apps speak English only
Advanced: show seconds, set the clock by hand, formats for numbers, money and paper.
### Accessibility
`valcon-settings accessibility`
- Text size: For all programs
- Magnifier: Meta++ zooms in, Meta+- zooms out. It needs 3D graphics
- Screen reader: Reads out what is on the screen. Meta+Alt+S turns it off again
- Color filter: For people who mix up colors
- Less movement: Turns animations off
- Flash the screen instead of a beep
Advanced: press shortcut keys one after another, ignore short or repeated presses, move the pointer with the number pad.
### All settings
`valcon-settings everything`. Every settings page that KDE Plasma has, from A to Z. Changes there count here too, and the other way round.
## Customize
Meta+C opens it. It shows each choice as a small picture of your desktop. `valcon-customize terminal` opens one of its pages: `themes`, `wallpapers`, `windows`, `bar`, `terminal`, `shortcuts`, `startup`, `performance` or `more`. Its commands are in the look.
