{
  # `nixpkgs` resolves through the system registry: same versions as the
  # system, nothing extra to download. Run `nix flake update` to move it.
  inputs.nixpkgs.url = "nixpkgs";

  outputs =
    { nixpkgs, ... }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
    in
    {
      devShells.${system}.default = pkgs.mkShellNoCC {
        # nspire-gcc, nspire-g++, genzehn, make-prg, arm-none-eabi-gdb …
        packages = [
          (pkgs.callPackage ./ndless-sdk.nix { })
          pkgs.gnumake
          pkgs.xxd # a file as a C array
        ];
      };
    };
}
