## Can a game or Steam read my private files?
Keywords: is it safe, steam safe, spy, games see my files, access documents, photos, privacy, malware in a game, virus, sandbox, hacked, client files, webcam, microphone
In the normal Steam on your desktop: no. Steam and its games run in a sandbox and can't open your files or the drives that you plug in. They can still use the network, the microphone and the camera, and they can watch the keys and windows of other programs that use X11.
A game that you add yourself as a file, under **Games** in Settings, is not in that sandbox. It can open your files like any program that you start. Add only files that you trust.

## Steam doesn't start since I allowed my home folder
Keywords: steam won't open, steam not starting, steam stopped right after it started, steam broken, permission, app permissions, home folder, all my files, launch problem, steam wont launch, fix steam
Take that permission back. Steam refuses to start while it may open your whole home folder.
- Open Settings, **Security**, **App permissions**.
- Press **Change** beside Steam, then **Remove** beside the home folder. **Reset** is not the same: it gives Steam what its maker asked for, also other drives.
- Open Steam again.
For games on another drive, use **Another folder** and choose only the folder of the games.

## How do I uninstall Steam, and are my saves lost?
Keywords: remove steam, delete steam, get rid of steam, uninstall, saves, savegames, save files, progress lost, cloud saves, steam cloud, delete all games, free space, clean up
**Saves that are not in Steam's cloud are lost**, and the games are deleted too. What you bought stays in your Steam account. Check the cloud first.
- Open Gaming, scroll to **Remove Steam** and press **Remove**.
- Games in Steam folders on other drives stay. The question names those folders, and you can delete them yourself.
To remove only one game, do it in Steam.
In a terminal, `valcon-gaming steam --remove` removes Steam at once, without a question.

## Remove the separate account for games
Keywords: delete gaming account, uninstall gaming mode, get rid of gaming user, remove gaming, heroic uninstall, delete games, keep games, saves, undo add gaming, remove epic, second user
You choose if the games stay. In your own account, open Gaming, press **Open** beside **A separate account for games**, then **Remove gaming**.
- With **Delete the games and saves too** off, they stay on the disk and come back when you add gaming again.
- With it on, everything in that account is deleted for good.
In a terminal: `sudo valcon-gaming remove` keeps the games, `sudo valcon-gaming remove --delete-games` deletes them. The Steam on your own desktop is a different one and stays.

## Do I need the separate account for games?
Keywords: gaming account, gaming mode, second user, why another account, separate login, what is gaming, epic, gog, heroic, battlenet, difference, steam twice, download games again
Not for Steam: that runs on your own desktop. You need the account for Epic, GOG and Amazon games, Battle.net, GeForce NOW and Fortnite's Linux beta, or to keep games further away from your work.
- To add it, open Gaming, press **Open** beside **A separate account for games**, then **Add gaming**, and choose a password of its own.
- Its Steam is separate from the one on your desktop, so games there are downloaded again.

## How do I get into the gaming account and back?
Keywords: switch user, change account, log in as gaming, gaming login, go back to my desktop, leave gaming mode, log out, exit, return to work, stuck in gaming, where is my desktop
Open **Gaming mode** in the applications menu. Your screen locks and the login screen opens. Log in there as `gaming`, with the password that you chose for it. Gaming then opens over the whole screen.
To go back, press **Log out** at the top of that window, and unlock your own desktop. Don't just switch away: until you log out, Steam keeps running, and games there can use the microphone and the camera.
Never type your work password in the gaming account. Valcon doesn't ask for it there.

## Where is the Epic Games launcher?
Keywords: epic games, epic launcher, epic store, install epic, gog galaxy, gog, amazon games, prime gaming, heroic, free games, my epic library, egs
Epic's own launcher isn't used on Valcon. Heroic opens your games from Epic, GOG and Amazon, and it runs in the separate account for games.
- Open Gaming, press **Open** beside **A separate account for games**, and **Add gaming**.
- Log in as `gaming`, choose **Epic, GOG and Amazon games**, then **Get Heroic**. It is a 1.6 GB download.
- Sign in to your store in Heroic.
Heroic only sees its own folder `~/Games/Heroic` and other drives, not `Downloads`. No game from these stores has been played on Valcon yet.

