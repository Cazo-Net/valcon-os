/*
    What Valcon shows before it shuts down, restarts or logs out: the picture of the startup, with the
    choices where the login screen has its strip.
    Everything that is not drawn here follows Plasma's logout screen, by Aleix Pol Gonzalez.

    SPDX-License-Identifier: GPL-3.0-only
*/
import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.sessions
import com.cazonet.valcon as Valcon
import "countdown.js" as Countdown

Item {
    id: root
    LoggingCategory { id: motionLog; name: "valcon.motion"; defaultLogLevel: LoggingCategory.Warning }
    onVisibleChanged: console.debug(motionLog, "logout visible", visible)
    Component.onCompleted: console.debug(motionLog, "logout ready", width, height)
    width: screenGeometry.width
    height: screenGeometry.height

    // Plasma acts on these.
    signal logoutRequested
    signal haltRequested
    signal haltUpdateRequested
    signal suspendRequested(int spdMethod)
    signal rebootRequested
    signal rebootRequested2(int opt)
    signal rebootUpdateRequested
    signal cancelRequested
    signal lockScreenRequested
    signal cancelSoftwareUpdateRequested

    readonly property string domain: "plasma_lookandfeel_org.kde.lookandfeel"
    readonly property bool all: sdtype === ShutdownType.ShutdownTypeDefault
    readonly property bool restarts: sdtype === ShutdownType.ShutdownTypeReboot
    readonly property bool leaves: sdtype === ShutdownType.ShutdownTypeNone
    readonly property bool halts: !all && !restarts && !leaves
    readonly property color ink: "@INK@"  // on black in every theme, like the startup
    readonly property color accent: Kirigami.Theme.highlightColor
    readonly property Item wanted: restarts ? restart : leaves ? logout : halt
    property int seconds: 30

    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Window
    LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    SessionsModel {
        id: sessions
        includeUnusedSessions: false
    }
    Controls.Action {
        shortcut: "Escape"
        onTriggered: root.cancelRequested()
    }
    Timer {
        // Someone who asked for one thing gets it after a while. Choosing something else stops that.
        id: countdown
        interval: 1000
        repeat: true
        running: !root.all
        onTriggered: {
            if (--root.seconds > 0) {
                return;
            }
            stop();
            root.wanted.click();
        }
        Component.onCompleted: Countdown.timers.push(countdown)
    }

    component Choice: Controls.AbstractButton {
        id: choice
        property string line
        readonly property bool chosen: activeFocus || hovered
        readonly property color sign: chosen ? Kirigami.Theme.highlightedTextColor : root.ink
        Layout.preferredWidth: Math.max(128, label.implicitWidth + 32)
        Layout.preferredHeight: 92
        hoverEnabled: true
        Accessible.name: label.text
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        Keys.onLeftPressed: step(LayoutMirroring.enabled)
        Keys.onRightPressed: step(!LayoutMirroring.enabled)
        onHoveredChanged: {
            if (hovered) {
                forceActiveFocus();
            }
        }
        onActiveFocusChanged: {
            if (activeFocus && choice !== root.wanted) {
                Countdown.stop();
            }
        }
        function step(forward) {
            nextItemInFocusChain(forward).forceActiveFocus(Qt.TabFocusReason);
        }
        background: Item {
            Rectangle {
                anchors.fill: parent
                radius: 12
                visible: choice.chosen
                color: choice.down ? Qt.darker(root.accent, 1.2) : root.accent
            }
        }
        contentItem: Item {
            Valcon.LineIcon {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 18 }
                width: 26
                height: 26
                line: choice.line
                color: choice.sign
            }
            Text {
                id: label
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 15 }
                text: choice.Kirigami.MnemonicData.richTextLabel
                textFormat: Text.StyledText
                color: choice.sign
                font { family: Kirigami.Theme.defaultFont.family; pixelSize: 15; weight: Font.Medium }
            }
        }
        Kirigami.MnemonicData.enabled: enabled && visible
        Kirigami.MnemonicData.controlType: Kirigami.MnemonicData.SecondaryControl
        Kirigami.MnemonicData.label: text
        Shortcut {
            sequence: choice.Kirigami.MnemonicData.sequence
            onActivated: choice.click()
        }
    }

    Rectangle {
        anchors.fill: parent
        color: "black"
    }
    MouseArea {
        anchors.fill: parent
        onClicked: root.cancelRequested()
    }

    // The loading screen's picture at its place. The pictures keep their size, whatever scale the
    // desktop has.
    Item {
        anchors.centerIn: parent
        width: @WIDTH@
        height: @HEIGHT@
        scale: 1 / Screen.devicePixelRatio
        Image { x: @MARK_X@; y: @MARK_Y@; source: "../splash/images/still.png" }
    }

    Valcon.Card {
        id: strip
        // Keep the desktop covered from the first frame. Fade just the controls.
        opacity: 0
        NumberAnimation on opacity { to: 1; duration: 180; easing.type: Easing.OutCubic }
        x: (root.width - width) / 2
        y: Math.min(root.height / 2 + 145 / Screen.devicePixelRatio - 46, root.height - 190)
        width: choices.implicitWidth + 12
        height: choices.implicitHeight + 12
        radius: 18
        base: "@SHEET@"
        ink: root.ink
        // The space between the buttons does not close the screen.
        MouseArea { anchors.fill: parent }

        RowLayout {
            id: choices
            x: 6
            y: 6
            spacing: 0
            Choice {
                visible: root.all && spdMethods.SuspendState
                line: "moon"
                text: i18ndc(root.domain, "Suspend to RAM", "Slee&p")
                onClicked: root.suspendRequested(2)
            }
            Choice {
                visible: root.all && spdMethods.HibernateState
                line: "snowflake"
                text: i18nd(root.domain, "&Hibernate")
                onClicked: root.suspendRequested(4)
            }
            Choice {
                id: restart
                visible: maysd && (root.all || root.restarts)
                focus: root.wanted === restart
                line: "refresh"
                text: softwareUpdatePending ? i18ndc(root.domain, "@action:button Keep short", "Install Updates and Restart") : i18nd(root.domain, "&Restart")
                onClicked: softwareUpdatePending ? root.rebootUpdateRequested() : root.rebootRequested()
            }
            Choice {
                visible: restart.visible && softwareUpdatePending
                line: "refresh"
                text: i18nd(root.domain, "&Restart")
                onClicked: root.rebootRequested()
            }
            Choice {
                id: halt
                visible: maysd && (root.all || root.halts)
                focus: root.wanted === halt
                line: "power"
                text: softwareUpdatePending ? i18ndc(root.domain, "@action:button Keep short", "Install Updates and Shut Down") : i18nd(root.domain, "&Shut Down")
                onClicked: softwareUpdatePending ? root.haltUpdateRequested() : root.haltRequested()
            }
            Choice {
                visible: halt.visible && softwareUpdatePending
                line: "power"
                text: i18nd(root.domain, "&Shut Down")
                onClicked: root.haltRequested()
            }
            Choice {
                id: logout
                visible: canLogout && (root.all || root.leaves)
                focus: root.wanted === logout
                line: "logout"
                text: i18nd(root.domain, "&Log Out")
                onClicked: root.logoutRequested()
            }
            Choice {
                line: "x"
                text: i18nd(root.domain, "&Cancel")
                onClicked: root.cancelRequested()
            }
        }
    }
    ColumnLayout {
        anchors { top: strip.bottom; topMargin: 18; horizontalCenter: parent.horizontalCenter }
        spacing: 8
        Line {
            font.pixelSize: 20
            visible: countdown.running
            text: root.restarts
                ? softwareUpdatePending
                    ? i18ndp(root.domain, "Installing software updates and restarting in 1 second", "Installing software updates and restarting in %1 seconds", root.seconds)
                    : i18ndp(root.domain, "Restarting in 1 second", "Restarting in %1 seconds", root.seconds)
                : root.leaves
                    ? i18ndp(root.domain, "Logging out in 1 second", "Logging out in %1 seconds", root.seconds)
                : softwareUpdatePending
                    ? i18ndp(root.domain, "Installing software updates and shutting down in 1 second", "Installing software updates and shutting down in %1 seconds", root.seconds)
                    : i18ndp(root.domain, "Shutting down in 1 second", "Shutting down in %1 seconds", root.seconds)
        }
        Line {
            visible: sessions.count > 1 && !root.leaves
            text: i18ndp(root.domain, "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.",
                         "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.", sessions.count - 1)
        }
        Line {
            visible: rebootToFirmwareSetup
            text: i18nd(root.domain, "When restarted, the computer will enter the firmware setup screen.")
        }
        Line {
            visible: rebootToBootLoaderMenu
            text: i18nd(root.domain, "When restarted, the computer will enter the boot loader menu.")
        }
    }

    component Line: Text {
        Layout.alignment: Qt.AlignHCenter
        Layout.fillWidth: true
        Layout.maximumWidth: 560
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.ink
        font { family: Kirigami.Theme.defaultFont.family; pixelSize: 15 }
    }
}
