return {
  -- Servers and formatters all come from Nix (home/dev.nix); :Mason only to look something up.
  -- (mason-tool-installer and mason-lspconfig, configured to do nothing, loaded mason's GitHub
  -- registry with every file opened)
  {
    "williamboman/mason.nvim",
    cmd = "Mason",
    build = ":MasonUpdate",
    opts = {},
  },

  -- Provides default server definitions (cmd, filetypes, root patterns).
  -- In Neovim 0.11+ we configure via vim.lsp.config() and enable via vim.lsp.enable()
  -- rather than require('lspconfig').server.setup().
  {
    "neovim/nvim-lspconfig",
    event = { "BufReadPre", "BufNewFile" },
    config = function()
      -- What blink.cmp can do, told to every server. This is blink's get_lsp_capabilities() written out:
      -- asking blink for it loaded blink (and LuaSnip) with every file instead of at the first InsertEnter
      local capabilities = vim.tbl_deep_extend("force", vim.lsp.protocol.make_client_capabilities(), {
        textDocument = {
          completion = {
            completionItem = {
              commitCharactersSupport = false,
              deprecatedSupport = true,
              documentationFormat = { "markdown", "plaintext" },
              insertReplaceSupport = true,
              insertTextModeSupport = { valueSet = { 1 } },
              labelDetailsSupport = true,
              preselectSupport = false,
              resolveSupport = { properties = { "documentation", "detail", "additionalTextEdits", "command", "data" } },
              snippetSupport = true,
              tagSupport = { valueSet = { 1 } },
            },
            completionList = { itemDefaults = { "commitCharacters", "editRange", "insertTextFormat", "insertTextMode", "data" } },
            contextSupport = true,
            insertTextMode = 1,
          },
        },
      })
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

      -- ltex_plus: grammar and style (LanguageTool, local) in prose files, German by default; <leader>ul switches the
      -- language, a file can say its own (`% LTeX: language=en-GB` in LaTeX, `<!-- LTeX: language=en-GB -->` in Markdown).
      -- Its code actions "add to dictionary", "disable rule", "hide false positive" are commands for the editor:
      -- handled here and kept in stdpath("data")/ltex.json, so they last.
      local ltex_file = vim.fn.stdpath("data") .. "/ltex.json"
      local function ltex_saved()
        local ok, data = pcall(function() return vim.json.decode(table.concat(vim.fn.readfile(ltex_file), "\n")) end)
        return ok and type(data) == "table" and data or {}
      end
      local function ltex_keep(kind, by_lang)
        local data = ltex_saved()
        data[kind] = data[kind] or {}
        for lang, items in pairs(by_lang) do
          data[kind][lang] = data[kind][lang] or {}
          for _, it in ipairs(items) do
            if not vim.tbl_contains(data[kind][lang], it) then table.insert(data[kind][lang], it) end
          end
        end
        vim.fn.mkdir(vim.fn.fnamemodify(ltex_file, ":h"), "p")
        vim.fn.writefile({ vim.json.encode(data) }, ltex_file)
        for _, c in ipairs(vim.lsp.get_clients({ name = "ltex_plus" })) do
          c.settings.ltex[kind] = data[kind]
          c:notify("workspace/didChangeConfiguration", { settings = c.settings })
        end
      end
      for cmd, kind in pairs({ ["_ltex.addToDictionary"] = "dictionary", ["_ltex.disableRules"] = "disabledRules",
                               ["_ltex.hideFalsePositives"] = "hiddenFalsePositives" }) do
        vim.lsp.commands[cmd] = function(command)
          local arg = command.arguments[1]
          ltex_keep(kind, arg.words or arg.ruleIds or arg.falsePositives or {})
        end
      end
      local saved = ltex_saved()
      vim.lsp.config("ltex_plus", {
        filetypes = { "markdown", "typst", "tex", "plaintex", "text", "mail", "gitcommit" },
        settings = {
          ltex = {
            language = "de-AT",
            motherTongue = "de-AT",
            completionEnabled = false,
            checkFrequency = "save", -- on every keystroke the JVM is busy all the time
            dictionary = saved.dictionary or {},
            disabledRules = saved.disabledRules or {},
            hiddenFalsePositives = saved.hiddenFalsePositives or {},
          },
        },
      })
      vim.keymap.set("n", "<leader>ul", function()
        local c = vim.lsp.get_clients({ name = "ltex_plus", bufnr = 0 })[1]
        if not c then return vim.notify("no grammar check in this file", vim.log.levels.WARN) end
        local order = { "de-AT", "en-GB", "fr" }
        local i = (vim.fn.index(order, c.settings.ltex.language) + 1) % #order + 1
        c.settings.ltex.language = order[i]
        c:notify("workspace/didChangeConfiguration", { settings = c.settings })
        vim.notify("grammar: " .. order[i])
      end, { desc = "Grammar language (de/en/fr)" })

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
      -- (glfw, libGL). direnv puts the project's nix shell into clangd's env,
      -- also when nvim was started elsewhere (pj, a launcher); a project
      -- without an allowed .envrc just gets a plain clangd.
      vim.lsp.config("clangd", {
        cmd = function(dispatchers, config)
          return vim.lsp.rpc.start({
            "bash", "-c",
            [[eval "$(direnv export bash 2>/dev/null)"
              exec clangd '--query-driver=/nix/store/*/bin/*g++*,/nix/store/*/bin/*gcc*']],
          }, dispatchers, { cwd = config.root_dir })
        end,
      })

      -- Enable all servers (gdscript connects to a running Godot on port 6005)
      vim.lsp.enable({
        "pyright", "clangd", "gopls", "bashls",
        "jsonls", "yamlls", "taplo", "lua_ls", "texlab", "tinymist", "ltex_plus", "asm_lsp",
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

}
