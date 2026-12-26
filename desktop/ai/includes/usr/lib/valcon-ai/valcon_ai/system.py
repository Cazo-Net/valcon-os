"""What the assistant can see of the computer it runs on. Nothing here changes anything."""
import hashlib
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from . import sandbox

UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9@:._-]{0,100}\Z")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9+._-]{0,60}\Z")
READ_LIMIT = 4_000_000
FAILED = "THIS COMMAND FAILED"

# Fixed commands. {name} is a service or package name that has passed a check.
TOPICS = {
    "overview": ("version, kernel, processor, memory, disk", [["uname", "-srm"], ["uptime"], ["free", "-h"], ["df", "-hT", "-x", "tmpfs", "-x", "devtmpfs"]]),
    "services": ("running and failed services, or one service by name", [
        ["systemctl", "--no-pager", "--failed", "--plain"],
        ["systemctl", "--no-pager", "--plain", "--no-legend", "--type=service", "--state=running", "list-units"]]),
    "logs": ("recent warnings and errors, or one service's log by name", [["journalctl", "--no-pager", "-b", "-p", "warning", "-n", "60"]]),
    "processes": ("what uses the processor and memory", [["ps", "-eo", "pid,user,%cpu,%mem,etime,args", "--sort=-%cpu", "--cols", "150"]]),
    "network": ("addresses, routes, DNS and listening ports", [["ip", "-brief", "address"], ["ip", "route"], ["cat", "/etc/resolv.conf"], ["ss", "-tulnp"]]),
    "storage": ("disks and mounts", [["lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS"], ["df", "-hT"]]),
    "hardware": ("processor and devices", [["lscpu"], ["lspci"]]),
    "packages": ("installed software, by name", [["dpkg-query", "-W", "-f", "${binary:Package} ${Version}\n"]]),
}
ONE = {
    "services": [["systemctl", "--no-pager", "-n", "20", "status", "{name}"], ["systemctl", "--no-pager", "cat", "{name}"]],
    "logs": [["journalctl", "--no-pager", "-b", "-n", "100", "-u", "{name}"]],
    "packages": [["dpkg-query", "-W", "-f", "${Package} ${Version} ${Status}\n${Description}\n", "{name}"], ["dpkg-query", "-L", "{name}"]],
}


def run(argv):
    """These need the system bus, so they run outside the sandbox, as the user."""
    if not shutil.which(argv[0], path=sandbox.PATH):
        return f"({argv[0]} is not installed)"
    env = {"PATH": sandbox.PATH, "LC_ALL": "C.UTF-8", "TERM": "dumb", "SYSTEMD_COLORS": "0", "HOME": str(Path.home())}
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20, env=env)
        text = p.stdout[:READ_LIMIT].decode(errors="replace").strip()
        # systemctl status uses 1 to 4 for a service that is not running, which is an answer.
        failed = p.returncode and not (argv[0] == "systemctl" and "status" in argv and p.returncode < 5)
        return f"{text}\n({FAILED}, exit {p.returncode}: it says nothing about the state)" if failed else text or "(nothing listed)"
    except subprocess.TimeoutExpired:
        return "(took too long)"


def commands(topic, name=""):
    """The fixed commands behind a topic."""
    if topic not in TOPICS:
        raise ValueError(f"topic must be one of {', '.join(TOPICS)}")
    if not name:
        return TOPICS[topic][1]
    if topic not in ONE:
        return TOPICS[topic][1]  # a name the topic has no use for is left out, not refused
    if "/" in name:  # the small model asks for a file's facts here too, and finds the right function only when told
        raise ValueError(f"{name} is a file, not a service or package. read_file gives a file's type, size and SHA-256")
    if not UNIT.match(name):
        raise ValueError(f"{name!r} is not a valid name")
    return [[a.replace("{name}", name) for a in c] for c in ONE[topic]]


def info(topic, name=""):
    return "\n".join(f"$ {' '.join(c)}\n{run(c)}\n" for c in commands(topic, name))


def release():
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        return "Linux"


def summary():
    """A few lines about this computer for the start of every conversation."""
    memory = next((int(s.split()[1]) / 2**20 for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemTotal")), 0)
    cpu = next((s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")), platform.machine())
    disk = shutil.disk_usage("/")
    live = ""
    if Path("/run/live/medium").exists():
        kept = ("but USB Storage is open, so files are kept on the USB stick." if os.path.ismount("/run/live/persistence/valcon-storage")
                else "so all files of this session are lost at shutdown or restart.")
        live = f" Running from the live image: Valcon is not installed on this computer's disk, {kept}"
    return (f"This computer: {release()}, Linux {platform.release()} on {platform.machine()}, {cpu}, {memory:.0f} GB memory, "
            f"{disk.free / 1e9:.0f} GB disk free.{live} User: {os.environ.get('USER', '?')}. Folder: {Path.cwd()}")


def manual(command, search=""):
    """A command's manual page, or its --help text."""
    if not NAME.match(command):
        raise ValueError(f"{command!r} is not a command name")
    found = shutil.which(command, path=sandbox.PATH)
    text = sandbox.read(["man", "--", command]) if shutil.which("man", path=sandbox.PATH) else ""
    if len(text) < 200 and found:
        text = sandbox.read([found, "--help"], timeout=10)
    if not found:
        text = f"{command} is not installed on this system.\n{text}"
    return search_lines(re.sub(r".\x08", "", text), search, 3)


def search_lines(text, search, around=0, small=3000):
    """Keep the lines that contain a text, and say how much was left out.

    The model often searches for the wrong words, and then reports that nothing is there.
    So a short text is returned whole, and a search that finds nothing returns the text.
    """
    if not search or len(text) <= small:
        return text
    lines = text.splitlines()
    keep = sorted({j for i, s in enumerate(lines) if search.lower() in s.lower()
                   for j in range(max(0, i - around), min(len(lines), i + around + 1))})
    if not keep:
        return f"(No line contains {search!r}. That proves nothing about the rest, which starts and ends like this.)\n{text}"
    return f"({len(keep)} of {len(lines)} lines, those with {search!r})\n" + "\n".join(f"{i + 1}: {lines[i]}" for i in keep)


def read_file(path, search=""):
    """Describe a file and return its text, or the readable strings of a binary."""
    if path.is_dir():
        rows = [f"{'d' if p.is_dir() else '-'} {p.lstat().st_size:>12} {p.name}" for p in sorted(path.iterdir())[:300]]
        return search_lines(f"Folder {path}\n" + "\n".join(rows), search)
    if not path.is_file():  # a device or a pipe could block for ever
        raise ValueError(f"{path} is not a file")
    digest, size = hashlib.sha256(), path.stat().st_size
    with open(path, "rb") as f:
        data = f.read(READ_LIMIT)
        digest.update(data)
        while block := f.read(1 << 20):
            digest.update(block)
    kind = sandbox.read(["file", "--brief", "--", str(path)], show=path).strip() if shutil.which("file", path=sandbox.PATH) else "unknown"
    head = f"File {path}: {kind}; {size} bytes; sha256 {digest.hexdigest()}"
    if size > READ_LIMIT:
        head += f"; only the first {READ_LIMIT} bytes were read"
    if b"\0" in data[:8192]:
        text = "\n".join(s.decode() for s in re.findall(rb"[\x20-\x7e]{6,}", data))
        if not search:
            text = "Some of its readable strings:\n" + text[:1000]
    else:
        text = data.decode(errors="replace")
    return head + "\n" + search_lines(text, search)
