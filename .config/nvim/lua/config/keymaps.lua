local map = vim.keymap.set
require("config.lsp_actions").setup()

-- Open an editable history split with :: without delaying a single :.
map("c", ":", function()
  if vim.fn.getcmdtype() == ":" and vim.fn.getcmdline() == "" and vim.fn.getcmdwintype() == "" then
    return "<C-c><Cmd>lua require('config.command_history').open()<CR>"
  end
  return ":"
end, { expr = true, desc = "Open command history from an empty command line" })
map("c", "<CR>", function()
  if vim.fn.getcmdtype() ~= ":" then return "<CR>" end
  local line = vim.fn.getcmdline()
  if not line:find("!", 1, true) or not require("config.tasks.shell_command").accepts(line) then
    return "<CR>"
  end
  -- Expression mappings run under textlock, so start the task after leaving the command line.
  vim.schedule(function() require("config.tasks.shell_command").run(line) end)
  return "<C-c>"
end, { expr = true, desc = "Run :!command in the background" })

map("n", "<leader>cd", function()
  require("config.code_navigation").diagnostics(false)
end, { desc = "Navigate diagnostics (n/N, Esc exits)" })
map("n", "<leader>ce", function()
  require("config.code_navigation").diagnostics(true)
end, { desc = "Navigate errors (n/N, Esc exits)" })
map("n", "<leader>cg", function()
  require("config.code_navigation").git()
end, { desc = "Navigate Git hunks (n/N, Esc exits)" })

map("n", "<Esc>", "<cmd>nohlsearch<CR>", { desc = "Clear search highlighting" })
map("n", "<leader>w", "<cmd>write<CR>", { desc = "Save file" })
map("n", "<leader>q", function()
  local review = require("config.git_review")
  if review.is_active() then review.close() else vim.cmd.bdelete() end
end, { desc = "Close file buffer / Git review tab" })
map("n", "<leader>e", function()
  if require("config.git_review").toggle_sidebar() then return end
  require("config.explorer").toggle()
end, { desc = "Toggle sidebar / keep full-window explorer" })
map("n", "<leader>k", function()
  require("config.tab_navigation").enter()
end, { desc = "Focus file tab bar" })

-- Move between split windows; at the top, Ctrl-k focuses the file tab bar.
map("n", "<C-h>", "<C-w>h", { desc = "Go to left window" })
map("n", "<C-j>", "<C-w>j", { desc = "Go to lower window" })
map("n", "<C-k>", function()
  if vim.fn.winnr("k") ~= vim.fn.winnr() then
    vim.cmd.wincmd("k")
  else
    require("config.tab_navigation").enter()
  end
end, { desc = "Go to upper window / file tab bar" })
map("n", "<C-l>", "<C-w>l", { desc = "Go to right window" })
map("n", "<leader>sv", "<cmd>vsplit<CR>", { desc = "Vertical split" })
map("n", "<leader>sh", "<cmd>split<CR>", { desc = "Horizontal split" })

map("n", "<leader>h", "<cmd>tabprevious<CR>", { desc = "Previous tab" })
map("n", "<leader>l", "<cmd>tabnext<CR>", { desc = "Next tab" })
map("n", "<S-h>", function()
  if require("config.git_review").fold(false) then return end
  vim.cmd.BufferLineCyclePrev()
end, { desc = "Previous file tab / collapse Git diff context" })
map("n", "<S-l>", function()
  if require("config.git_review").fold(true) then return end
  vim.cmd.BufferLineCycleNext()
end, { desc = "Next file tab / expand Git diff context" })

-- Neovim 0.12 provides native [b / ]b buffer cycling with count support.

-- Keep the selection when changing indentation.
map("v", "<", "<gv", { desc = "Indent left" })
map("v", ">", ">gv", { desc = "Indent right" })
