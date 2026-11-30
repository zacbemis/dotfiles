"""Tests for Ly 16-color ASCII .dur generation, VT palette startup script, and wallpaper hook."""

import gzip
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GENERATOR_PATH = ROOT / ".config/hypr/scripts/generate-ly-ascii.py"
SET_WALLPAPER_PATH = ROOT / ".config/hypr/scripts/set-wallpaper.sh"
LY_CONFIG_PATH = ROOT / "system/etc/ly/config.ini"
LY_STARTUP_PATH = ROOT / "system/etc/ly/startup.sh"

# Exact DurFile.zig `durcolor_table_to_color16` table from Ly v1.4.1.
LY_DURCOLOR_TO_COLOR16 = (0, 0, 4, 2, 6, 1, 5, 3, 7, 8, 12, 10, 14, 9, 13, 11, 15)


def load_generator_module():
    spec = importlib.util.spec_from_file_location("generate_ly_ascii", GENERATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def make_test_ppm(path: Path, width: int = 32, height: int = 18) -> Path:
    """Write a deterministic binary PPM image (loaded natively by GdkPixbuf without Pillow)."""
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            if y < height // 3:
                pixels.extend((15, 20, 45))
            elif x < width // 2:
                pixels.extend((180, 75, 210))
            else:
                pixels.extend((60, 205, 190))
    path.write_bytes(header + bytes(pixels))
    return path


class LyAsciiGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ly-ascii-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.image = make_test_ppm(self.root / "sample.ppm")

    def test_ansi_to_dur_fg_is_exact_inverse_of_ly_table(self):
        mod = load_generator_module()
        self.assertEqual(len(mod.ANSI_TO_DUR_FG), 16)
        for ansi_idx, dur_fg in enumerate(mod.ANSI_TO_DUR_FG):
            self.assertEqual(LY_DURCOLOR_TO_COLOR16[dur_fg], ansi_idx)

    def test_generates_ly_v141_valid_dur_and_palette(self):
        dur_out = self.root / "ly-wallpaper.dur"
        pal_out = self.root / "ly-palette.txt"
        result = subprocess.run(
            ["python3", str(GENERATOR_PATH), str(self.image),
             "--cols", "40", "--rows", "20",
             "--dur-out", str(dur_out), "--palette-out", str(pal_out)],
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        raw = gzip.decompress(dur_out.read_bytes()).decode("utf-8")
        # Ly v1.4.1 DurFile.zig parses `framerate` via `x.float` and panics on JSON integers.
        self.assertRegex(raw, r'"framerate"\s*:\s*\d+\.\d+')
        data = json.loads(raw)
        movie = data["DurMovie"]
        self.assertEqual(movie["formatVersion"], 7)
        self.assertEqual(movie["colorFormat"], "16")
        self.assertEqual(movie["encoding"], "utf-8")
        self.assertIsInstance(movie["framerate"], float)
        self.assertGreater(movie["framerate"], 0.0)
        self.assertEqual(movie["columns"], 40)
        self.assertEqual(movie["lines"], 20)
        self.assertEqual(len(movie["frames"]), 1)

        frame = movie["frames"][0]
        self.assertEqual(len(frame["contents"]), 20)
        for line in frame["contents"]:
            self.assertEqual(len(line), 40)
            self.assertTrue(all(32 <= ord(ch) < 127 for ch in line))

        # Transposed colorMap[x][y] = [fg, bg]
        color_map = frame["colorMap"]
        self.assertEqual(len(color_map), 40)
        for col in color_map:
            self.assertEqual(len(col), 20)
            for pair in col:
                self.assertEqual(len(pair), 2)
                fg, bg = pair
                self.assertTrue(0 <= fg <= 16)
                self.assertEqual(bg, 0)
                self.assertEqual(LY_DURCOLOR_TO_COLOR16[bg + 1], 0)

        palette_lines = pal_out.read_text().splitlines()
        self.assertEqual(len(palette_lines), 16)
        for line in palette_lines:
            self.assertRegex(line, r"^[0-9a-f]{6}$")

        # Verify dark background slot 0 and crisp light foreground slot 7.
        bg_rgb = tuple(int(palette_lines[0][i:i + 2], 16) for i in (0, 2, 4))
        fg_rgb = tuple(int(palette_lines[7][i:i + 2], 16) for i in (0, 2, 4))
        self.assertLess(max(bg_rgb), 60)
        self.assertGreater(min(fg_rgb), 200)

    def test_detect_console_cell_size_parses_vconsole_font(self):
        mod = load_generator_module()
        vconsole = self.root / "vconsole.conf"
        vconsole.write_text("KEYMAP=us\n")
        self.assertEqual(mod.detect_console_cell_size(vconsole), (8, 16))
        vconsole.write_text("KEYMAP=us\nFONT=latarcyrheb-sun32\n")
        self.assertEqual(mod.detect_console_cell_size(vconsole), (16, 32))
        vconsole.write_text('FONT="ter-v24n"\n')
        self.assertEqual(mod.detect_console_cell_size(vconsole), (12, 24))

    def test_startup_sh_applies_only_valid_hex_on_linux_vt(self):
        palette = self.root / "palette.txt"
        palette.write_text(
            "112233\n"
            "not-a-color\n"
            "$(touch /tmp/should-not-run)\n"
            "AABBCC\n"
        )
        res_vt = subprocess.run(
            ["/bin/sh", str(LY_STARTUP_PATH)],
            env={"TERM": "linux", "LY_PALETTE_FILE": str(palette), "PATH": "/usr/bin:/bin"},
            capture_output=True, timeout=10,
        )
        self.assertEqual(res_vt.returncode, 0, res_vt.stderr)
        self.assertEqual(res_vt.stdout, b"\x1b]P0112233\x1b]P1AABBCC\x1b[2J\x1b[H")

        res_other = subprocess.run(
            ["/bin/sh", str(LY_STARTUP_PATH)],
            env={"TERM": "xterm-256color", "LY_PALETTE_FILE": str(palette), "PATH": "/usr/bin:/bin"},
            capture_output=True, timeout=10,
        )
        self.assertEqual(res_other.returncode, 0)
        self.assertEqual(res_other.stdout, b"")

    def test_set_wallpaper_colors_only_updates_ly_ascii(self):
        fake_home = self.root / "home"
        fake_cfg = fake_home / ".config"
        fake_state = fake_home / ".local/state"
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        wallust_stub = fake_bin / "wallust"
        wallust_stub.write_text("#!/bin/sh\nexit 0\n")
        wallust_stub.chmod(0o755)

        env = dict(
            os.environ,
            HOME=str(fake_home),
            XDG_CONFIG_HOME=str(fake_cfg),
            XDG_STATE_HOME=str(fake_state),
            XDG_RUNTIME_DIR=str(self.root),
            PATH=f"{fake_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        )
        res = subprocess.run(
            ["bash", str(SET_WALLPAPER_PATH), "--colors-only", str(self.image)],
            env=env, text=True, capture_output=True, timeout=20,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue((fake_state / "hypr/ly-wallpaper.dur").is_file())
        self.assertTrue((fake_state / "hypr/ly-palette.txt").is_file())

    def test_ly_config_matches_option_a_and_upstream_keys(self):
        config = {}
        for raw_line in LY_CONFIG_PATH.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            key, val = (part.strip() for part in line.split("=", 1))
            config[key] = val

        self.assertEqual(config["animation"], "dur_file")
        self.assertEqual(config["full_color"], "false")
        self.assertEqual(config["start_cmd"], "/etc/ly/startup.sh")
        self.assertTrue(config["dur_file_path"].endswith("/.local/state/hypr/ly-wallpaper.dur"))

        example = Path("/etc/ly/config.ini.example")
        if example.is_file():
            valid_keys = set()
            for raw_line in example.read_text().splitlines():
                m = re.match(r"^([a-z0-9_]+)\s*=", raw_line.strip())
                if m:
                    valid_keys.add(m.group(1))
            self.assertEqual(set(config) - valid_keys, set())


if __name__ == "__main__":
    unittest.main()
