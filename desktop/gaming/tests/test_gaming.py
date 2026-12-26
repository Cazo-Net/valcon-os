#!/usr/bin/env python3
"""Install and remove the Gaming add-on for real, and compare the system before and after.

../../tests/containers.py runs it in throwaway containers. Steam itself is not started: a script
stands in for it, and says what Steam says while it updates itself.
"""
import configparser
import importlib.machinery
import importlib.util
import io
import itertools
import json
import os
import pathlib
import pwd
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path[:0] = ["/desktop/tests", "/usr/lib/valcon-apps", "/usr/lib/valcon-gaming", "/desktop/desktops/kde/includes/usr/lib/valcon"]
from addon_case import AddonCase, ContainerCase, WindowCase, sh, snapshot

TOOL = "/usr/bin/valcon-gaming"
STATE = pathlib.Path("/var/lib/valcon-gaming")


def tool(*args, secret="", env=None):
    return subprocess.run([TOOL, *args], input=secret, capture_output=True, text=True, env=env)


def load():
    """The tool as a module, for trying it with graphics cards that a container does not have."""
    loader = importlib.machinery.SourceFileLoader("valcon_gaming", TOOL)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("valcon_gaming", loader))
    loader.exec_module(module)
    module.addon.prepare_root()
    return module


def script(path, text):
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)


class Gaming(AddonCase):
    def tearDown(self):
        if STATE.exists():
            tool("remove", "--delete-games")

    def test_nothing_is_added_before_it_is_chosen(self):
        self.assertEqual(tool("status").stdout.strip(), "not installed")
        self.assertEqual(sh("dpkg --print-foreign-architectures").stdout, "")
        self.assertNotIn("contrib", sh("cat /etc/apt/sources.list /etc/apt/sources.list.d/*").stdout)
        self.assertIn("personal, non-commercial", tool("info").stdout)

    def test_install_then_remove_restores_the_system(self):
        os.chmod("/home/worker", 0o755)
        said = self.works(tool("--progress", "install", secret="correct horse\n")).partition("== Making the gaming account")[0]
        shares = [float(share) for share in re.findall(r"%% ([\d.]+) ", said)]
        # apt itself goes back a little at times. The window leaves that out.
        self.assertGreater(min(after - before for before, after in zip(shares, shares[1:])), -.01)
        self.assertTrue(shares[0] < .1 and shares[-1] > .9, shares)
        self.assertEqual(tool("status").stdout.strip(), "installed")
        self.assertEqual(sh("dpkg-query -W -f '${db:Status-Abbrev}' steam-installer").stdout, "ii ")
        self.assertEqual(sh("dpkg -s steam-devices").returncode, 1)
        # Nothing by Valve is on the disk yet: Debian's package only holds the downloader.
        self.assertEqual(sh("find / -xdev -name 'bootstraplinux*' -o -xdev -name 'steam_*.tar.gz'").stdout, "")
        # Only steam-installer can come from contrib.
        self.assertIn("Candidate: (none)", sh("apt-cache policy python3-stravalib").stdout)
        # The gaming account has a password, no extra groups, and cannot read the worker's files.
        self.assertEqual(sh("id -Gn gaming").stdout.strip(), "gaming")
        self.assertTrue(sh("getent shadow gaming").stdout.split(":")[1].startswith("$"))
        self.assertNotEqual(sh("runuser -u gaming -- cat /home/worker/client.txt").returncode, 0)
        self.assertEqual(sh("runuser -u worker -- cat /home/worker/client.txt").stdout, "secret\n")
        self.assertNotEqual(sh("runuser -u worker -- ls /home/gaming").returncode, 0)
        # It may not schedule jobs, which would run while it is logged out. Others still may.
        self.assertIn("not allowed", sh("runuser -u gaming -- crontab -l").stderr)
        self.assertIn("no crontab for worker", sh("runuser -u worker -- crontab -l").stderr)
        self.assertIn("already installed", tool("install", secret="correct horse\n").stderr)
        # A routine cleanup must not take libraries that Steam needs.
        self.assertEqual(sh("apt-get -s autoremove | grep ^Remv").stdout, "")

        # Removal must not depend on anything in the account's home folder, where a game can delete it.
        self.assertEqual(sh("runuser -u gaming -- find /home/gaming -mindepth 1 -delete").returncode, 0)
        # Add-ons from before 25 December 2026 also left this file, which Valcon has for everyone now.
        pathlib.Path("/etc/modules-load.d/valcon-gaming.conf").write_text("ntsync\n")
        self.works(tool("remove", "--delete-games"))
        self.same_as(self.before)

    def test_games_are_kept_unless_deletion_is_asked_for(self):
        pathlib.Path("/etc/cron.deny").write_text("someone\n")  # the user's own list, which must come back unchanged
        self.before = snapshot()
        self.assertEqual(tool("install", secret="correct horse\n").returncode, 0)
        save = pathlib.Path("/home/gaming/save.dat")
        save.write_text("level 9")
        self.assertEqual(tool("remove").returncode, 0)
        self.assertEqual(tool("status").stdout.strip(), "not installed, games kept")
        self.assertEqual(sh("getent shadow gaming").stdout.split(":")[7], "1")
        self.assertEqual(tool("install", secret="another password\n").returncode, 0)
        self.assertEqual(save.read_text(), "level 9")
        self.assertEqual(sh("getent shadow gaming").stdout.split(":")[7], "")
        self.assertEqual(tool("remove", "--delete-games").returncode, 0)
        self.same_as(self.before)

    def test_a_failed_install_is_undone(self):
        pathlib.Path("/usr/sbin/chpasswd").rename("/usr/sbin/chpasswd.off")
        try:
            result = tool("install", secret="correct horse\n")
        finally:
            pathlib.Path("/usr/sbin/chpasswd.off").rename("/usr/sbin/chpasswd")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Gaming was not added", result.stderr)
        self.same_as(self.before)

    def test_an_interrupted_install_can_be_removed(self):
        self.cut_short(TOOL, "install", after=10, secret="correct horse\n")
        self.assertIn("incomplete", tool("status").stdout)
        self.assertNotEqual(sh("dpkg --audit").stdout, "")
        self.assertIn("cut short", tool("install", secret="correct horse\n").stderr)
        self.works(tool("remove", "--delete-games"))
        self.same_as(self.before)

    def test_an_interrupted_removal_can_be_finished(self):
        self.works(tool("install", secret="correct horse\n"))
        for word, after in (("Removing", 20), ("Purging", 5)):  # apt removes all packages first, and then their settings
            self.cut_short(TOOL, "remove", after=after, word=word)
            self.assertIn("incomplete", tool("status").stdout)
            self.assertFalse(load().load()["new_account"])  # so that the games stay
        self.works(tool("remove"))
        self.assertEqual(sh("ls /home/gaming/.config/autostart").stdout, "valcon-gaming.desktop\n")
        self.works(tool("remove", "--delete-games"))
        self.same_as(self.before)

    def test_an_account_that_was_deleted_can_come_back(self):
        self.works(tool("install", secret="correct horse\n"))
        save = pathlib.Path("/home/gaming/save.dat")
        save.write_text("level 9")
        self.works(sh("userdel gaming && useradd guest"))  # this one gets the number that is free now
        self.assertIn("incomplete", tool("status").stdout)
        self.assertIn("Run: valcon-gaming remove", tool("install", secret="correct horse\n").stderr)
        self.works(tool("remove"))
        self.works(tool("install", secret="correct horse\n"))
        self.assertEqual(tool("status").stdout.strip(), "installed")
        self.assertEqual(sh(f"runuser -u gaming cat {save}").stdout, "level 9")
        self.works(tool("remove", "--delete-games"))
        self.works(sh("userdel guest"))
        self.same_as(self.before)

    def test_software_the_user_added_later_survives(self):
        self.assertEqual(tool("install", secret="correct horse\n").returncode, 0)
        self.assertEqual(sh("apt-get install -y --no-install-recommends mesa-utils-bin:i386 zenity").returncode, 0)
        self.assertIn("32-bit support stays", self.works(tool("remove", "--delete-games")))
        for package in ("mesa-utils-bin:i386", "zenity"):
            self.assertEqual(sh(f"dpkg-query -W -f '${{db:Status-Abbrev}}' {package}").stdout, "ii ", package)
        self.assertNotEqual(sh("dpkg-query -W -f '${db:Status-Abbrev}' steam-installer").stdout, "ii ")
        self.assertEqual(sh("apt-get check").returncode, 0)

    def with_card(self, vendor, device, driver):
        gaming = load()
        card = gaming.cards.Card("Test card", vendor, device, driver)
        self.enterContext(mock.patch("valcon_graphics.cards.cards", return_value=[card]))
        return gaming

    def test_an_amd_card_gets_the_newest_drivers_for_32_bit_too(self):
        gaming = self.with_card(0x1002, 0x744c, "amdgpu")
        self.assertIn("Test card: Ready for games and 3D. Its driver is part of Valcon.", gaming.information())
        gaming.install("correct horse")
        for package in ("mesa-vulkan-drivers", "mesa-vulkan-drivers:i386"):
            self.assertIn("~bpo13", sh(f"dpkg-query -W -f '${{Version}}' {package}").stdout)
        gaming.remove(delete_games=True, with_drivers=True)
        self.same_as(self.before)

    def test_one_click_brings_nvidia_s_driver_for_an_rtx_2060(self):
        gaming = self.with_card(0x10de, 0x1f08, "nouveau")
        self.assertIn("NVIDIA's terms: https://", gaming.information())
        gaming.install("correct horse")
        self.assertEqual(sh("dpkg-query -W -f '${db:Status-Abbrev}' nvidia-driver nvidia-driver-libs:i386").stdout, "ii ii ")
        gaming.remove(delete_games=True)
        self.assertEqual(sh("dpkg-query -W -f '${db:Status-Abbrev}' nvidia-driver").stdout, "ii ")  # Blender may use it
        gaming.drivers.remove(gaming.drivers.NVIDIA)
        self.same_as(self.before)

    def test_a_driver_that_fails_takes_gaming_with_it(self):
        gaming = self.with_card(0x10de, 0x1f08, "nouveau")
        with (mock.patch("valcon_graphics.drivers.check_module", side_effect=gaming.Problem("It could not be built.")),
              self.assertRaisesRegex(gaming.Problem, "Gaming was not added.*could not be built")):
            gaming.install("correct horse")
        self.same_as(self.before)

    def test_frames_and_monitors(self):
        load()
        import frames
        folder = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.multiple(frames, HUD=folder / "MangoHud/MangoHud.conf", SEEN=folder / "seen"))
        self.assertEqual(frames.hud(), (0, False))
        frames.set_hud(60, True)
        self.assertEqual(frames.hud(), (60, True))
        frames.HUD.write_text(frames.HUD.read_text() + "gpu_temp\n")
        frames.set_hud(0, False)
        self.assertEqual(frames.hud(), (0, False))
        self.assertIn("gpu_temp\n", frames.HUD.read_text())  # the user's own lines stay
        frames.HUD.write_text("fps_limit=30,60\nposition=top-right\n")  # a file without Valcon's lines
        self.assertEqual(frames.hud(), (30, True))

        def mode(name, width, height, speed):
            return {"id": name, "size": {"width": width, "height": height}, "refreshRate": speed}
        outputs = [
            {"name": "DP-1", "connected": True, "enabled": True, "currentModeId": "a", "vrrPolicy": 0,
             "modes": [mode("a", 2560, 1440, 59.95), mode("b", 2560, 1440, 143.97), mode("c", 1920, 1080, 239.8)]},
            {"name": "HDMI-1", "connected": True, "enabled": True, "currentModeId": "a", "modes": [mode("a", 1920, 1080, 60)]},
            {"name": "DP-2", "connected": False, "enabled": False, "currentModeId": "", "modes": []}]
        script(folder / "kscreen-doctor", f"""echo "$@" >> {folder}/calls
            [ "$1" = --json ] && cat <<'EOF' || true\n{json.dumps({"outputs": outputs})}\nEOF\n""")
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}"))
        first, second = frames.monitors(json.dumps({"outputs": outputs}))
        self.assertEqual((first.speed, first.fastest, first.fastest_mode, first.follows), (59.95, 143.97, "b", False))
        self.assertEqual((second.speed, second.fastest, second.follows), (60, 60, None))
        self.assertEqual(frames.limits([]), [0, 30, 60])
        self.assertEqual(frames.limits([second], 75), [0, 30, 60, 75])  # also one that the user typed
        first.speed = first.fastest  # just below that, or it can't wait for the game, as it does from the next one on
        self.assertEqual(frames.limits([first]), [0, 30, 60, 120, 141])
        self.assertEqual(frames.limits([second, first]), [0, 30, 60, 120, 141])  # the faster one counts too
        frames.prepare()
        frames.follow_games()  # must not switch it on again, if the user switched it off
        self.assertEqual(frames.limits([first]), [0, 30, 60, 120, 144])
        first.use_fastest()
        calls = [line for line in (folder / "calls").read_text().splitlines() if line != "--json"]
        self.assertEqual(calls, ["output.DP-1.vrrpolicy.automatic", "output.DP-1.mode.b"])

        frames.SEEN.unlink()
        always = frames.Monitor("DP-1", 2560, 1440, 144, 144, "b", True)
        with mock.patch.object(frames, "ask", return_value=[always]):
            frames.follow_games()  # leaves a monitor alone that waits already, also outside of games
        self.assertEqual((len((folder / "calls").read_text().splitlines()), frames.seen()), (len(calls) + 2, ["DP-1"]))
        with mock.patch.object(frames.subprocess, "run", side_effect=subprocess.TimeoutExpired("kscreen-doctor", 5)):
            self.assertEqual((frames.ask(), always.follow(True)), ([], False))  # KDE is too busy to answer

    def test_the_login_screen_opens_only_behind_a_locked_desktop(self):
        # Stand-ins for logind and the display manager, which a container does not have.
        fakes = pathlib.Path("/tmp/fakes")
        fakes.mkdir()
        shutil.chown(fakes, "worker")
        script(fakes / "loginctl", """cd /tmp/fakes
            case $1 in
            show-user) echo $SESSION ;;
            lock-session) echo lock $2 >> calls ;;
            show-session) echo >> asked; [ $(wc -l < asked) -ge $LOCKS_AT ] && echo yes || echo no ;;
            esac""")
        script(fakes / "dbus-send", "echo switch >> /tmp/fakes/calls")

        def play(session, locks_at):
            for name in ("asked", "calls"):
                (fakes / name).unlink(missing_ok=True)
            result = sh(f"runuser -u worker -- env PATH={fakes}:$PATH SESSION={session} LOCKS_AT={locks_at} {TOOL} play")
            return result, sh(f"cat {fakes}/calls").stdout.splitlines()

        sh("useradd gaming")
        STATE.mkdir()
        (STATE / "state.json").write_text(json.dumps({"finished": True}))
        try:
            result, calls = play(session="7", locks_at=3)
            self.assertEqual((result.returncode, calls), (0, ["lock 7", "switch"]), result.stderr)
            for session, expected in (("7", ["lock 7"]), ("", [])):
                result, calls = play(session, locks_at=1000)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("did not lock", result.stderr)
                self.assertEqual(calls, expected)
        finally:
            shutil.rmtree(STATE)
            sh("userdel gaming")

    def test_refusals_change_nothing(self):
        self.assertIn("needs a password", tool("install", secret="\n").stderr)
        self.assertIn("not installed", tool("remove").stderr)
        sh("useradd --create-home gaming")
        try:
            self.assertIn("did not make", tool("install", secret="correct horse\n").stderr)
            self.assertIn("left alone", tool("remove", "--delete-games").stderr)
            self.assertTrue(pwd.getpwnam("gaming"))
        finally:
            sh("userdel --remove gaming")
        self.assertIn("administrator", sh(f"runuser -u worker -- {TOOL} install").stderr)
        self.same_as(self.before)


