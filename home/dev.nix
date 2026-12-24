# Editor tooling and global dev tools. Project libraries do NOT go here:
# they belong in the project's devshell (see templates/).
{ pkgs, unstable, ... }:

{
  home.packages = with pkgs; [
    # LSP servers (nvim needs these everywhere)
    pyright
    clang-tools
    gopls
    bash-language-server
    vscode-langservers-extracted
    yaml-language-server
    taplo
    lua-language-server
    texlab
    asm-lsp
    typescript-language-server
    typescript
    emmet-language-server
    nixd # Nix: options of this machine, pkgs, lib (config in nvim lsp.lua)
    tree-sitter # nvim-treesitter builds its parsers with it
    # Formatters
    stylua
    ruff
    prettier
    shfmt
    nixfmt
    shellcheck
    # Toolchains that are fine to have globally
    gcc
    gnumake
    cmake
    ninja
    gdb
    binutils
    pkg-config
    go
    nodejs
    uv
    # nvim's Python host: pynvim for molten-nvim, jupyter for its kernels
    (python3.withPackages (
      ps: with ps; [
        pynvim
        jupyter
        jupyter-client
      ]
    ))
    # Ops, for the machines that are not NixOS
    ansible
    opentofu
    kubectl
    k9s
    # Tools
    devenv
    unstable.claude-code # moves fast; stable lags ~100 versions
    unstable.rtk # shortens command output for Claude Code (hook in config/claude/hub)
    duckdb
    exercism # coding exercises with mentors' tests, offline (`learn` coding blocks)
    age
    sops
    texlive.combined.scheme-full
    pandoc # also `untex`
    typst # documents: `hub new typst`, `typst watch main.typ`
    tinymist # Typst in nvim: errors as you type, formatting (typstyle)
    ltex-ls-plus # grammar and style in prose (LanguageTool, offline): Markdown, Typst, LaTeX, mail
    llama-cpp # llama-server, needed by `untex`
  ];

  home.sessionVariables.GOPATH = "$HOME/.local/share/go";

  # German spelling for nvim (it ships English only): prose files spell in both (config/nvim autocmds.lua)
  xdg.dataFile."nvim/site/spell/de.utf-8.spl".source = pkgs.fetchurl {
    url = "https://ftp.nluug.nl/pub/vim/runtime/spell/de.utf-8.spl";
    sha256 = "1ld3hgv1kpdrl4fjc1wwxgk4v74k8lmbkpi1x7dnr19rldz11ivk";
  };
  xdg.dataFile."nvim/site/spell/de.utf-8.sug".source = pkgs.fetchurl {
    url = "https://ftp.nluug.nl/pub/vim/runtime/spell/de.utf-8.sug";
    sha256 = "0j592ibsias7prm1r3dsz7la04ss5bmsba6l1kv9xn3353wyrl0k";
  };
}
