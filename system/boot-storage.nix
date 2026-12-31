{ pkgs, lib, ... }:

{
  boot = {
    # Let Lanzaboote manage boot entries.
    loader = {
      systemd-boot.enable = lib.mkForce false;
      efi.canTouchEfiVariables = true;
    };

    lanzaboote = {
      enable = true;
      pkiBundle = "/var/lib/sbctl";
      configurationLimit = 10;
    };

    plymouth = {
      enable = true;
      theme = "bgrt";
    };

    consoleLogLevel = 3;
    kernelParams = [
      "quiet"
      "udev.log_level=3"
    ];

    zswap = {
      enable = true;
      maxPoolPercent = 20;
    };

    kernelPackages = pkgs.linuxPackages_latest;

    initrd = {
      systemd.tpm2.enable = true;

      # Load amdgpu early for native resolution.
      kernelModules = [ "amdgpu" ];

      luks.devices = {
        "luks-56921e24-1b36-4a04-8940-ab17111c5249" = {
          allowDiscards = true;
          crypttabExtraOpts = [ "tpm2-device=auto" ];
        };

        # Unlock swap before resuming.
        "luks-3d358f7e-d7f1-44d0-9ea5-4264b5173d0c" = {
          device = "/dev/disk/by-uuid/3d358f7e-d7f1-44d0-9ea5-4264b5173d0c";
          crypttabExtraOpts = [ "tpm2-device=auto" ];
        };
      };
    };
  };

  environment.systemPackages = [
    pkgs.sbctl
    pkgs.efitools
    pkgs.efibootmgr
  ];

  fileSystems."/".options = [
    "compress=zstd:3"
    "noatime"
    "nodiscard"
  ];
}