class Play(ContainerCase):
    def test_each_game_has_the_computer_to_itself(self):
        load()
        import steam
        place = self.folder()
        script(place / "reaper", "sleep 7")  # stands in for what Steam starts for a game
        script(place / "steam", f"{place}/reaper SteamLaunch AppId=10 -- a & {place}/reaper SteamLaunch AppId=20 -- b & wait; exit 3")
        with mock.patch.object(steam, "COMMAND", str(place / "steam")), mock.patch("games.start_unit") as start:
            self.assertEqual(steam.run([]), 3)
        self.assertEqual([call.args[0] for call in start.mock_calls], ["valcon-game"] * 2)
        self.assertEqual(len({call.args[1] for call in start.mock_calls}), 2)

        import games
        with mock.patch.object(games, "OFF", place / "settings/off"), mock.patch.object(steam, "COMMAND", str(place / "steam")), \
                mock.patch("games.start_unit") as start:
            games.set_game_mode(False)
            steam.run([])
        start.assert_not_called()

    def test_the_computer_stays_awake_while_steam_downloads(self):
        load()
        import steam
        asked, place = self.power_service(), self.folder()
        (place / ".steam").mkdir()
        for size, expected in ((1, []), (9, [("Inhibit", "Steam", "A game is downloading"), ("UnInhibit", 7)])):
            script(place / "steam", f"echo $$ > {place}/.steam/steam.pid; dd if=/dev/zero of={place}/game bs=1M count={size}; sleep 13")
            clock = mock.Mock(monotonic=mock.Mock(side_effect=itertools.count(1000, 200)))  # 200 seconds pass each time
            with mock.patch.multiple(steam, HOME=place, COMMAND=str(place / "steam"), time=clock):
                steam.run([])
            self.assertEqual(asked, expected, f"{size} MB")

    def test_the_screen_stays_on_until_the_game_ends(self):
        load()
        asked, game = self.power_service(), subprocess.Popen(["sleep", "60"])
        self.enterContext(mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.folder())))
        self.holds(asked, ("Inhibit", "Gaming", "A game is running"), "/usr/lib/valcon-gaming/keep_awake.py", str(game.pid), ends=game)

    def test_the_computer_stays_awake_until_a_scan_ends(self):
        load()
        self.holds(self.power_service(), ("Inhibit", "Valcon", "A scan is running"),
                   "/usr/lib/valcon-apps/valcon_apps/awake.py", "Valcon", "A scan is running")

    def holds(self, asked, request, *command, ends=None):
        program = subprocess.Popen([sys.executable, "-I", *command])
        self.addCleanup(program.kill)
        time.sleep(3)
        self.assertEqual(asked, [request])
        self.power_starts_again()
        time.sleep(1)
        self.assertEqual(asked, [request] * 2)
        (ends or program).terminate()
        program.wait(10)
        time.sleep(1)
        self.assertEqual(asked, [request] * 2 + ["Taken back"] * 2)


class Library(ContainerCase):
    """Which programs are games, and the list of them in Settings."""

    def setUp(self):
        load()
        import check
        import games
        import library
        self.check, self.games, self.code, self.home = check, games, library, self.folder()
        self.menu = self.home / "share/applications"
        self.menu.mkdir(parents=True)
        self.enterContext(mock.patch.multiple(library, DATA=self.home / "share", MENU=self.menu, CHOSEN=self.home / "games", STEAM=self.home / "steamapps"))
        self.enterContext(mock.patch.multiple(games, OFF=self.home / "off", QUIET=self.home / "quiet"))
        self.entry("org.example.Race", "Race", "Game;ArcadeGame;", "race --play")
        self.entry("org.example.Video", "Video", "AudioVideo;", "video %U")

    def entry(self, app, name, categories, command):
        (self.menu / f"{app}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nCategories={categories}\nExec={command}\n")

    def noticed(self, app="", **process):
        """If game mode starts for a program with this name and these files in /proc."""
        with mock.patch.object(self.check, "read", lambda _pid, name: process.get(name, "")), \
                mock.patch.object(self.check, "program", lambda _pid: process.get("exe", "")), mock.patch.object(self.check, "start_unit") as start:
            self.check.main(f"1234:{app}")
        if start.mock_calls:
            start.assert_called_once_with("valcon-game", 1234)
        return bool(start.mock_calls)

    def test_games_are_told_from_other_programs(self):
        self.assertTrue(self.noticed("org.example.Race"))
        self.assertTrue(self.noticed("race", cmdline="/usr/games/race\0--play\0"))  # it has another name than its menu entry
        self.assertFalse(self.noticed("org.example.Video", maps="/usr/lib/libSDL2-2.0.so.0"))
        self.assertFalse(self.noticed("valcon-gaming"))
        self.assertFalse(self.noticed("org.example.Race", cgroup="0::/user.slice/app-flatpak-com.valvesoftware.Steam-12.scope"))
        # Not in the menu, and it fills the screen.
        self.assertTrue(self.noticed("Shooter.x86_64", exe="/home/worker/Shooter/Shooter.x86_64", maps="7f00 r-xp /home/worker/Shooter/UnityPlayer.so"))
        self.assertTrue(self.noticed("", exe="/home/worker/old", maps="7f00 r-xp /usr/lib/x86_64-linux-gnu/libSDL-1.2.so.0"))
        self.assertTrue(self.noticed("game.exe", exe="/opt/wine/bin/wine64-preloader"))
        self.assertFalse(self.noticed("", exe="/home/worker/slides", maps="7f00 r-xp /usr/lib/libQt6Gui.so.6"))
        self.assertFalse(self.noticed("mpv", exe="/usr/bin/mpv", maps="7f00 r-xp /usr/lib/x86_64-linux-gnu/libSDL2-2.0.so.0"))
        self.assertFalse(self.noticed("", exe=""))  # it has ended already

    def test_the_user_knows_better(self):
        self.code.choose("org.example.Race", False)
        self.code.choose("org.example.Video", True)
        self.assertFalse(self.noticed("org.example.Race"))
        self.assertTrue(self.noticed("org.example.Video"))
        mine, others = self.code.games()
        self.assertIn("Video", [game.name for game in mine])
        self.assertEqual(others["org.example.Race"], "Race")
        self.code.choose("org.example.Race", True)
        self.code.choose("org.example.Video", False)
        self.assertEqual([path for path in (self.home / "games").rglob("*") if path.is_file()], [])  # as it was
        self.assertTrue(self.noticed("org.example.Race"))
        for bad in ("../../x", "a b", ""):
            with self.assertRaises(self.code.Problem):
                self.code.choose(bad, True)
        self.games.set_game_mode(False)
        self.assertFalse(self.noticed("org.example.Race"))

    def test_a_program_from_the_hub_is_known_by_what_started_it(self):
        """Its window and its file have names that no menu entry has, so what the user said about it was not found when it filled the screen."""
        windows, linux = ("a" * 24, "b" * 24)
        for number, kind in enumerate(("Game;", "Utility;")):
            self.entry(f"valcon-windows-{windows}-{number}", "Fun", kind, f"/usr/bin/valcon-windows start {windows} {number}")
        self.entry(f"valcon-linux-{linux}", "Player", "Utility;", f"/usr/bin/valcon-linux-app start {linux}")

        def noticed(kind, key, exe, maps="", app=""):
            told = {40: {"cmdline": "fun.exe\0", "stat": "40 (a (b) c) S 30 1", "maps": maps}, 30: {"cmdline": "python3\0", "stat": "30 (python3) S 20 1"},
                    20: {"cmdline": f"bwrap\0--bind\0/home/worker/.local/share/valcon-{kind}/apps/{key}/home\0", "stat": "20 (bwrap) S 1 1"}}
            with mock.patch.object(self.check, "read", lambda number, name: told[number].get(name, "")), \
                    mock.patch.object(self.check, "program", return_value=exe), mock.patch.object(self.check, "start_unit") as start:
                self.check.main(f"40:{app}")
            return bool(start.mock_calls)
        game, wine = f"valcon-windows-{windows}-0", "/wine/bin/wine"
        self.assertTrue(noticed("windows", windows, wine, app="fun.exe"))
        self.code.choose(game, False)
        self.assertFalse(noticed("windows", windows, wine, app="fun.exe"))
        self.assertFalse(noticed("windows", windows, wine, app=game))
        self.code.choose(game, True)
        self.code.choose(f"valcon-windows-{windows}-1", False)   # the editor of a game says nothing about the game
        self.assertTrue(noticed("windows", windows, wine, app=game))
        self.assertTrue(noticed("windows", "c" * 24, wine))   # one that has no entry yet
        sdl = "7f00 r-xp /app/squashfs-root/usr/lib/libSDL2-2.0.so.0"
        for exe in ("/app/squashfs-root/player", f"/home/worker/.local/share/valcon-linux/apps/{linux}/app/squashfs-root/player"):   # behind the seal, and without it
            self.assertFalse(noticed("linux", linux, exe, sdl))
        self.code.choose(f"valcon-linux-{linux}", True)
        self.assertTrue(noticed("linux", linux, "/app/squashfs-root/player", sdl))

    def test_a_file_becomes_a_game_in_the_menu(self):
        folder = self.home / 'My "best" $games %U `x` \\ y'
        folder.mkdir()
        file = folder / "Space_Race-linux.x86_64"
        file.write_text(f"#!/bin/sh\necho $$ > {self.home}/ran\npwd >> {self.home}/ran\n")
        app = self.code.add(file)
        self.assertEqual(app, "valcon-game-space-race")
        game = next(game for game in self.code.games()[0] if game.kind == "own")
        self.assertEqual((game.key, game.name), (app, "Space Race"))
        # The menu reads the line as KDE does: first the value's own backslashes, then the quotes, then the percent signs.
        line = self.code.entry(app)["Exec"].replace("\\\\", "\\")
        word = re.fullmatch(r'valcon-gaming start "((?:[^"\\`$]|\\["\\`$])*)"', line)[1]
        self.assertEqual(re.sub(r"\\(.)", r"\1", word).replace("%%", "%"), str(file))

        code = load()
        with mock.patch("os.execvp", side_effect=lambda _name, command: subprocess.run(command, check=True)), mock.patch.object(code, "start_unit") as start, \
                mock.patch.object(code.frames, "prepare"), mock.patch.object(code, "fastest", lambda *command: [*command]):
            here = os.getcwd()
            self.addCleanup(os.chdir, here)
            code.start(file)
            start.assert_called_once_with("valcon-game", os.getpid())
            self.assertEqual((self.home / "ran").read_text().splitlines()[1], str(folder))
        self.code.remove(game)
        self.assertFalse((self.menu / f"{app}.desktop").exists())
        self.assertTrue(file.exists())

        for name, start, said in (("setup.exe", b"MZ\x90\0", "Windows game"), ("notes.txt", b"hello", "not a program")):
            (folder / name).write_bytes(start)
            with self.assertRaisesRegex(self.code.Problem, said):
                self.code.add(folder / name)
            self.assertFalse(os.access(folder / name, os.X_OK) and os.getuid())

    def test_a_game_from_a_file_is_known_when_its_starter_has_ended(self):
        file = self.home / "Space Race"
        file.write_text("#!/bin/sh\n")
        app = self.code.add(file)
        self.assertEqual(self.code.started_by(str(file)), app)
        self.assertEqual(self.code.started_by("/usr/bin/start"), "")

    def test_a_game_that_can_not_start_is_told(self):
        script(self.home / "notify-send", f'echo "$@" >> {self.home}/told')
        env = {**os.environ, "PATH": f"{self.home}:{os.environ['PATH']}"}
        broken, locked = self.home / "broken", self.home / "locked"
        broken.write_text("#!/no/such/part\n")
        broken.chmod(0o755)
        locked.write_text("#!/bin/sh\n")
        self.assertEqual(tool("start", broken, env=env).returncode, 127)  # valcon-rescue waits for this
        for file, said in (locked, "not allowed to run"), (self.home / "gone", "not there any more"):
            self.assertEqual(tool("start", file, env=env).returncode, 1)
            self.assertIn(said, (self.home / "told").read_text())

        # What valcon-rescue says when systemd tells it how the game ended.
        script(self.home / "systemctl", "echo active")
        rescue = "/desktop/desktops/kde/includes/usr"
        self.addCleanup(shutil.rmtree, "/usr/lib/valcon-rescue", ignore_errors=True)
        shutil.copytree(f"{rescue}/lib/valcon-rescue", "/usr/lib/valcon-rescue", dirs_exist_ok=True)
        (self.home / "share/applications").mkdir(parents=True, exist_ok=True)
        for code, said in (127, "A part that it needs is missing"), (126, "can't run its file"), (1, None):
            (self.home / f"share/applications/valcon-game-g{code}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Race {code}\n")
            (self.home / "told").unlink(missing_ok=True)
            subprocess.run([f"{rescue}/bin/valcon-rescue", "crashed"], check=True, env={
                **env, "XDG_DATA_HOME": str(self.home / "share"), "XDG_RUNTIME_DIR": str(self.home), "MONITOR_SERVICE_RESULT": "exit-code",
                "MONITOR_EXIT_STATUS": str(code), "MONITOR_UNIT": f"app-valcon\\x2dgame\\x2dg{code}@1.service"})
            if said:
                self.assertIn(f"Race {code} did not start {said}" if code == 127 else said, (self.home / "told").read_text())
            else:
                self.assertFalse((self.home / "told").exists())

    def test_games_in_steam_are_listed_without_its_parts(self):
        self.code.STEAM.mkdir()
        for number, name in ((10, "Red Rock %U"), (228980, "Steamworks Common Redistributables"), (1493710, "Proton Experimental"), (1628350, "Steam Linux Runtime 3.0 (sniper)")):
            (self.code.STEAM / f"appmanifest_{number}.acf").write_text(f'"AppState"\n{{\n\t"appid"\t\t"{number}"\n\t"name"\t\t"{name}"\n}}\n')
        (self.code.STEAM / "appmanifest_1.acf").write_text("cut short")
        game, = self.code.in_steam()
        self.assertEqual(self.code.play(game), ["/usr/bin/valcon-gaming", "steam", "steam://rungameid/10"])

    def test_games_on_other_drives_are_listed_and_odd_files_do_no_harm(self):
        drive, gone = self.home / 'My "big" \\ drive', self.home / "unplugged"
        (drive / "steamapps").mkdir(parents=True)
        self.code.STEAM.mkdir()
        written = lambda text: str(text).replace("\\", "\\\\").replace('"', '\\"')  # as Steam does it
        (self.code.STEAM / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n' + "".join(
            f'\t"{n}"\n\t{{\n\t\t"path"\t\t"{written(path)}"\n\t}}\n' for n, path in enumerate((self.code.STEAM.parent, drive, gone, "../odd"))) + '\t"4"\n\t{\n\t\t"path"\t\t"/cut')
        for folder, number, name in ((self.code.STEAM, 10, "Red Rock"), (drive / "steamapps", 20, '"Glow" \\ Ball'), (drive / "steamapps", 10, "Red Rock")):
            (folder / f"appmanifest_{number}.acf").write_text(f'"AppState"\n{{\n\t"appid"\t\t"{number}"\n\t"name"\t\t"{written(name)}"\n}}\n')
        (drive / "steamapps/appmanifest_30.acf").write_bytes(b"\0" * 900)  # after a power cut
        (drive / "steamapps/appmanifest_40.acf").symlink_to(gone)  # can't be read
        self.assertEqual(sorted((game.key, game.name) for game in self.code.in_steam()), [("10", "Red Rock"), ("20", '"Glow" \\ Ball')])

    def test_a_pipe_in_the_place_of_a_file_of_steam_does_not_stop_the_window(self):
        self.code.STEAM.mkdir()
        os.mkfifo(self.code.STEAM / "libraryfolders.vdf")
        os.mkfifo(self.code.STEAM / "appmanifest_10.acf")
        found = []
        look = threading.Thread(target=lambda: found.append((self.code.libraries(), self.code.in_steam())), daemon=True)
        look.start()
        look.join(5)
        self.assertEqual(found, [([self.code.STEAM], [])])

    def test_game_mode_is_said_once_for_all_programs_of_a_game(self):
        script(self.home / "busctl", f'echo "$@" >> {self.home}/said')
        self.enterContext(mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home), PATH=f"{self.home}:{os.environ['PATH']}"))
        first = self.games.tell()
        second = self.games.tell()
        self.assertEqual((self.home / "said").read_text().count("Game mode is on"), 1)
        first.close()
        second.close()
        self.games.tell().close()
        self.assertEqual((self.home / "said").read_text().count("Game mode is on"), 2)
        self.games.set_message(False)
        self.games.tell().close()
        self.assertEqual((self.home / "said").read_text().count("Game mode is on"), 2)


