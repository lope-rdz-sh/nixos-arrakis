{ pkgs, lib, ... }:

let
  maintenance = "${pkgs.python3}/bin/python3 -I /etc/nixos/scripts/arrakis.py";
  pinPath = lib.makeBinPath [
    pkgs.bash
    pkgs.coreutils
    pkgs.gh
    pkgs.git
    pkgs.nh
    pkgs.nix
  ];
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

  systemd.user.services.arrakis-omen-pin = {
    Unit = {
      Description = "Validate and pin the latest verified OMEN Space build";
      ConditionPathIsDirectory = "/etc/nixos/.git";
    };

    Service = {
      Type = "oneshot";
      Environment = [
        "GIT_TERMINAL_PROMPT=0"
        "PATH=${pinPath}"
      ];
      ExecStart = "${maintenance} pin-omen";
      TimeoutStartSec = "45min";
    };
  };

  systemd.user.timers.arrakis-omen-pin = {
    Unit.Description = "Check for verified OMEN Space builds hourly";

    Timer = {
      OnCalendar = "hourly";
      Persistent = true;
      RandomizedDelaySec = "5min";
    };

    Install.WantedBy = [ "timers.target" ];
  };
}
