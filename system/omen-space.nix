{ pkgs, ... }:

{
  programs.omen-space.enable = true;

  users.users.lope.extraGroups = [ "omen-hw" ];

  environment.systemPackages = [
    pkgs.ryzenadj
  ];

  # The daemon has its own search path.
  systemd.services.omen-space-daemon.path = [
    pkgs.ryzenadj
  ];
}
