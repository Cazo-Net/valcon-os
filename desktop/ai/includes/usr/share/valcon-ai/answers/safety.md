## Is a file from an e-mail or a download safe to open?
Keywords: attachment, mail, email, invoice, download, safe, virus, suspicious file, open, check, scan, word, pdf, zip, strange sender, phishing, dangerous, inspect, trust, dont trust, untrusted, unknown file, open safely
Nobody can promise that a file is safe, and a clean report doesn't prove it either. Look first, then open it apart from your files:
- Ask the sender in another way, such as by phone, if you didn't expect it.
- In Darjon, right-click it and choose Inspect with Valcon. A "Strong warning sign" means: don't open it.
- If you still need to see it, right-click it and choose Open in a throwaway sandbox. It gets no internet there, and everything is deleted when you close the window.

## I clicked a bad link or opened a bad file. What now?
Keywords: hacked, infected, virus, malware, clicked, phishing, link, trojan, compromised, stolen password, help, what to do, bad file, opened, ransomware
Go offline first: Meta+X, then flight mode, and pull the network cable. Then:
- Change the passwords that you typed there, from another device.
- Unplug the backup disk, so that malware can't reach it.
- Look at Settings, Security, Timeline, and at the notes under Worth knowing in Task Monitor (Meta+Esc).
Neither can prove that the computer is clean. Undoing an update doesn't clean your home folder. If you can't rule it out, install Valcon again and bring back only your documents.

## Does Valcon have an antivirus?
Keywords: antivirus, anti virus, virus scanner, windows defender, malware scan, clamav, real time protection, norton, kaspersky, scan computer, full scan, do i need
Not one that watches all the time, and there is no scan of the whole computer. Fahson checks the files that you choose, up to five at once. It also knows malware by name, but only after you download its database: open a report, choose the page Not checked, and press Download beside Malware database (more than 100 MB). It never updates by itself, so press Update there now and then. No match doesn't mean that a file is safe.

## Can I run a Windows program in the sandbox?
Keywords: exe, sandbox, test program, try unknown exe, msi, windows program, crack, malware test, setup, throwaway, wine, safely run, untrusted
No. Ramlon has only the programs that belong to the system itself. Windows support and apps from Flathub lie in your home folder, so they are missing there. "Run it" in Matjon keeps a Windows program away from your files, but it still has your internet, local network and microphone. That is not enough for a file that you don't trust. Use Inspect this file there, and if in doubt, don't run it.

## Why does a Word file not open in the sandbox?
Keywords: sandbox, word, docx, excel, office, libreoffice, no program, nothing opens, does not open, spreadsheet, flathub, throwaway, attachment
The sandbox has only programs from Debian packages. If you got LibreOffice from Flathub, it is in your home folder, and the sandbox can't see that. `sudo apt install libreoffice` adds Debian's version, which the sandbox can use. PDFs, pictures, texts and web pages need nothing more.

## Is it safe to open a link that I don't trust?
Keywords: link, url, website, phishing, web page, suspicious site, click, short link, scam, check link, sms link, fake page, browser
Use Ramlon: copy the link, start Ramlon from the Start menu, and press Open. The address is already in the field. The page runs in a small virtual machine that can't reach your files or your network. Don't type a password or card number there: the sandbox protects your computer, not what you hand to a fake page. The site still sees your internet address, or the one of your VPN.

## What does "Open it anyway" in Files mean?
Keywords: warning, open it anyway, the name says, but this is a program, hidden characters, fake pdf, double extension, pdf.exe, file asks, disguised, file ending
Stop there, unless you know the file. The name looks like a document, picture or film, but the file is a program, or the name has hidden characters or many spaces that hide its real ending. That is a common trick. Don't open it. Right-click it and choose Inspect with Valcon. If it came by mail, ask the sender in another way.

