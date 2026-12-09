"""Top bar media widget visibility across MPRIS playback transitions."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

CONFIG = Path(__file__).resolve().parents[1] / ".config/quickshell"

DRIVER_TEMPLATE = r'''
import json
import os
import subprocess
import sys
import threading
import time
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

INTROSPECTION = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <property name="Identity" type="s" access="read"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="CanControl" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
  </interface>
</node>
"""

class MockPlayer:
    def __init__(self, bus_name, identity):
        self.bus_name = bus_name
        self.conn = Gio.DBusConnection.new_for_address_sync(
            Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None),
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None, None,
        )
        self.root_props = {
            "Identity": GLib.Variant("s", identity),
            "CanQuit": GLib.Variant("b", False),
            "CanRaise": GLib.Variant("b", True),
            "HasTrackList": GLib.Variant("b", False),
            "DesktopEntry": GLib.Variant("s", identity.lower()),
            "SupportedUriSchemes": GLib.Variant("as", []),
            "SupportedMimeTypes": GLib.Variant("as", []),
        }
        self.props = {
            "PlaybackStatus": GLib.Variant("s", "Stopped"),
            "Metadata": GLib.Variant("a{sv}", {}),
            "CanControl": GLib.Variant("b", True),
            "CanPlay": GLib.Variant("b", False),
            "CanPause": GLib.Variant("b", False),
            "CanGoNext": GLib.Variant("b", False),
            "CanGoPrevious": GLib.Variant("b", False),
            "CanSeek": GLib.Variant("b", False),
        }
        info = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION)
        for iface in info.interfaces:
            self.conn.register_object("/org/mpris/MediaPlayer2", iface, None, self._get_prop, None)
        self.owner_id = Gio.bus_own_name_on_connection(
            self.conn, bus_name, Gio.BusNameOwnerFlags.NONE, None, None
        )

    def _get_prop(self, conn, sender, path, iface, prop):
        if iface == "org.mpris.MediaPlayer2":
            return self.root_props.get(prop)
        return self.props.get(prop)

    def update(self, status, title="", can_toggle=True):
        meta = {"xesam:title": GLib.Variant("s", title)} if title else {"mpris:length": GLib.Variant("x", 0)}
        changed = {
            "PlaybackStatus": GLib.Variant("s", status),
            "Metadata": GLib.Variant("a{sv}", meta),
            "CanPlay": GLib.Variant("b", can_toggle),
            "CanPause": GLib.Variant("b", can_toggle),
        }
        self.props.update(changed)
        self.conn.emit_signal(
            None, "/org/mpris/MediaPlayer2",
            "org.freedesktop.DBus.Properties", "PropertiesChanged",
            GLib.Variant("(sa{sv}as)", ("org.mpris.MediaPlayer2.Player", changed, [])),
        )

    def close(self):
        if self.owner_id:
            Gio.bus_unown_name(self.owner_id)
            self.owner_id = 0
        self.conn.close_sync(None)

root = sys.argv[1]
log_path = sys.argv[2]
loop = GLib.MainLoop()
thread = threading.Thread(target=loop.run, daemon=True)
thread.start()

env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
           HYPRLAND_INSTANCE_SIGNATURE="", QUICKSHELL_PALETTE=os.path.join(root, "missing.css"), QT_IM_MODULE="compose")
env.pop("WAYLAND_DISPLAY", None)

