import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PC3
import com.cazonet.valcon as Valcon
import com.cazonet.valcon.system as System

// What the search found, the best result first.
ListView {
    id: list

    readonly property var found: launcher.runnerModel.count > 0 ? launcher.runnerModel.modelForRow(0) : null
    property bool complete     // the search for the current text is done
    property bool chosen       // the user picked a result, so a later one does not take its place
    // Without any result KDE offers to search the web. Enter alone must not send the words there,
    // unless they begin with the name of a search engine, such as "gg:".
    property bool web          // the first result searches the web
    readonly property bool offered: count > 0 && web && !/^\S+:/.test(launcher.runnerModel.query)

    readonly property var asking: ({"valcon-settings.desktop": "", "valcon-store.desktop": "--find="})     // how they are told what to look for
    // Words that mean the store itself, and no app in it
    readonly property var itself: ["install", "uninstall", "remove", "program", "add or remove programs", "apps", "shop", "software", "package", "update", "flathub", "flatpak", "debian"]

    function move(step) {
        sheet.pointing = false;
        choose(currentIndex + step);
    }
    function choose(index) {
        chosen = true;
        currentIndex = Math.max(0, Math.min(index, count - 1));
    }
    function start() {
        const row = chosen ? currentIndex : offered ? -1 : 0;
        // Settings and the store found by one of their keywords go straight to what was typed. "Uninstall" is no app to look for,
        // and neither is "unins", which finds the store as well.
        const words = launcher.runnerModel.query.trim().toLowerCase();
        const asked = row >= 0 && currentItem ? asking[currentItem.app] : undefined;
        const own = /install|remove|program/.test(words) || asked && itself.some(word => word.startsWith(words));
        if (asked !== undefined && !own && !currentItem.Accessible.name.toLowerCase().includes(words)) {
            System.Shell.start(currentItem.app.replace(".desktop", ""), [asked + words]);
            launcher.close();
            return;
        }
        // A few results, such as the examples of the help, only change what is typed.
        if (row >= 0 && row < count && model.trigger(row, "", null)) {
            launcher.close();
        }
    }
    // Enter can come before the search is done. The best result then starts once it is known.
    function accept() {
        complete || chosen ? start() : early.restart();
    }
    function selectBest() {
        if (!chosen) {
            currentIndex = offered ? -1 : 0;
        }
    }

    Timer {
        id: early
        interval: 500
        onTriggered: list.start()
    }
    Connections {
        target: launcher.runnerModel
        function onQueryChanged() {
            early.stop();
            list.complete = list.chosen = sheet.pointing = false;
            list.selectBest();
        }
        function onQueryFinished() {
            list.complete = true;
            list.selectBest();
            if (early.running) {
                early.stop();
                list.start();
            }
        }
    }

    clip: true
    model: visible ? found : null
    boundsBehavior: Flickable.StopAtBounds
    highlightMoveDuration: 0
    onCurrentIndexChanged: Qt.callLater(selectBest)
    onCountChanged: Qt.callLater(selectBest)
    onOfferedChanged: Qt.callLater(selectBest)
    // A screen reader says which result Enter opens, once the typing pauses. The focus stays in the search.
    property string named: currentItem?.Accessible.name ?? ""
    onNamedChanged: named ? tell.restart() : tell.stop()
    Timer {
        id: tell
        interval: 400
        onTriggered: if (list.Window.window?.visible) search.Accessible.announce(list.named)     // not also the one of Meta+Space
    }
    PC3.ScrollBar.vertical: PC3.ScrollBar { id: bar }

    header: Item {
        visible: list.offered && list.count > 0
        width: list.width
        height: visible ? hint.height + 24 : 0
        Text {
            id: hint
            width: parent.width
            leftPadding: 14
            rightPadding: 14
            horizontalAlignment: Text.AlignLeft
            text: i18n("Nothing found on this computer. Press ↓ and Enter to search the web.")
            elide: Text.ElideRight
            color: Kirigami.Theme.disabledTextColor
            renderType: Text.NativeRendering
            font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size }
        }
    }
    delegate: MouseArea {
        id: result
        required property int index
        required property var model
        readonly property bool web: index === 0 && model.group === System.Shell.webSearch
        onWebChanged: if (index === 0) list.web = web
        onIndexChanged: if (index === 0) list.web = web
        Component.onCompleted: if (index === 0) list.web = web
        readonly property string app: String(model.favoriteId ?? "").replace(/^applications:/, "")
        readonly property bool current: ListView.isCurrentItem
        readonly property color ink: Kirigami.Theme.textColor

        // Beside the scroll bar, not below it
        x: sheet.mirrored ? list.width - width : 0
        width: list.width - (bar.visible ? bar.width : 0)
        height: Math.max(54, sheet.size * 4.9)
        hoverEnabled: true
        onContainsMouseChanged: if (containsMouse && sheet.pointing) list.choose(index)
        onPositionChanged: if (sheet.pointing) list.choose(index)
        onClicked: {
            list.choose(index);
            list.start();
        }
        Accessible.role: Accessible.MenuItem
        Accessible.name: model.display ?? ""
        Accessible.onPressAction: {
            list.choose(index);
            list.start();
        }

        Loader {
            anchors { fill: parent; margins: 1 }
            active: result.current
            sourceComponent: Rectangle { radius: 10; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }
        }
        Valcon.LineIcon {
            id: icon
            anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
            width: 28
            height: 28
            line: list.offered ? "world" : Valcon.Apps.line(result.app)
            picture: result.model.decoration
            color: result.ink
        }
        Column {
            anchors { left: icon.right; leftMargin: 16; right: kind.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignLeft
                text: result.model.display ?? ""
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: result.ink
                renderType: Text.NativeRendering
                font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size * 1.23; weight: result.current ? Font.DemiBold : Font.Normal }
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignLeft
                visible: text.length > 0
                text: result.model.description ?? ""
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                color: Qt.alpha(result.ink, 0.75)
                renderType: Text.NativeRendering
                font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size }
            }
        }
        Text {
            id: kind
            anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
            text: list.offered ? i18n("Web") : result.model.group ?? ""
            textFormat: Text.PlainText
            color: Qt.alpha(result.ink, 0.75)
            renderType: Text.NativeRendering
            font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size }
        }
    }

    Text {
        anchors.centerIn: parent
        visible: list.visible && list.complete && list.count === 0
        text: i18n("Nothing found")
        color: Kirigami.Theme.disabledTextColor
        renderType: Text.NativeRendering
        font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size * 1.23 }
    }
}
