# Neovim Config Overview

Leader key = `Space`

---

## Navigation

| Key | Action |
|-----|--------|
| `<C-h/j/k/l>` | Move between splits |
| `<S-h>` / `<S-l>` | Previous / next buffer |
| `s` + 2 chars | Flash jump to any visible position |
| `S` | Flash select treesitter node |
| `<leader>e` | File explorer (netrw) |
| `<leader>1–4` | Jump to harpoon pinned file |
| `<leader>a` | Pin current file to harpoon |
| `<leader>A` | Open harpoon menu |

---

## Finding Things (fzf-lua)

| Key | Action |
|-----|--------|
| `<leader>ff` | Find files |
| `<leader>fg` | Live grep across project |
| `<leader>fb` | Open buffers |
| `<leader>fr` | Recent files |
| `<leader>fs` | LSP symbols in file |
| `<leader>fw` | LSP symbols in workspace |
| `<leader>fd` | Diagnostics in file |
| `<leader>ft` | Search TODO/FIXME/HACK comments |
| `<leader>th` | Pick colour theme |

---

## LSP

| Key | Action |
|-----|--------|
| `gd` | Go to definition |
| `gD` | Go to declaration |
| `gI` | Go to implementation |
| `gr` | References |
| `K` | Hover documentation |
| `<leader>rn` | Rename symbol |
| `<leader>ca` | Code action |
| `<leader>dd` | Diagnostic float |
| `<leader>dj` / `<leader>dk` | Next / prev diagnostic |

**Nix** uses nixd, which evaluates this flake: completion and `K` show the real NixOS and Home Manager options of this machine (the `hub.*` ones too) with type and description, `pkgs.*` with this system's overlays, and `lib.*`. The host is the machine's hostname (else the first in `hosts/`). Like nix, it only sees files git knows: `git add` a new module first. After `hub update`, `:LspRestart` picks up the new nixpkgs.

---

## Editing

| Key | Action |
|-----|--------|
| `gc` / `gcc` | Comment selection / line |
| `ys<motion><char>` | Add surround (`ysiw"` surrounds word with `"`) |
| `cs<old><new>` | Change surround (`cs"'` changes `"` to `'`) |
| `ds<char>` | Delete surround (`ds"` removes `"`) |
| `<A-j>` / `<A-k>` | Move line or selection up / down |
| `<` / `>` | Indent / dedent and stay in visual mode |
| `<leader>cf` | Format buffer manually |
| `<Esc>` | Clear search highlight |

---

## Completion

| Key | Action |
|-----|--------|
| `<Tab>` / `<S-Tab>` | Next / prev suggestion |
| `<Down>` / `<Up>` | Next / prev suggestion |
| `<S-Enter>` | Accept suggestion |
| `<C-Space>` | Open completion manually |
| `<C-e>` | Dismiss completion |
| `<C-b>` / `<C-f>` | Scroll docs up / down |

Snippets show up in the same list: type the prefix, `<S-Enter>` expands, `<Tab>` / `<S-Tab>` jump between the fields. Our own live in `config/nvim/snippets/` (`tex.json`, `nix.json`; register a new file in `package.json`), on top of friendly-snippets.

**Nix** (`nix.json`, shaped like this repo):

| Prefix | Expands to |
|--------|------------|
| `mod` / `modopt` / `hm` | system module · module with `hub.<name>` options and `enable` · Home Manager module with `live` |
| `imp` `opt` `enopt` `ilib` | `imports` · `lib.mkOption` (type choice) · `mkEnableOption` · `inherit (lib) …` |
| `mkif` `mkmerge` `mkdef` `mkforce` `optls` `optstr` | the `lib` helpers |
| `spkgs` `hpkgs` `prog` `progb` `serv` `servb` | system / home packages, `programs.x`, `services.x` |
| `svc` `timer` `usvc` `utimer` `hmtimer` `tmpf` | systemd services and timers (system, user, Home Manager), tmpfiles |
| `live` `cfgtext` `etc` | config file linked live from `config/`, written as text, in `/etc` |
| `huser` `osuser` `sops` `feat` | `config.hub.user.*`, `osConfig.hub.user.*`, a sops secret, a `features.nix` line |
| `exe` `pbin` `wsa` `wsb` `wrap` `callp` | `lib.getExe`, `${pkgs.x}/bin/x`, shell scripts, a `wrapProgram` wrapper, `callPackage` |
| `overlay` `ova` `fw` `envv` `assert` `ml` | overlay, `overrideAttrs`, firewall ports, session variable, assertion, `''` string |
| `flake` `devshell` `pony` | a flake, a devShell, a `ponytail:` comment |

friendly-snippets adds `if`, `let`, `with`, `inherit`, `pkg`, `mkd`, `meta`, `fetchFrom`, `fetchurl`, `hash`.

---

## Yank History (yanky)

| Key | Action |
|-----|--------|
| `p` / `P` | Paste after / before (tracked in history) |
| `<C-p>` / `<C-n>` | Cycle through previous yanks after pasting |

