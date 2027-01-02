{ pkgs, ... }:

{
  programs.omen-space.enable = true;

  users.users.lope.extraGroups = [ "omen-hw" ];

  environment.systemPackages = [
    pkgs.ryzenadj
  ];
}
