#!/usr/bin/env python3
"""Turn the documentation of Valcon's website into the plain text that the assistant looks things up in.

    handbook.py SITE_DOCS_FOLDER

The folder has one index.html for each chapter. The website's pages are the source: correct a mistake there and run
this again, and do not edit the files in handbook/ by hand. The apps' names come from names.json: scripts/app-names.py
runs at the end and writes today's names over the ones that the website still has. What the pages lack belongs in the notes in knowledge/.
handbook/words.json has the words that people use for each part and that its text lacks, such as "snip". It is written by
hand: when a title changes, change it there too.
"""
import html.parser
import pathlib
import re
import subprocess
import sys

OUT = pathlib.Path(__file__).parent / "includes/usr/share/valcon-ai/handbook"
LEAVE_OUT = {"status", "how-it-works"}  # the state of the project, and its design
# How finished a part is, links to the next page, heads of tables, what shows only once the public download is open,
# and a sentence that is out of date: updates are on since 24 December 2026
LABELS = re.compile(r'<!--open-->.*?<!--/open-->|<span class="state.*?</span>|<p class="onward">.*?</p>|<div class="notice">.*?</div>'
                    r"|<thead>.*?</thead>| The service is built and not switched on yet\.", re.S)
# Where the pages are behind the system. Take a line out once the website says it right.
CORRECTIONS = {  # what the page says: what it should say
    "reads the whole disk and names damaged files. Valcon does":
        "reads the whole disk and names damaged files. In home folders it finds only what can't be read any more. Valcon does",
    "press Check now. The first time, that switches CAZO's updates on, so press it once more. Later, `valcon update` in a terminal installs everything too.":
        "press Check now, then Install all. `valcon update` in a terminal does both.",
    "- Choose the stick. Valcon starts by itself.":
        "- Choose the stick. If it is listed twice, take the entry that begins with UEFI. Valcon starts by itself.",
    "## Programs downloaded for Linux":
        "Matjon's page Hub takes such a file too, or the folder of a game: drop it there. It shows each step, and keeps what was said about a program that did not run.\n"
        "## Programs downloaded for Linux",
    "- `valcon-graphics explain`: Why":
        "- `valcon-engines install unity`: Add Unity Hub from Unity. `valcon-engines install unreal` adds Unreal Engine from Epic's zip file in Downloads. `remove` takes one away, `status` shows both.\n"
        "- `valcon-graphics explain`: Why",
    # Ways back that the page lacks: M is for the stick only, and a stick can set a new password.
    "- To see where it stops, press M in place of F4. Take a photo of the last lines.\nIf Undo is not in the menu, there is nothing to go back to yet, or Valcon runs from a stick.":
        "- To see where it stops, choose Advanced options, then the entry with start messages. From a stick, press M in place of F4. Take a photo of the last lines.\nIf Undo is not in the menu, there is nothing to go back to yet, or Valcon runs from a stick.\nIf nothing helps, your files are still on the disk. Start Valcon from a stick, open the disk in Darjon, and copy them from its folder `@home` to another disk. Install again only after that.",
    "- Login: another administrator of this computer can give you a new one, in Settings under Users, or with `sudo passwd NAME`.":
        "- Login: another administrator of this computer can give you a new one, in Settings under Users, or with `sudo passwd NAME`. If there is none, start Valcon from a stick. `lsblk -f` shows which part of the disk says `btrfs`. Put its name in place of `PART`: `sudo mount -o subvol=@ /dev/PART /mnt`, then `sudo passwd -R /mnt NAME`. An encrypted disk says `crypto_LUKS` and needs `sudo cryptsetup open /dev/PART disk` first, with its passphrase. `PART` is `mapper/disk` then. Your files stay.",
    "With M in place of F4, Valcon shows its messages while it starts.":
        "From a stick, M in place of F4 shows Valcon's messages while it starts.",
    "- Undo an update: Choose an earlier system\n":
        "- Undo an update: Choose an earlier system\n- Advanced options: Choose a Linux by its version, also with start messages, to see where a start stops\n",
}
# "Nazron (Recon): from a domain to a report". The assistant finds a part by its name alone, which stands before the colon.
PLAIN_NAME = re.compile(r"^(#+ \w+) \([\w ]+\):", re.M)
BLOCKS = {"p", "li", "tr", "dt", "h2", "h3", "h4", "pre", "div"}


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines, self.text, self.inside, self.code = [], "", False, False

    def end_line(self, start=""):
        text = self.text.strip("\n") if self.code else re.sub(r"\s+", " ", self.text).strip(" :")
        if text:
            self.lines.append(text)
        self.text = start

    def handle_starttag(self, tag, attributes):
        if tag == "article":
            self.inside = True
        elif tag in BLOCKS:
            self.end_line({"h2": "## ", "h3": "### ", "h4": "**", "li": "- ", "dt": "- ", "tr": "- "}.get(tag, ""))
            self.code = tag == "pre"
            if self.code:
                self.lines.append("```")
        elif tag == "code" and not self.code:
            self.text += "`"
        elif tag == "kbd":
            self.text += "+" if self.text.endswith("\1") else ""
        elif tag in ("td", "dd") or (tag == "span" and self.text.startswith("- ")):
            self.text += ": "

    def handle_endtag(self, tag):
        if tag == "article":
            self.end_line()
            self.inside = False
        elif tag == "pre":
            self.end_line()
            self.lines.append("```")
            self.code = False
        elif tag in ("p", "li", "tr", "h2", "h3", "h4"):
            self.end_line()
        elif tag == "code" and not self.code:
            self.text += "`"
        elif tag == "kbd":
            self.text += "\1"  # a key directly before another one: they are pressed together

    def handle_data(self, data):
        if self.inside:
            if self.text.endswith("\1") and data.strip():
                self.text = self.text[:-1]
            elif self.text.endswith("\1"):
                return
            self.text += data


def convert(page):
    parser = Page()
    parser.feed(LABELS.sub("", page))
    return "\n".join(line.replace("\1", "") for line in parser.lines).replace("’", "'")


if __name__ == "__main__":
    left = set(CORRECTIONS)
    OUT.mkdir(parents=True, exist_ok=True)
    for path in sorted(pathlib.Path(sys.argv[1]).glob("*/index.html")):
        if path.parent.name not in LEAVE_OUT:
            title = re.search(r"<h1[^>]*>(.*?)</h1>", path.read_text(), re.S)
            title = re.sub(r"<[^>]+>", "", title[1]).strip().replace("’", "'") if title else path.parent.name
            text = convert(path.read_text())
            text = PLAIN_NAME.sub(r"\1:", text)
            for old, new in CORRECTIONS.items():
                if old in text:
                    text = text.replace(old, new)
                    left.discard(old)
            (OUT / f"{path.parent.name}.md").write_text(f"# {title}\n{text}\n")
    for old in left:
        print("No longer on the website, take the correction out:", old)
    # The website may still call the apps by names they had before
    subprocess.run([sys.executable, pathlib.Path(__file__).parents[2] / "scripts/app-names.py"], check=True)
