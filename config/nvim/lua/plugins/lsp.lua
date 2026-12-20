return {
  {
    "williamboman/mason.nvim",
    cmd = "Mason",
    build = ":MasonUpdate",
    opts = {},
  },

  -- All formatters are installed via Nix (home.packages), so no auto-install needed.
  -- mason-tool-installer is kept only for manual :MasonInstall usage.
  {
    "WhoIsSethDaniel/mason-tool-installer.nvim",
    dependencies = { "williamboman/mason.nvim" },
    event = "VeryLazy",
    opts = { ensure_installed = {} },
  },

  -- Provides default server definitions (cmd, filetypes, root patterns).
  -- In Neovim 0.11+ we configure via vim.lsp.config() and enable via vim.lsp.enable()
  -- rather than require('lspconfig').server.setup().
  {
    "neovim/nvim-lspconfig",
    dependencies = { "williamboman/mason.nvim" },
    event = { "BufReadPre", "BufNewFile" },
    config = function()
      -- Give blink.cmp capabilities to every server
      local capabilities = vim.lsp.protocol.make_client_capabilities()
      local ok, blink = pcall(require, "blink.cmp")
      if ok then
        capabilities = blink.get_lsp_capabilities(capabilities)
      end
      vim.lsp.config("*", { capabilities = capabilities })

      -- lua_ls: teach it the neovim runtime so it knows vim.* globals
      vim.lsp.config("lua_ls", {
        settings = {
          Lua = {
            runtime = { version = "LuaJIT" },
            workspace = {
              checkThirdParty = false,
              library = vim.api.nvim_get_runtime_file("", true),
            },
            diagnostics = { globals = { "vim" } },
            telemetry = { enable = false },
          },
        },
      })

      -- pyright: the project's own interpreter (uv's .venv), so its packages
      -- resolve and complete; see lua/config/pyenv.lua
      vim.lsp.config("pyright", {
        before_init = function(params, config)
          require("config.pyenv").before_init(params, config)
        end,
      })

      -- texlab: zathura forward search + chktex on save
      vim.lsp.config("texlab", {
        settings = {
          texlab = {
            build = {
              executable = "latexmk",
              args = { "-pdf", "-synctex=1", "-interaction=nonstopmode", "-file-line-error", "%f" },
              onSave = false,
            },
            forwardSearch = {
              executable = "zathura",
              args = { "--synctex-forward", "%l:1:%f", "%p" },
            },
            chktex = { onOpenAndSave = true, onEdit = false },
          },
        },
      })

      -- tinymist (Typst): formats with typstyle; the PDF comes from `typst watch`
      vim.lsp.config("tinymist", {
        settings = { formatterMode = "typstyle", exportPdf = "never" },
      })

      -- asm_lsp: also handle .nasm / .asm extensions
      vim.lsp.config("asm_lsp", {
        filetypes = { "asm", "vmasm", "nasm" },
      })

      -- nixd (Nix): completes and documents the real options of this machine,
      -- NixOS and Home Manager, and pkgs.* / lib.*, by evaluating the ophub
      -- flake. The flake is where config/nvim is linked from (hub.dir); the host
      -- is this machine's hostname if it is one of hosts/, else the first host.
      -- Like nix itself it sees only files git knows (git add a new module).
      local function nixd_settings()
        local repo = vim.fn.fnamemodify(vim.fn.resolve(vim.fn.stdpath("config")), ":h:h")
        if vim.fn.filereadable(repo .. "/flake.nix") == 0 then
          return { formatting = { command = { "nixfmt" } } }
        end
        local host = vim.fn.hostname()
        if vim.fn.isdirectory(repo .. "/hosts/" .. host) == 0 then
          host = nil
          for _, dir in ipairs(vim.fn.glob(repo .. "/hosts/*/features.nix", false, true)) do
            host = vim.fn.fnamemodify(dir, ":h:t")
            break
          end
        end
        local flake = string.format('(builtins.getFlake "%s")', repo)
        local settings = {
          nixpkgs = { expr = string.format("import %s.inputs.nixpkgs { }", flake) },
          formatting = { command = { "nixfmt" } },
        }
        if host then
          local sys = string.format('%s.nixosConfigurations."%s"', flake, host)
          settings.nixpkgs.expr = sys .. ".pkgs"
          settings.options = {
            nixos = { expr = sys .. ".options" },
            home_manager = { expr = sys .. ".options.home-manager.users.type.getSubOptions [ ]" },
          }
        end
        return settings
      end
      vim.lsp.config("nixd", { settings = { nixd = nixd_settings() } })

      -- clangd: let it query the Nix gcc-wrapper so it inherits libstdc++/glibc
      -- headers plus the -isystem paths Nix injects via NIX_CFLAGS_COMPILE
      -- (glfw, libGL). Requires nvim launched from a dir where direnv has
      -- loaded the nix shell (so NIX_CFLAGS_COMPILE is in clangd's env).
      vim.lsp.config("clangd", {
        cmd = { "clangd", "--query-driver=/nix/store/*/bin/*g++*,/nix/store/*/bin/*gcc*" },
      })

      -- Enable all servers (mason-lspconfig handles the mason-installed ones;
      -- gdscript is enabled manually — it connects to a running Godot on port 6005)
      vim.lsp.enable({
        "pyright", "clangd", "gopls", "bashls",
        "jsonls", "yamlls", "taplo", "lua_ls", "texlab", "tinymist", "asm_lsp",
        "html", "cssls", "ts_ls", "emmet_language_server",
        "nixd",
        "gdscript",
      })

      vim.diagnostic.config({
        virtual_text = true,
        signs = true,
        underline = true,
        update_in_insert = false,
        severity_sort = true,
      })
    end,
  },

  -- All LSP servers are installed via Nix (home.packages), so no auto-install needed.
  -- mason-lspconfig is kept only for the :Mason UI.
  {
    "williamboman/mason-lspconfig.nvim",
    dependencies = { "williamboman/mason.nvim", "neovim/nvim-lspconfig" },
    event = { "BufReadPre", "BufNewFile" },
    opts = {
      ensure_installed = {},
      automatic_enable = false,
    },
  },
}
