# Attack surface tools

The tools that Valcon OS adds to the Debian desktop: one good tool for each job, not every
tool that exists. [`tools.list`](tools.list) is the full list, with the version, checksum,
licence and purpose of each. In the running system, `valcon-tools` prints it, and the
application menu groups the tools by stage.

Use them only on systems that you have written permission to test.

## Build

Build the packages in a clean Debian 13 container, then add them to the desktop image:

    mkdir -p ../../output-desktop/tools
    docker run --rm -v "$PWD/../..:/src:ro" -v "$PWD/../../output-desktop/tools:/out" \
        -v valcon-tools-cache:/var/cache/valcon-tools \
        debian:trixie /src/desktop/tools/build-packages.sh /out
    sudo TOOLS=1 ../build.sh

`build-packages.sh /out TOOL...` rebuilds only the tools you name.

For an image that is built with `SNAPSHOT`, give the same one here: `docker run -e SNAPSHOT=20261224T000000Z ...`.
It is written to `/out/snapshot`. `../build.sh` stops when it is not the image's, and one tool is not built with
another `SNAPSHOT` than the packages beside it: build all of them again.

## Names

A tool by others keeps the name that its makers gave it, wherever a person reads it. Its package is
called `katana` or `metasploit-framework`, never `valcon-katana`. Only what CAZO wrote has `valcon` in its
name: the package `valcon-tools` with the menu, and helpers such as `valcon-hashcat`.

- [`names.list`](names.list) has each tool's name as its makers write it: "Nuclei", "John the Ripper".
  The Start menu and the list of updates show it. The command stays what a person types.
- [`packaging.list`](packaging.list) has each package's name and the number after its version. Count
  that number up when a package changes and the tool's version does not, or installed systems keep
  the old package. The file says the rest.
- The first packages were called `valcon-TOOL`. An update installs and never removes, so each tool
  still has an empty package with that old name, which needs the new one. Settings removes the
  empty ones after the update that follows.
- Debian has its own, older `ffuf`, `gobuster`, `gitleaks` and `sqlmap`. Ours take their place as
  newer versions of the same package. The build stops when a version of ours is not the higher one,
  and when Debian gets a package with another of these names.

`tests/test_packages.sh` tries all of this as root with made-up tools: real dpkg and apt bring three
older systems to the new names. It compiles nothing and takes half a minute.

Each download is checked against a pin in `tools.list`: a Go module checksum, a git commit
or a SHA-256. The tools marked `debian` come from Debian, which signs them; their versions
follow Debian's updates, and `tools.list` records the ones last tested.

## Security updates

Debian does not update the tools that we package ourselves, so CAZO has to. Before each
release, look for new versions of the tools, then for flaws in their libraries:

    docker run ... -e CHECK_FLAWS=1 ... build-packages.sh /out    # reports in /out/flaws/

- **Go tools:** [`go-updates.list`](go-updates.list) raises flawed libraries that a tool's
  own release still uses. The check needs `vuln.go.dev`; set `FLAWS_DB` to use a copy.
- **ZAP:** [`zap-addons.list`](zap-addons.list) replaces add-ons with newer ones.
- **Metasploit:** [`metasploit-gems.patch`](metasploit-gems.patch) raises flawed Ruby libraries.
  To find them, compare its `Gemfile.lock` with https://github.com/rubysec/ruby-advisory-db.

What is left on 25 December 2026, without a new version from the makers of the tools:

- Nuclei and dnsx contain an old OpenPGP library (GO-2026-5932), through a GitHub library. Only its
  start-up code runs.
- ZAP's network add-on contains Netty 4.1.134. Its flaws are in the servers that ZAP opens: the
  proxy, for this computer only, and the callback server, on a random port of every network
  address. Valcon's firewall blocks that port; whoever opens it exposes Netty to the network.
- Some other ZAP add-ons contain old versions of Jackson, Guava and OGNL.
- Metasploit's rdoc and bootsnap have flaws that Valcon does not reach: it starts no rdoc
  server, and bootsnap's cache is in the user's own folder.
- BloodHound's web page contains Axios 1.20.0, which has two flaws that the page does not reach.
  The tools that build the page have more.

## Test

    valcon-tools test                            # in the running system
    ../tests/tools_test.py                       # boots the image in QEMU and runs it there

It runs each tool against a small weak web site on the same machine, so it needs no network.
Amass and Subfinder only query public sources, and BloodHound needs data to analyse, so this
test only shows that they start. The next one gives them a made-up company, in Docker
containers without a network, and checks the names and the attack path that they find:

    tests/sealed_test.sh ../../output-desktop/tools

Without KVM, the QEMU test takes about 45 minutes. In that slow, emulated machine Java has
crashed in some runs, so ZAP can fail there and then pass when you run the test again.

## Good to know

- **First steps.** `valcon-tools NAME` says what a tool is for and shows a few commands from
  [`examples.list`](examples.list). A tool's window from the Start menu opens with the same.
- **Nuclei** uses the packaged checks. `/usr/bin/nuclei` says how to use newer ones. To find
  hidden callbacks, Nuclei can use public servers (`oast.*`), which then see your client's host
  names. That is off here; `NUCLEI_CALLBACKS=1 nuclei ...` turns it on.
