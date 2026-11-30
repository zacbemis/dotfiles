--------------------
---- WINDOW RULES ----
--------------------

-- Ignore maximize requests from apps
hl.window_rule({
    match = { class = ".*" },
    suppress_event = "maximize",
})

-- Fix some dragging issues with XWayland (special empty class/title)
hl.window_rule({
    match = {
        class = "^$",
        title = "^$",
        xwayland = true,
        float = true,
        fullscreen = false,
        pin = false,
    },
    no_focus = true,
})

-- Native transient parents/fixed-size dialogs already float in Hyprland.
-- Explicitly center modal dialogs, including ones without a familiar title.
hl.window_rule({
    name = "modal-dialogs",
    match = { modal = true },
    float = true,
    center = true,
})

-- File choosers and utility dialogs. Match the map-time title, not a page
-- title that might later change to something like "Open" or "Save".
hl.window_rule({
    name = "file-dialogs",
    match = {
        initial_title = "^(Open File|Open Files|Open|Save|Save As|Save File|Save Image As|Export|Import|Choose File|Select a File|Select a Folder|File Upload|Rename)$",
    },
    float = true,
    center = true,
})

hl.window_rule({
    name = "portal-dialogs",
    match = { class = "(?i)^(xdg-desktop-portal-(gtk|hyprland|kde)|org[.]gtk[.]Portal|org[.]kde[.]xdg-desktop-portal-kde)$" },
    float = true,
    center = true,
})

local browsers = "^(helium|chromium(-browser)?|[Gg]oogle-chrome(-stable)?|[Bb]rave-browser|firefox|org[.]mozilla[.]firefox)$"

-- Chromium/Helium window.open('', ..., 'popup') popups omit the Wayland
-- transient-parent hint and map as "about:blank - Helium" before changing
-- title. Keep this scoped to about:blank (not "Untitled", which normal
-- --new-window URLs also use while loading) so regular windows stay tiled.
hl.window_rule({
    name = "browser-blank-popups",
    match = {
        initial_class = browsers,
        initial_title = "^about:blank( - (Helium|Chromium|Google Chrome|Brave|Mozilla Firefox))?$",
    },
    float = true,
    center = true,
})

-- Detached Chromium extension popups (chrome.windows.create({ type = "popup" }),
-- e.g. password managers, passkeys, wallets, loggers) map as parentless
-- xdg_toplevel windows with class "<browser>-<32-char a-p id>-<profile>".
-- URL --app= windows use "<browser>-<host>__<path>-<profile>" and stay tiled.
hl.window_rule({
    name = "chromium-extension-popups",
    match = {
        initial_class = "^(chrome|chromium|brave|msedge|vivaldi|thorium)-[a-p]{32}-.*$",
    },
    float = true,
    center = true,
})

-- Fallback for Chromium extension popups under other browser prefixes (when
-- mapped before the page title replaces _crx_<id>) and Firefox extension popups.
hl.window_rule({
    name = "browser-extension-popups",
    match = {
        initial_title = "(?i)^(_crx_[a-p]{32}|extension: .*|chrome-extension://.*|moz-extension://.*)$",
    },
    float = true,
    center = true,
})

hl.window_rule({
    name = "browser-utility-windows",
    match = {
        initial_class = browsers,
        initial_title = "(?i)^(picture[- ]in[- ]picture|devtools( - .*)?|developer tools( - .*)?)( - (helium|chromium|google chrome|brave|mozilla firefox))?$",
    },
    float = true,
    center = true,
})

hl.layer_rule({
    match = { namespace = "^quickshell-(bar|compare-.*|dev-.*)$" },
    blur = true,
    ignore_alpha = 0.5,
})
hl.layer_rule({
    name = "quickshell-card-motion",
    match = { namespace = "^quickshell-dev-(launcher|wallpaper|notifications|controls|settings|panel)$" },
    no_anim = true,
})