with open(log_path, "w") as log:
    process = subprocess.Popen(["qs", "-p", os.path.join(root, "shell.qml"), "--no-color"], env=env, stdout=log, stderr=subprocess.STDOUT)
    players = []
    try:
        def ipc(method, *args):
            result = subprocess.run(
                ["qs", "ipc", "--pid", str(process.pid), "call", "fixture", method, *map(str, args)],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode:
                raise AssertionError(result.stderr)
            return result.stdout.strip()

        def state():
            return json.loads(ipc("state"))

        def wait_for(predicate, label):
            deadline = time.monotonic() + 8
            last = None
            while time.monotonic() < deadline:
                try:
                    last = state()
                    if predicate(last):
                        return last
                except (AssertionError, ValueError):
                    if process.poll() is not None:
                        raise RuntimeError(f"qs exited early while waiting for {label}")
                time.sleep(0.05)
            raise AssertionError(f"Timed out waiting for {label}; last={last!r}")

        def call_on_loop(fn):
            done = threading.Event()
            box = {}
            def wrapped():
                try:
                    box["val"] = fn()
                except Exception as exc:
                    box["err"] = exc
                finally:
                    done.set()
                return False
            GLib.idle_add(wrapped)
            done.wait(5)
            if "err" in box:
                raise box["err"]
            return box.get("val")

        # SCENARIO
    finally:
        for p in list(players):
            try:
                call_on_loop(p.close)
            except Exception:
                pass
        loop.quit()
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
'''


BAR_SCENARIO = r'''
        # 1. No MPRIS players: hidden.
        wait_for(lambda s: not s["visible"] and s["player"] is None and s["implicitWidth"] == 0, "initial hidden")

        # 2. Player A starts playing: visible with Song A.
        player_a = call_on_loop(lambda: MockPlayer("org.mpris.MediaPlayer2.chromium.instance1001", "Helium"))
        players.append(player_a)
        call_on_loop(lambda: player_a.update("Playing", "Song A", True))
        s = wait_for(lambda s: s["visible"] and s["player"] == "Song A" and s["implicitWidth"] > 0, "player A playing")
        assert s["tooltip"] == "Song A\nClick: pause", s

        # 3. Player A pauses (still retains Song A metadata): hides.
        call_on_loop(lambda: player_a.update("Paused", "Song A", True))
        wait_for(lambda s: not s["visible"] and s["player"] is None and s["implicitWidth"] == 0, "player A paused hidden")

        # 4. Player A stops and clears title (Chromium tab closed): stays hidden.
        call_on_loop(lambda: player_a.update("Stopped", "", False))
        time.sleep(0.15)
        s = state()
        assert not s["visible"] and s["player"] is None, s

        # 5. Player B starts playing while Player A remains stopped: shows Player B.
        player_b = call_on_loop(lambda: MockPlayer("org.mpris.MediaPlayer2.spotify", "Spotify"))
        players.append(player_b)
        call_on_loop(lambda: player_b.update("Playing", "Song B", True))
        wait_for(lambda s: s["visible"] and s["player"] == "Song B", "player B playing")

        # 6. Player B pauses: hides again.
        call_on_loop(lambda: player_b.update("Paused", "Song B", True))
        wait_for(lambda s: not s["visible"] and s["player"] is None, "player B paused hidden")

        # 7. Player A starts playing again, then disconnects from D-Bus: shows then hides.
        call_on_loop(lambda: player_a.update("Playing", "Song A2", True))
        wait_for(lambda s: s["visible"] and s["player"] == "Song A2", "player A resumed")
        call_on_loop(player_a.close)
        players.remove(player_a)
        wait_for(lambda s: not s["visible"] and s["player"] is None, "player A disconnected hidden")
'''
MPRIS_DRIVER = DRIVER_TEMPLATE.replace("        # SCENARIO\n", BAR_SCENARIO)
SELECTION_SCENARIO = r'''
        # 1. An idle browser player (stopped, then paused on an old video) is never offered.
        browser = call_on_loop(lambda: MockPlayer("org.mpris.MediaPlayer2.chromium.instance2002", "Helium"))
        players.append(browser)
        time.sleep(0.2)
        assert state()["player"] is None, state()
        call_on_loop(lambda: browser.update("Paused", "Old video", True))
        time.sleep(0.2)
        assert state()["player"] is None, state()

        # 2. A playing player is offered, not the idle browser.
        music = call_on_loop(lambda: MockPlayer("org.mpris.MediaPlayer2.spotify", "Spotify"))
        players.append(music)
        call_on_loop(lambda: music.update("Playing", "Song B", True))
        s = wait_for(lambda s: s["player"] == "Song B", "music playing")
        assert not s["canSwitch"], s

        # 2b. playerctld mirroring the same player is not a second player to switch to.
        proxy = call_on_loop(lambda: MockPlayer("org.mpris.MediaPlayer2.playerctld", "Spotify"))
        players.append(proxy)
        call_on_loop(lambda: proxy.update("Playing", "Song B", True))
        time.sleep(0.3)
        s = state()
        assert s["player"] == "Song B" and not s["canSwitch"], s
        call_on_loop(proxy.close)
        players.remove(proxy)

        # 3. While the surface is shown, pausing keeps the controls on that player.
        ipc("hold", "true")
        call_on_loop(lambda: music.update("Paused", "Song B", True))
        time.sleep(0.2)
        assert state()["player"] == "Song B", state()

        # 4. Closing the surface releases it; nothing is playing, so nothing is offered.
        ipc("hold", "false")
        wait_for(lambda s: s["player"] is None, "released after close")

        # 5. Switching cycles only among playing players and holds the choice.
        call_on_loop(lambda: music.update("Playing", "Song B", True))
        call_on_loop(lambda: browser.update("Playing", "Video A", True))
        wait_for(lambda s: s["canSwitch"], "two players playing")
        ipc("hold", "true")
        first = state()["player"]
        ipc("next")
        second = wait_for(lambda s: s["player"] not in (None, first), "switched player")["player"]
        assert {first, second} == {"Song B", "Video A"}, (first, second)

        # 6. A held player that disconnects falls back to one still playing.
        held = browser if second == "Video A" else music
        call_on_loop(held.close)
        players.remove(held)
        wait_for(lambda s: s["player"] == first, "fallback after disconnect")
'''
SELECTION_DRIVER = DRIVER_TEMPLATE.replace("        # SCENARIO\n", SELECTION_SCENARIO)


class MediaPolicy(unittest.TestCase):
    def test_top_bar_media_does_not_fall_back_to_non_playing_players(self):
        source = (CONFIG / "modules/comparison/Media.qml").read_text()
        self.assertIn("Mpris.players.values.find(p => p.isPlaying) || null", source)
        self.assertNotIn("Mpris.players.values[0]", source)

    def test_panel_media_rows_share_the_playing_only_selection(self):
        for relative in ("modules/controls/QuickSettings.qml", "modules/notifications/Notifications.qml"):
            source = (CONFIG / relative).read_text()
            self.assertIn("MediaSelection { id: media; holding:", source, relative)
            self.assertNotIn("Mpris.players.values", source, relative)


@unittest.skipUnless(
    shutil.which("qs") and shutil.which("dbus-run-session") and importlib.util.find_spec("gi"),
    "qs, dbus-run-session, and PyGObject are required",
)
class MediaLiveTransitions(unittest.TestCase):
    def test_top_bar_media_hides_when_paused_stopped_or_disconnected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("components", "services", "theme", "modules/comparison"):
                (root / rel).mkdir(parents=True)
            for name in ("GlyphIcon.qml", "ThemeText.qml", "ThemeTooltip.qml"):
                shutil.copy2(CONFIG / "components" / name, root / "components" / name)
            for name in ("Theme.qml", "Icons.qml", "ColorMath.js"):
                shutil.copy2(CONFIG / "theme" / name, root / "theme" / name)
            for name in ("UiState.qml", "LayoutMetrics.qml", "ShellProfile.qml", "Preferences.qml", "StyleCatalog.js"):
                shutil.copy2(CONFIG / "services" / name, root / "services" / name)
            (root / "services/MotionService.qml").write_text(
                "pragma Singleton\nimport Quickshell\nSingleton { readonly property var settings: ({enabled:false}) }\n"
            )
            for name in ("Media.qml", "Style.qml"):
                shutil.copy2(CONFIG / "modules/comparison" / name, root / "modules/comparison" / name)
            (root / "shell.qml").write_text('''import QtQuick
import Quickshell
import Quickshell.Io
import qs.modules.comparison
Scope {
    FloatingWindow {
        visible: true
        implicitWidth: 320
        implicitHeight: 60
        Media { id: media; maximumWidth: 200 }
    }
    IpcHandler {
        target: "fixture"
        function state(): string {
            let tooltip = "";
            for (let i = 0; i < media.data.length; i++) {
                if (typeof media.data[i].hovered === "boolean" && typeof media.data[i].text === "string") {
                    tooltip = media.data[i].text;
                }
            }
            return JSON.stringify({
                visible: media.visible,
                implicitWidth: media.implicitWidth,
                player: media.player ? (media.player.trackTitle || media.player.identity) : null,
                tooltip: tooltip
            });
        }
    }
}
''')
            self.run_driver(root, MPRIS_DRIVER)

    def test_panel_media_ignores_idle_players_and_holds_while_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "components").mkdir()
            shutil.copy2(CONFIG / "components/MediaSelection.qml", root / "components/MediaSelection.qml")
            (root / "shell.qml").write_text('''import QtQuick
import Quickshell
import Quickshell.Io
import qs.components
Scope {
    MediaSelection { id: media }
    IpcHandler {
        target: "fixture"
        function state(): string {
            return JSON.stringify({player: media.player ? (media.player.trackTitle || media.player.identity) : null,
                canSwitch: media.canSwitch});
        }
        function hold(value: bool): void { media.holding = value; }
        function next(): void { media.next(); }
    }
}
''')
            self.run_driver(root, SELECTION_DRIVER)

    def run_driver(self, root, driver):
        log_path = root / "shell.log"
        result = subprocess.run(
            ["dbus-run-session", "--", sys.executable, "-c", driver, str(root), str(log_path)],
            capture_output=True, text=True, timeout=30,
        )
        log_text = log_path.read_text() if log_path.exists() else ""
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr + "\n" + log_text)
        self.assertNotRegex(log_text, r"TypeError|ReferenceError|Binding loop")
