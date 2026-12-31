{
  config,
  lib,
  pkgs,
  ...
}:

let
  directory = "${config.home.homeDirectory}/.appimage";
  service = "appimage-launchers";
  tools = lib.makeBinPath [
    pkgs.coreutils
    pkgs.file
    pkgs.squashfs-tools
  ];
in
{
  systemd.user = {
    paths.${service} = {
      Unit.Description = "Watch local AppImages";
      Path = {
        PathChanged = directory;
        MakeDirectory = true;
        DirectoryMode = "0700";
      };
      Install.WantedBy = [ "default.target" ];
    };

    services.${service} = {
      Unit.Description = "Synchronize AppImage launchers and icons";
      Service = {
        Type = "oneshot";
        ExecStart = "${pkgs.python3}/bin/python3 -I ${../scripts/appimages.py} ${pkgs.appimage-run}/bin/appimage-run";

        # Refresh Plasma after launcher changes.
        ExecStartPost = "${pkgs.kdePackages.kservice}/bin/kbuildsycoca6 --noincremental";

        Environment = [
          "PATH=${tools}"
          "XDG_DATA_HOME=${config.xdg.dataHome}"
        ];
        NoNewPrivileges = true;
        UMask = "0077";
      };
      Install.WantedBy = [ "default.target" ];
    };
  };
}
