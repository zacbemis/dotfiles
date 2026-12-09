// SPDX-License-Identifier: MIT
// Adapted from EnzoNotNice/quickshell-bar, Workspaces.qml at 68d721985be796d2d9a344f73a8b3ae5495a738d.
// See vendor/enzo/upstream/LICENSE. Changes: per-monitor live workspaces,
// QObject activation (Lua-compatible), app icons, shared colors/reduced motion,
// fixed-width pills under one sliding active highlight.
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import qs.components
import qs.theme

Item {
    id: root
    required property string output
    property Item activePill: null
    // Only workspace switches slide; reflow from created/destroyed workspaces snaps.
    property bool sliding: false
    implicitWidth: pills.implicitWidth
    implicitHeight: pills.implicitHeight
    onActivePillChanged: if (activePill && Theme.motionEnabled) { sliding = true; slideTimer.restart(); }
    Timer { id: slideTimer; interval: 300; onTriggered: root.sliding = false }

    // Layers: grey pill backgrounds, then the sliding highlight, then pill content,
    // so the highlight uncovers the grey as it leaves instead of the grey popping in.
    Item { id: backgrounds; anchors.fill: pills }
    Rectangle {
        id: highlight
        visible: root.activePill !== null
        y: pills.y + (pills.height - height) / 2
        height: 22
        radius: height / 2
        scale: root.activePill ? root.activePill.scale : 1
        color: Style.accent
        Behavior on x { enabled: root.sliding; NumberAnimation { duration: 300; easing.type: Easing.OutExpo } }
        Behavior on width { enabled: root.sliding; NumberAnimation { duration: 300; easing.type: Easing.OutExpo } }
    }
    // Keep the last geometry while no pill is focused (an empty workspace may be
    // destroyed before the next one focuses), so the next switch slides from it.
    Binding { target: highlight; property: "x"; when: root.activePill !== null; value: root.activePill ? root.activePill.x : 0; restoreMode: Binding.RestoreNone }
    Binding { target: highlight; property: "width"; when: root.activePill !== null; value: root.activePill ? root.activePill.width : 0; restoreMode: Binding.RestoreNone }

    RowLayout {
        id: pills
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        Repeater {
            model: ScriptModel {
                objectProp: "id"
                values: Hyprland.workspaces.values.filter(w => w.id > 0 && w.monitor && w.monitor.name === root.output)
                    .sort((a, b) => a.id - b.id)
            }
            Item {
                id: pill
                required property var modelData
                readonly property bool active: modelData.focused
                implicitWidth: Math.max(22, apps.implicitWidth > 0 ? apps.implicitWidth + 12 : 0)
                implicitHeight: 22
                Layout.alignment: Qt.AlignVCenter
                scale: mouse.containsMouse ? 1.1 : 1
                onActiveChanged: if (active) root.activePill = pill
                Component.onCompleted: if (active) root.activePill = pill
                Component.onDestruction: if (root.activePill === pill) root.activePill = null
                Behavior on scale { NumberAnimation { duration: Theme.motionEnabled ? 150 : 0; easing.type: Easing.OutCubic } }
                Rectangle {
                    parent: backgrounds
                    x: pill.x
                    y: pill.y
                    width: pill.width
                    height: pill.height
                    radius: height / 2
                    scale: pill.scale
                    color: pill.modelData.urgent ? Theme.error : mouse.containsMouse ? Style.text : Style.surface
                    Behavior on color { ColorAnimation { duration: Style.duration } }
                }
                WorkspaceApps { id: apps; anchors.centerIn: parent; workspace: pill.modelData }
                MouseArea {
                    id: mouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: pill.modelData.activate()
                }
                ThemeTooltip { target: pill; hovered: mouse.containsMouse; text: "Workspace " + pill.modelData.name }
            }
        }
    }
}
