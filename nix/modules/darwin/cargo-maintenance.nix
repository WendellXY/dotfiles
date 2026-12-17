{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.dotfiles.cargoMaintenance;
  user = config.system.primaryUser;
  home = config.users.users.${user}.home;
  tool = pkgs.writeShellScriptBin "cargo-maintenance" ''
    exec ${pkgs.python3}/bin/python3 -I ${./cargo_maintenance.py} \
      --days ${toString cfg.days} --scratch-days ${toString cfg.scratchDays} --budget ${toString cfg.budgetGiB} \
      --reserve ${toString cfg.reserveGiB} --logs ${toString cfg.logDays} "$@"
  '';
  setting =
    default:
    lib.mkOption {
      inherit default;
      type = lib.types.ints.positive;
    };
in
{
  options.dotfiles.cargoMaintenance = {
    enable = lib.mkEnableOption "daily cleanup of old Cargo artifacts in projects and temporary tasks";
    days = setting 14;
    scratchDays = setting 3;
    budgetGiB = setting 150;
    reserveGiB = setting 200;
    logDays = setting 30;
  };
  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ tool ];
    launchd.daemons.cargo-maintenance = {
      command = "${tool}/bin/cargo-maintenance --apply";
      serviceConfig = {
        Label = "com.wendellxy.cargo-maintenance";
        UserName = user;
        EnvironmentVariables.HOME = home;
        ProcessType = "Background";
        LowPriorityIO = true;
        StartCalendarInterval = {
          Hour = 4;
          Minute = 0;
        };
      };
    };
  };
}
