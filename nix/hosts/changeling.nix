{ lib, ... }:
{
  imports = [
    ../modules/darwin/cargo-maintenance.nix
    ../modules/darwin/store-maintenance.nix
    (import ../profiles/client.nix true)
  ];

  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];

  dotfiles.cargoMaintenance = {
    enable = true;
    scheduled = false;
    days = 30;
    budgetGiB = 250;
    sccacheGiB = 50;
  };
  home-manager.users.wendell.home.file.".cargo/config.toml".text = lib.mkAfter ''
    [net]
    git-fetch-with-cli = true
  '';
}
