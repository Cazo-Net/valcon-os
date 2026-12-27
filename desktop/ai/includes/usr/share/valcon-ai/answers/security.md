## Can I test a website without permission?
Keywords: legal illegal allowed permission law crime hack website hacking someone else ex friend school company without asking contract authorised authorized scan any site, scan any website i want, ddos, attack, crack a neighbours wifi, allowed to scan
No. Use the security tools only on systems whose owner gave you written permission. Your own computer and your own network count, and so does a bug bounty program, but only for what it lists as in scope. Recon asks for the written permission, the targets and the dates, and refuses everything else. A tool that you start in a terminal checks nothing: there you are responsible for every address that you type.

## Does the terminal stop me from scanning the wrong target?
Keywords: scope check terminal nmap by hand wrong address typo out of scope mistake protect stop block client mode browser enforced accident
No. Only Nazron, the assistant's scans and the network scanner check a target against the approved scope. In a terminal or a browser, also inside Client mode, a tool does exactly what you type. So look at the address and at every list of names before you press Enter. If the scope matters more than the freedom, start the scan from Recon.

## The client approved a new target. How do I add it?
Keywords: add target change scope edit scope.toml extend new domain subdomain ip range end date extend dates client changed approval more hosts, out of scope error, says out of scope, target not approved, refused target, change the scope of a client
Get the approval in writing first. Then open `~/engagements/NAME/scope.toml` with Kalmon, add the name to `targets`, for example `targets = ["example.com", "*.example.com"]`, and save. `*.example.com` covers the subdomains only, so list `example.com` too. Dates look like `end = 2027-01-31`.
- In Recon, press "Scan again".
- In a chat with the assistant, type `/scope`.
There is no button for it in Recon.

## Do the tools leak my client's names? What did Valcon change?
Keywords: default settings changed different kali defaults dns leak public dns google cloudflare interactsh oast callbacks telemetry privacy tools send data names
Some of these tools tell outsiders about your targets when you install them yourself. Valcon sets them up differently:
- naabu, dnsx, httpx, katana and nuclei ask this computer's own DNS servers, not public ones. `-r` names others.
- Nuclei's hidden callbacks through public servers are off.
- ZAP starts with `-notel`, so it sends no usage data to its makers.
Amass still asks public DNS servers. Amass, Subfinder and gau ask public sources, because that is their job.

## Why does Nuclei miss blind weaknesses here?
Keywords: nuclei interactsh oast blind ssrf out of band oob callback missing no results different than kali findings fewer nuclei_callbacks iserver
Because Valcon turns off Nuclei's callbacks. To find such weaknesses, Nuclei uses public servers (`oast.*`), and these would see your client's host names. If the client agrees, turn them on for one run by hand: `NUCLEI_CALLBACKS=1 nuclei -u https://example.com`. `-iserver` names a server of your own instead. In Recon and in the assistant's scans, they always stay off.

## Can taking screenshots of websites leave the scope?
Keywords: headless browser screenshot gowitness httpx -screenshot katana -headless chromium redirect third party requests out of scope pictures of sites
Yes. Gowitness, `httpx -screenshot`, `katana -headless` and `nuclei -headless` open pages in a real browser. It follows redirects and loads pictures and scripts from other hosts, also when Katana is told to stay on one name. Don't use them where the rules forbid any request elsewhere. They use Valcon's Chromium, so nothing has to be downloaded. Start Gowitness without `sudo`, because only then does its browser keep its own protection.

## Nmap or Naabu, ffuf or Gobuster: which should I take?
Keywords: which tool best compare difference between port scanner nmap naabu ffuf gobuster dirsearch john hashcat subfinder amass zap burp choose better beginner
Each pair does a similar job, so start with the easier one.
- Ports: Naabu for a quick look, Nmap for the versions and for UDP.
- Hidden pages: dirsearch brings its own list. Gobuster is simple, ffuf fits any part of a request.
- Names: Subfinder is quick, Amass is slow and thorough.
- Passwords from hashes: John uses the processor, Hashcat is made for a graphics card.
`valcon-tools` lists all of them, and `valcon-tools nmap` shows the first commands of one.

