# Valcon's own apps
## Nazron: from a domain to a report
Nazron is the app at the center of Valcon. Choose a client, press Start scan, and domains, hosts, open ports and possible issues appear on one live map.
- Set the scope: List what the client approved in writing, with exclusions and dates.
- Look up: Find names and addresses in public sources. Nothing connects to the client's systems.
- You approve: Choose the hosts, the depth and the speed. Nothing goes further without your yes.
- Scan: Find open ports, services and websites, and check them for known weaknesses.
- You confirm: A scanner's result is only a lead. Check it by hand, and mark it when it is real.
- Report: One press makes a PDF with your name and logo, a summary, and what to fix first. Only confirmed issues go in.
The two amber steps are your own decisions. Valcon does not skip them.
- One workspace for each client. A scan for one client cannot see the files of another.
- The scope is enforced. Recon checks every target against the approved list before each command, and leaves excluded systems out.
- Careful by default. Checks known to crash services, guess passwords, try default logins or change something are always left out.
- Your own findings too. Add what no scan reports, with pictures. Once the client has repaired something, test again and mark it as fixed. The report then says what is still open.
- Plain explanations. One button asks the assistant to explain an issue in everyday language.
In a test against a made-up company, Recon found both planted weaknesses and contacted nothing before approval. It has not been used on a real company's systems.
### Start a bug bounty
Recon also covers bug bounties, from the program to the report. Choose one of your programs on HackerOne or Bugcrowd, open the scope file from HackerOne, or paste the targets of any other program.
- Out of scope always wins. You see what may be tested, what is never tested, and what was left out and why. Compare it with the program's page.
- The program's rules come first. You confirm that they allow automated scans, and set the highest speed and the header that they ask for.
- It helps with the report. It shows what is missing, warns about passwords in the text, and sends the report to HackerOne only when you click.
It was tested with made-up programs, not with a real account yet.
## Client mode: a sealed workspace for each client
Choose a client, and a workspace opens with its own terminal, browser and files. Programs in it can't see the files of any other client.
- Nothing gets mixed up. Each client has its own downloads, browser logins and history.
- The records stay as they are. Programs in the workspace can read the scope, the log and the findings, but not change them.
- Screenshots file themselves. A picture that you take on a client's desktop goes into that client's folder, and the log gets its fingerprint.
- Find a picture by its words. Type an address or an error message, and the screenshots that show it stay. The text is read on your computer.
- ZAP, Burp Suite and Caido open inside it. ZAP is built in. Burp Suite and Caido install with one click, because their licence does not let us include them, and then appear here. Only ZAP has been tried so far.
- Closing it ends everything in it. The files are kept for the next time.
It keeps clients apart, but it is not a virtual machine. It uses the computer's network, and it does not check that a target is approved. Only disk encryption protects its files.
## Hakyon: an assistant that stays on your computer
Hakyon answers questions about the system, reads logs and files, suggests commands and drafts reports. The language model runs on your own computer with no network access, so your conversations are not sent anywhere.
- It asks first. Every command that it suggests and every scan needs your yes, and no setting turns that off. To answer questions about your computer, it can also look things up. That changes nothing, and you see each command.
- It stays in scope. Valcon's own code blocks targets outside the client's approved list. The model cannot change that list.
- It needs evidence. A finding is saved only if its evidence is in the recorded output of a real run, and you confirm it.
- You choose how hard it thinks. Low, medium or high effort trades speed for care. You can also download a larger model, or add one of your own.
- It leaves the strongest tools to you. It explains sqlmap, Metasploit, ZAP and BloodHound, but never runs them.
The model is Qwen3 4B, in a modified version called “abliterated” that refuses fewer requests. It is small and makes mistakes, so check its answers. It needs a computer with at least 8 GB of memory. On a 4-core computer without a graphics card, an answer takes 20 seconds to 2 minutes.
## Fahson: look before you open
Right-click a suspicious file and choose Inspect with Valcon. You get a report of warning signs, each with its evidence. The file is not opened, run, changed or sent anywhere.
Inspector understands Windows and Linux programs, Office documents, PDFs, archives and shortcuts. It looks for signs such as automatic macros, hidden scripts and misleading file names. Each check runs in a sealed space with no network and no access to your files, in case the file attacks the inspector itself.
It can't tell you that a file is safe, and every report lists what was not checked.
Inspector can also name known malware, inside archives too, with a database that works offline. A button in the report downloads it from ClamAV, about 113 MB. The report always shows how old it is.
## Ramlon: open it, then throw the computer away
Right-click a file that you don't trust and choose Open in a throwaway sandbox. It opens in a small virtual machine, and closing the window deletes that machine. For a web page, start Ramlon and paste the address.
- Your file stays as it is. Changes happen only in the machine's memory.
- A file gets no internet. A web page does, but it can't reach your computer, your network or a client's VPN.
- Nothing to download or update. The machine uses the programs that you already have.
It needs the processor's virtualization and about 3 GB of free memory. It is a strong wall, not a proof. So far it has run without the processor's help only, so its real speed is not known yet.
## Lokron: notes and evidence, locked
Each client gets an encrypted vault for notes, screenshots and files. It locks after 10 minutes without use, with the screen, and before sleep.
- Changes are noticed. A file that someone changed, shortened or swapped is refused.
- Evidence keeps its fingerprint. The vault records each file's SHA-256 when you add it, and compares it when you save a copy.
- Adding a file copies it. The original stays where it was, unencrypted.
- There is no second key. If you forget the password, the contents are lost.
The encryption comes from libsodium, a widely used library. An outside cryptographer has not reviewed the vault's design yet.
## Shabkon: what is on this network
See every device on a network that you may scan, with its name, maker and open ports. What is new since the last scan is marked.
- It asks first. It contacts only addresses that you approved. On another network it asks again, even when the addresses look the same.
- It only looks. It reads what a service says about itself. It does not log in anywhere or test for weaknesses.
- It is sealed off. The part that talks to devices has the network and nothing else, so a hostile device can't reach your files through it.
It has been tested on made-up networks, not on a real home or office network yet.
## Task Monitor: what is running
Press Meta+Esc for live charts of the processor, memory, network and disks, and the programs that use them most.
- Every program, with its background. See where it comes from, what it started, what is unusual about it and who it talks to. End it, or open its file in Inspector.
- Why it is slow. Processor shows each core, and whether programs wait for the processor, memory or the disk.
- Every connection. See which programs accept connections from other computers, how each connection is encrypted, and what is new or out of date. A history also keeps the short ones.
- Live traffic. A map shows which program talks to which computer, and how much it sends. Save it for your work notes. It covers only the traffic of your own computer.
## Darjon: your folders
Meta+E opens the file manager. Beside each file it shows what the file is, where a download came from, and whether its name fits what is inside.
- Nothing starts by surprise. When a file is really a program, Valcon asks before it opens.
- Small pictures are made in a sealed space. A hostile photo or PDF can't reach your other files.
- Room to work. It has tabs, two folders side by side, a terminal, and a search that can look inside files.
- Folders on a server. Type an address such as `sftp://server/folder`.
Physical disks and Windows shares have not been tried yet.
## Kalmon: text and code
Write notes, scripts and reports. It colors about 380 kinds of code.
- It shows what is hidden. Some characters are invisible, and some change the order in which you see a line. Attackers hide code with both. The editor marks these characters and leads you to them.
- Nothing gets lost. Changes that you did not save come back after a crash or a power cut.
- Search a whole folder. It also has tabs, two texts side by side, and a terminal.
- System files too. It asks for your password before it saves a file such as `/etc/hosts`.
It has no language servers, debugger or Git view.
## Nuskon: a second copy, encrypted
Connect a USB disk, open Nuskon and choose a passphrase, and the first backup starts. After that it backs up every day by itself, or as soon as the disk is connected again. Your own server works too, with SSH and BorgBackup on it.
- Encrypted before it leaves the computer. Nobody can recover a lost passphrase, so keep it in another place too.
- Bring back one file or everything. If a file changed since the backup, you get the old one beside it.
- It stays out of the way. Nothing runs between backups, and none starts by itself during a game or a heavy scan.
- Unplug the disk afterwards. Malware on the computer can't reach a disk that is not connected.
For the daily backup, the passphrase is kept in your home folder, where only your account can read it. So encrypt the computer's own disk too. A physical USB disk has not been tried yet.
## Matjon: more apps, with a click
Type an app's name, look at its pictures and choose Install. The store covers about 5,000 apps from Debian and Flathub.
- You see who made it. Each app says who packaged it and what it can reach on your computer.
- Security tools come from Debian. Other apps come from Flathub when their maker publishes them there.
- It knows Windows programs. Double-click an installer for Windows, and the store shows the same app for Valcon, or the closest one. The Windows version can run here too.
- It finds what you mean. “discrod” and “app to edit videos” both lead to the right app.
- It keeps Valcon whole. The store refuses to remove parts of the system.
About a third of the apps have no pictures. When you run Valcon from a USB stick, added apps are gone after a shutdown, unless you keep your files on the stick.
## Programs for Windows: many run here too
Double-click an installer or program for Windows. The store shows the same app for Valcon first, or the closest one. If you want the Windows version, press its button. The first time, that also gets Windows support, 113 MB.
- Each program has its own small Windows. It sees one folder of yours, `~/Windows`, and no other files. It can reach the network, the sound and the microphone.
- It tries on its own. If a program doesn't start, Valcon tries settings of older Windows versions, and remembers what worked.
- .NET comes along. Newer programs that need it get it by themselves, once, from Microsoft: 78 or 156 MB.
- They are apps like others. They appear in the Start menu, and My apps in the store removes them with everything they wrote.
Drivers, Microsoft's app packages and some large programs, such as the newest Office and Adobe's, don't work. Look at a file that you don't trust with Inspector or the sandbox instead. It came with the update of 24 December 2026 and was tried in a virtual machine, with 7-Zip and Notepad++ among others.
Matjon's page Hub takes such a file too, or the folder of a game: drop it there. It shows each step, and keeps what was said about a program that did not run.
## Programs downloaded for Linux
Double-click an AppImage or a `.deb` file. The store shows the same app from its own list first, if it has it, because that one is kept up to date. You can also use the file itself.
- AppImage, “Run it”: it runs in a sealed space of its own. It sees one folder of yours, `~/Apps`, and no other files. It can reach the network, the sound and the microphone.
- AppImage, “Run it with your files”: it runs without the seal, like any program that you start. Choose this only when you trust it.
- “Install this file” is for `.deb`, and asks for your password. Such a package can change everything on the computer while it is installed, so you must trust where it is from. The store refuses one that would replace a part of Valcon.
AppImages appear in the Start menu, and My apps in the store removes them with all that they keep. They get no updates by themselves. Packages for Fedora, snaps, and programs for a Mac or a phone can't run here. This came with the update of 25 December 2026.
## Move from Windows: bring your files along
Choose the Windows disk, then the person and what should come along: documents, pictures, music, videos, downloads, OneDrive and the bookmarks of your browsers. It finds Windows on this computer, on a second disk and on a USB disk.
- Nothing on the Windows disk changes. It is opened for reading only.
- BitLocker works too. It asks for the disk's password or recovery key, and doesn't keep it.
- Nothing gets replaced. A file that is there already stays, and the other one gets a number.
Saved passwords and programs stay behind. Files that are only in OneDrive's cloud are counted, not copied. It has been tried on made-up Windows disks, not on a real one yet.
## Lakton: photos and videos
Shows your webcam's picture, and takes photos and videos with Space. Photos go to `Pictures/Camera`, videos to `Videos/Camera`. The camera is on only while you see the window, or while it records.
In a virtual machine, hand the camera over first.
## Customize
Themes, wallpapers, windows, terminal and shortcuts in one place. The desktop chapter shows what it can do.
## Steam and Gaming
Choose Steam in the Start menu. The first time, one click gets it. After that it opens like any other app. No part of it is in Valcon before you ask.
- Your files stay out of reach. Steam and its games run in a sandbox and can't open them. They can still reach the network, the microphone and the camera.
- Game mode starts by itself. With each game you get full power, the screen stays on, and backups wait. It ends with the game. The switch is in Gaming, with the frame limit and the frame counter.
- An account just for games, if you want. It keeps games further away from your work. There you can also have Epic, GOG and Amazon games, Battle.net, the EA app, Ubisoft Connect, GeForce NOW, and the start for strict anti-cheat.
- Does my game run? Some online games refuse Linux, because their makers don't allow their anti-cheat here. Valcon looks a game up in a list of about 1,000 games, or recognizes it by its file, and shows the ways to play it. Players keep that list, so it can be wrong or late.
- Easy to remove. Remove Steam deletes it and its games.
Don't play while you are connected to a client's network or VPN, because games share it. Steam comes from Valve, in a package that the community makes. It was tested up to its sign-in window, and so were Battle.net and Ubisoft Connect. No real game has been run on Valcon yet.
## Graphics: the right driver for your card
This window shows the graphics cards in the computer and the driver that each one needs. It can add NVIDIA's driver, newer free drivers for AMD and Intel, and Blender for 3D work. Each can be removed again. For a computer that is newer than Valcon, it can add a newer Linux with newer drivers, and the standard one stays in the start menu. No real graphics card has been tried yet.
## For the rest of the day
Firefox, a terminal, a document viewer, an image viewer, a media player, a calculator and a screenshot tool are included. Python and Git are ready to use. The Apps page lists them all.
