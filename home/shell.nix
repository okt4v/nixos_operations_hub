# Shell, terminal multiplexer, git.
{
  config,
  lib,
  osConfig,
  pkgs,
  ...
}:

let
  cfg = "${osConfig.hub.dir}/config";
in
{
  # zsh and tmux only source the live files, so edits apply to the next shell.
  programs.zsh = {
    enable = true;
    autosuggestion.enable = true;
    # compinit audits every completion folder at each start (half of zsh's startup); -C skips that
    # while the folders (fpath, nix store paths) are the ones the dump was made from, so an update
    # with new completions still rebuilds it
    completionInit = ''
      autoload -U compinit
      () {
        local dump=''${ZDOTDIR:-$HOME}/.zcompdump stamp=''${ZDOTDIR:-$HOME}/.zcompdump.fpath
        if [[ -s $dump && -f $stamp && "$(<$stamp)" == "$fpath" ]]; then
          compinit -C -d $dump
        else
          compinit -d $dump && print -r -- "$fpath" >| $stamp
        fi
      }
    '';
    syntaxHighlighting.enable = true;
    initContent = ''
      source ${cfg}/zsh/init.zsh
      source ${cfg}/zsh/aliases.zsh
      # Completions for 1000+ commands (carapace), shown in the fzf-tab menu
      export CARAPACE_BRIDGES='zsh,bash'
      # carapace escapes its values once more for _describe, which only undoes
      # that when it groups matches; fzf-tab turns grouping off (`my\\ file`
      # instead of `my\ file`), so undo it before _describe gets them.
      source <(${pkgs.carapace}/bin/carapace _carapace zsh | sed '/_describe -t/i\
        local match=() mbegin=() mend=()\
        zstyle -T ":completion:''${curcontext}:''${tag}" list-grouped ||\
          valuesArr=("''${(@)valuesArr//(#b)\\\\(?)/$match[1]}")')
      # ls (lsd): carapace finds nothing inside folders with a space in the name
      compdef _lsd lsd
      # the hub's own commands (bin/), from their usage lines
      source ${cfg}/zsh/complete.zsh
      # Tab completion as a fuzzy menu (must load after compinit)
      source ${pkgs.zsh-fzf-tab}/share/fzf-tab/fzf-tab.plugin.zsh
    '';
  };

  programs.tmux = {
    enable = true;
    keyMode = "vi";
    # Sessions (windows, panes, working directories) are saved every 10
    # minutes and restored when tmux starts after a reboot.
    plugins = with pkgs.tmuxPlugins; [
      resurrect
      {
        plugin = continuum;
        extraConfig = ''
          set -g @continuum-restore 'on'
          set -g @continuum-save-interval '10'
        '';
      }
    ];
    extraConfig = ''
      source-file ${cfg}/tmux/tmux.conf
      source-file ${cfg}/tmux/keybindings.conf
      source-file ${config.xdg.configHome}/pal/current/tmux.conf
      # continuum saves from the status line, which the palette just set anew: without this nothing was saved
      set -ga status-right "#(${pkgs.tmuxPlugins.continuum}/share/tmux-plugins/continuum/scripts/continuum_save.sh)"
    '';
  };

  # The word keys for readline programs (bash, python, psql...), as zsh has them in init.zsh
  programs.readline = {
    enable = true;
    bindings = {
      "\\e[127;5u" = "backward-kill-word"; # Ctrl+Backspace (kitty, see home/desktop.nix)
      "\\e[3;5~" = "kill-word"; # Ctrl+Delete
      "\\e[1;5D" = "backward-word"; # Ctrl+Left
      "\\e[1;5C" = "forward-word"; # Ctrl+Right
    };
  };

  xdg.configFile."nvim".source = config.lib.file.mkOutOfStoreSymlink "${cfg}/nvim";
  # Claude Code knows this system wherever it runs: the repo's skill, live-linked
  home.file.".claude/skills/ophub".source =
    config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/.claude/skills/ophub";

  # its search agent, on Haiku instead of the chat's model
  home.file.".claude/agents/Explore.md".source =
    config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/.claude/agents/Explore.md";

  # feature computeruse: how Claude uses the screen (`computer` refuses without it)
  home.file.".claude/skills/computer" = lib.mkIf (osConfig.hub.features.computeruse or false) {
    source = config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/.claude/skills/computer";
  };

  # and the school one: any AI session knows the lessons and tests (`learn brief`)
  home.file.".claude/skills/school".source =
    config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/.claude/skills/school";
  xdg.configFile."opencode/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/.claude/skills/school/SKILL.md";

  # OpenCode's models include OmniRoute (feature freeai)
  xdg.configFile."opencode/opencode.json".source =
    config.lib.file.mkOutOfStoreSymlink "${cfg}/opencode/opencode.json";

  # Shell history with directory and exit-code context. Initialised from
  # config/zsh/init.zsh; local only until a sync server exists.
  programs.atuin = {
    enable = true;
    enableZshIntegration = false;
    settings = {
      auto_sync = false;
      update_check = false;
      filter_mode = "directory";
      style = "compact";
      inline_height = 20;
    };
  };

  programs.taskwarrior = {
    enable = true;
    package = pkgs.taskwarrior3;
    config."hooks.location" = "~/.config/task/hooks";
  };

  # Every task has a deadline: taskwarrior refuses one added without `due:`, and
  # taking the deadline off a pending task. (`day add t ... friday`, `cap`, `triage`
  # and the day window give every task its own.)
  xdg.configFile."task/hooks/on-add.deadline" = {
    executable = true;
    text = ''
      #!/bin/sh
      read -r t
      if printf '%s' "$t" | ${pkgs.jq}/bin/jq -e '.due or .status != "pending"' >/dev/null; then
        printf '%s\n' "$t"
        exit 0
      fi
      echo "every task needs a deadline: task add <what> due:friday (or due:2026-12-20, due:eow)"
      exit 1
    '';
  };
  xdg.configFile."task/hooks/on-modify.deadline" = {
    executable = true;
    text = ''
      #!/bin/sh
      read -r old
      read -r new
      if printf '%s\n%s' "$old" "$new" | ${pkgs.jq}/bin/jq -s -e '.[1].due or (.[0].due | not) or .[1].status != "pending"' >/dev/null; then
        printf '%s\n' "$new"
        exit 0
      fi
      echo "a task keeps its deadline: move it (due:friday) instead of removing it"
      exit 1
    '';
  };

  programs.direnv = {
    enable = true;
    nix-direnv.enable = true;
  };

  # lazygit: delta first, `|` switches the diff to difftastic and back
  programs.lazygit = {
    enable = true;
    settings.git.diffRenderers = [
      {
        name = "delta";
        command = "delta --paging=never";
      }
      {
        name = "difftastic";
        type = "extDiff";
        command = "difft --color=always";
      }
    ];
  };

  programs.delta = {
    enable = true;
    enableGitIntegration = true;
  };

  programs.git = {
    enable = true;
    # Identity by folder. Create the two files with a [user] section
    # (name, email, signingkey); until then the default identity applies.
    includes = [
      {
        condition = "gitdir:~/dev/work/";
        path = "~/.config/git/work";
      }
      {
        condition = "gitdir:~/doc/work/";
        path = "~/.config/git/work";
      }
      {
        condition = "gitdir:~/doc/school/";
        path = "~/.config/git/school";
      }
    ];
    settings = {
      user.name = osConfig.hub.user.git.name;
      user.email = osConfig.hub.user.git.email;
      init.defaultBranch = "main";
      # Commits are signed with the SSH key (served by KeePassXC's agent).
      gpg.format = "ssh";
      user.signingkey = "~/.ssh/id_ed25519.pub";
      commit.gpgsign = true;
      tag.gpgsign = true;
      # One global pre-commit hook for every repository, see below.
      core.hooksPath = "~/.config/git/hooks";
      alias = {
        st = "status -sb";
        lg = "log --oneline --graph --decorate --all";
        undo = "reset --soft HEAD~1";
        pushf = "push --force-with-lease";
        aliases = "config --get-regexp alias";
        # difftastic: diffs by syntax, so a reformat or a moved block is not a wall of red and green
        dft = "-c diff.external=difft diff";
        dlog = "-c diff.external=difft log -p --ext-diff";
        dshow = "-c diff.external=difft show --ext-diff";
        # git wt <branch>: new worktree next to the repo, on a new branch
        wt = "!f() { git worktree add \"../$(basename \"$PWD\")-$1\" -b \"$1\"; }; f";
      };
    };
  };

  # Blocks commits that contain something that looks like a credential, then
  # hands over to the repository's own pre-commit hook if it has one.
  xdg.configFile."git/hooks/pre-commit" = {
    executable = true;
    text = ''
      #!/bin/sh
      gitleaks git --pre-commit --staged --redact --no-banner || {
        echo "gitleaks: possible secret staged. If it is a false positive: git commit --no-verify" >&2
        exit 1
      }
      hook=$(git rev-parse --git-dir)/hooks/pre-commit
      [ -x "$hook" ] && exec "$hook" "$@"
      exit 0
    '';
  };

  home.packages = with pkgs; [
    gitleaks
    gh
    gh-dash
    gocryptfs
    libsecret # secret-tool, used by `vault`
    zoxide
    carapace
    fzf
    sshfs # hub ssh files: a machine's files in the file manager
    wakeonlan # hub ssh wake
    lsd
    bat
    ripgrep
    fd
    jq
    tree
    yazi
    difftastic # git dft|dlog|dshow, lazygit's second diff (`|`)
    glow
    fastfetch
    tldr
    navi
    ncdu
    trash-cli # `del`
    qrencode # `qr`
    zip
    unzip
    psmisc
    p7zip
  ];
}
