// The calendar below the clock: today in large letters, one month, and the time in other places.
// It takes the place of CalendarView.qml in a copy of Plasma's clock.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasmoid
import com.cazonet.valcon as Valcon
import com.cazonet.valcon.system as System

PlasmaExtras.Representation {
    id: calendar

    readonly property date today: root.currentDateTimeInSelectedTimeZone
    readonly property int cell: 44
    // The month that shows. It is today's each time the calendar opens.
    property int year: today.getFullYear()
    property int month: today.getMonth()
    readonly property date first: new Date(year, month, 1)
    readonly property var monthView: ({todayAuxilliaryText: ""})   // for the tooltip of Plasma's clock
    // How many days of the month before stand in the first week, which begins as in the user's region.
    readonly property int before: (first.getDay() - Qt.locale().firstDayOfWeek + 7) % 7
    readonly property int weeks: Plasmoid.configuration.showWeekNumbers ? 34 : 0     // the width of the numbers of the weeks
    readonly property bool now: year === today.getFullYear() && month === today.getMonth()
    readonly property color soft: Qt.alpha(Kirigami.Theme.textColor, 0.75)

    // The days of other months. Fainter than this they could hardly be read, so they are smaller too.
    readonly property color faint: Qt.alpha(Kirigami.Theme.textColor, 0.66)

    function go(months) {
        const to = new Date(year, month + months, 1);
        year = to.getFullYear();
        month = to.getMonth();
    }
    function home() {
        year = today.getFullYear();
        month = today.getMonth();
    }

    // The number of the week with this Thursday in it, as ISO 8601 counts them
    function week(thursday) {
        return 1 + Math.floor((Date.UTC(thursday.getFullYear(), thursday.getMonth(), thursday.getDate()) - Date.UTC(thursday.getFullYear(), 0, 1)) / 604800000);
    }

    collapseMarginsHint: true
    Layout.minimumWidth: 7 * cell + weeks + 40
    Layout.maximumWidth: Layout.minimumWidth
    Layout.minimumHeight: content.implicitHeight + 40
    Layout.maximumHeight: Layout.minimumHeight
    focus: true
    Keys.onLeftPressed: go(mirrored ? 1 : -1)
    Keys.onRightPressed: go(mirrored ? -1 : 1)
    Keys.onUpPressed: go(-12)
    Keys.onDownPressed: go(12)
    Keys.onReturnPressed: home()

    Connections {
        target: root
        function onExpandedChanged() {
            if (root.expanded) {
                calendar.home();
                calendar.forceActiveFocus();
            }
        }
    }

    component Words: Text {
        color: Kirigami.Theme.textColor
        textFormat: Text.PlainText
        font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize }
    }
    component Step: MouseArea {
        id: step
        property string line
        implicitWidth: 34
        implicitHeight: 34
        hoverEnabled: true
        Accessible.role: Accessible.Button
        Accessible.onPressAction: clicked(null)
        Rectangle {
            anchors.fill: parent
            radius: 10
            color: Qt.alpha(Kirigami.Theme.textColor, step.pressed ? 0.14 : step.containsMouse ? 0.08 : 0)
        }
        Valcon.LineIcon {
            anchors.centerIn: parent
            width: 18
            height: 18
            line: step.line
        }
    }

    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        property real turned
        onWheel: event => {
            turned += event.angleDelta.y;
            if (Math.abs(turned) >= 120) {
                calendar.go(turned > 0 ? -1 : 1);
                turned = 0;
            }
        }
    }

    ColumnLayout {
        id: content
        anchors { fill: parent; margins: 20 }
        spacing: 0

        Words {
            text: calendar.today.toLocaleDateString(Qt.locale(), "dddd")
            color: Kirigami.Theme.highlightColor
            font.weight: Font.DemiBold
        }
        Words {
            text: calendar.today.toLocaleDateString(Qt.locale(), "d MMMM")
            font { pointSize: Kirigami.Theme.defaultFont.pointSize * 2.3; weight: Font.DemiBold }
        }

        RowLayout {
            Layout.topMargin: 14
            Layout.fillWidth: true
            spacing: 2
            Words {
                Layout.fillWidth: true
                text: calendar.first.toLocaleDateString(Qt.locale(), "MMMM yyyy")
                font.weight: Font.Medium
            }
            MouseArea {
                id: back
                visible: !calendar.now
                implicitWidth: word.implicitWidth + 24
                implicitHeight: 34
                hoverEnabled: true
                Accessible.role: Accessible.Button
                Accessible.name: word.text
                Accessible.onPressAction: calendar.home()
                onClicked: calendar.home()
                Rectangle {
                    anchors.fill: parent
                    radius: 10
                    color: Qt.alpha(Kirigami.Theme.highlightColor, back.containsMouse ? 0.24 : 0.14)
                }
                Words {
                    id: word
                    anchors.centerIn: parent
                    text: i18n("Today")
                }
            }
            Step {
                line: calendar.mirrored ? "chevron-right" : "chevron-left"
                Accessible.name: i18n("Previous month")
                onClicked: calendar.go(-1)
            }
            Step {
                line: calendar.mirrored ? "chevron-left" : "chevron-right"
                Accessible.name: i18n("Next month")
                onClicked: calendar.go(1)
            }
        }

        Grid {
            Layout.topMargin: 6
            Layout.leftMargin: calendar.weeks
            columns: 7
            Repeater {
                model: 7
                Words {
                    required property int index
                    width: calendar.cell
                    height: 30
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: Qt.locale().dayName((index + Qt.locale().firstDayOfWeek) % 7, Locale.ShortFormat)
                    color: calendar.soft
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize * 0.88
                    fontSizeMode: Text.HorizontalFit     // Arabic has no short names
                    minimumPointSize: 6
                    padding: 2
                }
            }
            Repeater {
                model: 42
                Item {
                    id: day
                    required property int index
                    readonly property date when: new Date(calendar.year, calendar.month, 1 + index - calendar.before)
                    readonly property bool inside: when.getMonth() === calendar.month
                    readonly property bool current: inside && calendar.now && when.getDate() === calendar.today.getDate()
                    width: calendar.cell
                    height: 38
                    Words {
                        visible: calendar.weeks > 0 && day.index % 7 === 0
                        anchors { right: parent.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                        text: visible ? calendar.week(new Date(calendar.year, calendar.month, 1 + day.index - calendar.before + (11 - Qt.locale().firstDayOfWeek) % 7)) : ""
                        color: Kirigami.Theme.disabledTextColor
                        font.pointSize: Kirigami.Theme.defaultFont.pointSize * 0.8
                        Accessible.name: i18n("Week %1", text)
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: 34
                        height: 34
                        radius: 11
                        visible: day.current
                        color: Kirigami.Theme.highlightColor
                    }
                    Words {
                        anchors.centerIn: parent
                        text: day.when.getDate().toLocaleString(Qt.locale(), "f", 0)
                        color: day.current ? Kirigami.Theme.highlightedTextColor
                             : !day.inside ? calendar.faint
                             : Qt.locale().weekDays.includes(day.when.getDay()) ? Kirigami.Theme.textColor : calendar.soft
                        font { pointSize: Kirigami.Theme.defaultFont.pointSize * (day.inside ? 1 : 0.85); weight: day.current ? Font.Bold : Font.Normal }
                    }
                }
            }
        }

        // The places that the user chose in the settings of the clock
        Repeater {
            model: root.selectedTimeZonesDeduplicatingExplicitLocalTimeZone().length > 1 ? root.selectedTimeZonesDeduplicatingExplicitLocalTimeZone() : []
            RowLayout {
                required property string modelData
                required property int index
                Layout.topMargin: index === 0 ? 12 : 6
                Words {
                    Layout.fillWidth: true
                    text: root.displayStringForTimeZone(modelData)
                    color: calendar.soft
                    elide: Text.ElideRight
                }
                Words { text: root.timeForZone(modelData, false) }
            }
        }

        RowLayout {
            Layout.topMargin: 12
            spacing: 4
            Repeater {
                model: [[i18n("Calendar"), "Calendar"], [i18n("Alarms"), "Clock"], [i18n("Notes"), "notes"]]
                MouseArea {
                    id: opener
                    required property var modelData
                    implicitWidth: name.implicitWidth + 24
                    implicitHeight: 34
                    hoverEnabled: true
                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button
                    Accessible.name: name.text
                    Accessible.onPressAction: clicked(null)
                    Keys.onReturnPressed: clicked(null)
                    Keys.onSpacePressed: clicked(null)
                    onClicked: {
                        System.Shell.start("/usr/lib/valcon/day", [modelData[1]]);
                        root.expanded = false;
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: 10
                        color: Qt.alpha(Kirigami.Theme.textColor, opener.containsMouse || opener.activeFocus ? 0.12 : 0.06)
                        border { width: opener.activeFocus ? 2 : 0; color: Kirigami.Theme.highlightColor }
                    }
                    Words {
                        id: name
                        anchors.centerIn: parent
                        text: opener.modelData[0]
                    }
                }
            }
        }
    }
}