## How do I install Battle.net, World of Warcraft or Diablo?
Keywords: battle.net, battlenet, blizzard, wow, world of warcraft, diablo, overwatch, ea app, origin, ubisoft connect, uplay, launcher, install launcher, windows launcher
In the separate account for games: open Gaming, press **Open** beside **A separate account for games**, and **Add gaming**. Log in as `gaming`, then:
- Choose **Windows games from files, and Battle.net**, and press **Get it** (0.8 GB).
- Choose **Add a game**, then **Get Battle.net, for World of Warcraft and Diablo**.
- For the EA app or Ubisoft Connect, download the installer from its maker and choose it under **Add a game**.
The installers were tried. Signing in and playing were not.

## Can I play Valorant, League of Legends, GTA Online or FC?
Keywords: valorant, league of legends, lol, riot, vanguard, gta, gta v, gta 6, gta online, fifa, ea fc, roblox, does it work, fix, linux not supported, kernel anti-cheat, faceit
No. On Valcon's list, their makers refuse Linux online: Valorant, League of Legends, Grand Theft Auto V, EA SPORTS FC and Roblox. FACEIT's own program is for Windows only. No setting changes that, and tricks get accounts banned. What you play alone in such a game may still work.
What you can do: play it in Windows if this computer has one, or see if GeForce NOW has the game. For any other game, press **Look up** beside **Does my game run?** in Gaming. This can change with every update of a game.

## Can I get banned for playing on Linux?
Keywords: ban, banned, account banned, vac ban, anticheat ban, is it allowed, risk, cheat, lose my account, proton ban, safe to play online, kicked, easy anti-cheat, battleye
Valcon can't promise anything about bans, because each game's maker decides. It never hides from an anti-cheat and changes nothing in a game. Tricks that pretend to be Windows can cost you the account, so leave them.
Before you play online, press **Look up** beside **Does my game run?** in Gaming, and type the game's name. It shows if the game runs, which anti-cheat it has, and what players say about it. The list comes from players and can be late.

## What does my computer need for Fortnite on Linux?
Keywords: fortnite, fortnite linux, fortnite beta, epic anticheat, secure boot, tpm, iommu, vt-d, fortnite nvidia, doesn't qualify, strict anti-cheat, requirements, bios
Secure Boot, TPM 2.0 and IOMMU (VT-d or AMD-Vi) must be on in the BIOS, and NVIDIA's driver must not be installed: Epic refuses it, and no setting changes that. Players report that the processor needs AVX-512, too.
To check, add the separate account for games first. Then, in your own account, open Gaming, press **Open** beside that account, then **Fortnite and Call of Duty**, **Fortnite's beta for Linux**. If all is met, **Restart for them** prepares the next start. Fortnite itself was never started on Valcon. With an NVIDIA card, use GeForce NOW.

## Restart into Windows for one game
Keywords: dual boot, boot windows, switch to windows, start windows, reboot to windows, next start, call of duty, warzone, battlefield, play in windows, go back to valcon, bootnext
Save your work first, because the computer restarts. This needs Windows beside Valcon on the same computer, and UEFI.
- Open Gaming in your own account, and press **Open** beside **A separate account for games**.
- Choose **Fortnite and Call of Duty**, then **Restart into Windows**.
Or type `sudo valcon-gaming windows` and restart. Only the next start is Windows. After that, the computer starts as usual. If the button isn't there, Valcon found no Windows that this computer can start.

