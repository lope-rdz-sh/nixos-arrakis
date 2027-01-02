{
  programs.nh = {
    enable = true;
    flake = "/etc/nixos";

    clean = {
      enable = true;
      dates = "weekly";
      extraArgs = "--keep 3 --optimise";
    };
  };

  nix.settings = {
    experimental-features = [
      "nix-command"
      "flakes"
    ];

    auto-optimise-store = true;

    extra-substituters = [
      "https://lope-rdz-sh.cachix.org"
    ];

    extra-trusted-public-keys = [
      "lope-rdz-sh.cachix.org-1:9gv8vIH4heBGLCGhnq+Vl6Q5t7XOnmKDFDy/k29wsbA="
    ];
  };

  services.fstrim = {
    enable = true;
    interval = "weekly";
  };
}