class Download(ContainerCase):
    """The gaming account gets Steam. Each start of the stand-in adds the next text to Steam's log."""
    STARTS = "[2026-12-22 17:33:06] Startup - Steam Client launched with: 'steam' '-textmode' '-exitsteam'\n"
    INSTALLS = "".join(f"[2026-12-22 17:33:59] {line}...\n" for line in ("Extracting package", "Installing update", "Cleaning up"))
    UPDATES = STARTS + "[2026-12-22 17:33:07] Downloading update (252463 of 504927 KB)...\n" + INSTALLS
    NOTHING_NEW = STARTS + "[2026-12-22 17:35:17] Verification complete\n"

    def setUp(self):
        load()
        import steam
        self.steam, self.home = steam, self.folder()
        place = self.home / ".steam/debian-installation"
        self.enterContext(mock.patch.multiple(steam, HOME=self.home, STEAM=place, READY=self.home / "ready", COMMAND=str(self.home / "steam")))

    def fetch(self, *texts, then=""):
        """Get Steam from the stand-in, and return what the window would be told."""
        for number, text in enumerate(texts):
            (self.home / f"start{number}").write_text(text)
        (self.home / "started").unlink(missing_ok=True)
        script(self.home / "steam", f"""cd {self.home}; number=$(cat started 2>/dev/null || echo 0); echo $((number + 1)) > started
            mkdir -p .steam/debian-installation/logs; cat start$number >> .steam/debian-installation/logs/bootstrap_log.txt\n{then}""")
        told = io.StringIO()
        with mock.patch("valcon_apps.addon._told", ()), redirect_stdout(told):
            self.steam.fetch()
        self.assertTrue(self.steam.READY.exists())
        self.assertEqual((self.home / "started").read_text(), f"{len(texts)}\n")
        return told.getvalue()

    def fails(self, reason, *texts, then=""):
        with self.assertRaisesRegex(load().Problem, reason):
            self.fetch(*texts, then=then)
        self.assertFalse(self.steam.READY.exists())

    def test_steam_is_ready_once_it_finds_nothing_more_to_update(self):
        with mock.patch.dict(os.environ, DISPLAY=":0"):
            told = self.fetch(self.UPDATES, self.UPDATES, self.NOTHING_NEW, then='echo "$DISPLAY" >> screen')
        self.assertEqual((self.home / "screen").read_text(), "\n\n\n", "Steam could open windows of its own")
        self.assertIn("Downloading, 252 of 504 MB", told)
        shares = [float(share) for share in re.findall("^%% ([0-9.]+)", told, re.M)]
        self.assertEqual(shares, sorted(shares))
        self.assertGreater(shares[-1], .9)

    def test_a_download_that_was_stopped_goes_on(self):
        self.fetch(self.STARTS + self.INSTALLS, self.UPDATES, self.NOTHING_NEW)  # everything was here already, but not installed

    def test_steam_is_not_ready_when_it_could_not_start_or_update(self):
        self.fails("^Valve's download did not arrive", "", then="exit 60")
        self.fails("^Steam now needs more room.$", "", then="zenity --error --text='Steam now needs\nmore room.\n\nRead on.'; exit 71")
        self.fails("^Steam needs to be online", self.STARTS + "[2026-12-22 17:33:07] Error: Steam needs to be online to update.\n")
        self.fails("does not finish", *[self.UPDATES] * 4)

    def test_a_full_disk_is_not_called_a_bad_connection(self):
        with mock.patch.object(self.steam.shutil, "disk_usage", return_value=mock.Mock(free=10**6)):
            self.fails("^The disk is full", "", then="exit 23")

    def test_debian_s_script_is_only_for_the_first_time(self):
        """Up to 1.0.0.83~ds-3 it installs Steam again at each start, when two files are missing that the 64-bit client can lack."""
        self.assertEqual(self.steam.command(), [self.steam.COMMAND])
        for part in ("ubuntu12_32/steam", "steam.sh", "deb-installer/version"):
            self.assertEqual(self.steam.command(), [self.steam.COMMAND])
            (self.steam.STEAM / part).parent.mkdir(parents=True, exist_ok=True)
            script(self.steam.STEAM / part, f'echo "$@" > {self.home}/said')
        script(self.home / "steam", "exit 1")
        self.assertEqual(self.steam.run(["steam://rungameid/10"]), 0)
        self.assertEqual((self.home / "said").read_text(), "-nominidumps -nobreakpad steam://rungameid/10\n")

    def test_what_was_unpacked_halfway_is_unpacked_again(self):
        self.steam.STEAM.mkdir(parents=True)
        (self.steam.STEAM / "steam.sh").touch()
        self.fetch(self.NOTHING_NEW, then="[ ! -e .steam/debian-installation/steam.sh ] || exit 1")

    def test_stopping_the_download_stops_steam_too(self):
        place = pathlib.Path("/usr/games/steam")
        place.parent.mkdir(exist_ok=True)
        script(place, "sleep 1000 &\nsleep 1000")
        sh("useradd --create-home gaming")
        try:
            tool = subprocess.Popen([TOOL, "fetch"], user="gaming", env={**os.environ, "HOME": "/home/gaming"})
            while len(sh("pgrep -u gaming sleep").stdout.split()) < 2:
                time.sleep(.1)
            tool.terminate()
            self.assertEqual(tool.wait(20), 1)
            self.assertEqual(sh("ps -u gaming -o stat=,args= | grep -v ^Z").stdout, "")
        finally:
            place.unlink()
            sh("pkill -KILL -u gaming; userdel --remove gaming")


class Flatpaks(ContainerCase):
    """The gaming account gets Heroic and GeForce NOW. A script stands in for Matjon's part that installs them."""

    def setUp(self):
        load()
        import flatpaks
        self.flatpaks, self.heroic, self.home = flatpaks, flatpaks.HEROIC, self.folder()
        self.menu = self.home / "applications"
        self.enterContext(mock.patch.multiple(flatpaks, FLATPAK=self.home / "flatpak", MENU=self.menu, STORE=[str(self.home / "store")]))

    def fetch(self, *lines, launcher=None):
        script(self.home / "store", f"echo \"$@\" >> {self.home}/asked\n" + "".join(f"echo '{json.dumps(line)}'\n" for line in lines))
        told = io.StringIO()
        with mock.patch("valcon_apps.addon._told", ()), redirect_stdout(told):
            (launcher or self.heroic).fetch()
        return told.getvalue()

    def test_heroic_comes_with_its_frame_limit_and_menu_entry(self):
        told = self.fetch({"percent": 50, "bytes": 900_000_000}, {"done": True})
        self.assertIn("%% 0.5 Downloading, 450 of 900 MB", told)
        install, update = (self.home / "asked").read_text().splitlines()
        self.assertEqual(install.split()[0], "install")
        self.assertIn("com.heroicgameslauncher.hgl", install)
        self.assertIn("MangoHud", install)
        self.assertEqual(update, "update")
        self.assertIn("Exec=valcon-gaming play heroic %U", (self.menu / "com.heroicgameslauncher.hgl.desktop").read_text())
        from valcon_store import flathub
        self.assertTrue(all(flathub.REF.fullmatch(ref) for ref in self.heroic.wanted))

    def test_geforce_now_comes_from_nvidia(self):
        self.fetch({"done": True}, launcher=self.flatpaks.GEFORCENOW)
        self.assertEqual((self.home / "asked").read_text().splitlines()[0], "install --from "
                         "/usr/share/valcon-gaming/geforcenow.flatpakrepo app/com.nvidia.geforcenow/x86_64/master")
        self.assertIn("Exec=valcon-gaming play geforcenow %U", (self.menu / "com.nvidia.geforcenow.desktop").read_text())
        source = configparser.ConfigParser(interpolation=None)
        source.read(self.flatpaks.GEFORCENOW.wanted[1])
        self.assertTrue(source["Flatpak Repo"]["Url"].startswith("https://international.download.nvidia.com/"))
        self.assertTrue(source["Flatpak Repo"]["GPGKey"])

    def test_nothing_disturbs_a_stream(self):
        with mock.patch.object(self.flatpaks.GEFORCENOW, "running", return_value=991):
            self.assertEqual(self.flatpaks.GEFORCENOW.games(), {"991"})
        with mock.patch.object(self.flatpaks.GEFORCENOW, "running", return_value=None):
            self.assertEqual(self.flatpaks.GEFORCENOW.games(), set())

    def test_heroic_says_why_it_did_not_come(self):
        with self.assertRaisesRegex(load().Problem, "^No space left$"):
            self.fetch({"percent": 50, "bytes": 900_000_000}, {"error": "No space left"})
        with self.assertRaisesRegex(load().Problem, "did not arrive"):
            self.fetch()
        self.assertFalse(self.menu.exists())

    def test_heroic_waits_for_the_part_that_fits_a_new_graphics_driver(self):
        with mock.patch.object(self.flatpaks.subprocess, "run") as run:
            run.return_value.stdout = "nvidia-620-57-04\ndefault\nhost\n"
            self.assertFalse(self.heroic.ready())
            (self.home / "flatpak/app/com.heroicgameslauncher.hgl/current/active").mkdir(parents=True)
            self.assertFalse(self.heroic.ready())
            (self.home / "flatpak/runtime/org.freedesktop.Platform.GL.nvidia-620-57-04").mkdir(parents=True)
            self.assertTrue(self.heroic.ready())

    def test_heroic_runs_when_flatpak_says_so(self):
        with mock.patch.object(self.flatpaks.subprocess, "run") as run:
            run.return_value.stdout = "812\t813\torg.gimp.GIMP\n991\t992\tcom.heroicgameslauncher.hgl\n"
            with mock.patch.object(self.flatpaks.pathlib.Path, "exists", return_value=True):
                self.assertEqual(self.heroic.running(), 991)
            run.return_value.stdout = "812\t813\torg.gimp.GIMP\n"
            self.assertIsNone(self.heroic.running())
            # Flatpak names Heroic's own process after its end too, while a game that it started goes on.
            ended = subprocess.Popen(["true"])
            ended.wait()
            for told in ("{0}\t{0}\t{2}\n{1}\t{1}\t{2}\n", "{0}\t{1}\t{2}\n"):  # in a sandbox of its own, or in Heroic's
                run.return_value.stdout = told.format(ended.pid, os.getpid(), self.heroic.app)
                self.assertEqual(self.heroic.running(), os.getpid())
            run.return_value.stdout = f"{ended.pid}\t{ended.pid}\t{self.heroic.app}\n"
            self.assertIsNone(self.heroic.running())

    def test_a_game_that_outlives_heroic_is_waited_for(self):
        script(self.home / "flatpak-program", "exit 0")
        game = subprocess.Popen(["sleep", "2"])
        threading.Thread(target=game.wait, daemon=True).start()
        self.enterContext(mock.patch.object(self.flatpaks, "fastest", return_value=[self.home / "flatpak-program"]))
        self.enterContext(mock.patch.object(self.flatpaks, "store"))
        self.enterContext(mock.patch.multiple(self.heroic, showing=lambda: False, games=set, running=lambda: game.pid if game.poll() is None else None))
        self.assertEqual(self.heroic.run([]), 0)
        self.assertIsNotNone(game.poll())

    def test_a_link_goes_to_the_heroic_that_is_open(self):
        tool, asked = load(), self.home / "asked"
        script(self.home / "flatpak", f"echo \"$@\" >> {asked}")
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}"))
        self.enterContext(mock.patch.multiple(tool, playing=lambda: True, window=mock.Mock(side_effect=AssertionError("a window"))))
        self.enterContext(mock.patch.multiple(tool.HEROIC, ready=lambda: True, showing=lambda: True))
        for links in (["heroic://launch?appName=a&runner=gog"], []):
            with self.assertRaises(SystemExit) as end:
                tool.play(["heroic", *links])
            self.assertEqual(end.exception.code, 0)
        self.assertEqual(asked.read_text().splitlines(), ["run --user com.heroicgameslauncher.hgl heroic://launch?appName=a&runner=gog",
                                                          "run --user com.heroicgameslauncher.hgl"])


