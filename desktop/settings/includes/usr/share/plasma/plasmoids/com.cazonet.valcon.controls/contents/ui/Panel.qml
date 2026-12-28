// The open quick panel: switches, sliders, battery.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PC3
import org.kde.plasma.networkmanagement as PlasmaNM
import org.kde.plasma.private.volume

Item {
    id: panel

    required property var hub
    property string page: ""        // "networks" or "vpn": the page that is open in place of the switches
    // Plasma says "Wi-Fi: Connected to Home", with a line for each connection. Wi-Fi comes first here.
    function connection() {
        const lines = hub.network.activeConnections.split("\n");
        return (lines.find(line => /^(Wi-Fi|WLAN|Wireless)/i.test(line)) ?? lines[0]).replace(/^.*Connected to /, "");
    }

    readonly property var modeNames: ({ "power-saver": "Saves power", "balanced": "Balanced", "performance": "Full power" })

    Layout.minimumWidth: Kirigami.Units.gridUnit * 22
    Layout.preferredWidth: Kirigami.Units.gridUnit * 22
    Layout.maximumWidth: Kirigami.Units.gridUnit * 22
    // Keep one popup frame for the sliders and lists. Closing a list resets
    // page while Plasma can still be drawing the outgoing popup and shadow.
    clip: true
    LoggingCategory { id: motionLog; name: "valcon.motion"; defaultLogLevel: LoggingCategory.Warning }
    onHeightChanged: console.debug(motionLog, "quick height", height)
    onPageChanged: console.debug(motionLog, "quick page", page || "controls")
    Layout.minimumHeight: Math.max(main.implicitHeight + Kirigami.Units.largeSpacing * 2, Kirigami.Units.gridUnit * 26)
    Layout.preferredHeight: Layout.minimumHeight
    Layout.maximumHeight: Layout.minimumHeight

    // Escape leaves a page first, and only then the panel.
    Keys.onEscapePressed: event => {
        event.accepted = page !== "";
        page = "";
    }

    Connections {
        target: panel.hub
        function onExpandedChanged() {
            console.debug(motionLog, "quick expanded", panel.hub.expanded)
            if (!panel.hub.expanded) {
                panel.page = "";
            }
        }
    }

    Loader {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        active: panel.page === "networks"
        sourceComponent: Networks { hub: panel.hub; onBack: panel.page = "" }
    }
    Loader {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        active: panel.page === "vpn"
        sourceComponent: Vpn { hub: panel.hub; onBack: panel.page = "" }
    }

    ColumnLayout {
        id: main
        visible: panel.page === ""
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: Kirigami.Units.largeSpacing }
        spacing: Kirigami.Units.largeSpacing

        GridLayout {
            columns: 2
            rowSpacing: Kirigami.Units.smallSpacing * 1.5
            columnSpacing: rowSpacing
            Layout.fillWidth: true

            Tile {
                icon: panel.hub.wifiThere ? "network-wireless-symbolic" : "network-wired-symbolic"
                title: panel.hub.wifiThere ? "Wi-Fi" : "Network"
                note: panel.connection() || "Not connected"
                on: panel.hub.wifiThere ? panel.hub.enabled_.wirelessEnabled : panel.hub.enabled_.networkingEnabled
                arrow: true
                onToggled: panel.hub.wifiThere ? panel.hub.handler.enableWireless(!on) : panel.hub.handler.enableNetworking(!on)
                onMore: panel.page = "networks"
            }
            Tile {
                visible: panel.hub.blueThere
                icon: "network-bluetooth-symbolic"
                title: "Bluetooth"
                note: on ? BluezQt.Manager.connectedDevices.map(device => device.name).join(", ") || "Nothing connected" : "Off"
                on: panel.hub.blueOn
                arrow: true
                onToggled: panel.hub.setBluetooth(!on)
                onMore: panel.hub.settings("bluetooth")
            }
            Tile {
                icon: "network-vpn-symbolic"
                title: "VPN"
                note: panel.hub.vpn.title
                on: panel.hub.vpn.on
                warn: !!panel.hub.vpn.warn
                arrow: true
                onToggled: panel.hub.vpn.there ? panel.hub.quick(`vpn ${on ? "off" : "on"}`) : panel.hub.settings("vpn")
                onMore: panel.hub.vpn.known ? panel.page = "vpn" : panel.hub.settings("vpn")
            }
            Tile {
                icon: "notifications-disabled-symbolic"
                title: "Do not disturb"
                note: on ? "On" : "Off"
                on: panel.hub.quiet
                onToggled: panel.hub.setQuiet(!on)
            }
            Tile {
                visible: panel.hub.night.available
                icon: "redshift-status-on-symbolic"
                title: "Night light"
                note: !on ? "Off" : panel.hub.night.running ? "On" : "Paused"
                on: panel.hub.night.enabled
                arrow: true
                onToggled: panel.hub.quick(`night ${on ? "off" : "on"}`)
                onMore: panel.hub.settings("night")
            }
            Tile {
                visible: panel.hub.modes.profiles.length > 1
                icon: "speedometer-symbolic"
                title: "Power mode"
                note: panel.modeNames[panel.hub.modes.configuredProfile] ?? panel.hub.modes.configuredProfile
                on: panel.hub.modes.configuredProfile === "performance"
                arrow: true
                onToggled: {   // each click takes the next mode
                    const all = panel.hub.modes.profiles.map(each => each.Profile ?? each);
                    panel.hub.modes.setProfile(all[(all.indexOf(panel.hub.modes.configuredProfile) + 1) % all.length]);
                }
                onMore: panel.hub.settings("power")
            }
            Tile {
                visible: panel.hub.wifiThere
                icon: "network-flightmode-on-symbolic"
                title: "Flight mode"
                note: on ? "All radios are off" : "Off"
                on: panel.hub.flight
                onToggled: panel.hub.setFlight(!on)
            }
        }

        Level {
            visible: !!panel.hub.speaker
            title: "Volume"
            icon: panel.hub.speaker ? AudioIcon.forVolume(value, panel.hub.speaker.muted, "") + "-symbolic" : ""
            value: panel.hub.percent(panel.hub.speaker)
            canMute: true
            onMoved: volume => {
                panel.hub.speaker.muted = false;
                panel.hub.speaker.volume = volume * PulseAudio.NormalVolume / 100;
            }
            onMuted: panel.hub.speaker.muted = !panel.hub.speaker.muted
        }
        Level {
            visible: !!panel.hub.microphone
            title: "Microphone"
            icon: panel.hub.microphone?.muted ? "microphone-sensitivity-muted-symbolic" : "audio-input-microphone-symbolic"
            value: panel.hub.percent(panel.hub.microphone)
            canMute: true
            onMoved: volume => {
                panel.hub.microphone.muted = false;
                panel.hub.microphone.volume = volume * PulseAudio.NormalVolume / 100;
            }
            onMuted: panel.hub.microphone.muted = !panel.hub.microphone.muted
        }
        Level {
            visible: panel.hub.screenLight >= 0
            title: "Brightness"
            icon: "brightness-high-symbolic"
            from: 5
            value: panel.hub.screenLight
            onMoved: brightness => panel.hub.setLight(brightness)
        }

        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.13 }

        RowLayout {
            spacing: Kirigami.Units.smallSpacing
            PC3.Label {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: panel.hub.power.hasInternalBatteries ? `Battery ${panel.hub.power.percent} %` + (panel.hub.power.pluggedIn ? ", plugged in" : timeLeft()) : ""
                function timeLeft() {
                    const minutes = Math.round(panel.hub.power.smoothedRemainingMsec / 60000);
                    return minutes > 0 ? `, ${Math.floor(minutes / 60)} h ${minutes % 60} min left` : "";
                }
            }
            PC3.ToolButton {
                icon.name: "system-lock-screen-symbolic"
                text: "Lock"
                onClicked: panel.hub.start("loginctl lock-session")
            }
            PC3.ToolButton {
                icon.name: "configure-symbolic"
                text: "Settings"
                onClicked: panel.hub.settings("")
            }
        }
    }
}
