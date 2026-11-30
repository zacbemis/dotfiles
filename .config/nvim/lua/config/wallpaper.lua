local M = {}
local uv = vim.uv

local function read_background(path)
  local file = io.open(path, "r")
  if not file then return end
  local content = file:read("*a")
  file:close()
  local chunk = loadstring(content, "@" .. path)
  if not chunk then return end -- Wallust may still be writing the file.
  setfenv(chunk, {}) -- Generated palettes only need a table of literal colors.
  local ok, palette = pcall(chunk)
  if not ok or type(palette) ~= "table" then return end
  local color = palette.background
  if type(color) ~= "string" or not color:match("^#%x%x%x%x%x%x$") then return end
  return color:lower()
end

function M.reload(force)
  local path = M.path
  if not path then return false end
  local stat = uv.fs_stat(path)
  if not stat or stat.type ~= "file" then return false end

  -- Skip reading and parsing when the palette file has not changed.
  if not force and M.mtime
    and M.mtime.sec == stat.mtime.sec and M.mtime.nsec == stat.mtime.nsec then
    return true
  end

  local bg = read_background(path)
  if not bg then
    return false -- Keep current colors during partial writes.
  end

  local changed = force or M.background ~= bg
  M.mtime = stat.mtime
  M.background = bg
  vim.g.wallpaper_palette_file = path

  if changed then
    vim.cmd.colorscheme("dotfiles")
    vim.schedule(function()
      if vim.v.exiting == vim.NIL then vim.cmd.redraw() end
    end)
  end
  return true
end

function M.stop()
  if M.debounce then
    M.debounce:stop()
    M.debounce:close()
    M.debounce = nil
  end
  if M.watcher then
    M.watcher:stop()
    M.watcher:close()
    M.watcher = nil
  end
end

local function watch_file(path)
  local dir = vim.fs.dirname(path)
  local target = vim.fs.basename(path)
  if not uv.fs_stat(dir) then return end

  local watcher = uv.new_fs_event()
  if not watcher then return end
  local debounce = assert(uv.new_timer())
  local ok = watcher:start(dir, {}, function(err, filename)
    if err or (filename and filename ~= target) then return end
    if not M.debounce then return end
    M.debounce:stop()
    M.debounce:start(50, 0, vim.schedule_wrap(function()
      if vim.v.exiting == vim.NIL then M.reload() end
    end))
  end)
  if ok then
    M.watcher = watcher
    M.debounce = debounce
  else
    watcher:close()
    debounce:close()
  end
end

function M.setup(opts)
  opts = opts or {}
  M.stop()
  M.mtime = nil
  M.path = opts.path or (vim.fn.stdpath("config") .. "/lua/colors/wallust-colors.lua")

  -- Apply dotfiles theme once with the active Wallust background (if present).
  if not M.reload(true) then vim.cmd.colorscheme("dotfiles") end

  local group = vim.api.nvim_create_augroup("WallpaperColors", { clear = true })
  vim.api.nvim_create_autocmd("Signal", {
    group = group,
    pattern = "SIGUSR1",
    nested = true,
    callback = function() M.reload() end,
  })
  vim.api.nvim_create_autocmd("FocusGained", {
    group = group,
    callback = function() M.reload() end,
  })
  vim.api.nvim_create_autocmd("VimLeavePre", { group = group, callback = M.stop })
  vim.api.nvim_create_user_command("WallpaperReload", function()
    if not M.reload(true) then
      vim.notify("No valid Wallust palette found; keeping the current colors.", vim.log.levels.WARN)
    end
  end, { desc = "Reload the active Wallust wallpaper palette" })

  watch_file(M.path)
end

return M