## I clicked a tool and only a black window opens
Keywords: tool does not open no window gui black window terminal konsole start menu nmap sqlmap nothing happens how to use command line where is the program
That is right. Most of the security tools have no window of their own. The terminal that opens says what the tool is for and shows a few commands: replace `example.com` with a target that you may test, and press Enter. The same help comes with `valcon-tools NAME`, and all options with `--help`. ZAP and Wireshark have real windows, and BloodHound opens in the browser.

## Where are the password lists? Is rockyou included?
Keywords: rockyou.txt rockyou wordlist password list passwords dictionary seclists john hashcat where path usr share wordlists kali
rockyou is not included, but two lists of common passwords are. They are in `/usr/share/seclists/Passwords/Common-Credentials/`:
- `xato-net-10-million-passwords-100000.txt`: the 100,000 most common
- `xato-net-10-million-passwords-1000000.txt`: one million
You can use a list of your own from any folder. Lists for web paths and subdomains are in `/usr/share/seclists/Discovery`. The very large ones, over 10 MB, were left out.

## What does "Get Caido" or "Get NetExec" do?
Keywords: get caido get netexec nxc crackmapexec one click install tool add safe checksum maltego download why not included licence
It downloads the program, which Valcon may not pass on, and installs it for all users. It needs the internet and asks for your password.
- Get Caido takes the maker's own package and compares it with the published checksum. If they differ, nothing is installed.
- Get NetExec downloads about 200 MB with fixed, checked versions. Start it with `nxc`.
- Get Maltego only opens the maker's download page.
The two installs were not part of Valcon's own test of the tools.

## Wireshark shows no network cards or says permission denied
Keywords: wireshark no interfaces permission denied capture tshark dumpcap group second account sudo not working sniff packets traffic
Only accounts in the group `wireshark` may capture. The account from the installation is in it, a second one is not. To allow another account, type `sudo usermod -aG wireshark NAME` and let that person log in again: they can then read the traffic of this computer, passwords included. In a sealed workspace of Client mode, captures don't work. Take them outside.

## Does Recon attack the client as soon as I press Start scan?
Keywords: recon start scan what happens safe dangerous touch noisy approval test hosts confirm crash server break production first step
No. "Start scan" only asks public sources and DNS for names. Then Recon shows the hosts, and nothing connects to them until you press "Test ... hosts". From then on it opens ports, loads pages and sends test requests, and the client's monitoring may notice. Checks marked as able to crash a service or to guess passwords are always left out. No test is free of risk, so agree on a time with the client.

## Quick or Full: which scan should I choose?
Keywords: quick full depth checks how long hours recon scan time speed requests a second ports 100 1000 slow faster low severity
Start with Quick. It looks for exposed files, unsafe settings and weaknesses that are being exploited now, of medium severity or higher. At the usual 50 requests a second it takes several minutes for each host. Full runs the checks of all severities and can take hours. "Ports" offers the 100 or 1,000 most common, and "Requests" sets the speed: lower it for a weak server. If Recon reports nothing, that does not prove that a system is secure.

## What happens to my old results when I press Scan again?
Keywords: scan again overwrite lose results history previous scan old data deleted stop scan pause resume continue recon new since
The findings that you confirmed stay. The list of hosts and issues starts from zero, and the earlier one is kept in the client's folder as a file whose name begins with `recon-` and its date. After the scan, Recon shows what is new since the one before. "Stop" ends a scan and keeps what it found so far. A stopped scan can't go on where it was: "Scan again" starts from the beginning.

