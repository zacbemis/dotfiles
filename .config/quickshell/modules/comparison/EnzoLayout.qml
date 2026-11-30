// SPDX-License-Identifier: MIT
// Adapted from EnzoNotNice/quickshell-bar, shell.qml at 68d721985be796d2d9a344f73a8b3ae5495a738d.
// See vendor/enzo/upstream/LICENSE. Preserve the rounded floating frame,
// workspace pills, active title and centered media; inject our feature adapters.
import QtQuick
import Quickshell
import qs.services
import qs.theme

Rectangle {
    id: root
    required property string output
    property alias tray: features.tray
    property alias featureBar: features
    function panelTargets() { return features.panelTargets().concat([applicationsButton]); }
    color: Style.background
    radius: LayoutMetrics.rounding
    border.color: Style.border
    border.width: LayoutMetrics.borderWidth
    SystemClock { id: clock; precision: SystemClock.Minutes }

    Row {
        id: left
        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 16
        Action {
            id: applicationsButton
            anchors.verticalCenter: parent.verticalCenter
            glyph: Icons.arch
            glyphFontFamily: Theme.nerdIconFontFamily
            foreground: Style.accent
            tooltip: "Applications"
            onClicked: ShellProfile.activate("launcher")
        }
        EnzoWorkspaces { anchors.verticalCenter: parent.verticalCenter; output: root.output }
    }
    Action {
        id: center
        interactive: false
        anchors.centerIn: parent
        text: Qt.formatDateTime(clock.date, "ddd, MMM d  ·  hh:mm AP")
        tooltip: Qt.formatDateTime(clock.date, "dddd, MMMM d, yyyy")
    }
    FocusedTitle {
        anchors { left: left.right; right: center.left; verticalCenter: parent.verticalCenter; leftMargin: 16; rightMargin: 16 }
        visible: width > 70
    }
    Row {
        anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 12
        Media {
            anchors.verticalCenter: parent.verticalCenter
            maximumWidth: Math.max(0, Math.min(200, root.width - center.x - center.width - features.width - 44))
            visible: player !== null && maximumWidth > 48
        }
        Features {
            id: features
            anchors.verticalCenter: parent.verticalCenter
            showClock: false
            compact: root.width < 1100
        }
    }
}