## What do I need for GeForce NOW?
Keywords: geforce now, gfn, cloud gaming, stream games, play without graphics card, nvidia cloud, internet speed, free plan, weak pc, old laptop, game streaming, subscription
A real graphics card that decodes video with Vulkan, such as a GeForce 10 or newer, and 25 Mbit/s for 1080p at 60 frames a second. It doesn't open in a virtual machine. Games that cost money you buy as usual, and not every country has a free plan.
It is in the separate account for games: log in as `gaming`, choose **Fortnite and Call of Duty**, then **Get GeForce NOW** (1.1 GB). It wasn't tested with a real card or an account yet. NVIDIA itself supports the app on Ubuntu.

## Do I have to turn off Secure Boot for NVIDIA's driver?
Keywords: secure boot, disable secure boot, bios, uefi, nvidia, mok, blue screen, enroll mok, perform mok management, code, password asked at boot, driver not loading, signed driver
No, leave it on. You approve the driver once, with a code of 8 digits.
- **Graphics** shows the code after it installed the driver. Take a photo: the next screens don't show it.
- Restart. At the blue screen, press any key.
- Choose **Enroll MOK**, **Continue**, **Yes**, and type the code. Then choose **Reboot**.
Missed it or lost the code? `sudo valcon-graphics approve` makes a new one, then restart. That blue screen is normal, not a crash.

## Should I download the driver from nvidia.com or AMD?
Keywords: nvidia website, driver download, geforce experience, nvidia app, run file, exe driver, amd adrenalin, radeon software, install driver, driver booster, directx, game ready driver, device manager
No. Drivers for Windows don't work here. Open **Graphics** from the applications menu instead. It names your card and offers **Get NVIDIA's driver** if your card needs it.
- NVIDIA GTX 750 and newer: get the driver there. It needs 4 GB of free space, and a restart.
- AMD and Intel: nothing to install, the driver is part of Valcon.
- Older NVIDIA cards: only the free driver, which is slow in games.
You don't need GeForce Experience, AMD Adrenalin, DirectX or a driver finder.

## How do I update my graphics driver?
Keywords: update driver, new nvidia driver, latest driver, driver version, mesa update, driver out of date, game needs newer driver, upgrade gpu driver, 580, amd driver update, which driver am i using, what driver, current driver, check driver, nouveau or nvidia, am i on nvidia
It is updated together with your other updates: Settings, **Security**, **Updates**. There is no separate updater.
- NVIDIA GTX 16, RTX 20 and newer: updates come from NVIDIA with the others.
- NVIDIA GTX 750 to GTX 1080: this driver has no updates of its own. A newer one comes only with an update of Valcon.
- AMD and Intel: the newest free drivers arrive with the automatic updates.
**Graphics** and `valcon-graphics status` show what your card uses now. Restart after a new driver.

## How do I remove NVIDIA's driver?
Keywords: uninstall nvidia driver, get rid of nvidia, black screen after driver, ddu, go back to nouveau, free driver, broken driver, driver crash, sold my card, change to amd
Open **Graphics**, press **Remove** under NVIDIA's driver, then **Remove** again, and restart. In a terminal: `sudo valcon-graphics remove nvidia`, or `nvidia-580` for a GTX 750 to GTX 1080. Valcon goes back to the free driver, and games get slower. Your files and games stay.
If the screen is black: restart, tap F4 until the start menu shows, choose **Valcon OS (if the screen stays black)**, and remove the driver from there.

## My graphics card is loud or hot: limit its power
Keywords: gpu hot, fan noise, loud fans, quiet, cooler, power limit, watt, tdp, undervolt, temperature, overheating, card noise, msi afterburner, fan curve, overclock, coil whine
Open Settings, **Power**, **Power and battery**, and choose a lower value at **Graphics card power**, such as one that begins with **Cooler**. The card gets cooler and quieter, and games a little slower. **Standard** is the maker's own value. Valcon sets your choice again after each restart.
If the row is missing, your card doesn't allow it. That is so for Intel's cards, many laptops, and NVIDIA cards without NVIDIA's own driver. It was only tried with pretended cards.
For fan curves there is LACT in Matjon, but a wrong curve can overheat a card. MSI Afterburner is for Windows.

