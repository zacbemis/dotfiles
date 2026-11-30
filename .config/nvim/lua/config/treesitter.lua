local M = {}

M.parsers = {
  "bash",
  "c",
  "cpp",
  "cmake",
  "css",
  "fish",
  "html",
  "java",
  "javascript",
  "jsdoc",
  "json",
  "lua",
  "luadoc",
  "markdown",
  "markdown_inline",
  "python",
  "qmljs",
  "query",
  "regex",
  "rust",
  "toml",
  "tsx",
  "typescript",
  "vim",
  "vimdoc",
  "xml",
  "yaml",
  "diff",
  "git_config",
  "git_rebase",
  "gitcommit",
  "gitignore",
  "gitattributes",
}

local MAX_FILE_BYTES = 1024 * 1024 -- Skip Treesitter on files larger than 1 MiB.
local query_cache = {}

local function has_query(lang, name)
  local entry = query_cache[lang]
  if not entry then
    entry = {}
    query_cache[lang] = entry
  end
  if entry[name] == nil then
    entry[name] = vim.treesitter.query.get(lang, name) ~= nil
  end
  return entry[name]
end

local function is_large_file(buf)
  local name = vim.api.nvim_buf_get_name(buf)
  if name == "" then return false end
  local stat = vim.uv.fs_stat(name)
  return stat ~= nil and stat.size > MAX_FILE_BYTES
end

local TS_FOLD = "v:lua.vim.treesitter.foldexpr()"
local TS_INDENT = "v:lua.require'nvim-treesitter'.indentexpr()"

local function apply_folds(buf, lang)
  if not has_query(lang, "folds") then return end
  for _, win in ipairs(vim.fn.win_findbuf(buf)) do
    if not vim.wo[win].diff and (vim.wo[win].foldmethod ~= "expr" or vim.wo[win].foldexpr ~= TS_FOLD) then
      vim.wo[win].foldmethod = "expr"
      vim.wo[win].foldexpr = TS_FOLD
      vim.wo[win].foldlevel = 99 -- Start expanded, but preserve folds on later visits.
    end
  end
end

local function apply_indent(buf, lang)
  if vim.b[buf].personal_ts_indent or not has_query(lang, "indents") then return end
  vim.bo[buf].indentexpr = TS_INDENT
end

local function attach(buf, event_name)
  -- Leave plugin windows and unsupported filetypes on their existing settings.
  if not vim.api.nvim_buf_is_valid(buf) or vim.bo[buf].buftype ~= "" then return end
  local lang = vim.treesitter.language.get_lang(vim.bo[buf].filetype)
  if not lang then return end

  if vim.treesitter.highlighter.active[buf] then
    -- Built-in indent/*.vim can run after FileType; finalize indentexpr once on BufWinEnter.
    if event_name == "BufWinEnter" then
      apply_indent(buf, lang)
      vim.b[buf].personal_ts_indent = true
    end
    apply_folds(buf, lang)
    return
  end

  if is_large_file(buf) then return end
  if not pcall(vim.treesitter.start, buf, lang) then return end

  apply_indent(buf, lang)
  apply_folds(buf, lang)
end

local function ensure_tree_sitter_cli()
  if vim.fn.executable("tree-sitter") == 1 then return true end
  local mason_bin = vim.fn.stdpath("data") .. "/mason/bin"
  if vim.fn.executable(mason_bin .. "/tree-sitter") == 1 then
    vim.env.PATH = mason_bin .. ":" .. (vim.env.PATH or "")
    return true
  end
  return false
end

local function install_missing(ts)
  local ok_cfg, ts_config = pcall(require, "nvim-treesitter.config")
  local installed = {}
  if ok_cfg and type(ts_config.get_installed) == "function" then
    for _, name in ipairs(ts_config.get_installed("parsers")) do
      installed[name] = true
    end
  end
  local missing = {}
  for _, parser in ipairs(M.parsers) do
    if not installed[parser] then missing[#missing + 1] = parser end
  end
  if #missing == 0 then return end

  if not ensure_tree_sitter_cli() then
    vim.notify(
      "Treesitter: install tree-sitter-cli (or run :MasonInstall tree-sitter-cli) to build missing parsers.",
      vim.log.levels.WARN
    )
    return
  end

  -- Install only missing parsers asynchronously; activate them in already-open buffers.
  ts.install(missing):await(vim.schedule_wrap(function(err, success)
    if err or not success then
      vim.notify(
        "Treesitter: some parsers failed to install; check :TSLog. " .. tostring(err or ""),
        vim.log.levels.ERROR
      )
      return
    end
    query_cache = {}
    for _, buf in ipairs(vim.api.nvim_list_bufs()) do
      if vim.api.nvim_buf_is_loaded(buf) then
        attach(buf)
      end
    end
  end))
end

function M.setup()
  local ts = require("nvim-treesitter")
  ts.setup({ install_dir = vim.fn.stdpath("data") .. "/site" })

  local group = vim.api.nvim_create_augroup("PersonalTreesitter", { clear = true })
  vim.api.nvim_create_autocmd({ "FileType", "BufWinEnter" }, {
    group = group,
    callback = function(event) attach(event.buf, event.event) end,
  })
  vim.api.nvim_create_autocmd("User", {
    group = group,
    pattern = "LazyDone",
    once = true,
    callback = function() install_missing(ts) end,
  })
end

return M
