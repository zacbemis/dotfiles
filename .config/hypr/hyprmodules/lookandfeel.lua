---------------------
---- LOOK AND FEEL ----
---------------------

local palette = require("hyprmodules.colors")

hl.config({
    general = {
        gaps_in = 4,
        gaps_out = 4,
        border_size = 1,
        col = {
            active_border = palette.outline_variant,
            inactive_border = "rgba(00000000)",
        },
        resize_on_border = false,
        allow_tearing = false,
        layout = "dwindle",
    },

    decoration = {
        rounding = 10,
        rounding_power = 2,
        active_opacity = 1.0,
        inactive_opacity = 1.0,

        shadow = {
            enabled = false,
        },

        blur = {
            enabled = true,
            size = 5,
            passes = 2,
            ignore_opacity = true,
            new_optimizations = true,
            special = false,
            popups = false,
            xray = true,
            vibrancy = 0.1696,
        },
    },

    animations = {
        enabled = true,
    },

    dwindle = {
        preserve_split = true,
    },

    layers = {
        allow_new_top_layers_over_existing_fullscreen = true,
    },

    render = {
        direct_scanout = 2,
    },

    ecosystem = {
        no_update_news = true,
        no_donation_nag = true,
    },

    misc = {
        force_default_wallpaper = 0,
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        mouse_move_enables_dpms = true,
        key_press_enables_dpms = true,
        vrr = 0,
    },
})

hl.curve("wind", {
    type = "bezier",
    points = { { 0.05, 0.85 }, { 0.03, 0.97 } },
})
hl.curve("winIn", {
    type = "bezier",
    points = { { 0.07, 0.88 }, { 0.04, 0.99 } },
})
hl.curve("liner", {
    type = "bezier",
    points = { { 0, 0 }, { 1, 1 } },
})
hl.curve("md3_decel", {
    type = "bezier",
    points = { { 0.05, 0.80 }, { 0.10, 0.97 } },
})
hl.curve("menu_decel", {
    type = "bezier",
    points = { { 0.05, 0.82 }, { 0, 1 } },
})
hl.curve("easeOutCirc", {
    type = "bezier",
    points = { { 0, 0.48 }, { 0.38, 1 } },
})

hl.animation({ leaf = "border", enabled = true, speed = 1.6, bezier = "liner" })
hl.animation({ leaf = "borderangle", enabled = false })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 3.2, bezier = "winIn", style = "slide" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 2.8, bezier = "easeOutCirc" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 3.0, bezier = "wind", style = "slide" })
hl.animation({ leaf = "fade", enabled = true, speed = 1.8, bezier = "md3_decel" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 4.0, bezier = "menu_decel", style = "slide" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 2.3, bezier = "md3_decel", style = "slidefadevert 15%" })