## The frame counter doesn't show in my game
Keywords: show fps, fps counter, frame counter missing, right shift f12, mangohud not working, overlay, frames per second, fps display, limit doesn't work, hide fps
It works only in games that run in Steam or in the gaming account, and only if they draw with Vulkan. Windows games through Proton with Direct3D 8 to 12 do. In GeForce NOW and in games that you added as a file, there is none.
- Press `Right Shift` + `F12` in the game. The left Shift key does nothing.
- Or turn on **Frame counter** in Settings, **System**, **Games**.
- To leave it out of one game, set the launch option `MANGOHUD=0 %command%` in Steam.

## Why is the frame limit 141 and not 144?
Keywords: fps cap, capped fps, 141 fps, 144hz, 165hz, 237, gsync, freesync, vrr, three frames less, input lag, unlock fps, remove fps limit, vsync, best fps limit
That is on purpose. If your monitor has variable refresh (FreeSync, G-Sync Compatible), it can wait for each frame only below its top speed. A game that reaches it answers later. So the highest limit offered is three frames less: 141 for 144 Hz, 162 for 165 Hz.
No limit is set until you choose one. To remove it, choose **None** at **Frame limit** in Gaming, or in Settings, **System**, **Games**. It works at once, also in a running Steam game.

## My monitor flickers in games
Keywords: screen flicker, flickering, brightness flicker, blinking, freesync, gsync, vrr, adaptive sync, variable refresh rate off, black flashes, since i started a game, tearing
Turn off variable refresh. Valcon switches it on with the first game for monitors that can do it, and some flicker with it.
- Open Settings, **Desktop and screen**, **Screen**, and turn on **Advanced settings**.
- Set **Variable refresh rate** to **Off**, and press **Keep** within 15 seconds.
It stays off, also with the next game. If a laptop's own screen flickers outside of games, turn off **Let the screen rest while nothing moves** on the same page, if it is there, and restart.

## Game mode doesn't start, or starts with the wrong program
Keywords: game mode, gamemode, game not detected, add a game, not a game, wrong app detected, video player, turn off game mode message, popup, performance mode, full power, battery, my game is missing
You can correct both in Settings, **System**, **Games**.
- Not noticed: choose it at **An app that you have**, or add the file that starts it at **A file**. A game that is in no menu and stays in a small window isn't noticed by itself.
- Wrong program: press **Not a game** beside it.
- Only the message bothers you: turn off **Say when it starts**.
Steam games are found by themselves. On battery, game mode doesn't switch to full power, so plug the laptop in.

## Connect an Xbox, PlayStation or Switch controller
Keywords: xbox controller, ps5, ps4, dualsense, dualshock, switch pro, joycon, gamepad, bluetooth controller, pair, pairing, wireless, connect controller, xbox adapter, dongle, switch 2
With a cable, plug it in: most work at once. Over Bluetooth, open Settings, **Network**, **Bluetooth**, and put it in pairing mode:
- Xbox: hold the small button at the top until the light blinks fast.
- PlayStation: hold Create or Share, and the PS button.
- Nintendo Switch: hold the small button at the top or between the rails.
The Xbox wireless adapter has no driver here. Switch 2 controllers don't work in most games. Turn off security mode first. No real controller was tried yet.

## Is my controller broken? Test buttons and stick drift
Keywords: test controller, stick drift, drift, joystick test, gamepad tester, joy.cpl, button not working, vibration, rumble, calibrate, controller battery, dead zone, wheel, flight stick
Open Settings, **Devices**, **Controllers**, and press its buttons. The drawing lights up what you press and moves with the sticks. If a stick moves there without your hand on it, it drifts. **Vibrate** tests the motors, and the battery stands beside the name.
If a Bluetooth controller is connected but sends nothing, remove it from Bluetooth and add it again. An Xbox controller may need newer software first: update it on an Xbox, or on Windows with the Xbox Accessories app. A cable works meanwhile.

