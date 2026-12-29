hosts:
let
  names = h: map (p: p.pname or p.name) h.config.environment.systemPackages;
  brews = h: map (p: p.name) (h.config.homebrew.brews or [ ]);
  includes = xs: builtins.all (x: builtins.elem x xs);
  excludes = xs: builtins.all (x: !(builtins.elem x xs));
  agentFiles =
    h:
    let
      c = h.config;
    in
    map (name: c.home-manager.users.${c.system.primaryUser}.home.file.${name}.text or null) [
      ".codex/AGENTS.md"
      ".claude/CLAUDE.md"
      ".gemini/GEMINI.md"
    ];
  validAgents =
    h: host: other:
    let
      files = agentFiles h;
      text = builtins.head files;
      contains = needle: builtins.length (builtins.split needle text) > 1;
    in
    builtins.isString text
    && builtins.all (f: f == text) files
    && builtins.stringLength text < 8192
    && contains "First principles"
    && contains "Development environment"
    && contains "Host policy: ${host}"
    && !(contains "Host policy: ${other}");
  base = names hosts.base;
  dev = names hosts.workstation;
  same = a: b: includes a b && includes b a;
in
assert builtins.all (
  h:
  excludes (names h ++ brews h) [
    "cmake"
    "meson"
    "fastlane"
    "cocoapods"
    "swiftgen"
    "lazygit"
    "docker"
    "opencode"
  ]
) (builtins.attrValues hosts);
assert includes base [
  "atuin"
  "gh"
  "starship"
  "tmux"
  "neovim"
];
assert excludes base [
  "zig"
  "rustup"
  "swiftlint"
  "ffmpeg"
];
assert includes dev (
  base
  ++ [
    "zig"
    "rustup"
    "ffmpeg"
  ]
);
assert includes (names hosts.client) dev;
assert !(hosts.base.config.homebrew.enable or false);
assert
  !(hosts ? warp)
  || (
    validAgents hosts.changeling "Changeling" "Tzeentch"
    && validAgents hosts.tzeentch "Tzeentch" "Changeling"
    && builtins.all (h: builtins.all (f: f == null) (agentFiles h)) [
      hosts.base
      hosts.client
      hosts.workstation
      hosts.warp
    ]
    && excludes base [ "python3" ]
    && same (names hosts.warp) (
      base
      ++ [
        "python3"
        "rustup"
      ]
    )
    && !(hosts.changeling.config.launchd.daemons ? xcode-maintenance)
    && !(hosts.changeling.config.launchd.daemons ? nix-maintenance)
    && hosts.changeling.config.dotfiles.storeMaintenance.days == 30
    && hosts.tzeentch.config.dotfiles.storeMaintenance.days == 14
    &&
      hosts.tzeentch.config.launchd.daemons.nix-maintenance.serviceConfig.StartCalendarInterval.Weekday
      == 0
    && includes dev [ "xcode-maintenance" ]
    && same (names hosts.changeling) (
      names hosts.client
      ++ [
        "nix-maintenance"
        "cargo-maintenance"
        "cargo"
        "sccache"
      ]
    )
    && !(hosts.changeling.config.launchd.daemons ? cargo-maintenance)
    && hosts.changeling.config.dotfiles.cargoMaintenance.sccacheGiB == 50
    && hosts.changeling.config.dotfiles.cargoMaintenance.pressureHours == 24
    && hosts.changeling.config.dotfiles.cargoMaintenance.scratchDays == 3
    && hosts.changeling.config.dotfiles.cargoMaintenance.orphanHours == 24
    && !hosts.changeling.config.dotfiles.cargoMaintenance.immediateOrphansOverBudget
    && hosts.tzeentch.config.dotfiles.cargoMaintenance.orphanHours == 1
    && hosts.tzeentch.config.dotfiles.cargoMaintenance.immediateOrphansOverBudget
    && hosts.tzeentch.config.dotfiles.cargoMaintenance.pressureHours == 6
    && hosts.tzeentch.config.dotfiles.cargoMaintenance.scratchDays == 1
    &&
      (map (
        slot: slot.Hour
      ) hosts.tzeentch.config.launchd.daemons.cargo-maintenance.serviceConfig.StartCalendarInterval) == [
        0
        4
        8
        12
        16
        20
      ]
    && same (names hosts.tzeentch) (
      dev
      ++ [
        "nix-maintenance"
        "cargo-maintenance"
        "cargo"
        "sccache"
      ]
    )
    && hosts.tzeentch.config.launchd.daemons.cargo-maintenance.serviceConfig.UserName == "tzeentch"
    && !(hosts.changeling.config.launchd.daemons ? inferrax)
    && hosts.tzeentch.config.launchd.daemons.inferrax.serviceConfig.UserName == "tzeentch"
    && hosts.tzeentch.config.dotfiles.inferrax.host == "10.144.144.6"
    && hosts.tzeentch.config.dotfiles.inferrax.port == 11435
    && builtins.elem "0x1306a94/tap" (map (t: t.name) hosts.tzeentch.config.homebrew.taps)
    && hosts.tzeentch.config.system.primaryUser == "tzeentch"
    && hosts.tzeentch.config.homebrew.casks == [ ]
    && !(builtins.elem "squirrel-app" (map (p: p.name) hosts.changeling.config.homebrew.casks))
    && !(builtins.elem "squirrel-app" (map (p: p.name) hosts.client.config.homebrew.casks))
    && builtins.all (f: hosts.changeling.config.home-manager.users.wendell.home.file ? ${f}) [
      "Library/Rime/default.custom.yaml"
      "Library/Rime/melt_eng.custom.yaml"
      "Library/Rime/rime_ice.custom.yaml"
      "Library/Rime/squirrel.custom.yaml"
    ]
    && hosts.tzeentch.config.power.sleep.display == "never"
    && !hosts.tzeentch.config.system.defaults.CustomSystemPreferences."/Library/Preferences/com.apple.RemoteManagement".RestoreMachineState
    && !(
      hosts.changeling.config.system.defaults.CustomSystemPreferences
      ? "/Library/Preferences/com.apple.RemoteManagement"
    )
    && hosts.changeling.config.power.sleep.display == null
    && hosts.warp.config.system.defaults.dock.autohide == null
  );
assert builtins.all (
  h:
  let
    cfg = h.config.homebrew or { };
    casks = map (p: p.name) (cfg.casks or [ ]);
    formulae = brews h;
    unique =
      xs:
      builtins.length xs == builtins.length (
        builtins.attrNames (
          builtins.listToAttrs (
            map (name: {
              inherit name;
              value = true;
            }) xs
          )
        )
      );
  in
  unique casks && unique formulae
) (builtins.attrValues hosts);
builtins.attrNames hosts