class Sandboxed(ContainerCase):
    """Steam on the user's own desktop. Scripts stand in for Flatpak and for Matjon's part that installs."""

    def setUp(self):
        load()
        import flatpaks
        import sandboxed
        import steam
        self.code, self.home = sandboxed, self.folder()
        self.folders = self.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
        flatpak, menu = self.home / "installed", self.home / "applications"
        self.enterContext(mock.patch.multiple(steam, HOME=self.home, READY=self.home / "ready"))
        self.enterContext(mock.patch.multiple(flatpaks, FLATPAK=flatpak, MENU=menu, STORE=[str(self.home / "store")]))
        self.enterContext(mock.patch.multiple(sandboxed, FLATPAK=flatpak, FOLDER=self.folders, MENU=menu, SETTINGS=flatpak / "overrides/steam",
                                              ASKED=self.home / "asked-before/it"))
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}"))
        script(self.home / "store", f"mkdir -p {flatpak}/app/com.valvesoftware.Steam/current/active; echo '{{\"done\": true}}'")
        # Without a screen, Steam's first start only unpacks. Then its own program updates it, and says so in its log.
        script(self.home / "flatpak", f"""echo "$@" >> {self.home}/called
            case "$*" in
            "override "*) mkdir -p {flatpak}/overrides; touch {flatpak}/overrides/steam ;;
            *--command=*) mkdir -p {self.folders}/logs; touch {self.folders}/steam.sh
                [ "$(cat {self.folders}/ubuntu12_32/steam)" = whole ] || exit 1
                printf '%s' "{Download.NOTHING_NEW}" >> {self.folders}/logs/bootstrap_log.txt ;;
            "run "*) [ -e {self.folders}/steam.sh ] && exit 71  # as Steam's script does it
                mkdir -p {self.folders}/ubuntu12_32; echo whole > {self.folders}/ubuntu12_32/steam
                touch {self.folders}/steam.sh {self.folders}/bootstrap.tar.xz; exit 71 ;;
            esac""")

    def called(self):
        text = (self.home / "called").read_text().splitlines()
        (self.home / "called").unlink()
        return [line for line in text if line != "--gl-drivers"]

    def fetch(self):
        with mock.patch("valcon_apps.addon._told", ()), redirect_stdout(io.StringIO()):
            self.code.STEAM.fetch()

    def test_it_comes_without_the_user_s_files_and_goes_again(self):
        self.assertFalse(self.code.STEAM.ready())
        self.fetch()
        self.assertTrue(self.code.STEAM.ready())
        closed, first, update = self.called()
        for place in ("/mnt", "/media", "/run/media", "xdg-music", "xdg-pictures"):
            self.assertIn(f"--nofilesystem={place} ", closed)
        self.assertIn("--system-no-talk-name=org.freedesktop.UDisks2", closed)
        for start in (first, update):  # nothing of it can open a window
            self.assertTrue(start.startswith("run --user --die-with-parent --nosocket=x11 --nosocket=wayland "), start)
        self.assertTrue(self.code.ASKED.exists())
        entry = self.home / "applications/com.valvesoftware.Steam.desktop"
        self.assertIn("Exec=valcon-gaming steam %U", entry.read_text())
        self.fetch()
        self.assertFalse([line for line in self.called() if line.startswith("override")])  # the user may have changed them

        self.code.STEAM.remove()
        self.assertFalse(self.code.STEAM.ready())
        self.assertFalse(entry.exists() or self.code.SETTINGS.exists() or self.folders.exists())
        self.assertIn("uninstall --user --noninteractive --delete-data com.valvesoftware.Steam", self.called())

    def test_a_full_disk_is_said_first(self):
        with mock.patch.object(self.code, "FREE_GB", 10**6), self.assertRaisesRegex(self.code.Problem, "1000000 GB of free disk space"):
            self.fetch()
        self.assertFalse((self.home / "called").exists())
        # With the sandbox here already, only Steam's own part has to fit.
        (self.home / "installed/app/com.valvesoftware.Steam/current/active").mkdir(parents=True)
        with mock.patch.object(self.code.shutil, "disk_usage", return_value=mock.Mock(free=6 * 10**9)):
            self.fetch()

    def test_what_was_unpacked_halfway_is_unpacked_again(self):
        (self.folders / "ubuntu12_32").mkdir(parents=True)
        (self.folders / "ubuntu12_32/steam").write_text("cut sho")
        (self.folders / "steam.sh").touch()
        (self.folders / "steamapps").mkdir()
        self.fetch()
        self.assertTrue(self.code.STEAM.ready())
        self.assertTrue((self.folders / "steamapps").exists())

    def test_a_removal_that_fails_says_so(self):
        self.fetch()
        current = self.home / "installed/app/com.valvesoftware.Steam/current"
        shutil.rmtree(current)
        current.symlink_to("x86_64/stable")  # flatpak could not take it away
        with self.assertRaisesRegex(self.code.Problem, "could not be deleted"):
            self.code.STEAM.remove()
        self.assertTrue(self.code.STEAM.left())

    def test_it_says_why_steam_stopped(self):
        """Flathub's start script ends at once if Steam may open the whole home folder."""
        for files, words in (("xdg-run/pipewire-0:ro;/mnt/games;", "^Steam stopped"), (f"/mnt/games;{self.home};", "whole home folder"), ("home:ro;", "whole home folder")):
            script(self.home / "flatpak", f"printf '[Context]\\nshared=network;\\nfilesystems={files}\\n'")
            self.assertRegex(self.code.STEAM.stopped(), words)


class Frozen(ContainerCase):
    """Meta+Shift+Q on a window of the Steam that runs in the sandbox."""
    BOX = "app-flatpak-com.valvesoftware.Steam-"

    def setUp(self):
        sys.path.insert(0, "/desktop/desktops/kde/includes/usr/lib/valcon-rescue")
        import apps
        self.apps, self.all = apps, {}
        self.enterContext(mock.patch.object(apps, "processes", lambda: self.all))
        for number, name, parent, unit, *words in (
                (11, "steam", 0, 1, "steam"), (12, "steamwebhelper", 0, 2, "steamwebhelper"),
                (13, "reaper", 11, 1, "/home/w/.var/app/com.valvesoftware.Steam/.local/share/Steam/ubuntu12_32/reaper", "SteamLaunch", "AppId=5"),
                (14, "flatpak-spawn", 13, 1, "flatpak-spawn"), (15, "wineserver", 0, 3, "wineserver"), (16, "game.exe", 15, 3, "Z:\\game.exe")):
            self.all[number] = types.SimpleNamespace(pid=number, name=name, parent=parent, unit=f"{self.BOX}{unit}.scope", args=words, slice="app.slice",
                                                     started=number, terminal=0)

    def members(self, number):
        app = self.apps.App(number)
        return app, {p.pid for p in app.members()}

    def test_a_windows_game_goes_with_its_own_sandbox_and_steam_stays(self):
        app, members = self.members(16)
        self.assertEqual(members, {13, 14, 15, 16})
        self.assertEqual(app.again, ["valcon-gaming", "steam", "steam://rungameid/5"])

    def test_a_windows_game_without_steam_goes_alone(self):
        unit = "app-valcon\\x2dgaming@autostart.service"  # the gaming account's window has started all of them
        self.all.clear()
        for number, name, parent, *words in (
                (21, "steam", 1, "steam"), (22, "python3", 1, "/usr/bin/python3", "-I", "/usr/bin/valcon-gaming", "play", "proton", "dead-space"),
                (23, "umu-run", 22, "python3", "umu-run"), (24, "game.exe", 23, "Z:\\game.exe")):
            self.all[number] = types.SimpleNamespace(pid=number, name=name, parent=parent, unit=unit, args=list(words), slice="app.slice",
                                                     started=number, terminal=0)
        app, members = self.members(24)
        self.assertEqual((app.name, members), ("valcon-game-dead-space", {22, 23, 24}))
        self.assertEqual(app.again, ["/usr/bin/kstart", "--application", "valcon-game-dead-space"])

    def test_steam_goes_with_all_its_sandboxes(self):
        app, members = self.members(12)
        self.assertEqual((app.name, members), ("Steam", {11, 12, 13, 14, 15, 16}))


