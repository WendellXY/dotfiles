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
| changeling | Darwin client for wendell with Cargo maintenance, sccache and Git CLI fetching |
| tzeentch | Darwin workstation for tzeentch with Nix-managed gh and rustup |

Generic profiles are exported under `darwinConfigurations` and `nixosModules`. Linux consumers should import `nixosModules.<profile>` into their host configuration. The former generic `nixosConfigurations` lacked hardware settings and are now private container evaluation fixtures. Use the host output on Warp to keep its monitoring interpreter.

Use `make terminal` for terminal links and `make install` for desktop links. Neither runs Homebrew. Keep the checkout in place. Home Manager owns ~/.zshenv and sources ~/.config/zsh/.zshenv. Back up any unmanaged ~/.zshenv before activation and link the zsh directory under ~/.config before the first login. Run make terminal after activation to avoid creating a competing ~/.zshenv.

Install Homebrew separately before activating workstation or client on macOS. The declarations in nix/modules/darwin/development.nix and homebrew.client.nix generate the Brewfile for `make brew`. Removing a formula from those declarations leaves existing installations intact.

Run `sh nix/check-profiles.sh` from the repository root to check package boundaries. Build without activation using `nix build ./nix#darwinConfigurations.warp.system --no-link` or substitute tzeentch. Review the build before switching.

## Cargo maintenance on Tzeentch and Changeling

Both hosts import `nix/modules/darwin/cargo-maintenance.nix`. Changeling installs the command only. Run cleanup on demand when the laptop is awake. Its project retention is 30 days, target budget is 250 GiB and local sccache limit is 50 GiB. Only Tzeentch enables the system launchd job every four hours starting at local midnight, including when logged out.

- Preview with `cargo-maintenance`. Run `cargo-maintenance --apply` to delete eligible artifacts.
- Logs live in `~/Library/Logs/CargoMaintenance/YYYY-MM-DD.log`. Each run reports per-target disk usage and eligible groups.
- The Tzeentch defaults are 14 days for projects and Senate worktrees, 24 hours for scratch tasks, a 150 GiB combined target budget, a 200 GiB free-space reserve and 30 days of logs. The reserve triggers a warning. Over budget, temporary caches become eligible after six idle hours on Tzeentch or 24 on Changeling. Changeling normally keeps them for three days. Override `dotfiles.cargoMaintenance.{days,scratchDays,pressureHours,budgetGiB,reserveGiB,logDays,sccacheGiB}` in the host file. Set `enable = false` and switch to remove the job.
- Discovery covers Cargo-tagged `target` directories next to a Cargo.toml under `~/Developer`, including hidden worktrees. The command also scans user-owned tasks under `/private/tmp`, including Claude scratchpads, Gemini scratch directories in `~/.gemini/antigravity-cli/brain/*/scratch`, and `~/.senate/worktrees/*/*`. A valid tag, Cargo profile lock and build layout identify temporary caches even without `.rustc_info.json`. Packaged manifests under `package/` stay untouched. The combined budget includes those targets.
- For these additional locations the task and target must be idle. The daemon checks user processes for open files and command references and holds all profile locks during cleanup. A dormant task without open files or path references can appear inactive. Failed process checks skip cleanup. Other external caches, symlinked targets, installed tools, Cargo registry and Git caches are outside scope.
- The command locks each profile without waiting and skips busy profiles. It ages fingerprint-associated dependency and build artifacts and recognized incremental directories by file access and modification times. It keeps top-level binaries and skips unknown layouts. Builds can regenerate removed caches.
- Run `python3 nix/tests/cargo-maintenance.py stable 1.99.1` with both toolchains installed to exercise both layouts in temporary workspaces.


### Build isolation and reuse

The system Cargo launcher passes `build.build-dir="{cargo-cache-home}/workstation-build/{workspace-path-hash}"` to ordinary builds, tests, checks and related commands. Final binaries stay in the project's target directory. The first build populates the new cache. Old target directories age in place. A frozen, offline Cargo metadata query records the workspace path under `~/.cargo/workstation-build/index` for cleanup.

