// The status icons in the bar, and the quick panel that opens from them.
// Everything here uses the same parts as Plasma's own widgets for network, sound, light, Bluetooth and battery.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.kirigami as Kirigami
import org.kde.kitemmodels as KItemModels
import org.kde.notificationmanager as Notices
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.networkmanagement as PlasmaNM
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.plasmoid
import org.kde.plasma.private.battery
import org.kde.plasma.private.batterymonitor
import org.kde.plasma.private.brightnesscontrolplugin
import org.kde.plasma.private.volume

PlasmoidItem {
    id: root

    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool wifiThere: devices.wirelessDeviceAvailable
    readonly property bool flight: PlasmaNM.Configuration.airplaneModeEnabled
    readonly property bool blueThere: BluezQt.Manager.adapters.length > 0 || BluezQt.Manager.bluetoothBlocked
    readonly property bool blueOn: BluezQt.Manager.bluetoothOperational
    readonly property var speaker: PreferredDevice.sink
    readonly property var microphone: PreferredDevice.source
    readonly property bool quiet: !isNaN(notices.notificationsInhibitedUntil.getTime()) && notices.notificationsInhibitedUntil.getTime() > now.getTime()
    property date now: new Date()
    property int screenLight: -1
    property var vpn: ({ there: false, on: false, title: "VPN" })
    property bool traffic: false

    readonly property alias network: network
    readonly property alias power: power
    readonly property alias modes: modes
    readonly property alias light: light
    readonly property alias night: night
    readonly property alias handler: handler
    readonly property alias enabled_: enabled_

    toolTipMainText: "Quick panel"
    toolTipTextFormat: Text.PlainText   // strangers choose the names of networks
    toolTipSubText: [network.activeConnections, speaker ? (speaker.muted ? "Sound is muted" : `Volume ${percent(speaker)} %`) : "",
                     power.hasInternalBatteries ? `Battery ${power.percent} %` : ""].filter(line => line).join("\n")
    switchWidth: Kirigami.Units.gridUnit * 14
    switchHeight: Kirigami.Units.gridUnit * 14
    hideOnWindowDeactivate: true

    function percent(device) {
        return device ? Math.round(device.volume / PulseAudio.NormalVolume * 100) : 0;
    }
    function settings(page) {
        shell.start(`valcon-settings ${page}`);
        root.expanded = false;
    }
    function setLight(value) {
        const role = light.displays.KItemModels.KRoleNames.role("displayName");
        const most = light.displays.KItemModels.KRoleNames.role("maxBrightness");
        for (let row = 0; row < light.displays.rowCount(); row++) {
            const at = light.displays.index(row, 0);
            light.setBrightness(light.displays.data(at, role), Math.round(value / 100 * light.displays.data(at, most)));
        }
    }
    function setBluetooth(on) {
        BluezQt.Manager.bluetoothBlocked = !on;
        BluezQt.Manager.adapters.forEach(adapter => adapter.powered = on);
    }
    function setQuiet(on) {
        const end = new Date();
        end.setFullYear(end.getFullYear() + (on ? 1 : -1));
        notices.notificationsInhibitedUntil = end;
        notices.save();
        now = new Date();
    }
    function setFlight(on) {
        handler.enableAirplaneMode(on);
        PlasmaNM.Configuration.airplaneModeEnabled = on;
    }

    onExpandedChanged: () => {
        now = new Date();
        if (expanded) {
            shell.start("/usr/lib/valcon-settings/quick state");
        }
    }

    PlasmaNM.EnabledConnections { id: enabled_ }
    PlasmaNM.AvailableDevices { id: devices }
    PlasmaNM.NetworkStatus { id: network }
    PlasmaNM.ConnectionIcon { id: networkIcon; connectivity: network.connectivity }
    PlasmaNM.Handler { id: handler }
    BatteryControlModel { id: power }
    PowerProfilesControl { id: modes; isSilent: root.expanded }
    ScreenBrightnessControl { id: light; isSilent: root.expanded }
    NightLightControl { id: night }
    Notices.Settings { id: notices }

    // The model of screens can't be bound to, so its value is copied on every change.
    Connections {
        target: light.displays
        function read() {
            if (target.rowCount() === 0) {
                root.screenLight = -1;
                return;
            }
            const at = target.index(0, 0), names = target.KItemModels.KRoleNames;
            const most = target.data(at, names.role("maxBrightness"));
            root.screenLight = most ? Math.round(100 * target.data(at, names.role("brightness")) / most) : -1;
        }
        function onDataChanged() { read(); }
        function onModelReset() { read(); }
        function onRowsInserted() { read(); }
        function onRowsRemoved() { read(); }
        Component.onCompleted: read()
    }

    P5Support.DataSource {
        id: shell
        engine: "executable"
        function start(command) {
            connectSource(command);
        }
        onNewData: (command, data) => {
            disconnectSource(command);
            if (command.startsWith("/usr/lib/valcon-settings/quick")) {
                try {
                    const state = JSON.parse(data.stdout);
                    root.vpn = state.vpn;
                    root.traffic = state.traffic;
                } catch (error) {
                    console.warn("Quick panel:", data.stderr);
                }
            }
        }
    }
    function quick(words) {
        shell.start(`/usr/lib/valcon-settings/quick ${words}`);
    }
    function start(command) {
        shell.start(command);
        root.expanded = false;
    }

    compactRepresentation: MouseArea {
        id: icons

        readonly property var shown: [
            { name: networkIcon.connectionIcon + "-symbolic", words: network.activeConnections },
            root.blueOn ? { name: BluezQt.Manager.connectedDevices.length ? "network-bluetooth-activated-symbolic" : "network-bluetooth-symbolic", words: "Bluetooth" } : null,
            { name: root.speaker ? AudioIcon.forVolume(root.percent(root.speaker), root.speaker.muted, "") + "-symbolic" : "audio-volume-muted-symbolic", words: "Sound" },
            root.quiet ? { name: "notifications-disabled-symbolic", words: "Do not disturb" } : null,
            power.hasInternalBatteries ? { name: batteryIcon(), words: "Battery" } : null
        ].filter(each => each)
        readonly property int size: Math.min(Kirigami.Units.iconSizes.smallMedium, (root.upright ? width : height))
        readonly property int gap: Kirigami.Units.smallSpacing * 4     // between two icons, as in the tray beside it
        property bool wasOpen: false

        function batteryIcon() {
            const level = String(Math.round(power.percent / 10) * 10).padStart(3, "0");
            return `battery-${level}${power.pluggedIn ? "-charging" : ""}-symbolic`;
        }

        Accessible.name: "Quick panel"
        Accessible.role: Accessible.Button
        Accessible.onPressAction: root.expanded = !root.expanded
        activeFocusOnTab: true
        Keys.onReturnPressed: root.expanded = !root.expanded
        Keys.onEnterPressed: root.expanded = !root.expanded
        Keys.onSpacePressed: root.expanded = !root.expanded
        hoverEnabled: true
        implicitWidth: root.upright ? Kirigami.Units.iconSizes.smallMedium : row.implicitWidth + Kirigami.Units.smallSpacing
        implicitHeight: row.implicitHeight + Kirigami.Units.smallSpacing * 2
        Layout.minimumWidth: root.upright ? -1 : implicitWidth
        Layout.minimumHeight: root.upright ? implicitHeight : -1
        onPressed: wasOpen = root.expanded
        onClicked: root.expanded = !wasOpen
        onWheel: wheel => {   // the wheel changes the volume, as on Plasma's own icon
            if (root.speaker) {
                const next = root.percent(root.speaker) + (wheel.angleDelta.y > 0 ? 5 : -5);
                root.speaker.volume = Math.max(0, Math.min(100, next)) * PulseAudio.NormalVolume / 100;
            }
        }

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width, root.upright ? 46 : row.width + 12)
            height: root.upright ? parent.height : Math.min(parent.height, 34)
            radius: 10
            color: Qt.alpha(Kirigami.Theme.textColor, root.expanded ? 0.12 : icons.containsMouse || icons.activeFocus ? 0.08 : 0)
            border { width: icons.activeFocus ? 2 : 0; color: Kirigami.Theme.highlightColor }
        }
        GridLayout {
            id: row
            anchors.centerIn: parent
            // An upright bar has room for two side by side, in line with those of the system tray.
            columns: !root.upright ? icons.shown.length : icons.width < 3 * icons.size ? 1 : 2
            rowSpacing: columns === 1 ? icons.gap : Kirigami.Units.largeSpacing
            columnSpacing: root.upright ? 0 : icons.gap
            Repeater {
                model: icons.shown
                Item {
                    id: place
                    required property var modelData
                    required property int index
                    readonly property bool alone: index % row.columns === 0 && index === icons.shown.length - 1
                    Layout.columnSpan: alone ? row.columns : 1
                    Layout.preferredWidth: root.upright ? icons.width / row.columns * Layout.columnSpan : icons.size
                    Layout.preferredHeight: icons.size
                    Accessible.name: modelData.words
                    Kirigami.Icon {
                        anchors.centerIn: parent
                        width: icons.size
                        height: icons.size
                        source: place.modelData.name
                    }
                }
            }
        }
    }

    fullRepresentation: Panel { hub: root }
}