class Proton(ContainerCase):
    """Windows games without Steam. Scripts stand in for umu and Proton."""

    def setUp(self):
        load()
        import proton
        self.proton, self.home = proton, self.folder()
        self.version = self.home / "place" / proton.VERSION
        self.enterContext(mock.patch.multiple(proton, HOME=self.home, GAMES=self.home / "Games", PLACE=self.home / "place",
                                              MENU=self.home / "applications", UMU=self.home / "place/umu-run"))
        self.enterContext(mock.patch("games.start_unit"))
        self.serves = self.enterContext(mock.patch.object(proton, "began", return_value=True))  # Wine ran, as it does for nearly all games

    def have(self, umu="exit 0"):
        """As after fetch(). umu gets the program to start as $1, and its Windows as $WINEPREFIX."""
        self.version.mkdir(parents=True)
        (self.version / "proton").touch()
        # Proton makes a Windows, and notes at each start that it is ready.
        ready = """if [ -d "$WINEPREFIX" ]; then echo 11.0-100 > "$WINEPREFIX/version"; mkdir -p "$WINEPREFIX/drive_c/windows/system32"
            touch "$WINEPREFIX/drive_c/windows/system32/kernel32.dll"
            [ -e "$WINEPREFIX/system.reg" ] || echo "WINE REGISTRY Version 2" > "$WINEPREFIX/system.reg"; fi\n"""
        # Before the first start, umu is asked to put Valcon's settings into the game's Windows.
        script(self.proton.UMU, ready + '[ "$1" != regedit ] || { touch "$WINEPREFIX/user.reg"; cp "$3" "' + str(self.home) + '/settings"; exit 0; }\n' + umu)
        fixes = self.version / "protonfixes"
        (fixes / "gamefixes-egs").mkdir(parents=True)
        (fixes / "gamefixes-egs/umu-1174180.py").touch()
        (fixes / "umu-database.csv").write_text("TITLE,STORE,CODENAME,UMU_ID\nRed Dead Redemption 2,none,none,umu-1174180\n"
                                                "Red Dead Redemption 2,egs,Heather,umu-1174180\nGod of War Ragnarök,egs,45,umu-2322010\nShort\n"
                                                "Middle-earth™: Shadow of War™,gog,1,umu-356190\n", encoding="utf-8")

    def pack(self, umu):
        """Serve small archives instead of the real ones, and return what would be asked for."""
        source = self.home / "source"
        (source / "umu").mkdir(parents=True)
        (source / self.version.name).mkdir()
        (source / self.version.name / "proton").touch()
        script(source / "umu/umu-run", umu)
        for name, inside in (("umu.tar", "umu"), ("proton.tar.gz", self.version.name)):
            subprocess.run(["tar", "-caf", source / name, "-C", source, inside], check=True)
        return mock.patch.object(self.proton, "download", side_effect=lambda url, checksum, target: shutil.copy(source / target.name, target))

    def test_an_older_version_goes_when_the_new_one_works(self):
        old = self.home / "place/GE-Proton10-1"
        old.mkdir(parents=True)
        (old / "proton").touch()
        with self.pack("exit 1"), redirect_stdout(io.StringIO()), self.assertRaisesRegex(load().Problem, "did not arrive"):
            self.proton.fetch()
        self.assertTrue(old.exists())
        self.assertFalse(self.proton.ready())
        shutil.rmtree(self.home / "source")
        with self.pack('mkdir "$WINEPREFIX"; touch "$WINEPREFIX/system.reg"') as download, redirect_stdout(io.StringIO()):
            self.proton.fetch()
        self.assertEqual(download.call_count, 1)  # the big part was here already
        self.assertTrue(self.proton.current())
        self.assertEqual(sorted(os.listdir(self.home / "place")), [self.version.name, "umu-run"])

    def test_valve_s_container_has_to_arrive(self):
        with self.pack("exit 0"), redirect_stdout(io.StringIO()):  # umu says that all is well, even when it could not get it
            with self.assertRaisesRegex(load().Problem, "did not arrive"):
                self.proton.fetch()
        self.assertFalse(self.proton.ready())

    def test_what_a_power_cut_left_behind_goes(self):
        (self.home / "place/new-cut/GE-Proton").mkdir(parents=True)
        with self.pack('mkdir "$WINEPREFIX"; touch "$WINEPREFIX/system.reg"'), redirect_stdout(io.StringIO()):
            self.proton.fetch()
        self.assertEqual(sorted(os.listdir(self.home / "place")), [self.version.name, "umu-run"])

    def test_a_full_disk_is_said_first(self):
        with mock.patch.object(self.proton, "FREE_GB", 10**6), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(load().Problem, "1000000 GB of free disk space"):
                self.proton.fetch()

    def test_fixes_are_found_by_the_name(self):
        self.have()
        self.assertEqual(self.proton.fixes("red dead  redemption 2"), ("umu-1174180", "egs"))  # where the fix is
        self.assertEqual(self.proton.fixes("God of War: Ragnarok"), ("umu-2322010", "egs"))
        for name in ("Middle-earth: Shadow of War", "Middle-Earth™ Shadow of War™"):  # nobody types these signs
            self.assertEqual(self.proton.fixes(name), ("umu-356190", "gog"))
        for name in ("Another game", "", "!"):
            self.assertEqual(self.proton.fixes(name), ("umu-default", "none"))
        for name, store in (("Battle.net", "battlenet"), ("EA app", "ea"), ("EAapp", "ea"), ("Ubisoft Connect", "ubisoft")):
            self.assertEqual(self.proton.fixes(name), ("umu-default", store))

    def test_the_name_is_guessed_from_the_file(self):
        for file, told in {"/a/setup_dead_space_1.0.2_(64bit).exe": ("Dead Space", True), "/a/Dead Space/game.msi": ("Game", True),
                           "/a/Dead Space/setup.exe": ("Dead Space", True), "/a/Dead Space/ds.exe": ("Dead Space", False),
                           "/a/Battle.net-Setup.exe": ("Battle.net", True), "/a/Dead Space/bin/x64/ds.exe": ("Dead Space", False),
                           "/a/Control/Binaries/Win64/Control-Win64-Shipping.exe": ("Control", False),
                           "/a/Blocks/WindowsNoEditor/Blocks.exe": ("Blocks", False),
                           "/a/Clone Hero/Windows - Standalone/Clone Hero.exe": ("Clone Hero", False),
                           "/a/Dead Space/bin/Win64/ds.exe": ("Dead Space", False),
                           "/a/warzone2100_win_x64_installer.exe": ("Warzone2100", True), "/a/Commodore 64/c.exe": ("Commodore 64", False),
                           f"{self.home}/Downloads/bin/Quake.exe": ("Quake", False)}.items():
            self.assertEqual(self.proton.guess(file), told)
        file = self.home / "Downloads/AssaultCube_v1.3.0.2_LockdownEdition.exe"
        file.parent.mkdir()
        file.write_bytes(b"MZ")
        self.assertEqual(self.proton.guess(file), ("AssaultCube", False))
        file.write_bytes(b'MZ name="Nullsoft.NSIS.exehead"')  # an installer that doesn't say so in its name
        self.assertEqual(self.proton.guess(file), ("AssaultCube", True))

    def steam_has(self, *parts, state=4, library=None):
        """Put Valve's parts for Linux of the anti-cheats where Steam does. A library is a folder for games on another disk."""
        import bridges
        steam = self.home / "steam"
        self.enterContext(mock.patch.object(bridges.steam, "STEAM", steam))
        self.enterContext(mock.patch.object(bridges, "HOME", self.home))
        (steam / "steamapps").mkdir(parents=True, exist_ok=True)
        (steam / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n"0"\n{{\n"path"\t\t"{library or steam}"\n}}\n}}\n')
        for bridge in bridges.BRIDGES:
            if bridge.guard in parts:
                place = (library or steam) / "steamapps/common" / f"Proton {bridge.guard} Runtime"
                (place / bridge.inside).mkdir(parents=True)
                (place.parents[1] / f"appmanifest_{bridge.number}.acf").write_text(
                    f'"AppState"\n{{\n"appid"\t\t"{bridge.number}"\n"StateFlags"\t\t"{state}"\n"installdir"\t\t"{place.name}"\n}}\n')
        return bridges

    def test_proton_is_told_where_the_anti_cheats_parts_are(self):
        self.have(f'echo "$PROTON_EAC_RUNTIME|$PROTON_BATTLEYE_RUNTIME|$PRESSURE_VESSEL_FILESYSTEMS_RO" >> {self.home}/told')
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        disk = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.steam_has()
        self.proton.run([game.key])
        self.steam_has("Easy Anti-Cheat")
        self.proton.run([game.key])
        shutil.rmtree(self.home / "steam")
        self.steam_has("BattlEye", library=disk)
        self.proton.run([game.key])
        battleye = disk / "steamapps/common/Proton BattlEye Runtime"
        self.assertEqual((self.home / "told").read_text().splitlines(), [
            "||", f"{self.home}/steam/steamapps/common/Proton Easy Anti-Cheat Runtime||", f"|{battleye}|{battleye}"])
        with mock.patch.dict(os.environ, PROTON_BATTLEYE_RUNTIME="/own"):  # what the user has set stays
            self.assertEqual(self.proton.environment(game.folder)["PROTON_BATTLEYE_RUNTIME"], "/own")

    def test_a_part_that_is_still_downloading_does_not_count(self):
        bridges = self.steam_has("Easy Anti-Cheat", state=1026)
        self.assertEqual(bridges.environment(), {})

    def test_a_note_can_not_lead_out_of_steam_s_folder(self):
        bridges = self.steam_has("Easy Anti-Cheat")
        note = self.home / "steam/steamapps/appmanifest_1826330.acf"
        for folder in ("..", "../../../elsewhere", "/etc"):
            (self.home / "steam/steamapps/common" / folder / "v2/lib64").mkdir(parents=True, exist_ok=True) if folder[0] != "/" else None
            note.write_text(f'"StateFlags" "4"\n"installdir" "{folder}"\n')
            self.assertEqual(bridges.environment(), {})

    def test_the_anti_cheat_of_a_game_is_found_far_from_its_launcher(self):
        bridges = self.steam_has("BattlEye")
        game = self.proton.add("Star Citizen", "/setup.exe", True)
        inside = game.folder / "drive_c/Program Files/Roberts Space Industries"
        for name in ("RSI Launcher/RSI Launcher.exe", "StarCitizen/LIVE/EasyAntiCheat/EasyAntiCheat_EOS_Setup.exe"):
            (inside / name).parent.mkdir(parents=True)
            (inside / name).touch()
        self.assertEqual([part.guard for part in bridges.missing(game.folder, inside / "RSI Launcher/RSI Launcher.exe")], ["Easy Anti-Cheat"])
        other = self.home / "Other"  # it was never installed, but only unpacked
        (other / "BattlEye").mkdir(parents=True)
        (other / "Other.exe").write_bytes(b"MZ")
        game = self.proton.add("Other", other / "Other.exe", False)
        self.assertEqual([part.guard for part in bridges.used_by(game.folder, game.start)], ["BattlEye"])
        self.assertEqual(bridges.missing(game.folder, game.start), [])

    def test_a_large_game_does_not_hold_up_the_window(self):
        bridges = self.steam_has()
        game = self.proton.add("Large", "/large.exe", False)
        for number in range(60):
            (game.folder / f"drive_c/Large/{number}/a/b/c").mkdir(parents=True)
        (game.folder / "drive_c/Large/z/BattlEye").mkdir(parents=True)
        with mock.patch.object(bridges, "FOLDERS", 20), mock.patch.object(bridges.os, "scandir", wraps=os.scandir) as asked:
            bridges.used_by(game.folder)
        self.assertLessEqual(asked.call_count, 20)

    def test_a_game_is_installed_and_then_played(self):
        self.have(f"""echo "$1|$WINEPREFIX|$GAMEID|$STORE|$PWD" >> {self.home}/started
            menu="$WINEPREFIX/drive_c/users/steamuser/Desktop"; mkdir -p "$menu"; cd "$menu"
            touch "The Game.lnk" "Uninstall The Game.lnk" "Profile folder.lnk"\nexit 3""")
        setup = self.home / "Downloads/setup.exe"
        setup.parent.mkdir()
        setup.touch()
        game = self.proton.add("  Red Dead\nRedemption 2 ", setup, True)
        self.assertEqual((game.key, game.name), ("red-dead-redemption-2", "Red Dead Redemption 2"))
        self.assertIn("Exec=valcon-gaming play proton red-dead-redemption-2\n", (self.home / "applications/valcon-game-red-dead-redemption-2.desktop").read_text())
        self.assertEqual(self.proton.run([game.key]), 0)  # an installer's number says nothing
        self.assertEqual(self.proton.run([game.key]), 3)
        self.proton.run([game.key, "again"])
        self.assertEqual(self.proton.run(["another"]), 0)
        link = game.folder / "drive_c/users/steamuser/Desktop/The Game.lnk"
        self.assertEqual((self.home / "started").read_text().splitlines(), [
            f"{file}|{game.folder}|umu-1174180|egs|{file.parent}" for file in (setup, link, setup)])
        self.assertEqual(self.proton.add("Red Dead Redemption 2", setup, True).key, "red-dead-redemption-2-2")
        self.proton.Game(game.folder).remove()
        self.assertEqual([game.key for game in self.proton.games()], ["red-dead-redemption-2-2"])
        self.assertEqual(os.listdir(self.home / "applications"), ["valcon-game-red-dead-redemption-2-2.desktop"])

    def test_a_game_on_another_disk_gets_all_its_files(self):
        self.have(f'echo "$PRESSURE_VESSEL_FILESYSTEMS_RW" >> {self.home}/told')
        disk = self.folder()  # stands in for a disk like /games
        for place in (self.home / "Downloads", disk):
            (place / "Game/bin").mkdir(parents=True)
            (place / "Game/bin/game.exe").touch()
        (self.home / "Disk").symlink_to(disk)
        for place in ("Downloads", "Disk"):
            self.proton.run([self.proton.add(place, self.home / place / "Game/bin/game.exe", False).key])
        with mock.patch.dict(os.environ, PRESSURE_VESSEL_FILESYSTEMS_RW="/own"):  # what the user has set stays
            self.proton.run(["disk"])
        top = str(pathlib.Path(*disk.resolve().parts[:2]))
        self.assertEqual((self.home / "told").read_text().splitlines(), ["", top, f"/own:{top}"])

    def test_a_game_that_the_user_closes_has_not_failed(self):
        self.have(f"[ ! -e {self.home}/hangs ] || sleep 30; exit 5")
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        self.assertEqual(self.proton.run([game.key]), 5)
        (self.home / "hangs").touch()
        def close():
            time.sleep(1)
            self.proton.close()
            subprocess.run(["pkill", "-TERM", "-f", str(self.proton.UMU)])
        closing = threading.Thread(target=close)
        closing.start()
        self.assertEqual(self.proton.run([game.key]), 0)
        closing.join()
        (self.home / "hangs").unlink()
        self.assertEqual(self.proton.run([game.key]), 5)

    def test_each_windows_gets_valcon_s_settings_once(self):
        self.have("exit 0")
        (self.home / "game.exe").touch()
        game, told = self.proton.add("Game", self.home / "game.exe", False), self.home / "settings"
        self.proton.run([game.key])
        text = told.read_bytes().decode()
        self.assertTrue(text.startswith("REGEDIT4\r\n\r\n[HKEY_CURRENT_USER\\Software\\Wine\\Fonts\\Replacements]\r\n\"Segoe UI\"=\"Arial\"\r\n"))
        self.assertEqual(text.count("58,56,49,44,00,00,10,00,80,00,00,aa,00,38,9b,71"), 2)  # XVID, for programs with 64 and with 32 bits
        self.assertEqual(sorted(os.listdir(game.folder)), ["drive_c", "system.reg", "user.reg", "valcon-game.json", "version"])
        told.unlink()
        self.proton.run([game.key])
        self.assertFalse(told.exists())
        with mock.patch.object(self.proton, "SETTINGS", {}):  # a newer Valcon has others
            self.proton.run([game.key])
        self.assertEqual(told.read_text().split(), ["REGEDIT4"])

    def test_settings_that_did_not_arrive_are_tried_again(self):
        self.have("exit 0")
        script(self.proton.UMU, "exit 0")  # nothing has started, and umu says that all is well
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        self.assertEqual(self.proton.run([game.key]), 1)
        self.assertIsNone(self.proton.Game(game.folder).settings)

    def test_a_full_disk_does_not_keep_a_game_from_starting(self):
        self.have("exit 4")
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        with mock.patch.object(self.proton.Game, "save", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(self.proton.run([game.key]), 4)

    def test_a_game_that_never_started_is_noticed(self):
        """umu ends with 0 also when it could not even begin, so Proton's own note has to tell."""
        self.have("exit 0")
        (self.home / "game.exe").touch()
        game, free = self.proton.add("Game", self.home / "game.exe", False), mock.Mock(free=10**12)
        def play():
            with mock.patch.object(self.proton.shutil, "disk_usage", return_value=free):
                return self.proton.run([game.key]), self.proton.trouble
        self.assertEqual(play(), (0, None))
        works = self.proton.UMU.read_text()
        script(self.proton.UMU, "exit 0")
        self.assertEqual(play(), (1, "container"))
        with mock.patch.object(self.proton.socket.socket, "connect", side_effect=OSError(113, "No route to host")):
            self.assertEqual(play(), (1, "network"))  # as with some VPNs that are off
        with mock.patch.object(self.proton.socket.socket, "connect", side_effect=OSError(101, "Network is unreachable")):
            self.assertEqual(play(), (1, "container"))
        free.free = 10**8
        self.assertEqual(play(), (1, "full"))
        script(self.proton.UMU, works)
        self.assertEqual(play(), (0, None))  # many games start all the same
        game.save(start=None, setup=str(self.home / "game.exe"))
        script(self.proton.UMU, "exit 127")
        self.assertEqual(play(), (127, "full"))  # an installer, too
        with mock.patch.object(self.proton, "why", side_effect=lambda *_: self.fail("the user closed it")):
            script(self.proton.UMU, f"touch {self.home}/place/closed")
            self.assertEqual(play(), (0, None))

    def test_files_of_another_account_are_the_reason(self):
        folder = self.proton.add("Game", "/game.exe", False).folder
        (folder / "pfx").symlink_to("gone")
        self.assertEqual(self.proton.why(folder, None, 0), "container")
        with mock.patch.object(self.proton.os, "access", side_effect=lambda place, _: pathlib.Path(place).name != "valcon-game.json"):
            self.assertEqual(self.proton.why(folder, None, 0), "rights")

    def test_a_damaged_windows_is_the_reason(self):
        self.have("exit 1")
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}"))
        script(self.home / "vulkaninfo", "exit 0")
        self.assertEqual((self.proton.run([game.key]), self.proton.trouble), (1, None))  # the game has its own reason
        script(self.home / "vulkaninfo", "exit 1")
        self.assertEqual((self.proton.run([game.key]), self.proton.trouble), (1, "graphics"))
        self.serves.return_value = False  # Proton made the game's Windows ready, but its Wine never ran
        self.assertEqual((self.proton.run([game.key]), self.proton.trouble), (1, "container"))
        self.assertTrue((self.home / "place/damaged").exists())
        (game.folder / "system.reg").write_text("")
        self.assertEqual((self.proton.run([game.key]), self.proton.trouble), (1, "windows"))

    def test_only_getting_it_waits_for_the_internet(self):
        with self.pack(f'echo "$UMU_RUNTIME_UPDATE|$UMU_HTTP_TIMEOUT" >> {self.home}/told; mkdir -p "$WINEPREFIX"; touch "$WINEPREFIX/system.reg"'):
            mark = self.home / ".local/share/umu/steamrt4/.installed.ok"
            mark.parent.mkdir(parents=True)
            mark.touch()
            with redirect_stdout(io.StringIO()):
                self.proton.fetch()
        self.assertFalse(mark.exists())  # so umu checks the container
        (self.home / "game.exe").touch()
        self.proton.run([self.proton.add("Game", self.home / "game.exe", False).key])
        mark.touch()
        self.proton.run(["game"])
        os.utime(mark, (0, time.time() - 40 * 24 * 60 * 60))  # so it is time for a newer container
        self.proton.run(["game"])
        self.assertEqual((self.home / "told").read_text().split(), ["|", *["|2"] * 2, *["0|2"] * 2, *["|2"] * 2])
        mark.touch()
        with mock.patch.dict(os.environ, UMU_RUNTIME_UPDATE="1"):  # what the user has set stays
            self.assertEqual(self.proton.environment(self.home)["UMU_RUNTIME_UPDATE"], "1")

    def test_a_folder_with_other_letters_gets_a_link(self):
        """Some old games stop when they can't read the name of their own folder."""
        self.have(f'echo "$1" > {self.home}/told; tr "\\0" "\\n" < /proc/$$/environ | grep ^PWD= >> {self.home}/told')
        folder = self.home / "العاب/Old Game/bin"
        folder.mkdir(parents=True)
        (folder / "game.exe").touch()
        game = self.proton.add("Old Game", folder / "game.exe", False)
        for _ in range(2):
            self.assertEqual(self.proton.run([game.key]), 0)
            link = game.folder / "link/Old Game/bin"
            self.assertEqual((self.home / "told").read_text(), f"{link}/game.exe\nPWD={link}\n")
        self.assertTrue((link / "game.exe").samefile(folder / "game.exe"))
        game.remove()
        self.assertTrue((folder / "game.exe").exists())
        (self.home / "plain").mkdir()
        (self.home / "plain/spiel ü.exe").touch()
        game = self.proton.add("Other", self.home / "plain/spiel ü.exe", False)
        self.assertEqual(self.proton.plainly(game, game.start), self.home / "plain/spiel ü.exe")
        # A folder with such a name in another one may be a part of the game, which then looks for its files beside it.
        for file, leads, rest in (("Игра/Бин/game.exe", "Игра", "Бин/game.exe"), ("Игры/Игра/bin/x64/game.exe", "Игры", "Игра/bin/x64/game.exe"),
                                  ("Игры/游戏/Old/bin/game.exe", "Игры/游戏", "Old/bin/game.exe")):
            self.assertEqual(self.proton.plainly(game, self.home / file), game.folder / "link" / rest)
            self.assertEqual(os.readlink(game.folder / "link"), str(self.home / leads))

    def test_a_wrong_checksum_is_the_end_on_an_open_connection(self):
        """winetricks takes such a file when it is told not to ask, as Proton does."""
        tricks = self.home / "winetricks"
        tricks.write_text('''w_die() { echo "$1"; exit 1; }
w_askpermission() { :; }
        if false; then
            :
        else
            w_askpermission "SHA256 mismatch!\\n\\nURL: ${_W_url}"
        fi
echo taken
''')
        for _ in range(2):
            self.proton.strict(tricks)
        self.assertEqual(tricks.read_text().count("w_die \"SHA256"), 1)
        for url, told in (("https://a.example/b", "taken"), ("http://a.example/b", "SHA256 mismatch! http://a.example/b")):
            done = subprocess.run(["sh", tricks], env={"_W_url": url}, capture_output=True, text=True)
            self.assertEqual(done.stdout.strip(), told)
        self.proton.strict(self.home / "none")

    def test_a_proton_that_was_here_before_gets_the_guard_at_the_next_start(self):
        self.have("exit 0")
        tricks = self.version / "protonfixes/winetricks"
        tricks.write_text('            w_askpermission "SHA256 mismatch!"\n')
        (self.home / "game.exe").touch()
        self.proton.run([self.proton.add("Game", self.home / "game.exe", False).key])
        self.assertIn("w_die", tricks.read_text())

    def test_a_damaged_proton_is_got_again(self):
        """Its file "proton" is still there, so it would count as complete."""
        self.version.mkdir(parents=True)
        (self.version / "proton").touch()
        script(self.proton.UMU, "exit 0")
        (self.home / "game.exe").touch()
        game = self.proton.add("Game", self.home / "game.exe", False)
        self.assertEqual((self.proton.run([game.key]), self.proton.trouble), (1, "container"))
        (self.version / "old").touch()
        with mock.patch.object(self.proton, "download", side_effect=load().Problem("No connection.")), redirect_stdout(io.StringIO()):
            self.assertRaises(load().Problem, self.proton.fetch)
        self.assertTrue((self.version / "old").exists() and self.proton.ready())  # what was here stays until the new one has come
        with self.pack('mkdir -p "$WINEPREFIX"; touch "$WINEPREFIX/system.reg"'), redirect_stdout(io.StringIO()):
            self.proton.fetch()
            self.assertFalse((self.version / "old").exists())  # the whole of it came again
            (self.version / "mine").touch()
            self.proton.fetch()
        self.assertTrue((self.version / "mine").exists())  # but not each time

    def test_how_a_game_ended_is_told_as_it_was(self):
        code = load()
        def ending(number, minutes, since, killed=0, launcher=self.proton):
            now = 10_000
            with mock.patch.object(code, "out_of_memory", return_value=killed), mock.patch.object(code.time, "monotonic", return_value=now), \
                    mock.patch.object(self.proton, "since", since and now - since):
                return code.ending(launcher, number, now - 60 * minutes, 0)
        self.assertEqual(ending(0, 60, 3000), "")
        self.assertEqual(ending(0, 60, 3000, killed=1), "")
        self.assertEqual(ending(1, 60, 3000), "")  # many games end like this
        self.assertEqual(ending(5, 60, 3000), "-failed")
        self.assertEqual(ending(1, 60, 3000, killed=1), "-memory")
        self.assertEqual(ending(1, 2, 5), "-stopped")  # the first start took two minutes, and the game five seconds
        self.assertEqual(ending(1, 2, None), "-stopped")
        self.assertEqual(ending(53, 2, None), "-missing")
        self.assertEqual(ending(53, 60, None, launcher=code.steam), "")
        self.assertEqual(ending(5, 60, None, launcher=code.steam), "")
        self.assertEqual(ending(5, .1, None, launcher=code.steam), "-stopped")

    def test_programs_are_found_without_a_menu(self):
        game = self.proton.add("Game", "/setup.exe", True)
        drive = game.folder / "drive_c"
        for name, size in (("GOG Games/Game/Game.exe", 9), ("GOG Games/Game/unins000.exe", 99), ("Program Files/Small.EXE", 1),
                           ("Program Files/Internet Explorer/iexplore.exe", 9), ("windows/notepad.exe", 9)):
            (drive / name).parent.mkdir(parents=True, exist_ok=True)
            (drive / name).write_bytes(bytes(size))
        self.assertEqual(list(game.programs()), ["Game", "Small"])
        self.assertTrue(self.proton.add("N++", "/n.exe", True).helper("unins000"))

    def test_the_ea_app_starts_with_its_own_entry(self):
        game = self.proton.add("EA app", "/setup.exe", True)
        menu = game.folder / "drive_c/ProgramData/Microsoft/Windows/Start Menu/Programs/EA"
        menu.mkdir(parents=True)
        for name in ("App Recovery", "EA", "EA app Updater", "EA Error Reporter"):
            (menu / f"{name}.lnk").touch()
        self.assertEqual(list(game.programs()), ["EA"])

    def test_a_stopped_installer_can_run_again(self):
        """Battle.net's leaves programs that can't start, and the EA app's a note that makes the next try fail."""
        self.have("""cp "$WINEPREFIX/system.reg" "$WINEPREFIX/seen"
            place="$WINEPREFIX/drive_c/Program Files (x86)/Battle.net"; mkdir -p "$place/.battle.net/.extract"
            touch "$place/.battle.net/.extract/Battle.net Launcher.exe"\n[ ! -e "$WINEPREFIX/more" ] || touch "$place/Half.exe"\n""")
        setup = self.home / "setup.exe"
        setup.touch()
        game = self.proton.add("EA app", setup, True)
        others = b'WINE REGISTRY Version 2\n[Software\\\\RunOnce] 1\n"Other"="C:\\\\other.exe /burn"\n'
        note = b'"{3776fc02}"="\\"C:\\\\ProgramData\\\\Package Cache\\\\EAappInstaller.exe\\" /burn.runonce"\n'
        (game.folder / "system.reg").write_bytes(others + note + b"\n[Next] 2\n")
        self.proton.run([game.key])
        self.assertEqual((game.folder / "seen").read_bytes(), others + b"\n[Next] 2\n")
        game, = self.proton.games()
        self.assertEqual((game.start, game.programs()), (None, {}))
        (game.folder / "more").touch()
        self.proton.run([game.key])
        game, = self.proton.games()
        self.assertEqual((game.start, list(game.programs())), (None, ["Half"]))  # so the window asks

    def test_a_game_can_be_called_like_a_helper(self):
        game = self.proton.add("Crash Bandicoot", "/setup.exe", True)
        desktop = game.folder / "drive_c/users/steamuser/Desktop"
        desktop.mkdir(parents=True)
        for name in ("Crash Bandicoot", "Uninstall Crash Bandicoot", "Crash Bandicoot Crash Reporter"):
            (desktop / f"{name}.lnk").touch()
        self.assertEqual(list(game.programs()), ["Crash Bandicoot"])
        self.assertFalse(game.helper("CrashBandicoot"))

    def test_a_damaged_note_hides_only_its_game(self):
        self.proton.add("One", "/one.exe", False)
        self.proton.add("Two", "/two.exe", False).note.write_text("[]")
        self.assertEqual([game.name for game in self.proton.games()], ["One"])

    def test_battlenet_comes_from_blizzard_once(self):
        self.have()
        def arrive(url, checksum, target):
            self.assertTrue(url.startswith("https://downloader.battle.net/"))
            target.write_text("new")
        with mock.patch.object(self.proton, "download", side_effect=arrive), redirect_stdout(io.StringIO()):
            self.proton.fetch_battlenet()
            self.proton.fetch_battlenet()
        game, = self.proton.games()
        self.assertEqual((game.name, pathlib.Path(game.setup).read_text(), game.start), ("Battle.net", "new", None))

    def test_only_the_game_itself_counts_as_showing(self):
        def start(name, folder):
            """Something that sleeps, with this name."""
            process = subprocess.Popen([name, "1000"], executable="/usr/bin/sleep", env={"WINEPREFIX": f"{folder}/pfx/"})
            self.addCleanup(lambda: (process.kill(), process.wait()))
        for name in ("C:\\windows\\system32\\explorer.exe", "\\\\?\\X:\\share\\xalia\\xalia.exe", "/usr/bin/python3"):
            start(name, self.proton.GAMES / "one")
        start("Z:\\game.exe", self.home / "another")
        self.assertFalse(self.proton.showing())
        for name in ("bin\\Game.exe", "C:\\windows\\system32\\msiexec.exe"):
            with self.subTest(name):
                start(name, self.proton.GAMES / "one")
                end = time.time() + 5  # a busy computer shows its name a moment later
                while not self.proton.showing() and time.time() < end:
                    time.sleep(.05)
                self.assertTrue(self.proton.showing())

    def test_a_game_gets_the_faster_graphics_card(self):
        from valcon_apps import launch
        nvidia, amd, intel = "0x10de", "0x1002", "0x8086"
        for found, switches in (
                ([("00:02.0", intel, 1, 0), ("01:00.0", nvidia, 0, 0)], True),  # laptops
                ([("01:00.0", nvidia, 0, 0), ("06:00.0", amd, 1, 512)], True),
                ([("03:00.0", amd, 0, 8192), ("06:00.0", amd, 1, 512)], True),
                ([("00:02.0", intel, 1, 0), ("03:00.0", intel, 0, 0)], True),
                ([("00:02.0", intel, 0, 0), ("01:00.0", nvidia, 1, 0)], False),  # the screen is on the faster one
                ([("00:02.0", intel, 0, 0), ("03:00.0", amd, 1, 8192)], False),
                ([("03:00.0", amd, 1, 8192), ("0e:00.0", amd, 0, 512)], False),
                ([("01:00.0", nvidia, 1, 0), ("0e:00.0", amd, 0, 512)], False),
                ([("00:02.0", intel, 1, 0)], False)):
            with self.subTest(found):
                devices = self.folder()
                for place, vendor, first, memory in found:
                    card = devices / f"0000:{place}"
                    card.mkdir()
                    for name, text in (("class", "0x030000"), ("vendor", vendor), ("boot_vga", first), *([("mem_info_vram_total", memory << 20)] if memory else [])):
                        (card / name).write_text(f"{text}\n")
                with mock.patch.object(launch, "DEVICES", devices), mock.patch.object(launch.shutil, "which", return_value="/usr/bin/switcherooctl"):
                    self.assertEqual(launch.fastest("game", "file"), ["switcherooctl", "launch"] * switches + ["game", "file"])

    def test_a_game_behind_a_seal_is_told_which_card_is_faster(self):
        from valcon_apps import launch
        place = self.folder()
        script(place / "switcherooctl", 'shift; __NV_PRIME_RENDER_OFFLOAD=1 DRI_PRIME="pci-0000_01_00_0" exec "$@"')
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{place}:{os.environ['PATH']}", SECRET="a=b"))
        for already, expected in (True, {}), (False, {"__NV_PRIME_RENDER_OFFLOAD": "1", "DRI_PRIME": "pci-0000_01_00_0"}):
            with mock.patch.object(launch, "on_the_faster_one", return_value=already):
                self.assertEqual(launch.faster_card(), expected)
        script(place / "switcherooctl", "exit 1")
        with mock.patch.object(launch, "on_the_faster_one", return_value=False):
            self.assertEqual(launch.faster_card(), {})

    def test_a_hanging_game_is_closed_with_all_it_started(self):
        place = self.home / "place"
        self.have()
        script(place / "game", "trap '' TERM\nsleep 1000 &\nsleep 1000")
        self.proton.UMU.write_text(f"#!/usr/bin/python3\nimport subprocess, sys\nsys.exit(subprocess.run(['{place}/game']).returncode != 0)\n")
        process = subprocess.Popen(["python3", self.proton.UMU])
        self.addCleanup(process.kill)
        while len(found := self.proton.below(process.pid)) < 3:
            time.sleep(.05)
        self.assertEqual(self.proton.running(), process.pid)
        self.proton.close()
        self.assertEqual(process.wait(10), 1)
        self.assertFalse([number for number in found if self.proton.said(number, "cmdline")[1:]])
        self.assertIsNone(self.proton.running())