- Separate worktrees get distinct hashes. Keep this isolation even for sequential builds. Sharing a build directory across worktrees can reuse stale binaries from another branch. Concurrent builds in the same workspace can wait on Cargo's build lock. Give each simultaneous experiment its own `CARGO_TARGET_DIR` or `--target-dir`. The launcher defers to Cargo for explicit paths, project build or target directories, config includes, `--config`, custom Cargo homes and unrecognized subcommands. Direct toolchain invocations bypass the launcher.
- For a cold experiment, use an empty directory for each run and disable compiler caching. For example, run `CARGO_TARGET_DIR="$run/target" CARGO_BUILD_BUILD_DIR="$run/build" RUSTC_WRAPPER= cargo test`. Keep the same settings for subsequent cleanup. Set `CARGO_INCREMENTAL=0` separately if desired. For an experiment without any workstation Cargo settings use a fresh `CARGO_HOME` too.
- Home Manager supplies `~/.cargo/config.toml`. Dev and test builds default to zero debug information for non-workspace packages, including external path dependencies. Workspace packages keep their project settings. Projects can override individual packages. Release profiles are unchanged.
- The default Rust compiler wrapper is local sccache with a Unix socket and an independent disk limit (20 GiB on Tzeentch and 50 GiB on Changeling) under `~/Library/Caches/cargo-sccache`. Inspect with `sccache --show-stats`. Existing explicit Rust compiler wrapper settings take precedence. Incremental builds and final linking can still miss. No remote backend is configured.
- The cleanup command counts central and legacy targets together. It considers missing workspaces first, then temporary outputs oldest first, then mapped central caches, Senate worktrees and project targets. For missing workspaces, Tzeentch waits one hour since the last cache write, or skips that wait at the next scan while over budget, and prunes empty orphan directories and dangling index records. Changeling always waits 24 hours for orphan caches. A valid mapping, activity checks, nonblocking locks and a second absence check are still required. Over budget, idle central caches, worktree targets and project targets sweep stale intermediate artifacts at 24 hours (ignoring idle workspace processes when the build directory itself is unlocked and untouched) and compact active caches to two variants per unit. If still over budget, a second pass sheds oldest caches beyond `pressureHours` (incremental sessions first, then build artifacts, then compacting to one variant) until back within budget, leaving final binaries untouched. Missing mappings use the full project window. A preview shows candidates while applying recomputes pressure after each target. Locks, open files, recent accesses and the retention floor can keep usage above budget. The job never deletes the whole workspace directory.

For Changeling use the `changeling` host instead of `client`. Before the first switch, back up the unmanaged `~/.cargo/config.toml` and check that its settings are represented in the generated file. Changeling retains `net.git-fetch-with-cli = true`.

To test the candidate without switching, run from the repository root on Tzeentch (substitute `changeling` and user `wendell` on the MacBook)

```sh
system=$(nix build ./nix#darwinConfigurations.tzeentch.system --no-link --print-out-paths)
config=$(nix eval --raw './nix#darwinConfigurations.tzeentch.config.home-manager.users.tzeentch.home.file.".cargo/config.toml".source')
python3 -B nix/tests/cargo-workstation.py "$system/sw/bin" "$config" stable 1.99.1
```

## Xcode maintenance on Changeling

Run `xcode-maintenance` to preview and `xcode-maintenance --apply` to delete the eligible caches. Use `--only derived` or `--only devices` to narrow either command. Run as the developer without sudo. No timer is installed.

- DerivedData keeps recent projects and targets selected build and index directories after 14 days. SwiftPM source checkouts, test results, logs, archives, shared caches and simulator data are outside scope.
- DeviceSupport targets finalized iOS 18 and earlier symbol caches after 90 days. It queries Xcode for paired hardware and preserves matching models and builds, including offline devices. Keep any older symbols you still need for crash analysis before applying.
- The command checks for active development tools, open files and command arguments. It rechecks before each deletion. Avoid starting builds or connecting devices during cleanup. These checks cannot reserve an Xcode workspace against new activity.

## Nix Store maintenance

On Changeling run `nix-maintenance` to preview and `sudo nix-maintenance --apply` to prune and collect. There is no scheduled job on this host. Tzeentch runs the same command as root on Sundays at 03:00 local time and logs to `/var/log/nix-maintenance.log`. The defaults keep 30 days on Changeling and 14 on Tzeentch, plus at least five system generations when available. Set `dotfiles.storeMaintenance.scheduled = false` to disable scheduling.

The preview prints the active generation, the keep and prune lists, and an estimate for already unreachable paths in NAR bytes. Physical disk recovery can differ. Scanning GC roots can remove stale links. Applying removes only the listed system generations and then runs normal global Store garbage collection. Keep unfinished builds rooted. Other profile histories are left intact. The active system, aliases of it and generations newer than a rollback stay protected. A mismatch between the system profile and running system stops maintenance.

## Verification

Run `nix flake check ./nix --no-write-lock-file` for profile boundaries, Darwin system and Linux container evaluation, formatting and synthetic rollback tests. `sh nix/check-profiles.sh` runs evaluation only. On Apple Silicon with Rust stable and 1.99.1 plus Clippy installed, run `python3 -B nix/tests/cargo-maintenance.py stable 1.99.1` and `bash nix/tests/darwin.sh` for isolated integration tests. CI runs these checks on changes to the Nix tree or workflow in pull requests and pushes to main. It never switches a host.

## Global agent instructions

Changeling and Tzeentch use Home Manager to assemble `nix/agents/AGENTS.md`,
`nix/agents/development.md` and the matching file under `nix/agents/hosts/`.
Edit those sources in dotfiles. The three generated links are
`~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md`.
Keep secrets and private session details out of these files and the Nix store.
Project instructions, skills, settings and memory files remain separate.

Before the first switch run `python3 nix/agents/prepare.py` as the primary user.
If it lists known files, review them and run `python3 nix/agents/prepare.py --apply`
immediately before switching. It moves the original Codex rules and empty Gemini
file to adjacent `.before-dotfiles` backups only when their contents match the
reviewed versions. Resolve unexpected files manually before switching. If
activation fails, restore the backups to missing destinations. Subsequent
switches need no preparation. Start fresh agent sessions after switching.
