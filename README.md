# Configurations

Welcome to my dotfiles repository, a curated collection of configuration files tailored for macOS environments. These configurations streamline the setup of various development tools, ensuring a seamless and productive workspace. Leveraging a Makefile, this project simplifies the process of applying configurations by automatically creating the necessary symlinks for each tool.

## Installation

To apply all configurations and set up the environment as designed, navigate to the root directory of this project and execute:

```sh
make install
```

If you prefer to configure only specific tools or applications, you can do so by specifying the component's name in place of `<component>` in the following command:

```sh
make <component>
```

## Nix profiles

| Output | Contents |
| --- | --- |
| base | Terminal tools and Zsh plugins without a Homebrew dependency |
| workstation | Base plus languages, development tools, media utilities and Apple tools on macOS |
| client | Workstation plus fonts, desktop tools and macOS preferences |
| warp | Darwin base for wendell with Rust via rustup and Python for gateway health monitoring |
| tzeentch | Darwin workstation for tzeentch with Nix-managed gh and rustup |

Generic profiles are exported under darwinConfigurations, nixosConfigurations and nixosModules. Use the host output on Warp to keep its monitoring interpreter.

Use `make terminal` for terminal links and `make install` for desktop links. Neither runs Homebrew. Keep the checkout in place. Home Manager owns ~/.zshenv and sources ~/.config/zsh/.zshenv. Back up any unmanaged ~/.zshenv before activation and link the zsh directory under ~/.config before the first login. Run make terminal after activation to avoid creating a competing ~/.zshenv.

Install Homebrew separately before activating workstation or client on macOS. The declarations in nix/modules/darwin/development.nix and homebrew.client.nix generate the Brewfile for `make brew`. Removing a formula from those declarations leaves existing installations intact.

Run `sh nix/check-profiles.sh` from the repository root to check package boundaries. Build without activation using `nix build ./nix#darwinConfigurations.warp.system --no-link` or substitute tzeentch. Review the build before switching.

## Cargo maintenance on Tzeentch

The Tzeentch host imports `nix/modules/darwin/cargo-maintenance.nix`. Switching the host installs both the command and a launchd job. It runs daily at 04:00 local time as the primary user, including when logged out. No Cargo plugin or separate scheduler setup is required.

- Preview with `cargo-maintenance`. Run `cargo-maintenance --apply` for the scheduled behavior.
- Logs live in `~/Library/Logs/CargoMaintenance/YYYY-MM-DD.log`. Each run reports per-target disk usage and eligible groups.
- The defaults are 14 days for projects and Senate worktrees, 3 days for scratch tasks, a 150 GiB combined target budget, a 200 GiB free-space reserve and 30 days of logs. The two disk thresholds produce log warnings. They never shorten retention. Override `dotfiles.cargoMaintenance.{days,scratchDays,budgetGiB,reserveGiB,logDays}` in the host file. Set `enable = false` and switch to remove the job.
- Discovery covers Cargo-tagged `target` directories next to a Cargo.toml under `~/Developer`, including hidden worktrees. The same daemon finds custom output directories with Cargo tags and compiler metadata in `~/.senate/worktrees/*/*`, Claude session scratchpads and recognized tasks in `/private/tmp` (senate-*, accept, acceptsql, acp, recheck, delegate and numbered lab or a-series runs). The combined budget includes those targets.
- For these additional locations the task and target must be idle. The daemon checks user processes for open files and command references and holds all profile locks during cleanup. A dormant task without open files or path references can appear inactive. Failed process checks skip cleanup. Other external caches, symlinked targets, installed tools, Cargo registry and Git caches are outside scope.
- The command locks each profile without waiting and skips busy profiles. It ages fingerprint-associated dependency and build artifacts and recognized incremental directories by file access and modification times. It keeps top-level binaries and skips unknown layouts. Builds can regenerate removed caches.
- Run `python3 nix/tests/cargo-maintenance.py stable 1.99.1` with both toolchains installed to exercise both layouts in temporary workspaces.
