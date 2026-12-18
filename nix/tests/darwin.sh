#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
for host in tzeentch changeling; do
  user=wendell
  if [[ "$host" == tzeentch ]]; then user=tzeentch; fi
  log=$(mktemp)
  system=$(nix build "./nix#darwinConfigurations.$host.system" --no-write-lock-file \
    --no-link --print-out-paths -L 2>"$log") || { cat "$log" >&2; exit 1; }
  cat "$log" >&2
  if grep -q 'colliding subpath' "$log"; then exit 1; fi
  rm -f "$log"
  bin="$system/sw/bin"
  "$bin/lua" -e 'assert(jit == nil)'
  "$bin/luajit" -e 'assert(jit ~= nil)'
  for job in cargo-maintenance nix-maintenance; do
    plist="$system/Library/LaunchDaemons/com.wendellxy.$job.plist"
    if [[ "$host" == tzeentch ]]; then
      plutil -lint "$plist"
    else
      test ! -e "$plist"
    fi
  done
  config=$(nix eval --no-write-lock-file --raw \
    "./nix#darwinConfigurations.$host.config.home-manager.users.$user.home.file.\".cargo/config.toml\".source")
  python3 -B nix/tests/cargo-workstation.py "$bin" "$config" stable 1.99.1
done
