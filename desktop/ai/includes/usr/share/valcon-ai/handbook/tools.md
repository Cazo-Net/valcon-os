# Security tools
## The security tools, one good one for each job
Valcon keeps the list short on purpose: the best tool for each step of a test, plus the ones that testers ask for by name. More than two dozen are built in. The Start menu groups them the same way, and `valcon-tools` prints the list in a terminal. `valcon-tools nuclei` says what one of them is for, with a few commands to start from. A tool's window from the Start menu opens with the same.
- Discover
- Amass: Which domains, names and networks belong to this company?
- Subfinder: Which subdomains do public sources know?
- dnsx: Which of these names exist, and where do they point?
- gau: Which addresses of this site do public archives already know?
- gitleaks: Did someone commit a password or key to this code?
- BloodHound: How could someone reach the administrators of a Windows network?
- Scan
- Nmap: Which ports are open, and what runs behind them?
- Naabu: Which ports are open?
- fingerprintx: Which service answers on a port?
- httpx: Which web servers are there, and what do they run?
- WhatWeb: Which technologies does this website use?
- wafw00f: Is there a web firewall in front of this site?
- Gowitness: What do all these websites look like?
- testssl.sh: Is the encryption of this server in order?
- Katana: Which pages and addresses does this website link to?
- ffuf: Which paths, names and parameters exist without a link?
- Gobuster: Which folders, DNS names and virtual hosts can be guessed?
- dirsearch: Which web paths exist, with a list that is built in?
- Arjun: Which hidden parameters does this page accept?
- Nuclei: Which known weaknesses does it have?
- Confirm
- ZAP: What does a web application do with changed requests?
- dalfox: Does this parameter really run cross-site scripting?
- sqlmap: Is this really a way into the database?
- Metasploit: Can this weakness really be used?
- Capture
- Wireshark: What is going over the network?
- Passwords
- John the Ripper: Can these password hashes be recovered?
- Hashcat: The same, with a graphics card.
Every example below was run in Valcon against a weak practice website on the same computer, unless it says otherwise. Replace `example.com` with a target that you may test. Every tool lists its options with `-h` or `--help`.
## You stay responsible
Test only systems whose owner gave you written permission. Nazron and Hakyon check every target against the approved scope. A tool that you start by hand doesn't: it does what you tell it.
- Go slowly. Most of these tools send as fast as they can. If a program names a limit, set it. Each part below shows the option.
- Send the header that a program asks for. httpx, Katana and Nuclei take it with `-H "X-Bug-Bounty: name"`.
- Names stay private. Naabu, dnsx, httpx, Katana and Nuclei ask this computer's own name servers, so names inside a client's network are found and don't go to public servers. `-r` names other servers. Amass still asks public ones.
- Keep the output. Save every run to a file with `-o`. In Client mode, it lands in the client's own folder.
## A test from start to end
The tools fit together, because most of them read a list and write a list. These are the steps that Nazron does for you.
```
# 1. Find names in public sources. This doesn't touch the target.
subfinder -d example.com -silent -o names.txt

# 2. Keep the names that exist.
dnsx -l names.txt -silent -o hosts.txt

# 3. Remove what is not in your scope. Read the list yourself.
nano hosts.txt

# 4. Find open ports, then the web servers among them.
naabu -list hosts.txt -top-ports 100 -rate 100 -o ports.txt
httpx -l ports.txt -title -status-code -tech-detect -o found.txt
httpx -l ports.txt -silent -o web.txt

# 5. Look for known weaknesses.
nuclei -l web.txt -severity medium,high,critical -rl 20 -o leads.txt
```
A result of step 5 is a lead, not a finding. Check it by hand before you report it.
## Discover
### Amass
Maps what belongs to an organization: domains, names, addresses and networks. It asks many public sources and keeps the answers in a database, so later runs can show what is new. It is thorough and slow. For a quick list of names, take Subfinder. It needs the internet, so these commands were only checked to start.
- `amass enum -d example.com`: Collect everything about one domain. This can take an hour.
- `amass subs -names -d example.com`: Print the names that it found.
- `amass subs -names -ip -d example.com`: The same, with their addresses.
- `amass track -d example.com -since "12/01 00:00:00 2026 UTC"`: Show only what is new since a day.
Its settings and its database are in `~/.config/amass`. In our own runs against a small made-up company, a scan now and then left out a name that a second scan found, so run it twice and use Subfinder as well.
### Subfinder
Finds subdomains in public sources within a minute, without touching the target. It needs the internet, so the first three commands were only checked to start.
- `subfinder -d example.com -o names.txt`: Find names and save them.
- `subfinder -dL domains.txt -silent`: Go through a list of domains, and print only names.
- `subfinder -d example.com -all`: Ask every source. Slower, and finds more.
- `subfinder -ls`: List the 54 sources. Those with a star need a key of your own.
Put your keys into `~/.config/subfinder/provider-config.yaml`. With keys it finds more.
### dnsx
Asks name servers about many names at once.
- `dnsx -l names.txt -a -resp -o resolved.txt`: Keep the names that exist, with their addresses.
- `dnsx -l names.txt -mx -ns -txt -resp`: Show mail servers, name servers and text records.
- `dnsx -d example.com -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-5000.txt`: Try 5,000 common names.
- `dnsx -l names.txt -r 192.0.2.53`: Ask a certain name server, such as the client's own.
### gau
Collects the addresses of a site that public archives such as the Wayback Machine already know, without touching the site. It needs the internet, so these commands were only checked to start.
- `gau example.com`: List the known addresses of a domain.
- `gau --subs example.com`: Also include its subdomains.
- `gau --blacklist png,jpg,css,woff --o urls.txt example.com`: Leave out some file types, saved.
- `gau --mc 200 --providers wayback,otx example.com`: Only these sources, only addresses that answered 200.
### gitleaks
Looks through a git project, its whole history included, for passwords and keys that were committed by mistake.
- `gitleaks git . -v`: Search the project in this folder and show each find.
- `gitleaks git . --redact -r leaks.json`: Hide the secrets in the output, and save a report.
- `gitleaks dir .`: Search the files only, without the history. This also works in a folder that is not a git project.
It leaves 0 when it finds nothing, and 1 when it finds something, so it fits a build script.
### BloodHound
Shows how accounts, groups and computers of a Windows network (Active Directory) are connected, and which way leads to an administrator.
- `bloodhound`: Start it. The first start takes a minute. It opens in the browser and prints the first password.
- `bloodhound stop`: Stop it and its database.
- Log in at `http://127.0.0.1:8080` as `admin`, with the password from the terminal. Choose your own.
- Download SharpHound, the collector, from BloodHound's own page.
- Run SharpHound on a Windows computer in the client's network. It makes a ZIP file.
- Upload that file in BloodHound.
It answers only on your own computer. If it doesn't start, `sudo journalctl -u bloodhound` says why.
## Scan
### Nmap
The best-known port scanner. It finds open ports, the service and version behind each, and can run small scripts.
- `nmap example.com`: The 1,000 most common ports.
- `nmap -sV -p 80,443,8000-8100 example.com -oA scan`: Find the service and version on certain ports, and save in three forms (`scan.nmap`, `.gnmap`, `.xml`).
- `nmap -p- --max-rate 5000 example.com`: Every one of the 65,535 ports.
- `nmap -sV --top-ports 100 --max-rate 100 -iL hosts.txt -oN scan.txt`: A list of hosts, slowly, saved as text.
- `nmap -sC -p 80,443 example.com`: Run the safe default scripts, such as the page title.
- `sudo nmap -sn 192.0.2.0/24`: Which hosts in a range are up, without scanning ports.
Like sqlmap, Nmap's licence treats a program that drives it as a derived work, so a closed part of Valcon (the assistant, for one) never runs it; by hand it is yours to use. `--max-rate` is a good brake on a small network.
### Naabu
Finds open ports, fast. Without options, it tries the 100 most common ones.
- `naabu -host example.com`: The 100 most common ports.
- `naabu -host example.com -p 80,443,8000-8100 -o ports.txt`: Certain ports, saved to a file.
- `naabu -host example.com -p - -rate 500`: All 65,535 ports, with 500 packets a second.
- `naabu -list hosts.txt -top-ports 1000 -rate 100`: A list of hosts, more ports, slowly.
- `sudo naabu -host example.com -top-ports 1000`: A faster kind of scan (SYN), which needs an administrator.
`-rate` is the limit. The default of 1,000 can be too much for a small office router. It tries TCP ports.
### fingerprintx
Says which service is behind an open port, also when it is not at its usual place.
- `naabu -host example.com -silent | fingerprintx`: Name the service behind each open port.
- `fingerprintx -t example.com:8000 --json`: One port, with version and details.
It has no option for a speed limit or a header.
### httpx
Tells which hosts are websites, and what they run.
- `httpx -l hosts.txt -title -status-code -tech-detect -o found.txt`: Title, answer and technology of each.
- `httpx -u example.com -ports 80,443,8000,8443 -title -web-server`: Look for websites on several ports.
- `httpx -l hosts.txt -mc 200 -rate-limit 20`: Only pages that answer with 200, at most 20 requests a second.
- `httpx -l hosts.txt -json -o found.json`: Everything it knows, for other programs.
### WhatWeb
Names the technologies of a website: the server, the framework, the content system and more.
- `whatweb http://example.com`: Name the technologies of one site.
- `whatweb -v http://example.com`: More detail, with the answer's headers.
- `whatweb -a 3 http://example.com`: Look harder (level 3 of 4). The default is gentle.
- `whatweb -i web.txt --wait 1 --log-json=whatweb.json`: A list of sites, one a second, saved as JSON.
### wafw00f
Says whether a site sits behind a web firewall, and often which one. That tells you why some requests are blocked.
- `wafw00f http://example.com`: Check one site.
- `wafw00f -a http://example.com -o waf.json`: Don't stop at the first match; check every firewall it knows, saved.
- `wafw00f -i web.txt`: A list of sites.
- `wafw00f -l`: List the firewalls it can spot.
### Gowitness
Takes a picture of every website, so that you see at a glance which ones are worth a look.
- `gowitness scan single -u https://example.com`: One website.
- `gowitness scan file -f web.txt --write-db`: A list of websites, with a database for the report.
- `gowitness report server`: Look at the pictures in the browser. Stop it with Ctrl+C.
The pictures are in the folder `screenshots`, below the one where you started it. The database is `gowitness.sqlite3` beside it.
### testssl.sh
Checks the encryption of a server: versions, ciphers, certificate and known weaknesses.
- `testssl https://example.com`: Everything. It takes a few minutes.
- `testssl --protocols https://example.com`: Only which versions of TLS it accepts.
- `testssl --vulnerable --htmlfile report.html https://example.com`: Known weaknesses, as a page for the report.
- `testssl --starttls smtp mail.example.com:25`: A mail server. This one was not tried.
### Katana
Follows the links of a website and lists every address that it finds.
- `katana -u https://example.com -d 3 -o urls.txt`: Three links deep, saved to a file.
- `katana -u https://example.com -jc -rate-limit 20`: Also read addresses in JavaScript, slowly.
- `katana -u https://example.com -kf all -H "X-Bug-Bounty: name"`: Also read robots.txt and the site map, and send a header.
It stays on the domain and its subdomains. `-fs fqdn` keeps it on exactly the host that you name.
### ffuf
Tries words in any place of a request. `FUZZ` marks the place. It is the most flexible of the guessing tools.
- `ffuf -u https://example.com/FUZZ -w /usr/share/seclists/Discovery/Web-Content/common.txt`: Find paths.
- `ffuf -u https://example.com/FUZZ -w words.txt -mc 200,301,403 -rate 20 -o ffuf.json`: Show only these answers, 20 requests a second, saved.
- `ffuf -u https://example.com/ -H "Host: FUZZ.example.com" -w words.txt -fs 1234`: Find virtual hosts. `-fs` hides answers of the usual size.
- `ffuf -u "https://example.com/item?FUZZ=1" -w /usr/share/seclists/Discovery/Web-Content/burp-parameter-names.txt -fs 1234`: Find names of parameters.
While it runs, press Enter to pause it and change the filters.
### Gobuster
Guesses folders, DNS names and virtual hosts. Its options are easy to remember.
- `gobuster dir -u https://example.com -w /usr/share/seclists/Discovery/Web-Content/common.txt`: Find folders and files.
- `gobuster dir -u https://example.com -w words.txt -x php,txt,bak -t 5 -o found.txt`: Also with these endings, with 5 at a time.
- `gobuster dns --domain example.com -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-5000.txt`: Find subdomains.
- `gobuster vhost -u https://example.com -w words.txt --append-domain --domain example.com`: Find virtual hosts.
### dirsearch
Brings a good list of its own, so it needs only the address.
- `dirsearch -u https://example.com`: Try its list with the usual endings.
- `dirsearch -u https://example.com -e php,bak --max-rate 20 -o found.txt`: Certain endings, 20 requests a second, saved.
Without `-o`, it writes a report to the folder `reports`.
### Arjun
Finds parameters that a page accepts but does not show, by trying many names and watching how the answer changes.
- `arjun -u http://example.com/item.php`: Find the GET parameters of a page.
- `arjun -u http://example.com/item.php -m POST`: Look for POST parameters instead.
- `arjun -u http://example.com/item.php --rate-limit 10 -oT params.txt`: 10 requests a second, saved as text.
- `arjun -u http://example.com/item.php --stable --headers "X-Bug-Bounty: name"`: Favour reliability over speed, and send a header.
It brings its own list of common names. `-w` names another.
### Nuclei
Checks for thousands of known weaknesses. Each check is a small text file, a template.
- `nuclei -u https://example.com`: All checks that fit. This takes long and is noisy.
- `nuclei -u https://example.com -as`: See what the website runs, and use only the checks for that.
- `nuclei -l web.txt -severity high,critical -rl 20 -o leads.txt`: Only serious ones, 20 requests a second, saved.
- `nuclei -u https://example.com -tags cve,apache`: Only checks with these marks.
- `nuclei -u https://example.com -id CVE-2021-41773`: One check.
- `nuclei -tl -tags wordpress`: List checks, without running them.
- `nuclei -l web.txt -jsonl -o leads.jsonl`: Results for other programs.
- Some checks can disturb a server. Leave them out with `-etags dos,fuzz,intrusive,instrusive,brute-force,bruteforce,default-login -eid /usr/share/valcon-ai/checks-left-out.txt`. The file names checks that change something. Nazron and the assistant always leave all of these out.
- Hidden callbacks are off. To find some weaknesses, Nuclei uses public servers, which then see your client's host names. `NUCLEI_CALLBACKS=1 nuclei …` turns that on. `-iserver` names a server of your own.
- Newer checks. Valcon brings version 10.5.4 in `/usr/share/nuclei-templates`. To use newer ones, keep them in your own folder
```
export NUCLEI_TEMPLATES_DIR=$HOME/nuclei-templates
nuclei -update-templates
```
## Confirm
These can change or damage a system. Use them only where the permission covers that, and never on more than you need for the proof.
### ZAP
Stands between the browser and the website, shows every request and lets you change it. It also has a scanner of its own.
- Open ZAP from the Start menu, or from the workspace in Client mode.
- Choose Manual Explore, type the address and open the browser from there.
- Click through the website. ZAP lists each request and marks what looks weak.
- Right-click a request and choose to open it in the Requester, to change it and send it again.
- `zaproxy`: Open the window.
- `zaproxy -cmd -quickurl https://example.com -quickout "$HOME/zap.html"`: Scan one website without a window, and write a report. This attacks the website.
Its settings are in `~/.ZAP`. It listens on `127.0.0.1:8080`, which is also BloodHound's port, so don't run both at once.
### dalfox
Proves whether a parameter really runs cross-site scripting. It finds the parameter, sends test payloads, and marks a proof `[V]` once it has seen the payload run.
- `dalfox url "http://example.com/item?q=1"`: Test one address.
- `dalfox url "http://example.com/item?q=1" -p q -H "X-Bug-Bounty: name"`: Only this parameter, with a header.
- `dalfox file urls.txt --only-poc v`: A list of addresses, show only confirmed proofs.
- `dalfox url "http://example.com/item?q=1" --delay 100 --worker 5`: Slower, with fewer requests at a time.
A `[V]` line is a confirmed cross-site scripting; a `[W]` line is only a reflection to look at by hand.
### sqlmap
Proves whether a parameter lets you into the database behind a website.
- `sqlmap -u "https://example.com/item?id=1" --batch`: Test the address, and take the usual answer to every question.
- `sqlmap -r request.txt -p id`: Test a request that you saved from ZAP, and only the parameter `id`.
- `sqlmap -u "https://example.com/item?id=1" --tables`: List the tables. Often this is proof enough.
- `sqlmap -u "https://example.com/item?id=1" -T item --dump --start 1 --stop 3`: Read three rows of one table, and no more.
- `sqlmap -u "https://example.com/item?id=1" --delay 1`: Wait a second between requests.
What it finds is kept in `~/.local/share/sqlmap/output`. Delete it when the job is done, because it can hold the client's data.
### Metasploit
Holds thousands of ready-made proofs for known weaknesses.
```
msfconsole -q
search apache 2.4.49
use auxiliary/scanner/http/http_version
show options
set RHOSTS example.com
run
exit
```
- `msfconsole -q -x "use auxiliary/scanner/portscan/tcp; set RHOSTS 192.0.2.10; set PORTS 80,443; run; exit"`: The same in one line, for a script.
- `msfvenom --list formats`: Which kinds of files the companion program can make.
- Many modules have `check`. It says whether the weakness is there, without using it. Start with that.
- A reverse shell needs an open port. Valcon's firewall refuses connections from outside. See open a port.
- It works without a database. A message about that at the start is normal.
## Capture
### Wireshark
Captures and reads network traffic. Open Wireshark from the Start menu for the window, or use `tshark` in a terminal. Only an account in the `wireshark` group may capture; your own account is in it, a second "gaming" account is not.
- `tshark -D`: List the network interfaces.
- `tshark -i eth0 -c 20`: Capture 20 packets on an interface.
- `tshark -i eth0 -f "tcp port 80" -a duration:10 -w web.pcapng`: Capture web traffic for 10 seconds into a file.
- `tshark -r web.pcapng -Y http.request -T fields -e http.host -e http.request.uri`: Read a file back and show each web request.
- `tshark -r web.pcapng -q -z conv,ip`: Who talked to whom, with totals.
Open the saved `.pcapng` file in the Wireshark window to look through it in detail. A capture can hold passwords and client data, so keep it with care.
## Passwords
For a test that reaches account hashes, Valcon brings two crackers. Two lists of common passwords are in `/usr/share/seclists/Passwords/Common-Credentials`. You can also bring your own.
### John the Ripper
Recovers passwords from hashes on the processor. It often guesses the hash type by itself.
- `unshadow /etc/passwd /etc/shadow > hashes.txt`: Join the two Linux account files into one for John.
- `john --wordlist=words.txt hashes.txt`: Try each word in a list.
- `john --wordlist=words.txt --rules hashes.txt`: Also try common changes, such as adding digits.
- `john --show hashes.txt`: Show what has been recovered so far.
This is Debian's core John, which handles the common operating-system hashes (md5crypt, sha512crypt, bcrypt and more). The wider "jumbo" build (NTLM, archive and office formats) is a planned follow-up.
### Hashcat
The same job, but built for a graphics card, which is far faster. `-m` is the hash type; `--help` lists them all.
- `hashcat --identify hash.txt`: Guess which type a hash is.
- `hashcat -m 0 hash.txt words.txt`: Try a wordlist against MD5 hashes.
- `hashcat -m 0 -a 3 hash.txt "?l?l?d?d"`: Try every combination of a pattern: two letters, two digits.
- `hashcat -m 0 hash.txt words.txt -r /usr/share/hashcat/rules/best64.rule`: Apply a set of changes to each word.
- `hashcat -m 1000 hash.txt words.txt`: NTLM hashes from a Windows network.
Hashcat needs a backend. A graphics card driver brings its own. On a computer without one, run `valcon-hashcat-backend` once to add the processor backend (about 600 MB). The rule sets are in `/usr/share/hashcat/rules`.
## Word lists
Lists of names to guess, from the SecLists project, are in `/usr/share/seclists/Discovery`.
- Web-Content/common.txt: A good first list for paths
- Web-Content/raft-large-directories.txt: Many more folders
- Web-Content/quickhits.txt: Files that should not be public
- Web-Content/burp-parameter-names.txt: Names of parameters
- Web-Content/api: Paths of programming interfaces
- DNS/subdomains-top1million-5000.txt: The 5,000 most common subdomains
- DNS/subdomains-top1million-110000.txt: 110,000 of them, for a long run
The lists for discovery are included, and two of common passwords in `Passwords/Common-Credentials`. rockyou is not.
## Tools you add with one click
A few tools can't be built into Valcon because their licence doesn't allow it, but each installs with a single click from the tools menu (you need the internet). They are not part of the open image.
- Caido is a web proxy, like Burp Suite. Get Caido downloads Caido's own signed build, checks it against Caido's published checksum, and installs it. In Client mode it then appears for each client.
- NetExec (`nxc`) tests Windows networks. It is open, but it carries Windows helper programs that we may not pass on, so Get NetExec installs it from its own source.
- Hashcat's processor backend (`valcon-hashcat-backend`) is for a computer with no graphics card, as above.
## Other tools
- Burp Suite has a licence that does not let us include it. Get it from its maker, and it then shows up in Client mode, beside ZAP and Caido.
- Maltego has a menu entry that leads to its official download page, for the same reason.
- Left out for their licence: WPScan (not free in a commercial product) and Nikto (its database may only be passed on in the official package).
- Anything else in Debian is one command away, such as `sudo apt install nikto`.
## How they were tested
In a virtual machine, against a weak practice website on the same computer. Each built-in tool that works on a target was run and checked. Amass, Subfinder and gau only reach public archives, so they were checked to start; BloodHound was checked to start and load its database. The one-click installs (Caido, NetExec) need the internet and were not run in the test. To run the same check on your computer
- `valcon-tools test`: Try every tool, against this computer only. It takes some minutes.
- `valcon-tools test naabu httpx`: Only these two.
## CAZO EASM: a second view from outside
EASM stands for external attack surface management: watching what a company shows to the internet. CAZO runs its own EASM service with two engines. Stan scans. Depo scores the results and sets priorities.
The engines stay on CAZO's servers, and Valcon connects to them. They are not part of the open source system.
- Runs on: Your computer: CAZO's servers
- Good for: Hands-on tests, also of private networks that the client approved: A look at public systems from outside, with a score
- Sent to CAZO: Nothing: Only the domain name you choose
- You need: The client's permission: The same permission, and a CAZO account with API access
Recon can add CAZO's findings to its map, and it asks each time first. There is also a `valcon scan` command for the terminal. Both have been tested with a stand-in server only, never with the live service.
