import QtQml.Models
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.kicker as Kicker
import org.kde.plasma.private.showdesktop
import org.kde.taskmanager as TaskManager
import com.cazonet.valcon as Valcon
import com.cazonet.valcon.system as System

// Valcon's home screen: the clock, a strip with what matters now, and the search. It lies between
// the wallpaper and the widgets. The hook 0605-valcon-home puts it into a copy of Plasma's desktop.
Item {
    id: home

    readonly property bool small: width < 1500 || height < 860
    readonly property int margin: small ? 48 : 94
    // The desktop's icons stand to the right of the clock and above the strip.
    readonly property int iconsLeft: Plasmoid.configuration.homeClock ? (small ? 460 : 720) : 0
    readonly property int iconsBottom: strip.visible ? height - strip.y : search.visible ? height - search.y : 0
    readonly property real size: Kirigami.Theme.defaultFont.pointSize * (small ? 0.92 : 1)
    readonly property color back: Kirigami.Theme.backgroundColor
    readonly property color ink: Kirigami.Theme.textColor
    readonly property bool light: back.hslLightness > 0.5
    readonly property color line: Kirigami.ColorUtils.linearInterpolation(back, ink, 0.14)

    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Window
    anchors.fill: parent

    System.Clock {     // a second display shows the same picture as the first
        interval: 2000
        singleShot: true
        running: Plasmoid.containment.screen > 0
        onTimeout: System.Shell.start("valcon-desktop", ["new-display"])
    }

    component Words: Text {
        color: home.ink
        textFormat: Text.PlainText
        elide: Text.ElideRight
        renderType: Text.NativeRendering
        font { family: Kirigami.Theme.defaultFont.family; pointSize: home.size * 1.23 }
    }
    component Quiet: Words {
        color: Kirigami.Theme.disabledTextColor
        font.pointSize: home.size * 1.02
    }

    // Windows that fill the screen leave narrow gaps. Pieces of the falcon and of the strip in them
    // look like a fault, so only the dark ground stays, and nothing has to be kept up to date.
    property bool covered
    ShowDesktop {
        id: desktop
        onShowingDesktopChanged: Qt.callLater(home.look)
    }
    TaskManager.VirtualDesktopInfo { id: desks }
    TaskManager.ActivityInfo { id: activities }
    Instantiator {
        id: windows
        model: TaskManager.TasksModel {
            groupMode: TaskManager.TasksModel.GroupDisabled
            activity: activities.currentActivity
            filterByActivity: true
            virtualDesktop: desks.currentDesktop
            filterByVirtualDesktop: true
            screenGeometry: Plasmoid.containment.screenGeometry
            filterByScreen: true
            filterMinimized: true
        }
        delegate: QtObject {
            required property var model
            readonly property rect place: model.IsWindow ? model.Geometry : Qt.rect(0, 0, 0, 0)
            onPlaceChanged: Qt.callLater(home.look)
        }
        onObjectAdded: Qt.callLater(home.look)
        onObjectRemoved: Qt.callLater(home.look)
    }
    // Do windows cover nearly all of 160 points spread over the screen?
    function look() {
        const screen = Plasmoid.containment.screenGeometry;
        const places = [];
        for (let i = 0; i < windows.count && !desktop.showingDesktop; ++i) {
            places.push(windows.objectAt(i).place);
        }
        let free = 0;
        for (let i = 0; i < 160 && free < 16; ++i) {
            const x = screen.x + (i % 16 + 0.5) * screen.width / 16;
            const y = screen.y + (Math.floor(i / 16) + 0.5) * screen.height / 10;
            free += places.some(at => x >= at.x && x < at.x + at.width && y >= at.y && y < at.y + at.height) ? 0 : 1;
        }
        covered = free < 16;
    }
    Rectangle {
        Kirigami.Theme.inherit: false
        Kirigami.Theme.colorSet: Kirigami.Theme.View
        anchors.fill: parent
        visible: home.covered && (Plasmoid.configuration.homeClock || Plasmoid.configuration.homeStrip || Plasmoid.configuration.homeSearch)
        color: home.light ? Kirigami.ColorUtils.linearInterpolation(home.back, home.ink, 0.04)
                          : Kirigami.ColorUtils.linearInterpolation(Kirigami.Theme.backgroundColor, "black", 0.4)
    }

    // The clock has to be readable on every picture, so its corner takes the color of the theme.
    Image {
        readonly property bool needed: Plasmoid.configuration.homeClock
        width: home.small ? 720 : 960
        height: width * 0.7
        sourceSize: Qt.size(width, height)
        visible: needed && !home.covered
        source: !needed ? "" : "data:image/svg+xml;utf8," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 672">
            <radialGradient id="g" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform="translate(210 150) scale(750 522)">
            <stop offset="0" stop-color="${home.back}" stop-opacity="0.8"/>
            <stop offset="0.3" stop-color="${home.back}" stop-opacity="0.74"/>
            <stop offset="0.55" stop-color="${home.back}" stop-opacity="0.42"/>
            <stop offset="0.8" stop-color="${home.back}" stop-opacity="0.11"/>
            <stop offset="1" stop-color="${home.back}" stop-opacity="0"/></radialGradient><path d="M0 0 H960 V672 H0 Z" fill="url(#g)"/></svg>`)
    }

    // Where the hidden bar waits.
    Rectangle {
        readonly property int edge: System.Shell.barScreen === Plasmoid.containment.screen ? System.Shell.hiddenBar : 0
        readonly property bool upright: edge === PlasmaCore.Types.LeftEdge || edge === PlasmaCore.Types.RightEdge
        visible: edge !== 0
        x: edge === PlasmaCore.Types.RightEdge ? parent.width - width - 4 : upright ? 4 : (parent.width - width) / 2
        y: edge === PlasmaCore.Types.BottomEdge ? parent.height - height - 4 : upright ? (parent.height - height) / 2 : 4
        width: upright ? 4 : 120
        height: upright ? 120 : 4
        radius: 2
        color: Qt.alpha(home.ink, 0.45)
    }

    P5Support.DataSource {
        id: clock
        readonly property date now: data["Local"]?.DateTime ?? new Date()
        engine: "time"
        connectedSources: ["Local"]
        interval: 60000
        intervalAlignment: P5Support.Types.AlignToMinute
    }
    Column {
        x: home.margin
        y: home.small ? 54 : 88
        spacing: home.small ? 18 : 28
        visible: Plasmoid.configuration.homeClock && !home.covered
        // As high as the digits, without the font's space above and below them
        Item {
            width: digits.width
            height: digits.font.pixelSize * 0.693
            Text {
                id: digits
                y: -font.pixelSize * 0.442
                text: Qt.formatTime(clock.now, /[aA]/.test(Qt.locale().timeFormat(Locale.ShortFormat)) ? "h:mm ap" : "HH:mm").split(" ")[0]
                color: home.light ? home.ink : Kirigami.ColorUtils.linearInterpolation(home.ink, "white", 0.6)
                renderType: Text.NativeRendering
                font { family: "Hanken Valcon Clock"; pixelSize: home.small ? 110 : 150; letterSpacing: -2 }
            }
        }
        Words {
            leftPadding: 6
            text: clock.now.toLocaleDateString(Qt.locale(), "dddd d MMMM")
            font.pointSize: home.size * 1.57
        }
    }

    // The strip
    Item {
        id: strip
        anchors { left: parent.left; right: parent.right; bottom: search.top; margins: home.margin; bottomMargin: home.small ? 14 : 24 }
        height: home.small ? 164 : 196
        visible: Plasmoid.configuration.homeStrip && !home.covered

        Valcon.Card { anchors.fill: parent; radius: 18 }
        RowLayout {
            anchors.fill: parent
            spacing: 0

            Part {
                Layout.preferredWidth: 560
                first: true
                title: i18n("Continue where you stopped")
                visible: Plasmoid.configuration.homeContinue

                System.Work { id: work }
                MouseArea {
                    id: last
                    readonly property bool task: work.title.length > 0
                    // The first of the recent files: its name and its folder
                    readonly property string file: files.count > 0 ? files.data(files.index(0, 0), Qt.DisplayRole) ?? "" : ""
                    readonly property string folder: files.count > 0 ? files.data(files.index(0, 0), Qt.UserRole + 1) ?? "" : ""
                    width: parent.width
                    height: words.height
                    enabled: task || file.length > 0
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                    Accessible.role: Accessible.Button
                    Accessible.name: task ? work.title : file || i18n("Nothing open yet")
                    Accessible.onPressAction: if (enabled) clicked(null)
                    onClicked: {
                        if (!task) {
                            files.trigger(0, "", null);
                        } else if (/^[\w.-]+$/.test(work.app)) {
                            System.Shell.start("kstart", ["--application", work.app]);
                        }
                    }
                    Column {
                        id: words
                        width: parent.width
                        spacing: 8
                        Words {
                            width: parent.width
                            text: last.task ? work.title : last.file || i18n("Nothing open yet")
                            font { pointSize: home.size * (home.small ? 1.7 : 2.05); weight: Font.Medium }
                        }
                        Row {
                            visible: last.task && work.progress >= 0
                            spacing: 16
                            Bar { anchors.verticalCenter: parent.verticalCenter; width: 300; height: 8; share: work.progress; tone: Kirigami.Theme.highlightColor }
                            Words { text: `${work.progress}%` }
                        }
                        Quiet {
                            width: parent.width
                            text: last.task ? work.text : last.file ? last.folder : i18n("The last thing you worked on shows up here")
                        }
                    }
                }
            }
            Part {
                title: i18n("Recent files")
                visible: Plasmoid.configuration.homeFiles

                Repeater {
                    model: files
                    delegate: MouseArea {
                        required property int index
                        required property var model
                        visible: index < 3
                        width: parent.width
                        height: visible ? (home.small ? 30 : 34) : 0
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: files.trigger(index, "", null)
                        Accessible.role: Accessible.Button
                        Accessible.name: model.display ?? ""
                        Accessible.onPressAction: clicked(null)
                        Valcon.LineIcon {
                            id: icon
                            anchors.verticalCenter: parent.verticalCenter
                            width: 20
                            height: 20
                            line: Valcon.Apps.file(parent.model.display ?? "")
                            color: Kirigami.Theme.disabledTextColor
                        }
                        Words {
                            anchors { left: icon.right; leftMargin: 12; right: parent.right; verticalCenter: parent.verticalCenter }
                            text: parent.model.display ?? ""
                            elide: Text.ElideMiddle
                            color: parent.containsMouse ? Kirigami.Theme.highlightColor : home.ink
                        }
                    }
                }
                Quiet { visible: files.count === 0; text: i18n("No files yet") }
            }
            Today {
                visible: Plasmoid.configuration.homeToday
            }
            Part {
                title: i18n("This computer")
                visible: Plasmoid.configuration.homeComputer

                System.Load { id: load; running: strip.visible }
                Repeater {
                    model: [[i18n("Processor"), load.processor], [i18n("Memory"), load.memory], [i18n("Disk"), load.disk]]
                    delegate: Item {
                        required property var modelData
                        width: parent.width
                        height: home.small ? 30 : 34
                        Words { id: what; anchors.verticalCenter: parent.verticalCenter; width: 110; text: parent.modelData[0] }
                        Bar { anchors { left: what.right; right: number.left; rightMargin: 14; verticalCenter: parent.verticalCenter } height: 4; share: parent.modelData[1] }
                        Words { id: number; anchors { right: parent.right; rightMargin: Math.max(0, parent.width - 312); verticalCenter: parent.verticalCenter } width: 48; text: `${parent.modelData[1]}%` }
                    }
                }
            }
        }
    }

    Kicker.RecentUsageModel {
        id: files
        shownItems: Kicker.RecentUsageModel.OnlyDocs
        ordering: Kicker.RecentUsageModel.Recent
    }

    MouseArea {
        id: search
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: home.margin; rightMargin: home.margin; bottomMargin: home.small ? 24 : 40 }
        height: Plasmoid.configuration.homeSearch ? (home.small ? 44 : 50) : 0
        visible: Plasmoid.configuration.homeSearch && !home.covered
        hoverEnabled: true
        cursorShape: Qt.IBeamCursor
        onClicked: System.Shell.openLauncher()
        Accessible.role: Accessible.Button
        Accessible.name: hint.text
        Accessible.onPressAction: clicked(null)

        Rectangle {
            anchors.fill: parent
            radius: 12
            color: Kirigami.ColorUtils.linearInterpolation(home.back, home.ink, 0.03)
            border { width: 1; color: Qt.alpha(Kirigami.Theme.highlightColor, parent.containsMouse ? 1 : 0.5) }
        }
        Valcon.LineIcon {
            id: glass
            anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
            line: "search"
            color: Kirigami.Theme.highlightColor
        }
        Words {
            id: hint
            anchors { left: glass.right; leftMargin: 14; verticalCenter: parent.verticalCenter }
            text: i18n("Open an app, find a file, or type a command")
            color: Qt.alpha(home.ink, 0.72)
            font.pointSize: home.size * 1.15
        }
        Rectangle {
            anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
            width: key.implicitWidth + 16
            height: key.implicitHeight + 6
            radius: 6
            color: "transparent"
            border { width: 1; color: Kirigami.ColorUtils.linearInterpolation(home.back, home.ink, 0.2) }
            Text {
                id: key
                anchors.centerIn: parent
                text: "Win"
                color: Qt.alpha(home.ink, 0.72)
                renderType: Text.NativeRendering
                font { family: "JetBrains Mono"; pointSize: home.size * 0.82; weight: Font.Medium }
            }
        }
    }

    // One part of the strip. The narrow ones share the width.
    component Part: Item {
        id: part
        property string title
        property bool first
        default property alias content: rows.data
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 390
        Rectangle {
            visible: !part.first
            width: 1
            y: 24
            height: parent.height - 48
            color: home.line
        }
        Quiet {
            id: heading
            x: home.small ? 20 : 28
            y: home.small ? 16 : 24
            text: part.title
        }
        Column {
            id: rows
            anchors { left: heading.left; right: parent.right; rightMargin: heading.x; top: heading.bottom; topMargin: home.small ? 6 : 10 }
        }
    }
    component Bar: Rectangle {
        id: bar
        property int share
        property color tone: Qt.alpha(home.ink, 0.88)
        color: Qt.alpha(home.ink, 0.14)
        radius: height / 2
        Rectangle {
            radius: parent.radius
            width: parent.width * Math.max(0, Math.min(bar.share, 100)) / 100
            height: parent.height
            color: bar.tone
        }
    }

    // A short list for the day. A line can begin with a time.
    component Today: Part {
        id: today
        readonly property var lines: Plasmoid.configuration.homeList
        title: i18n("Today")
        Repeater {
            model: today.lines
            delegate: MouseArea {
                required property int index
                required property string modelData
                readonly property var parts: modelData.match(/^(\d{1,2}[:.]\d\d)\s+(.*)$/) ?? ["", "", modelData]
                visible: index < 3
                width: parent.width
                height: visible ? (home.small ? 30 : 34) : 0
                hoverEnabled: true
                Accessible.role: Accessible.CheckBox
                Accessible.name: modelData
                Accessible.onPressAction: clicked(null)
                onClicked: Plasmoid.configuration.homeList = today.lines.filter((_, i) => i !== index)
                Words { id: when; anchors.verticalCenter: parent.verticalCenter; width: text.length ? 62 : 0; text: parent.parts[1]; color: Kirigami.Theme.highlightColor }
                Words {
                    anchors { left: when.right; right: parent.right; verticalCenter: parent.verticalCenter }
                    text: parent.parts[2]
                    font.strikeout: parent.containsMouse
                }
            }
        }
        TextInput {
            id: entry
            visible: today.lines.length < 3
            width: parent.width
            height: home.small ? 30 : 34
            verticalAlignment: TextInput.AlignVCenter
            color: home.ink
            selectionColor: Kirigami.Theme.highlightColor
            maximumLength: 80
            Accessible.role: Accessible.EditableText
            Accessible.name: i18n("Add a line")
            clip: true
            renderType: Text.NativeRendering
            font { family: Kirigami.Theme.defaultFont.family; pointSize: home.size * 1.23 }
            onAccepted: {
                const text = entry.text.trim();
                if (text.length) {
                    Plasmoid.configuration.homeList = [...today.lines, text].sort((a, b) => (parseFloat(a) || 99) - (parseFloat(b) || 99));
                    entry.clear();
                }
            }
            Quiet {
                anchors.verticalCenter: parent.verticalCenter
                visible: !entry.text.length && !entry.activeFocus
                text: today.lines.length ? i18n("Add a line") : i18n("Add a line, such as 15:00 Client call")
            }
        }
    }
}
