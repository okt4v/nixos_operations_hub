return {
  {
    "nvim-neotest/neotest",
    dependencies = {
      "nvim-lua/plenary.nvim",
      "nvim-treesitter/nvim-treesitter",
      "nvim-neotest/nvim-nio",
      "nvim-neotest/neotest-python",
      "nvim-neotest/neotest-go",
    },
    keys = {
      { "<leader>tn", function() require("neotest").run.run() end,                       desc = "Run nearest test" },
      { "<leader>tf", function() require("neotest").run.run(vim.fn.expand("%")) end,     desc = "Run file tests" },
      { "<leader>ts", function() require("neotest").summary.toggle() end,                desc = "Test summary" },
      { "<leader>to", function() require("neotest").output_panel.toggle() end,           desc = "Test output" },
      { "<leader>tx", function() require("neotest").run.stop() end,                      desc = "Stop test" },
    },
    config = function()
      require("neotest").setup({
        adapters = {
          require("neotest-python")({
            runner = "pytest",
            python = function(root)
              -- the project's venv (uv's .venv), else the system python
              return require("config.pyenv").python(root)
            end,
          }),
          require("neotest-go"),
        },
      })
    end,
  },
}
