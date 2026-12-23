{ pkgs, lib, ... }:
{
  environment.systemPackages = with pkgs; [
    direnv
    git-lfs
    nix-prefetch-git
    nix-prefetch-github
    nixd
    nil
    nixfmt
    go
    lua
    # Both packages provide bin/lua on Darwin. Keep LuaJIT available as luajit.
    (if stdenv.hostPlatform.isDarwin then lib.lowPrio luajit else luajit)
    nodejs
    pnpm
    python3
    pipx
    ruby_3_3
    zig
    libarchive
    libyaml
    rustup
    cargo-nextest
    cargo-deny
    cargo-machete
  ];
}