## Recon says that a client is already open in another window
Keywords: already open in another window busy locked cannot be opened client recon workspace vault stuck can't open
One client can be open in only one Recon window, so that two scans don't mix their results. Look for the other window, also on the other virtual desktops, and close it. A sealed workspace and a vault can each be open only once too, but Recon and the sealed workspace of the same client can be open together. The lock ends with the program, so there is no file to delete.

## Why did Recon leave out a host?
Keywords: left out not tested host missing points to a private address excluded address no address too large not approved subdomain skipped recon hosts table
The table "Hosts" says why.
- "Points to a private address": it leads into an internal network. List that address in `scope.toml` if the client approved it.
- "Points to an excluded address": the client ruled that address out.
- "No address": the name leads nowhere now.
- "Too large to scan at once": a network with more than 1,024 addresses. Split it in `scope.toml`.
Names that are not in the scope are never tested. The overview lists them.

## My report has no findings
Keywords: empty report pdf no findings confirmed issues missing add to report checked lead recon report is empty where are my results
Recon puts only confirmed issues in the report, because a scanner is often wrong. Open an issue, check it by hand, press "I checked this. Add it to the report", describe it in your own words and press "Add it". Then press "Report". For something that no scan reported, choose "Report", then "Add a finding of your own". Its address must be in the scope too.

## Why does Recon want me to look at lines before the PDF?
Keywords: look at these lines first i checked this stars asterisks password token cookie masked hidden report pdf blocked secrets redact
Because these lines may hold a password, token or cookie, and a report goes through many hands. Read them, open the finding if something must be covered, then tick "I checked this" and press "Create PDF". Valcon replaces passwords that it recognizes with stars, but it misses some forms, and it can't read pictures. So look at every picture yourself. It asks again only when these lines change.

## Can I get the report as a Word file, or change its look?
Keywords: report word docx pdf edit change logo company name colour brand template markdown customize summary export format
Not as Word: Recon makes a PDF. In the panel "Report", you can change the summary, your company, name, contact, colour and logo, and create it again. An earlier PDF is never replaced: each gets its own number in the client's folder. For a text that you can edit freely, type `/report` in a chat with the assistant in that client's folder. It writes a draft as a Markdown file, such as `report-1.md`.

## The client fixed a weakness. How do I show that?
Keywords: retest fixed repaired remediation client patched mark as fixed remove finding delete finding false positive wrong recon report f2 number
Test it again first. In Recon press "Report", open the finding, tick "Fixed. I tested it again" and press "Save it". The new report then shows it as fixed. If a later scan reports it again, Recon warns you. If the finding was wrong, open it and press "Take it out of the report": this deletes its text. The other findings keep their numbers, so the client's notes still fit.

## My screenshot didn't land in the client's folder
Keywords: screenshot missing wrong folder client mode evidence pictures not filed spectacle recording add picture to report screen capture
A picture goes to the client only if the sealed workspace is open and that client's own virtual desktop is in front. Otherwise it is in `Pictures/Screenshots`. To use it in a finding, press "Add a picture..." in the form of that finding: Recon copies it into the client's folder. Delete the first one yourself if it shows client data. PNG, JPEG, WebP and BMP work there, recordings don't.

## How do I get files into or out of a sealed workspace?
Keywords: copy file into client mode export files out of workspace add files inbox work folder download transfer usb share sealed cant see my files
Into it: press "Add files" in the window of Client mode. In the workspace, the copies are in `client/inbox`, where they can only be read. Out of it: save your work in `client/work`, and open `~/engagements/NAME/work` in your normal Darjon. Downloads stay in the client's own home folder, `~/engagements/NAME/home`. Don't run programs from these folders outside the workspace, because a hostile page may have left them there.

## Are the client's files in Client mode encrypted?
Keywords: encrypted sealed workspace encryption client mode stolen laptop secure data protect engagements folder private read by others
No. "Sealed" means that programs of one client can't see the files of another. The files lie readable in `~/engagements/NAME`, so anyone who takes a disk that isn't encrypted can read them. Protect them with disk encryption, which you choose when you install Valcon. For the most sensitive notes, open "Vault" in the window of Client mode: that part is encrypted with a password of its own.

