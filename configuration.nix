{
  imports = [
    ./hardware-configuration.nix
    ./system/boot-storage.nix
    ./system/desktop.nix
    ./system/gaming.nix
    ./system/magnitude.nix
    ./system/maintenance.nix
    ./system/omen-space.nix
  ];

  networking = {
    hostName = "arrakis";
    networkmanager.enable = true;
    nftables.enable = true;
    firewall.enable = true;
  };

  services.tailscale = {
    enable = true;
    extraSetFlags = [ "--operator=lope" ];
  };

  users.users.lope = {
    isNormalUser = true;
    description = "Lope";
    extraGroups = [
      "networkmanager"
      "wheel"
    ];
  };

  # Expose pkg-config metadata in NixOS user profiles.
  environment.pathsToLink = [
    "/lib/pkgconfig"
    "/share/pkgconfig"
  ];

  programs.git.enable = true;
  programs.nix-ld.enable = true;
  nixpkgs.config.allowUnfree = true;

  # Keep the original state version across upgrades.
  system.stateVersion = "26.11";
}
