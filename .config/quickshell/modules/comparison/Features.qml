import QtQuick
import Quickshell
import qs.components
import qs.services
import qs.theme

Row {
    id: root
    property bool compact: false
    property bool showClock: true
    // Status indicators form one Quick settings button; the bar owner places
    // the notification trigger elsewhere.
    property bool unified: false
    property alias tray: tray
    // Unified keeps the tray's 12px icon-box rhythm (6px gaps + 3px slot insets)
    // through the status group: 3px spacing + 6px pill padding, 12px inside.
    spacing: unified ? 3 : Style.enzo ? 8 : 4
    SystemClock { id: clock; precision: SystemClock.Minutes }
    readonly property var indicatorItems: [brightness, volume, battery]
    readonly property bool indicatorsShown: indicatorItems.some(item => item.visible)
    function panelTargets() {
        return (unified ? [status] : [volume, gear, bell]).concat(tray.panelTargets());
    }
    function metrics() {
        const slots = tray.geometry();
        if (unified) slots.push({key: "controls", x: status.x, width: status.width});
        for (const item of [...indicatorItems, gear, clockItem, bell]) {
            if (!item.visible) continue;
            const slot = item.geometry();
            const offset = item.mapToItem(root, 0, 0).x - item.x;
            slot.x += offset;
            slot.iconX += offset;
            slots.push(slot);
        }
        return {spacing: spacing, iconSize: 14,
            slots: slots.sort((a, b) => a.x - b.x)};
    }

    Tray { id: tray; anchors.verticalCenter: parent.verticalCenter }
    Rectangle {
        id: status
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: indicators.implicitWidth + (root.unified ? 12 : 0)
        implicitHeight: 26
        radius: 5
        color: !root.unified ? "transparent"
            : Qt.tint(Theme.opaque(Style.background), statusMouse.containsMouse ? Style.surface : "transparent")
        Behavior on color { ColorAnimation { duration: Style.duration } }
        Row {
            id: indicators
            anchors.centerIn: parent
            spacing: root.unified ? 12 : root.spacing
            Action {
                id: brightness
                anchors.verticalCenter: parent.verticalCenter
                controlKey: "brightness"
                flat: root.unified
                foreground: Style.icon
                indicatorState: Object.assign({icon: BarIndicators.icon("brightness")}, SystemState.indicator("brightness"))
                text: BarIndicators.percent("brightness") ? SystemState.brightnessPercent + "%" : ""
                labelWhenCompact: !BarIndicators.icon("brightness")
                compact: root.compact
                visible: SystemState.brightnessAvailable && BarIndicators.shown("brightness")
                tooltip: "Brightness · " + SystemState.brightnessPercent + "%"
            }
            Action {
                id: volume
                anchors.verticalCenter: parent.verticalCenter
                controlKey: "volume"
                flat: root.unified
                indicatorState: Object.assign({icon: BarIndicators.icon("volume")}, SystemState.indicator("volume"))
                text: BarIndicators.percent("volume") ? (SystemState.muted ? "Muted" : SystemState.volumePercent + "%") : ""
                labelWhenCompact: !BarIndicators.icon("volume")
                visible: BarIndicators.shown("volume")
                foreground: SystemState.muted ? Theme.error : Style.icon
                compact: root.compact
                tooltip: SystemState.volumeTooltip
                onClicked: AudioService.open()
            }
            Action {
                id: battery
                anchors.verticalCenter: parent.verticalCenter
                controlKey: "battery"
                flat: root.unified
                indicatorState: Object.assign({icon: BarIndicators.icon("battery")}, SystemState.indicator("battery"))
                text: BarIndicators.percent("battery") ? SystemState.batteryPercent + "%" : ""
                labelWhenCompact: !BarIndicators.icon("battery")
                visible: SystemState.batteryAvailable && BarIndicators.shown("battery")
                compact: root.compact
                foreground: SystemState.batteryPercent <= 20 ? Theme.error : Style.icon
                tooltip: SystemState.batteryPercent + "%"
            }
            // Unified bars keep a Quick settings target when every indicator is hidden.
            Action {
                id: gear
                anchors.verticalCenter: parent.verticalCenter
                controlKey: "controls"
                flat: root.unified
                visible: !root.unified || !root.indicatorsShown
                glyph: Icons.gear
                tooltip: "Quick settings"
                onClicked: ShellProfile.activate("controls")
            }
        }
        MouseArea {
            id: statusMouse
            anchors.fill: parent
            enabled: root.unified
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: ShellProfile.activate("controls")
        }
        ThemeTooltip {
            target: status
            hovered: statusMouse.containsMouse
            text: "Settings"
        }
    }
    Action {
        id: clockItem
        anchors.verticalCenter: parent.verticalCenter
        controlKey: "clock"
        interactive: false
        visible: root.showClock
        glyph: Icons.clock
        text: Qt.locale("en_US").toString(clock.date, "hh:mm AP")
        tooltip: Qt.formatDateTime(clock.date, "dddd, MMMM d, yyyy")
    }
    Action {
        id: bell
        anchors.verticalCenter: parent.verticalCenter
        controlKey: "notifications"
        visible: !root.unified
        iconColor: NotificationService.unreadCount > 0 ? Style.unreadIcon : Style.icon
        glyph: NotificationService.dnd ? Icons.bellSlash : Icons.bell
        text: NotificationService.unreadCount ? String(NotificationService.unreadCount) : ""
        foreground: NotificationService.dnd ? Theme.error : Style.accent
        tooltip: "Notifications"
        onClicked: button => ShellProfile.activate(button === Qt.RightButton ? "dnd" : "notifications")
    }
}
