#!/usr/bin/env python3
"""Keep Herdr on the terminal background with visible wallpaper-accent selections."""

import argparse
import math
import os
from pathlib import Path
import re
import tempfile
import tomllib

BEGIN = "# BEGIN managed wallpaper surfaces"
END = "# END managed wallpaper surfaces"


def luminance(rgb):
    channels = [c / 255 for c in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(first, second):
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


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
            rgb = tuple(math.floor(a + (b - a) * step / 100 + 0.5)
                        for a, b in zip(start, end))
            if contrast(rgb, background) >= 2.2 and contrast(rgb, foreground) >= 4.5:
                return "#" + "".join(f"{c:02x}" for c in rgb)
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
        raw = {
            "background": primary.get("background"),
            "foreground": primary.get("foreground"),
            "color4": normal.get("blue"),
            "selection_background": selection.get("background"),
        }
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
    colors = {
        "panel_bg": "reset",
        "sidebar_bg": "reset",
        "surface0": "reset",
        # Herdr uses this as the active tab foreground when panel_bg is reset.
        # Reset both to inherit the host foreground, checked against the tint.
        "surface_dim": "reset",
        "active_row_bg": surface,
        "selection_bg": surface,
        "accent": surface,  # Active tabs share Herdr's global accent token.
    }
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
