# Gaming

Steam opens on Valcon like any other app: choose **Steam** in the applications menu. The first
time, **Gaming** opens and gets it with one click. There is also an optional gaming mode, an
account of its own for games. The image contains no part of Steam.

## Steam on your own desktop

- Valcon installs [Flathub's package of Steam](https://github.com/flathub/com.valvesoftware.Steam) for
  this user only, without an administrator's password. The community makes that package, not Valve. It downloads
  Steam itself from Valve. Together that is a download of about 2 GB, takes 6 GB and needs 8 GB free. The games come on top.
- Steam and its games run in Flatpak's sandbox. They see neither your files nor your running
  programs. Flathub's package may also open other drives and your music and pictures. Valcon takes that
  away. To keep games on another drive, allow that drive under **App permissions** in Settings, and open Steam again.
  Never allow your whole home folder there: Flathub's package then refuses to start Steam. In November 2026, Steam's new 64-bit client
  [refused every folder on another drive](https://github.com/flathub/com.valvesoftware.Steam/issues/1592). Valve repaired it
  in the test version of 19 November.
- **Game mode** starts with each game and ends with it: full power, the screen stays on, and file
  indexing and backups wait. Nothing asks and no window opens: a small message says so for two seconds.
- **Variable refresh** (FreeSync, G-Sync Compatible) is switched on for full-screen programs with the first game, once for each
  port that such a monitor is on, and stays on. Some screens flicker with it: switch it off under **Screen** in Settings.
- **Frame limit** offers what fits your monitors. With variable refresh, the highest limit is three frames below the
  monitor's speed. A game that reaches that speed has to wait for the monitor, and [answers
  later](https://www.blurbusters.com/gsync/gsync101-input-lag-tests-and-settings/5/). No limit is set until you choose one.
- If your graphics card needs another driver for games, Gaming has a button for it.
- **Remove Steam** in the same window deletes it, its games and what only it needed, also after a download
  that was cut short. Games on other drives stay, and the window names their folders.
- Steam keeps itself up to date. Valcon looks for a new version of the sandbox each time Steam opens.

### How Valcon notices a game

All of this can be changed under **System**, **Games** in Settings: game mode, its message, the frame limit and the frame
counter. The page also lists all games with a **Play** button, and adds others: an app that is installed, or a file.

- **Games in Steam.** Steam starts each game through a helper of its own, which Valcon looks for every second while no
  game runs, and every three seconds during one.
- **All other programs.** The window manager knows every new window at once ([games.cpp](../desktops/kde/games/games.cpp)).
  It passes on only windows that fill the screen, and apps that are games in the menu or in the user's list, so other
  programs cost nothing. Then [check.py](includes/usr/lib/valcon-gaming/check.py) decides: the user's own choice comes
  first, then the menu's category. A program without a menu entry counts as a game if it fills the screen and uses what
  games are made with, such as Unity, SDL or Steam's library, or if it is a Windows program.
- **Games from Matjon's hub.** What starts them has found out what they are, so game mode comes also with one that stays in a window. It ends when
  all that was started with the game has ended. **Not a game** holds for these too, also when one fills the screen.
- **Mistakes** are corrected with **Not a game** in the list, or by choosing the app under **Add a game**. A game that is in
  no menu and stays in a small window is not noticed by itself.
- A game that was added as a file runs like any other program, so it can open the user's files. The frame limit works only in games
  that run in Steam or in the gaming mode, because only those bring MangoHud.

The sandbox leaves this open:

- **The network.** A game reaches whatever this computer can, also a client's network over a connected VPN.
- **The microphone, cameras and other devices** that belong to whoever is at the screen.
- **Other programs that use X11.** Steam needs X11, where a program can watch the keys and windows of
  the others. Programs that use Wayland, as Valcon's own do, are safe from that.

### What Valcon sets for games

These two are on for everyone from the start of the computer, so they also help games in Steam on your own desktop, in Heroic, and other Windows programs.

- **`ntsync`**, a part of Linux 7.3 that Debian makes and signs. With it the threads of a Windows game wait for each other as in Windows.
  Valve's [Proton 11](https://github.com/ValveSoftware/wine/blob/proton_11.0/server/inproc_sync.c) and GE-Proton use it
  by themselves when it is there. Every program on the computer can open it. Debian's Linux 6.12 doesn't have it, and
  starts as usual. `PROTON_NO_NTSYNC=1 %command%` as a launch option in Steam leaves it out for one game.
- **No brake for split locks.** Some games, such as [God of War](https://github.com/doitsujin/dxvk/issues/2938), use memory in a way that newer
  processors report to Linux. Linux then [holds the game back on purpose](https://lwn.net/Articles/911219/), so that
  one program can't slow down the others. Valcon turns that brake off
  ([`split_lock_mitigate`](https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/sysctl/kernel.rst)), so a program on
  this computer could use it to make the whole computer slow. It gives no access to anything. Security mode turns the brake on again.

These two start with each login ([60-valcon-games.conf](includes/usr/lib/environment.d/60-valcon-games.conf)). They were not tried with a
real graphics card:

- **10 GB for finished shaders.** The graphics driver builds each shader of a game once and keeps it on the disk, but by default only
  1 GB for all games together. When that is full, a game stutters again while it builds the lost ones anew. Drawn
  by the processor, 150 shaders took 80 ms each the first time, 1.5 ms from the store, and 85 ms again when the store was too
  small. It is a limit, so nothing is reserved. Steam uses stores of its own for its games when it prepares their shaders.
- **The pointer on AMD cards** with variable refresh is drawn by the card again, as in newer versions of KDE.

The gaming mode keeps games further away from client work. It also has what the sandboxed Steam doesn't:
Epic, GOG, Battle.net, GeForce NOW and the start for strict anti-cheat.

## The gaming mode

Adds an account for games, with Steam and the graphics driver that games need on this computer, only when
the user asks for it: **A separate account for games** in Gaming. Games from Epic, GOG and Amazon work too, through
[Heroic](https://heroicgameslauncher.com/), and so do Windows games from files and Battle.net. The image contains no Steam, no 32-bit packages, no closed driver and
no extra package source: just this small tool, the windows and the menu entries.

    valcon-gaming info                          # what it would change, on this computer
    sudo valcon-gaming install
    sudo valcon-gaming remove                   # keep the games, and the graphics driver
    sudo valcon-gaming remove --delete-games    # delete the account and its games too
    sudo valcon-gaming remove --with-drivers    # remove the graphics driver too

## What installing changes

| Change | Why | On removal |
| --- | --- | --- |
| The graphics driver that fits the card, if Valcon's own is not enough. See [../graphics/README.md](../graphics/README.md) | Many games need a newer or faster one | Stays, or goes with `--with-drivers` |
| The `i386` architecture and Debian's 32-bit libraries | Steam is a 32-bit program | Removed, unless other software uses them |
| Debian's `contrib` section, pinned so that only `steam-installer` can come from it | Debian keeps the package there | Removed |
| Debian's `mangohud` | It limits and counts the frames of games | Removed |
| An account named `gaming`, without extra groups or administrator rights | Games are not sandboxed: a game can do anything its account can | Closed, or deleted with `--delete-games` |
| A polkit rule for that account. It may set the brightness and put the computer to sleep, and shut it down if nobody else is logged in. The rest is refused without asking for a password | Debian lets anyone at the screen change the network and open drives, and a game could read the administrator's password from a real prompt | Removed |
| A logind setting, and a line in `/etc/cron.deny` | Nothing in that account runs on after it logs out | Removed |
| A hidden menu entry in place of the one from Debian's package, and the button **Go to the gaming account** in Gaming, which locks the work desktop and then opens the login screen | The menu shows Steam once. The gaming mode is one click away in Gaming, and nobody can use the open desktop meanwhile. If the desktop does not lock, the login screen does not open | Removed |
| Home folders that other accounts could open are made private | To keep client files away from games | Stays |

The packages for Steam are a download of 135 MB and take 540 MB. Steam itself downloads 1 GB
more, takes 3.3 GB, and needs 5 GB while it unpacks. The games come on top.

## Playing

Log in as `gaming`. **Gaming** opens there by itself, over the whole screen.

- **Get Steam** downloads Steam from Valve, without any of the boxes that Debian's installer
  and Steam's updater would open. If it is stopped, it goes on from there the next time. After
  that, Steam keeps itself up to date.
- The window makes room when Steam opens, and comes back when Steam ends. So Valcon's own
  part is out of the memory while a game runs, except for a few small sleeping processes.
- While a game runs, the screen stays on and the computer does not go to sleep, also when you
  play with a controller. It runs at full power, unless it is on battery, and file indexing and
  backups wait. All of that ends with the game.
- While Steam downloads a game, the computer stays awake too, but the screen goes dark as
  usual. Steam itself [lets it go to sleep](https://github.com/ValveSoftware/steam-for-linux/issues/13803)
  in the middle.
- **Monitor** shows how many frames a second the display runs at. KDE starts every display at
  its highest speed. If yours can wait for each frame of a game (variable refresh, FreeSync,
  G-Sync Compatible), you can switch that off and on here.
- **Frame limit** and **Frame counter** work at once, also in a running game. `Right Shift` +
  `F12` shows and hides the counter. Both are the first lines of
  `~/.config/MangoHud/MangoHud.conf`; the rest of that file is yours. They work in games that
  draw with Vulkan, so in all Windows games that run through Proton with Direct3D 8 to 12. To
  leave one game alone, set `MANGOHUD=0 %command%` as its launch option in Steam.

### Epic, GOG and Amazon games

**Epic, GOG and Amazon games** in the window gets Heroic, which is free and open source. Its makers
publish it on Flathub, and Valcon installs it the way Matjon does, for the gaming account
only. It is a download of 1.6 GB and takes 3.4 GB, because it brings its own graphics libraries.

Everything above works for its games too: the frame limit, full power while a Windows game runs,
and a screen that stays on. Heroic runs in Flatpak's sandbox. Valcon looks for a new version each
time Heroic opens. With NVIDIA's driver, Heroic needs a matching part of it from Flathub. When the
driver has changed, the window offers **Get Heroic** again, and only that part is downloaded.

- A game goes on when you close Heroic's window. Valcon's own window comes back when the game has ended.
- Heroic sees its own folder `~/Games/Heroic`, and drives under `/mnt`, `/media` and `/run/media`. A game in `Downloads` or
  in another part of the home folder is "not available" to it, so move it to one of these places.
- The first start needs the internet, because Heroic then gets what runs Windows games.

### Windows games from files, and Battle.net

**Windows games from files, and Battle.net** in the window runs Windows games without Steam: the ones
you have as an installer or a folder, and Blizzard's through Battle.net, such as World of Warcraft.
**Get it** downloads 0.8 GB, checks it, and takes 2.4 GB.

- **Add a game** asks for the installer, or for the program that starts the game. Then it asks for the
  name. GE-Proton has fixes for some games, and Valcon finds them by that name. Red Dead Redemption 2, for example,
  gets two options that it needs to start.
- **Get Battle.net** downloads Blizzard's installer from Blizzard and opens it. You sign in and accept
  the terms with Blizzard.
- **The EA app and Ubisoft Connect** work the same way: download the installer from EA or Ubisoft, and choose it under
  **Add a game**. For EA's games from Epic, Heroic brings the EA app itself, and the same goes for Ubisoft Connect.
- If you stop an installer, run it again: **Install**, or **Run its installer again** when it has left some programs already.
- Each game has its own small Windows in `~/Games`, of about 300 MB. So one game can't break another, and
  **Remove it** takes all of it away, also the saves in it. Each game also has an entry in the applications menu.
- The frame limit, full power and the screen that stays on work for these games too. **Close it** ends
  a game that hangs.

- **Valcon sets three things** in each game's Windows, before the first start and again when Proton changes: its usual font is drawn like
  Arial and not like Times, Java draws text with contrast, and videos in XviD and DivX find Proton's decoder. They are `SETTINGS` in
  [proton.py](includes/usr/lib/valcon-gaming/proton.py). This adds about 7 seconds to the start, once.
- **If a part of Windows is missing** that a game needs, the window says so. Proton itself says nothing then.

- **Easy Anti-Cheat and BattlEye** need Valve's part for Linux beside Proton, if the game's maker allows Linux at all. Steam finds
  it for its own games. For games from files, Valcon looks for the anti-cheat in the game's folder, says if the part is missing, and opens
  Steam to get it, so that it comes from Valve and stays up to date. Then Valcon tells Proton where it is. If the game's maker doesn't allow
  Linux, the window says that instead. See [bridges.py](includes/usr/lib/valcon-gaming/bridges.py).
- **A bad connection doesn't hold games up.** umu and Proton look for news at every start, and with a connection that doesn't answer that took
  up to a minute. Valcon makes them give up after seconds, and lets them look for a newer container from Valve once the present one is a month old.
- **If a game could not start, the window says why**: a full disk, files of another account, a damaged Proton, container or small Windows, a VPN that
  closes the network, or graphics without Vulkan. umu itself reports success then.
- **Folders with Arabic, Chinese or other letters** get a link with a plain name in the game's own folder in `~/Games`, and the game starts through
  it. Many older games stop when they can't read the name of their folder.
- **Parts of Windows with a wrong checksum** are refused if they came over an open connection. For about 200 games, Proton gets such parts from
  their makers with winetricks, and by itself it would take them anyway. A Proton that was fetched earlier gets this guard at the next start.

This is no copy of Windows, and games are not sandboxed in it: they can do what the gaming account can.

**Why not a Proton of our own?** [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) is Valve's
Proton with more fixes, and it changes many times a week. A copy of our own would have to follow all of that to be
as good, and nothing we found shows that it would be faster. New versions also bring new mistakes. So Valcon names
one version of GE-Proton and of [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher), which starts it in
Valve's container, with their checksums. They are at the top of
[proton.py](includes/usr/lib/valcon-gaming/proton.py). Try some games before you change them. When a new Valcon names newer
ones, the window offers them, and the old one works until then. Steam keeps using Valve's own Proton.

None of this is in the image. The computer gets it from its makers when the user asks. Proton is
under a BSD license, Wine and vkd3d-proton under the LGPL, DXVK under zlib's and umu-launcher under the GPL 3. Other parts have
licenses of their own.

If a game from a file stops at once, crashes, or ends because the memory is full, the window says so. It calls nothing a crash that may be a normal end.
If a game freezes, `Meta+Shift+Q` ends it and leaves Steam open. See
[../desktops/kde/rescue/README.md](../desktops/kde/rescue/README.md).

### Which games work

Windows games run through [Proton](https://github.com/ValveSoftware/Proton), which Steam gets
and switches on by itself. [ProtonDB](https://www.protondb.com/) shows how well each one runs.

**Some online games refuse Linux**, because their makers don't allow their anti-cheat software
there. No driver or setting changes that. In December 2026 these include Battlefield 6, the
newest Call of Duty games, Apex Legends and PUBG. [GamingOnLinux](https://www.gamingonlinux.com/anticheat)
and [Are We Anti-Cheat Yet](https://areweanticheatyet.com/) keep lists.

**Does my game work?** in the window lists online shooters that run on Linux with their makers' own anti-cheat,
such as Counter-Strike 2, ARC Raiders, Marvel Rivals and HELLDIVERS 2, and opens each one's page in Steam. The list is
[shooters.py](includes/usr/lib/valcon-gaming/shooters.py). It comes from the two lists above, and nobody played these on Valcon yet.

### Does my game run?

Valcon answers that for a game by its name, or by its file: **Look up** beside **Does my game run?** in Settings under **Games** and in
Gaming, or in a terminal `valcon-gaming can-run [FILE]`. The window says which anti-cheat the game has, if it
runs, what this computer still lacks for it, and opens the ways there are to play. Games in Steam whose anti-cheat makes trouble have a note
in the list in Settings.

- **The list** has 1,096 games. It comes from [Are We Anti-Cheat Yet](https://github.com/AreWeAntiCheatYet/AreWeAntiCheatYet), which
  players keep, so it can be wrong or late. The window shows its day. `make-anticheat-list` makes it again. Nothing is asked over the network.
- **What players say about it** are their notes from the same list, such as "Works on the EVRIMA Branch". Some are years old. Notes about
  tricks that can cost the account are left out. Where players say that only the copy from Steam runs, the window doesn't lead to Epic's.
- **A file** is recognized by Steam's or Epic's note beside it, by its product name, or by its own. An anti-cheat that lies beside a game which is not on
  the list counts too: then the window says how many other games with it run. Files are only read, never started. In a folder with many
  programs, such as Downloads, the neighbors say nothing.
- **For other programs**, `valcon-gaming can-run --json FILE` prints the answer as one JSON object and ends within about a second. The
  answer is `yes`, `locked-start`, `no`, `unknown`, or `none` if there is no strict anti-cheat. `valcon-gaming can-run FILE` ends with 10 if the user
  chose **Try it anyway**.
- **The installer of an anti-cheat alone**, such as FACEIT's or Epic's, is recognized too.
- On 24 December 2026 it was tried with real files from their makers: the installers of FACEIT, Roblox and the EA app, Epic's anti-cheat service,
  and Wuthering Waves with its own programs and anti-cheat. The other tests use made-up folders with the names of real games' files. No game was started.

### Fortnite, Call of Duty and other games that refuse Linux

Valcon does not get around anti-cheat software. That breaks the games' rules and gets accounts banned.
**Fortnite and Call of Duty** in the window shows the ways that their makers allow:

**GeForce NOW** runs the game on NVIDIA's computers and shows it on yours. It has
[Fortnite](https://www.fortnite.com/mobile/geforce-now) and
[Call of Duty](https://blogs.nvidia.com/blog/geforce-now-thursday-call-of-duty-modern-warfare-4/), but not every game.

- Get it in the gaming account, under **Fortnite and Call of Duty**. The app is NVIDIA's own, for Linux, and
  comes from NVIDIA's server. It is a download of 1.1 GB and takes 2.5 GB.
- NVIDIA asks for [a graphics card that decodes video with Vulkan](https://www.nvidia.com/en-us/geforce-now/system-reqs/),
  such as a GeForce 10 or newer, and 25 Mbit/s for 1080p at 60 frames a second. It doesn't open in a virtual machine.
- Games that cost money, you buy as usual. Plans and prices [differ by country](https://www.nvidia.com/en-us/geforce-now/partners/),
  and not every country has a free one.
- NVIDIA gives the app access to nearly everything in the account, and it stands on a base
  (Freedesktop 24.08) that gets no more security updates. So Valcon offers it only in the gaming account.
- NVIDIA supports Ubuntu, and recommends X11 for its own cards. Valcon's desktop uses Wayland.

**Restart into Windows** is for a computer that has Windows beside Valcon, and for every game that runs
there, also those that no service streams. The next start is Windows, and after that the computer starts as usual. It
sets the firmware's own "next start", so nothing else about the start changes. It needs UEFI and an
administrator's password, so it is in your work account. In a terminal: `sudo valcon-gaming windows`, then restart.

**Fortnite's beta for Linux**, since December 2026, runs outside Steam. Its anti-cheat only runs on a
computer whose [whole start it can check](https://www.easy.ac/support/articles#linux-setup). In your
work account, **Fortnite's beta for Linux** says whether yours qualifies:

- Secure Boot, TPM 2.0 and IOMMU are on in the BIOS.
- No driver is signed on the computer itself, so not with NVIDIA's driver. AMD and Intel cards are fine.
- No key was added to this computer that Epic doesn't know, also none that is left over from a driver. Valcon names the first one. `mokutil --export`
  writes each of them to a file, and `sudo mokutil --delete FILE` takes one away at the next start.

Players report two more conditions, which Epic's page for Linux doesn't name: Linux 7.3 or newer, and a processor with AVX-512
(the flag `avx512f`). Where this computer lacks one, the window says so as a warning and still offers the start, because it is a report.
Valcon's usual start has Linux 7.3; its start with the older Linux 6.12 doesn't.

If all of that is so, **Restart for them** adds a start with the options that Epic asks for on
Debian, and chooses it for the next restart only. Later, it stands in the start menu as **Valcon OS
for games with strict anti-cheat**. In that start the kernel is locked, so nothing can change it,
hibernation is off, and tools that need their own kernel modules don't work. The usual start stays
as it was. In a terminal: `sudo valcon-gaming anticheat`.

**Epic's anti-cheat service** comes with that button. A game would install it itself, but that takes an administrator's
password, which the gaming account may not ask for, and Heroic's sandbox doesn't let the game out. So Valcon downloads Epic's
[own program](https://www.easy.ac/support/articles#linux-setup) from Epic and lets it install the service for the gaming account:

- It is closed source and has all rights on the computer. It waits without running, starts when a protected game connects to it, and
  ends with the game. Valcon's image contains nothing of it.
- Epic changes the file at any time, so there is no checksum to compare. Only Epic's address and its certificate say that it is genuine.
- In the start for strict anti-cheat, Valcon looks for a newer one half a minute after the computer has started, but not while a game uses it. In the usual start
  it doesn't.
- **Remove gaming** removes it, if Valcon brought it.

Then open Heroic in the gaming account. Before Fortnite can be installed, Heroic wants **Allow installation of games with broken or denied
anticheat** switched on, in its settings under [Advanced](https://heroicgameslauncher.com/fortnite-linux).

**Proof for a game studio.** A studio that blocks Linux can't tell a clean computer from one that was
prepared for cheating. `valcon-gaming proof` lets it check: the security chip (TPM) signs how the
computer was started, and [a small open checker](checker/README.md) accepts only the locked start above. No
studio uses it yet, so it opens no blocked game. It sends nothing by itself.

In a virtual machine, Windows games usually don't start at all: VMware's and VirtualBox's
graphics have no Vulkan.

### Security mode

[Security](../security/README.md) turns Bluetooth off, and keeps USB devices off that are
plugged in later. Turn it off to play with a controller. The gaming account's window says so
while it is on.

## What the gaming account does not keep apart

The window says most of this before anything is installed.

- **The network.** A game can reach whatever this computer can, including a client's network
  over a VPN that is connected.
- **Names of running programs and their options.** Linux shows them to every account.
- **Files outside home folders**, such as in `/tmp` or `/opt`, if their permissions let every
  account read them.
- **Devices that Debian gives to whoever is at the screen:** the microphone, cameras, phones,
  CDs, security keys and the switch that turns Wi-Fi off. A game that opened one of them
  keeps it until the gaming account logs out.

While Steam runs, it also listens for other computers on the local network. Valve lists UDP
27031 to 27036 and TCP 27036 for [Remote Play](https://help.steampowered.com/en/faqs/view/2EA8-4D75-DA21-31EB).
Valcon's firewall refuses those connections. To play on another device in your network, open
these ports in Settings, under **Security**, **Protection**. This was not tested.

## When something goes wrong

An install that fails is undone, with the driver. An install or a removal that is cut short,
such as by a power failure, is cleaned up by `valcon-gaming remove`. The live image refuses the
add-on, because it would lose it at shutdown.

If an administrator has set `KillUserProcesses=yes` for logind, which is off in Debian, the
add-on's `KillOnlyUsers=gaming` turns that off for the other accounts. Name them there too.

## Steam's license

Valve's [Steam Subscriber Agreement](https://store.steampowered.com/subscriber_agreement/)
grants users a personal, non-commercial license and does not let others distribute the
client without Valve's written consent. So Valcon does not ship it. Debian's
`steam-installer` package is free software with none of Valve's files in it. When the user
chooses **Get Steam**, it downloads the client from `repo.steampowered.com` and checks its
SHA-256. The user accepts Valve's terms with Valve.

## Not included

- `steam-devices`. It lets any program of the active user create virtual keyboards and mice, so a game could type into other windows.
  Who wants it anyway turns on **Steam's own controller settings** in Settings, **Controllers**. It is off at first.
  Common controllers work without it, as Linux itself knows them. What is missing until then:
  - **Steam's own controller settings**, such as other buttons or a stick as a mouse. Steam
    [makes a virtual controller](https://github.com/flathub/com.valvesoftware.Steam/wiki) for that. If a controller does nothing in a
    game, switch Steam Input off for that game: **Properties**, **Controller**.
  - Extras such as motion and touchpads that Steam reads from the controller itself.
  - Only half of the package, without the virtual devices, would be worse: Linux
    [takes its own controller away](https://github.com/torvalds/linux/blob/master/drivers/hid/hid-steam.c) when Steam opens Valve's Steam Controller directly.

## Test

On 23 December 2026, the real Steam was installed in the sandbox in a container, opened up to its sign-in window, closed
with `Meta+Shift+Q` and removed. Game mode started and ended with the program that Steam keeps above each game. Nobody signed in, so **no
game was played this way**, and no graphics card or controller was tested.

    ../tests/containers.py gaming      # installs and removes it for real, in throwaway containers
    python3 ../tests/gaming_test.py    # does it on the desktop, in QEMU, and tries what games may not do

A script stands in for Steam in the first one. Neither test signs in to Steam or runs a game.

**Windows games** was tried with the real GE-Proton in a container: getting it, an `.msi` installer, playing what it
installed, and closing a game that hangs. Small test programs drew with Direct3D 7, 9, 11 and 12 on the
processor. A whole Windows shooter, [AssaultCube](https://assault.cubers.net/), was installed
through it and played for a moment against its bots, at 20 to 50 frames a second on the processor alone. So **no big game, no sign-in and no graphics card** was tested. On 25 December 2026, the files and the kernel (7.3.4) of the image of 24 December ran in QEMU with the two settings for games: `ntsync` was loaded, and
GE-Proton's Wine said that it uses it. With Debian's 6.12 the start went on without it. No real game was measured with them.

Also on 25 December 2026, 18 free games and demos were started through it in a container, without a graphics card. They were made with Unity, Unreal 4,
Godot, GameMaker, RPG Maker, LÖVE, SDL, Irrlicht, Ogre, Java, Adventure Game Studio, .NET and Electron. Most could be played for a moment. One exited
because the processor drew too slowly, one closed at one of six starts, two have faults that Wine alone shows too, and one lacked a file of its maker's.
Unreal 5, Ren'Py, controllers and games from a store were not tried.

**The launchers** were tried on 25 December 2026 with the real ones in a container, without an account:

| Launcher | What worked | What was not tested |
|---|---|---|
| Battle.net | Installing it, also after a stop, closing it and opening it again | Signing in. Blizzard's form for it came, but without its design, which lies on a server that the test network refuses |
| Ubisoft Connect 175.4 | The same, up to the page that asks for the password. Its links open the web browser | Signing in |
| EA app 13.847 | Installing it, also after a stop, closing it and opening it again. It needs a kernel with IPv6, as Valcon's are; the test computer had none, so a small helper stood in | Its sign-in page, because the test network doesn't know EA's servers |
| Heroic 2.22.4 | A Windows game in its sandbox, the frame limit in 64-bit and 32-bit Direct3D 11, links, and closing it during a game | The stores, and its own download of Proton |

Nobody signed in, so **no game from these stores was installed or played**. Pictures came from the processor, not from a graphics card.

**The anti-cheats' parts for Linux** were tried on 25 December 2026 with the real umu-launcher, Valve's container and GE-Proton, and an empty folder in
the place of Valve's part. Windows programs then had it among the folders where they look for their libraries, also from another disk. Without
Valcon's help they didn't. The real parts need a Steam account to download, so **no game with an anti-cheat was played**.

**Epic's anti-cheat service** 0.1.7 was tried on 24 December 2026 in QEMU, with Secure Boot, a virtual TPM and IOMMU, in the locked start of Debian's 7.3.8
kernel. `valcon-gaming anticheat` got it from Epic. In the gaming account, and in a sandbox closed like Heroic's, Epic's program then said
that it is installed and that the account may use it. The service started when a program connected to it, and ended after it. Without
Valcon's help, the same account was refused. **Fortnite itself was not started**: that takes an account at Epic, a graphics card and a real computer. So it is
not known if Epic's check of the computer passes.

NVIDIA's app was installed from its server and started without signing in. It stopped there, because the
test computer has no graphics card. So signing in, streaming and its look on Wayland were not tested.
**Restart into Windows** was tried in QEMU, with a stand-in for Windows.