## I found a USB stick. Can I plug it in?
Keywords: usb stick, unknown usb, found, flash drive, pendrive, bad usb, rubber ducky, foreign stick, plug in, keyboard, safe, infected stick, thumb drive
Better not. A stick can pretend to be a keyboard and type commands. If you must: open Security and turn on security mode before you plug it in. New devices then stay off, and Security shows under Blocked USB devices what each one acts as. If a "stick" acts as a keyboard, don't press Allow. After you allow a real stick, its files can still be harmful: open them only in the throwaway sandbox. Security mode does more than this, such as turning off Bluetooth and printing.

## What stops working in security mode?
Keywords: security mode, lockdown, side effects, bluetooth gone, printer gone, printing, firefox upload, disadvantages, should i turn on, turn off, strict, hardening, problems
Quite a few things. It is meant for networks that you don't trust:
- Other computers can't connect to yours, also not on ports that you opened. The phone link stops.
- USB devices that you plug in later stay off until you press Allow in Security.
- Bluetooth and printing are off.
- The screen locks after 2 minutes.
- Firefox sees only Downloads: copy a file there before you upload it.
In Security, each part has a switch to leave it out. "Turn security mode off" puts everything back.

## Should I turn the firewall off?
Keywords: firewall, turn off, disable, blocked, port, allow program, windows firewall, game server, incoming, connection refused, exception, open port
No. The firewall is on from the start and stops only connections from outside. Browsing and downloads need no change. If another computer must reach one of your programs, open only its port: Settings, Security, Protection, turn on Advanced settings, then type the number under Open a port and press Allow. Press Close beside it when you no longer need it.

## Which ports are open on this computer?
Keywords: open ports, listening, listen, command, show, list, own ports, my ports, ss, netstat, lsof, tulpn, port in use, which program uses a port, services, exposed, reachable from outside, localhost
Two things decide it: which programs wait for connections, and what the firewall lets in.
- `sudo ss -tulpn` lists every waiting port with its program. `127.0.0.1` and `[::1]` answer only this computer. `0.0.0.0`, `*` and `[::]` answer other computers too, if the firewall lets them in.
- `sudo firewall-cmd --list-all` shows what the firewall lets in, under "services" and "ports".
Without a terminal: Task Monitor (Meta+Esc), Connections, says which programs accept connections from other computers.
To find open ports of other computers, use Shabkon, and only where you may scan.

## Can an app spy on my camera, microphone or files?
Keywords: app permissions, camera access, microphone access, spy, privacy, allow, revoke, location, block internet for app, which app, webcam, rights, listen
It depends on where the app comes from.
- Apps from Flathub: Settings, Security, App permissions, then Change beside the app. You can take away the internet, your files, devices, and sound together with the microphone. Close the app and open it again.
- Apps from Debian and ones that you installed from a `.deb` file can reach everything that you can. There is no switch for them, so install only what you trust.

## An app can't see my files or my folder
Keywords: flathub, flatpak, app cannot open file, folder missing, permission denied, documents not visible, second drive, add folder, access, save not possible, app permissions
An app from Flathub may only use the folders that it was given. Open Settings, Security, App permissions, press Change beside the app, then Choose beside Another folder. Close the app and open it again. Reset takes back all your changes to that app. Windows programs that you run in Valcon see only the folder `Windows` in your home folder, so copy the files there.

## How do I put a password on a file or folder?
Keywords: lock folder, encrypt file, password protect, hide files, private folder, secret, vault, bitlocker folder, usb encrypt, protect documents, secure, encryption, encrypt a folder, only one folder, single folder
Use Lokron (Meta+N). Make a vault with a password of at least 12 characters, then drop the files on its window. If you forget the password, everything in the vault is lost, and nobody can bring it back. Adding a file only copies it: the original stays where it was, readable. Delete it yourself, but on SSDs and USB sticks a deleted file is not always really gone. A normal folder can't get a password.