class AntiCheat(ContainerCase):
    """A start for games with strict anti-cheat. Folders stand in for what the firmware and the core say."""

    def setUp(self):
        load()
        import anticheat
        self.anticheat, self.sys = anticheat, self.folder()
        self.enterContext(mock.patch.multiple(anticheat, SYS=self.sys))
        self.driver = self.enterContext(mock.patch.object(anticheat.drivers, "nvidia_here", return_value=None))

    def qualify(self):
        for name, text in ((self.anticheat.SECURE_BOOT, b"\x06\0\0\0\1"), ("class/tpm/tpm0/tpm_version_major", b"2\n"),
                           ("class/iommu/dmar0/x", b"")):
            place = self.sys / name
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(text)

    def met(self):
        return [good for _, good, _ in self.anticheat.checks()]

    def test_each_condition_is_checked(self):
        self.assertEqual(self.met(), [False, False, False, True])
        self.qualify()
        self.assertEqual(self.met(), [True] * 4)
        (self.sys / self.anticheat.SECURE_BOOT).write_bytes(b"\x06\0\0\0\0")
        (self.sys / "class/tpm/tpm0/tpm_version_major").write_bytes(b"1\n")
        self.driver.return_value = "NVIDIA"
        self.assertEqual(self.met(), [False, False, True, False])

    def test_epic_s_service_comes_for_the_gaming_account_and_goes_again(self):
        """A script stands in for Epic's program, and keeps a note of what it was told."""
        from valcon_apps import addon
        place = self.folder()
        served, notes, tool = place / "easyanticheat_eos", place / "notes", self.folder() / "bin"
        self.enterContext(mock.patch.object(self.anticheat, "SERVED", served))
        tool.mkdir()
        script(tool / "systemctl", f'#!/bin/sh\necho "systemctl $*" >> {notes}\n[ "$2" != is-active ] || [ -e {place}/playing ]\n')
        script(served, f'#!/bin/sh\necho "$*" >> {notes}\n')
        self.enterContext(mock.patch.dict(os.environ, PATH=f"{tool}:{os.environ['PATH']}"))
        self.enterContext(mock.patch.object(self.anticheat, "ENTRY", place / "entry"))
        pathlib.Path("/var/lib/valcon-gaming").mkdir(parents=True, exist_ok=True)
        real, code = subprocess.run, 9

        def run(command, **options):  # only a real program begins like one, so it can't be a script
            if str(command[0]).endswith("eos_setup"):
                self.assertEqual(os.stat(command[0]).st_mode & 0o777, 0o700)
                self.assertEqual(os.stat(pathlib.Path(command[0]).parent).st_mode & 0o777, 0o700)
                command = ["sh", "-c", f'echo "$*" >> {notes}; [ "$1" != verify-installation ] || exit {code}', "setup", *command[1:]]
            return real(command, **options)

        def told():
            text = notes.read_text() if notes.exists() else ""
            notes.unlink(missing_ok=True)
            return text.splitlines()
        self.enterContext(mock.patch.object(subprocess, "run", side_effect=run))
        came = self.enterContext(mock.patch.object(addon, "download", side_effect=lambda _url, _sum, target: target.write_bytes(b"\x7fELF")))
        self.anticheat.serve(1234)
        self.assertTrue(came.call_args.args[0].startswith("https://modules-cdn.eac-prod.on.epicgames.com/"))
        self.assertEqual(told(), ["verify-installation standalone --uid=1234", "systemctl --quiet is-active easyanticheat_eos.service",
                                  "install standalone --uid=1234"])
        (place / "playing").touch()  # a new one would stop the game
        with self.assertRaisesRegex(addon.Problem, "Close it first"):
            self.anticheat.serve(1234)
        self.assertNotIn("install standalone --uid=1234", told())
        code = 0  # the newest is here
        self.anticheat.serve(1234)
        self.assertEqual(told(), ["verify-installation standalone --uid=1234"])
        came.side_effect = lambda _url, _sum, target: target.write_bytes(b"<html>")
        with self.assertRaisesRegex(addon.Problem, "not its anti-cheat service"):
            self.anticheat.serve(1234)
        self.assertEqual(told(), [])
        self.anticheat.withdraw({})  # somebody else brought it
        self.assertEqual(told(), ["systemctl --quiet disable --now valcon-anticheat.timer"])
        self.anticheat.withdraw({"anticheat_service": True})
        self.assertEqual(told()[-1], "uninstall standalone")

    def test_the_menu_entry_has_the_options(self):
        """GRUB's own part writes the entry. It needs the disk that Valcon started from, so a script stands in for it."""
        entry = (pathlib.Path("/usr/share/valcon-gaming/boot-menu-anticheat")).read_text()
        self.assertIn(self.anticheat.OPTIONS, entry)
        place = self.folder()
        script(place / "10_linux", """cat <<X
menuentry 'Valcon OS GNU/Linux' --class valcon \\$menuentry_id_option 'gnulinux-simple-1234' {
	linux /vmlinuz root=UUID=1234 ro quiet $GRUB_CMDLINE_LINUX_DEFAULT
}
submenu 'Advanced options' {
	menuentry 'Other' {
	}
}
X""")
        script(place / "entry", entry.replace("/etc/grub.d/10_linux", str(place / "10_linux")))
        said = subprocess.run([place / "entry"], capture_output=True, text=True, env={**os.environ, "GRUB_CMDLINE_LINUX_DEFAULT": "splash"}).stdout
        self.assertEqual(said, f"""menuentry 'Valcon OS for games with strict anti-cheat' --class valcon $menuentry_id_option 'valcon-anticheat' {{
	linux /vmlinuz root=UUID=1234 ro quiet splash {self.anticheat.OPTIONS}
}}
""")


