return {
  {
    "nvim-treesitter/nvim-treesitter",
    branch = "main",
    lazy = false, -- The current Treesitter API does not support lazy loading.
    build = ":TSUpdate",
    config = function()
      require("config.treesitter").setup()
    end,
  },
}
