{ ... }:
{
  homebrew = {
    greedyCasks = true;
    brews = [
      "mas"
      "zsh-completions"
      "zsh-abbr"
      "zsh-autosuggestions-abbreviations-strategy"
      "lima"
      "sourcery"
      "xcode-build-server"
    ];

    casks = [
      "google-chrome"
      "android-platform-tools"
      # "claude-code" # Use shell script to install to catch the latest version: `curl -fsSL https://claude.ai/install.sh | bash`
      # "codex" # Install using npm: `npm install -g @openai/codex`
      "iina"
      "imageoptim"
      "figma"
      "github"
      "obsidian"
      # "ollama-app"
      "playcover-community"
      "sf-symbols"
      "visual-studio-code"
    ];

    taps = [
      "nikitabobko/tap"
      "olets/tap"
      "playcover/playcover"
      "0x1306a94/homebrew-tap"
    ];

    masApps = {
      "LocalSend" = 1661733229;
      "WeChat" = 836500024;
      "Raycast Companion" = 6738274497;
      "TestFlight" = 899247664;
      "Pages" = 409201541;
      "Telegram" = 747648890;
      "Numbers" = 409203825;
    };
  };
}