class Windows(ContainerCase):
    """The next start goes to Windows. A script stands in for the tool that asks the computer's firmware."""
    FIRMWARE = """BootCurrent: 0003
BootOrder: 0003,0000,001A
Boot0000* Windows Boot Manager\tHD(1,GPT,5d1b,0x800,0x32000)/File(\\EFI\\MICROSOFT\\BOOT\\BOOTMGFW.EFI)
Boot0003* Valcon\tHD(1,GPT,5d1b,0x800,0x32000)/File(\\EFI\\VALCON\\SHIMX64.EFI)
Boot001A* USB HDD\tPciRoot(0x0)"""

    def setUp(self):
        load()
        import windows
        self.windows, self.place = windows, self.folder()

    def say(self, text):
        return mock.patch.object(self.windows.subprocess, "run", return_value=mock.Mock(stdout=text))

    def test_windows_is_found_and_started_once(self):
        with self.say(self.FIRMWARE), mock.patch.object(self.windows, "run") as run:
            self.windows.choose()
        run.assert_called_once_with("efibootmgr", "--quiet", "--bootnext", "0000")

    def test_a_computer_without_windows_is_left_alone(self):
        for text in ("", "EFI variables are not supported on this system.", self.FIRMWARE.replace("BOOTMGFW", "GRUBX64")):
            with self.say(text), mock.patch.object(self.windows, "run") as run:
                with self.assertRaisesRegex(load().Problem, "no Windows"):
                    self.windows.choose()
                run.assert_not_called()


