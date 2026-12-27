"""Turn the copied live system into an installed one. finish-install does the work."""
import json
import pathlib
import re
import subprocess

import libcalamares


def pretty_name():
    return "Setting up the boot menu and removing the installer."


ANSWERS = pathlib.Path("/run/valcon-setup/answers.json")     # of the setup before the live desktop
UNTRANSLATED = {"ms_MY"}    # the setup offers these, but the installer has no translation


def keep_language(root, in_target):
    """The installer takes the system's language from its own, so for these it would choose English."""
    language = json.loads(ANSWERS.read_text())["language"] if ANSWERS.exists() else ""
    files = [file for file in (root / "etc/default/locale", root / "etc/locale.conf") if file.exists()]
    if language not in UNTRANSLATED or not any(re.search("(?m)^LANG=en_", file.read_text()) for file in files):
        return
    listed = root / "etc/locale.gen"
    line = f"{language}.UTF-8 UTF-8"
    if line not in (text := listed.read_text()).splitlines():
        listed.write_text(text.rstrip("\n") + f"\n{line}\n")
        in_target(["locale-gen"])
    for file in files:
        file.write_text(re.sub("(?m)^LANG=.*", f"LANG={language}.UTF-8", file.read_text()))


def run():
    storage = libcalamares.globalstorage
    command = ["/usr/share/valcon/finish-install", storage.value("firmwareType"), storage.value("username")]
    if storage.value("firmwareType") != "efi":
        # Empty when the person chose to install no boot loader.
        command.append((storage.value("bootLoader") or {}).get("installPath") or "")
    log = []
    try:
        keep_language(pathlib.Path(storage.value("rootMountPoint")), libcalamares.utils.check_target_env_call)
        if subprocess.run(["systemd-detect-virt", "--quiet", "--vm"]).returncode == 0:
            # As in the ready-made machines: Linux 7.3's check of its clocks can stand still at the start of a slow
            # virtual machine, see vm/README.md. A real computer keeps it, because it finds bad clocks.
            pathlib.Path(storage.value("rootMountPoint"), "etc/default/grub.d/virtual-machine-clock.cfg").write_text(
                'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX tsc=nowatchdog"\n')
        libcalamares.utils.target_env_process_output(command, log.append)
    except Exception as error:
        libcalamares.utils.warning(f"finish-install failed: {error}")
        return ("Valcon could not finish the installation", "".join(log[-15:]))
    return None
