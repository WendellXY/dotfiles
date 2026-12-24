{
  imports = [
    (import ../modules/darwin/agent-instructions.nix "tzeentch")
    ../modules/darwin/cargo-maintenance.nix
    ../modules/darwin/store-maintenance.nix
    (import ../profiles/workstation.nix true)
  ];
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
      harddisk = "never";
    };
  };
  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];
}
