// Valcon launcher: the falcon at the start of the bar. It opens the Start menu
// beside the bar, see Sheet.qml. The models for applications and search are Plasma's own.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.kicker as Kicker
import com.cazonet.valcon as Valcon
import com.cazonet.valcon.system as System

PlasmoidItem {
    id: launcher

    // The menu is made in advance, so that it opens at once, also the first time. It takes as long as
    // the rest of the bars, so it waits until they have been drawn and idle for a second.
    Connections {
        target: launcher.Window.window
        enabled: !content.active
        function onFrameSwapped() { prepare.running = true; }
    }
    System.Clock {
        id: prepare

        property double last: 0
        property int onTime: 0

        interval: 200
        onTimeout: {
            const now = Date.now();
            onTime = now - last < 300 ? onTime + 1 : 0;   // late when the bars are at work
            last = now;
            if (onTime === 5) {
                stop();
                content.active = true;
                look.active = true;
                // Bars without Valcon's list of applications, or with the falcon at the top, are from an older home folder.
                if (!System.Shell.kept || Plasmoid.location === PlasmaCore.Types.TopEdge) System.Shell.renew();
            }
        }
    }

    property string query
    readonly property alias rootModel: rootModel
    readonly property alias runnerModel: runnerModel
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property rect screen: Plasmoid.containment.screenGeometry

    function open() {
        content.active = true;
        window.visible = true;
        window.requestActivate();
    }
    function close() {
        window.visible = false;
        finder.visible = false;
    }

    // Meta+Space: only the search, in the middle of the display.
    Component.onCompleted: System.Shell.listenForSearch(i18n("Search for anything"))
    Connections {
        target: System.Shell
        function onSearchAsked(screen) {
            if (finder.visible) {
                launcher.close();
                return;
            }
            window.visible = false;
            look.active = true;
            finder.place = screen;
            finder.x = Math.round(screen.x + (screen.width - look.width) / 2);
            finder.y = Math.round(screen.y + screen.height * 0.18);
            finder.visible = true;
            finder.requestActivate();
        }
    }

    Kicker.RootModel {
        id: rootModel
        autoPopulate: false
        appletInterface: launcher
        appNameFormat: 0
        flat: true
        sorted: false     // the groups keep the order of the menu file
        showSeparators: false
        showTopLevelItems: true
        showAllApps: true
        showAllAppsCategorized: false
        showRecentApps: false
        showRecentDocs: false
        showPowerSession: false
        showFavoritesPlaceholder: false
        Component.onCompleted: refresh()
    }
    Kicker.RunnerModel {
        id: runnerModel
        appletInterface: launcher
        mergeResults: true
        query: launcher.query
        onRequestUpdateQuery: text => launcher.query = text
    }
    Kicker.ProcessRunner {
        id: processRunner
    }

    Recolor {}

    // A hidden bar comes out while the sheet is open, also when the Windows key opened it.
    Plasmoid.status: window.visible ? PlasmaCore.Types.NeedsAttentionStatus : PlasmaCore.Types.PassiveStatus
    Plasmoid.icon: "valcon"
    Plasmoid.constraintHints: Plasmoid.CanFillArea
    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: i18n("Edit the applications…")
            icon.name: "kmenuedit"
            visible: Plasmoid.immutability !== PlasmaCore.Types.SystemImmutable
            onTriggered: processRunner.runMenuEditor()
        }
    ]
    Connections {
        target: Plasmoid
        function onActivated() {     // the Windows key
            window.visible ? launcher.close() : launcher.open();
        }
    }

    preferredRepresentation: fullRepresentation
    fullRepresentation: MouseArea {
        id: compact
        property bool wasOpen

        // The home screen marks the place where the bar hides.
        Binding {
            target: System.Shell
            property: "hiddenBar"
            value: compact.Window.window?.visibilityMode === 1 ? Plasmoid.location : 0     // 1: AutoHide. In the others the bar is there on an empty desktop.
        }
        Binding {
            target: System.Shell
            property: "barScreen"
            value: Plasmoid.containment.screen
        }

        readonly property int room: Math.max(48, Math.min(64, launcher.vertical ? width : height))
        Layout.minimumHeight: launcher.vertical ? room : -1
        Layout.maximumHeight: launcher.vertical ? room : Infinity
        Layout.minimumWidth: launcher.vertical ? -1 : room
        Layout.maximumWidth: launcher.vertical ? Infinity : room
        hoverEnabled: true
        activeFocusOnTab: true
        Accessible.name: Plasmoid.title
        Accessible.role: Accessible.Button
        Accessible.onPressAction: launcher.open()
        Keys.onReturnPressed: launcher.open()
        Keys.onEnterPressed: launcher.open()
        Keys.onSpacePressed: launcher.open()
        // The press itself takes the focus from an open sheet and closes it.
        onPressed: wasOpen = window.visible || window.closedAt > Date.now() - 200
        onClicked: if (!wasOpen) launcher.open()
        Component.onCompleted: window.visualParent = compact

        readonly property bool lit: containsMouse || activeFocus || window.visible

        Rectangle {
            anchors { fill: parent; margins: 5 }
            radius: 10
            color: Qt.alpha(Kirigami.Theme.textColor, window.visible ? 0.12 : compact.lit ? 0.07 : 0)
            border { width: compact.activeFocus && !window.visible ? 2 : 0; color: Kirigami.Theme.highlightColor }
        }
        Valcon.LineIcon {
            anchors.centerIn: parent
            width: Math.min(38, Math.round(Math.min(parent.width, parent.height) * 0.62))
            height: width
            line: "falcon"
            color: System.Shell.mark
        }
        PlasmaCore.ToolTipArea {
            anchors.fill: parent
            active: !window.visible   // it would cover the open menu
            mainText: i18n("Start")
            subText: i18n("Also opens with the Windows key")
        }
    }

    PlasmaCore.Dialog {
        id: finder
        property rect place: launcher.screen
        flags: Qt.WindowStaysOnTopHint
        location: PlasmaCore.Types.Floating
        backgroundHints: PlasmaCore.Dialog.NoBackground
        hideOnWindowDeactivate: true
        onVisibleChanged: visible ? look.item.appear() : launcher.query = ""
        mainItem: Loader {
            id: look
            active: false
            width: Math.min(720, finder.place.width - 40)
            height: Math.min(item?.high ?? 480, Math.round(finder.place.height * 0.8))
            sourceComponent: Finder {}
        }
    }

    PlasmaCore.Dialog {
        id: window
        property double closedAt
        flags: Qt.WindowStaysOnTopHint
        location: Plasmoid.location
        backgroundHints: PlasmaCore.Dialog.NoBackground
        hideOnWindowDeactivate: true
        onVisibleChanged: {
            if (visible) {
                content.item.appear();
            } else {
                closedAt = Date.now();
                launcher.query = "";
            }
        }
        mainItem: Loader {
            id: content
            active: false
            width: Math.min(724, launcher.screen.width - (launcher.vertical ? launcher.width : 0))
            height: Math.min(launcher.screen.height - (launcher.vertical ? 0 : launcher.height), item?.high ?? 560)
            sourceComponent: Sheet {}
        }
    }
}
