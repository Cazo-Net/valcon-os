# Valcon's own apps

Desktop apps that belong together. They take their look from the desktop theme and run with
your own rights, not as root. They are in every desktop image. Two parts need more rights than
you have: the traffic counter of the monitor, which is a service of its own, and the step of the
store that installs Debian's packages, which asks for your password.

| App | Command | What it does |
| --- | --- | --- |
| Lokron | `valcon-vault` | Encrypted notes, screenshots and files, one vault for each client |
| Nuskon | `valcon-backup` | Encrypted copies of your files on a USB disk or your own server |
| Matjon | `valcon-store` | Find, install and remove apps from Debian and Flathub, and run programs for Windows and from downloaded files |
| Move from Windows | `valcon-move` | Copy your files and browser bookmarks from a Windows disk |
| Shabkon | `valcon-netscan` | The devices on a network that you may scan, and what is new on it |
| Task Monitor | `valcon-monitor` | The computer's load, its live traffic, and the running programs |
| Darjon | `valcon-files` | Your folders and files, and the disks and servers that you connect |
| Lakton | `valcon-camera` | Your webcam's picture, photos and videos |
| Kalmon | `valcon-editor` | Texts and code, with a search in all files of a folder |

## Lokron

Open **Lokron** from the launcher and make a vault with a password of at least 12
characters. It refuses a password that is easy to guess, such as a common one with a year, or
the name of the vault. An entry has a title, text and any number of files. Paste a screenshot,
or drop files on the window, to add them. Text is saved as you type.

- **If you forget the password, the contents are lost.** There is no other way in.
- Adding a file copies it. The original stays where it is, unencrypted. On SSDs and USB
  sticks, deleting it does not reliably destroy it.
- The vault locks after 10 minutes without use, with the screen, and before sleep. If text
  cannot be saved, for example because the disk is full, it stays open and tells you, so that
  you don't lose the text.
- **Delete**, where Lokron asks for the password, moves the whole vault to the trash, still locked. It needs no
  password. Until you empty the trash, you can put it back with Darjon.
- Each file's SHA-256 is recorded when it is added and compared when you save a copy. The
  activity record under **More** lists what was added, copied out and deleted.
- Vaults are folders in `~/Vaults`. Nuskon copies them safely, also while they are open. To
  copy one by hand, lock it first.
- **More > Change password** also gives the vault a new key and encrypts everything again.
  The old password then opens only copies of the vault that were made before.
- Whoever made a vault knows its key. If someone else gave you one, change its password before
  you add anything.
- `valcon-vault --folder PATH --title NAME` has the vaults in that folder and no others, for
  the workspace of one client. It refuses a folder that is a link or belongs to another user,
  and does the same if the folder above it is one.

| Key | Action |
| --- | --- |
| `Ctrl+N` | New entry |
| `Ctrl+O` | Add files |
| `Ctrl+F` | Search |
| `Ctrl+L` | Lock |

### How it is encrypted

