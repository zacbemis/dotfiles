# Dotfiles

Arch Linux desktop and developer configs, managed with GNU Stow.

## Features

- **[Hyprland](.config/hypr/README.md):** Lua configuration, window rules, keybindings, lockscreen, night light (`hyprsunset`), and idle power management.
- **[Quickshell](.config/quickshell/README.md):** desktop bar, tray, launcher, wallpapers, notifications, media and system controls.
- **Wallpaper themes:** Wallust colors shared across Hyprland, Quickshell, Alacritty, Herdr and Neovim.
- **[Neovim](.config/nvim/README.md):** file explorer, fuzzy search, LSP, completion, Treesitter and Git review.
- **Terminal & shell:** Alacritty, Fish and Herdr workspaces.
- **Desktop styling:** dark GTK/portal theme (`Adwaita`), `MacTahoe-dark` icons, Phosphor UI icons, Ubuntu fonts and Bibata cursors.
- **[Developer tools](tool-settings/README.md):** Pi settings/extensions/skills, Herdr config/hooks and `.clang-format`.
- **[Tests](tests/README.md):** installer, deployment, editor, Pi and desktop checks.

## Install

Run as your normal user on CachyOS / Arch Linux with sudo access:

```bash
sudo pacman -Syu --needed git
git clone https://github.com/zacbemis/dotfiles.git ~/dotfiles
cd ~/dotfiles
./install.sh
```

Installs desktop dependencies via `paru`, sets Fish as the default shell, links configs, applies dark GTK/portal settings, and starts network/Bluetooth services.
Reviewed tool conflicts are backed up; other conflicts stop installation.
Developer-tool applications and logins are separate installs. Credentials and sessions stay local.

To link configs without installing dependencies:

```bash
python3 scripts/tool-settings.py link
stow --simulate --verbose --no-folding --target="$HOME" .
stow --no-folding --target="$HOME" .
```

Review conflicts rather than using `--adopt`, which imports local files into Git.
Edit `.config/hypr/hyprmodules/monitors.lua` for your display.

[MIT License](LICENSE)
