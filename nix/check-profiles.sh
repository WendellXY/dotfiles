#!/bin/sh
set -eu
cd "$(dirname "$0")"
nix flake check --no-write-lock-file --no-build .
