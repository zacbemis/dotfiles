return {
  {
    "nvim-lualine/lualine.nvim",
    lazy = false,
    config = function(_, opts)
      local line = require("lualine")
      line.setup(opts)
      vim.api.nvim_create_autocmd("User", {
        group = vim.api.nvim_create_augroup("PersonalStatusline", { clear = true }),
        pattern = "PersonalNavigationModeChanged",
        callback = function() line.refresh({ place = { "statusline" }, force = true }) end,
      })
    end,
    opts = {
      options = {
        theme = function()
          local function hex(name, attr)
            local hl = vim.api.nvim_get_hl(0, { name = name, link = false })
            return hl[attr] and string.format("#%06x", hl[attr]) or nil
          end
          local bg = hex("NvimTreeNormal", "bg") or hex("StatusLine", "bg")
          local fg = hex("Normal", "fg")
          local muted = hex("Comment", "fg") or fg
          local section_a = { fg = fg, bg = bg, gui = "bold" }
          local section_bc = { fg = fg, bg = bg }
          local mode = { a = section_a, b = section_bc, c = section_bc }
          local inactive = { a = { fg = muted, bg = bg }, b = { fg = muted, bg = bg }, c = { fg = muted, bg = bg } }
          return {
            normal = mode,
            insert = mode,
            visual = mode,
            replace = mode,
            command = mode,
            terminal = mode,
            inactive = inactive,
          }
        end,
        globalstatus = true,
        icons_enabled = false, -- Avoid unsupported font glyphs in the bottom bar.
        component_separators = "",
        section_separators = "",
      },
      sections = {
        lualine_a = { { function()
          local navigation = package.loaded["config.navigation_mode"]
          local label = navigation and navigation.label() or ""
          return label ~= "" and label or require("lualine.utils.mode").get_mode()
        end, padding = 1 } },
        lualine_b = { { "branch", padding = { left = 0, right = 1 } } },
        lualine_c = {
          {
            "filename",
            path = 1,
            shorting_target = 40,
            symbols = { modified = "[+]", readonly = "[RO]", unnamed = "[New file]" },
            padding = { left = 0, right = 1 },
          },
        },
        lualine_x = {
          {
            "diff",
            source = function()
              local status = vim.b.gitsigns_status_dict
              if status then
                return { added = status.added, modified = status.changed, removed = status.removed }
              end
            end,
            symbols = { added = "+", modified = "~", removed = "-" },
            padding = { left = 1, right = 0 },
          },
          {
            "diagnostics",
            sources = { "nvim_diagnostic" },
            sections = { "error", "warn" },
            symbols = { error = "E", warn = "W" },
            padding = { left = 1, right = 0 },
          },
        },
        lualine_y = { { "%S", padding = { left = 1, right = 0 } } },
        lualine_z = { { "location", padding = 1 } },
      },
      extensions = {
        {
          filetypes = { "NvimTree" },
          sections = {
            lualine_a = { { function() return "FILES" end, padding = 1 } },
            lualine_c = {
              {
                function()
                  local root = require("nvim-tree.api").tree.get_nodes()
                  local path = root and root.absolute_path or vim.fn.getcwd()
                  return vim.fn.fnamemodify(path, ":~")
                end,
                padding = { left = 0, right = 1 },
              },
            },
          },
        },
        "quickfix",
      },
    },
  },
}
