// The power button at the end of the bar. Plasma's own draws a larger icon than its neighbours have.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.sessions as Sessions
import com.cazonet.valcon as Valcon
import com.cazonet.valcon.system as System

PlasmoidItem {
    id: power

    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical

    Sessions.SessionManagement { id: session }
    Plasmoid.constraintHints: Plasmoid.CanFillArea

    preferredRepresentation: fullRepresentation
    fullRepresentation: MouseArea {
        id: button
        readonly property int room: 42      // with a margin to the end of the bar
        Layout.minimumWidth: power.vertical ? -1 : room
        Layout.maximumWidth: power.vertical ? Infinity : room
        Layout.minimumHeight: power.vertical ? room : -1
        Layout.maximumHeight: power.vertical ? room : Infinity
        hoverEnabled: true
        activeFocusOnTab: true
        Accessible.name: tip.mainText
        Accessible.role: Accessible.Button
        Accessible.onPressAction: clicked(null)
        Keys.onReturnPressed: clicked(null)
        Keys.onEnterPressed: clicked(null)
        Keys.onSpacePressed: clicked(null)
        onClicked: session.requestLogoutPrompt()

        System.Room { id: piece }
        Binding {
            target: Plasmoid
            property: "status"
            value: piece.called ? PlasmaCore.Types.NeedsAttentionStatus : PlasmaCore.Types.ActiveStatus
        }
        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height, 34)
            height: width
            radius: 9
            color: Qt.alpha(Kirigami.Theme.textColor, button.containsMouse || button.activeFocus ? 0.08 : 0)
            border { width: button.activeFocus ? 2 : 0; color: Kirigami.Theme.highlightColor }
        }
        Valcon.LineIcon {
            anchors.centerIn: parent
            width: 20
            height: 20
            line: "power"
            color: Kirigami.Theme.textColor
        }
        PlasmaCore.ToolTipArea {
            id: tip
            anchors.fill: parent
            mainText: i18n("Shut down…")
            subText: i18n("Restart and log out are there too")
        }
    }
}
