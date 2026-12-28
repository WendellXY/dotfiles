{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.dotfiles.inferrax;
  user = config.system.primaryUser;
  home = config.users.users.${user}.home;
  hfHome = if cfg.hfHome != null then cfg.hfHome else "${home}/.cache/huggingface";
  inferrax = pkgs.callPackage ../../packages/inferrax.nix { };
  runner = pkgs.writeShellScriptBin "inferrax-service" ''
    set -euo pipefail
    export HOME="${home}"
    export HF_HOME="${hfHome}"
    /bin/mkdir -p "$HF_HOME" "$HOME/Library/Logs"
    exec ${inferrax}/bin/inferrax serve \
      --model ${lib.escapeShellArg cfg.model} \
      --host ${lib.escapeShellArg cfg.host} \
      --port ${toString cfg.port} \
      --max-model-len ${toString cfg.maxModelLen} \
      --cc ${toString cfg.concurrency} \
      --thinking ${lib.escapeShellArg cfg.thinking} \
      --plain \
      ${lib.optionalString (cfg.kvCache != null) "--kv-cache ${lib.escapeShellArg cfg.kvCache}"} \
      ${lib.optionalString (cfg.expertCap != null) "--expert-cap ${lib.escapeShellArg cfg.expertCap}"} \
      ${lib.optionalString (cfg.quant != null) "--quant ${lib.escapeShellArg cfg.quant}"}
  '';
in
{
  options.dotfiles.inferrax = {
    enable = lib.mkEnableOption "persistent local inferrax Metal inference server";
    host = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Bind address for inferrax (prefer mesh IPv4 rather than 0.0.0.0).";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 11435;
      description = "TCP port for inferrax.";
    };
    model = lib.mkOption {
      type = lib.types.str;
      default = "mlx-community/Qwen3.5-9B-4bit";
      description = "Hugging Face MLX repository or local path to serve.";
    };
    maxModelLen = lib.mkOption {
      type = lib.types.ints.positive;
      default = 8192;
      description = "Maximum sequence length per request.";
    };
    concurrency = lib.mkOption {
      type = lib.types.ints.positive;
      default = 4;
      description = "Maximum concurrent requests.";
    };
    thinking = lib.mkOption {
      type = lib.types.enum [
        "off"
        "low"
        "high"
        "xhigh"
      ];
      default = "off";
      description = "Default reasoning effort for thinking-capable models.";
    };
    kvCache = lib.mkOption {
      type = lib.types.nullOr (
        lib.types.enum [
          "fp16"
          "int8"
        ]
      );
      default = null;
      description = "Optional KV cache precision override.";
    };
    expertCap = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional SLRU GPU expert cache cap for MoE models (e.g. 16g).";
    };
    quant = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional on-load weight quantization format (e.g. mxfp4, nvfp4, int8-row).";
    };
    hfHome = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Directory for Hugging Face Hub cache.";
    };
  };

  config = lib.mkIf cfg.enable {
    launchd.daemons.inferrax = {
      command = "${runner}/bin/inferrax-service";
      serviceConfig = {
        Label = "com.wendellxy.inferrax";
        UserName = user;
        EnvironmentVariables = {
          HOME = home;
          HF_HOME = hfHome;
        };
        RunAtLoad = true;
        KeepAlive = true;
        ThrottleInterval = 5;
        StandardOutPath = "${home}/Library/Logs/inferrax.log";
        StandardErrorPath = "${home}/Library/Logs/inferrax.err.log";
      };
    };
  };
}