## Does Valcon remember my passwords?
Keywords: password manager, saved passwords, chrome passwords, import, keepass, bitwarden, browser passwords, windows passwords, store logins, transfer, csv
Lokron can hold them as encrypted notes, but it doesn't fill them in on websites. Firefox can save logins, and Matjon has the password manager KeePassXC. Move from Windows doesn't bring saved passwords along: in Windows, export them from your browser and import that file in Firefox. Everyone can read such a file, so delete it right afterwards.

## Can I use my fingerprint instead of the password?
Keywords: fingerprint, finger, windows hello, face, biometric, unlock, reader, login with finger, sudo, face recognition, pin, touch id
Only to unlock the screen. The login after a start and `sudo` still need your password, and there is no login with your face. To add a finger, open Settings, Security, Users, and press Open beside Fingerprint. If that line is missing, Valcon found no reader that it can use.

## Can the owner of the Wi-Fi see what I do?
Keywords: public wifi, cafe, hotel, airport, wlan, spy, owner, boss, see websites, dns, history, safe, open network, https, tracking, router
Partly. They can see which sites your computer looks up, and read what is sent without encryption. Two things help:
- A VPN: click the shield in the bar. The network then sees only the VPN, but the VPN's owner sees where your traffic goes.
- Without a VPN: Settings, Network, Internet, Advanced settings, Private name lookups. Quad9 or Cloudflare then sees the names that you look up. The network can still see the addresses that you connect to.

## Does the VPN or Tor make me anonymous?
Keywords: anonymous, vpn, tor, hide ip, private browser, incognito, trace, invisible, dark web, onion, police, tor for all programs, tracked, ip address
No. The VPN's owner sees where your traffic goes, and websites know you as soon as you sign in. Only the window that Private Browser opens uses Tor. Your other programs and your scans never do. For more protection against being recognized, use Tor Browser itself: Private Browser's start page has the link, because Valcon doesn't include it.

## Does Valcon send my data anywhere?
Keywords: telemetry, spying, tracking, data collection, privacy, phone home, cazo, microsoft, send data, cloud, usage data, upload, account, reports
Not your files or what you do. The assistant, Inspector and Vault work on your computer. Some parts do contact a server, which then sees your internet address:
- Updates and Matjon ask Debian and Flathub. They can see which app you look at.
- After you join a network, Valcon asks Debian's server for one page, to notice a sign-in page. Switch it off with Notice sign-in pages, in the advanced settings of Network, Internet.
- A problem report is only a file. Nothing sends it.
Websites and other programs follow their own rules.

## Did somebody use my computer while I was away?
Keywords: timeline, history, who logged in, wrong password, event viewer, intruder, someone used, usb plugged in, log, changes, last login, spy, suspicious
Settings, Security, Timeline shows part of it: wrong passwords, starts, USB devices that were plugged in, new accounts, programs installed, and commands run as administrator, for the last 30 days. It doesn't show which files somebody opened, and only an administrator sees everything. Next time, lock the screen with Meta+L before you leave.

## What is this unknown program that is running?
Keywords: task manager, unknown process, suspicious process, what is running, malware, background, end task, connection, uses internet, monitor, ctrl alt del, process
Press Meta+Esc for Task Monitor, open Programs and choose it. You see where it comes from, how it was started and who it talks to. "Inspect its file" checks its file. "End" closes it, but what isn't saved in it is lost. Programs of the system can't be ended there, and with "Show system programs" you will see many: unknown doesn't mean bad. Malware with full rights can hide from any monitor.

## How do I send files to my phone?
Keywords: phone, android, iphone, transfer photos, airdrop, quick share, kde connect, bluetooth, send file, whatsapp, sync, mobile, smartphone, phone link, from my phone, to the computer, to the pc, receive, get photos off, app for my phone, valcon app, phone app, app for phone, android app, iphone app, companion app
With the phone link. It has not been tried with a real phone yet.
1. Install KDE Connect on the phone. Both must be in the same network.
2. Settings, Network, Phone: turn on Phone link, and leave it allowed only for your home network.
3. Press Connect beside the phone. Accept only if both show the same code.
4. Press Send files.
In security mode the link is closed.