- **Names stay private.** Naabu, dnsx, httpx, Katana and Nuclei would ask public DNS servers about
  every target. Valcon's commands give them this computer's own servers ([`own-dns.sh`](own-dns.sh)),
  so internal names are found and don't leak. `-r` names other servers, which can be faster for
  guessing thousands of names with dnsx. The programs themselves are in `/usr/lib/valcon/`. Amass
  still asks public servers. `dnsx -trace` asks the internet's root servers, because that is its job. Short
  names such as `web.hq` need their full form in httpx. `build-packages.sh` repairs Nuclei's source,
  because one of its lookups ignored `-r`.
- **Browser options.** `httpx -screenshot`, `katana -headless` and `nuclei -headless` use Valcon's
  Chromium. The programs alone would download a browser of their own. **A browser leaves the
  scope:** it follows redirects and loads pictures, scripts and frames from other hosts, also with
  Katana's `-fs` and `-dr`. Don't use these options where the rules forbid any request elsewhere.
- **Gowitness** starts Chromium with its sandbox on, unless you are root. This is Valcon's change to it. Use it
  without `sudo`: it opens pages that nobody trusts.
- **Amass** can leave a name out of a scan. In 18 runs against a small made-up company, 4 missed
  one of the names, and a second scan found it in 2 of the 3 cases where we tried that. Use
  Subfinder as well. `amass enum` prints only the domain; `amass subs -names -ip -d DOMAIN`
  lists what it found. It needs a network to start and otherwise gives up after a minute.
- **Naabu** needs `sudo` for its faster SYN scan. Without it, it uses normal connections.
- **BloodHound** starts with `bloodhound`, and `bloodhound stop` stops it. It listens on this
  machine only. It analyses data that SharpHound collects on a Windows computer in the
  client's network; download SharpHound from its web page.
  Its database came with a certificate key, so each copy of Valcon makes its own when it starts.
- **Nmap** is included (Debian's package). Like sqlmap, its licence treats a program that runs
  it and reads its output as a derived work, so a closed-source part of Valcon (for example the
  assistant) must not drive it. The tester runs it by hand.
- **Wireshark** is included, with `tshark` for the command line. Capturing traffic needs the
  `cap_net_raw`/`cap_net_admin` capability; we give it to `dumpcap` restricted to the `wireshark`
  group, not to everyone, and add the owner's account to that group (see `security-rules`). A
  second account that is not in the group cannot capture.
- **John the Ripper** is Debian's core build, which cracks the common operating-system hashes.
  The wider "jumbo" build (raw-md5, NTLM, archive formats and more) is a planned follow-up that
  CAZO will build from source.
- **Hashcat** is included without its processor backend (pocl), which is about 600 MB. A graphics
  card driver brings its own backend; a computer without one installs the processor backend with
  `valcon-hashcat-backend`. `valcon-opencl-icd` is a small placeholder so Hashcat installs without
  pulling pocl, and it brings the OpenCL loader so Hashcat still starts and lists devices.
- **Caido** is not free software and its licence forbids redistributing it, so Valcon does not
  ship it. "Get Caido" in the menu (`valcon-get-caido`) downloads Caido's own signed `.deb`,
  checks it against Caido's published checksum, and installs it. In Client mode it appears per
  client once installed, like Burp Suite.
- **NetExec** is free and open (BSD-2-Clause), but it bundles third-party Windows helpers
  (Microsoft's ProcDump among them) whose licences do not let Valcon redistribute them. So it is
  not built into the image. "Get NetExec" (`valcon-get-netexec`) installs it from its own
  source (`nxc`), for all users. Everything it downloads is pinned: the libraries by the checksums
  in `netexec/`, NetExec itself and two libraries by their commit. For a new version, change the
  commits in the script and make the two files again: `requirements.lock` with `uv export --frozen
  --no-dev --no-emit-project` in NetExec's source, without the lines for Windows, `netifaces` and
  the two from GitHub; `build.lock` with `uv pip compile --generate-hashes` for `poetry-core`,
  `poetry-dynamic-versioning`, `setuptools` and `wheel`.
- **Maltego** is not included, because its licence does not allow others to distribute it. The
  menu entry opens the official download page.

## Licences

Each package puts the licences of its program and libraries in `/usr/share/doc/TOOL/`.

- **Source code.** Whoever gives out an image must also offer the source code of its GPL, LGPL
  and MPL parts. `build-packages.sh` saves the source of everything it compiles in `sources/`,
  with SharpHound's. [`packaging/collect-sources.py`](../../packaging/collect-sources.py) adds
  the rest: pass it that folder with `--add`.
- **sqlmap.** Its authors count a program that runs sqlmap and reads its results as a derived
  work, and a proprietary installer that contains it. A closed-source program must not
  drive it without a commercial licence.
- **Caido** is proprietary; its licence forbids redistribution but allows installing it from
  channels Caido approves, so it is a one-click install from Caido's own server, not bundled.
- **NetExec** is BSD-2-Clause, but the Windows helper binaries it embeds (ProcDump and others)
  may not be redistributed, so it too is a one-click install from its own source.
- **Taken out of Metasploit** for their licence: the network sniffer for Windows targets (`ext_server_sniffer`, with
  microOLAP's Packet Sniffer SDK, which is not free) and `byakugan`, a helper for a debugger on Windows (with Microsoft's
  Detours 2.1). So `load sniffer` does not work in a Windows session. Rapid7's own Metasploit has both.
- **ChromeDriver** in ZAP: its licence and those of its parts come from Google's own download, `chromedriver_url` in
  `build-packages.sh`. Raise it with ZAP's add-on `webdriverlinux`, or the build stops.
- **Left out for their licence:** WPScan (not free in a commercial product) and Nikto (its
  database may only be distributed in the official package).
