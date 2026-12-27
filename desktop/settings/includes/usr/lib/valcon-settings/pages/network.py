"""Wi-Fi, cable, VPN, hotspot and what a connection may give away. NetworkManager does the work."""
import grp
import json
import os
import pathlib
import pwd
import re

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QVBoxLayout

import company
import fixes
import netdialogs
import proxy
import speed
from system import Failed, as_admin, has, open_app, run
from widgets import Choice, Page, Row, Switch, button, text

RFKILL = "/usr/sbin/rfkill"
HOTSPOT = "Valcon hotspot"
COMPANY = "/usr/lib/valcon-settings/company.py"


def fields(line):
    """Split one line of nmcli -t, where a colon inside a value is written as \\:"""
    return [part.replace("\\:", ":").replace("\\\\", "\\") for part in re.split(r"(?<!\\):", line)]


def nm(*args, **options):
    # With two Wi-Fi adapters, nmcli puts an empty line between their networks.
    return [fields(line) for line in run("nmcli", "-t", *args, **options).splitlines() if line]


def devices():
    return [dict(zip(("name", "kind", "state", "connection"), row))
            for row in nm("-f", "DEVICE,TYPE,STATE,CONNECTION", "device") if row[1] in ("wifi", "ethernet", "gsm", "bt")]


def wifi_on():
    return run("nmcli", "radio", "wifi") == "enabled"


def set_wifi(on):
    if on:
        run(RFKILL, "unblock", "wlan", check=False)
    run("nmcli", "radio", "wifi", "on" if on else "off")


def flight_mode():
    """On when every radio is switched off."""
    radios = json.loads(run(RFKILL, "--json", check=False) or "{}")
    radios = next(iter(radios.values()), [])
    return bool(radios) and all(radio["soft"] == "blocked" for radio in radios)


def set_flight_mode(on):
    run(RFKILL, "block" if on else "unblock", "all")
    if not on:
        run("nmcli", "radio", "all", "on")


def networks():
    """Wi-Fi networks in range, the strongest point of each, the connected one first."""
    found = {}
    for used, device, name, signal, security in nm("-f", "IN-USE,DEVICE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no"):
        if not name:
            continue
        here = {"name": name, "used": used == "*", "device": device, "signal": int(signal or 0), "security": "" if security == "--" else security}
        if name not in found or (here["used"], here["signal"]) > (found[name]["used"], found[name]["signal"]):
            found[name] = here
    return sorted(found.values(), key=lambda n: (not n["used"], -n["signal"]))


def saved():
    return [dict(zip(("name", "uuid", "kind", "active", "device"), row)) for row in nm("-f", "NAME,UUID,TYPE,ACTIVE,DEVICE", "connection", "show")]


def may_share():
    """A network for everyone on this computer takes an administrator. A standard account adds one for itself, without a password."""
    mine = {group.gr_name for group in grp.getgrall() if group.gr_gid in os.getgroups()}
    return bool(mine & {"sudo", "netdev"})


def join(name, password=None, hidden=False):
    """Connect to a new network. The password goes through a pipe, where other programs can't read it."""
    options = ("hidden", "yes") if hidden else ()
    if not may_share():
        options += "private", "yes"
    before = {row["uuid"] for row in saved()}
    try:
        if password:
            run("nmcli", "--ask", "--wait", "30", "device", "wifi", "connect", name, *options, give=password + "\n")
        else:
            run("nmcli", "--wait", "30", "device", "wifi", "connect", name, *options)
    except Failed as problem:
        for row in saved():   # nmcli keeps a connection that never worked, and goes on trying
            if row["name"] == name and row["uuid"] not in before:
                run("nmcli", "connection", "delete", row["uuid"], check=False)
        said = str(problem)
        if "Secrets were required" in said or "802-1x" in said or "psk" in said.lower():
            raise Failed(f"The password for {name} is not right.") from None
        if password and "Timeout" in said:
            raise Failed(f"{name} did not let this computer in. Check the password.") from None
        raise


