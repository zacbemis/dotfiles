"""Regression tests for wallpaper-derived Herdr surfaces (no running server needed)."""

import importlib.util
from pathlib import Path
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("herdr_colors", ROOT / ".config/herdr/sync-colors.py")
COLORS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COLORS)

CONFIG = '''onboarding = false
[theme]
name = "terminal"
[theme.custom]
# BEGIN managed wallpaper surfaces
panel_bg = "#000000"
# END managed wallpaper surfaces
[keys]
new_tab = "alt+n"
[ui]
confirm_close = false
'''


class HerdrColorsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "config.toml"
        self.palette = self.root / "colors.conf"
        self.config.write_text(CONFIG)
        self.palette.write_text("foreground #d4d4d4\nbackground #131d0c\ncolor4 #d69c0a\n")

    def sync(self):
        return COLORS.sync_colors(self.config, self.palette)

    def assert_readable_selection(self, custom, background, foreground):
        selected = custom["accent"]
        rgb = tuple(int(selected[i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreaterEqual(COLORS.contrast(rgb, background), 2.2)
        self.assertGreaterEqual(COLORS.contrast(rgb, foreground), 4.5)
        for key in ("active_row_bg", "selection_bg"):
            self.assertEqual(custom[key], selected, key)
        self.assertEqual(custom["surface1"], selected)
        for key in (*COLORS.TOKEN_SLOTS, "text", "subtext0", "overlay0", "overlay1"):
            color = COLORS.parse_hex(custom[key])
            for surface in (background, rgb):
                self.assertGreaterEqual(COLORS.contrast(color, surface), 4.5, key)
        return rgb

    def test_normal_background_and_visible_selections_preserve_other_settings(self):
        self.assertTrue(self.sync())
        parsed = tomllib.loads(self.config.read_text())
        custom = parsed["theme"]["custom"]
        for key in ("panel_bg", "sidebar_bg", "surface0", "surface_dim"):
            self.assertEqual(custom[key], "reset", key)
        rgb = self.assert_readable_selection(custom, (19, 29, 12), (212, 212, 212))
        self.assertGreater(rgb[0], rgb[1])  # Retain the wallpaper's golden accent.
        self.assertGreater(rgb[1], rgb[2])
        self.assertFalse(parsed["onboarding"])
        self.assertEqual(parsed["keys"]["new_tab"], "alt+n")
        self.assertFalse(parsed["ui"]["confirm_close"])
        self.assertFalse(self.sync())

    def test_wallpaper_change_to_light_palette(self):
        self.sync()
        old = tomllib.loads(self.config.read_text())["theme"]["custom"]["accent"]
        self.palette.write_text("background #FFFFFF # light palette\nforeground #202020\ncolor4 #705090\n")
        self.sync()
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        self.assertEqual(custom["sidebar_bg"], "reset")
        self.assertNotEqual(custom["accent"], old)
        self.assert_readable_selection(custom, (255, 255, 255), (32, 32, 32))

    def test_subdued_accent_is_adjusted_for_visibility(self):
        self.palette.write_text("background #101308\nforeground #c3c4c1\ncolor4 #202610\n")
        self.sync()
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        self.assert_readable_selection(custom, (16, 19, 8), (195, 196, 193))

    def test_every_status_color_comes_from_wallust_not_semantic_ansi(self):
        slots = {
            1: "#f2dddd", 2: "#eed2ca", 3: "#ffe7d0", 4: "#9a5452",
            5: "#eecaca", 6: "#f2dcd0", 11: "#fbe2ce",
        }
        self.palette.write_text(
            "background #261f1f\nforeground #fbf2ee\n"
            + "".join(f"color{slot} {value}\n" for slot, value in slots.items())
        )
        self.sync()
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        self.assert_readable_selection(custom, (38, 31, 31), (251, 242, 238))
        for token, slot in COLORS.TOKEN_SLOTS.items():
            rgb = COLORS.parse_hex(custom[token])
            self.assertGreater(rgb[0], rgb[1], token)
            if slot != 4:
                self.assertEqual(custom[token], slots[slot], token)

        slots[2] = "#f0e0c0"
        self.palette.write_text(
            "background #261f1f\nforeground #fbf2ee\n"
            + "".join(f"color{slot} {value}\n" for slot, value in slots.items())
        )
        self.sync()
        updated = tomllib.loads(self.config.read_text())["theme"]["custom"]
        self.assertEqual(updated["green"], slots[2])
        self.assertEqual(updated["teal"], custom["teal"])

    def test_dim_wallust_status_colors_are_adjusted_on_dark_and_light_backgrounds(self):
        for background, foreground, dim in (
            ("#101010", "#ffffff", "#302020"),
            ("#ffffff", "#101010", "#eee0e0"),
        ):
            with self.subTest(background=background):
                self.palette.write_text(
                    f"background {background}\nforeground {foreground}\ncolor4 #905050\n"
                    + "".join(f"color{slot} {dim}\n"
                              for slot in COLORS.TOKEN_SLOTS.values() if slot != 4)
                )
                self.sync()
                custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
                self.assert_readable_selection(
                    custom, COLORS.parse_hex(background), COLORS.parse_hex(foreground)
                )
                self.assertNotEqual(custom["green"], dim)

    def test_dim_wallust_status_colors_preserve_chroma_when_lightened(self):
        self.palette.write_text(
            "background #251f1f\nforeground #fbf2ee\n"
            "color1 #642226\ncolor2 #5b5f24\ncolor3 #244671\n"
            "color4 #9a3b39\ncolor5 #37639e\ncolor6 #b56642\ncolor11 #295084\n"
        )
        self.sync()
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        self.assert_readable_selection(custom, (0x25, 0x1F, 0x1F), (0xFB, 0xF2, 0xEE))
        # Each hue should keep meaningful chroma instead of bleaching to near-gray.
        for token in COLORS.TOKEN_SLOTS:
            r, g, b = COLORS.parse_hex(custom[token])
            spread = max(r, g, b) - min(r, g, b)
            self.assertGreaterEqual(spread, 60, f"{token}={custom[token]}")
        # Distinct hue families stay separated (olive green vs sky blue vs peach teal).
        green = COLORS.parse_hex(custom["green"])
        mauve = COLORS.parse_hex(custom["mauve"])
        teal = COLORS.parse_hex(custom["teal"])
        self.assertGreater(green[1], green[2])
        self.assertGreater(mauve[2], mauve[0])
        self.assertGreater(teal[0], teal[2])

    def test_template_exports_the_full_unblended_wallust_palette(self):
        template = (ROOT / ".config/wallust/templates/colors-herdr.conf").read_text()
        for slot in range(16):
            self.assertIn(f"color{slot} {{{{color{slot}}}}}", template.splitlines())

    def test_background_only_palettes_have_readable_fallbacks(self):
        for background, foreground in (((0, 0, 0), (255, 255, 255)),
                                       ((255, 255, 255), (0, 0, 0))):
            self.palette.write_text("background #" + "".join(f"{c:02x}" for c in background) + "\n")
            self.sync()
            custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
            self.assert_readable_selection(custom, background, foreground)

    def test_selection_background_is_used_without_primary(self):
        self.palette.write_text("background #000000\nforeground #ffffff\nselection_background #4090b0\n")
        self.sync()
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        rgb = self.assert_readable_selection(custom, (0, 0, 0), (255, 255, 255))
        self.assertLess(rgb[0], rgb[1])
        self.assertLess(rgb[1], rgb[2])

    def test_unreadable_palette_keeps_last_good_settings(self):
        self.sync()
        before = self.config.read_text()
        self.palette.write_text("background #101010\nforeground #777777\ncolor4 #303030\n")
        with self.assertRaises(ValueError):
            self.sync()
        self.assertEqual(self.config.read_text(), before)

    def test_dotfiles_symlink_is_preserved(self):
        target = self.root / "dotfiles.toml"
        self.config.rename(target)
        self.config.symlink_to(target)
        self.sync()
        self.assertTrue(self.config.is_symlink())
        self.assertIn('sidebar_bg = "reset"', target.read_text())
        custom = tomllib.loads(target.read_text())["theme"]["custom"]
        self.assert_readable_selection(custom, (19, 29, 12), (212, 212, 212))
        self.assertEqual(target.stat().st_mode & 0o777, 0o644)

    def test_partial_palette_keeps_last_good_settings(self):
        self.sync()
        before = self.config.read_text()
        self.palette.write_text("background #123\n")
        with self.assertRaises(ValueError):
            self.sync()
        self.assertEqual(self.config.read_text(), before)

    def test_missing_or_ambiguous_managed_block_is_not_overwritten(self):
        for text in ("[theme]\nname = 'terminal'\n", CONFIG + "\n" + COLORS.BEGIN):
            self.config.write_text(text)
            with self.assertRaises(ValueError):
                self.sync()
            self.assertEqual(self.config.read_text(), text)

    def test_alacritty_toml_palette(self):
        alacritty = self.root / "colors.toml"
        alacritty.write_text(
            '[colors.primary]\nbackground = "#1F1F20"\nforeground = "#E3D9F2"\n'
            '[colors.selection]\nbackground = "#7A9CEE"\n'
            '[colors.normal]\nblue = "#7A9CEE"\n'
            'green = "#dac5f0"\ncyan = "#e1c5f0"\n'
            '[colors.bright]\nyellow = "#edd5f0"\n'
        )
        self.assertTrue(COLORS.sync_colors(self.config, alacritty))
        custom = tomllib.loads(self.config.read_text())["theme"]["custom"]
        rgb = self.assert_readable_selection(custom, (0x1F, 0x1F, 0x20), (0xE3, 0xD9, 0xF2))
        self.assertGreater(rgb[2], rgb[0])  # Retain the blue accent.
        palette = COLORS.load_palette(alacritty)
        self.assertEqual(palette["color2"], (0xDA, 0xC5, 0xF0))
        self.assertEqual(palette["color6"], (0xE1, 0xC5, 0xF0))
        self.assertEqual(palette["color11"], (0xED, 0xD5, 0xF0))

    def test_default_palette_prefers_herdr_then_alacritty(self):
        cfg = self.root / "xdg"
        alacritty = cfg / "alacritty/colors.toml"
        herdr = cfg / "herdr/colors.conf"
        self.assertEqual(COLORS.default_palette_path(cfg), herdr)
        alacritty.parent.mkdir(parents=True)
        alacritty.write_text('[colors.primary]\nbackground = "#000000"\n')
        self.assertEqual(COLORS.default_palette_path(cfg), alacritty)
        herdr.parent.mkdir(parents=True)
        herdr.write_text("background #000000\n")
        self.assertEqual(COLORS.default_palette_path(cfg), herdr)


if __name__ == "__main__":
    unittest.main()
