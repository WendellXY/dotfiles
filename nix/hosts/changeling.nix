{
  imports = [
    (import ../modules/darwin/agent-instructions.nix "changeling")
    ../modules/darwin/cargo-maintenance.nix
    ../modules/darwin/rime.nix
    ../modules/darwin/store-maintenance.nix
    (import ../profiles/client.nix true)
  ];

  dotfiles.cargoMaintenance = {
    enable = true;
    scheduled = false;
    days = 30;
    budgetGiB = 250;
    sccacheGiB = 50;
  };
}
