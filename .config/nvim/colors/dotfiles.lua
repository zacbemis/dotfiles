-- Local syntax/UI colors; wallpaper.lua supplies the active wallpaper background.
local wallpaper = package.loaded["config.wallpaper"]
require("config.syntax").apply(wallpaper and wallpaper.background or nil)
