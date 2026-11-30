pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io

Singleton {
    id: root
    property var outer: ({top: 8, right: 8, bottom: 8, left: 8})
    property var inner: ({top: 4, right: 4, bottom: 4, left: 4})
    property int rounding: 10
    property int borderWidth: 1
    property var reservations: Object.create(null)
    property var origins: Object.create(null)
    property var layerFrames: Object.create(null)
    readonly property real windowGap: inner.top + inner.bottom
    function parse(option) {
        if (!option || typeof option !== "object") return null;
        const source = option.css !== undefined ? option.css : option.int;
        if (typeof source === "string" && !source.trim()) return null;
        const values = typeof source === "number" ? [source] : typeof source === "string" ? source.trim().split(/\s+/).map(Number) : [];
        if (!values.length || values.length > 4 || values.some(value => !Number.isFinite(value) || value < 0 || value > 1024)) return null;
        const top = values[0], right = values.length > 1 ? values[1] : top;
        return {top: top, right: right, bottom: values.length > 2 ? values[2] : top, left: values.length > 3 ? values[3] : right};
    }
    function parseNonNegativeInt(option, fallback) {
        if (!option || typeof option !== "object" || typeof option.int !== "number"
            || !Number.isFinite(option.int) || option.int < 0 || option.int > 128) return fallback;
        return Math.round(option.int);
    }
    function parseReservations(monitors) {
        if (!Array.isArray(monitors)) return null;
        const result = Object.create(null);
        for (const monitor of monitors) {
            if (!monitor || typeof monitor.name !== "string" || !Array.isArray(monitor.reserved)
                || monitor.reserved.length !== 4 || monitor.reserved.some(value => typeof value !== "number" || !Number.isFinite(value) || value < 0)) return null;
            result[monitor.name] = monitor.reserved;
        }
        return result;
    }
    function parseLayers(layers) {
        if (!layers || typeof layers !== "object" || Array.isArray(layers)) return null;
        const frames = Object.create(null);
        for (const [name, monitor] of Object.entries(layers)) {
            if (!monitor || !monitor.levels || typeof monitor.levels !== "object") return null;
            frames[name] = [];
            for (const level of Object.values(monitor.levels)) {
                if (!Array.isArray(level)) return null;
                for (const layer of level) {
                    if (layer.pid !== Quickshell.processId) continue;
                    if (typeof layer.namespace !== "string" || [layer.x, layer.y, layer.w, layer.h].some(value => typeof value !== "number" || !Number.isFinite(value)) || layer.w < 0 || layer.h < 0) return null;
                    frames[name].push({namespace: layer.namespace, x: layer.x, y: layer.y, width: layer.w, height: layer.h});
                }
            }
        }
        return frames;
    }
    readonly property var barNamespaces: ["quickshell-bar", "quickshell-compare-enzo", "quickshell-compare-mm2103"]
    property bool pendingOptions: true
    property bool readingOptions: true
    function barFrameFor(screen) {
        const frames = screen ? (layerFrames[screen.name] || []).filter(frame => barNamespaces.includes(frame.namespace)) : [];
        return frames.length === 1 ? frames[0] : null;
    }
    function splitJsonDocs(text) {
        const docs = [];
        let depth = 0, start = -1, inString = false, escaped = false;
        for (let i = 0; i < text.length; ++i) {
            const ch = text[i];
            if (inString) {
                if (escaped) escaped = false;
                else if (ch === "\\") escaped = true;
                else if (ch === "\"") inString = false;
                continue;
            }
            if (ch === "\"") { inString = true; continue; }
            if (ch === "{" || ch === "[") {
                if (depth === 0) start = i;
                depth++;
            } else if (ch === "}" || ch === "]") {
                depth--;
                if (depth === 0 && start >= 0) {
                    docs.push(JSON.parse(text.slice(start, i + 1)));
                    start = -1;
                }
            }
        }
        return docs;
    }
    function accept(text): bool {
        try {
            const value = JSON.parse(text), nextOuter = parse(value.outer), nextInner = parse(value.inner);
            const nextReservations = value.monitors === undefined ? reservations : parseReservations(value.monitors);
            const nextFrames = value.layers === undefined ? layerFrames : parseLayers(value.layers);
            const nextOrigins = value.monitors === undefined ? origins : Object.create(null);
            if (!nextOuter || !nextInner || !nextReservations || !nextFrames) return false;
            if (value.monitors !== undefined) for (const monitor of value.monitors) {
                if (monitor.x === undefined && monitor.y === undefined) continue;
                if (![monitor.x, monitor.y].every(value => typeof value === "number" && Number.isFinite(value))) return false;
                nextOrigins[monitor.name] = {x: monitor.x, y: monitor.y};
            }
            outer = nextOuter;
            inner = nextInner;
            if (value.rounding !== undefined) rounding = parseNonNegativeInt(value.rounding, rounding);
            if (value.borderSize !== undefined) borderWidth = parseNonNegativeInt(value.borderSize, borderWidth);
            reservations = nextReservations;
            origins = nextOrigins;
            layerFrames = nextFrames;
            return true;
        } catch (failure) { return false; }
    }
    function acceptBatch(text, withOptions): bool {
        try {
            const docs = splitJsonDocs(text);
            if (withOptions) {
                if (docs.length < 6) return false;
                return accept(JSON.stringify({outer: docs[0], inner: docs[1], rounding: docs[2],
                    borderSize: docs[3], monitors: docs[4], layers: docs[5]}));
            }
            if (docs.length < 2) return false;
            const nextReservations = parseReservations(docs[0]);
            const nextFrames = parseLayers(docs[1]);
            const nextOrigins = Object.create(null);
            if (!nextReservations || !nextFrames) return false;
            for (const monitor of docs[0]) {
                if (monitor.x === undefined && monitor.y === undefined) continue;
                if (![monitor.x, monitor.y].every(value => typeof value === "number" && Number.isFinite(value))) return false;
                nextOrigins[monitor.name] = {x: monitor.x, y: monitor.y};
            }
            reservations = nextReservations;
            origins = nextOrigins;
            layerFrames = nextFrames;
            return true;
        } catch (failure) { return false; }
    }
    function refresh(includeOptions): void {
        if (includeOptions !== false) pendingOptions = true;
        if (Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE") !== "") refreshTimer.restart();
    }
    Timer {
        id: refreshTimer
        interval: 100
        onTriggered: {
            if (reader.running) { restart(); return; }
            root.readingOptions = root.pendingOptions;
            root.pendingOptions = false;
            reader.command = ["hyprctl", "--batch", root.readingOptions
                ? "j/getoption general:gaps_out ; j/getoption general:gaps_in ; j/getoption decoration:rounding ; j/getoption general:border_size ; j/monitors ; j/layers"
                : "j/monitors ; j/layers"];
            reader.running = true;
        }
    }
    Process {
        id: reader
        command: ["hyprctl", "--batch", "j/getoption general:gaps_out ; j/getoption general:gaps_in ; j/getoption decoration:rounding ; j/getoption general:border_size ; j/monitors ; j/layers"]
        running: Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE") !== ""
        stdout: StdioCollector { onStreamFinished: root.acceptBatch(text, root.readingOptions) }
        stderr: StdioCollector {}
    }
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name === "configreloaded") root.refresh(true);
            else if (event.name.startsWith("monitor")) root.refresh(false);
            else if ((event.name === "openlayer" || event.name === "closelayer")
                && root.barNamespaces.includes(event.data)) root.refresh(false);
        }
    }
}
