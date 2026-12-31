{ pkgs, unstable, ... }:

{
  home.packages = [
    # Multimedia.
    pkgs.haruna
    pkgs.digikam

    # System utilities.
    pkgs.clinfo
    pkgs.gnome-disk-utility
    pkgs.kdePackages.filelight
    pkgs.kdePackages.kcalc
    pkgs.kdePackages.kfind
    pkgs.ktailctl
    pkgs.wl-clipboard
    unstable.kwi

    # Communication.
    pkgs.telegram-desktop
    pkgs.zapzap

    # Downloads.
    pkgs.qbittorrent
  ];

  programs.brave = {
    enable = true;
    nativeMessagingHosts = [
      pkgs.kdePackages.plasma-browser-integration
    ];
  };
}