## Does each client get its own VPN or IP address?
Keywords: vpn per client separate ip address network shared client mode two clients same ip isolate internal network virtual machine malware
No. All workspaces share this computer's network, so every client sees the same address, and a VPN to one client can be reached from the workspace of another. Work for one client at a time while such a VPN is on, and disconnect it afterwards. A sealed workspace is not a virtual machine either. Don't start malware in it: for a suspicious file, use Ramlon, outside the workspace.

## Recon or Vault won't start inside the sealed workspace
Keywords: runs outside the client's workspace valcon-recon command not working sealed terminal client mode vault assistant error open it from
That is on purpose. In the sealed terminal, `valcon-recon` only says that it runs outside the workspace. Go to the window of Client mode, and press "Recon", "Assistant" or "Vault" there. They open for the same client. This way, a program that was taken over inside can't change the scope, the log or the findings. `sudo` doesn't work in there either, so run what needs an administrator in a normal terminal.

## How do I delete a client's data when the job is over?
Keywords: delete client remove engagement erase wipe data after project contract end cleanup folder get rid of old client gdpr
Deleting can't be undone, so save the report first. Valcon has no button for it. Close the client in Recon and Client mode, then delete the folder `~/engagements/NAME` in Darjon and empty the trash. Its scope, log, findings, pictures, reports and its own vaults are gone with it.
Think of what lies elsewhere: a vault in `~/Vaults`, your backups, `~/.local/share/sqlmap/output`, and pictures in `Pictures`. On an SSD, deleting doesn't reliably destroy a file.

## I can't find a client's vault in Lokron
Keywords: vault missing not in list lost vault client vault where disappeared empty list open another folder evidence notes gone
It is probably still there. Lokron from the Start menu lists only the vaults in `~/Vaults`. A vault that you made from the window of Client mode is in `~/engagements/NAME/vaults`. Open Client mode, choose the client and press "Vault". Or press "Open another folder" in Lokron and choose the vault's folder, the one with the file `vault.json`.

## Can I move a vault to another computer or share it?
Keywords: copy vault transfer share vault colleague another computer usb send vault password backup move evidence hand over
Yes, a vault is a folder. Lock it first, then copy the whole folder from `~/Vaults`. On the other computer, which needs Lokron too, press "Open another folder". Tell the password in another way than the files. Whoever knows it can read everything and change it. If you got a vault from someone, choose More, then "Change password", before you add anything. Older copies still open with the old password.

## Can the assistant hack a site or run a scan for me?
Keywords: ai hack for me run scan automatically assistant sqlmap metasploit exploit do it itself attack can it autonomous agent pentest
It can suggest scans, but only in a client's folder, only for approved targets, and each one waits for your yes. It can start subfinder, dnsx, naabu, fingerprintx, httpx, testssl, katana, ffuf and nuclei. It never runs sqlmap, Metasploit, ZAP, BloodHound or Nmap: it explains them, and you run them. Open a client with `valcon-ai chat NAME`. No setting removes the question.

## Can the assistant see the files of my other clients?
Keywords: ai read client files privacy confidential other client access data assistant sees vault log evidence nda secret
Not while a client is open: then the other folders in `~/engagements` and everything in `~/Vaults` stay closed to it. Without an open client, it can read a file that you name, and it asks before it reads one that you didn't. It runs on this computer without a network, so nothing is sent anywhere. So open the client first, with `valcon-ai chat NAME` or "Assistant" in Client mode.

