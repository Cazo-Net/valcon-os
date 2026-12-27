// The privacy switch in the bar: an icon that shows what is true right now, and a small panel to change it.
// The state comes from "valcon-privacy status", which asks the system. It is never what was clicked last.
import Qt.labs.folderlistmodel
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.networkmanagement as PlasmaNM
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    readonly property string tool: "/usr/bin/valcon-privacy"
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    property var now: ({ state: "unknown", title: "Checking", detail: "", vpn: null, block: "off" })
    property var known: []
    readonly property string address: now.address ?? ""   // this computer's own one in the VPN
    property bool copied: false
    property bool byKeys: false   // whether the panel was opened with the keyboard
    property string running: ""
    property string problem: ""
    readonly property bool warns: !["on", "off"].includes(now.state) && now.title !== "Checking"
    readonly property bool broken: warns && now.state === "unknown"
    readonly property string symbol: `valcon-privacy-${now.state === "on" ? "on" : warns ? "warning" : "off"}-symbolic`
    readonly property color ink: now.state === "on" ? Kirigami.Theme.highlightColor : warns ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.textColor

    // A hidden bar comes out for a moment when the shield changes, so that a dropped VPN is seen, and
    // stays while the block has failed.
    Plasmoid.status: news.running || broken ? PlasmaCore.Types.NeedsAttentionStatus : PlasmaCore.Types.ActiveStatus
    onSymbolChanged: news.restart()

    toolTipMainText: `Privacy: ${now.title}`
    toolTipSubText: address ? `${now.detail}\nYour address in the VPN: ${address}` : now.detail
    toolTipTextFormat: Text.PlainText
    switchWidth: Kirigami.Units.gridUnit * 14
    switchHeight: Kirigami.Units.gridUnit * 14
    hideOnWindowDeactivate: true

    function refresh() {
        shell.connectSource(`${tool} status --json`);
        if (expanded && !running) {
            shell.connectSource(`${tool} list --json`);
        }
    }
    function change(words) {
        problem = "";
        running = `${tool} ${words}`;
        shell.connectSource(running);
    }
    function open(words) {
        shell.connectSource(`${tool} ${words}`);
        expanded = false;
    }

    function toggle() {
        byKeys = true;
        expanded = !expanded;
    }
    function copyAddress() {
        clipboard.text = address;
        clipboard.selectAll();
        clipboard.copy();
        copied = true;
        thanks.restart();
    }
    TextEdit {
        id: clipboard
        visible: false
        textFormat: TextEdit.PlainText
    }
    Timer {
        id: thanks
        interval: 1500
        onTriggered: root.copied = false
    }

    onExpandedChanged: () => {
        if (expanded) {
            problem = "";
            refresh();
        }
    }
    Component.onCompleted: soon.start()   // the network reports at the start too: ask once for both

    P5Support.DataSource {
        id: shell
        engine: "executable"
        onNewData: (command, data) => {
            disconnectSource(command);
            const failed = data["exit code"] !== 0;
            if (command === root.running) {
                root.running = "";
                root.problem = failed ? data.stderr.trim().split("\n").pop() || "That did not work." : "";
                root.refresh();
            } else if (command.endsWith(" status --json")) {
                try {
                    root.now = JSON.parse(data.stdout);
                } catch (error) {
                    root.now = { state: "unknown", title: "The state can't be read", detail: "Treat this connection as not private.", vpn: null, block: "off" };
                }
            } else if (command.endsWith(" list --json") && !failed) {
                const found = JSON.parse(data.stdout);
                if (JSON.stringify(found) !== JSON.stringify(root.known)) {   // or the choice would jump back
                    root.known = found;
                }
            }
        }
    }

    // With no VPN and no block nothing is asked again until something changes: a connection, or the
    // service that watches the VPN and the block, which has a folder in /run while it is needed.
    PlasmaNM.NetworkStatus {
        id: network
        onActiveConnectionsChanged: soon.restart()
    }
    FolderListModel {
        id: services
        readonly property bool watched: count > 0 && indexOf("file:///run/valcon-privacy") >= 0
        folder: "file:///run"
        showFiles: false
        onWatchedChanged: soon.restart()
    }
    // A VPN from a terminal is no connection for Plasma, but NetworkManager notes each new device here.
    FolderListModel {
        folder: "file:///run/NetworkManager/devices"
        showDirs: false
        onCountChanged: {
            soon.restart();
            later.restart();
        }
    }
    Timer {
        id: news
        interval: 8000
    }
    Timer {
        id: soon
        interval: 700
        onTriggered: root.refresh()
    }
    Timer {   // some get their address a few seconds after the device is there
        id: later
        interval: 6000
        onTriggered: root.refresh()
    }
    Timer {
        interval: root.expanded ? 3000 : 10000
        repeat: true
        running: root.expanded || services.watched || root.now.state !== "off" || root.address !== ""
        onTriggered: root.refresh()
    }

    compactRepresentation: MouseArea {
        id: button

        readonly property int size: Math.min(Kirigami.Units.iconSizes.smallMedium, root.upright ? width : height)
        readonly property int side: Kirigami.Units.iconSizes.smallMedium + Kirigami.Units.smallSpacing * 2
        readonly property bool wordy: !root.upright && root.address !== "" && root.address.length < 16   // no room for IPv6
        property bool wasOpen: false

        Accessible.name: root.toolTipMainText
        Accessible.role: Accessible.Button
        Accessible.onPressAction: root.toggle()
        activeFocusOnTab: true
        Keys.onReturnPressed: root.toggle()
        Keys.onEnterPressed: root.toggle()
        Keys.onSpacePressed: root.toggle()
        hoverEnabled: true
        Layout.minimumWidth: root.upright ? -1 : side + (wordy ? room.width + Kirigami.Units.smallSpacing * 2 : 0)
        Layout.minimumHeight: root.upright ? side : -1
        onPressed: wasOpen = root.expanded
        onClicked: {
            root.byKeys = false;
            root.expanded = !wasOpen;
        }

        Rectangle {
            anchors.centerIn: parent
            width: button.wordy ? parent.width : Math.min(parent.width, parent.height, 34)
            height: Math.min(parent.height, 34)
            radius: 10
            color: Qt.alpha(Kirigami.Theme.textColor, root.expanded ? 0.12 : button.containsMouse || button.activeFocus ? 0.08 : 0)
            border { width: button.activeFocus ? 2 : 0; color: Kirigami.Theme.highlightColor }
        }
        Kirigami.Icon {
            anchors.verticalCenter: parent.verticalCenter
            x: ((button.wordy ? button.side : button.width) - width) / 2
            width: button.size
            height: width
            source: root.symbol
            isMask: true
            color: root.ink
        }
        // What a tester types all day: a click copies it.
        MouseArea {
            visible: button.wordy
            anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
            width: room.width + Kirigami.Units.smallSpacing * 2
            cursorShape: Qt.PointingHandCursor
            Accessible.name: `Copy your address in the VPN, ${root.address}`
            Accessible.role: Accessible.Button
            Accessible.onPressAction: root.copyAddress()
            onClicked: root.copyAddress()
            TextMetrics {
                id: room   // so that the bar keeps its place when this says "Copied"
                font: own.font
                text: root.address
            }
            Text {
                id: own
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: root.copied ? "Copied" : root.address
                color: Kirigami.Theme.textColor
                font: Kirigami.Theme.smallFont
            }
        }
    }

    fullRepresentation: Panel { hub: root }
}