## The controller works in the desktop but not in a Steam game
Keywords: steam input, controller not detected in game, remap buttons, gyro, touchpad, back buttons, controller layout, controller settings, wrong buttons, steam controller, motion
Turn off Steam Input for that game: in Steam, right-click the game, **Properties**, **Controller**.
If you want to change buttons in Steam, or use motion and touchpads, turn on **Steam's own controller settings** in Settings, **Devices**, **Controllers**, and start Steam again. Know the price: while it is on, every program that you run, also a game, can type and click in your other windows. That is why it is off at first. Most games don't need it.

## Change DPI or turn off mouse acceleration
Keywords: dpi, mouse sensitivity, polling rate, 1000hz, hz, mouse acceleration, enhance pointer precision, raw input, aim, gaming mouse, logitech, razer, g hub, synapse, mouse too fast, mouse lag, laggy mouse, mouse feels slow, input lag, mouse delay, sluggish mouse
Open Settings, **Devices**, **Mouse and touchpad**.
- Acceleration off: turn on **Advanced settings**, then **Same speed however fast you move**.
- **Sensitivity** (DPI) and **Reports per second** appear under **Kept in the mouse**, if Valcon knows your mouse. The mouse remembers them. More reports use more battery.
You don't need G HUB or Synapse for that. If the rows are missing, move the mouse to wake it, or it isn't supported. No real gaming mouse was tried yet.

## Record a game, stream it, or save clips
Keywords: record gameplay, screen recording, obs, twitch, youtube, stream, clip, shadowplay, game bar, medal, nvidia highlights, capture, video of game, instant replay, last 30 seconds
For a quick video, press `Meta+Shift+R` and draw around the area. The screenshot tool Spectacle also records a window or the whole screen. Videos go to the folder `Screencasts` in your videos.
For streaming, scenes and your own voice, get OBS Studio from Matjon. ShadowPlay and the Xbox Game Bar don't exist here. Searching the store for "shadowplay" shows GPU Screen Recorder and OBS Studio.
Before you share or stream a whole screen, close client work.

## Friends hear my keyboard or an echo in voice chat
Keywords: discord, voice chat, background noise, echo, noise suppression, krisp, rtx voice, nvidia broadcast, mic, microphone quality, teamspeak, party chat, fan noise, headset, typing sounds
Open Settings, **Sound**, and turn on **Clear voice** under **Input**. It takes noise and echo out of the microphone, for every call, game and recording. Nothing is installed, and your voice doesn't leave the computer for it. It replaces RTX Voice or Krisp, but was never tried with a real voice.
On the same page, look that the right **Microphone** is chosen. An echo mostly comes from speakers, so a headset helps too. Discord is in Matjon.

## A game is frozen and I can't get out
Keywords: game froze, frozen, stuck, hang, crash, not responding, black screen in game, close game, kill game, alt f4, task manager, ctrl alt del, full screen, exit game
Press `Meta+Shift+Q` (the Windows key, Shift and Q) and confirm. It ends the game and leaves Steam open. What you didn't save in the game is lost.
- If the mouse pointer still doesn't move after a minute, the graphics driver hangs. Hold the power button. That is the last way, because unsaved work in all programs is lost.
- If a message says that memory ran out, close other programs before you play again.
There is no Ctrl+Alt+Del window as in Windows. `Meta+Esc` opens Task Monitor, which shows and ends programs.

## My backup is huge because of games
Keywords: backup too big, backup full, backup slow, exclude games, steam in backup, save games backup, backup saves, leave out folder, external disk full, game saves, backup gaming account, back up my saves, save my progress, savegames, where saves are kept, copy my saves
Nuskon copies your home folder, and Steam's games lie in it. Leave them out: open Nuskon, press **Leave out a folder**, and choose this one. Its name begins with a dot, so it may be hidden: type the path.
`~/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common`
Don't leave out all of Steam: the saves of many Windows games lie beside it, in `compatdata`. Steam can download the games again.
The separate gaming account is **not** in your backup, with its saves. For these, look if the game saves in its store's cloud.

