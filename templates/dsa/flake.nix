{
  # DSA practice: Python (pytest) and C++, with `solve` (see README.md).
  # `nixpkgs` resolves through the system registry: same versions as the system.
  inputs.nixpkgs.url = "nixpkgs";

  outputs =
    { nixpkgs, ... }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
    in
    {
      devShells.${system}.default = pkgs.mkShell {
        packages = with pkgs; [
          (python3.withPackages (ps: [ ps.pytest ]))
          gcc
          gdb
        ];
        shellHook = ''export PATH="$PWD/bin:$PATH"'';
      };
    };
}
