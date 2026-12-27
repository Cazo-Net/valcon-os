# Security and privacy
## What protects you and your client
- Permission first. Recon and the assistant work only inside a written scope, with dates and exclusions.
- Dangerous things are kept apart. Suspicious files, scans and the language model each run in a sandbox: a closed space that limits what a program can see and do.
- Rare drivers stay out. Any program can make Linux load a driver. Valcon stops that for 65 that hardly anyone uses, such as SCTP. `sudo modprobe sctp` loads one until the next start.
- Services get fewer rights. Bluetooth and printing read what other devices send. If one is taken over, it can't reach your disks.
- There are records. Recon and the assistant write down what ran for each client, so a report can point to real evidence.
- Client files belong on an encrypted disk. The workspaces in Recon are separate for each client, but not encrypted one by one. So turn on disk encryption when you set up Valcon, because it is off unless you choose it. For notes and evidence there is the encrypted vault.
CAZO reviews Valcon's security before the download opens. No system can promise that it has no weaknesses.
## Security mode
One click for the days when you hold a client's data in a network that nobody trusts, and one click back. Open Security.
- Strict firewall: No other computer can start a connection to this one: Reverse shells, listeners, file sharing
- No new USB devices: What you plug in later stays off until you allow it: USB sticks, phones and adapters, until then
- Quick screen lock: After 2 minutes, and after sleep: Watching a long scan. It goes on behind the lock
- Bluetooth and sharing off: Bluetooth, printing, discovery and remote login stop: Bluetooth headphones, network printers
- Tighter system core: Programs can't look into each other: `gdb` without `sudo`
- Firefox locked in: It sees only its own settings and Downloads: Uploading files from other folders
You can leave out any part. It makes attacks harder, but no setting makes a computer impossible to break into. If it locks you out, there is a way back.
## Timeline: what changed on this computer
Under Security in Settings, the timeline lists the last 30 days: programs installed, updated and removed, USB devices, wrong passwords, new accounts and commands run as administrator.
- New devices stand out. A USB device that was never there before is marked, and so is one that works as a keyboard.
- You can go back. Where Valcon kept the system from before a change, a button leads to the undo.
## What each app can reach
The page App permissions shows what each app from Flathub can reach, with a switch for each: internet, files, devices, sound and microphone. Apps from Debian are not listed, because they can reach everything that you can.
## Privacy switch: VPN, block and Tor
The shield in the bar opens it. Everything is off until you turn it on.
- VPN. Use the WireGuard or OpenVPN file from your provider or your client. The shield shows a check mark only when all traffic goes through it.
- Block. When you turn it on, nothing leaves outside the VPN, even if the VPN drops or the computer restarts.
- Private browser. A separate Firefox whose only way out is Tor. It forgets everything when you close it. Your scans never go through Tor.
Neither makes you anonymous, and the window says so. A commercial VPN and the real Tor network have not been tried yet.
### Private name lookups
Every web address is looked up first, and the network's owner can read which. In the advanced settings of Internet, you can send these lookups encrypted to Quad9 or Cloudflare, which then sees them instead. It is off until you choose one. A VPN keeps its own.
## What leaves your computer
- Hakyon, Fahson and Lokron: Nothing
- Nuskon: Nothing with a USB disk. With your own server, encrypted copies, only to that server
- Matjon: What you look at and install, to Flathub and Debian
- Scans: Traffic to the targets you approved, and questions about names to public sources
- CAZO EASM: The domain name you choose, each time you ask
- Your phone: Files and messages, only to a phone that you connected and in networks you allow
- Updates: A request to the update servers, as on any Debian system
- The installer: Nothing. It doesn't look up where you are
Valcon sets Firefox not to send usage data to Mozilla. Other applications follow their makers' own privacy rules.
## What is open, and what is private
- : The operating system, its design and its apps: The Stan and Depo engines
- : The scripts that build and test it, so that anyone can build Valcon: This website and the update server
- : The `valcon scan` command: Signing keys and passwords
## The licence
GPL 3.0 lets anyone use, study, change and share Valcon. Whoever shares a changed version must share its source code under the same licence. The licence doesn't cover the CAZO and Valcon names and logos, so a changed version needs its own.
Debian, KDE Plasma, the security tools and the language model keep their own licences.
## Report a weakness
Report it privately on GitHub. You need an account there, and only CAZO sees what you write. Please don't put the details of a weakness in a public issue. What to write is in the repository.
