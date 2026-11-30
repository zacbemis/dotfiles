#!/usr/bin/env python3
"""Isolated Hyprland color/startup regressions; never lock the live display."""
import json
import os
from pathlib import Path
import resource
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest

REPO = Path(__file__).resolve().parents[1]
PALETTE = "$primary = rgba(123456ff)\n$secondary = rgba(abcdefFF)\n$inverse_primary = rgba(ffffffFF)\n"


class HyprlandConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hypr-config-test-")
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.config = self.home / ".config"
        self.state = root / "state" / "hypr"
        self.bins = root / "bin"
        self.log = root / "commands"
        for directory in [self.config / "hypr/colors", self.config / "alacritty", self.config / "herdr",
                          self.config / "quickshell", self.state, self.bins]:
            directory.mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.config),
                        XDG_STATE_HOME=str(self.state.parent), XDG_CACHE_HOME=str(self.home / ".cache"),
                        PATH=f"{self.bins}:{os.environ['PATH']}",
                        TEST_LOG=str(self.log), XDG_RUNTIME_DIR=str(root), WAYLAND_DISPLAY="missing-display")
        mock = '''#!/usr/bin/env bash
printf '%s' "${0##*/}" >> "$TEST_LOG"
printf ' %s' "$@" >> "$TEST_LOG"
printf '\\n' >> "$TEST_LOG"
if [[ ${0##*/} == hyprctl ]]; then
    [[ -s "$XDG_STATE_HOME/hypr/color-generator" ]] || exit 2
    exit "${RELOAD_STATUS:-0}"
fi
'''
        for name in ["wallust", "hyprctl", "pkill", "gsettings"]:
            executable = self.bins / name
            executable.write_text(mock)
            executable.chmod(0o755)

    def run_script(self, path):
        return subprocess.run(["bash", str(REPO / path)], env=self.env, check=True, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def generator(self, name):
        (self.state / "color-generator").write_text(name + "\n")

    def write_all_wallust_outputs(self):
        (self.config / "hypr/colors/colors.conf").write_text(PALETTE)
        (self.config / "alacritty/colors.toml").write_text('[colors.primary]\nbackground = "#111111"\n')
        (self.config / "herdr/colors.conf").write_text("background #111111\n")
        (self.config / "quickshell/colors.css").write_text(":root { --bg: #111111; }\n")

    def test_wallust_palettes_are_preserved_when_present(self):
        self.generator("wallust")
        self.write_all_wallust_outputs()
        (self.config / "hypr/current_wallpaper").touch()
        self.run_script(".config/hypr/scripts/restore-colors.sh")
        self.assertEqual(self.calls(), [])
        self.assertEqual((self.config / "hypr/colors/colors.conf").read_text(), PALETTE)

    def test_missing_wallust_palette_is_regenerated(self):
        wallpaper = self.config / "hypr/current_wallpaper"
        wallpaper.touch()
        for marker in (None, "wallust", "pywal", "matugen"):
            with self.subTest(marker=marker):
                self.log.unlink(missing_ok=True)
                if marker is None:
                    (self.state / "color-generator").unlink(missing_ok=True)
                else:
                    self.generator(marker)
                self.run_script(".config/hypr/scripts/restore-colors.sh")
                self.assertEqual(self.calls(), [f"wallust run -q -s -d {self.config}/wallust {wallpaper.resolve()}"])
                self.assertEqual((self.state / "color-generator").read_text().strip(), "wallust")

    def test_fresh_install_without_wallpaper_is_safe(self):
        self.run_script(".config/hypr/scripts/restore-colors.sh")
        self.assertEqual(self.calls(), [])

    def test_unknown_generator_is_rejected(self):
        self.generator("unknown")
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_script(".config/hypr/scripts/restore-colors.sh")
        self.assertEqual(self.calls(), [])

    def test_wallust_config_templates_exist_and_reload_consumers(self):
        config = tomllib.loads((REPO / ".config/wallust/wallust.toml").read_text())
        self.assertEqual(set(config["templates"]), {"hyprland", "alacritty", "herdr", "quickshell", "nvim"})
        for entry in config["templates"].values():
            self.assertTrue((REPO / ".config/wallust/templates" / entry["template"]).is_file())
        self.assertIn("hyprctl reload", config["hooks"]["hyprland"])

    def test_display_power_uses_typed_lua_dispatchers(self):
        self.generator("wallust")  # satisfy the isolated hyprctl mock
        helper = REPO / ".config/hypr/scripts/display-power.sh"
        for action in ("on", "off"):
            self.log.unlink(missing_ok=True)
            subprocess.run(["bash", str(helper), action], env=self.env, check=True, capture_output=True)
            self.assertEqual(self.calls(), [f'hyprctl dispatch hl.dsp.dpms({{action="{action}"}})'])
        for action in ("toggle", "on; false", ""):
            self.log.unlink(missing_ok=True)
            result = subprocess.run(["bash", str(helper), action], env=self.env, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(self.calls(), [])

    def test_idle_power_callbacks_use_the_helper_and_lock_is_single_instance(self):
        source = (REPO / ".config/hypr/hypridle.conf").read_text()
        self.assertNotIn("hyprctl dispatch dpms", source)
        self.assertEqual(source.count("display-power.sh on"), 2)
        self.assertEqual(source.count("display-power.sh off"), 1)
        self.assertIn("on-timeout = pidof hyprlock || hyprlock", source)
        lock = (REPO / ".config/hypr/hyprlock.conf").read_text()
        self.assertNotIn("font_family = SF Pro Display 10", lock)

    @unittest.skipUnless(shutil.which("hypridle"), "Hypridle is not installed")
    def test_hypridle_parses_without_using_the_live_display(self):
        result = subprocess.run(["hypridle", "--config", str(REPO / ".config/hypr/hypridle.conf")],
                                env=self.env, capture_output=True, text=True, timeout=5,
                                preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
        output = result.stdout + result.stderr
        self.assertNotIn("Config error", output)
        self.assertNotIn("Config has errors", output)
        self.assertIn("connect", output.lower())
        self.assertNotEqual(result.returncode, 0)

    def test_lua_is_the_only_compositor_entrypoint(self):
        config = REPO / ".config/hypr"
        self.assertTrue((config / "hyprland.lua").is_file())
        self.assertFalse((config / "hyprland.conf").exists())
        self.assertEqual(list((config / "hyprmodules").glob("*.conf")), [])
        self.assertTrue((config / "hyprlock.conf").is_file())
        self.assertTrue((config / "hypridle.conf").is_file())
        modules = re.findall(r'require\("hyprmodules\.([^"\n]+)"\)', (config / "hyprland.lua").read_text())
        self.assertEqual(set(modules), {path.stem for path in (config / "hyprmodules").glob("*.lua")})

    def test_only_unique_used_animation_curves_are_defined(self):
        source = (REPO / ".config/hypr/hyprmodules/lookandfeel.lua").read_text()
        curves = re.findall(r'hl\.curve\("([^"\n]+)"', source)
        selected = set(re.findall(r'bezier = "([^"\n]+)"', source))
        self.assertEqual(len(curves), len(set(curves)), "Duplicate curves shadow earlier definitions")
        self.assertEqual(set(curves), selected, "Every custom curve must be selected by an animation")
        self.assertEqual(selected, {"wind", "winIn", "liner", "md3_decel", "menu_decel", "easeOutCirc"})

    def test_obsolete_renderer_flags_and_placeholder_device_are_absent(self):
        modules = REPO / ".config/hypr/hyprmodules"
        environment = (modules / "enviromentvars.lua").read_text()
        self.assertNotRegex(environment, r"WLR_RENDERER|WLR_DRM_NO_ATOMIC")
        self.assertIn('hl.env("LIBVA_DRIVER_NAME", "iHD")', environment)
        inputs = (modules / "input.lua").read_text()
        self.assertNotIn("epic-mouse-v1", inputs)
        self.assertIn('kb_options = "caps:escape"', inputs)

    @unittest.skipUnless(shutil.which("lua"), "Lua is not installed")
    def test_palette_fallback_and_valid_colors(self):
        path = self.config / "hypr/colors/colors.conf"
        fallback = ["rgba(89b4faff)", "rgba(cba6f7ff)"]
        for palette, expected in [(None, fallback), ("", fallback),
                                  ("$primary = invalid\n$secondary =\n", fallback),
                                  (PALETTE, ["rgba(123456ff)", "rgba(abcdefFF)"]),
                                  ("$primary = rgb(123456)\n", ["rgb(123456)", fallback[1]])]:
            with self.subTest(palette=palette):
                if palette is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_text(palette)
                code = f"local c = dofile({json.dumps(str(REPO / '.config/hypr/hyprmodules/colors.lua'))}); print(c.primary); print(c.secondary)"
                result = subprocess.run(["lua", "-e", code],
                                        env=self.env, check=True, capture_output=True, text=True)
                self.assertEqual(result.stdout.splitlines(), expected)

    @unittest.skipUnless(shutil.which("Hyprland"), "Hyprland is not installed")
    def test_lua_config_without_generated_colors(self):
        shutil.copytree(REPO / ".config/hypr", self.config / "hypr", dirs_exist_ok=True)
        result = subprocess.run(["Hyprland", "--verify-config", "--config", str(self.config / "hypr/hyprland.lua")],
                                env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("hyprlock"), "Hyprlock is not installed")
    def test_hyprlock_parses_without_connecting_to_live_display(self):
        (self.config / "hypr/colors/colors.conf").write_text(PALETTE)
        result = subprocess.run(["hyprlock", "--config", str(REPO / ".config/hypr/hyprlock.conf"),
                                 "--display", self.tmp.name + "/missing-display"],
                                env=self.env, capture_output=True, text=True, timeout=10,
                                preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
        output = result.stdout + result.stderr
        self.assertNotIn("Config error", output)
        self.assertNotIn("Config has errors", output)
        self.assertIn("Couldn't connect to a wayland compositor", output)


if __name__ == "__main__":
    unittest.main()