def join_company(wish):
    """Connect to a network with a user name."""
    if not may_share():
        wish["private"] = pwd.getpwuid(os.getuid()).pw_name
    try:
        run("python3", "-I", COMPANY, give=json.dumps(wish), timeout=90)
    except Failed as problem:
        if str(problem) != "refused":
            raise
        name = wish["network"] or "The network"
        raise Failed(f"{name} did not let this computer in. Check the user name and password. " + (
            "If they are right, this may not be the real network, or its certificate or server has another name than you chose. Your password "
            "was not given to a network that failed the check." if wish["check"] else "")) from None


def add_vpn(wish):
    if wish["vpn"] in ("ikev2", "l2tp") and not netdialogs.installed(wish["vpn"]):
        as_admin("vpn", wish["vpn"])
    run("python3", "-I", COMPANY, give=json.dumps({**wish, "owner": pwd.getpwuid(os.getuid()).pw_name}))


def password_of(uuid):
    """(network, password) of a saved network, for a code that phones read."""
    said = run("nmcli", "-e", "no", "--show-secrets", "-g", "802-11-wireless.ssid,802-11-wireless-security.key-mgmt,802-11-wireless-security.psk",
               "connection", "show", uuid).split("\n")
    name, kind, password = (said + ["", "", ""])[:3]
    if kind in ("wpa-psk", "sae") and not password:
        raise Failed("The password of this network could not be read.")
    if kind not in ("", "none", "wpa-psk", "sae"):
        raise Failed("Everyone has a password of their own in this network, so it can't be shared.")
    return name, password


def known(state):
    """{network: uuid} of the saved Wi-Fi networks. The one in use can be saved under another name than its own, so its
    adapter tells which it is."""
    mine = [row for row in state["saved"] if row["kind"] == "802-11-wireless"]
    active = {row["device"]: row["uuid"] for row in mine if row["device"]}
    return {row["name"]: row["uuid"] for row in mine} | {n["name"]: active[n["device"]] for n in state["range"] if n["used"] and n["device"] in active}


def rejoin(name, uuid):
    """Connect to a saved network."""
    try:
        run("nmcli", "--wait", "45", "connection", "up", uuid)
    except Failed as problem:
        if "ecrets were required" in str(problem):
            raise Failed(f"The saved password for {name} is not right any more. Choose Forget beside it, then Connect, and type the new one.") from None
        raise


def details(uuid):
    keys = ("connection.id", "connection.metered", "connection.autoconnect", "802-11-wireless.cloned-mac-address",
            "ipv4.dns", "ipv4.ignore-auto-dns", "ipv6.method", "ipv4.method")
    found = {}
    for row in nm("-f", ",".join(key for key in keys), "connection", "show", uuid):
        found[row[0]] = ":".join(row[1:])
    return found


def addresses(device):
    found = {}
    for row in nm("-f", "GENERAL.HWADDR,GENERAL.METERED,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP6.ADDRESS", "device", "show", device):
        kind = row[0].split("[")[0]
        found.setdefault(kind, []).append(":".join(row[1:]))
    return {kind: ", ".join(value for value in values if value and value != "--") for kind, values in found.items()}


def change(uuid, *settings):
    run("nmcli", "connection", "modify", uuid, *settings)
    run("nmcli", "--wait", "45", "connection", "up", uuid)


def privacy(*command):
    return json.loads(run("valcon-privacy", *command, "--json") or "{}")


NOTICE_OFF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "valcon-privacy/no-signin-check"


def set_notice(on):
    """valcon-signin.service looks for this file."""
    if on:
        NOTICE_OFF.unlink(missing_ok=True)
    else:
        NOTICE_OFF.parent.mkdir(parents=True, exist_ok=True)
        NOTICE_OFF.touch()


def turn_vpn(name, uuid, on):
    """A VPN that is not one of the privacy switch, such as a company's."""
    if on and has("valcon-privacy") and privacy("status").get("block") not in ("off", None):
        raise Failed("The block in Privacy settings lets only its own VPN through. Turn the block off first.")
    try:
        # Long enough to sign in on the company's page
        run("nmcli", "--wait", "170" if on else "20", "connection", "up" if on else "down", uuid, timeout=180)
    except Failed as problem:
        if on:
            raise Failed(f"{name} did not connect. Check the user name and password, and the VPN's address.") from problem
        raise


