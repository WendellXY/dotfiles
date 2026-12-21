host:
{ config, lib, ... }:
let
  user = config.system.primaryUser;
  text = lib.concatStringsSep "\n" (
    map builtins.readFile [
      ../../agents/AGENTS.md
      ../../agents/development.md
      (../../agents/hosts + "/${host}.md")
    ]
  );
in
{
  home-manager.users.${user}.home.file =
    lib.genAttrs
      [
        ".codex/AGENTS.md"
        ".claude/CLAUDE.md"
        ".gemini/GEMINI.md"
      ]
      (_: {
        inherit text;
      });
}
