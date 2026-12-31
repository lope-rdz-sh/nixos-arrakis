{ config, ... }:

{
  virtualisation.oci-containers = {
    backend = "podman";

    containers.magnitude = {
      image = "docker.io/magnitudedev/magnitude:latest";
      autoStart = true;

      ports = [ "127.0.0.1:10100:10100" ];
      volumes = [ "magnitude:/data" ];

      extraOptions = [
        "--device=/dev/dri"
        "--group-add=${toString config.users.groups.render.gid}"
        # Avoid Tailscale MagicDNS timeouts.
        "--dns=1.1.1.1"
        "--dns=9.9.9.9"
      ];
    };
  };
}
