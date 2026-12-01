{ self, omanix ? false }:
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
  config = lib.mkIf cfg.enable ({
    home.packages = [ cfg.package ];
  } // (if omanix then {
    omanix.hyprland.extraAutostart = [ "${cfg.package}/bin/versewall --background" ];
  } else {
    systemd.user.services.versewall = {
      Unit = {
        Description = "Versewall wallpaper lyrics";
        PartOf = [ "graphical-session.target" ];
        After = [ "graphical-session-pre.target" ];
      };
      Service = {
        ExecStart = "${cfg.package}/bin/versewall --background";
        Restart = "on-failure";
        RestartSec = 3;
      };
      Install.WantedBy = [ "graphical-session.target" ];
    };
  }));
}
