/*
    The lock screen of Valcon: the home screen's clock over the wallpaper, and the login screen's strip.
    How it talks to the authenticator follows Plasma's lock screen, by Aleix Pol Gonzalez,
    David Edmundson and others.

    SPDX-License-Identifier: GPL-3.0-only
*/
import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import org.kde.breeze.components as Breeze
import org.kde.kirigami as Kirigami
import org.kde.kscreenlocker as ScreenLocker
import org.kde.plasma.private.keyboardindicator as KeyboardIndicator
import org.kde.plasma.private.sessions
import org.kde.plasma.workspace.components as Workspace
import org.kde.plasma.workspace.keyboardlayout as Keyboards
import com.cazonet.valcon as Valcon

MouseArea {
    id: root

    // Set and called by kscreenlocker.
    property bool viewVisible
    property bool suspendToRamSupported
    property bool suspendToDiskSupported
    signal suspendToRam
    signal suspendToDisk

    // At rest there is only the wallpaper and the clock. The strip comes when someone is there.
    property bool awake
    property bool moved
    property string message
    property bool failed
    // Authentication succeeded without a password, so a button is enough.
    property bool passwordless
    readonly property bool busy: password.text.length > 0 || passwordless || Keyboards.KWinVirtualKeyboard.visible

    // Sizes and margins of the home screen
    readonly property bool small: width < 1500 || height < 860
    readonly property int margin: small ? 48 : 94
    readonly property string font: Kirigami.Theme.defaultFont.family
    readonly property color panel: Kirigami.Theme.backgroundColor
    readonly property color ink: Kirigami.Theme.textColor
    readonly property color faint: Kirigami.ColorUtils.linearInterpolation(panel, ink, 0.65)
    readonly property color line: Kirigami.ColorUtils.linearInterpolation(panel, ink, 0.14)
    readonly property color accent: Kirigami.Theme.highlightColor

    LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true
    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Window

    hoverEnabled: true
    cursorShape: awake ? Qt.ArrowCursor : Qt.BlankCursor

    function wake() {
        awake = true;
        if (!busy) {
            rest.restart();
        }
    }
    function sleep() {
        awake = false;
        clear();
    }
    function clear() {
        password.clear();
        PasswordSync.password = "";
        password.forceActiveFocus();
    }
    function say(text, isError) {
        if (text) {
            message = text;
            failed = isError;
            forget.restart();
        }
    }
    function unlock() {
        if (awake && !pause.running) {
            authenticator.respond(password.text);
        }
    }

    onAwakeChanged: authenticator.startAuthenticating()
    onBusyChanged: {
        if (busy) {
            rest.stop();
            awake = true;
        } else {
            rest.restart();
        }
    }
    onPressed: wake()
    onPositionChanged: {
        // The first event only tells where the pointer is.
        if (moved) {
            wake();
        }
        moved = true;
    }

    Timer {
        id: rest
        interval: 10000
        onTriggered: root.sleep()
    }
    Timer {
        id: forget
        interval: 4000
        onTriggered: root.message = ""
    }
    Timer {
        // A missing fingerprint reader counts as present until the first question to it fails.
        id: readers
        interval: 1000
        onTriggered: hint.kinds = authenticator.authenticatorTypes
    }
    Timer {
        // Wait before the next attempt, as Plasma does.
        id: pause
        interval: 3000
        onTriggered: {
            root.clear();
            authenticator.startAuthenticating();
        }
    }

    Connections {
        target: authenticator
        function onFailed(kind) {
            if (kind !== 0) { // a fingerprint or a smartcard, not the password
                return;
            }
            root.say(i18nd("plasma_shell_org.kde.plasma.desktop", "Unlocking failed"), true);
            shake.restart();
            pause.restart();
        }
        function onSucceeded() {
            if (authenticator.hadPrompt) {
                Qt.quit();
            } else {
                root.passwordless = true;
                root.wake();
            }
        }
        function onAuthenticatorTypesChanged() {
            readers.restart();
        }
        function onInfoMessageChanged() {
            root.say(authenticator.infoMessage, false);
        }
        function onErrorMessageChanged() {
            root.say(authenticator.errorMessage, true);
        }
        function onPromptChanged() {
            root.say(authenticator.prompt, false);
        }
        function onPromptForSecretChanged() {
            password.forceActiveFocus();
        }
    }
    SessionManagement {
        id: session
        onAboutToSuspend: root.clear()
    }
    KeyboardIndicator.KeyState {
        id: capsLock
        key: Qt.Key_CapsLock
    }

    // A square button with a line icon.
    component SquareButton: Controls.AbstractButton {
        id: button
        property alias line: drawing.line
        implicitWidth: 44
        implicitHeight: 44
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        Accessible.name: text
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: 9
            color: Qt.alpha(root.ink, button.down ? 0.2 : button.hovered ? 0.12 : 0)
            border.width: button.visualFocus ? 2 : 0
            border.color: root.accent
        }
        contentItem: Item {
            Valcon.LineIcon {
                id: drawing
                anchors.centerIn: parent
                width: 22
                height: 22
                color: root.ink
            }
        }
        Controls.ToolTip {
            visible: button.hovered && button.text
            delay: 600
            padding: 8
            contentItem: Text {
                text: button.text
                color: root.ink
                font { family: root.font; pixelSize: 14 }
            }
            background: Rectangle {
                radius: 8
                color: root.panel
                border.color: root.line
            }
        }
    }

    // Text has to be readable on every wallpaper.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(root.panel, 0.5) }
            GradientStop { position: 0.45; color: Qt.alpha(root.panel, 0) }
            GradientStop { position: 0.7; color: Qt.alpha(root.panel, 0) }
            GradientStop { position: 1; color: Qt.alpha(root.panel, 0.6) }
        }
    }
    Rectangle {
        anchors.fill: parent
        color: Qt.alpha(root.panel, 0.35)
        opacity: root.awake ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    }

    Column {
        id: clock
        property date now: new Date()
        visible: config.alwaysShowClock || root.awake
        x: root.LayoutMirroring.enabled ? root.width - width - root.margin : root.margin
        y: root.small ? 54 : 88
        spacing: root.small ? 18 : 28
        Timer {
            interval: 1000; running: clock.visible; repeat: true
            onTriggered: clock.now = new Date()
        }
        // As high as the digits, without the font's space above and below them
        Item {
            x: root.LayoutMirroring.enabled ? clock.width - width : 0
            width: digits.width
            height: digits.font.pixelSize * 0.693
            Text {
                id: digits
                y: -font.pixelSize * 0.442
                text: Qt.formatTime(clock.now, /[aA]/.test(Qt.locale().timeFormat(Locale.ShortFormat)) ? "h:mm ap" : "HH:mm").split(" ")[0]
                color: Kirigami.ColorUtils.linearInterpolation(root.ink, "white", 0.6)
                font { family: "Hanken Valcon Clock"; pixelSize: root.small ? 110 : 150; letterSpacing: -2 }
            }
        }
        Text {
            // Under the start of the digits: a column does not mirror its children.
            x: root.LayoutMirroring.enabled ? clock.width - width : 0
            leftPadding: root.LayoutMirroring.enabled ? 0 : 6
            rightPadding: 6 - leftPadding
            text: clock.now.toLocaleDateString(Qt.locale(), "dddd d MMMM")
            color: root.ink
            font { family: root.font; pixelSize: root.small ? 19 : 21 }
        }
    }

    Item {
        id: strip
        property real slide: 0
        // Name, password and arrow stand in this order in every language.
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        readonly property real keyboardHeight: Keyboards.KWinVirtualKeyboard.visible ? Qt.inputMethod.keyboardRectangle.height : 0
        x: (root.width - width) / 2 + slide
        // At the login screen's height, and above the keyboard
        y: Math.min(root.height / 2 + 274, root.height - (keyboardHeight ? keyboardHeight + 96 : 140)) + (root.awake ? 0 : 24)
        width: Math.min(660, root.width - 48)
        height: 56
        opacity: root.awake ? 1 : 0
        // Not hidden: a key pressed while the screen rests must already reach the password.
        Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }

        SequentialAnimation {
            id: shake
            NumberAnimation { target: strip; property: "slide"; to: 10; duration: 50 }
            NumberAnimation { target: strip; property: "slide"; to: -8; duration: 80 }
            NumberAnimation { target: strip; property: "slide"; to: 0; duration: 80; easing.type: Easing.OutCubic }
        }

        Valcon.Card {
            anchors.fill: parent
            radius: 16
            edge: password.activeFocus && root.awake ? root.accent : over(0.2)
        }
        Item {
            id: person
            width: 232
            height: parent.height
            Valcon.LineIcon {
                x: 18
                anchors.verticalCenter: parent.verticalCenter
                width: 22
                height: 22
                visible: !picture.visible
                line: "user"
                color: root.faint
            }
            Image {
                id: picture
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                width: 30
                height: 30
                visible: status === Image.Ready
                source: kscreenlocker_userImage !== "" ? "file://" + kscreenlocker_userImage.split("/").map(encodeURIComponent).join("/") : ""
                sourceSize: Qt.size(60, 60)
                fillMode: Image.PreserveAspectCrop
            }
            Text {
                anchors { left: parent.left; leftMargin: 52; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: kscreenlocker_userName
                color: root.ink
                font { family: root.font; pixelSize: 17; weight: Font.Medium }
            }
        }
        Rectangle {
            x: person.width
            y: 15
            width: 1
            height: parent.height - 30
            color: root.line
        }
        Controls.TextField {
            id: password
            anchors { left: person.right; leftMargin: 1; right: enter.left }
            height: parent.height
            visible: !root.passwordless
            focus: true
            enabled: !pause.running
            leftPadding: 52
            rightPadding: 14
            verticalAlignment: TextInput.AlignVCenter
            text: PasswordSync.password
            onTextEdited: PasswordSync.password = text
            placeholderText: i18nd("plasma_shell_org.kde.plasma.desktop", "Password")
            echoMode: TextInput.Password
            passwordCharacter: "•"
            // No blinking while nobody is looking.
            cursorVisible: root.awake && activeFocus
            color: root.ink
            placeholderTextColor: root.faint
            selectionColor: root.accent
            selectedTextColor: Kirigami.Theme.highlightedTextColor
            font { family: root.font; pixelSize: 17 }
            background: Item {
                Valcon.LineIcon {
                    x: 18
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22
                    height: 22
                    line: "lock"
                    color: password.activeFocus ? root.accent : root.faint
                }
            }
            Keys.priority: Keys.BeforeItem
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Escape) {
                    // kscreenlocker switches the screen off.
                    root.sleep();
                } else if (!root.awake) {
                    // Return only brings the strip. Anything else is the start of the password.
                    event.accepted = event.key === Qt.Key_Return || event.key === Qt.Key_Enter;
                    root.wake();
                    return;
                }
                event.accepted = false;
            }
            onAccepted: root.unlock()
        }
        Controls.AbstractButton {
            id: enter
            anchors.right: parent.right
            width: 68
            height: parent.height
            hoverEnabled: true
            focusPolicy: Qt.TabFocus
            enabled: !pause.running
            text: i18nd("plasma_shell_org.kde.plasma.desktop", "Unlock")
            Accessible.name: text
            Keys.onReturnPressed: click()
            Keys.onEnterPressed: click()
            onClicked: root.passwordless ? Qt.quit() : root.unlock()
            background: Item {
                Valcon.Card {
                    anchors { fill: parent; margins: 6 }
                    radius: 11
                    base: enter.down ? Qt.darker(root.accent, 1.2) : enter.hovered || enter.visualFocus ? Qt.lighter(root.accent, 1.15) : root.accent
                    ink: "white"
                }
                Rectangle {      // a brighter button alone can't be told from the others
                    anchors { fill: parent; margins: 8 }
                    visible: enter.visualFocus
                    radius: 9
                    color: "transparent"
                    border { width: 2; color: Kirigami.Theme.highlightedTextColor }
                }
            }
            contentItem: Item {
                Valcon.LineIcon {
                    anchors.centerIn: parent
                    width: 24
                    height: 24
                    line: root.passwordless ? "lock-open" : "arrow-right"
                    color: Kirigami.Theme.highlightedTextColor
                    opacity: enter.enabled ? 1 : 0.4
                }
            }
        }
        Text {
            id: hint
            property int kinds
            anchors { top: parent.bottom; topMargin: 12; left: parent.left; right: parent.right }
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.message
                  || (capsLock.locked ? i18nd("plasma_shell_org.kde.plasma.desktop", "Caps Lock is on") : "")
                  || (kinds & ScreenLocker.Authenticator.Fingerprint
                      ? i18nd("plasma_shell_org.kde.plasma.desktop", "(or scan your fingerprint on the reader)") : "")
                  || (kinds & ScreenLocker.Authenticator.Smartcard
                      ? i18nd("plasma_shell_org.kde.plasma.desktop", "(or scan your smartcard)") : "")
            color: root.message && root.failed ? Kirigami.Theme.negativeTextColor : root.message ? root.ink : root.accent
            font { family: root.font; pixelSize: 15 }
        }
    }

    // What is playing, above the strip
    Loader {
        id: music
        anchors { horizontalCenter: strip.horizontalCenter; bottom: strip.top; bottomMargin: 16 }
        width: strip.width
        height: item?.implicitHeight ?? 0
        visible: item?.visible ?? false
        opacity: strip.opacity
        enabled: root.awake
        active: config.showMediaControls
        source: "MediaControls.qml"
        // MediaControls.qml stops this timer of Plasma's lock screen when it is used.
        readonly property Timer fadeoutTimer: rest
    }

    RowLayout {
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: root.margin - 12; bottomMargin: root.small ? 24 : 40 }
        spacing: 4
        opacity: strip.opacity
        enabled: root.awake
        SquareButton {
            visible: layouts.hasMultipleKeyboardLayouts
            implicitWidth: 64
            text: layouts.layoutNames.longName
            onClicked: layouts.keyboardLayout.switchToNextLayout()
            contentItem: Text {
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: (layouts.layoutNames.displayName || layouts.layoutNames.shortName).toUpperCase()
                textFormat: Text.PlainText
                color: root.ink
                font { family: root.font; pixelSize: 15; weight: Font.Medium }
            }
            Workspace.KeyboardLayoutSwitcher {
                id: layouts
                anchors.fill: parent
                acceptedButtons: Qt.NoButton
            }
        }
        SquareButton {
            visible: Keyboards.KWinVirtualKeyboard.available
            text: i18ndc("plasma_shell_org.kde.plasma.desktop", "Button to show/hide virtual keyboard", "Virtual Keyboard")
            line: "keyboard"
            onClicked: {
                password.forceActiveFocus();
                Keyboards.KWinVirtualKeyboard.enabled = true;
                Keyboards.KWinVirtualKeyboard.visible ? Qt.inputMethod.hide() : Qt.inputMethod.show();
            }
        }
        Breeze.Battery {}
    }
    RowLayout {
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: root.margin - 11; bottomMargin: root.small ? 24 : 40 }
        spacing: 4
        opacity: strip.opacity
        enabled: root.awake
        SquareButton {
            visible: session.canSwitchUser
            text: i18nd("plasma_shell_org.kde.plasma.desktop", "Switch &User").replace("&", "")
            line: "users"
            onClicked: session.switchUser()
        }
        SquareButton {
            visible: root.suspendToRamSupported
            text: i18nd("plasma_shell_org.kde.plasma.desktop", "Slee&p").replace("&", "")
            line: "moon"
            onClicked: root.suspendToRam()
        }
        SquareButton {
            visible: root.suspendToDiskSupported
            text: i18nd("plasma_shell_org.kde.plasma.desktop", "&Hibernate").replace("&", "")
            line: "snowflake"
            onClicked: root.suspendToDisk()
        }
    }

    Loader {
        active: root.viewVisible
        source: "LockOsd.qml"
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 24 }
    }

    opacity: 0
    NumberAnimation on opacity { to: 1; duration: 300; easing.type: Easing.OutCubic }
}
