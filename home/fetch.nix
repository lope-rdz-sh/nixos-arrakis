{
  programs.fetch = {
    enable = true;
    labelColor = "cyan";

    speed = 1.0;
    spin = "xy";

    info = [
      "os"
      "host"
      "kernel"
      "uptime"
      "packages"
      "shell"
      "display"
      "wm"
      "theme"
      "icons"
      "terminal"
      "cpu"
      "gpu"
      "memory"
      "swap"
      "disk"
      "battery"
      "colors"
    ];
  };

  programs.bash = {
    enable = true;
    initExtra = ''
      if [[ ''${TERM_PROGRAM:-} == kwi && -t 1 ]]; then
        fetch
      fi
    '';
  };
}
