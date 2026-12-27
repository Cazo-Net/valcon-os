import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import SddmComponents 2.0
import com.cazonet.valcon as Valcon

// The login screen. It opens with the picture that the boot screen ends with, and the loading screen
// after it opens with the same one, so that the whole start is one scene. startup/generate.py writes
// the picture and its place.
Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "black"

    property int session: sessionModel.lastIndex
    property string sessionName
    property string message
    property bool busy
    // Sizes and margins of the home screen
    readonly property bool small: width < 1500 || height < 860
    readonly property int margin: small ? 48 : 94

    // The greeter does not load Qt's own translations, so Qt.application.layoutDirection says left to right in Arabic too.
    LayoutMirroring.enabled: Qt.locale().textDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    TextConstants { id: strings }

    function login() {
        if (busy || !user.text.length)
            return;
        busy = true;
        message = "";
        sddm.login(user.text, password.text, session);
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.busy = false;
            root.message = strings.loginFailed;
            password.clear();
            password.forceActiveFocus();
            shake.restart();
        }
        function onLoginSucceeded() {
            leave.start();
        }
        function onInformationMessage(text) {
            root.message = text;
        }
    }

    // The boot screen's pictures keep their size, whatever scale the login screen has.
    Item {
        anchors.centerIn: parent
        width: 400
        height: 360
        scale: 1 / Screen.devicePixelRatio
        // The on-screen keyboard leaves only room for the strip.
        opacity: strip.keyboardHeight ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Image {
            x: config.pictureX
            y: config.pictureY
            source: config.picture
        }
    }

    // Everything on top of the picture appears on arrival and leaves before the loading screen comes.
    Item {
        id: controls
        anchors.fill: parent
        NumberAnimation on opacity { from: 0; to: 1; duration: 350; easing.type: Easing.OutCubic }
        NumberAnimation { id: leave; target: controls; property: "opacity"; to: 0; duration: 250 }

        Column {
            id: clock
            property date now: new Date()
            x: root.LayoutMirroring.enabled ? root.width - width - root.margin : root.margin
            y: root.small ? 54 : 88
            spacing: root.small ? 18 : 28
            Timer {
                interval: 1000; running: true; repeat: true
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
                    color: config.text
                    font { family: config.clockFont; pixelSize: root.small ? 110 : 150; letterSpacing: -2 }
                }
            }
            Text {
                // Under the start of the digits: a column does not mirror its children.
                x: root.LayoutMirroring.enabled ? clock.width - width : 0
                leftPadding: root.LayoutMirroring.enabled ? 0 : 6
                rightPadding: 6 - leftPadding
                text: clock.now.toLocaleDateString(Qt.locale(), "dddd d MMMM")
                color: config.text
                font { family: config.font; pixelSize: root.small ? 19 : 21 }
            }
        }

        // Where the boot screen asks for the passphrase of a disk
        Item {
            id: strip
            property real slide: 0
            // Name, password and arrow stand in this order in every language.
            LayoutMirroring.enabled: false
            LayoutMirroring.childrenInherit: true
            readonly property real keyboardHeight: screenKeyboard.shown ? screenKeyboard.height : 0
            x: (root.width - width) / 2 + slide
            y: Math.min(root.height / 2 + 145 / Screen.devicePixelRatio - 28, root.height - (keyboardHeight ? keyboardHeight + 96 : 140))
            width: Math.min(660, root.width - 48)
            height: 56
            Behavior on y { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

            SequentialAnimation {
                id: shake
                NumberAnimation { target: strip; property: "slide"; to: 10; duration: 50 }
                NumberAnimation { target: strip; property: "slide"; to: -8; duration: 80 }
                NumberAnimation { target: strip; property: "slide"; to: 0; duration: 80; easing.type: Easing.OutCubic }
            }

            Valcon.Card {
                anchors.fill: parent
                radius: 16
                base: config.sheet
                ink: config.text
                edge: user.activeFocus || password.activeFocus ? config.accent : over(0.2)
            }
            Field {
                id: user
                width: 232
                height: parent.height
                path: "M8 7a4 4 0 1 0 8 0a4 4 0 0 0 -8 0M6 21v-2a4 4 0 0 1 4 -4h4a4 4 0 0 1 4 4v2"
                placeholderText: strings.userName
                // Whoever logged in last. On a new system nobody did, but there is often only one user.
                text: userModel.lastUser || (userModel.count === 1 ? userModel.data(userModel.index(0, 0), Qt.UserRole + 1) : "")
                KeyNavigation.tab: password
                onAccepted: password.forceActiveFocus()
            }
            Rectangle {
                x: user.width
                y: 15
                width: 1
                height: parent.height - 30
                color: Qt.alpha(config.text, 0.17)
            }
            Field {
                id: password
                anchors { left: user.right; leftMargin: 1; right: enter.left }
                height: parent.height
                path: "M5 13a2 2 0 0 1 2 -2h10a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2v-6M8 11v-4a4 4 0 1 1 8 0v4"
                placeholderText: strings.password
                echoMode: TextInput.Password
                enabled: !root.busy
                KeyNavigation.tab: enter
                onAccepted: root.login()
            }
            Controls.AbstractButton {
                id: enter
                anchors.right: parent.right
                width: 68
                height: parent.height
                hoverEnabled: true
                enabled: !root.busy
                text: strings.login
                Accessible.name: text
                Keys.onReturnPressed: click()
                Keys.onEnterPressed: click()
                onClicked: root.login()
                background: Item {
                    Valcon.Card {
                        anchors { fill: parent; margins: 6 }
                        radius: 11
                        base: enter.down ? Qt.darker(config.accent, 1.2) : enter.hovered || enter.visualFocus ? Qt.lighter(config.accent, 1.15)
                                                                                                             : config.accent
                        ink: "white"
                    }
                    Rectangle {      // a brighter button alone can't be told from the others
                        anchors { fill: parent; margins: 8 }
                        visible: enter.visualFocus
                        radius: 9
                        color: "transparent"
                        border { width: 2; color: config.onAccent }
                    }
                }
                contentItem: Item {
                    Line {
                        anchors.centerIn: parent
                        size: 24
                        opacity: root.busy ? 0.4 : 1
                        path: "M5 12l14 0M13 18l6 -6M13 6l6 6"
                        ink: config.onAccent
                    }
                }
            }
            Text {
                anchors { top: parent.bottom; topMargin: 12; left: parent.left; right: parent.right }
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.message || (keyboard.capsLock ? strings.capslockWarning : "")
                color: root.message ? config.error : config.accent
                font { family: config.font; pixelSize: 15 }
            }
        }

        Row {
            anchors { left: parent.left; bottom: parent.bottom; leftMargin: root.margin - 12; bottomMargin: root.small ? 24 : 40 }
            spacing: 4
            Picker {
                model: sessionModel
                currentIndex: root.session
                currentText: root.sessionName
                onPicked: index => root.session = index
            }
            Picker {
                model: keyboard.layouts
                textRole: "longName"
                currentIndex: keyboard.currentLayout
                currentText: keyboard.layouts[keyboard.currentLayout]?.longName ?? ""
                onPicked: index => keyboard.currentLayout = index
            }
            IconButton {
                visible: screenKeyboard.status === Loader.Ready
                text: qsTr("On-screen keyboard")
                path: "M2 8a2 2 0 0 1 2 -2h16a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2zM6 10v.01M10 10v.01M14 10v.01M18 10v.01M6 14v.01M18 14v.01M10 14l4 .01"
                on: screenKeyboard.wanted
                onClicked: {
                    screenKeyboard.wanted = !screenKeyboard.shown;
                    password.forceActiveFocus();
                    if (screenKeyboard.wanted)
                        Qt.inputMethod.show();
                }
            }
        }
        Row {
            anchors { right: parent.right; bottom: parent.bottom; rightMargin: root.margin - 11; bottomMargin: root.small ? 24 : 40 }
            spacing: 4
            IconButton {
                visible: sddm.canSuspend
                text: strings.suspend
                path: "M12 3c.132 0 .263 0 .393 0a7.5 7.5 0 0 0 7.92 12.446a9 9 0 1 1 -8.313 -12.454z"
                onClicked: sddm.suspend()
            }
            IconButton {
                visible: sddm.canReboot
                text: strings.reboot
                path: "M20 11a8.1 8.1 0 0 0 -15.5 -2m-.5 -4v4h4M4 13a8.1 8.1 0 0 0 15.5 2m.5 4v-4h-4"
                onClicked: sddm.reboot()
            }
            IconButton {
                visible: sddm.canPowerOff
                text: strings.shutdown
                path: "M7 6a7.75 7.75 0 1 0 10 0M12 4l0 8"
                onClicked: sddm.powerOff()
            }
        }
    }

    Instantiator {
        model: sessionModel
        Binding {
            required property int index
            required property string name
            target: root
            property: "sessionName"
            value: name
            when: index === root.session
            restoreMode: Binding.RestoreNone
        }
    }

    Loader {
        id: screenKeyboard
        property bool wanted
        readonly property bool shown: item?.visible ?? false
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        source: "OnScreenKeyboard.qml"
        onLoaded: item.wanted = Qt.binding(() => wanted)
    }

    Component.onCompleted: (user.text.length ? password : user).forceActiveFocus()
}
