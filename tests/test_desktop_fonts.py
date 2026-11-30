"""Proportional desktop UI and fixed-width terminal/editor font policies."""
import configparser
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DesktopFonts(unittest.TestCase):
    def test_proportional_ui_configs(self):
        for version in ("3.0", "4.0"):
            settings = configparser.ConfigParser()
            settings.read(ROOT / f".config/gtk-{version}/settings.ini")
            self.assertEqual(settings["Settings"]["gtk-font-name"], "Ubuntu Sans 11")

    def test_fixed_width_and_installer_defaults(self):
        alacritty = tomllib.loads((ROOT / ".config/alacritty/alacritty.toml").read_text())
        self.assertEqual(alacritty["font"]["normal"]["family"], "UbuntuMono Nerd Font Mono")
        installer = (ROOT / "install.sh").read_text()
        self.assertIn("ttf-ubuntu-sans", installer)
        self.assertIn("ttf-ubuntu-mono-nerd", installer)
        self.assertIn("monospace-font-name 'UbuntuMono Nerd Font Mono 11'", installer)
        self.assertNotIn("ttf-mononoki-nerd", installer)


if __name__ == "__main__":
    unittest.main()
