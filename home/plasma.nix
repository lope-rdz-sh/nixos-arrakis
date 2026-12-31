{ plasma-slideshow, ... }:

{
  xdg.dataFile."plasma/wallpapers/com.github.vasilkalchev.multimonitorslideshow".source =
    plasma-slideshow.outPath;

  systemd.user.services.omen-tray = {
    Unit = {
      Description = "OMEN Space system tray";
      PartOf = [ "graphical-session.target" ];
    };

    Service = {
      ExecStart = "/run/current-system/sw/bin/omen-tray";
      Restart = "on-failure";
    };

    Install.WantedBy = [ "graphical-session.target" ];
  };

  programs.plasma = {
    enable = true;
    overrideConfig = false;

    shortcuts = {
      # Free Ctrl+Alt+T for Kwi.
      "org.kde.konsole.desktop"._launch = [ ];

      "org.kde.kwi.desktop"._launch = "Ctrl+Alt+T";
    };
  };
}
