#!/usr/bin/env python3
"""The two root helpers, the switch and the sign-in when something goes wrong. Nothing here touches a network or needs root.

    QT_QPA_PLATFORM=offscreen python3 tests/test_helpers.py
"""
import contextlib
import json
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parents[1] / "includes/usr"
sys.path.insert(0, str(ROOT / "lib/valcon-privacy"))
import browse  # noqa: E402
import signin  # noqa: E402  here, before the switch puts the installed ones first
import state  # noqa: E402
import vpn  # noqa: E402
import window  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])


def program(path):
    """A command as a module, without running it."""
    text = (ROOT / path).read_text()
    module = types.ModuleType("program")
    module.__file__ = str(ROOT / path)
    exec(compile(text.rstrip().removesuffix("sys.exit(main())").removesuffix("main()"), path, "exec"), module.__dict__)
    return module


def said(code, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class Block(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.block = program("libexec/valcon-privacy-block")
        self.block.STATE = pathlib.Path(folder.name, "etc/block.json")
        self.block.PAUSED = pathlib.Path(folder.name, "run/paused")
        self.block.STATE.parent.mkdir()
        self.block.PAUSED.parent.mkdir()
        self.block.STATE.write_text(json.dumps({"uuid": "x", "endpoints": []}))
        self.block.devices = lambda: []
        self.loaded = None          # what the kernel has
        self.meanwhile = lambda: None

    def run_nft(self, *command, input=""):
        if command[0] == "nft":
            loading = "policy drop" in input
            if loading:
                self.meanwhile()    # another command, just before this one reaches the kernel
            self.loaded = loading
        return said(0)

    def test_an_address_can_bring_no_rules_of_its_own(self):
        """A program of the user can add a VPN, and the switch needs no password. So a server's address must stay an address."""
        host, port, protocol = vpn.split('[fe80::1%x accept\n include "shadow"\n #]:51820')
        for bad in (host, "fe80::1%eth0", "vpn.example.com"):
            with self.assertRaises(ValueError):
                self.block.rules([[bad, port, protocol]], ["eth0"])
        text = self.block.rules([["2001:db8::1", 51820, "udp"], ["192.0.2.1", 443, "tcp"]], ["eth0"])
        self.assertEqual(text.count("\t\tip6 daddr 2001:db8::1 udp dport 51820 accept\n"), 2)
        self.assertEqual(text.count("\t\tip daddr 192.0.2.1 tcp dport 443 accept\n"), 2)

    def test_a_block_that_is_removed_while_it_is_loaded_is_gone(self):
        self.block.run = self.run_nft
        self.meanwhile = self.block.turn_off
        self.block.apply()
        self.assertFalse(self.loaded)       # else the network is cut off, and the switch says "Off"

    def test_a_pause_that_begins_while_it_is_loaded_holds(self):
        self.block.run = self.run_nft
        self.meanwhile = lambda: setattr(self, "meanwhile", lambda: None) or self.block.pause()
        self.block.apply()
        self.assertFalse(self.loaded)

    def test_a_block_that_comes_back_meanwhile_stays(self):
        """Off, and on again while the first command clears up after the off."""
        self.block.run = self.run_nft
        state, remove = self.block.STATE.read_text(), self.block.remove

        def on_again():
            self.block.STATE.write_text(state)
            self.loaded = True      # by the other command
            self.block.remove = remove
            remove()
        self.meanwhile = lambda: setattr(self, "meanwhile", lambda: None) or self.block.STATE.unlink()
        self.block.remove = on_again
        self.block.apply()
        self.assertTrue(self.loaded)

    def test_it_stays_loaded_otherwise(self):
        self.block.run = self.run_nft
        self.block.apply()
        self.assertTrue(self.loaded)

    def test_a_pause_that_nothing_would_end(self):
        def run(*command, **_):
            if command[0] == "systemctl":       # systemd takes away the folder of a service that fails
                self.block.PAUSED.unlink(missing_ok=True)
                return said(3)
            return said(0)
        self.block.run = run
        with self.assertRaisesRegex(SystemExit, "can't be paused"):
            self.block.pause()


class Names(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.names = program("libexec/valcon-privacy-names")
        self.names.SETTINGS = pathlib.Path(folder.name, "valcon-names.conf")
        self.names.answers = lambda _: True
        self.names.run = self.run_command
        self.manager, self.there, self.active, self.calls = True, True, False, []

    def run_command(self, *command):
        self.calls.append(command)
        if command[0] != "nmcli":
            return said(0)
        if not self.manager:
            return said(8, err="Error: NetworkManager is not running.")
        if "add" in command:
            self.there = True
        elif "delete" in command:
            self.there = self.active = False
        elif not self.there:
            return said(10, err="Error: no such connection")
        elif "up" in command:
            self.active = True
        elif "GENERAL.STATE" in command:
            return said(0, "activated\n" if self.active else "\n")
        return said(0)

    def test_a_connection_that_was_switched_off_is_used_again(self):
        self.names.turn_on("quad9")
        self.assertTrue(self.active)        # else lookups go to the network's server, and it says that it is on

    def test_an_active_one_is_left_alone(self):
        self.active = True
        self.names.turn_on("cloudflare")
        self.assertFalse(any("up" in c for c in self.calls))

    def test_a_first_one(self):
        self.there = False
        self.names.turn_on("quad9")
        self.assertTrue(self.active)
        self.names.turn_off()
        self.assertFalse(self.there or self.names.SETTINGS.exists())

    def test_a_first_one_without_the_network_service_leaves_nothing(self):
        self.manager = self.there = False
        with self.assertRaisesRegex(SystemExit, "did not accept"):
            self.names.turn_on("quad9")
        self.assertFalse(self.names.SETTINGS.exists())      # else "valcon-privacy names" says that they are on

    def test_off_without_the_network_service_changes_nothing(self):
        self.names.SETTINGS.write_text("x")
        self.manager = False
        with self.assertRaises(SystemExit):
            self.names.turn_off()
        self.assertTrue(self.names.SETTINGS.exists())       # else no name is found after its next start


class Switch(unittest.TestCase):
    def test_a_full_disk_does_not_keep_the_vpn_off(self):
        tool, calls = program("bin/valcon-privacy"), []
        tool.nmcli = lambda *a: calls.append(a)
        connection = mock.Mock(**{"get_uuid.return_value": "new"})
        switch = mock.Mock(**{"active.return_value.get_uuid.return_value": "old"})
        tool.LAST = mock.Mock(**{"write_text.side_effect": OSError(28, "No space left on device")})
        with mock.patch.object(state, "block_wanted", return_value=False):
            tool.turn_on(switch, connection)
        self.assertEqual(calls, [("down", "old"), ("up", "new")])


class Files(unittest.TestCase):
    """VPN files of companies"""
    FILE = "client\ndev tun\nremote 192.0.2.1 1194 udp\n{}<ca>\n-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n</ca>\n"

    def load(self, extra):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = pathlib.Path(folder.name, "work.ovpn")
        path.write_text(self.FILE.format(extra))
        with mock.patch.dict("os.environ", HOME=folder.name, XDG_DATA_HOME=folder.name):
            return path, vpn.load(str(path))

    def test_a_missing_user_name_is_asked_for(self):
        self.assertTrue(vpn.asks_name(self.load("auth-user-pass\n")[1]))
        self.assertFalse(vpn.asks_name(self.load("")[1]))

    def test_the_user_name_is_kept(self):
        path, connection = self.load("auth-user-pass\n")
        switch = mock.Mock(user="anna")
        switch.client.get_connections.return_value = []
        with mock.patch.object(vpn, "load", return_value=connection), mock.patch.object(vpn, "wait"):
            with self.assertRaisesRegex(vpn.Problem, "user name"):
                vpn.Switch.add(switch, str(path))
            self.assertEqual(vpn.Switch.add(switch, str(path), "Work", "anna.b"), "Work")
        self.assertEqual(connection.get_setting_vpn().get_data_item("username"), "anna.b")

    def test_a_refused_password_is_said_in_words(self):
        tool = program("bin/valcon-privacy")
        with mock.patch.object(tool.subprocess, "run", return_value=said(3, err="Warning: password for 'vpn.secrets.password' not given in 'passwd-file'\nError: Timeout")):
            with self.assertRaisesRegex(Exception, "did not let you in"):
                tool.nmcli("up", "x")


class Diverted(unittest.TestCase):
    def found(self, *routes):
        with mock.patch.object(state, "endpoint_addresses", return_value={"198.51.100.10"}), \
                mock.patch.object(state.subprocess, "run", side_effect=lambda command, **_: said(0, json.dumps(
                    [route for route in routes if (":" in route["dst"]) == ("-6" in command)]))):
            return state.diverted(None)

    def test_a_route_without_a_router_that_the_network_gave(self):
        """A network can also say that a public address is right beside this computer, and answer for it."""
        self.assertEqual(self.found({"dst": "8.8.8.0/24", "dev": "wlan0", "protocol": "dhcp", "scope": "link"}), {"IPv4"})

    def test_the_usual_routes(self):
        self.assertEqual(self.found({"dst": "default", "gateway": "203.0.113.1", "dev": "eth0", "protocol": "dhcp"},
                                    {"dst": "203.0.113.1", "dev": "eth0", "protocol": "dhcp", "scope": "link"},     # its router, outside its own part
                                    {"dst": "203.0.113.64/26", "dev": "eth0", "protocol": "kernel", "scope": "link"},
                                    {"dst": "192.168.7.0/24", "dev": "eth0", "protocol": "dhcp", "scope": "link"},
                                    {"dst": "198.51.100.10", "gateway": "203.0.113.1", "dev": "eth0", "protocol": "static"}), set())


    def test_the_usual_part_of_an_ipv6_network(self):
        """NetworkManager writes this route itself, as one that a router announced. Every home with IPv6 has it."""
        self.assertEqual(self.found({"dst": "2001:db8:1:2::/64", "dev": "wlan0", "protocol": "ra", "metric": 600}), set())
        self.assertEqual(self.found({"dst": "2600::/12", "dev": "wlan0", "protocol": "ra", "metric": 600}), {"IPv6"})


class SignIn(unittest.TestCase):
    def open(self, said_online, resume=0, back=0):
        calls = []

        def run(command, **_):
            calls.append(command[1:] if command[0] != "nmcli" else command)
            if command[1:3] == ["list", "--json"]:
                return said(0, '[{"uuid": "home", "active": true}]')
            if command[-1] == "resume":
                return said(resume)
            return said(back if command[1:2] == ["on"] else 0, err="No answer." if back else "")
        there = mock.Mock(**{"exists.return_value": True})
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            for name, value in {"RUNTIME": folder, "TUNNEL": there, "BLOCKED": there, "network": lambda: {"uuid": "wifi", "name": "", "joined": "/1", "dns": []},
                                "sandbox": lambda *a, **k: ["true"], "check": lambda *_: said_online}.items():
                stack.enter_context(mock.patch.object(signin, name, value))
            stack.enter_context(mock.patch.object(signin.signal, "signal"))
            stack.enter_context(mock.patch.object(signin.subprocess, "run", side_effect=run))
            stack.enter_context(mock.patch.object(signin.subprocess, "Popen", return_value=mock.Mock(**{"poll.return_value": 0})))
            try:
                return signin.open_page(), calls
            except signin.browse.Failed as error:
                return str(error), calls

    def test_the_vpn_comes_back_also_when_the_block_does_not(self):
        words, calls = self.open("yes", resume=126)
        self.assertIn(["on", "home"], calls)
        self.assertIn("block", words)

    def test_a_vpn_that_stays_off_is_said(self):
        words, _ = self.open("", back=1)
        self.assertIn("VPN did not come back", words)
        self.assertEqual(self.open("yes")[0], "yes")

    def look(self, answer, proxy="0", before=None, there=True, address="http://proxy.work 8080"):
        """What is said after joining a network."""
        here = {"name": "<b>Café</b>", "uuid": "u", "joined": "/3", "dns": ["192.0.2.1"]}
        ask = mock.Mock(**{"poll.return_value": 0, "stdout.read.return_value": "open"})
        gone = mock.Mock(**{"exists.return_value": False})
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            seen = pathlib.Path(folder, "seen")
            if before is not None:
                seen.write_text(json.dumps(here | before))
            for name, value in {"RUNTIME": folder, "SEEN": seen, "TUNNEL": gone, "BLOCKED": gone, "network": lambda: here,
                                "check": lambda *_: answer}.items():
                stack.enter_context(mock.patch.object(signin, name, value))
            stack.enter_context(mock.patch.object(signin.time, "sleep"))
            keys = {"ProxyType": proxy, "httpProxy": address}
            stack.enter_context(mock.patch.object(signin.subprocess, "run", side_effect=lambda command, **_: said(0, keys[command[command.index("--key") + 1]])))
            stack.enter_context(mock.patch.object(signin.socket, "create_connection", side_effect=None if there else OSError))
            started = stack.enter_context(mock.patch.object(signin.subprocess, "Popen", return_value=ask))
            signin.look()
            return [call.args[0] for call in started.call_args_list]

    def test_what_is_said_after_joining(self):
        notice, opened = self.look("portal")
        self.assertIn("This network wants you to sign in", notice)
        self.assertIn("&lt;b&gt;Café", notice[-1])
        self.assertEqual(opened[-1], "signin")
        notice, opened = self.look("")
        self.assertIn("Connected, but no internet", notice)
        self.assertEqual(opened[-2:], ["valcon-settings", "network"])
        self.assertEqual(self.look("yes"), [])
        self.assertEqual(self.look("", proxy="1"), [], "a company's proxy is the only way out")

    def test_a_proxy_that_stayed_on_in_another_network(self):
        """Without it the network works, and no program does."""
        for answer in "yes", "":
            notice, opened = self.look(answer, proxy="1", there=False)
            self.assertIn("proxy.work:8080", notice[-1])
            self.assertEqual(opened[-2:], ["valcon-settings", "network"])
        self.assertEqual(self.look("yes", proxy="1"), [])
        self.assertIn("This network wants you to sign in", self.look("portal", proxy="1", there=False)[0])
        self.assertEqual(self.look("", proxy="2", there=False), [], "a file says which proxy, and nobody reads it here")
        self.assertEqual(self.look("yes", proxy="1", there=False, address=""), [], "only SOCKS, or no address at all")

    def test_the_same_network_joined_again_is_looked_at_again(self):
        self.assertEqual(self.look("portal", before={"joined": "/3"}), [])
        self.assertTrue(self.look("portal", before={"joined": "/2"}))


class Browser(unittest.TestCase):
    def test_a_profile_that_a_killed_browser_left_goes(self):
        """The browser promises to forget everything, also when it was killed."""
        with tempfile.TemporaryDirectory() as folder:
            place = pathlib.Path(folder)
            (place / "valcon-tor-old/profile").mkdir(parents=True)
            (place / "valcon-tor-old/profile/places.sqlite").write_text("where I was")
            with mock.patch.multiple(browse, STATE=place / "state", SAVED=place / "saved", start_tor=mock.Mock(side_effect=browse.Failed("no"))), \
                    mock.patch.dict("os.environ", XDG_RUNTIME_DIR=folder), self.assertRaises(browse.Failed):
                browse.browse([], None)
            self.assertEqual(sorted(path.name for path in place.iterdir()), ["saved", "state"])


class Window(unittest.TestCase):
    def test_a_vpns_name_is_plain_text(self):
        from PySide6.QtGui import Qt
        from PySide6.QtWidgets import QMessageBox, QWidget
        view, shown = QWidget(), []
        view.choice, view.run = mock.Mock(**{"currentText.return_value": "<img src='x'>"}), mock.Mock()

        def look(box):
            shown.append((box.textFormat(), box.text()))
            return QMessageBox.StandardButton.No
        with mock.patch.object(QMessageBox, "exec", look):
            window.Window.remove_vpn(view)
        self.assertTrue(Qt.mightBeRichText(shown[0][1]))
        self.assertEqual(shown[0][0], Qt.TextFormat.PlainText)
        view.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
