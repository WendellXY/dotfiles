{
  imports = [
    ../modules/darwin/cargo-maintenance.nix
    (import ../profiles/workstation.nix true)
  ];
  dotfiles.cargoMaintenance = {
    enable = true;
    scheduled = true;
    scratchDays = 1;
    pressureHours = 6;
  };
  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];
}