## How do I open a shared folder of another computer?
Keywords: network drive, shared folder, nas, smb, samba, windows share, server, network neighborhood, map drive, sftp, connect, lan, home network
In Darjon, press Ctrl+L and type the address: `sftp://server/folder` for a server with SSH, or `smb://server/folder` for a Windows share or a NAS. Windows shares have not been tried yet. Careful: a server has no trash, so what you delete there is gone for good. The other way round, other computers can't open your folders: Valcon comes without a server for that, and its firewall refuses connections from outside.

## How do I uninstall an app?
Keywords: uninstall, remove app, delete program, control panel, add or remove programs, get rid of, deinstall, my apps, clean up, windows program, appimage, completely, program, entirely, fully, delete a program
Open Matjon, choose Updates and look under My apps. Click the app, press Remove, then Yes, remove it. For programs for Windows and for AppImages, what they keep in their own space is deleted too, so save your work first. Without a Remove button, Valcon needs the app. For a tool that you installed in the terminal, use `sudo apt remove NAME`.

## Can I use Microsoft Office or Photoshop?
Keywords: microsoft office, word, excel, powerpoint, office 365, photoshop, adobe, acrobat, outlook, install office, alternative, libreoffice, gimp, premiere, lightroom
No, the newest Office and Adobe's programs don't run here. Type their name in Matjon, and it shows the closest apps: LibreOffice or ONLYOFFICE for Office, GIMP or Krita for Photoshop, Thunderbird for Outlook. Double-click a Word or Excel file, and the store offers the right app. A complicated layout can look different there, so keep a copy of the original, and send a PDF when the look matters.

## A .deb file from a website won't install
Keywords: deb, install this file, dependencies, unmet, ubuntu package, does not fit, chrome, discord, dpkg, package error, refused, rpm, linux installer, needs parts
Take the app from Matjon if it is there: that version fits and gets updates. The store refuses a `.deb` file that would remove something or replace a part of Valcon, that is made for another processor, or that needs parts which Debian doesn't have. That often happens with packages made for Ubuntu. Don't force it with `dpkg -i`: that goes past Undo, and can leave the system half broken. Look for an AppImage or a version for Debian 13. Files that end in .rpm never work here.

## How do I edit, merge or split a PDF?
Keywords: pdf, merge pdf, split, delete page, rotate, fill form, sign pdf, combine, adobe reader, acrobat, edit pdf, annotate, highlight, pages
Two programs for that are included:
- PDF Arranger puts several PDFs together, splits them, and turns or removes pages. Save the result under a new name, so that the original stays.
- Document Viewer (Okular) opens PDFs, fills in forms, and adds notes and marks.
Neither changes the text inside a PDF. Ask for the original document, or open the PDF in LibreOffice Draw, where the layout can shift. Don't open a PDF from a stranger there: right-click it and choose Open in a throwaway sandbox.

## How do I record my screen as a video?
Keywords: screen recording, record screen, video, capture, obs, xbox game bar, screencast, film, tutorial, snipping tool, screen recorder, gameplay
Press Meta+Shift+R and choose an area. Or open Screenshot from the Start menu and choose Recording. The film is saved as soon as you stop. Look before you share it: messages that pop up, names of clients and passwords are in the film too. Turn on do not disturb first, in the quick panel with Meta+X. For streaming or several sources, get OBS Studio in Matjon.

## A program froze. Will I lose my work?
Keywords: frozen, not responding, hangs, stuck, crash, force quit, end task, kill program, ctrl alt del, unsaved, freeze, task manager, game frozen
What you didn't save in that program is lost when you close it, so wait a minute first if it may only be busy. Then press Meta+Shift+Q. It asks before it closes the app, and your other apps stay open. "Keep it open" leaves it alone. Kalmon is an exception: it brings back texts that were not saved. Don't use Meta+Ctrl+Esc for this: it ends the window that you click without a question.
