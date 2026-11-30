local M = {}
local location = require("config.explorer_state")

local function normal_windows(tab)
  local list = tab == nil and vim.api.nvim_list_wins() or vim.api.nvim_tabpage_list_wins(tab)
  local wins = {}
  for _, win in ipairs(list) do
    if vim.api.nvim_win_get_config(win).relative == "" then
      wins[#wins + 1] = win
    end
  end
  return wins
end

local function normalize_path(path)
  return vim.uv.fs_realpath(path) or vim.fs.normalize(vim.fn.fnamemodify(path, ":p"))
end

local function empty_buffer(buf)
  return vim.api.nvim_buf_is_valid(buf)
    and vim.api.nvim_buf_get_name(buf) == ""
    and not vim.bo[buf].modified
    and vim.bo[buf].buftype == ""
    and vim.bo[buf].filetype == ""
    and vim.deep_equal(vim.api.nvim_buf_get_lines(buf, 0, -1, false), { "" })
end

local function directory_buffer(buf, dir)
  if not (vim.api.nvim_buf_is_valid(buf)
    and not vim.bo[buf].modified
    and vim.bo[buf].buftype == ""
    and vim.bo[buf].filetype == ""
    and vim.deep_equal(vim.api.nvim_buf_get_lines(buf, 0, -1, false), { "" })) then
    return false
  end
  local name = vim.api.nvim_buf_get_name(buf)
  return name ~= "" and vim.fn.isdirectory(name) == 1 and normalize_path(name) == dir
end

local function open_in_place(buf, path, replace_buf)
  local was_listed = vim.api.nvim_buf_is_valid(buf) and vim.bo[buf].buflisted
  -- Unlist the placeholder before nvim-tree draws so bufferline never flashes [No Name].
  if was_listed then vim.bo[buf].buflisted = false end
  local ok, err = pcall(M.open, { current_window = true, path = path })
  if not ok then
    if was_listed and vim.api.nvim_buf_is_valid(buf) then vim.bo[buf].buflisted = true end
    error(err, 0)
  end
  -- Remove only the unused placeholder (or startup directory buffer), never unsaved text.
  if vim.api.nvim_get_current_buf() ~= buf and (replace_buf or empty_buffer(buf)) then
    vim.api.nvim_buf_delete(buf, { force = false })
  elseif was_listed and vim.api.nvim_buf_is_valid(buf) and vim.bo[buf].filetype ~= "NvimTree" then
    vim.bo[buf].buflisted = true
  end
end

function M.open(opts)
  local tree = require("nvim-tree.api").tree
  opts = vim.tbl_extend("force", {}, opts or {})
  if tree.is_visible() then
    tree.open(opts)
    location.remember()
    return
  end
  local root = tree.get_nodes()
  if root and not opts.path and vim.fn.isdirectory(root.absolute_path) ~= 1 then opts.path = vim.fn.getcwd() end
  local saved = location.location(opts.path or (root and root.absolute_path))
  if not root and not opts.path and saved then opts.path = saved.root end
  tree.open(opts)
  -- nvim-tree restores its row cursor at the end of open(); resolve our path
  -- only afterwards, when the full-screen/sidebar layout is ready.
  if not opts.find_file then location.restore(saved) end
  location.remember()
end

function M.open_file(node)
  local api = require("nvim-tree.api")
  -- replace_tree_buffer abandons the tree window without saving its
  -- cursor. Capture the selected path before opening the file.
  location.remember()
  if #normal_windows(0) == 1 then
    api.node.open.replace_tree_buffer(node)
  else
    api.node.open.edit(node)
  end
end

function M.open_workspace_tab(path)
  require("nvim-tree.api")
  vim.cmd.tabnew()
  vim.cmd.tcd({ args = { path }, magic = { file = false, bar = false } })
  open_in_place(vim.api.nvim_get_current_buf(), path)
end

function M.toggle()
  local api = require("nvim-tree.api")
  local wins = normal_windows(0)
  if api.tree.is_visible() then
    -- Closing a lone tree would make Neovim invent an empty editor buffer.
    -- Only hide the tree when there is another real window to return to.
    for _, win in ipairs(wins) do
      if vim.bo[vim.api.nvim_win_get_buf(win)].filetype ~= "NvimTree" then
        location.remember()
        api.tree.toggle()
        return
      end
    end
    api.tree.focus()
    return
  end

  local buf = vim.api.nvim_get_current_buf()
  if #wins == 1 and empty_buffer(buf) then
    -- Recover an empty window left by a direct :NvimTreeClose, too.
    open_in_place(buf)
  else
    M.open()
  end
end

local function after_last_file()
  if vim.v.exiting ~= vim.NIL or vim.fn.getcmdwintype() ~= "" then return end
  local wins = normal_windows(0)
  local target, buf
  for _, win in ipairs(wins) do
    local candidate = vim.api.nvim_win_get_buf(win)
    if empty_buffer(candidate) and vim.bo[candidate].buflisted then
      target, buf = win, candidate
      break
    end
  end
  if not target then return end

  -- Keep other open files and deliberately created buffers, including unsaved
  -- unnamed files. A normal :enew does not trigger this close-file handler.
  for _, other in ipairs(vim.api.nvim_list_bufs()) do
    if other ~= buf and vim.bo[other].buflisted and vim.bo[other].buftype == "" then return end
  end
  -- Don't disturb a placeholder shared with another tab's layout.
  for _, tab in ipairs(vim.api.nvim_list_tabpages()) do
    if tab ~= vim.api.nvim_get_current_tabpage() then
      for _, win in ipairs(normal_windows(tab)) do
        if vim.api.nvim_win_get_buf(win) == buf then return end
      end
    end
  end

  local api = require("nvim-tree.api")
  -- A sidebar must be closed before replacing the editor window with the tree.
  if api.tree.is_visible() then
    location.remember()
    api.tree.close()
  end
  if not vim.api.nvim_win_is_valid(target) then return end
  vim.api.nvim_set_current_win(target)
  for _, win in ipairs(normal_windows(0)) do
    if win ~= target and vim.api.nvim_win_get_buf(win) == buf then
      vim.api.nvim_win_close(win, false)
    end
  end
  open_in_place(buf)
end

-- nvim-tree's stock padding omits branches for root children and uses spaces
-- after non-final siblings. Override only padding so every node gets a ├─/└─
-- branch; normal rendering, icons, highlights, and node navigation stay intact.
function M.setup_branches()
  local padding = require("nvim-tree.renderer.components.padding")
  if padding.dotfiles_branches then return end
  padding.dotfiles_branches = true
  local config = require("nvim-tree.config")
  local original = padding.get_indent_markers
  padding.get_indent_markers = function(depth, idx, count, node, markers, early_stop)
    local renderer = config.g.renderer
    if not renderer.indent_markers.enable then
      return original(depth, idx, count, node, markers, early_stop)
    end
    local level = depth + 1 -- Connect direct children to the visible root too.
    local width = math.max(renderer.indent_width, 2)
    local icons = renderer.indent_markers.icons
    markers[level] = idx ~= count
    local parts = { " " } -- One-cell inset from the window edge.
    for i = 1, level - (early_stop or 0) do
      if i == level then
        parts[#parts + 1] = (idx == count and icons.corner or icons.item)
          .. icons.bottom .. string.rep(" ", width - 2) .. " " -- Small branch/icon gap.
      else
        parts[#parts + 1] = (markers[i] and icons.edge or icons.none) .. string.rep(" ", width - 1)
      end
    end
    return { str = table.concat(parts), hl = { "NvimTreeIndentMarker" } }
  end
end

function M.setup()
  location.setup()
  local group = vim.api.nvim_create_augroup("StartupExplorer", { clear = true })
  local reading_stdin = false
  vim.api.nvim_create_autocmd("StdinReadPre", {
    group = group,
    callback = function() reading_stdin = true end,
  })
  vim.api.nvim_create_autocmd("VimEnter", {
    group = group,
    once = true,
    callback = function()
      -- Leave explicit files, stdin, sessions, and multi-window layouts alone.
      if reading_stdin or vim.v.this_session ~= "" or #normal_windows() ~= 1 then return end
      local argc = vim.fn.argc()
      local buf = vim.api.nvim_get_current_buf()
      if argc == 0 then
        if empty_buffer(buf) then open_in_place(buf) end
      elseif argc == 1 then
        local arg = vim.fn.argv(0)
        if vim.fn.isdirectory(arg) == 1 then
          local dir = normalize_path(arg)
          if directory_buffer(buf, dir) or empty_buffer(buf) then
            open_in_place(buf, dir, true)
          end
        end
      end
    end,
  })
  vim.api.nvim_create_autocmd("BufDelete", {
    group = group,
    desc = "Return to the full-window explorer after closing the last file",
    callback = function(event)
      if vim.bo[event.buf].buflisted and vim.bo[event.buf].buftype == "" and not empty_buffer(event.buf) then
        -- :bdelete must finish selecting/creating its replacement buffer first.
        vim.schedule(after_last_file)
      end
    end,
  })
end

return M