class Window(WindowCase):
    PASSWORD = "correct horse"

    def setUp(self):
        super().setUp()
        import window
        self.code = window
        self.enterContext(mock.patch.multiple(window, TOOL=str(self.tool), AS_ROOT="env"))

    def open(self, status="not installed"):
        self.status = self.enterContext(mock.patch.object(self.code.gaming, "status", return_value=status))
        self.window = self.code.Offer()
        self.window.show()
        self.addCleanup(self.window.deleteLater)

    def choose_a_password(self):
        self.press("Add gaming")
        self.write("Password", self.PASSWORD)
        self.write("The same again", self.PASSWORD)
        self.press("Add gaming")

    def test_the_window_offers_a_start_for_strict_anticheat(self):
        checks = [("Secure Boot", True, "On"), ("TPM 2.0", False, "Turn it on in the BIOS.")]
        told = self.enterContext(mock.patch.object(self.code.anticheat, "checks", return_value=checks))
        reported = self.enterContext(mock.patch.object(self.code.anticheat, "reported", return_value=[]))
        self.enterContext(mock.patch.object(self.code.windows, "entry", return_value=None))
        self.open("installed")
        self.press("Fortnite and Call of Duty")
        self.assertIn("Go to the gaming account", self.reads())
        self.press("Fortnite's beta for Linux")
        self.assertIn("Turn it on in the BIOS.", self.reads())
        self.assertNotIn("Restart for them", self.reads())
        told.return_value = checks[:1]
        self.press("Back")
        self.assertIn("This computer qualifies", self.reads())
        # What players report besides is a warning: it is said, and the start is still offered.
        reported.return_value = [("Processor", "Players report that the anti-cheat asks for a processor with AVX-512, and this one doesn't have it.")]
        self.press("Back")
        self.press("Fortnite and Call of Duty")
        self.assertIn("This computer may not qualify", self.reads())
        self.press("Fortnite's beta for Linux")
        self.assertIn("This computer meets Epic's conditions. Players report that the anti-cheat asks for a processor with AVX-512", self.reads())
        self.assertIn("Restart for them", self.reads())
        reported.return_value = []
        self.press("Back")
        self.press("Fortnite's beta for Linux")
        self.assertIn("Yours qualifies", self.reads())
        self.answers("== Preparing the start")
        self.press("Restart for them")
        self.until("tap F4")
        self.assertEqual(self.called()[0], "anticheat")
        self.button("Restart")

    def test_the_window_restarts_into_windows(self):
        left = self.enterContext(mock.patch.object(self.code, "leave"))
        self.enterContext(mock.patch.object(self.code.windows, "entry", return_value="0000"))
        self.open()
        self.press("Fortnite and Call of Duty")
        self.assertIn("Add gaming first", self.reads())
        self.answers("Error executing command", code=126)
        self.press("Restart into Windows")
        self.until("the password was not given")
        left.assert_not_called()
        self.answers("The next restart starts Windows.")
        self.press("Restart into Windows")
        self.until("The next start is Windows.")
        self.assertEqual(self.called()[0], "windows\nwindows")
        left.assert_called_once_with("Reboot")

    def test_the_window_adds_and_removes_gaming(self):
        asked = self.power_service()
        self.open()
        self.press("What it changes")
        self.assertIn("32-bit software support", self.reads())
        self.press("Back")

        self.press("Add gaming")
        for first, second, right in (("", "", False), (self.PASSWORD, "corr", False), (self.PASSWORD, "correct cow", False),
                                     (self.PASSWORD, self.PASSWORD, True)):
            self.write("Password", first)
            self.write("The same again", second)
            self.assertEqual(self.button("Add gaming").isEnabled(), right, second)
            self.assertEqual("The two are not the same." in self.reads(), second == "correct cow")
        self.answers("Reading\rpackages", "== Getting Steam", "%% 0.5 Installing", "== Making the gaming account", "..%% 0.0 Starting",
                     then=f"while [ ! -e {self.place}/seen ]; do sleep .1; done")
        self.press("Add gaming")
        self.until("Making the gaming account")
        self.assertIn("97%", self.reads())
        self.window.close()
        self.assertTrue(self.window.isVisible())  # an installation can't stop halfway
        self.assertIn("This can't stop halfway", self.reads())
        self.status.return_value = "installed"
        (self.place / "seen").touch()
        self.until("Your screen locks")
        self.assertEqual(self.window.log[0], "packages")
        self.assertEqual(self.called(), ["--progress install", self.PASSWORD])
        self.assertEqual(asked, [("Inhibit", "test", "Getting Steam"), ("UnInhibit", 7)])  # it did not go to sleep meanwhile

        self.answers()
        self.press("Remove gaming")
        self.button("Delete the games and saves too").click()
        self.assertIn("deleted for good", self.reads())
        self.status.return_value = "not installed"
        self.press("Remove gaming")
        self.until("Gaming was removed.")
        self.assertEqual(self.called()[0], "--progress remove --delete-games")

    def test_the_window_says_why_gaming_was_not_added(self):
        self.open()
        with mock.patch.object(self.code.gaming, "FREE_GB", 10**6):
            self.press("Add gaming")
            self.assertIn("1000000 GB of free disk space is needed", self.reads())
        self.answers("Error executing command", code=126)
        self.choose_a_password()
        self.until("the password was not given")
        self.answers("== Getting Steam", "%% 0.5 Installing", "== Removing Steam", "Gaming was not added. The disk is full.", code=1)
        self.choose_a_password()
        self.until("That didn't work")
        self.assertIn("Gaming was not added. The disk is full.", self.reads())
        self.press("Back")
        self.until("Adds Steam")

    def test_an_install_that_was_cut_short_is_cleaned_up(self):
        self.open(status="incomplete: run valcon-gaming remove")
        self.answers()
        self.enterContext(mock.patch.object(self.code.gaming, "load", return_value={"new_account": True}))
        self.status.return_value = "not installed"
        self.press("Clean up")
        self.until("Gaming was removed.")
        self.assertEqual(self.called()[0], "--progress remove --delete-games --with-drivers")

    def test_an_account_that_was_deleted_is_noticed(self):
        self.enterContext(mock.patch.object(self.code.gaming, "load", return_value={"new_account": False, "finished": True}))
        self.open(status="incomplete: run valcon-gaming remove")
        self.assertIn("The gaming account was deleted.", self.reads())
        self.answers()
        self.status.return_value = "not installed"
        self.press("Clean up")
        self.until("Gaming was removed.")
        self.assertEqual(self.called()[0], "--progress remove")  # the graphics driver stays

    def test_the_boot_code_for_secure_boot_is_shown(self):
        self.open()
        self.answers("== Getting NVIDIA's driver", "Code: 12345678")
        self.choose_a_password()
        self.until("12345678")
        self.assertIn("Restart now", self.reads())

    def go_home(self):
        import frames
        import steam
        self.steam = steam
        self.enterContext(mock.patch.multiple(steam, HOME=self.place, STEAM=self.place, READY=self.place / "ready"))
        self.enterContext(mock.patch.multiple(frames, HUD=self.place / "MangoHud.conf"))
        self.window = self.code.Home()
        self.window.looking.setInterval(5)
        self.window.show()
        self.addCleanup(self.window.deleteLater)

    def test_the_gaming_home_gets_steam_and_makes_room_for_it(self):
        self.go_home()
        self.answers("== Getting Steam", "Valve's download did not arrive. Check your connection and try again.", code=1)
        self.press("Get Steam")
        self.until("Valve's download did not arrive")
        self.answers("== Getting Steam", "%% 0.3 Downloading, 250 of 504 MB", then=f"touch {self.place}/ready {self.place}/steam.sh")
        self.assertEqual(self.called(), ["--progress fetch steam", ""])
        self.press("Try again")
        self.until("Opening Steam")
        self.until(lambda: (self.place / "called").exists() and "play" in (self.place / "called").read_text())
        self.assertEqual(self.called()[0], "--progress fetch steam\nplay")
        self.assertFalse(self.button("Opening Steam").isEnabled())
        self.assertTrue(self.window.isVisible())
        with mock.patch.object(self.steam, "showing", return_value=True):  # its window has come
            self.until(lambda: not self.window.isVisible())

    def test_the_gaming_home_says_when_steam_does_not_come(self):
        for name in ("ready", "steam.sh"):
            (self.place / name).touch()
        self.go_home()
        self.press("Open Steam")
        self.until("Steam did not open.")
        self.window.come("steam-stopped")
        self.until("Steam stopped right after it started.")
        self.press("Open Steam")
        self.until(lambda: (self.place / "called").read_text().count("play") == 2)  # else it writes while the folder goes

    def test_the_gaming_home_gets_heroic_for_other_stores(self):
        from flatpaks import HEROIC
        self.go_home()
        self.enterContext(mock.patch.multiple(HEROIC, running=lambda: None, ready=lambda: (self.place / "ready-heroic").exists()))
        self.press("Epic, GOG and Amazon games")
        self.answers("== Getting Heroic", "%% 0.3 Downloading, 250 of 900 MB", then=f"touch {self.place}/ready-heroic")
        self.press("Get Heroic")
        self.until("Opening Heroic")
        self.until(lambda: (self.place / "called").exists() and "play heroic" in (self.place / "called").read_text())
        self.assertEqual(self.called()[0], "--progress fetch heroic\nplay heroic")
        self.window.come("heroic-stopped")
        self.until("Heroic stopped right after it started.")
        self.press("Steam")
        self.until("Get Steam")

    def test_the_gaming_home_streams_fortnite_and_call_of_duty(self):
        from flatpaks import GEFORCENOW
        card = self.enterContext(mock.patch.object(self.code.cards, "fastest", return_value=None))
        self.go_home()
        self.enterContext(mock.patch.multiple(GEFORCENOW, running=lambda: None, ready=lambda: (self.place / "ready-now").exists()))
        self.press("Fortnite and Call of Duty")
        self.assertIn("25 Mbit/s", self.reads())
        self.assertNotIn("Show it in games", self.reads())
        self.answers("== Getting GeForce NOW", "%% 0.3 Downloading, 250 of 1145 MB", then=f"touch {self.place}/ready-now")
        self.press("Get GeForce NOW")
        self.until("Opening GeForce NOW")
        self.until(lambda: (self.place / "called").exists() and "play geforcenow" in (self.place / "called").read_text())
        self.assertEqual(self.called()[0], "--progress fetch geforcenow\nplay geforcenow")
        self.window.come("geforcenow-stopped")
        self.until("GeForce NOW stopped right after it started.")
        card.return_value = mock.Mock(virtual=True, model="VMware")
        self.window.come("geforcenow")
        self.assertIn("doesn't open in a virtual machine", self.reads())
        self.assertNotIn("Open GeForce NOW", self.reads())
        self.press("Steam")
        self.until("Get Steam")

    def windows_games(self):
        """The gaming home, turned to Windows games, with a file to choose."""
        import proton
        self.proton = proton
        self.enterContext(mock.patch.multiple(proton, GAMES=self.place / "Games", MENU=self.place / "menu", PLACE=self.place / "proton",
                                              UMU=self.place / "proton/umu-run", running=lambda: None,
                                              ready=lambda: (self.place / "ready-proton").exists(), current=lambda: True))
        self.file = self.place / "setup_dead_space.exe"
        self.file.touch()
        self.asked = self.enterContext(mock.patch("proton_pages.QFileDialog.getOpenFileName", return_value=(str(self.file), "")))
        self.go_home()
        self.press("Windows games from files, and Battle.net")

    def test_the_gaming_home_adds_a_windows_game(self):
        self.windows_games()
        self.answers("== Getting Windows games", "%% 0.3 Downloading, 250 of 599 MB", then=f"touch {self.place}/ready-proton")
        self.press("Get it")
        self.until("Add a game from its installer")
        self.assertEqual(self.called()[0], "--progress fetch proton")
        self.press("Add a game")
        self.press("Choose a file")
        self.assertTrue(self.button("This file installs the game").isChecked())
        self.write("Name of the game", " ")
        self.assertFalse(self.button("Add it").isEnabled())
        self.write("Name of the game", "Dead Space")
        self.press("Add it")
        self.answers()
        self.press("Install")
        self.until("Opening Dead Space")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play proton dead-space")

        # The installer left two programs.
        game, = self.proton.games()
        for name in ("Dead Space", "Dead Space Benchmark"):
            place = game.folder / f"drive_c/users/steamuser/Desktop/{name}.lnk"
            place.parent.mkdir(parents=True, exist_ok=True)
            place.touch()
        self.window.come("proton")
        self.assertIn("If its installer was stopped, run it again.", self.reads())
        self.press("Choose")
        self.press("Run its installer again")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play proton dead-space again")
        self.window.come("proton")
        self.press("Choose")
        self.press("Dead Space")
        self.assertIn("Dead Space is ready.", self.reads())
        self.window.come("proton-stopped")
        self.assertIn("Dead Space stopped right after it started.", self.reads())
        self.window.come("proton-memory")
        self.assertIn("The computer ran out of memory.", self.reads())
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=10**8)):
            self.window.come("proton-failed")
        self.assertIn("Dead Space ended with an error. The disk is almost full.", self.reads())
        self.window.come("proton-container")
        self.assertIn("Dead Space could not start.", self.reads())
        self.button("Get what runs them again")
        self.window.come("proton-full")
        self.assertIn("Dead Space could not start, because the disk is full.", self.reads())
        self.assertNotIn("Get what runs them again", self.reads())
        self.window.come("proton")
        self.assertIn("Dead Space is ready.", self.reads())

        self.press("Change Dead Space")
        self.press("Run its installer again")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play proton dead-space again")
        self.window.come("proton")
        self.press("Change Dead Space")
        self.press("Remove it")
        self.assertTrue(game.folder.exists())
        self.press("Remove it")
        self.assertFalse(game.folder.exists())
        self.assertIn("Add a game from its installer", self.reads())

    def test_the_gaming_home_gets_an_anti_cheat_s_part_through_steam(self):
        self.windows_games()
        (self.place / "ready-proton").touch()
        import bridges
        missing = self.enterContext(mock.patch.object(bridges, "missing", return_value=[bridges.BRIDGES[0]]))
        ready = self.enterContext(mock.patch.object(self.steam, "ready", return_value=False))
        self.enterContext(mock.patch.object(self.steam, "running", return_value=None))
        self.proton.add("Star Citizen", self.file, False)
        self.window.come("proton")
        self.assertIn("Star Citizen uses Easy Anti-Cheat.", self.reads())
        self.press("Get it in Steam")
        self.assertIn("Get Steam first. It brings Easy Anti-Cheat's part for Linux.", self.reads())
        ready.return_value = True
        self.answers()
        self.window.come("proton")
        self.press("Get it in Steam")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play steam://install/1826330")
        self.answers()
        self.window.come("proton")
        self.press("Play without it")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play proton star-citizen")
        missing.return_value = []
        self.window.come("proton")
        self.assertIn("Star Citizen is ready.", self.reads())
        missing.return_value = [bridges.BRIDGES[1]]
        self.proton.add("Destiny 2", self.file, False)
        self.window.come("proton")
        self.assertIn("Destiny 2 is ready. Its maker doesn't allow Linux online.", self.reads())

    def test_the_gaming_home_shows_which_shooters_run(self):
        self.go_home()
        self.enterContext(mock.patch.object(self.steam, "running", return_value=None))
        ready = self.enterContext(mock.patch.object(self.steam, "ready", return_value=True))
        self.window.come("steam")
        self.press("Does my game work?")
        self.assertIn("Valorant", self.reads())
        self.answers()
        self.press("Counter-Strike 2")
        self.until(lambda: (self.place / "called").exists())
        self.assertEqual(self.called()[0], "play steam://store/730")
        self.window.come("steam")
        self.press("Does my game work?")
        ready.return_value = False
        self.press("THE FINALS")
        self.assertIn("Get Steam first.", self.reads())

    def test_the_gaming_home_gets_battlenet_and_opens_its_installer(self):
        self.windows_games()
        (self.place / "ready-proton").touch()
        self.window.come("proton")
        self.press("Add a game")
        self.answers("== Getting Battle.net", "Error: no connection", code=1)
        self.press("Get Battle.net, for World of Warcraft and Diablo")
        self.until("no connection")
        self.assertEqual(self.called()[0], "--progress fetch battlenet")
        self.proton.add("Battle.net", self.file, True)
        self.press("Steam and other stores")
        self.press("Windows games from files, and Battle.net")
        self.assertIn("Battle.net is not installed yet.", self.reads())
        self.press("Add a game")
        self.assertNotIn("Get Battle.net", self.reads())

    def test_the_gaming_home_finds_a_game_that_was_moved_and_closes_one(self):
        self.windows_games()
        (self.place / "ready-proton").touch()
        for name in ("One", "Two"):
            self.proton.add(name, "/gone.exe", False)
        self.window.come("proton")
        self.assertIn("Two is not where it was.", self.reads())
        self.press("Find it")
        self.assertIn("Two is ready.", self.reads())
        self.press("Your games")
        self.press("One")
        self.assertIn("One is not where it was.", self.reads())
        with mock.patch.object(self.proton, "running", return_value=os.getpid()), mock.patch.object(self.proton, "close") as close:
            self.window.come("proton")
            self.assertIn("Two is open.", self.reads())
            self.press("Close it")
            close.assert_called_once()

    def test_the_gaming_home_says_what_security_mode_stops(self):
        usb = self.place / "authorized_default"
        with mock.patch.object(self.code, "NEW_USB", usb):
            usb.write_text("0\n")
            self.go_home()
            self.until("Security mode is on.")
            usb.write_text("1\n")
            self.window.come()  # started from the menu again
            self.assertNotIn("Security mode", self.reads())

    def test_the_gaming_home_knows_when_steam_ends(self):
        running = subprocess.Popen(["sleep", "1000"])
        with mock.patch("steam.running", side_effect=lambda: running.pid if running.poll() is None else None):
            self.go_home()
            self.until("Go to Steam")
            running.kill()
            running.wait()
            self.until("Get Steam")

    def test_closing_the_gaming_home_stops_the_download(self):
        self.go_home()
        self.answers("== Getting Steam", "%% 0.3 Downloading, 250 of 504 MB", then="exec sleep 1000")
        self.press("Get Steam")
        self.until("Downloading, 250 of 504 MB")
        number = self.window.job.processId()
        self.window.close()
        self.assertFalse(self.window.isVisible())
        self.assertFalse(pathlib.Path(f"/proc/{number}").exists())

    def test_the_frames_are_set_at_once(self):
        import frames
        self.go_home()
        self.assertEqual(frames.hud(), (0, False))
        self.press("60 frames a second")
        self.assertEqual(frames.hud(), (60, False))
        self.press("Show it in games")
        self.assertEqual(frames.hud(), (60, True))
        self.write("Another limit, in frames a second", "75").returnPressed.emit()
        self.assertEqual(frames.hud(), (75, True))
        self.assertTrue(self.button("75 frames a second").isChecked())
        self.press("No limit")
        self.assertEqual(frames.hud(), (0, True))


class Desktop(WindowCase):
    """Gaming on the user's own desktop."""

    def setUp(self):
        super().setUp()
        import steam_window
        self.code = steam_window
        self.enterContext(mock.patch.object(steam_window, "TOOL", str(self.tool)))
        self.enterContext(mock.patch.object(steam_window.frames, "HUD", self.place / "MangoHud.conf"))
        self.enterContext(mock.patch.object(steam_window.games, "OFF", self.place / "settings/game-mode-off"))
        self.enterContext(mock.patch.multiple(steam_window.STEAM, ready=lambda: (self.place / "ready").exists(), running=lambda: None))
        self.window = steam_window.Window()
        self.window.looking.setInterval(5)
        self.window.show()
        self.addCleanup(self.window.deleteLater)

    def test_steam_comes_opens_and_goes(self):
        self.answers("Valve's download did not arrive.", code=1)
        self.press("Get Steam")
        self.until("Valve's download did not arrive.")
        self.answers("== Getting Steam", "%% 0.3 Downloading, 250 of 504 MB", then=f"touch {self.place}/ready")
        self.called()
        self.press("Try again")
        self.until("Opening Steam")
        self.until(lambda: (self.place / "called").read_text().endswith("steam\nsteam\n"))
        self.assertEqual(self.called()[0], "--progress fetch steam\nsteam")
        self.until("Steam did not open.")
        self.press("Open Steam")
        with mock.patch.object(self.code.STEAM, "showing", return_value=True):  # its window has come
            self.until(lambda: not self.window.isVisible())
        self.until(lambda: (self.place / "called").exists())

        self.window.show()
        self.window.show_state()
        self.called()
        self.answers(then=f"rm {self.place}/ready")
        with mock.patch.object(self.code.ui, "ask", return_value=False):
            self.press("Remove Steam")
        self.assertEqual(self.called()[0], "")
        with mock.patch.object(self.code.ui, "ask", return_value=True):
            self.press("Remove Steam")
        self.until("Get Steam")
        self.assertEqual(self.called()[0], "steam --remove")
        self.assertNotIn("Remove Steam", self.reads())

    def test_closing_it_stops_the_download(self):
        self.answers("%% 0.3 Downloading, 250 of 504 MB", then="exec sleep 1000")
        self.press("Get Steam")
        self.until("Downloading, 250 of 504 MB")
        number = self.window.job.processId()
        self.window.close()
        self.assertFalse(pathlib.Path(f"/proc/{number}").exists())

    def test_a_removal_goes_on_when_the_window_is_closed(self):
        self.answers("Some of Steam could not be deleted.", then=f"sleep 1; touch {self.place}/ended", code=1)
        drive = self.place / "drive/steamapps"
        drive.mkdir(parents=True)
        with mock.patch.object(self.code.STEAM, "left", return_value=True):
            self.window.show_state()
            with mock.patch.object(self.code.ui, "ask", return_value=True) as ask, \
                    mock.patch.object(self.code.library, "libraries", return_value=[self.place, drive, self.place / "unplugged/steamapps"]):
                self.press("Remove Steam")  # also what a download left behind
            self.assertIn(f"stay, and you can delete them yourself: {self.place}/drive", ask.call_args.args[2])
            self.assertNotIn("unplugged", ask.call_args.args[2])
            self.window.close()
            self.assertFalse(self.window.isVisible())
            self.until("Some of Steam could not be deleted.")
            self.assertTrue((self.place / "ended").exists() and self.window.isVisible())
            self.answers()
            with mock.patch.object(self.code.ui, "ask", return_value=True), mock.patch.object(self.code.QApplication, "quit") as leave:
                self.press("Remove Steam")
                self.window.close()
                self.until(lambda: leave.mock_calls)

    def test_game_mode_is_on_until_it_is_switched_off(self):
        self.assertTrue(self.code.games.game_mode())
        self.press("Game mode")
        self.assertFalse(self.code.games.game_mode())
        self.press("Game mode")
        self.assertTrue(self.code.games.game_mode())


class Proof(ContainerCase):
    """The checker's own tests are in ../checker. With a security chip, this was tried in a virtual machine."""

    def test_it_says_what_is_missing(self):
        self.assertIn("no TPM 2.0", tool("proof").stderr)
        self.assertIn("can't be read", tool("proof", "--answer", "/nowhere").stderr)
        question = pathlib.Path("/tmp/question")
        for text in ("hello", "[]", '{"locked": 5}'):
            question.write_text(text)
            self.assertEqual(tool("proof", "--answer", question).stderr, "That is not a question from the checker.\n")
        question.write_text('{"locked": "aGk="}')
        self.assertIn("Start with", tool("proof", "--answer", question).stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
