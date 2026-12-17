{
  imports = [
    ../modules/darwin/cargo-maintenance.nix
    (import ../profiles/workstation.nix true)
  ];
  dotfiles.cargoMaintenance = {
    enable = true;
    scheduled = true;
  };
  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];
}
