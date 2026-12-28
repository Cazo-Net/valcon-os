// Run with node dock-motion.js. Exercise the installed handlers without a compositor.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const root = __dirname + "/../includes/usr/share/kwin/";
const signal = () => ({connect(fn) { this.fire = fn; }});
const window = {
    managed: true, normalWindow: true, visible: true, minimized: false,
    minimizedChanged: signal(), windowFrameGeometryAboutToChange: signal(),
    windowFrameGeometryChanged: signal(), windowStartUserMovedResized: signal(),
    geometry: {x: 0, y: 0, width: 900, height: 600},
};
let now = 1000, starts = 0;
const kwin = {
    effects: {windowAdded: signal(), stackingOrder: [window]}, effect: {animationEnded: signal()},
    animationTime: ms => ms * 2, Date: {now: () => now}, Effect: {}, QEasingCurve: {},
    animate() { starts++; return [1, 2]; }, cancel() {},
};
vm.runInNewContext(fs.readFileSync(root + "effects/valcon-size/contents/code/main.js", "utf8"), kwin);
function resize() {
    window.windowFrameGeometryAboutToChange.fire(window);
    window.windowFrameGeometryChanged.fire(window, {...window.geometry, width: 800});
}
resize();
assert.equal(starts, 2);
window.minimized = true;
window.minimizedChanged.fire();
assert.equal(window.valconSize, undefined);
assert.equal(window.valconFade, undefined);
window.minimized = false;
window.minimizedChanged.fire();
now += 919;
resize();
assert.equal(starts, 2, "restore must not start a second transform");
now++;
resize();
assert.equal(starts, 4, "normal resize resumes after the scaled duration");

const qml = fs.readFileSync(root + "scripts/valcon-minimize/contents/ui/main.qml", "utf8");
const handlers = qml.slice(qml.indexOf("    function play("), qml.indexOf("    Component.onCompleted:"));
const tick = qml.split("        onTriggered: {")[1].split("\n        }\n")[0];
const context = vm.createContext({
    source: null, originalOpacity: 1, visible: false, Kirigami: {Units: {longDuration: 150}},
    Qt: {rect: (...args) => args}, motion: {running: false, restart() {this.running = true;}, stop() {this.running = false;}},
    flow: {captures: 0, take() {this.captures++; return true;}, drop() {}},
});
context.stage = context;
vm.runInContext(handlers + "\nfunction frame(frameTime) { const {to} = motion; const duration = 0.5; " + tick + "\n}", context);
const app = {opacity: 0.85, minimized: false, onAllDesktops: true, frameGeometry: window.geometry,
             output: {geometry: window.geometry}, iconGeometry: {x: 400, y: 555, width: 40, height: 40}};
context.play(app);
context.frame(0.05);
const position = context.flow.progress;
assert.equal(app.opacity, 0);
context.play(app);
assert.equal(context.flow.progress, position, "duplicate notification must not rewind");
app.minimized = true;
context.play(app);
assert.equal(context.flow.progress, position);
assert.equal(context.flow.captures, 1);
context.frame(0.1);
assert.equal(context.flow.progress, 1);
assert.equal(app.opacity, 0.85);
assert.equal(context.visible, false);
app.minimized = false;
context.play(app);
for (let i = 0; i < 12 && context.motion.running; i++) context.frame(0.08);
assert.equal(context.flow.progress, 0);
assert.equal(app.opacity, 0.85);
assert.equal(context.visible, false);
console.log("PASS restore, resize, repeated signals, reversal and opacity");
