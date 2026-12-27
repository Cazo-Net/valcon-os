import QtQuick
import org.kde.kirigami as Kirigami
import com.cazonet.valcon as Valcon

// One line of the Start menu's first page that leads somewhere: a line icon and a name.
MouseArea {
    id: link

    property string text
    property string line
    property bool leads            // to another page: with an arrow at its end
    property var action
    readonly property bool isEntry: true
    readonly property bool chosen: sheet.current === link

    function start() {
        action();
    }

    height: Math.max(42, Math.ceil(sheet.size * 2.6))
    hoverEnabled: true
    onContainsMouseChanged: if (containsMouse && sheet.pointing) sheet.current = link
    onPositionChanged: if (sheet.pointing) sheet.current = link
    onClicked: start()
    Accessible.role: Accessible.MenuItem
    Accessible.name: text
    Accessible.onPressAction: start()

    Rectangle {
        anchors { fill: parent; topMargin: 1; bottomMargin: 1 }
        radius: 10
        color: Qt.alpha(Kirigami.Theme.textColor, link.chosen ? 0.1 : 0)
    }
    Valcon.LineIcon {
        id: icon
        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
        width: 20
        height: 20
        line: link.line
        color: Kirigami.Theme.textColor
    }
    Text {
        anchors { left: icon.right; leftMargin: 14; right: arrow.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: link.text
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignLeft
        elide: Text.ElideRight
        color: Kirigami.Theme.textColor
        renderType: Text.NativeRendering
        font { family: Kirigami.Theme.defaultFont.family; pointSize: sheet.size * 1.04; weight: Font.Medium }
    }
    Valcon.LineIcon {
        id: arrow
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        width: 18
        height: 18
        visible: link.leads
        line: sheet.mirrored ? "chevron-left" : "chevron-right"
        color: Kirigami.Theme.textColor
    }
}
