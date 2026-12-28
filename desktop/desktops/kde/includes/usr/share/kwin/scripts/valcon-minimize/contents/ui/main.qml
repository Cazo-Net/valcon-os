import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kwin
import com.cazonet.valcon.minimize
import com.cazonet.valcon.system as System

// A window that is minimized flows into its icon in the dock, and comes out of it the same way.
// This one draws without 3D. With 3D, KWin's own effect does it.
Window {
    id: stage

    property var source     // the window that moves now
    property real originalOpacity: 1

    visible: false
    color: "transparent"
    flags: Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput

    function watch(window) {
        if (window.normalWindow) {
            window.minimizedChanged.connect(() => play(window));
        }
    }

    function play(window) {
        const target = window.minimized ? 1 : 0;
        if (source === window && motion.running && Kirigami.Units.longDuration > 0) {
            // Keep the snapshot and current position, even when a click
            // reverses the direction before the last frame.
            if (motion.to !== target) {
                motion.to = target;
                if (!window.minimized) {
                    window.opacity = 0;
                }
            }
            return;
        }
        finish();
        if (Kirigami.Units.longDuration === 0 || !window.onAllDesktops && !window.desktops.includes(Workspace.currentDesktop)) {
            return;     // no animations wanted, or on a desktop that doesn't show
        }
        if (!flow.take(window)) {
            return;
        }
        const from = window.frameGeometry, screen = window.output.geometry;
        let to = window.iconGeometry;
        if (to.width < 1) {     // without a place in the dock: the middle of the lower edge
            to = Qt.rect(screen.x + screen.width / 2 - 24, screen.y + screen.height - 56, 48, 48);
        }
        const left = Math.floor(Math.min(from.x, to.x)), top = Math.floor(Math.min(from.y, to.y));
        stage.x = left;
        stage.y = top;
        stage.width = Math.ceil(Math.max(from.x + from.width, to.x + to.width)) - left;
        stage.height = Math.ceil(Math.max(from.y + from.height, to.y + to.height)) - top;
        flow.from = Qt.rect(from.x - left, from.y - top, from.width, from.height);
        flow.to = Qt.rect(to.x - left, to.y - top, to.width, to.height);
        source = window;
        originalOpacity = window.opacity;
        motion.to = target;
        flow.progress = 1 - motion.to;
        if (!window.minimized) {
            window.opacity = 0;     // until it has arrived
        }
        visible = true;
        motion.restart();
    }

    function finish() {
        motion.stop();
        if (source) {
            source.opacity = originalOpacity;
            source = null;
        }
        visible = false;
        flow.drop();
    }

    Component.onCompleted: {
        if (System.Shell.plain) {
            Workspace.windows.forEach(watch);
            Workspace.windowAdded.connect(watch);
        }
    }
    Connections {
        target: Workspace
        function onWindowRemoved(window) {
            if (window === stage.source) {
                stage.source = null;
                stage.finish();
            }
        }
    }
    Flow {
        id: flow
        anchors.fill: parent
        light: Kirigami.Theme.highlightColor
    }
    // At most a sixth of the way for each picture, so that a slow computer shows a motion too.
    FrameAnimation {
        id: motion
        property real to
        readonly property real duration: (to === 1 ? 0.5 : 0.4) * Kirigami.Units.longDuration / 150
        onTriggered: {
            const step = duration > 0 ? Math.min(frameTime / duration, 1 / 6) : 1;
            flow.progress = to === 1 ? Math.min(1, flow.progress + step) : Math.max(0, flow.progress - step);
            if (flow.progress === to) {
                stage.finish();
            }
        }
    }
}