## The assistant's scans are too fast for the server
Keywords: rate limit slower scan speed requests per second assistant ai too many requests blocked banned 429 throttle gentle
Lower the limit: `valcon-ai set rate_limit 10` allows at most 10 requests a second. It starts at 50. testssl and fingerprintx have no speed limit, so leave them out if the server is weak. Recon has its own setting: "Requests", in the panel where you approve the hosts. For a tool in a terminal, set it yourself, for example `nuclei -rl 10`, `ffuf -rate 10` or `nmap --max-rate 10`.

## Can I do bug bounties without an API key?
Keywords: bug bounty no api key hackerone bugcrowd intigriti yeswehack other platform paste targets csv without account private program
Yes. Open "Start a bug bounty", press "A program without a key", enter the program's page or name, and paste what is in scope and out of scope. For HackerOne you can open its CSV file instead. Check the result against the program's page. Without a key, Valcon can't tell you about changes or send the report: it copies the text, and you paste it into the program's form. A key works only for HackerOne and Bugcrowd.

## A bounty target shows as left out or unclear
Keywords: bug bounty left out because it is not clear target missing wildcard mobile app api path scope wrong add target program decide these yourself
Valcon leaves out what it can't read as a plain host, and gives the reason. Examples are a single page of a site, `api-*.example.com`, or shared domains such as `*.github.io`. If one page of a host is out of scope, the whole host is left out, because Recon tests whole hosts. Read the program's page. Only if the whole host may be tested, add it to `scope.toml` in the workspace yourself. Apps, source code and devices are listed, but you test those by hand.

## Can I take back a report that I sent to HackerOne?
Keywords: undo sent report hackerone withdraw delete cancel wrong report sent twice did it arrive bugcrowd send submit
No, Valcon can't take it back, so read "How it will read" first. Before sending, you must tick "I repeated these steps myself, and they work". Pictures are added on HackerOne's page afterwards. If the connection breaks on the way, look at your reports on HackerOne before you answer "It is there" or "It is not there", or it may be sent twice. Sending has only been tested with a stand-in server, not with a real account.

## How do I remove my HackerOne or Bugcrowd key?
Keywords: delete api key token hackerone bugcrowd forget key remove account log out where stored safe revoke leaked
Open "Start a bug bounty", choose the platform under Programs and press "Forget the key". This deletes it from this computer only. If the key may have leaked, revoke it on the platform's website too. Valcon keeps a key in `~/.config/valcon-recon/`, in a file that only your account can read, and sends it only to that platform. Scans and sealed workspaces can't see it.

## Which program cracks NTLM hashes? John doesn't load them
Keywords: ntlm nt hash hashes crack cracking john the ripper no password hashes loaded hashcat active directory windows domain ntds dump mode 1000 netntlmv2 5600
Hashcat. The John in Valcon is Debian's own version, which doesn't know NTLM.
- NTLM hashes from a Windows network: `hashcat -m 1000 hashes.txt words.txt`
- Put only the hash on each line, 32 characters. From a line such as `name:1001:LM:NT:::` that is the fourth part.
Two lists of common passwords are in `/usr/share/seclists/Passwords/Common-Credentials/`. Do this only with hashes from a test that you are allowed to do.

## Archive a client when the job is done
Keywords: archive client, close engagement, finish client, done with client, put away client, hide client, old client, store client, keep client after job, retire client
Valcon has no archive button. A client's folder simply stays in `~/engagements` and is never scanned unless you open it in Recon or Client mode.
To set one aside, close it everywhere, then move its folder out of `~/engagements` in Darjon; Recon and Client mode then stop listing it, and you can move it back later. For long-term keeping, copy the folder to encrypted storage, since the folder itself is not encrypted.
To erase a client for good instead, delete its folder and empty the trash.

## Will Recon touch anything outside the scope?
Keywords: out of scope, outside scope, safe targets, scope enforced, hit wrong host, leak, third party, only approved, does recon stay in scope, excluded hosts, accidental scan
No. Recon checks every target against the client's `scope.toml` before each command and reads the file again each time. Names that point to an excluded or private address are left out, and names not in the scope are never tested. The look-up phase only asks public sources and DNS.
Two cautions: the headless browser steps that take screenshots can load pictures and scripts from other hosts a page links to. And in Client mode's own terminal and browser nothing checks the scope, so there you answer for every address.

