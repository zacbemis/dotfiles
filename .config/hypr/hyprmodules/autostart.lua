-----------------
---- AUTOSTART ----
-----------------

hl.on("hyprland.start", function()
    hl.exec_cmd("systemctl --user start hyprpolkitagent")
    hl.exec_cmd("hypridle")
    hl.exec_cmd("hyprsunset")
    hl.exec_cmd("blueman-applet")
    hl.exec_cmd("nm-applet --indicator")
    hl.exec_cmd("~/.config/hypr/scripts/set-wallpaper.sh --restore")
    hl.exec_cmd("sh -c '~/.config/hypr/scripts/restore-colors.sh && ~/.config/quickshell/desktop.sh start'")
end)
