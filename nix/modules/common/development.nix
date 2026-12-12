{
  config,
  lib,
  pkgs,
  ...
}:
{
  options.dotfiles.manageRust = lib.mkEnableOption "Nix-managed rustup" // {
    default = true;
  };
  config.environment.systemPackages =
    with pkgs;
    [
      direnv
      git-lfs
      nix-prefetch-git
      nix-prefetch-github
      nixd
      nil
      nixfmt
      go
      lua
      luajit
      nodejs
      pnpm
      python3
      pipx
      ruby_3_3
      zig
      libarchive
      libyaml
    ]
    ++ lib.optional config.dotfiles.manageRust rustup;
}
