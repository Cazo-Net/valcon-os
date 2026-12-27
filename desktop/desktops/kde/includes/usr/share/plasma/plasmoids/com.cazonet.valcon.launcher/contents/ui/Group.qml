import QtQuick
import org.kde.kirigami as Kirigami
import com.cazonet.valcon as Valcon

// One group of applications at the side of the Start menu.
MouseArea {
    id: group

    property string text
    property string line
    property int number            // -1: the pinned applications, 0: all, from 1 on a group of the menu file
    readonly property bool isEntry: true
    readonly property bool isGroup: true
    readonly property bool open: sheet.group === number
    readonly property bool chosen: sheet.current === group

    function start() {
        sheet.group = number;
    }

    height: 36
    hoverEnabled: true
    onClicked: {
        sheet.current = null;
        start();
    }
    Accessible.role: Accessible.PageTab
    Accessible.name: text
    Accessible.selected: open
    Accessible.onPressAction: start()

    Rectangle {
        anchors { fill: parent; topMargin: 1; bottomMargin: 1 }
        radius: 10
        color: group.open ? Qt.alpha(Kirigami.Theme.highlightColor, 0.15) : Qt.alpha(Kirigami.Theme.textColor, group.containsMouse ? 0.06 : 0)
        border { width: group.chosen ? 1 : 0; color: Qt.alpha(Kirigami.Theme.highlightColor, 0.6) }
    }
    Valcon.LineIcon {
        id: icon
        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
        width: 18
        height: 18
        line: group.line
        color: label.color
    }
    Text {
        id: label
        anchors { left: icon.right; leftMargin: 11; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: group.text
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignLeft     // also for a name in another script
        elide: Text.ElideRight
        color: group.open ? Kirigami.Theme.highlightColor : Kirigami.Theme.textColor
        renderType: Text.NativeRendering
        font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size * 1.04; weight: group.open ? Font.DemiBold : Font.Medium }
    }
}
