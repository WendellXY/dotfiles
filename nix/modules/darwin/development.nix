{ pkgs, ... }:

{
  environment.systemPackages = with pkgs; [
    swiftlint
    xcodegen
    (writeShellScriptBin "xcode-maintenance" ''
      exec ${python3}/bin/python3 -I ${./xcode_maintenance.py} "$@"
    '')
  ];
  # ~/.config/zsh/.zshrc sets up completion and starship draws the prompt.
  # Doing both in /etc/zshrc first costs every shell about 60 ms.
  programs.zsh = {
    enableGlobalCompInit = false;
    enableBashCompletion = false;
    promptInit = "";
  };

  homebrew = {
    enable = true;
    taps = [ "0x1306a94/tap" ];
    brews = [
      "tencent-mars-xlog-util"
      "xcbeautify"
    ];
    # Keep manual `brew install` / `brew upgrade` behavior available outside rebuilds.
    global.autoUpdate = true;
    # Make manual `brew bundle` use the Brewfile generated from this repo's
    # nix-darwin homebrew declarations instead of a separate checked-in file.
    global.brewfile = true;
    # Leave Homebrew state in the user's control during darwin-rebuild.
    onActivation.cleanup = "none";
    onActivation.autoUpdate = false;
    onActivation.upgrade = false;
  };
}
