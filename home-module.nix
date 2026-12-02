{ self }:
{ config, lib, pkgs, ... }:
let cfg = config.services.versewall; in {
  options.services.versewall = {
    enable = lib.mkEnableOption "Versewall wallpaper lyrics";
    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      description = "Versewall package to run in the graphical session.";
    };
  };
  config = lib.mkIf cfg.enable {
    home.packages = [ cfg.package ];
    omanix.hyprland.extraAutostart = [ "${cfg.package}/bin/versewall --background" ];
  };
}