## Make a report with only the high findings
Keywords: report only high, filter severity, exclude low findings, high only report, hide low findings, executive report, severity filter, just critical, remove findings from report
Valcon's PDF has no severity filter: it includes every finding you confirmed, sorted most serious first. So to show only the serious ones, confirm and add only those, and leave the lower issues as leads.
If low findings are already in, press **Report**, open each one and press **Take it out of the report**. That deletes its text, so save it elsewhere first; the issue stays in the list as a lead and you can add it again.
The summary at the top is yours to word for managers.

## Edit a finding that has the wrong severity
Keywords: change severity, wrong severity, edit finding, fix cvss, lower severity, raise severity, reclassify, change critical to medium, edit report finding, adjust rating
Change it in the finding itself; no data is lost. Press **Report**, open the finding, pick the right level in the **Severity** list, and press **Save it**. The report then sorts and counts it under the new level.
For a bug bounty draft, open the report under **Reports** and change **How serious it is** there.
The CVE, CWE and CVSS values a check reported are the author's and shown as they are. Valcon calculates no score, so the severity is yours to set.

## Hashcat doesn't see my graphics card
Keywords: hashcat no device, hashcat gpu not found, no opencl, hashcat cpu only, cuda, rocm, amd hashcat, nvidia hashcat, backend, no devices found, intel compute
Hashcat reaches a card through the driver's compute support, so install the driver in **Graphics**.
- NVIDIA: `sudo valcon-graphics install nvidia` (or `nvidia-580` for a GTX 750 to 1080) brings CUDA and OpenCL with it. Restart.
- AMD: add **AMD's runtime** in **Graphics** (230 MB), which gives the card for computing. Restart.
- Intel and cards without a driver: only the processor.
Check with `hashcat -I`. With no card at all, run `valcon-hashcat-backend` once (about 600 MB) for the processor backend.

## Crack a WPA handshake with Hashcat
Keywords: wpa, wpa2, wifi password, handshake, hccapx, 22000, 2500, hcxtools, pmkid, aircrack, wifi crack, wpa handshake hashcat
Only on a network whose owner authorised the test. Hashcat cracks a WPA or WPA2 handshake in mode 22000: `hashcat -m 22000 handshake.hc22000 words.txt`.
First convert the capture to that format with `hcxpcapngtool`, from the `hcxtools` package, which Valcon does not include: `sudo apt install hcxtools`. Capturing the handshake needs monitor-mode tools such as `aircrack-ng`, also not included (`sudo apt install aircrack-ng`).
Two password lists are in `/usr/share/seclists/Passwords/Common-Credentials`.

## Set up Burp Suite with the browser
Keywords: burp, burpsuite, portswigger, proxy, intercept, browser proxy, ca certificate, 8080, set up burp, burp browser, mitm, proxy certificate
Valcon does not ship Burp Suite; its licence forbids that. Install it from Matjon or its maker's installer in your home folder or `/opt`, and its button then appears in Client mode.
Easiest is Burp's own browser: in Burp open **Proxy**, **Intercept**, **Open Browser**, which is already pointed at Burp. To use your own Firefox instead, set its proxy to `127.0.0.1:8080` and install Burp's CA certificate from `http://burp`.
ZAP also uses port 8080, so don't run both at once; give the second one another port.

## Burp Suite or ZAP: which should I use?
Keywords: burp vs zap, which proxy, caido, best web proxy, burp or zap, owasp zap, intercepting proxy, beginner proxy, compare burp zap, web app tool
Start with ZAP: it is built into Valcon, free and open, and opens in Client mode with nothing to install.
- ZAP: a full web proxy and scanner, ready at once.
- Burp Suite: the common choice in the trade. Its licence means you install it yourself; Community is free, the scanner needs the paid Professional.
- Caido: a lighter, newer proxy, installed with one click from the tools menu.
All three open inside Client mode for the chosen client, and listen on port 8080, so run one at a time or change the port.