## I have a game as an .exe file. How do I play it?
Keywords: exe game, setup.exe, install windows game, non-steam game, game from disc, gog installer, downloaded game, play exe, wine, proton, controller not working in exe, msi, itch
Open Matjon, **Hub**, and choose the file or the game's folder. Valcon opens it with Proton or Wine, gets what is missing, and puts it under Games in the Start menu. Controllers work.
Large games may run better in Steam: **Games**, then **Add a Non-Steam Game**. The file must lie where Steam may look, because Steam can't see your files.
The separate account for games can run them too: **Windows games from files, and Battle.net**, **Add a game**, **Choose a file**. Each game gets a small Windows of its own in `~/Games`. **Remove it** deletes that, with the saves.
Open only games from a source that you trust.

## Blender renders on the processor and is slow
Keywords: blender, blender gpu, cycles, render slow, cuda, optix, hip, rocm, gpu not detected in blender, 3d, install blender, rendering, graphics card blender
Blender needs the right part for your card. Open **Graphics** from the applications menu and look at the facts at the bottom.
- NVIDIA GTX 750 and newer: get NVIDIA's driver there, and restart.
- AMD RX 5000 and newer: get **AMD's runtime** there (230 MB), and restart.
- Intel, and older AMD or NVIDIA cards: final renders use the processor. Valcon has no part that changes it.
Get Blender in **Graphics** too. Debian's own version can't render on the card. Valcon's chooses the card at its first start. Not tried with a real card yet.

## How do I get Unity, Unreal Engine or Godot?
Keywords: unity, unity hub, unity editor, unreal, unreal engine, ue5, epic, godot, game engine, make games, game development, install unity, install unreal, gamedev, uproject
Open **Game Engines** from the applications menu, or search the name in Matjon.
- Unity: **Get Unity Hub**, from Unity's own package source. In the Hub you sign in, accept Unity's terms and add an editor.
- Unreal Engine: Epic Games gives it as a zip file after you sign in on unrealengine.com/linux. Download it into Downloads, then press **Add Unreal Engine**. You need about three times the zip file's size free.
- Godot: in Matjon. Volunteers package it on Flathub, not Godot's makers. It is for GDScript.
- Blender: in **Graphics**.
None of them was tried with a real graphics card yet.

## Unreal Engine is slow, crashes or ignores clicks
Keywords: unreal slow, unreal crash, shader compile, unreal wayland, unreal clicks, lumen, nanite, vram, unreal memory, unreal open files
- Start it from the applications menu. Valcon then raises the limit of open files, uses the faster graphics card of a laptop, and runs it through Xwayland, because Epic says that its editor is unusable on Wayland itself.
- It needs a real graphics card with its maker's driver: open **Graphics** first. In VMware and VirtualBox it doesn't run usefully.
- Epic recommends 32 GB of memory and 8 GB on the card. With 6 GB on the card, such as an RTX 2060, large scenes can run out: lower the quality in the viewport, or turn Lumen and Nanite off in the project.
- The first start compiles shaders for many minutes.

## Unity is slow, crashes or looks wrong
Keywords: unity slow, unity crash, pipe error, too many open files, unity scaling, blurry unity, vulkan unity, unity code editor, unity vscode
- Start Unity Hub from the applications menu. Valcon then raises the limit of open files, which large projects need, and uses the faster graphics card of a laptop.
- It needs a real graphics card with its maker's driver: open **Graphics** first.
- Unity supports its editor on Ubuntu only. At screen scales other than 100 % or 200 % it can look wrong. If drawing is slow, try Vulkan in the project's player settings.
- Unity can't find its code editor: install Visual Studio Code from Microsoft's own package, with Microsoft's Unity extension.