All cryptography is [libsodium](https://doc.libsodium.org/), through Debian's `python3-nacl`.
The layout is described in `valcon_vault/store.py`.

1. A random 256-bit key encrypts the vault. It is stored locked with a key made from your
   password by Argon2id (256 MiB of memory, 3 passes), using XSalsa20-Poly1305.
2. Texts, files and the list of entries are libsodium secretstreams (XChaCha20-Poly1305).
   Each is bound to its vault and its place in it, so a changed, shortened or swapped file is
   refused, and `Check for damage` finds it.
3. Every change is written to a new file and then renamed, so a crash leaves the old version
   or the new one. The list has a spare copy from before the last change.
4. A vault from someone else is not trusted, even though its password is right. The list of
   entries must have the expected shape before anything in it is used, and links and pipes in
   the vault's folder are refused.
5. Data that the list never named is not deleted, because the folder may be only half copied.
   A damaged list, or a spare copy that is newer than the list, is kept as `index.kept-1`.

Pictures can be hostile. A pasted one is stored as it came, and pictures are decoded in a
sandbox without network or files, only when you choose **Show**.

### What it does not protect against

- Someone who controls your computer while the vault is open. The app forbids crash dumps and
  other programs of yours from reading its memory, but Python cannot promise to wipe the key
  after locking, and memory can reach an unencrypted swap area.
- Someone who puts back an older copy of the whole vault. The vault cannot tell.
- What the folder shows from outside: its name, the number of files, their sizes and dates.
- Someone who tries passwords for a long time. Lokron estimates with
  [zxcvbn](https://github.com/tsyrogit/zxcvbn-c) how many guesses a password would take, and
  asks for at least nine billion. Each guess needs 256 MiB of memory and about half a second.
- Text that you copy goes to the clipboard, where other apps can read it. It is marked as
  secret, so Plasma's clipboard history leaves it out.
- The design has not been reviewed by an outside cryptographer.

## Nuskon

Connect a USB disk, open **Nuskon**, choose the disk and a passphrase, and the first
backup starts. After that it backs up every day by itself. If the disk is not connected, the
backup starts when you connect it. Existing files on the disk stay as they are: everything goes
into one folder, `Valcon Backup`. Disks that Valcon itself runs from are not offered.

- **If you lose the passphrase, every backup is lost.** Nobody can recover it. Keep it
  somewhere other than on this computer. Choose a long one: whoever has the disk can try as many
  as they like.
- It copies your home folder. You can add folders and leave some out. Caches, the trash and apps
  from the store are never copied, but the settings and files of those apps are.
- It keeps every backup of the last 2 days, then one for each of 14 days, 8 weeks and 24 months.
- A new backup stores only what changed. Files that are written to while they are copied are
  counted, and the next backup copies them again.
- If the disk is full or unplugged too early, the backup ends at once and says so. The backups that
  are already on it stay good.
- **Restore files** shows each backup with its folders and a search. **Delete backup** there removes
  the chosen one for good, and the others stay complete. Files go to a new folder, or
  back in place. Back in place, a file that changed since is kept next to the restored one. Its name
  has “before restore” in it, and among hidden settings it ends with `.bak`, so that no program uses it.
- **More > Test the newest backup** reads all of it and checks every piece. If it finds damage, keep
  that disk for what can still be restored, and start a new backup on another one. New backups on
  the same disk would use the damaged pieces again.

If the disk has a Linux file system and belongs to someone else, you may not write to it. Make the
folder for the backup once:

    sudo install -d -o "$USER" "/media/$USER/DISK/Valcon Backup"

### On a new computer

Connect the disk and choose it. Nuskon finds the backup and asks for its passphrase. Then
restore the home folder in place, log out and in, and install your apps from the store again.
If the new computer has backed itself up already, choose one “From” the old computer in the list.

Another user name is no problem for files and links. But a setting that names a file with its full
path, such as your own wallpaper, does not find it then. With the old user name, the path is the same.

What was outside the home folder can need a place that only an administrator may write to. Restore
it to a new folder. If a disk with a Linux file system says that the backup belongs to another user,
Nuskon shows the command that makes it yours.

### Your own server

The server needs SSH and BorgBackup 1.2 or newer. **Allow this computer** makes a key and opens a
terminal, which shows the server's key and asks for your password there once. Compare the key. To
let this key do nothing but backups, put this in front of its line in the server's
`~/.ssh/authorized_keys`:

    command="borg serve --restrict-to-path ~/valcon-backup",restrict

The block of [Privacy](../privacy/README.md) lets nothing past the VPN, not even to a server
in your own network. While it is on, backups to one wait, and Nuskon says that the server
cannot be reached.

### How it works

[BorgBackup](https://www.borgbackup.org/) does the encryption (AES-256 with BLAKE2b, mode
`repokey-blake2`), the storage and the checks. The key is stored with the backup, locked with your
passphrase by PBKDF2 (100,000 rounds). Nuskon adds the window, the disks and the schedule,
and refuses backups that are not encrypted. Any computer with Borg can open the backups with the
passphrase: `borg list "/media/you/DISK/Valcon Backup"`.

Between backups nothing of it is in memory. A systemd timer looks whether one is due 10 minutes
after login, at 12:30 and at 17:30, and systemd starts it when the backup disk is connected. The
backup runs with the lowest priority, and during a game or a heavy scan none starts by itself. A
disk that it mounted itself is unmounted at the end.

A vault that changes while it is copied is copied again, so its parts always fit together. This
covers the vaults in `~/Vaults` and in the workspaces of clients. A restored vault never overwrites
or mixes with a newer one.

Debian 13's BorgBackup has a known flaw: a backup that someone made to do harm can change files
elsewhere while it is restored (CVE-2026-62268, fixed in 1.4.5). So Nuskon starts Borg in a
sandbox (bubblewrap) where it can write only to a new private folder, and then moves the files to
their place itself. When the backup is on a disk, the sandbox has no network either. For a backup on a
server it keeps the network, because Borg reaches the server through it.

It follows no links there, except those of the system. A program in a sandbox, such as a client's
workspace, could have put one in its folder to lead files out. If a folder has become a link since
the backup, the restored folder is put beside it.

### What it does not protect against

- Backups that start by themselves need the passphrase, so it is kept in
  `~/.config/valcon-backup/passphrase`. Programs that run as you can read it, and so can someone
  who takes the disk of a computer that is not encrypted. With **Only when I start it**, it is not kept.
- A disk that is always connected, or a server that this computer may write to, can be wiped by
  malware on this computer. Unplug the disk after the backup.
- Files that only an administrator can read are not copied. The window lists what was skipped.
- It backs up your files, not the system.
- Restore only backups of your own. Files put back in place include settings and start-up files.

## Matjon

Find an app and choose **Install** on its card. The button fills up as far as the install really
is, and then says **Open**. It covers the apps in Debian and on [Flathub](https://flathub.org),
about 5,000 together.

- **Discover** has a featured app, another one every day, and apps to start with. **Create**,
  **Develop** and **Work** begin with the best known apps and go on with all the others.
- **Hub** is for a program or a game that came as a file: pick it, and Valcon does the rest. See [The hub](#the-hub).
- An app's page shows its pictures, its version and its download size. The amber check mark means
  that the app comes from its own maker, which Flathub has confirmed. An app without it can be
  just as good: the mark is about who packaged it.
- **About this app** says who packaged it, what it can reach, its size, licence and version.
  An app that both sources have can be taken from the other one there.
- Without a choice, security and system tools come from Debian, because a sandbox would keep
  them from the hardware and files they work on. Other apps come from Flathub if their maker
  publishes them there, then from Debian, then from Flathub's community.
- Debian's apps ask for your password and are updated with the system. Flathub's are installed
  for you only: **Updates** shows when they have a new version, above all of your apps.
- Search as you would ask a person: "obs", "discrod", "photo shop" and "app to edit videos" all find the right
  app. The best known apps come first. The store also shows the tools that Valcon has already, opens web sites such as
  Netflix in the browser, and says where a game comes from or why it can't run.
- If you search for a well-known app that isn't made for Linux, such as Photoshop, the closest
  ones come first. They are listed in `valcon_store/picks.json`, with the featured apps and those that each tab begins with.
- Steam is set up by [Gaming](../gaming/README.md), and Blender by
  [Graphics](../graphics/README.md), because they bring the graphics driver that fits.
- A tool for the terminal that is in no list of apps shows up when you type its exact name, such as "hydra".
  **Search every Debian package** finds the others.
- If the internet goes away during a download, the button says **No internet**, and the download goes on by itself later.
  An install that a power cut left half done is completed the next time you install or remove an app from Debian.
- Double-click a program or an installer for Windows (`.exe` or `.msi`), and the store shows the app for
  Valcon, or the closest one. It takes the name from the file's name and from the product name inside, and
  says so when only the name is similar. The Windows version can [run here too](#programs-for-windows), but
  only when you press its button. "Inspect this file" opens Fahson.
- The same goes for files that nothing in Valcon opens: Word, Excel and PowerPoint, drawings, torrents, 3D prints,
  Blender files, saved mails, contacts and calendars, and for links to an e-mail address or a torrent. The list is `opens` in `picks.json`, and the store's menu entry names the
  same kinds. Once an app for them is installed, it opens them, and the store steps back.
- A web address saved on Windows (`.url`) opens in the browser, if it starts with http or https. For files that no app here can open
  (shortcuts of Windows, OneNote, Access, Outlook's `.pst`, InDesign, `winmail.dat`), `valcon-other-file` says in a sentence what to do instead.
- An app from Debian brings what Debian recommends beside it, such as a compiler for Code::Blocks. When you remove the app, what came along
  goes too, unless something else on the computer uses or recommends it.
- If you remove an app from Flathub that is open, the store asks before it closes it. If an app doesn't start, the store says why.
- You can close the store during an install. The work is finished in the background.
- In a live session, installed apps are gone after you shut down.

| Key | Action |
| --- | --- |
| Any letter, `Ctrl+K` | Search |
| `Enter` | Open the first app, then install it |
| `Ctrl+1` to `Ctrl+6` | Discover, Create, Develop, Work, Hub, Updates |
| `Page Down`, `Page Up` | Scroll |
| `Esc`, `Alt+Left` | Back |

### How it works

- `look.py` paints everything with QPainter, so it needs no graphics card. Nothing is painted
  while nothing changes, and there are no movements if the system's settings turn animations
  off. Sizes follow the system's font. `window.py` decides what happens. `finding.py` works out what a
  search means, and `trouble.py` puts the errors of flatpak and apt into plain words.
- flatpak answers "nothing to update" and "no such app" when it has no network. So `flathub.py` asks Flathub itself
  before the store says either.
- The glass logos of the featured apps are in `valcon_store/art/`. `art/glass.py` makes them from
  the outlines in [Simple Icons](https://simpleicons.org) (CC0, but Godot's logo is under the CC BY 4.0
  and Inkscape's under the CC BY-SA 3.0). The logos are trademarks of their
  owners and stand only for the apps themselves. Blender allows its logo only unchanged and in its own colours, so its
  picture is Blender's own icon, and `"unchanged"` in `picks.json` keeps it from being drawn faintly behind the text.
- Debian's apps and icons are put into the image by `hooks/0900-store.hook.chroot`. So the store
  opens without a network, and `apt update` does not get bigger. New ones come with a new image.
- The stars are the mean of what people gave in [ODRS](https://odrs.gnome.org), the service of GNOME
  Software and KDE Discover, once at least 10 have. The list of all apps is fetched once a day,
  so the service does not see which app you look at.
- Flathub's list is fetched when you open the store and the last one is older than a day. The
  first time it takes about 115 MB of disk space. It also looks for updates of
  installed Flathub apps then. Nothing runs while the store is closed, so open it now and then.
- Pictures and sizes are fetched from Flathub or Debian when you open an app, so these sites can
  see which app you look at. The featured app's size is fetched when the store opens. Pictures are decoded in a sandbox and kept for two weeks.
- Flathub's apps are installed in your home folder by flatpak, which checks them against
  Flathub's key. The key is in the image.
- Three small programs run as root, through pkexec. `valcon_linux/package.py` is described [below](#programs-downloaded-for-linux). `valcon_store/debian.py` installs or removes one
  Debian package. It refuses to install an app that would remove others, and to remove one when
  other parts of Valcon would go with it. `valcon_store/devices.py` lets OpenRGB and Boatswain, and
  no other app, talk to the lights and extra keys of gaming gear, and ends that when they are
  removed. The part of a keyboard that sends the keys stays closed to them.

### Game engines

Unity and Unreal Engine want an account and their own terms, so no store can carry them. **Game Engines** in the applications
menu puts them in place, and a search for either in Matjon leads there.

    valcon-engines status
    valcon-engines install unity          # asks for your password
    valcon-engines install unreal [ZIP]   # from Epic's zip file, by default the newest in Downloads
    valcon-engines remove unity|unreal    # your projects stay

- **Unity Hub** comes from Unity's own package source, so it is updated with the system. Unity's key is checked against a
  fingerprint in `valcon_engines/unity.py`, and a pin lets that source offer nothing but the Hub. The one on Flathub is made by
  volunteers and is older. You sign in, accept Unity's terms and add editors in the Hub itself.
- **Unreal Engine**: Epic Games gives it to people who signed in on its page, as a zip file. Valcon checks that the file is
  complete and really the engine for Linux, checks the free space, unpacks it with all processor cores into
  `~/.local/share/valcon-engines`, and adds a menu entry that also opens `.uproject` files. Nothing lands outside that folder.
  The zip file is deleted only if you say so.
- Both start with a high limit of open files, which large projects need, and on the faster graphics card of a laptop. Unreal
  Engine starts through Xwayland, because Epic calls its editor unusable on Wayland itself.
- **Godot** is an ordinary app in the store, packaged by volunteers on Flathub. **Blender** comes through
  [Graphics](../graphics/README.md).
- Not tried yet: any of them on a real graphics card, and the real Unity Hub and Unreal Engine at all. The tests use stand-ins
  (`tests/test_engines_unity.py`, `tests/test_engines_unreal.py`), because both makers' downloads need an account or were out of
  reach of the test machine.

### The hub

**Hub** is the one place for a program or a game that came as a file. Drop it on the page, or use **Choose a file** or
**Choose a folder**: an `.exe` or `.msi` file or the folder of a game for Windows, an AppImage, a `.deb` or a `.flatpakref` file for Linux.
A `.zip`, `.7z` or `.rar` with a program in it is unpacked first. Valcon finds out how the program runs, gets what is missing and opens it,
behind the seals that are described below.

- **It starts without a question** where nobody has to decide anything. The page for an opened file still comes first when the store has
  the same app for Valcon, when a package wants your password, when a game is protected against cheating, when files that the program
  needs lie in a folder that it may not see, and when a file was missing the last time. Nothing here gets around a protection against cheating.
- **Now** lists what is starting, each with the step that it is at: getting Windows support, .NET or Proton, preparing, starting,
  trying Proton after Wine, or Wine after Proton. A download shows how far it is. **Stop** ends a start at any step.
- **Did not run** keeps what was said about a program that did not start, until it runs or you choose **Forget**. **Try again** opens
  the same file once more.
- **Your programs and games** has everything that ran from a file. Programs have their place in the Start menu too. The card of an
  installer that added no program says so.
- A folder with one likely program opens that one. It is the only one there, or the only one that is called like the folder, such as
  `openarena.exe` in `openarena-0.8.8`. Else the hub asks which. In a folder where all kinds of files lie, such as Downloads, it asks as
  soon as there are two, and lists installers too. The program sees all of the folder that you chose, also when it lies further down in it,
  as in many games. A program for Windows that you pick alone sees its own folder only if something there belongs to it.
- **An archive is unpacked** into a new folder beside it, and then it is as if you had chosen that folder. For an archive outside your home
  folder, such as on a stick, the new folder is in your downloads. A `.rar` in several parts is one archive, whichever part you pick. The
  hub shows how far it is, and **Stop** takes away what was unpacked. The archive itself stays as it is. Picked once more, it opens at once
  from the folder that is there. If it is locked with a password, is damaged, has no program in it or doesn't fit on the disk, the hub says
  so.
- A double-click on a file shows the store's page first, where one click on **Run it** is your yes to a file from outside. After
  that click the hub comes to the front and shows the same steps. A program that ran before opens at once, without the store.
- What is needed comes by itself: Windows support the first time, .NET for programs that need it, and Proton for a large game and for a
  program that did not run in Wine.
- **A game gets game mode**, like one from Steam: full power, the screen stays on, and backups wait until it ends. It lies under **Games** in the
  Start menu. **Games** in Settings lists it too, where **Not a game** corrects a mistake, and **Add a game** adds one that Valcon did not
  recognize. An AppImage counts as a game if it says so itself.
- A download that is cut off goes on where it stopped, also when the connection was gone for a while. Every byte that arrived is
  kept, so a line that drops again and again still gets the file. Only when nothing new has come for a minute and a half does the
  download end. Then, and when it can't start at all, a sentence says why: no connection, a network that wants you to sign in
  first, a full disk, or a server that says no.
- Valcon's own part of an opening, from "open this" until it hands over to the program's seal, to the store or to the usual app, took
  22 to 73 thousandths of a second in the tests' container on 25 December 2026. `tests/test_open_speed.py` fails when it takes more than a
  tenth of a second on a computer as fast as that one. What runs a program needs its own time after that: Wine about two seconds.
- The store's entry in the Start menu has the action **Hub** (right-click), and `valcon-store --hub` opens it.

`valcon_store/hub.py` is the page. Each start writes small notes about its steps into the folder `valcon-run` of the user's runtime folder
(`valcon_apps/progress.py`), and the hub reads them while it is in front, and at no other time. A note counts only if the process
that it names is one of the commands that start programs (`valcon-windows`, `valcon-linux-app`, `valcon-open`), so **Stop** ends
nothing else. `valcon-windows stop APP` and `valcon-windows forget APP`, and the same two words of `valcon-linux-app`, do what the
buttons do. A picked file is read apart from the window, so the window stays awake while a large game is read.

`valcon_store/archive.py` unpacks, as a job of the store. What is in an archive comes from outside, and the tools that read it are large. So
`unar` and `7z` run in the sandbox (`valcon_apps/sandbox.py`): they see the archive and one new, hidden folder, and have no network. Before
that folder gets its name, it is looked through: links, pipes and other special files are taken away, and no file in it counts as a program
of its own. What doesn't fit on the disk is not begun, and half a gigabyte stays free.

Tried on 25 December 2026 in containers without a network, in the end inside a Plasma session on Wayland, with the real Wine 11.0 and
GE-Proton11-19 behind the seal and with real programs: Notepad++ 8.7.5, Eraser 6.2, BCUninstaller 5.8.2, Alacritty 0.14.0, and the AppImage
of Electrum 4.5.8. An installer in seven parts, as large games come, was made with Inno Setup 6.3.3 for this. Two games were picked as the
`.zip` that their makers offer, and played: OpenArena 0.8.8 (425 MB) and Blobby Volley 2 1.1.1. The archives of Wine and Proton came from a
folder in place of their makers' servers. Not tried: a real computer, a graphics card, sound that somebody hears, a real stick with FAT or
exFAT (another folder over which Linux lays no copy stood in for it), a `.rar` that WinRAR made, and a download from the makers' servers
through the hub.

Known: an old game that asks for a smaller resolution than the screen's can stay a small picture on it in Wine. Wine 11.0 and this version of
KDE's desktop don't fit together there. With Proton, the picture is as large as the screen: "Open with Proton from now on", if the game does
not open with it by itself.

### Programs for Windows

The store can run many programs for Windows. The first time, one click gets Windows support: Wine
and Mono, 113 MB, from their makers, checked, and for you only. It is not in the image. Then:

- An installer runs as on Windows, and its programs appear in the Start menu, with their own icons.
- A program that ran before opens with a double-click, without the store. If it is open already, its window comes to the front.
- **It looks before it starts.** The store sees whether a program needs files that lie beside it, and says so.
- **It tries.** If a program ends with an error before it shows a window, it is started again as on Windows 7,
  as on Windows XP and without 3D. What worked is used from then on, also for the program's next version.
- **Then it tries Proton.** That is Wine with many repairs and another way to 3D, made for games. Valcon uses it for a program that did not
  start in Wine in any way. If Proton is not here yet, Valcon gets it first, once: 599 MB (about 2 GB on the disk). Only on a network with a
  limited data plan, or one that does not say whether it has one, a message asks before. What worked is remembered here too.
- **A game begins with Proton**, and has Wine as its second try. Valcon knows a game by what it needs and by what lies beside it, such as the
  files of Unity, Unreal or Godot. For a game of 50 MB or more, Proton is fetched first, without a question, if the network is not limited.
  A smaller game, or one on a limited network, opens with Wine if Proton is not here. So does every game on a computer whose graphics card
  or driver is too old for Proton's way to 3D. An installer opens with Wine. The game that it brings begins with Proton, and so do the
  programs that came with the game, because a change between the two takes some seconds each time. A game that you open while its installer
  is still open runs with Wine that once. What ran once goes on the same way, also when Proton comes later, until you choose the other.
- **You can choose.** Some programs open but don't work well, which Valcon can't notice. Right-click the program in the Start menu, or open it under
  My apps in the store: "Open with Proton from now on", "Open with Wine from now on", or let Valcon choose again. The program keeps
  its settings and files when it changes. The first start after a change takes some seconds longer.
- On a laptop with two graphics cards, a game is started on the faster one, in Wine, in Proton and as an AppImage. Tried only with what
  stands in for the cards, not on such a laptop.
- The installer of a newer version offers to update the app that is here, which keeps its settings. That is always a question, also in the
  hub: a file can give itself any name, and as an update it sees all that the app keeps, such as a sign-in. A program that lies ready in a folder
  of its own stays an app of its own.
- An installer that came as several files, such as `setup_game.exe` with `setup_game-1.bin`, finds them where they were downloaded, and
  sees nothing else there.
- If a program can't start because a file is missing, you are told which one.
- **Newer programs that need Microsoft's .NET** get it by themselves, 78 or 156 MB from nuget.org, checked and only once. Versions 8 and
  10 are used, and they also run what was made for older ones. Microsoft no longer repairs version 8, but many programs break with 10.
- A program that needs no installer appears in the Start menu too, as soon as it has opened.
- If a program closes at once without a word, Valcon says so. After a crash it is tried once more.
- Games with protection against cheating are left to [Gaming](../gaming/README.md).

**My apps** in the store lists these programs, and removes each with all that it wrote. Removing
"Windows support" there removes everything except your folder `Windows`.

Each program lives behind a seal of its own (`valcon_windows/seal.py`, with bubblewrap). It has its own small
Windows and sees one folder of yours, `~/Windows`, which is its Documents, Downloads, Music, Pictures and Videos. What it saves on
its Desktop is moved there when it closes. It sees no other
files, no client folders, no passwords, no other programs, and no other program's Windows. If it needs the files beside it, or you
chose it in the hub with a folder, it can read that one folder, and what it writes there goes into a copy. This is never offered for
your home folder itself, for folders where all kinds of files lie, such as Downloads, or for clients' folders. Linux can't lay such a copy
over a folder on a stick with FAT or exFAT: a program from there runs too, but can't write beside itself, and a message says so the
first time. A filter keeps it from rare parts of the kernel. What comes out of the seal, such as names and icons, is treated as hostile.

What the seal does not cover:

- These programs can see the windows of each other, and of Linux programs that still use X11, and what you type there. Programs made for
  Wayland, which are most in Valcon, are safe from that.
- They share your network, so they reach the internet and your local network, and services on this computer.
- They can use the sound, and so also the microphone.
- They can use your game controllers, also while another window is in front. Keyboards and mice are kept from them.
- They can ask for a web page, which opens in your browser. At most one page a second, and only from the web.
- They share the kernel. For a file that you don't trust, use Fahson or the throwaway sandbox instead.

What doesn't work: drivers, programs that are part of Windows, Microsoft's app packages, and some large programs such as
the newest Office and Adobe's. Color emoji show as boxes. With a Russian keyboard alone, add a US one, or shortcuts such as Ctrl+S do nothing. Large and new games run better through Steam or Heroic.

Game controllers work with their buttons, sticks and vibration, also one that is connected while the game runs, or that fell asleep. The seal
shows the folder `/dev/input`, where Linux lets you open controllers and nothing else. If you can open more there, because you joined the group
`input`, a program sees only the controllers that are there when it starts. Motion, touchpad, lights and the force in the triggers are left out,
because the way to them, `hidraw`, is not shown. Tried on 26 December 2026 in a virtual machine with a pretended Xbox controller, a DualSense
and a flight stick, in Wine, in Proton and in an AppImage. No real one was tried.

Proton runs behind the same seal, with the same limits. Of ten programs that had failed in Wine, it rescued none on 25 December 2026, and
most programs that were compared run the same in both and open faster in Wine, so that stays the first choice for everything that is no game.
Four free games were compared the same day, with the processor in place of a graphics card. OpenArena 0.8.8 was a small picture in Wine and
fills the screen in Proton, Daggerfall Unity had wrong colours in Wine and right ones in Proton, and Teeworlds 0.7.5 and Blobby Volley 2 ran
well in both. Not tried: any game on a real graphics card. Valve's container and scripts are left out, so large and new games belong in
[Gaming](../gaming/README.md).

Proton draws with Vulkan, by [DXVK 3](https://github.com/doitsujin/dxvk/wiki/Driver-support), which needs a driver with Vulkan 1.4 or the same
abilities. `vulkan.py` asks the driver for a card with all of them, behind the seal, in a twentieth of a second. If a program runs with
Proton on a computer without one, because it failed in Wine or because you chose it, Wine's own way to 3D takes the place of DXVK.

`valcon-windows` does the work (`valcon-windows list` shows what is here). `look.py` reads a file without running it and knows a game, `support.py` gets Wine and Proton,
`apps.py` starts the programs and remembers them, and `inside.py` is the part behind the seal. `keyboard.py` makes shortcuts work in programs
made with GTK 3, and `link.py` hands web pages out. All of it lies in
`~/.local/share/valcon-windows`. Backups leave Wine itself out, but keep your programs.

### Programs downloaded for Linux

Double-click an AppImage or a `.deb` file, and the store shows the same app from its own list first, if it has it, because
that one is kept up to date. The file itself can be used too:

- **AppImage, "Run it":** it runs behind a seal of its own, like the programs for Windows. It sees itself, a home folder
  of its own and one folder of yours, `~/Apps`. A web page that it opens comes up in your own browser.
  What it saves in Downloads or Documents lies in `~/Apps` too. Files there lose the right to be run while such a program is open,
  and a program that leaves a trap there is closed.
- **AppImage, "Run it with your files":** it runs like any program that you start, without a seal. A double-click
  later opens it the same way as the last time.
- **`.deb`, "Install this file":** apt installs it with what it needs from Debian, and asks for your password each time. It
  is refused if it would remove something or replace a part of Valcon. A package can change everything on the computer while it
  is installed, so only install one if you trust where it is from. [Undo](../undo/README.md) can take it back.
- A `.flatpakref` file shows its app, if that comes from Flathub.
- Packages for Fedora, snaps, and programs for a Mac, Android or an iPhone can't run here. The store says so and looks for the app.

An AppImage is unpacked once, so it needs no FUSE and its file is not needed any more. If it is written in Python and comes without
compiled files, its first run may write them into a folder of its own. Later runs only read them, and open in a fraction of the time.
The program then has its place in the Start menu and in **My apps**, where it can be removed with all that it keeps. It gets no updates by
itself. A program without a window opens in a terminal.

The seal has the same limits as [the one for Windows](#programs-for-windows): these programs share the screen's X server, the network, the
sound, the game controllers and the kernel. A browser inside such a program has no sandbox of its own, because the seal takes its place.

`valcon-linux-app` does the work, in `valcon_linux`: `look.py` reads a file without running it, `apps.py` unpacks and starts programs, `inside.py` is the
part behind the seal, and `package.py` is the only part that runs as root.

### One answer for every file

`valcon-open FILE` opens any file the right way. `valcon-open --explain FILE` only says what it is and what would open it, and `--json` says
the same to other programs: `side` (`windows`, `linux`, `game`, `client`, `other`, or empty for a usual file), `what`, `runs` and `how`. The answer is made in
`valcon_apps/way.py`, which asks each side. Nothing of it runs in the background.

A program in a client's `home`, `work`, `inbox` or `tool-home` folder can come from another one that was taken over. So `valcon-open` and the store never run it
on the usual desktop: they open that client's workspace ([Client mode](../recon/README.md)), and the program is started there by hand. To use it
outside, copy it out first. Darjon doesn't offer to run scripts and other programs from there either. Usual files, such as pictures and
text, still open with their own apps on the usual desktop.

### Limits

- Being on Flathub does not mean that somebody has checked the app for security. The sandbox of
  an app that can reach all your files protects little. Settings, Security, App permissions
  takes that away from an app, or gives it one folder more.
- OpenRGB can set lights that are connected over USB. Those of memory modules and most main boards need
  access to parts where a mistake can break hardware, so Valcon leaves that out.
- About a third of the apps have no pictures. Stars are shown, but not what people wrote.

## Disk images

A double-click on an `.iso` or `.img` file opens it like a disk that was plugged in. Eject it in the
list on the left of Darjon when you are done. `valcon-disk-image` asks the system's disk service (udisks) for
that, so it needs no password. The image is opened read-only, and no program on it starts by itself. The
system's core reads what is inside, so open images from strangers in Ark instead: right mouse button, **Open With**.

## Move from Windows

Open **Move from Windows** from the launcher and choose the disk. It finds Windows on this
computer, on a second disk and on a USB disk. A folder with a copy works too. Choose the person,
then what should come along: documents, pictures, desktop, downloads, music, videos, OneDrive,
and the bookmarks of Chrome, Edge, Brave, Vivaldi, Opera, Chromium and Firefox.

- **Nothing on the Windows disk changes.** It is opened read-only, and closed again with the app.
- A disk that is locked with BitLocker needs its password or its recovery key. Windows often
  turns BitLocker on by itself, and the key is then at <https://account.microsoft.com/devices/recoverykey>.
  Valcon doesn't keep it.
- Files go into the folders with the same name. A file that is there already stays, and the other
  one gets a number. If you stop, or run it again, files that arrived are not copied twice.
- Some files are only in OneDrive's cloud, and Windows keeps just their names. They are counted,
  not copied. Get them at <https://onedrive.com>.
- Bookmarks go into folders in Firefox's bookmarks bar, such as "Chrome on Windows". Close Firefox
  first. Only web addresses are taken.
- Saved passwords, programs, and settings stay behind. Windows encrypts the passwords for itself:
  sign in to the browser's sync, or export them there and import the file in Firefox. For
  programs, open their installer: the store offers the same app or one like it.

`valcon_move/disk.py` finds and opens the disk through udisks, `files.py` copies, and
`bookmarks.py` reads the browsers' files inside bubblewrap, because they come from another system.
`firefox.py` starts Firefox once without a window or a network, and lets Firefox itself add the
bookmarks. It doesn't use Firefox's remote control, which leaves settings for tests in the profile.

## Shabkon

Open **Shabkon** and approve the network first: its addresses, and who allowed
the scan. **Scan** then lists the devices with their names, makers and open ports. The next
scan marks what is new, so that you notice a device you don't know.

- It contacts only the addresses that you approved. The scope is the same `scope.toml` in
  `~/engagements` that Hakyon and Nazron use, so exclusions and end dates that were
  set there count here too. A scope can have up to 4,096 addresses.
- Many networks use the same addresses. If you are on another network than before, for
  example in a hotel, it asks whether that one is approved too.
- It opens ordinary connections, reads what services say about themselves and logs in nowhere.
  It does not test for weaknesses. To scan a client's systems on the internet, use Nazron.
- A phone or computer that is asleep can be missing. Scan again later.
- A device that left less than a minute ago can still be in the list.
- The kind of device is a guess from its open ports.

| Depth | Ports on each device | Extra time for each device that ignores the scan |
| --- | --- | --- |
| Quick | The 73 that devices use most | Less than a second |
| Thorough | 1 to 10000 and the usual high ones | About 1 minute |
| All ports | All 65,535 | About 5 minutes |

A quick scan of the test network, 254 addresses with 5 devices, takes 7 seconds.

### How it is built

The part that talks to devices, `valcon_netscan/engine.py`, runs in bubblewrap with the network
and nothing else: no files of yours, no desktop and no D-Bus. It needs no root, because it uses
normal TCP connections and reads the hardware addresses that the kernel learned. The window
checks each of its results against the scope and shows them as plain text. The makers come from
the IEEE's list in Debian's `ieee-data`.

It does not use Nmap, whose licence does not fit everything that Valcon may be used with.

## Lakton

Shows the picture of your webcam, takes photos and records videos.

- Photos go to `Pictures/Camera` as JPEG, videos to `Videos/Camera` as MP4 (H.264).
- A video has sound when the computer has a microphone. Without one, it is recorded without sound.
- The picture on the screen is mirrored, as in most video call programs. The files are not. The button with the round arrow turns the mirror off.
- The camera is on only while the window can be seen, or while it records. When the window is minimized, the camera and its light go off.
- If the camera is unplugged during a recording, or the window is closed, the video up to that moment is kept.

| Key | Action |
| --- | --- |
| `Space` | Take a photo, or start and stop a video |

Built-in cameras behind Intel's image processor (IPU6, in many business laptops since 2021) don't show up here. Firefox
can use the ones that libcamera knows, by way of PipeWire. The newer IPU7 has no support yet. Neither was tried on a real laptop.

In a virtual machine, the webcam belongs to the other system first. VMware: VM, Removable Devices, your camera, Connect. VirtualBox: Devices, USB, your camera. The
window says so when it finds no camera.

It uses the largest picture up to 1920x1080 that the camera delivers with at least 14 pictures a second. The picture is drawn without 3D graphics, so it also works
where there is none.

## Task Monitor

Press `Meta+Esc` or open **Task Monitor** from the launcher. It replaces KDE's System Monitor.

- **Overview** shows the last two minutes of the processor, memory, network and disk, the
  busiest programs, and how full the disks are. Point at a chart to read a moment.
- **Traffic** shows live which program talks to which computer, and how much.
- **Programs** groups processes by the app that they belong to. Choose one to see where its
  file came from, how it was started and its connections, or to end it. A Steam game is a
  program of its own, so that you can end it without Steam.
- **Connections** lists all connections and how they are encrypted, and says which programs
  accept them from other computers.
- **Processor** shows the load and the speed of each core, whether heat slowed it down, and
  what programs have to wait for: the processor, memory or the disk. So a slow computer
  shows what it lacks.

**Worth knowing** points out facts that deserve a look: a program that runs from a temporary
folder, whose file was replaced, that takes the name of a kernel process, or that other
computers can reach. None of them proves that something is wrong, and a program without them
is not proven safe. Malware with root rights can hide from any monitor that runs on the same
system.

The window has no root rights, so it can end only your own programs. It learns which system
service a connection belongs to only for connections that begin while it counts. It keeps
nothing on the disk except what you record, and one file with fingerprints of what is usual
(see below). While the window is hidden or minimized it does no work, except for counting
traffic once you have opened **Traffic** or **Connections**.

| Key | Action |
| --- | --- |
| `Ctrl+1` to `Ctrl+4` | Overview, traffic, programs, connections |
| `Ctrl+F` | Search |
| `Ctrl+H` | The history of the traffic |
| `Ctrl+R`, `Ctrl+S` | On the traffic page: record, or save a table |
| `Delete` | End the selected program |
| `Esc` | Clear the search, or show all traffic again |

### Live traffic

`valcon-monitor --traffic` opens this page. Choose a program, a computer or the line between
them to see addresses, the owner of the network, the country, the service, and whether the
connection is encrypted. It shows the traffic of this computer only, never that of other
devices on the network.

- A computer's name is the one that the program asked for. A program can ask for any name, so
  compare it with the owner of the network.
- Any program of yours can start under the name of another app. Trust the row **Program file**.
- Owners and countries come from [IPFire's list](https://www.ipfire.org/location) in Debian's
  `libloc-database`, so a few can be out of date. Nothing is looked up on the internet.
- **Encryption** is what the two sides agreed on: the version of TLS, the cipher and the key
  exchange, or the SSH software of the server. It says so when that is out of date, or when a
  program sends a web request that others can read. "Usually not encrypted" is only a guess by
  the port, for connections that began before the monitor counted. It doesn't check certificates.
- **Rhythm** appears when a program calls the same computer at even intervals. Mail programs do
  that, and so does malware that reports to its server.
- **History** lists every connection since you opened the page, also those that lasted only a
  millisecond, that got no answer or that were refused. It keeps the last 5,000 and shows up to
  2,000 of them. Click in its chart to go to a moment. The days that you recorded are there too.
- **Record** keeps a table of who talked to whom, with one line for each pair and minute, in
  `~/.local/share/valcon-monitor/traffic`. It is off until you turn it on, and goes on with an
  icon in the panel when you close the window. Delete tables that you no longer need.
- **Save** has a summary for your notes, and a table of everything since you opened the page.

#### Worth knowing

The page points out:

- a program that uses the network for the first time, or reaches a network it never used
- a computer from a new network that connects to a program of yours
- a program in a temporary folder that uses the network
- connections without encryption, or with one that is out of date

It first learns for 10 minutes of counting what is usual here. When the window is not in front,
the important ones come as notifications, at most three a minute. Browsers and programs in a
terminal reach new networks all the time, so it doesn't report that for them.

- It notices something only while it counts: from when you open the page until you close the
  window, and longer while you record. It is no guard that always runs.
- To know what is new, it keeps `~/.local/share/valcon-monitor/known.json`. The file holds
  fingerprints made with a secret key, no names or addresses. The key lies in the same file, so
  who can read it can test whether a certain program used a certain network. Only you can read it.
- **Save** > **Forget what is usual** deletes the file and starts to learn again.

#### How it counts

The numbers come from a small program inside the kernel, `traffic/traffic.bpf.c`, that adds up
the bytes of each network socket and lets every packet pass. `traffic/traffic.c` loads it and
tells the monitor the numbers once a second. It tells of new and closed connections up to four
times a second, and of a new socket at once, so that the monitor can look at the program behind
it before a short one ends.

- systemd starts it when the page opens and stops it with the last monitor, so nothing is
  counted while nobody looks.
- It runs as a user of its own with two rights, to load such a program (`CAP_BPF`) and to
  attach it (`CAP_NET_ADMIN`). It has no network, devices or home folders, and ignores
  whatever is sent to it.
- Only users in the group `netdev`, who may also manage network connections, can connect to it.
- It hands on answers from name servers, the greetings of both sides of a TLS connection, the
  first line of an SSH server, and the first four bytes of a web request or of QUIC, enough to
  tell which it is. It hands on no other contents, so no address of a page, password or cookie.
- The traffic of a virtual machine appears as "Not from a program". Traffic that stays inside
  this computer is left out, except for the answers of a name server that runs on it.

### Memory

`valcon-monitor --memory` opens the programs with the biggest first. Memory that several
processes share counts for each of them in part, so the sums are right. **No window** marks a
program that you started and that goes on without one, and **Without a window** shows only
those. Some do that on purpose, such as those with an icon in the panel.

## Darjon

Press `Meta+E`, or click **Files** in the bar. It replaces KDE's Dolphin, and opens
folders for all other programs.

- **This computer** is the first page: how much space is free, your folders with what they
  hold, all disks with how full they are, and the files that you opened not long ago. A click
  on a disk that is not connected yet connects it. A stick from another Linux computer belongs to that
  computer's administrator: **Allow changes** makes it yours, after your password.
- **Buttons** for all that is done often stand in one row: New, Cut, Copy, Paste, Rename,
  Delete, Order and View. A narrow window shows them without words, and what has no room left is
  in the menu of the right mouse button.
- **Space** shows what is in a file without opening it: a picture, the pages of a PDF, a picture from
  a film, the cover of a song, or a text. The arrows go on to the next file, and Space or Esc
  closes it. All but the text is drawn in the same sandbox as the small pictures.
- **Details** on the right say what a file is, whether its name fits what is inside, where a
  download came from, and how it begins. **SHA-256** compares it with a checksum that you
  copied, and **Analyze** opens Fahson.
- **A program that pretends:** if a file is named like a document but is a program, opening it
  asks first. The same goes for names with invisible characters that hide the real ending.
- **Search** is always in the top right corner. It finds names below the folder, or in your
  whole home folder from the first page, and with **In contents** also what is inside files.
- **Two sides, tabs and a terminal** that goes along to the folder that you open.
- **Connect to a network folder** (in the menu, and on the page Network) opens a folder that Windows or a home server shares, by
  its address as in Windows: `\\computer\folder`. Computers don't show themselves, because the firewall drops their answers.
  **Look for computers** asks each address of the network instead, only when you press it (`files/nearby.cpp`). Where a name isn't
  found, the IPv4 address works. "Remember password" is still true after the next login.
- A copy that a power cut, a pulled-out stick or a crash cut off leaves half a file under its real name. Files notes the file it is
  writing (`files/unfinished.cpp`) and says so when you open that folder later, with a button that moves the half to the trash.
  Over a file that is already there, and from another computer, KDE writes `NAME.part` first, so the half has that name. A
  file that is as it was when the note was written is never named, because the button would trash a good file.
  **Look for computers** is off while security mode is on.
- Copying, moving, deleting and renaming can be undone. A deletion for good can't. All of them
  go on when you close the window.

| Key | Action |
| --- | --- |
| `Space` | Look into the file. `Page Up` and `Page Down` turn the pages of a PDF, `Return` opens it |
| `Ctrl+F`, `Ctrl+L` | Search, or type an address such as `sftp://server/folder` |
| `Ctrl+T`, `Ctrl+W`, `Ctrl+Shift+T` | New tab, close it, open it again |
| `Alt+Left`, `Alt+Right`, `Alt+Up` | Back, forward, the folder above |
| `Alt+Shift+Home` | This computer |
| `F2`, `Delete`, `Ctrl+Z` | Rename, move to the trash, undo |
| `F3`, `Shift+F5`, `Shift+F6` | Two folders side by side, copy or move to the other side |
| `F4`, `Shift+F4` | Terminal below, or in a window of its own |
| `Ctrl+Shift+C` | Copy the path |
| `Ctrl+1`, `Ctrl+2`, `Ctrl+H` | As pictures, as a list, show hidden files |
| `F9`, `F11`, `F10` | Places, details, the menu |

### How it is built

It is written in C++, in `native/`, because it has to open at once. All that touches your
files goes through [KIO](https://api.kde.org/kio-index.html), the library that Dolphin uses:
listing, copying, moving, the trash, undo and network folders. The window, the list, the
details and the search are Valcon's own.

- **The first page** is `files/start.cpp`. Its address is `start:/`, which no other program
  knows. The items are counted beside the window, so a slow disk doesn't hold it up.
- **Small pictures** of photos, PDFs and films, the covers of songs, books and comics, and the pictures that office
  documents have of their first page, are made by `valcon-picture`, a program that runs in
  bubblewrap and sees only the one file that it has to draw. Damaged or hostile pictures can't
  reach your files or the network. They are kept in memory, not on the disk, and network
  folders have none.
- **Network folders:** KDE looks for a password of a Windows folder under the user's name on this computer, so with another name on
  Windows it asked each time. `files/network.cpp` keeps the name for each computer (in `~/.config/valcon/files.conf`), never the password.
- Names, and the text in the details, are shown as they are. Characters that would change the
  direction of a name are made visible.
- The name of a folder never becomes a command: the terminal gets it in quotes, and not at all
  if it holds control characters.
- One process has all windows, so the next one opens faster. It ends with the last window, once
  no file is being copied or deleted any more.

**Limits:** archives open in Ark, not as folders. A server has no trash, so `Delete` asks
there whether to delete for good. A file there is judged by its name only, because reading it
can take a while. KIO's own parts for network folders and for the search in files run with your
rights, outside of a sandbox.

## Kalmon

Open **Kalmon** from the launcher, or a text from Darjon. It replaces KDE's Kate,
and is what other programs open texts with. Without a file, it opens what was open the last
time.

- **A folder** in the bar on the left shows its files. **Search** there finds a text in all of
  them, also with regular expressions. It leaves out what Git and other tools keep for
  themselves, such as `.git` and `node_modules`.
- **Nothing gets lost.** Changes that were not saved come back after a crash or a power cut,
  also in a text that has no file yet. If another program changes an open file, the new text
  appears, unless you have changes of your own. Then the editor asks, and it never saves over
  the other version without asking.
- **Characters that hide something** are marked, and a message leads you to them: those that
  nobody can see, and those that show a line in another order than programs read it. Both are
  ways to hide code in a text that looks harmless. In 2025, a
  [worm](https://www.endorlabs.com/learn/invisible-threats-glassworm-unicode-vscode) hid its
  whole program in characters that only choose the look of an emoji. Where a language or an
  emoji needs such a character, it has no mark. **Show the real order** opens a copy in which
  they stand as names.
- **Two texts side by side**, tabs, and a terminal in the folder of the file.
- Files of the system, such as `/etc/hosts`, are saved after you type your password.

| Key | Action |
| --- | --- |
| `Ctrl+P` | Find a file of the folder by some letters of its name. `:12` goes to line 12 |
| `Ctrl+Shift+F` | Search in all files of the folder |
| `Ctrl+F`, `Ctrl+H`, `F3` | Search, replace, the next hit |
| `Ctrl+N`, `Ctrl+O`, `Ctrl+Alt+O` | New text, open a file, open a folder |
| `Ctrl+S`, `Ctrl+Shift+S` | Save, save as |
| `Ctrl+W`, `Ctrl+Shift+T` | Close the text, open it again |
| `Ctrl+Tab` | The next text |
| `Ctrl+/` | Turn lines into comments, and back |
| `Ctrl+\`, `F6` | Two texts side by side, go to the other one |
| `F4`, `F9`, `F10` | Terminal, the bar with the files, the menu |

In a terminal, `valcon-editor FILE:LINE` goes to a line, in the form that compilers and
scanners write. `valcon-editor --wait FILE` ends when you close the window, for programs that
wait for a text: `git config --global core.editor "valcon-editor --wait"`.

### How it is built

It is written in C++, in `native/`, like Darjon. The text itself is
[KTextEditor](https://api.kde.org/ktexteditor-index.html), the part that Kate is built on: it
reads and writes the files, colors about 380 kinds of code, and has the keys and settings that
people know from Kate. The window, the bar with its search, the finder, and what happens after
a crash are Valcon's own.

- Changes in a file are kept by KTextEditor every 5 seconds, texts without a file by the
  editor every 2 seconds, in `~/.local/state/valcon/editor`. Only you can read that folder.
- Pipes and devices are refused, because reading them might never end. A file of more than
  200 MB opens after a question.
- For a file of the system the editor asks for the password itself. KTextEditor's own question
  gives up after 25 seconds, and then even the right password saves nothing. The right to save
  is given back at once, so the next time needs the password again.
- Names of files are shown without characters that change their direction.
- Nothing in an opened folder is run or trusted: no project files, no commands, no Git.

**Limits:** it has no language servers, debugger or Git view, which Kate has as extras. The
search reads the saved files, not the changes in open texts.

## Build on the shared base

`valcon_apps/ui.py` has the colors, text sizes, cards and lists, and `valcon_apps/sandbox.py`
isolates whatever handles data from outside. A new app is a package beside them in
`includes/usr/lib/valcon-apps/`, a command, a desktop file and an icon named `valcon-NAME`.
Don't use style sheets: they switch off the theme's own controls.

`native/shared/` is the same for C++: colors, labels and notices in `look`, and the terminal,
which is Konsole's own part, loaded only when someone opens it.

For windows that say one thing at a time, `valcon_apps/scene.py` has one large card with a
picture of light and large words, and a row of small cards with facts below it. A window chooses its
picture with `picture = "pad"`, and the picture is also the progress bar.
Optional parts, such as [gaming](../gaming/README.md) and [graphics](../graphics/README.md),
share the rest:

| Module | What it does |
| --- | --- |
| `addon.py` | Adds packages, writes down each change before it is made, and takes everything away again |
| `awake.py` | Keeps the computer awake during work that goes on without the user. `scene.py` does it for each `Job` |
| `job.py` | Runs a command that takes minutes, and follows how far it is |
| `launch.py` | Picks the faster graphics card for a game or a 3D program, and starts what lasts as long as that program, such as full power |
| `single.py` | A second start of an app shows the window that is already open |

A tool that a `Job` runs takes `--progress`. Then it prints `== title` when a step begins, and
`%% share text` for how far that step is, from 0 to 1.

## Test

    python3 tests/test_vault.py                    # storage and encryption
    xvfb-run python3 tests/test_vault_window.py    # the window; add a folder for screenshots
    xvfb-run python3 tests/test_backup.py          # backup and restore; add a folder for screenshots
    python3 tests/test_store.py                    # the list of apps and the safety checks
    xvfb-run python3 tests/test_store_window.py    # the store's window, without installing anything
    xvfb-run python3 tests/test_windows_apps.py    # programs for Windows: the seal and the tries, with a stand-in for Wine
    python3 tests/test_linux_apps.py               # programs downloaded for Linux, and valcon-open
    xvfb-run python3 tests/test_move.py            # Move from Windows, on a made-up disk
    xvfb-run python3 tests/test_netscan.py         # the scanner, on a made-up network
    xvfb-run python3 tests/test_monitor.py         # the monitor
    xvfb-run python3 tests/test_traffic.py         # its traffic page
    sudo python3 tests/traffic_lab.py              # real connections and the real counter

    cmake -G Ninja -S native -B build -DTESTS=ON && cmake --build build
    QT_QPA_PLATFORM=offscreen build/tests/files-test     # Darjon, in a home folder of its own
    QT_QPA_PLATFORM=offscreen build/tests/editor-test    # Kalmon, the same

    sudo python3 ../tests/backup_power_test.py --system DIR --work DIR   # power cuts during and after a backup and a restore

They need the packages in `packages.list`. All but `test_vault.py` and `test_store.py` need a system
where bubblewrap works. `tests/network_lab.py` makes the network inside its own namespaces, so
nothing real is scanned. `../tests/apps_test.py` boots the image in QEMU, runs them there and
connects a virtual USB disk for the backup.