class Password(QDialog):
    def __init__(self, page, name, ask_name=False):
        super().__init__(page)
        self.setWindowTitle("Connect to Wi-Fi")
        self.setMinimumWidth(380)
        box = QVBoxLayout(self)
        self.network = QLineEdit(name)
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.network.setAccessibleName("Network name")
        self.secret.setAccessibleName("Password")
        if ask_name:
            box.addWidget(text("Network name"))
            box.addWidget(self.network)
        box.addWidget(text("Password, if it has one" if ask_name else f"Password for {name}"))
        box.addWidget(self.secret)
        show = Switch("Show the password")
        show.chosen.connect(lambda on: self.secret.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        row = Row("Show the password", control=show)
        box.addWidget(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        go = buttons.addButton("Connect", QDialogButtonBox.ButtonRole.AcceptRole)
        go.setEnabled(bool(name))
        self.network.textChanged.connect(lambda typed: go.setEnabled(bool(typed)))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        (self.network if ask_name else self.secret).setFocus()


class Network(Page):
    name, title, icon = "network", "Internet", "network-wireless-symbolic"
    also = ("wifi", "wi-fi", "internet", "hotspot", "vpn", "ethernet")
    note = "Wi-Fi, cable, VPN and sharing your connection."
    words = "internet wifi wi-fi wireless ethernet lan cable online connection"
    fix = ("No internet?", "wifi wi-fi offline slow connection lost", fixes.network)
    more = (("kcm_networkmanagement", "All details of every connection"), ("kcm_netpref", "Connection timeouts"), ("kcm_webshortcuts", "Web search keywords"))

    def build(self):
        card = self.card()
        self.wifi = card.row("Wi-Fi", "", Switch(), words="wireless internet")
        self.wifi.control.chosen.connect(lambda on: self.do(lambda: set_wifi(on)))
        self.flight = card.row("Flight mode", "Turns off Wi-Fi, Bluetooth and mobile data.", Switch(), words="airplane radio")
        self.flight.control.chosen.connect(lambda on: self.do(lambda: set_flight_mode(on)))
        self.cable = card.row("Cable", "", words="ethernet wired lan")
        self.phone = card.row("Phone or modem", "", button("Connect", self.join_phone), words="bluetooth tethering hotspot mobile data")
        self.traffic = card.row("Live traffic", "Which programs use the network, and how much.",
                                button("Open", lambda: self.do(lambda: open_app("valcon-monitor", "--traffic"))), words="speed bandwidth usage")
        self.traffic.set_available(has("valcon-monitor"))
        self.range = self.card("Networks in range")
        self.other = self.card()
        self.other.row("Hidden network", "Connect to one that does not show its name.", button("Connect", self.join_hidden), words="ssid", advanced=True)
        self.away = self.card("Saved networks")
        self.vpn = self.card("VPN")
        self.vpn_status = self.vpn.row("VPN", "", words="private tunnel wireguard openvpn")
        self.card().row("VPN of a company or university", "Cisco AnyConnect, GlobalProtect, FortiClient, Ivanti, F5, IKEv2, L2TP or a file.",
                      button("Add", self.add_company_vpn), words="openconnect ipsec juniper pulse palo alto fortinet work office remote ovpn import")
        self.others = self.card("Your company's VPNs")
        self.now = self.card("This connection")
        n = self.now
        self.address = n.row("Addresses", "", button("Change", self.set_address), words="ip mac gateway dns static fixed manual", advanced=True)
        self.metered = n.row("Limited data plan", "Tells programs to download less on this network.", Switch(), words="metered", advanced=True)
        self.metered.control.chosen.connect(lambda on: self.alter("connection.metered", "yes" if on else "no"))
        self.auto = n.row("Connect by itself", "Joins this network whenever it is in range.", Switch(), advanced=True)
        self.auto.control.chosen.connect(lambda on: self.do(
            lambda: run("nmcli", "connection", "modify", self.uuid, "connection.autoconnect", "yes" if on else "no")))
        self.mac = n.row("Hardware address", "The network sees this number. A random one keeps it from recognizing this computer.",
                         Choice((("", "Standard"), ("stable", "Random, the same each time here"), ("random", "Random, new each time"),
                                 ("permanent", "The real one"))), words="mac random privacy tracking", advanced=True)
        self.mac.control.chosen.connect(lambda v: self.alter("802-11-wireless.cloned-mac-address", v))
        self.dns = n.row("DNS servers", "Type them and press Enter. Leave it empty to use the network's own.", QLineEdit(), words="name server resolver", advanced=True)
        self.dns.control.setMinimumWidth(240)
        self.dns.control.setPlaceholderText("9.9.9.9, 1.1.1.1")
        self.dns.control.returnPressed.connect(self.set_dns)
        self.ipv6 = n.row("IPv6", "", Switch(), advanced=True)
        self.ipv6.control.chosen.connect(lambda on: self.alter("ipv6.method", "auto" if on else "disabled"))
        extra = self.card()
        self.proxy = extra.row("Proxy", "", button("Change", self.set_proxy), words="company pac server", advanced=True)
        self.cable_user = extra.row(
            "Cable that wants a user name", "Some companies and dormitories ask for one also on the cable.",
            button("Connect", lambda: self.join_with_name("")), words="802.1x ethernet enterprise radius", advanced=True)
        share = self.card()
        self.share = share
        self.hotspot = share.row("Hotspot", "", Switch(), words="tethering access point share", advanced=True)
        self.hotspot.control.chosen.connect(self.turn_hotspot)
        signin = self.card()
        signin.row("Sign in to a network", "Opens the page that hotels, trains and cafés show before they let you onto the internet.",
                   button("Sign in", lambda: self.do(lambda: open_app("valcon-privacy", "signin"))),
                   words="hotel captive portal login airport cafe wifi").set_available(has("valcon-privacy"))
        self.notice = signin.row(
            "Notice sign-in pages", "After joining a network, Valcon asks Debian's server for one page, and tells you when the network answers "
            "in its place, or nobody does.", Switch(), words="hotel captive portal", advanced=True)
        self.notice.set_available(has("valcon-privacy"))
        self.notice.control.chosen.connect(lambda on: self.do(lambda: set_notice(on)))
        self.names = signin.row(
            "Private name lookups", "Every web address is looked up first, and the network's owner can read which. "
            "Quad9 or Cloudflare then sees them instead, and nobody on the way. A VPN keeps its own.",
            Choice((("off", "Off"), ("quad9", "Quad9, blocks harmful sites"), ("cloudflare", "Cloudflare"))),
            words="dns encrypted dot doh over tls resolver unbound privacy tracking", advanced=True)
        self.names.set_available(has("valcon-privacy"))
        self.names.control.chosen.connect(lambda service: self.do(lambda: run("valcon-privacy", "names", service, timeout=60)))
        self.slow = self.card().row(
            "Slow internet?", "Measures the way to your router, to the internet and back, and says which part is slow. "
            "It takes about 15 seconds and downloads up to 100 MB.",
            button("Test", lambda: self.mend(speed.test, self.slow, "Measuring. This takes about 15 seconds.")),
            words="speed test speedtest latency ping lag bandwidth bufferbloat wifi slow connection")
        self.uuid = self.device = None
        self.scans = 0
        self.shown = None

    def load(self):
        if self.scans % 3 == 0:
            run("nmcli", "device", "wifi", "rescan", check=False)   # refused when the last one was seconds ago
        self.scans += 1
        state = {"devices": devices(), "saved": saved(), "flight": flight_mode(), "proxy": proxy.now()}
        state["wifi"] = wifi_on() if any(d["kind"] == "wifi" for d in state["devices"]) else None
        state["range"] = networks() if state["wifi"] else []
        active = next((d for kind in ("wifi", "ethernet", "gsm", "bt") for d in state["devices"]
                       if d["kind"] == kind and d["state"] == "connected"), None)
        if active:
            uuid = run("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", active["name"])
            state["now"] = {**active, "uuid": uuid, "set": details(uuid), "address": addresses(active["name"])}
        if has("valcon-privacy"):
            state["privacy"] = privacy("status")
            state["names"] = run("valcon-privacy", "names")
        others = [row for row in state["saved"] if row["kind"] in ("vpn", "wireguard")]
        own = {row["uuid"] for row in json.loads(run("valcon-privacy", "list", "--json") or "[]")} if others and has("valcon-privacy") else set()
        state["vpns"] = [row for row in others if row["uuid"] not in own]
        shared = next((row for row in state["saved"] if row["name"] == HOTSPOT and row["active"] == "yes"), None)
        if shared:
            state["hotspot"] = dict(zip(("name", "password"), run(
                "nmcli", "-e", "no", "--show-secrets", "-g", "802-11-wireless.ssid,802-11-wireless-security.psk", "connection", "show",
                shared["uuid"]).splitlines()))
        return state

    def show_state(self, state):
        wireless = [d for d in state["devices"] if d["kind"] == "wifi"]
        cables = [d for d in state["devices"] if d["kind"] == "ethernet"]
        self.wifi.set_available(wireless)
        self.flight.set_available(wireless)
        self.wifi.control.show_value(state["wifi"])
        joined = next((n["name"] for n in state["range"] if n["used"]), None)
        self.wifi.set_note(f"Connected to {joined}" if joined else "On, not connected" if state["wifi"] else "Off")
        self.flight.control.show_value(state["flight"])
        self.cable.set_available(cables)
        self.cable.set_note(", ".join("Connected" if d["state"] == "connected" else "No cable" if d["state"] == "unavailable"
                                      else "Not connected" for d in cables))
        phones = [d for d in state["devices"] if d["kind"] in ("bt", "gsm")]
        self.phone.set_available(phones)
        joined_phone = any(d["state"] == "connected" for d in phones)
        self.phone.set_note("Connected" if joined_phone else "Not connected. Turn on the hotspot of the phone first.")
        self.phone.control.setVisible(not joined_phone)
        self.cable_user.set_available(cables)
        self.proxy.set_note({"off": "None. Some companies want one.", "address": state["proxy"][1], "file": state["proxy"][1]}.get(
            state["proxy"][0], "Set in another program."))
        self.range.set_available(state["wifi"])
        self.other.set_available(state["wifi"])
        mine = known(state)
        look = [(n["name"], n["used"], n["signal"] // 25, n["security"], n["name"] in mine) for n in state["range"][:12]]
        if look != self.shown:   # keep the rows, and the focus, while nothing changed
            self.shown = look
            self.range.replace_rows([self.network_row(n, mine.get(n["name"])) for n in state["range"][:12]])
        near = {mine[n["name"]] for n in state["range"] if n["name"] in mine}
        away = [(row["name"], row["uuid"]) for row in state["saved"] if row["kind"] == "802-11-wireless" and row["uuid"] not in near and row["name"] != HOTSPOT]
        self.away.set_available(state["wifi"] is not None and away)
        if away != getattr(self, "away_look", None):
            self.away_look = away
            self.away.replace_rows([Row(name, "Not in range", button("Forget", lambda u=uuid: self.do(lambda: run("nmcli", "connection", "delete", u))),
                                        advanced=True, icon="wifi") for name, uuid in sorted(away, key=lambda each: each[0].casefold())])
        self.notice.control.show_value(not NOTICE_OFF.exists())
        self.names.control.show_value(state.get("names", "off"))
        self.dns.set_note("Not asked while private name lookups are on." if state.get("names", "off") != "off" else
                          "Type them and press Enter. Leave it empty to use the network's own.")
        self.show_vpn(state)
        self.show_connection(state.get("now"))
        self.share.set_available(wireless)
        shared = state.get("hotspot")
        self.hotspot.control.show_value(shared)
        self.hotspot.set_note(f"Others can join “{shared['name']}” with the password {shared.get('password', '')}" if shared else
                              "Lets other devices use this computer's internet over Wi-Fi. Wi-Fi itself disconnects.")

    def network_row(self, network, uuid):
        name, security = network["name"], network["security"]
        strength = ("Weak", "Fair", "Good", "Strong")[min(network["signal"] // 25, 3)]
        parts = ["Connected" if network["used"] else "", f"{strength} signal",
                 "Needs a user name and password" if "802.1X" in security else security or "Open: others can read what is not encrypted",
                 "Saved" if uuid and not network["used"] else ""]
        level = ("00", "40", "60", "100")[min(network["signal"] // 25, 3)]
        if network["used"]:
            act = button("Disconnect", lambda: self.do(lambda: run("nmcli", "connection", "down", uuid)))
        else:
            act = button("Connect", lambda: self.join_network(name, security, uuid))
        row = Row(name, ", ".join(part for part in parts if part), act, icon=f"network-wireless-{level}" + ("-locked" if security else ""))
        if uuid:
            if network["used"] and "802.1X" not in security:
                row.line.insertWidget(row.line.count() - 1, button("Share", lambda: self.do(
                    lambda: password_of(uuid), lambda found: netdialogs.Share(self, *found).exec())))
            row.line.insertWidget(row.line.count() - 1, button("Forget", lambda: self.do(
                lambda: run("nmcli", "connection", "delete", uuid))))
        return row

    def join_network(self, name, security, uuid):
        if uuid:
            self.do(lambda: rejoin(name, uuid), wait=f"Connecting to {name}…")
        elif "802.1X" in security:   # a company network with a user name and a certificate
            self.join_with_name(name)
        elif security:
            dialog = Password(self, name)
            if dialog.exec():
                self.do(lambda: join(name, dialog.secret.text()), wait=f"Connecting to {name}…")
        else:
            self.do(lambda: join(name), wait=f"Connecting to {name}…")

    def join_with_name(self, name):
        dialog = netdialogs.CompanyNetwork(self, name)
        if dialog.exec():
            wish = dialog.wish()
            self.do(lambda: join_company(wish), wait=f"Connecting to {name or 'the cable'}… This can take half a minute.")

    def join_phone(self):
        device = next(d["name"] for d in devices() if d["kind"] in ("bt", "gsm"))
        self.do(lambda: run("nmcli", "--wait", "45", "device", "connect", device), wait="Connecting…")

    def add_company_vpn(self):
        dialog = netdialogs.CompanyVpn(self)
        if dialog.exec():
            wish = dialog.wish()
            if wish["vpn"] == "file":
                self.do(lambda: open_app("valcon-privacy", "window"))
            else:
                self.do(lambda: add_vpn(wish), lambda _: self.say("The VPN is added. Turn it on under “Your company's VPNs”."), wait="Adding the VPN…")

    def set_proxy(self):
        dialog = netdialogs.Proxy(self, *proxy.now())
        if dialog.exec():
            kind, where = dialog.kind.value(), dialog.where.text()
            self.do(lambda: proxy.choose(kind, where), lambda said: self.say(said), wait="Telling every program…")

    def set_address(self):
        dialog = netdialogs.Address(self, self.fixed, self.current)
        if dialog.exec():
            try:
                wanted = dialog.settings()
            except Failed as why:
                self.say(str(why))
                self.show_message()
            else:
                self.do(lambda: change(self.uuid, *wanted), wait="Changing the address…")

    def join_hidden(self):
        dialog = Password(self, "", ask_name=True)
        if dialog.exec():
            name = dialog.network.text()
            self.do(lambda: join(name, dialog.secret.text(), hidden=True), wait=f"Connecting to {name}…")

    def show_vpn(self, state):
        rows = []
        if "privacy" in state:
            status = state["privacy"]
            switch = Switch("VPN")
            switch.show_value(status.get("vpn") or status.get("state") == "unknown")
            switch.chosen.connect(lambda on: self.do(lambda: run("valcon-privacy", "on" if on else "off")))
            rows.append(Row(status.get("title", "VPN"), status.get("detail") or "", switch, icon="shield-lock"))
            rows.append(Row("Privacy settings", "Add a VPN, block traffic outside it, and private browsing.",
                            button("Open", lambda: self.do(lambda: open_app("valcon-privacy", "window")))))
        look = [(row.title_text, row.note.text(), isinstance(row.control, Switch) and row.control.value()) for row in rows]
        if look != getattr(self, "vpn_look", None):
            self.vpn_look = look
            self.vpn.replace_rows(rows)
        self.vpn.set_available(rows)
        self.others.set_available(state["vpns"])
        if state["vpns"] != getattr(self, "others_look", None):
            self.others_look = state["vpns"]
            self.others.replace_rows([self.vpn_row(row) for row in state["vpns"]])

    def vpn_row(self, vpn):
        name, uuid = vpn["name"], vpn["uuid"]
        switch = Switch(name)
        switch.show_value(vpn["active"] == "yes")
        switch.chosen.connect(lambda on: self.do(lambda: turn_vpn(name, uuid, on), wait="Connecting… A window asks for your password." if on else ""))
        row = Row(name, "On" if vpn["active"] == "yes" else "Off", switch, icon="key")
        row.line.insertWidget(row.line.count() - 1, button("Remove", lambda: self.do(lambda: run("nmcli", "connection", "delete", uuid))))
        return row

    def show_connection(self, now):
        self.now.set_available(now)
        if not now:
            self.uuid = None
            return
        self.uuid, self.device, chosen, address = now["uuid"], now["name"], now["set"], now["address"]
        self.address.set_note("\n".join(f"{label}: {address[key]}" for key, label in (
            ("IP4.ADDRESS", "IPv4"), ("IP6.ADDRESS", "IPv6"), ("IP4.GATEWAY", "Router"), ("IP4.DNS", "DNS"),
            ("GENERAL.HWADDR", "Hardware address")) if address.get(key)))
        self.fixed, self.current = chosen.get("ipv4.method") == "manual", address
        limited = address.get("GENERAL.METERED", "")
        self.metered.control.show_value(limited.startswith("yes"))
        self.metered.set_note("Tells programs to download less on this network, and automatic updates wait for another one." +
                              (" It looks like a phone's network." if limited == "yes (guessed)" else ""))
        self.auto.control.show_value(chosen.get("connection.autoconnect") == "yes")
        self.mac.set_available(now["kind"] == "wifi")
        self.mac.control.show_value({"--": ""}.get(value := chosen.get("802-11-wireless.cloned-mac-address", ""), value))
        if not self.dns.control.hasFocus():
            self.dns.control.setText("" if chosen.get("ipv4.dns") == "--" else chosen.get("ipv4.dns", ""))
        self.ipv6.control.show_value(chosen.get("ipv6.method") != "disabled")

    def alter(self, key, value):
        self.do(lambda: change(self.uuid, key, value))

    def set_dns(self):
        servers = ",".join(re.split(r"[\s,;]+", self.dns.control.text().strip())).strip(",")
        self.dns.control.clearFocus()
        self.do(lambda: change(self.uuid, "ipv4.dns", servers, "ipv4.ignore-auto-dns", "yes" if servers else "no"))

    def turn_hotspot(self, on):
        def start():
            wireless = next((d["name"] for d in devices() if d["kind"] == "wifi"), None)
            if not wireless:
                raise Failed("No Wi-Fi adapter was found.")
            if any(row["name"] == HOTSPOT for row in saved()):
                run("nmcli", "--wait", "45", "connection", "up", HOTSPOT)
            else:   # NetworkManager makes up a password
                run("nmcli", "--wait", "30", "device", "wifi", "hotspot", "ifname", wireless, "con-name", HOTSPOT, "ssid", "Valcon")
        self.do(start if on else lambda: run("nmcli", "connection", "down", HOTSPOT))
