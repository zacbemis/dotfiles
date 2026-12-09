#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { printf "${GREEN}[+]${NC} %s\n" "$1"; }
warn()  { printf "${YELLOW}[!]${NC} %s\n" "$1"; }
error() { printf "${RED}[x]${NC} %s\n" "$1"; }

DOTFILES_DIR="$(cd "$(dirname "$0")" && pwd)"

if [[ $# -eq 1 && ( "$1" == --help || "$1" == -h ) ]]; then
    printf '%s\n' \
        'Usage: ./install.sh' \
        'Install the CachyOS / Arch desktop packages and restore tracked dotfiles.' \
        'Run as your normal user with sudo access and an internet connection.' \
        'Reviewed tool conflicts are backed up; other Stow conflicts stop the install.' \
        'Developer tool logins and Pi package installs are handled separately.'
    exit 0
fi
if [[ $# -gt 0 ]]; then
    error "Unsupported arguments. Use ./install.sh --help; there is no live --dry-run mode."
    exit 2
fi

# Run as the intended user: makepkg refuses root, and HOME is the Stow target.
if [[ "$(id -u)" -eq 0 ]]; then
    error "Run ./install.sh as your normal user, not with sudo."
    exit 1
fi
if [[ -z "${HOME:-}" || ! -d "$HOME" ]]; then
    error "HOME must point to an existing user home directory."
    exit 1
fi
if ! command -v pacman &>/dev/null || ! command -v sudo &>/dev/null; then
    error "This installer requires CachyOS / Arch Linux (pacman) and sudo access."
    exit 1
fi

# ── AUR helper (paru on CachyOS, fallback to yay or AUR bootstrap) ───
AUR_HELPER=""
if command -v paru &>/dev/null; then
    AUR_HELPER="paru"
elif command -v yay &>/dev/null; then
    AUR_HELPER="yay"
elif pacman -Si paru &>/dev/null; then
    info "Installing paru from repository..."
    sudo pacman -S --needed --noconfirm paru
    AUR_HELPER="paru"
else
    info "Bootstrapping paru-bin (AUR helper)..."
    sudo pacman -S --needed --noconfirm base-devel git
    tmpdir="$(mktemp -d)"
    trap 'rm -rf -- "$tmpdir"' EXIT
    git clone https://aur.archlinux.org/paru-bin.git "$tmpdir/paru-bin"
    (cd "$tmpdir/paru-bin" && makepkg -si --noconfirm)
    rm -rf -- "$tmpdir"
    trap - EXIT
    AUR_HELPER="paru"
fi

# ── official / CachyOS repo packages ─────────────────────────────────
OFFICIAL=(
    # AUR build prerequisites
    base-devel

    # compositor & desktop session
    hyprland
    hyprlock
    hypridle
    hyprsunset
    hyprpolkitagent
    ly
    xdg-desktop-portal-hyprland
    xdg-desktop-portal-gtk # fallback file chooser/settings portal

    # desktop bar, launcher, notifications
    quickshell
    python
    python-gobject
    gtk3
    qt6-svg
    qt6-imageformats
    xdg-utils
    pacman-contrib

    # terminal, shell & CLI tools
    curl
    git
    openssh
    alacritty
    fish
    ripgrep
    fzf
    bat
    jq
    btop
    fastfetch
    stow

    # editor & dev runtimes
    neovim
    fnm
    rustup

    # wallpaper
    awww

    # wayland clipboard, screenshot & screen recording
    wl-clipboard
    grim
    slurp
    wf-recorder

    # audio
    pipewire
    pipewire-pulse
    pipewire-alsa
    wireplumber
    libpulse # pactl: Bluetooth card profiles absent from Quickshell's native API
    pavucontrol

    # brightness & media
    brightnessctl
    playerctl

    # networking & bluetooth
    networkmanager
    libnm
    network-manager-applet
    nm-connection-editor
    bluez
    bluez-utils
    blueman

    # fonts
    ttf-ubuntu-mono-nerd
    ttf-nerd-fonts-symbols
    ttf-nerd-fonts-symbols-mono
)

# ── CachyOS repo / AUR packages ──────────────────────────────────────
AUR=(
    helium-browser-bin # Super+B browser (prebuilt in CachyOS repo, AUR on vanilla Arch)
    bibata-cursor-theme
    wallust
    herdr-bin
    mactahoe-icon-theme
    ttf-phosphor-icons
    ttf-ubuntu-sans
)

info "Installing official packages via $AUR_HELPER..."
"$AUR_HELPER" -S --needed --noconfirm "${OFFICIAL[@]}"

info "Installing AUR / extra packages via $AUR_HELPER..."
"$AUR_HELPER" -S --needed --noconfirm "${AUR[@]}"

# ── stow ─────────────────────────────────────────────────────────────
info "Stowing dotfiles..."

# create dirs that receive runtime-generated color files
mkdir -p "$HOME/.config/quickshell" \
         "$HOME/.config/hypr/colors" \
         "$HOME/.config/nvim/lua/colors" \
         "$HOME/.config/alacritty" \
         "$HOME/.config/herdr" \
         "$HOME/.config/gtk-3.0" \
         "$HOME/.config/gtk-4.0" \
         "$HOME/Pictures/wallpapers" \
         "$HOME/Videos"

# Hyprlock sources this file directly, unlike the compositor's Lua fallback.
# Make a first login lockable before the first wallpaper is selected. Do not
# replace existing palettes or interfere with an existing generator's recovery.
palette="$HOME/.config/hypr/colors/colors.conf"
generator_state="${XDG_STATE_HOME:-$HOME/.local/state}/hypr/color-generator"
if [[ ! -s "$palette" && ! -s "$generator_state" ]]; then
    info "Creating a first-login lockscreen palette..."
    palette_tmp="$(mktemp "$palette.XXXXXX")"
    printf '%s\n' '$primary = rgba(89b4faff)' '$secondary = rgba(cba6f7ff)' \
        '$inverse_primary = rgba(ffffffff)' > "$palette_tmp"
    mv -f -- "$palette_tmp" "$palette"
fi

cd "$DOTFILES_DIR"
# Restore only the reviewed manifest, with private backups; never adopt into Git.
python3 "$DOTFILES_DIR/scripts/tool-settings.py" link
if ! stow --no-folding --target="$HOME" .; then
    error "Stow found conflicting files or links; no existing settings were adopted."
    warn "Back up and resolve the reported conflicts, then rerun Stow."
    warn "For reviewed developer-tool files, use: python3 scripts/tool-settings.py link"
    exit 1
fi

# ── herdr shortcut helper ────────────────────────────────────────────
if [[ -d "$DOTFILES_DIR/tools/herdr-control" && ! -x "$HOME/.local/bin/herdr-control" ]]; then
    if command -v cargo &>/dev/null && cargo --version &>/dev/null; then
        info "Installing herdr-control shortcut helper..."
        cargo install --path "$DOTFILES_DIR/tools/herdr-control" --locked --root "$HOME/.local"
    else
        warn "Skipping herdr-control build (no active Rust toolchain; run 'rustup default stable' then cargo install)."
    fi
fi

# ── GTK / portal appearance ──────────────────────────────────────────
if command -v gsettings &>/dev/null && \
        gsettings list-schemas | grep -x org.gnome.desktop.interface >/dev/null; then
    info "Applying dark theme, MacTahoe icons, Bibata cursor, and Ubuntu fonts..."
    if ! { gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark' &&
           gsettings set org.gnome.desktop.interface gtk-theme 'Adwaita' &&
           gsettings set org.gnome.desktop.interface icon-theme 'MacTahoe-dark' &&
           gsettings set org.gnome.desktop.interface cursor-theme 'Bibata-Modern-Classic' &&
           gsettings set org.gnome.desktop.interface cursor-size 20 &&
           gsettings set org.gnome.desktop.interface font-name 'Ubuntu Sans 11' &&
           gsettings set org.gnome.desktop.interface monospace-font-name 'UbuntuMono Nerd Font Mono 11'; }; then
        warn "Could not apply GTK/portal preferences; retry from a graphical user session."
    fi
fi

# ── default shell ────────────────────────────────────────────────────
# SHELL can still name the old shell until the next login; inspect passwd so
# rerunning the installer does not repeat chsh or depend on SHELL being set.
login_entry="$(getent passwd "$(id -u)")"
login_shell="${login_entry##*:}"
if [[ "$login_shell" != */fish ]]; then
    info "Changing default shell to fish..."
    chsh -s "$(command -v fish)"
    warn "Log out and back in for the shell change to take effect."
fi

# ── enable services ──────────────────────────────────────────────────
# enable --now is idempotent and also starts an enabled-but-inactive service.
for service in NetworkManager bluetooth; do
    info "Enabling and starting $service..."
    sudo systemctl enable --now "$service"
done

# ── display manager (ly) ─────────────────────────────────────────────
if [[ -f "$DOTFILES_DIR/system/etc/ly/config.ini" ]]; then
    info "Installing Ly configuration to /etc/ly/config.ini..."
    sudo install -Dm644 "$DOTFILES_DIR/system/etc/ly/config.ini" /etc/ly/config.ini
fi
if [[ -f "$DOTFILES_DIR/system/etc/ly/startup.sh" ]]; then
    info "Installing Ly VT palette startup script to /etc/ly/startup.sh..."
    sudo install -Dm755 "$DOTFILES_DIR/system/etc/ly/startup.sh" /etc/ly/startup.sh
fi
info "Enabling Ly on tty1 (active on next reboot)..."
sudo systemctl disable getty@tty1.service
sudo systemctl enable ly@tty1.service

# ── done ─────────────────────────────────────────────────────────────
echo ""
info "Done! Next steps:"
echo "  1. Log out and log into a Hyprland session"
echo "  2. Set a wallpaper:  ~/.config/hypr/scripts/set-wallpaper.sh --random"
echo "  3. Edit monitor config if needed:  ~/.config/hypr/hyprmodules/monitors.lua"
echo "  4. Start the desktop UI: ~/.config/quickshell/desktop.sh start"
echo "     Stop any other notification server first; Quickshell will not evict it."
echo "  5. Optional dev setup:"
echo "     - Node LTS: fnm install --lts && fnm default lts-latest"
echo "     - Rust / herdr-control: rustup default stable && cargo install --path ~/dotfiles/tools/herdr-control --locked --root ~/.local --force"
echo "     - Pi packages & auth: pi update --extensions && pi auth login"
echo ""
warn "The monitor is set to 2880x1800@60 — change this in monitors.lua for your display."
