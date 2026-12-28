"use strict";

// A window glides to its new place and size: full size and back, full screen, and when the snapping makes room for
// another window. KWin has effects for the first two, but each ends at once when the size changes again on the way,
// and that is what happens here: the bar gives its room to a window of full size, and the snapping puts it back in
// its place. This one goes on from where the window is. KWin runs effects only with 3D graphics.

const arriving = 400;   // ms in which a new window gets its first place. It has a motion of its own then.

function managed(window) {
    return window.managed && window.visible && !window.minimized && (window.normalWindow || window.dialog) && !window.popupWindow
        && !window.move && !window.resize && Date.now() - window.valconSince > arriving
        && !(Date.now() < window.valconDockUntil)
        && !effects.hasActiveFullScreenEffect;
}

function middle(area) {
    return { value1: area.x + area.width / 2, value2: area.y + area.height / 2 };
}

function size(area) {
    return { value1: area.width, value2: area.height };
}

function stop(window) {
    if (window.valconSize) {
        cancel(window.valconSize);
        delete window.valconSize;
    }
    if (window.valconFade) {
        cancel(window.valconFade);
        delete window.valconFade;
    }
}

function watch(window, since) {
    window.valconSince = since;

    // The old picture has to be kept before the window has the new one.
    window.windowFrameGeometryAboutToChange.connect(window => {
        if (managed(window) && !window.valconFade) {
            window.valconFade = animate({
                window: window,
                duration: animationTime(220),
                animations: [{ type: Effect.CrossFadePrevious, from: 0, to: 1, curve: QEasingCurve.OutCubic }],
            });
        }
    });

    window.windowFrameGeometryChanged.connect((window, before) => {
        const now = window.geometry;
        if (!managed(window)) {
            stop(window);
            return;
        }
        if (now.x === before.x && now.y === before.y && now.width === before.width && now.height === before.height) {
            return;
        }
        const duration = animationTime(220);
        if (window.valconSize && retarget(window.valconSize[0], size(now), duration) && retarget(window.valconSize[1], middle(now), duration)) {
            return;
        }
        window.valconSize = animate({
            window: window,
            duration: duration,
            animations: [
                { type: Effect.Size, from: size(before), to: size(now), curve: QEasingCurve.OutCubic },
                { type: Effect.Position, from: middle(before), to: middle(now), curve: QEasingCurve.OutCubic },
            ],
        });
    });

    window.windowStartUserMovedResized.connect(stop);
    window.minimizedChanged.connect(() => {
        // Restoring can resize a tiled or maximized window. Let Magic Lamp own
        // that transition, including geometry changes queued after the signal.
        // Match Effect-magiclamp in kwinrc and respect the desktop speed.
        window.valconDockUntil = window.minimized ? 0 : Date.now() + animationTime(460);
        stop(window);
    });
}

effect.animationEnded.connect((window, id) => {
    if (window.valconFade && [].concat(window.valconFade).includes(id)) {
        delete window.valconFade;
    }
    if (window.valconSize && window.valconSize.includes(id)) {
        delete window.valconSize;
    }
});

effects.windowAdded.connect(window => watch(window, Date.now()));
effects.stackingOrder.forEach(window => watch(window, 0));
