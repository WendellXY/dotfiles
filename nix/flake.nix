{
  description = "Tzeentch's multi-platform Nix flake with nix-darwin, NixOS, and Home Manager";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";

    nix-darwin = {
      url = "github:nix-darwin/nix-darwin/master";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    zig.url = "github:mitchellh/zig-overlay";
  };

  outputs =
    {
      self,
      nixpkgs,
      ...
    }@inputs:
    let

      overlays = [
        inputs.zig.overlays.default
        (final: _: {
          zig = final.zigpkgs."0.15.2".overrideAttrs (old: {
            # Rust's Windows targets request -lsynchronization. The Zig binary
            # distribution only ships the equivalent API-set definition.
            installPhase = old.installPhase + ''
              cd "$out/lib/libc/mingw/lib-common"
              if [ ! -e synchronization.def ]; then
                cp api-ms-win-core-synch-l1-2-0.def synchronization.def
              fi
            '';
          });
        })
      ];

      mkSystem = import ./mksystem.nix {
        inherit inputs nixpkgs;
      };

      darwin =
        username: profile:
        mkSystem.mkDarwinConfig {
          modules = [
            (import ./modules/common/nix.nix { inherit inputs overlays username; })
            (import ./modules/darwin/home-manager.nix { inherit inputs username; })
            {
              system.primaryUser = username;
              system.stateVersion = 5;
            }
            profile
          ];
        };
      linux =
        profile:
        let
          username = "wendell";
        in
        {
          imports = [
            (import ./modules/common/nix.nix { inherit inputs overlays username; })
            (import ./modules/nixos/home-manager.nix { inherit inputs username; })
            (import ./modules/nixos/user.nix { inherit username; })
            ./modules/nixos/system.nix
            profile
          ];
        };
      profiles = isDarwin: {
        base = ./profiles/base.nix;
        workstation = import ./profiles/workstation.nix isDarwin;
        client = import ./profiles/client.nix isDarwin;
      };
      nixosModules = builtins.mapAttrs (_: linux) (profiles false);
      # Hardware-independent Linux profiles need a fixture for full evaluation.
      linuxFixtures = builtins.mapAttrs (
        _: module:
        mkSystem.mkNixosConfig {
          modules = [
            module
            { boot.isContainer = true; }
          ];
        }
      ) nixosModules;
      checkProfiles = import ./tests/profiles.nix;
      checksFor =
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          evaluate =
            hosts: getDrv:
            builtins.deepSeq (checkProfiles hosts) (
              builtins.deepSeq (builtins.mapAttrs (_: getDrv) hosts) true
            );
        in
        {
          profiles =
            assert evaluate linuxFixtures (h: h.config.system.build.toplevel.drvPath);
            assert evaluate self.darwinConfigurations (h: h.system.drvPath);
            pkgs.runCommand "dotfiles-profiles" { } "touch $out";
          xcode-maintenance = pkgs.runCommand "xcode-maintenance-test" { } ''
            ${pkgs.python3}/bin/python3 -IB ${./tests/xcode-maintenance.py} ${./modules/darwin/xcode_maintenance.py}
            touch "$out"
          '';
          cargo-maintenance = pkgs.runCommand "cargo-maintenance-test" { } ''
            ${pkgs.python3}/bin/python3 -IB ${./tests/cargo-maintenance.py} --unit --script ${./modules/darwin/cargo_maintenance.py}
            touch "$out"
          '';
          retention = pkgs.runCommand "dotfiles-retention" { } ''
            ${pkgs.python3}/bin/python3 -IB ${./tests/store-maintenance.py} ${./modules/darwin/store_maintenance.py}
            touch "$out"
          '';
          formatting = pkgs.runCommand "dotfiles-formatting" { nativeBuildInputs = [ pkgs.nixfmt ]; } ''
            find ${./.} -name '*.nix' -exec nixfmt --check {} +
            touch "$out"
          '';
        };
    in
    {
      darwinConfigurations = builtins.mapAttrs (_: darwin "wendell") (profiles true) // {
        warp = darwin "wendell" ./hosts/warp.nix;
        changeling = darwin "wendell" ./hosts/changeling.nix;
        tzeentch = darwin "tzeentch" ./hosts/tzeentch.nix;
      };
      inherit nixosModules;
      checks = nixpkgs.lib.genAttrs [ "aarch64-darwin" "x86_64-linux" "aarch64-linux" ] checksFor;
    };
}