## Godot: export, Blender files and my own code editor
Keywords: godot export, export templates, godot blender, blend import, godot vscode, godot external editor, godot android, godot c#, godot mono, godot wayland
- Export: **Editor**, **Manage Export Templates**, go online, install. They are not in the app.
- Blender files: get Blender in **Graphics**, then in Godot **Editor Settings**, **FileSystem**, **Import**, **Blender** set `~/.local/share/valcon-graphics/blender` with your home folder written out.
- Your own editor: Exec Path `flatpak-spawn`, Exec Flags `--host code --reuse-window {project} --goto {file}:{line}:{col}`.
- On a laptop with two cards, the Compatibility renderer may use the slow one. Right-click Godot in the menu, edit the entry, and tick the dedicated graphics card.

## How do I install Steam?
Keywords: install steam, get steam, add steam, set up steam, download steam, first time steam, steam setup, where is steam, play games, steam missing
Choose **Steam** in the applications menu. The first time, **Gaming** opens and gets it with one click; after that Steam opens like any other app. It is a download of about 2 GB and needs 8 GB free. No part of Steam is in Valcon before you ask.
- Steam and its games run in a sandbox and can't open your files.
- For games on another drive, allow that drive under **App permissions** in Settings. Never allow your whole home folder, or Steam refuses to start.
You don't need the separate gaming account for Steam.

## Delete a game, or delete its saves
Keywords: uninstall game, delete game, remove a game, keep saves, delete save, delete savegame, erase save, start over, reset progress, wipe save, cloud saves, steam cloud
Copy the saves before you uninstall a game: only those in Steam Cloud are sure to come back. In Steam, open the game's **Properties**, **General**, and look if Steam Cloud keeps them. Then right-click the game, **Manage**, **Uninstall**. What you bought stays yours.
**Deleting a save erases your progress in that game, with no undo.** Do it in the game's own menu. If Steam Cloud brings the old save back, turn the cloud off for that game first.
Valcon has no button for either.

## My controller works in Steam but not in other launchers
Keywords: controller not working heroic, gamepad epic, controller outside steam, non steam game controller, battlenet controller, controller only in steam, joystick launcher, pad other games
Steam brings its own controller support, so a pad that works there may do nothing in Heroic, Battle.net or a game you added as a file. Common controllers also work system-wide, over a cable or Bluetooth.
If one is ignored outside Steam, add that game to Steam with **Games**, **Add a Non-Steam Game**, and start it from there, so Steam drives the controller.
Turning on **Steam's own controller settings** in Settings, **Devices**, **Controllers** also helps, but then any program can type and click in your other windows.

## Move my Steam library to another drive
Keywords: move steam library, another drive, second disk, install games on ssd, steam storage, add drive, change install location, external drive games, move games, library folder
First allow that drive for Steam, or Steam can't see it: open **App permissions** in Settings, choose **Steam**, and allow the drive. Never allow your whole home folder, because Steam then refuses to start.
Then in Steam open **Settings**, **Storage**, use the drive menu, and **Add Drive**, picking a folder on it. To move a game you already have, open its **Properties**, **Installed Files**, **Move install folder**.
New downloads can then go to either drive.

## Stream games from this PC to my TV
Keywords: steam remote play, stream to tv, steam link, play on tv, cast game, remote play, stream gameplay to television, couch, second screen, phone stream
Steam Remote Play streams a game to the Steam Link app on your TV, phone or another computer on the same network. Valcon's firewall blocks the ports it needs, so open them first: Settings, **Security**, **Protection**, with the advanced settings on, and open UDP 27031 to 27036 and TCP 27036.
Then sign in to the same Steam account on both, and choose the game on the TV.
This was not tested on Valcon. For streaming to Twitch or a file, use OBS Studio instead.

## Shader compiling takes forever at the start of a game
Keywords: shaders compiling, compiling shaders, processing vulkan shaders, slow first launch, stutter new game, shader cache, long loading first time, building shaders, dxvk cache
That is normal and happens once. A game or Steam builds each shader the first time it is needed and then keeps it on the disk, so later starts are smooth. The first minutes of a new game are always rougher while this runs.
Valcon gives the driver a 10 GB store for finished shaders, where Debian's default is 1 GB, so they are kept and not built again. Let Steam finish its shader pre-caching before you play, and don't clear the cache.
A faster processor or graphics card shortens it; nothing else does.

