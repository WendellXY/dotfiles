{ config, ... }:
let
  user = config.system.primaryUser;
in
{
  # Temporarily installed from the rolling rime/squirrel GitHub Nightly .pkg
  # (mutable `latest` URL, unsuitable for a pinned Nix fetchurl) to pick up
  # librime 1.19.0 and macOS 26/27 glass styling. Restore once an official
  # stable Squirrel release bundles librime >= 1.19.0.
  # homebrew.casks = [ "squirrel-app" ];

  home-manager.users.${user} =
    { lib, ... }:
    {
      home.file = {
        "Library/Rime/default.custom.yaml".source = ./rime/default.custom.yaml;
        "Library/Rime/melt_eng.custom.yaml".source = ./rime/melt_eng.custom.yaml;
        "Library/Rime/rime_ice.custom.yaml".source = ./rime/rime_ice.custom.yaml;
        "Library/Rime/squirrel.custom.yaml".source = ./rime/squirrel.custom.yaml;
      };

      # Nix store files have fixed mtime = 1, so librime's timestamp check skips
      # recompiling *.custom.yaml after updates unless build/*.yaml is cleared.
      # Also configure iCloud Drive sync_dir in writable installation.yaml.
      home.activation.rimeInvalidateBuildYaml = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        rm -f "$HOME/Library/Rime/build/default.yaml" \
              "$HOME/Library/Rime/build/melt_eng.schema.yaml" \
              "$HOME/Library/Rime/build/squirrel.yaml" \
              "$HOME/Library/Rime/build/rime_ice.schema.yaml"

        icloud_root="$HOME/Library/Mobile Documents/com~apple~CloudDocs"
        private_dict="$HOME/Library/Rime/private_en.dict.yaml"
        if [ -d "$icloud_root" ]; then
          sync_dir="$icloud_root/RimeSync"
          mkdir -p "$sync_dir" "$HOME/Library/Rime"
          icloud_dict="$sync_dir/private_en.dict.yaml"
          if [ ! -f "$icloud_dict" ]; then
            cat > "$icloud_dict" <<'YAML'
        # Rime dictionary
        # encoding: utf-8
        ---
        name: private_en
        version: "1.0"
        sort: by_weight
        import_tables:
          - en_dicts/en_ext
          - en_dicts/en
        ...
        YAML
          fi
          ln -sfn "$icloud_dict" "$private_dict"
          inst="$HOME/Library/Rime/installation.yaml"
          /usr/bin/python3 - "$inst" "$sync_dir" <<'PY'
        import pathlib, re, sys

        inst_path = pathlib.Path(sys.argv[1])
        sync_dir = sys.argv[2]
        text = inst_path.read_text(encoding="utf-8") if inst_path.exists() else ""

        def upsert(body, key, value):
            line = f'{key}: "{value}"'
            pattern = rf'(?m)^{re.escape(key)}:.*$'
            if re.search(pattern, body):
                return re.sub(pattern, line, body)
            if body and not body.endswith("\n"):
                body += "\n"
            return body + line + "\n"

        text = upsert(text, "installation_id", "changeling")
        text = upsert(text, "sync_dir", sync_dir)
        inst_path.write_text(text, encoding="utf-8")
        PY
        elif [ ! -e "$private_dict" ]; then
          mkdir -p "$HOME/Library/Rime"
          cat > "$private_dict" <<'YAML'
        # Rime dictionary
        # encoding: utf-8
        ---
        name: private_en
        version: "1.0"
        sort: by_weight
        import_tables:
          - en_dicts/en_ext
          - en_dicts/en
        ...
        YAML
        fi
      '';
    };
}
