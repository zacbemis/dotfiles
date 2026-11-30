"""Quickshell-only configuration and Wallust color-template regressions."""
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuickshellOnly(unittest.TestCase):
    # Negative regressions, not dependencies: these components must stay absent.
    def test_retired_configs_and_activation_override_are_removed(self):
        for relative in (
            ".config/waybar/config.jsonc", ".config/rofi/config.rasi",
            ".config/swaync/config.json", ".config/matugen", ".config/wal",
            ".local/share/dbus-1/services/org.erikreider.swaync.cc.service",
        ):
            self.assertFalse((ROOT / relative).exists(), relative)

    def test_active_configs_have_no_retired_ui_dependencies(self):
        paths = [ROOT / "install.sh"]
        for folder in ("hypr", "wallust", "quickshell"):
            paths.extend(path for path in (ROOT / ".config" / folder).rglob("*")
                         if path.is_file() and "vendor" not in path.parts
                         and path.suffix in {".sh", ".py", ".qml", ".lua", ".conf", ".toml"})
        for path in paths:
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertNotRegex(path.read_text(), r"(?i)\b(?:waybar|rofi|swaync|INSTALL_LEGACY_UI)\b")

    def test_hyprland_starts_quickshell_from_lua(self):
        source = (ROOT / ".config/hypr/hyprmodules/autostart.lua").read_text()
        self.assertIn('hl.exec_cmd("~/.config/quickshell/desktop.sh start")', source)
        self.assertEqual(source.count("desktop.sh start"), 1)

    def test_desktop_keybindings_route_to_quickshell(self):
        modules = ROOT / ".config/hypr/hyprmodules"
        lua = (modules / "keybindings.lua").read_text()
        self.assertIn('local menu = "~/.config/quickshell/desktop.sh launcher"', lua)
        self.assertIn('hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))', lua)
        for key, action in (("R", "restart"), ("W", "wallpaper"), ("comma", "settings")):
            with self.subTest(key=key):
                self.assertIn(f'hl.bind(mainMod .. " + {key}", hl.dsp.exec_cmd("~/.config/quickshell/desktop.sh {action}"))', lua)

    def test_installer_requires_quickshell_and_native_support_tools(self):
        installer = (ROOT / "install.sh").read_text()
        for package in ("quickshell", "hyprlock", "hypridle", "awww", "wallust", "network-manager-applet", "blueman", "playerctl"):
            with self.subTest(package=package):
                self.assertRegex(installer, rf"(?m)^    {package}$")

    def test_wallust_only_generates_supported_app_palettes(self):
        config = tomllib.loads((ROOT / ".config/wallust/wallust.toml").read_text())
        self.assertEqual(set(config["templates"]), {"quickshell", "hyprland", "alacritty", "herdr", "nvim"})
        self.assertEqual(config["templates"]["quickshell"]["target"], "~/.config/quickshell/colors.css")
        self.assertNotIn("quickshell", config.get("hooks", {}))
        for entry in config["templates"].values():
            self.assertTrue((ROOT / ".config/wallust/templates" / entry["template"]).is_file())


if __name__ == "__main__":
    unittest.main()