---

## Git

| Key | Action |
|-----|--------|
| `<leader>hj` / `<leader>hk` | Next / prev hunk |
| `<leader>hs` | Stage hunk |
| `<leader>hr` | Reset hunk |
| `<leader>hp` | Preview hunk |
| `<leader>hb` | Blame line (full) |
| `<leader>hd` | Diff this file |
| `<leader>gd` | Open full diff view (branch) |
| `<leader>gh` | File git history with diffs |
| `<leader>gq` | Close diff view |

---

## Refactoring (Python, C++ — visual select first)

| Key | Action |
|-----|--------|
| `<leader>rs` | Pick from available refactors |
| `<leader>rf` | Extract selection into function |
| `<leader>rv` | Extract selection into variable |
| `<leader>ri` | Inline variable back into usages |

---

## Testing (Python, Go)

| Key | Action |
|-----|--------|
| `<leader>tn` | Run nearest test |
| `<leader>tf` | Run all tests in file |
| `<leader>ts` | Toggle test summary panel |
| `<leader>to` | Toggle test output panel |
| `<leader>tx` | Stop running test |

---

## Jupyter / Notebooks (molten)

| Key | Action |
|-----|--------|
| `<leader>mi` | Initialise kernel |
| `<leader>ml` | Evaluate current line |
| `<leader>mr` | Re-evaluate cell |
| `<leader>mo` / `<leader>mh` | Show / hide output |
| `<leader>md` | Delete cell |
| `<leader>mv` | Evaluate visual selection |

---

## Session & UI

| Key | Action |
|-----|--------|
| `<leader>qs` | Restore session for current directory |
| `<leader>ql` | Restore last session (any directory) |
| `<leader>qd` | Don't save session on exit |
| `<leader>z` | Toggle zen mode |
| `<leader>us` / `<leader>uw` | Spelling / wrap on or off |
| `<leader>ul` | Grammar check language: German (Austria), English, French. The check (LanguageTool, offline) runs in Markdown, Typst, LaTeX and mail on every save; its code actions add a word to the dictionary or switch a rule off for good |
| `<leader>ov` | An older version of this file from the hourly snapshots, read only beside it as a diff (`do` takes a change, `q` closes) |
| `<leader>oh` / `<leader>os` / `<leader>oc` | ophub: hub menu, project status, quick capture |

---

## Documents: LaTeX, Typst, Markdown — the same keys

| Key | Action |
|-----|--------|
| `\ll` | Start / stop compiling; the PDF opens in zathura and redraws on every change. Markdown: open the live view (`mdview`), redrawn on every save |
| `\lv` | Show the PDF (LaTeX, Markdown: at the cursor's line) |
| `\le` | Show errors (quickfix) |
| `\lk` | Stop compiling |
| `\lc` | LaTeX: clean auxiliary files |
| `\lx` | Markdown: write the PDF beside the file |
| `<leader>mp` | Markdown: browser preview that scrolls along |
| `<leader>um` | Markdown: rendered in the buffer on/off |

LaTeX is vimtex (latexmk; `zathura_simple`, as zathura's window search needs X11). Typst is `typst watch` (`lua/config/docview.lua`): a `main.typ` in the folder or above it (inside the git project) is the document, so `\ll` in a chapter compiles the paper; its PDF lands beside it. Markdown opens in `mdview`, a viewer with zathura's keys that watches the file itself, so there is nothing to stop; only `\lx` makes a PDF (pandoc through Typst, no LaTeX). Typst writes no SyncTeX, so there is no forward search for it.

Prose files (Markdown, Typst, LaTeX, commit messages) wrap at words, `j`/`k` move by screen line, and spelling checks German and English (`z=` suggestions, `zg` adds a word).

---

## Auto-behaviours (no keybind needed)

- **Autopairs** — `(` → `()`, `"` → `""`, etc.
- **Format on save** — ruff (Python), clang-format (C/C++), stylua (Lua), prettier (JSON/YAML), shfmt (Bash), nixfmt (Nix)
- **Indent detection** — vim-sleuth reads the file and sets tab/space width automatically
- **Indent guides** — faint `│` lines show indentation levels
- **Git signs** — `│` / `_` / `~` in the gutter for added / deleted / changed lines
- **Colour preview** — hex codes like `#ff8c00` are shown with their actual colour as background
- **TODO highlighting** — `TODO`, `FIXME`, `HACK`, `NOTE` are highlighted in comments
- **Python environments** — pyright and the test runner use the project's `.venv` (found upward from the file, else `$VIRTUAL_ENV`), so a uv project's packages resolve and complete without direnv. A uv project without `.venv` gets `uv sync` when you open it; `uv add`/`uv remove` in a terminal restart pyright by themselves; `:UvSync` syncs and restarts by hand
- **Cross-file completions** — Python (pyright) works automatically; C++ needs `compile_commands.json` in project root (run `bear -- make` or enable in CMake)
