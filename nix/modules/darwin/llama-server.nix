{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.dotfiles.llamaServer;
  user = config.system.primaryUser;
  home = config.users.users.${user}.home;
  cacheDir = if cfg.cacheDir != null then cfg.cacheDir else "${home}/Library/Caches/llama.cpp";
  runner = pkgs.writeShellScriptBin "llama-server-service" ''
    set -euo pipefail
    export HOME="${home}"
    export LLAMA_CACHE="${cacheDir}"
    /bin/mkdir -p "$LLAMA_CACHE" "$HOME/Library/Logs"
    exec ${pkgs.llama-cpp}/bin/llama-server \
      -hf ${lib.escapeShellArg cfg.hfRepo} \
      --host ${lib.escapeShellArg cfg.host} \
      --port ${toString cfg.port} \
      -c ${toString cfg.ctxSize} \
      --parallel ${toString cfg.parallel} \
      --jinja \
      -fa on \
      --no-ui \
      --no-mmproj \
      ${lib.optionalString (
        cfg.apiKeyFile != null
      ) "--api-key-file ${lib.escapeShellArg cfg.apiKeyFile}"}
  '';
in
{
  options.dotfiles.llamaServer = {
    enable = lib.mkEnableOption "persistent local llama.cpp inference server";
    host = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Bind address for llama-server (prefer mesh IPv4 rather than 0.0.0.0).";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 11435;
      description = "TCP port for llama-server.";
    };
    hfRepo = lib.mkOption {
      type = lib.types.str;
      default = "unsloth/Qwen3.5-9B-GGUF:Q4_K_M";
      description = "Hugging Face GGUF repository and quantization tag.";
    };
    ctxSize = lib.mkOption {
      type = lib.types.ints.positive;
      default = 8192;
      description = "Total context size shared across parallel slots.";
    };
    parallel = lib.mkOption {
      type = lib.types.ints.positive;
      default = 4;
      description = "Number of concurrent request slots.";
    };
    cacheDir = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Directory where GGUF model files are cached.";
    };
    apiKeyFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional path to a Bearer API key file.";
    };
  };

  config = lib.mkIf cfg.enable {
    launchd.daemons.llama-server = {
      command = "${runner}/bin/llama-server-service";
      serviceConfig = {
        Label = "com.wendellxy.llama-server";
        UserName = user;
        EnvironmentVariables = {
          HOME = home;
          LLAMA_CACHE = cacheDir;
        };
        RunAtLoad = true;
        KeepAlive = true;
        ThrottleInterval = 5;
        StandardOutPath = "${home}/Library/Logs/llama-server.log";
        StandardErrorPath = "${home}/Library/Logs/llama-server.err.log";
      };
    };
  };
}
