{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.dotfiles.storeMaintenance;
  tool = pkgs.writeShellScriptBin "nix-maintenance" ''
    export PATH="${config.nix.package}/bin:/usr/bin:/bin"
    export DOTFILES_KEEP_DAYS=${toString cfg.days}
    export DOTFILES_KEEP_GENERATIONS=${toString cfg.minimum}
    exec ${pkgs.python3}/bin/python3 -I ${./store_maintenance.py} "$@"
  '';
in
{
  options.dotfiles.storeMaintenance = {
    scheduled = lib.mkEnableOption "weekly Nix Store maintenance";
    days = lib.mkOption {
      type = lib.types.ints.positive;
      default = 30;
    };
    minimum = lib.mkOption {
      type = lib.types.ints.between 5 10000;
      default = 5;
    };
  };
  config = {
    environment.systemPackages = [ tool ];
    launchd.daemons.nix-maintenance = lib.mkIf cfg.scheduled {
      serviceConfig = {
        Label = "com.wendellxy.nix-maintenance";
        ProgramArguments = [
          "${tool}/bin/nix-maintenance"
          "--apply"
        ];
        StartCalendarInterval = {
          Weekday = 0;
          Hour = 3;
          Minute = 0;
        };
        ProcessType = "Background";
        LowPriorityIO = true;
        StandardOutPath = "/var/log/nix-maintenance.log";
        StandardErrorPath = "/var/log/nix-maintenance.log";
      };
    };
  };
}
