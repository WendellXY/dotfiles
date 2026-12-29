{
  imports = [
    (import ../modules/darwin/agent-instructions.nix "tzeentch")
    ../modules/darwin/cargo-maintenance.nix
    ../modules/darwin/inferrax.nix
    ../modules/darwin/store-maintenance.nix
    (import ../profiles/workstation.nix true)
  ];
  dotfiles.inferrax = {
    enable = true;
    host = "10.144.144.6";
    port = 11435;
    model = "mlx-community/Qwen3.5-9B-4bit";
    maxModelLen = 8192;
    concurrency = 4;
    thinking = "off";
  };
  dotfiles.cargoMaintenance = {
    enable = true;
    scheduled = true;
    scratchDays = 1;
    pressureHours = 6;
    orphanHours = 1;
    immediateOrphansOverBudget = true;
    sccacheGiB = 50;
  };
  dotfiles.storeMaintenance = {
    scheduled = true;
    days = 14;
  };
  power = {
    restartAfterPowerFailure = true;
    sleep = {
      computer = "never";
      display = "never";
      harddisk = "never";
    };
  };
  system.defaults.CustomSystemPreferences."/Library/Preferences/com.apple.RemoteManagement" = {
    RestoreMachineState = false;
  };
  system.activationScripts.postActivation.text = ''
    launchctl asuser "$(id -u tzeentch)" sudo -u tzeentch --set-home /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0
  '';
}
