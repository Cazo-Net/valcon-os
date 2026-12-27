import QtQuick

// One application in the launcher, and what can be done with it. AppTile and AppRow draw it.
// What it needs only when used (menu, dragging) belongs to the sheet, once for all of them.
MouseArea {
    id: tile

    property var entry
    readonly property bool isEntry: true
    readonly property string app: String(entry.favoriteId ?? "").replace(/^applications:/, "")
    readonly property bool chosen: sheet.current === tile

    signal started()
    signal toDesktop()
    // The open sheet has the keyboard, and KWin gives it to the new window only from there. So close last.
    function start() {
        started();
        launcher.close();
    }

    hoverEnabled: true
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    preventStealing: true
    onContainsMouseChanged: if (containsMouse && sheet.pointing) sheet.current = tile
    onClicked: mouse => mouse.button === Qt.RightButton ? sheet.menu(tile, mouse.x, mouse.y) : start()
    Accessible.role: Accessible.MenuItem
    Accessible.name: entry.display ?? ""
    Accessible.onPressAction: start()

    // It can be dragged to the desktop.
    property point from
    onPressed: mouse => from = mouse.button === Qt.LeftButton ? Qt.point(mouse.x, mouse.y) : Qt.point(-1, -1)
    onPositionChanged: mouse => {
        if (sheet.pointing) {
            sheet.current = tile;
        }
        if (pressed && from.x >= 0 && sheet.drag.isDrag(from.x, from.y, mouse.x, mouse.y)) {
            from = Qt.point(-1, -1);
            sheet.drag.startDrag(tile, entry.url, entry.decoration);
        }
    }
}
