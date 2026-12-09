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
    function panelTargets() { return features.panelTargets().concat([center]); }
    function metrics() {
        const result = features.metrics();
        if (center.interactive) {
            const slot = center.geometry();
            const offset = center.mapToItem(features, 0, 0).x - center.x;
            slot.x += offset;
            slot.iconX += offset;
            result.slots = [slot, ...result.slots];
        }
        return result;
    }
    color: Style.background
    radius: LayoutMetrics.rounding
    border.color: Style.border
    border.width: LayoutMetrics.borderWidth
    SystemClock { id: clock; precision: SystemClock.Minutes }

    Row {
        id: left
        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 16
        EnzoWorkspaces { anchors.verticalCenter: parent.verticalCenter; output: root.output }
    }
    // The clock is the notification trigger; a glyph appears only for unread or DND.
    Action {
        id: center
        anchors.centerIn: parent
        controlKey: "notifications"
        interactive: NotificationService.mode !== "off"
        glyph: NotificationService.dnd ? Icons.bellSlash : NotificationService.unreadCount > 0 ? Icons.bell : ""
        iconColor: NotificationService.unreadCount > 0 ? Style.unreadIcon : Style.icon
        text: Qt.formatDateTime(clock.date, "ddd, MMM d  ·  hh:mm AP")
        tooltip: [Qt.formatDateTime(clock.date, "dddd, MMMM d, yyyy"),
            NotificationService.unreadCount > 0 ? NotificationService.unreadCount + " unread" : "",
            NotificationService.dnd ? "Do not disturb" : ""].filter(Boolean).join(" · ")
        onClicked: button => ShellProfile.activate(button === Qt.RightButton ? "dnd" : "notifications")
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
            unified: true
            compact: root.width < 1100
        }
    }
}
