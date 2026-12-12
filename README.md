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
| tzeentch | Darwin workstation for tzeentch with externally managed gh and Rust |

Generic profiles are exported under darwinConfigurations, nixosConfigurations and nixosModules. Use the host output on Warp to keep its monitoring interpreter.

Use `make terminal` for terminal links and `make install` for desktop links. Neither runs Homebrew. Keep the checkout in place. Home Manager owns ~/.zshenv and sources ~/.config/zsh/.zshenv. Back up any unmanaged ~/.zshenv before activation and link the zsh directory under ~/.config before the first login. Run make terminal after activation to avoid creating a competing ~/.zshenv.

Install Homebrew separately before activating workstation or client on macOS. The declarations in nix/modules/darwin/development.nix and homebrew.client.nix generate the Brewfile for `make brew`. Removing a formula from those declarations leaves existing installations intact.

Run `sh nix/check-profiles.sh` from the repository root to check package boundaries. Build without activation using `nix build ./nix#darwinConfigurations.warp.system --no-link` or substitute tzeentch. Review the build before switching.
