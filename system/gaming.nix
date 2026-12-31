{ pkgs, ... }:

let
  # Keep the FHS libraries aligned with each launcher.
  gamingLibraries =
    p:
    p.lib.optionals p.stdenv.hostPlatform.is64bit [
      p.vulkan-loader
      p.shaderc.lib
      (p.lib.getLib p.ffmpeg_9)
      p.stdenv.cc.cc.lib
      p.stdenv.cc.cc.libgcc
      p.zlib
      p.libGL
    ];

  # Match the stable compiler used to build native games.
  withGamingLibraries =
    package:
    package.override {
      extraLibraries = gamingLibraries;
      extraEnv.LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath (gamingLibraries pkgs);
    };
in
{
  programs = {
    steam = {
      enable = true;
      package = withGamingLibraries pkgs.steam;

      extraPackages = [
        pkgs.gamemode
        pkgs.gamescope
        pkgs.mangohud
      ];
    };

    gamemode.enable = true;
    gamescope.enable = true;
  };

  users.users.lope.extraGroups = [ "gamemode" ];
  environment.systemPackages = [ pkgs.mangohud ];

  home-manager.users.lope =
    { unstable, ... }:
    {
      home.packages = [
        pkgs.hydralauncher
        (withGamingLibraries unstable.recomplauncher)
      ];
    };
}
