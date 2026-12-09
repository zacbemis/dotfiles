import QtQuick
import Quickshell.Services.Mpris

// Chooses the player a media row controls. Idle browser tabs keep MPRIS players
// registered, so only playing players are offered, matching the bar. While the
// owning surface is shown, the chosen player is held so pausing it keeps its controls.
QtObject {
    id: root
    property bool holding: false
    property var held: null
    // playerctld re-exports whichever player is active; counting it duplicates that player.
    readonly property var players: Mpris.players.values.filter(p => p.dbusName !== "org.mpris.MediaPlayer2.playerctld")
    readonly property var playing: players.filter(p => p.isPlaying)
    readonly property bool heldValid: holding && held !== null && players.includes(held)
    readonly property var player: heldValid ? held : playing[0] || null
    readonly property bool canSwitch: playing.some(p => p !== player)
    function next(): void {
        if (!canSwitch) return;
        held = playing[(playing.indexOf(player) + 1) % playing.length];
    }
    function capture(): void { if (holding && !heldValid) held = playing[0] || null; }
    onPlayingChanged: capture()
    onHoldingChanged: { held = null; capture(); }
}
