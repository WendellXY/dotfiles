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
  sccache = pkgs.writeShellScriptBin "sccache" ''
    export SCCACHE_CACHE_SIZE="''${SCCACHE_CACHE_SIZE:-${toString cfg.sccacheGiB}G}"
    export SCCACHE_DIR="''${SCCACHE_DIR:-$HOME/Library/Caches/cargo-sccache}"
    if [ -z "$SCCACHE_SERVER_PORT" ] && [ -z "$SCCACHE_SERVER_UDS" ]; then
      # A disposable HOME may not have the macOS cache hierarchy yet.
      if [ ! -d "$HOME/Library/Caches" ]; then
        (umask 077; /bin/mkdir -p "$HOME/Library/Caches") || exit 1
      fi
      export SCCACHE_SERVER_UDS="$HOME/Library/Caches/cargo-sccache.sock"
    fi
    exec ${pkgs.sccache}/bin/sccache "$@"
  '';
  cargo = pkgs.writeShellScriptBin "cargo" ''
    exec ${pkgs.python3}/bin/python3 -I ${./cargo_workstation.py} ${pkgs.rustup}/bin/cargo "$@"
  '';
  tool = pkgs.writeShellScriptBin "cargo-maintenance" ''
    exec ${pkgs.python3}/bin/python3 -I ${./cargo_maintenance.py} \
      --days ${toString cfg.days} --scratch-days ${toString cfg.scratchDays} --budget ${toString cfg.budgetGiB} \
      --orphan-hours ${toString cfg.orphanHours} ${lib.optionalString cfg.immediateOrphansOverBudget "--immediate-orphans-over-budget"} \
      --pressure-hours ${toString cfg.pressureHours} --reserve ${toString cfg.reserveGiB} --logs ${toString cfg.logDays} "$@"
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
    enable = lib.mkEnableOption "cleanup of old Cargo artifacts in projects and temporary tasks";
    scheduled = lib.mkEnableOption "four-hourly system-wide Cargo maintenance";
    days = setting 14;
    scratchDays = setting 3;
    pressureHours = setting 24;
    orphanHours = setting 24;
    immediateOrphansOverBudget = lib.mkEnableOption "skip orphan idle time above the Cargo budget";
    sccacheGiB = setting 20;
    budgetGiB = setting 150;
    reserveGiB = setting 200;
    logDays = setting 30;
  };
  config = lib.mkIf cfg.enable {
    environment.systemPackages = [
      tool
      sccache
      (lib.hiPrio cargo)
    ];
    home-manager.users.${user}.home.file.".cargo/config.toml".text = ''
      [build]
      rustc-wrapper = "${sccache}/bin/sccache"

      [net]
      git-fetch-with-cli = true

      [profile.dev]
      debug = "line-tables-only"

      [profile.dev.package."*"]
      debug = 0

      [profile.test]
      debug = "line-tables-only"

      [profile.test.package."*"]
      debug = 0
    '';
    launchd.daemons.cargo-maintenance = lib.mkIf cfg.scheduled {
      command = "${tool}/bin/cargo-maintenance --apply";
      serviceConfig = {
        Label = "com.wendellxy.cargo-maintenance";
        UserName = user;
        EnvironmentVariables.HOME = home;
        ProcessType = "Background";
        LowPriorityIO = true;
        StartCalendarInterval = lib.genList (slot: {
          Hour = slot * 4;
          Minute = 0;
        }) 6;
      };
    };
  };
}