## A game runs on the wrong GPU on my laptop
Keywords: wrong gpu, integrated graphics, discrete gpu, prime, optimus, hybrid graphics, dri_prime, game on intel not nvidia, nvidia offload, laptop two cards, igpu, render offload
On a laptop with two cards, Valcon already starts Steam, Heroic, Blender and the games from Matjon's hub on the discrete card, as long as both drivers are installed. Open **Graphics** to check the card has its driver.
If one game still uses the wrong card, force it with a launch option in Steam (right-click the game, **Properties**): for NVIDIA, `__NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia %command%`; for AMD or Intel, `DRI_PRIME=1 %command%`.
Valcon has no button to pick the card by hand.

## Clear the shader cache without deleting my games
Keywords: clear shader cache, delete shader cache, reset shaders, corrupt shaders, shadercache, free space shaders, rebuild shaders, stutter after update, broken shaders
Deleting the shader cache loses only the compiled shaders, never your games or saves. A game stutters once while it builds them again, then runs as before.
Valcon has no button for it. Each Steam game keeps its own `shadercache` folder under `steamapps`, so you can delete just that game's folder. Delete nothing beside it: `common` holds the games, and `compatdata` can hold their saves.
In Steam, **Settings**, **Downloads** has **Clear Download Cache** for Steam's own cache.

## Can I use FSR or DLSS to get more frames?
Keywords: fsr, dlss, fidelityfx, upscaling, more fps, frame generation, nvidia dlss, amd fsr, xess, upscaler, boost fps, performance mode game
These are settings inside each game, not a switch in Valcon. Turn on FSR, DLSS or XeSS in the game's own graphics options.
- FSR works on any graphics card.
- DLSS needs an NVIDIA RTX card with NVIDIA's driver installed from **Graphics**.
- XeSS runs best on an Intel Arc card.
Valcon has no system-wide upscaler, and its frame limit only caps frames, it does not add any. A game that offers none of these can't be made to use one here.

## RGB keyboard or mouse lights in games
Keywords: rgb, led lights, keyboard lights, mouse lights, razer, corsair, logitech, steelseries, icue, synapse, mystic light, openrgb, gaming gear colors, lighting
Valcon has no built-in lighting control, but OpenRGB from Matjon sets the colours of many keyboards, mice and headsets. On the mouse and keyboard pages in Settings, **Devices**, a **Lights** row has a **Show app** button that opens it in the store.
OpenRGB reaches gear connected over USB. The lights of memory modules and most mainboards need more and may not work. There is no iCUE, Synapse or Mystic Light here; the store points those names to OpenRGB too.

## Which graphics card and driver do I have?
Keywords: what gpu do i have, which driver am i using, check driver, driver version, nouveau or nvidia, am i on nvidia, show graphics card, current driver
Open **Graphics** from the applications menu: it names your card and its driver. In a terminal, `valcon-graphics status` shows the same.

## Heroic doesn't find a game that is in Downloads
Keywords: heroic game not available, import game, folder in downloads, heroic cant see folder, game files heroic, move game, epic game already downloaded
Heroic runs in a sandbox and doesn't see Downloads. Move the game's folder to `~/Games/Heroic`, or to a drive under `/mnt`, `/media` or `/run/media`, and import it from there.

## Which Proton does Valcon use for games from files?
Keywords: ge-proton, umu, proton version exe, same proton as steam, valve proton, what runs my windows games, glorious eggroll, wine version for games
GE-Proton, for Windows games from files in the separate account for games. Valcon names one version of it, and the window offers "Get the newer version of what runs them" when there is a newer one. Steam uses Valve's own Proton, so the two are not the same.
