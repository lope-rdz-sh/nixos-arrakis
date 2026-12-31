{
  imports = [
    ./home/agents.nix
    ./home/appimages.nix
    ./home/applications.nix
    ./home/development.nix
    ./home/fetch.nix
    ./home/maintenance.nix
    ./home/plasma.nix
  ];

  home = {
    username = "lope";
    homeDirectory = "/home/lope";
    stateVersion = "26.11";
  };
}
