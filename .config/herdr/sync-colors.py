#!/usr/bin/env python3
"""Theme Herdr from Wallust's palette with contrast-checked text and selections."""

import argparse
import colorsys
import math
import os
from pathlib import Path
import re
import tempfile
import tomllib

BEGIN = "# BEGIN managed wallpaper surfaces"
END = "# END managed wallpaper surfaces"
TOKEN_SLOTS = {
    "red": 1,
    "green": 2,
    "yellow": 3,
    "blue": 4,
    "mauve": 5,
    "teal": 6,
    "peach": 11,
}


def luminance(rgb):
    channels = [c / 255 for c in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(first, second):
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def blend(start, end, amount):
    return tuple(math.floor(a + (b - a) * amount + 0.5)
                 for a, b in zip(start, end))


def hex_color(rgb):
    return "#" + "".join(f"{c:02x}" for c in rgb)


def lighten_preserving_chroma(color, target_l, steps=200):
    r, g, b = (channel / 255 for channel in color)
    hue, lightness, saturation = colorsys.rgb_to_hls(r, g, b)
    if saturation <= 0.02:
        return
    orig_chroma = (1.0 - abs(2.0 * lightness - 1.0)) * saturation
    for step in range(1, steps + 1):
        new_l = lightness + (target_l - lightness) * (step / steps)
        max_chroma = 1.0 - abs(2.0 * new_l - 1.0)
        new_s = 0.0 if max_chroma <= 1e-9 else min(1.0, max(saturation, orig_chroma / max_chroma))
        rr, gg, bb = colorsys.hls_to_rgb(hue, new_l, new_s)
        yield (
            math.floor(rr * 255 + 0.5),
            math.floor(gg * 255 + 0.5),
            math.floor(bb * 255 + 0.5),
        )


def readable_color(color, backgrounds):
    # Keep Wallust's hue unchanged when readable; otherwise adjust lightness
    # in HLS while preserving chroma so distinct hues don't wash out to gray.
    if all(contrast(color, bg) >= 4.5 for bg in backgrounds):
        return hex_color(color)
    endpoint = max(((0, 0, 0), (255, 255, 255)),
                   key=lambda rgb: min(contrast(rgb, bg) for bg in backgrounds))
    target_l = 1.0 if endpoint == (255, 255, 255) else 0.0
    for rgb in lighten_preserving_chroma(color, target_l):
        if all(contrast(rgb, bg) >= 4.5 for bg in backgrounds):
            return hex_color(rgb)
    for step in range(1, 101):
        rgb = blend(color, endpoint, step / 100)
        if all(contrast(rgb, bg) >= 4.5 for bg in backgrounds):
            return hex_color(rgb)
    raise ValueError("Palette cannot provide readable text; keeping existing colors")


def selection_color(palette):
    background = palette["background"]
    fallback = (255, 255, 255) if luminance(background) < 0.179 else (0, 0, 0)
    foreground = palette.get("foreground", fallback)
    # Wallust puts the wallpaper primary accent in color4 / normal blue.
    accent = palette.get("color4", palette.get("selection_background", foreground))
    endpoint = (255, 255, 255) if luminance(foreground) > luminance(background) else (0, 0, 0)
    # Tint the terminal background first. If the accent is too subdued, brighten
    # or darken that same hue until the selection is visible and text is readable.
    for start, end in ((background, accent), (accent, endpoint)):
        for step in range(101):
            rgb = blend(start, end, step / 100)
            if contrast(rgb, background) >= 2.2 and contrast(rgb, foreground) >= 4.5:
                return hex_color(rgb)
    raise ValueError("Palette cannot provide readable selections; keeping existing colors")


HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def parse_hex(value: str) -> tuple[int, int, int]:
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def load_palette(palette_path: Path) -> dict[str, tuple[int, int, int]]:
    text = palette_path.read_text()
    if palette_path.suffix == ".toml":
        try:
            colors = tomllib.loads(text).get("colors", {})
        except tomllib.TOMLDecodeError as error:
            raise ValueError(f"Invalid TOML palette in {palette_path}: {error}") from error
        if not isinstance(colors, dict):
            return {}
        primary = colors.get("primary") if isinstance(colors.get("primary"), dict) else {}
        selection = colors.get("selection") if isinstance(colors.get("selection"), dict) else {}
        normal = colors.get("normal") if isinstance(colors.get("normal"), dict) else {}
        bright = colors.get("bright") if isinstance(colors.get("bright"), dict) else {}
        raw = {
            "background": primary.get("background"),
            "foreground": primary.get("foreground"),
            "selection_background": selection.get("background"),
        }
        names = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
        for offset, group in ((0, normal), (8, bright)):
            raw.update({f"color{offset + i}": group.get(name) for i, name in enumerate(names)})
        return {
            key: parse_hex(value)
            for key, value in raw.items()
            if isinstance(value, str) and HEX_COLOR.fullmatch(value)
        }
    return {
        key: parse_hex(value)
        for key, value in re.findall(
            r"^\s*(\w+)\s+(#[0-9a-fA-F]{6})\s*(?:#.*)?$", text, re.M
        )
    }


def default_palette_path(config_home: Path) -> Path:
    for relative in ("herdr/colors.conf", "alacritty/colors.toml"):
        candidate = config_home / relative
        if candidate.is_file():
            return candidate
    return config_home / "herdr/colors.conf"


def sync_colors(config_path: Path, palette_path: Path) -> bool:
    palette = load_palette(palette_path)
    if "background" not in palette:
        raise ValueError(f"No valid background in {palette_path}; keeping existing colors")
    surface = selection_color(palette)
    background = palette["background"]
    foreground = palette.get(
        "foreground", (255, 255, 255) if luminance(background) < 0.179 else (0, 0, 0)
    )
    backgrounds = (background, parse_hex(surface))
    text = readable_color(foreground, backgrounds)
    colors = {
        "panel_bg": "reset",
        "sidebar_bg": "reset",
        "surface0": "reset",
        "surface1": surface,
        # Herdr uses this as the active tab foreground when panel_bg is reset.
        # Reset both to inherit the host foreground, checked against the tint.
        "surface_dim": "reset",
        "active_row_bg": surface,
        "selection_bg": surface,
        "accent": surface,  # Active tabs share Herdr's global accent token.
        "text": text,
        "subtext0": text,
        "overlay0": text,
        "overlay1": text,
    }
    for token, slot in TOKEN_SLOTS.items():
        source = palette.get(f"color{slot}", palette.get("color4", foreground))
        colors[token] = readable_color(source, backgrounds)
    # Resolve the dotfiles symlink before replacing its target atomically.
    target = config_path.resolve(strict=True)
    original = target.read_text()
    tomllib.loads(original)
    if original.count(BEGIN) != 1 or original.count(END) != 1:
        raise ValueError("Missing or ambiguous managed wallpaper block; config left untouched")
    start = original.index(BEGIN) + len(BEGIN)
    end = original.index(END)
    if end < start:
        raise ValueError("Invalid managed wallpaper block; config left untouched")
    block = "\n" + "".join(f'{key} = "{value}"\n' for key, value in colors.items())
    updated = original[:start] + block + original[end:]
    parsed = tomllib.loads(updated)
    if any(parsed.get("theme", {}).get("custom", {}).get(k) != v for k, v in colors.items()):
        raise ValueError("Wallpaper block must be in [theme.custom]; config left untouched")
    if updated == original:
        return False
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as temp:
            temp_path = Path(temp.name)
            os.fchmod(temp.fileno(), target.stat().st_mode & 0o777)
            temp.write(updated)
        os.replace(temp_path, target)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    parser.add_argument("--config", type=Path, default=config_home / "herdr/config.toml")
    parser.add_argument("--palette", type=Path, default=default_palette_path(config_home))
    args = parser.parse_args()
    try:
        sync_colors(args.config, args.palette)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Herdr colors: {error}\n")


if __name__ == "__main__":
    main()