## Connect to the client's VPN
Keywords: vpn, wireguard, openvpn, connect vpn, client vpn, import vpn, ovpn, conf file, tunnel, vpn config, join client network, vpn file
Click the shield in the bar to open Privacy, or run `valcon-privacy import FILE.conf`. Use the WireGuard or OpenVPN file that your client or provider gave you, then turn the VPN on.
For a VPN that only reaches one client's network, the shield shows an exclamation mark; that is normal, because not all of your traffic goes through it.
Work for one client at a time with such a VPN on, and disconnect it afterwards, since every workspace and game on this computer shares the network.

## Capture traffic from my phone
Keywords: phone traffic, capture phone, sniff phone, mobile traffic, wireshark phone, mitm phone, intercept phone app, android ios traffic, proxy phone, tap phone
Wireshark and `tshark` capture only this computer's own network cards, not another device's. Valcon has no feature for a phone.
To see a phone's web traffic, set the phone's proxy to this computer and run a proxy such as ZAP, Burp Suite or Caido, then install that proxy's certificate on the phone. Do this only with the owner's permission and in scope.
To capture at the packet level, route the phone's connection through this computer (a shared connection), then capture that card in Wireshark.

## Send evidence to the client safely
Keywords: send evidence, share report, deliver findings, send findings, secure transfer, encrypt evidence, hand over report, send pdf securely, give client files, transfer report
Encrypt it before it leaves your computer: Valcon has no function to send it, and the PDF report is not encrypted. In a terminal, in the folder with the files:
`7z a -p -mhe=on report.7z report.pdf`
It asks for a password. Use a long one, and tell it to the client in another way than the file, for example by phone. 7-Zip opens the file on Windows too.
Ask the client first how they want to get it. A bug bounty report goes through the platform: in Recon, press **Send to HackerOne**.

## Rename a client
Keywords: rename client, change client name, edit client name, rename engagement, change folder name, client title, relabel client, fix client name, wrong client name
Valcon has no rename button. The name you see is the `client` line in `~/engagements/NAME/scope.toml`; open that file in Kalmon, change it and save, and Recon and Client mode show the new name.
The folder name (`NAME`) is separate. To change it, close the client in Recon, Client mode, the assistant and the vault, then rename the folder in Darjon. The scope, log, findings and reports stay inside it and move with it.
In a chat with the assistant, type `/scope` to reload after an edit.

## How do I capture network traffic on this computer?
Keywords: wireshark, tshark, tcpdump, sniff, packet capture, pcap, record traffic, network card, interface, analyze packets, see what goes over the network
With Wireshark from the Start menu: double-click the network card, and stop with the red square. In a terminal:
- `tshark -D`: List the network cards.
- `tshark -i eth0 -a duration:10 -w test.pcapng`: Capture 10 seconds on one of them into a file. Wireshark opens it.
A capture can hold passwords and client data, so keep it with care. Capture other people's traffic only with permission.

## Do findings get new numbers when I remove one?
Keywords: finding number, f2 f3, renumbered, removed finding, false positive, numbering in the report, deleted finding, gap in numbers
No. Each finding keeps its number, and the number of a removed one isn't given to another. So F3 stays F3, and F2 is missing in the next report.

## The assistant won't save my finding
Keywords: run doesnt show this evidence, finding refused, evidence not found, saw it in the browser, manual finding, add finding by hand, assistant finding error
It saves a finding only if the saved output of a run shows the evidence, on a line about that target. No setting turns that off.
For something that you saw yourself, open the client in Recon, press **Report**, then **Add a finding of your own**. Give a target from the scope and your own proof, such as a screenshot.
