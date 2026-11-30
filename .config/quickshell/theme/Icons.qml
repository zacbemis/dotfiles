pragma Singleton

import QtQuick
import Quickshell

// Centralized Phosphor icon codepoints (from /usr/share/fonts/TTF/Phosphor.ttf)
// plus the Nerd Font Arch logo for the distro/notification bar pill.
Singleton {
    readonly property string airplane: "\ue002"
    readonly property string apps: "\ue464"          // squares-four
    readonly property string arch: "\uf303"          // Nerd Font Arch Linux logo
    readonly property string batteryCharging: "\ue0ba"
    readonly property string batteryEmpty: "\ue0be"
    readonly property string batteryFull: "\ue0c0"
    readonly property string batteryHigh: "\ue0c2"
    readonly property string batteryLow: "\ue0c4"
    readonly property string batteryMedium: "\ue0c6"
    readonly property string bell: "\ue0ce"
    readonly property string bellSlash: "\ue0d4"
    readonly property string bluetooth: "\ue0da"
    readonly property string bluetoothConnected: "\ue0dc"
    readonly property string bluetoothSlash: "\ue0de"
    readonly property string caretDown: "\ue136"
    readonly property string caretLeft: "\ue138"
    readonly property string caretRight: "\ue13a"
    readonly property string check: "\ue182"
    readonly property string checkSquare: "\ue186"
    readonly property string circle: "\ue18a"
    readonly property string clearAll: "\uec54"      // broom
    readonly property string clock: "\ue19a"
    readonly property string coffee: "\ue1c2"
    readonly property string download: "\ue1ac"      // cloud-arrow-down
    readonly property string gear: "\ue270"
    readonly property string globe: "\ue288"
    readonly property string headphones: "\ue2a6"
    readonly property string image: "\ue2ca"
    readonly property string mic: "\ue326"
    readonly property string micSlash: "\ue328"
    readonly property string monitor: "\ue32e"
    readonly property string music: "\ue340"         // music-notes
    readonly property string network: "\uedde"
    readonly property string networkSlash: "\ueddc"
    readonly property string next: "\ue5a6"          // skip-forward
    readonly property string pause: "\ue39e"
    readonly property string pin: "\ue3e2"           // push-pin
    readonly property string play: "\ue3d0"
    readonly property string prev: "\ue5a4"          // skip-back
    readonly property string radioOn: "\ueb08"       // radio-button
    readonly property string refresh: "\ue094"       // arrows-clockwise
    readonly property string search: "\ue30c"        // magnifying-glass
    readonly property string shieldCheck: "\ue40c"
    readonly property string sliders: "\ue434"       // sliders-horizontal
    readonly property string speakerHigh: "\ue44a"
    readonly property string speakerLow: "\ue44c"
    readonly property string speakerNone: "\ue44e"
    readonly property string speakerSlash: "\ue45a"
    readonly property string speakerX: "\ue45c"
    readonly property string square: "\ue45e"
    readonly property string stop: "\ue46c"
    readonly property string sun: "\ue472"
    readonly property string sunDim: "\ue474"
    readonly property string sunHorizon: "\ue5b6"
    readonly property string switchPlayer: "\ue83c"  // swap
    readonly property string trash: "\ue4a6"
    readonly property string wifiHigh: "\ue4ea"
    readonly property string wifiLow: "\ue4ec"
    readonly property string wifiMedium: "\ue4ee"
    readonly property string wifiNone: "\ue4f0"
    readonly property string wifiSlash: "\ue4f2"
    readonly property string window: "\ue5da"        // app-window
}
