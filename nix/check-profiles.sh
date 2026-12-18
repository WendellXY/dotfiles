#!/bin/sh
set -eu
cd "$(dirname "$0")"
for platform in darwin nixos; do
  nix eval --no-write-lock-file --no-eval-cache --json ".#${platform}Configurations" --apply '
    hosts: let
      names = h: map (p: p.pname or p.name) h.config.environment.systemPackages;
      brews = h: map (p: p.name) (h.config.homebrew.brews or []);
      includes = xs: builtins.all (x: builtins.elem x xs);
      excludes = xs: builtins.all (x: !(builtins.elem x xs));
      base = names hosts.base;
      dev = names hosts.workstation;
      same = a: b: includes a b && includes b a;
    in
    assert builtins.all (h: excludes (names h ++ brews h)
      [ "cmake" "meson" "fastlane" "cocoapods" "swiftgen" "lazygit" "docker" ])
      (builtins.attrValues hosts);
    assert includes base [ "atuin" "gh" "starship" "tmux" "neovim" ];
    assert excludes base [ "zig" "rustup" "swiftlint" "ffmpeg" "opencode" ];
    assert includes dev (base ++ [ "zig" "rustup" "ffmpeg" ]);
    assert includes (names hosts.client) dev;
    assert !(hosts.base.config.homebrew.enable or false);
    assert !(hosts ? warp) || (
      excludes base [ "python3" ] &&
      same (names hosts.warp) (base ++ [ "python3" "rustup" ]) &&
      same (names hosts.changeling) (names hosts.client ++ [ "cargo-maintenance" "cargo" "sccache" ]) &&
      !(hosts.changeling.config.launchd.daemons ? cargo-maintenance) &&
      hosts.changeling.config.dotfiles.cargoMaintenance.sccacheGiB == 50 &&
      hosts.changeling.config.dotfiles.cargoMaintenance.pressureHours == 24 &&
      hosts.changeling.config.dotfiles.cargoMaintenance.scratchDays == 3 &&
      hosts.tzeentch.config.dotfiles.cargoMaintenance.pressureHours == 6 &&
      hosts.tzeentch.config.dotfiles.cargoMaintenance.scratchDays == 1 &&
      (map (slot: slot.Hour) hosts.tzeentch.config.launchd.daemons.cargo-maintenance.serviceConfig.StartCalendarInterval) == [ 0 4 8 12 16 20 ] &&
      same (names hosts.tzeentch) (dev ++ [ "cargo-maintenance" "cargo" "sccache" ]) &&
      hosts.tzeentch.config.launchd.daemons.cargo-maintenance.serviceConfig.UserName == "tzeentch" &&
      builtins.elem "0x1306a94/tap" (map (t: t.name) hosts.tzeentch.config.homebrew.taps) &&
      hosts.tzeentch.config.system.primaryUser == "tzeentch" &&
      hosts.tzeentch.config.homebrew.casks == [] &&
      hosts.warp.config.system.defaults.dock.autohide == null
    );
    builtins.attrNames hosts'
done
