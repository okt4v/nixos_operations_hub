{
  description = "NixOS operations hub";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";
    home-manager = {
      url = "github:nix-community/home-manager/release-26.11";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    zen-browser = {
      url = "github:0xc000022070/zen-browser-flake";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    nix-flatpak.url = "github:gmodena/nix-flatpak";
    sops-nix = {
      url = "github:Mic92/sops-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    lanzaboote = {
      url = "github:nix-community/lanzaboote";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    nix-index-database = {
      url = "github:nix-community/nix-index-database";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    inputs@{ self, nixpkgs, ... }:
    let
      inherit (nixpkgs) lib;
      # Every directory in hosts/ is a host. Adding a machine = adding a directory.
      pkgs = nixpkgs.legacyPackages.x86_64-linux;
      hosts = builtins.attrNames (
        lib.filterAttrs (_: type: type == "directory") (builtins.readDir ./hosts)
      );
      system =
        name: hubBase:
        lib.nixosSystem {
          specialArgs = { inherit inputs hubBase; };
          modules = [
            ./hosts/${name}/default.nix
            ./modules/branding.nix # the name and the logo
            {
              networking.hostName = name;
              # the commit it was built from: `upd` compares it with the checkout
              system.configurationRevision = self.rev or self.dirtyRev or null;
            }
          ];
        };
      # a workstation host also has <host>-base: what the installer puts on the
      # disk; its first boot builds the full system (modules/workstation.nix)
      workstations = lib.filter (
        name: lib.hasInfix "modules/workstation.nix" (builtins.readFile ./hosts/${name}/default.nix)
      ) hosts;
    in
    {
      nixosConfigurations =
        lib.genAttrs hosts (name: system name false)
        // lib.listToAttrs (map (name: lib.nameValuePair "${name}-base" (system name true)) workstations);

      # `hub check`: every host must evaluate (flake check does that itself),
      # every script must pass shellcheck, the Python ruff and its own tests.
      checks.x86_64-linux.scripts =
        pkgs.runCommand "shellcheck-scripts" { nativeBuildInputs = [ pkgs.shellcheck ]; }
          ''
            shellcheck --severity=warning ${./bin}/* ${./config/sway/scripts}/*.sh ${./hosts/iso/hub-install.sh}
            # the modes have no shebang: they are sourced by bin/mode
            shellcheck -s bash --severity=warning ${./config/mode}/*.sh
            touch $out
          '';

      # the small tools with invented data (bin/check-tools), and every key binding described
      checks.x86_64-linux.tools =
        pkgs.runCommand "check-tools"
          {
            nativeBuildInputs = with pkgs; [ bash coreutils findutils gnugrep gnused gawk jq util-linux python3 git ];
          }
          ''
            cp -r ${./.}/. repo && chmod -R u+w repo
            export HOME=$TMPDIR/home
            mkdir -p $HOME
            patchShebangs repo/bin repo/config/sway/scripts
            repo/bin/check-tools
            touch $out
          '';

      checks.x86_64-linux.python =
        pkgs.runCommand "check-python" { nativeBuildInputs = [ pkgs.python3 pkgs.ruff pkgs.taskwarrior3 (pkgs.callPackage ./pkgs/luna.nix { }) ]; }
          ''
            export HOME=$TMPDIR/home
            mkdir -p $HOME repo
            cp -r ${./config} repo/config
            ruff check --no-cache --select E4,E7,E9,F repo/config ${./modules}
            python3 -B repo/config/day/day.py test
            python3 -B repo/config/bkmarker/cli.py test
            python3 -B repo/config/learn/check.py
            python3 -B repo/config/nspire/cli.py test
            touch $out
          '';
    };
}
