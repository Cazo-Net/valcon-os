import QtQuick
import org.kde.kirigami as Kirigami
import com.cazonet.valcon.system as System

// One entry of the bar: an icon. The active one stands on a lighter ground, and a mark shows an open window.
MouseArea {
    id: entry

    property string name
    property alias picture: icon.picture
    property bool active
    property bool open       // has a window
    property bool calling    // a window wants attention
    property int edge: Qt.LeftEdge     // the edge of the screen where the bar is
    readonly property bool upright: edge === Qt.LeftEdge || edge === Qt.RightEdge

    signal chosen()
    signal another()         // the middle button
    signal menuAsked()

    implicitWidth: 60
    implicitHeight: 54
    hoverEnabled: true
    activeFocusOnTab: true
    acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
    onPressed: mouse => {
        if (mouse.button === Qt.RightButton) {
            menuAsked();
        }
    }
    onClicked: mouse => {
        if (mouse.button === Qt.LeftButton) {
            chosen();
        } else if (mouse.button === Qt.MiddleButton) {
            another();
        }
    }
    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.onPressAction: chosen()
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            entry.chosen();
        } else if (event.key === Qt.Key_Menu) {
            entry.menuAsked();
        }
    }

    Rectangle {
        // Among many entries it gets as narrow as they are, but not a tall strip.
        readonly property int inset: Math.min(parent.width, parent.height) < 50 ? 2 : 5
        anchors.centerIn: parent
        width: Math.min(parent.width - 2 * inset, parent.height - 2 * inset + 8)
        height: Math.min(parent.height - 2 * inset, parent.width - 2 * inset + 8)
        radius: 10
        color: Qt.alpha(Kirigami.Theme.textColor, entry.active ? 0.12 : entry.containsMouse || entry.activeFocus ? 0.07 : 0)
        border { width: entry.activeFocus ? 2 : 0; color: Kirigami.Theme.highlightColor }     // only the keyboard gets here
    }
    Rectangle {
        visible: entry.open || entry.active
        radius: 1.5
        x: entry.edge === Qt.RightEdge ? parent.width - width : entry.upright ? 0 : Math.round((parent.width - width) / 2)
        y: entry.edge === Qt.BottomEdge ? parent.height - height : entry.upright ? Math.round((parent.height - height) / 2) : 0
        width: entry.upright ? 3 : 18
        height: entry.upright ? 18 : 3
        color: entry.active || entry.calling ? System.Shell.mark : Qt.alpha(Kirigami.Theme.textColor, 0.4)
    }
    LineIcon {
        id: icon
        width: Math.round(Math.min(entry.width, entry.height) * 0.8 / 2) * 2
        height: width
        anchors.centerIn: parent
    }
}
