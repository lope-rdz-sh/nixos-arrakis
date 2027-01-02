{
  description = "Lope's NixOS configuration";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";

    home-manager = {
      url = "github:nix-community/home-manager/release-26.11";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    plasma-manager = {
      url = "github:nix-community/plasma-manager";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };

    # Keep Numtide's dependency graph independent.
    llm-agents.url = "github:numtide/llm-agents.nix";

    omen-space.url = "github:lope-rdz-sh/omen-space/verified";

    areofyl-fetch = {
      url = "github:areofyl/fetch";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    plasma-slideshow = {
      url = "github:VasilKalchev/plasma-multi-monitor-slideshow";
      flake = false;
    };

    treefmt-nix = {
      url = "github:numtide/treefmt-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    lanzaboote = {
      url = "github:nix-community/lanzaboote/v1.2.0";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      areofyl-fetch,
      home-manager,
      lanzaboote,
      llm-agents,
      nixpkgs-unstable,
      nixpkgs,
      omen-space,
      plasma-manager,
      plasma-slideshow,
      self,
      treefmt-nix,
      ...
    }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      treefmt = treefmt-nix.lib.evalModule pkgs ./treefmt.nix;
    in
    {
      formatter.${system} = treefmt.config.build.wrapper;

      packages.${system}.omen-space = omen-space.packages.${system}.omen-space;

      checks.${system} = {
        formatting = treefmt.config.build.check self;

        helpers =
          pkgs.runCommand "arrakis-helpers"
            {
              nativeBuildInputs = [
                pkgs.bash
                pkgs.file
                pkgs.git
                pkgs.python3
                pkgs.squashfs-tools
              ];
            }
            ''
              ln -s ${./scripts} scripts
              ln -s ${./home} home
              export PYTHONPATH="$PWD"
              python3 -B -m unittest discover -s ${./tests}
              touch "$out"
            '';
      };

      nixosConfigurations.arrakis = nixpkgs.lib.nixosSystem {
        modules = [
          ./configuration.nix
          lanzaboote.nixosModules.lanzaboote
          omen-space.nixosModules.default
          home-manager.nixosModules.home-manager

          {
            home-manager = {
              useGlobalPkgs = true;
              useUserPackages = true;
              extraSpecialArgs = {
                unstable = nixpkgs-unstable.legacyPackages.${system};
                llm-agents = llm-agents.packages.${system};
                inherit plasma-slideshow;
              };
              sharedModules = [
                plasma-manager.homeModules.plasma-manager
                areofyl-fetch.homeManagerModules.default
              ];
              users.lope = import ./home.nix;
            };
          }
        ];
      };
    };
}
