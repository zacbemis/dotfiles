import QtQuick
import Quickshell
import qs.components
import qs.services
import qs.theme

Row {
    id: root
    required property var workspace
    spacing: 3
    Repeater {
        model: root.workspace.toplevels
        Item {
            id: app
            required property var modelData
            width: 14
            height: 14
            readonly property string icon: {
                void UiState.desktopEntryCount;
                void (modelData.wayland ? modelData.wayland.appId : "");
                void modelData.lastIpcObject;
                return UiState.toplevelIcon(modelData);
            }
            Image {
                id: image
                anchors.fill: parent
                source: app.icon
                sourceSize { width: 14; height: 14 }
                fillMode: Image.PreserveAspectFit
                asynchronous: true
            }
            GlyphIcon { anchors.horizontalCenter: parent.horizontalCenter; y: (parent.height - height) / 2; glyph: Icons.window; size: 13; color: Style.dim; visible: image.status !== Image.Ready }
        }
    }
}
