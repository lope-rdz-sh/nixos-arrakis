{ pkgs, ... }:

let
  maintenance = "${pkgs.python3}/bin/python3 -I /etc/nixos/scripts/arrakis.py";
in
{
  programs.bash.initExtra = ''
    # Publish only for exact build and switch commands.
    nh() {
      if [[ $# == 2 && $1 == os && ($2 == build || $2 == switch) ]]; then
        ${maintenance} "$2"
      else
        command nh "$@"
      fi
    }
  '';

  programs.topgrade = {
    enable = true;

    settings = {
      # Avoid duplicate updates.
      misc.disable = [
        "system"
        "nix"
        "home_manager"
        "containers"
        "config_update"
      ];

      commands = {
        "NixOS" = "${maintenance} update";
        "Magnitude" = "${maintenance} magnitude";
      };
    };
  };
}
