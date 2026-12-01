{
  description = "Versewall desktop lyrics";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs = { self, nixpkgs }:
    let
      eachSystem = nixpkgs.lib.genAttrs [ "x86_64-linux" "aarch64-linux" ];
    in {
      homeManagerModules.default = import ./home-module.nix { inherit self; };
      homeManagerModules.omanix = import ./home-module.nix { inherit self; omanix = true; };
      packages = eachSystem (system: {
        default = nixpkgs.legacyPackages.${system}.callPackage ./package.nix {};
      });
      devShells = eachSystem (system:
        let pkgs = nixpkgs.legacyPackages.${system}; in {
          default = pkgs.mkShell {
            inputsFrom = [ self.packages.${system}.default ];
            packages = with pkgs; [ sway grim xvfb-run xorg-server xcompmgr dbus ];
          };
        });
    };
}
