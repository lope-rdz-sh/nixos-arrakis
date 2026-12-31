{
  config,
  lib,
  pkgs,
  ...
}:

{
  home.packages = [
    # IDEs and text editors.
    pkgs.vscode.fhs
    pkgs.qtcreator
    pkgs.kdePackages.kdevelop
    pkgs.kdePackages.kate

    # KDE development tools.
    pkgs.kdePackages.kapptemplate
    pkgs.kdePackages.kompare
    pkgs.okteta

    # Languages and compilers.
    pkgs.gcc
    pkgs.python3

    # Keep GCC as the default C and C++ compiler.
    (pkgs.runCommand "clang-tools-for-path" { } ''
      mkdir -p "$out/bin"
      ln -s ${lib.getBin pkgs.llvmPackages.clang}/bin/clang* "$out/bin/"
      "$out/bin/clang" --version
      "$out/bin/clang++" --version
    '')
    pkgs.llvmPackages.lld
    pkgs.llvmPackages.llvm

    # Development libraries.
    pkgs.vulkan-loader.dev
    pkgs.shaderc.dev
    pkgs.ffmpeg_9.dev
    pkgs.sdl3.dev

    # Development utilities.
    pkgs.pkg-config
    pkgs.gh
    pkgs.distrobox

    # Nix development tools.
    pkgs.nixd
    pkgs.nixfmt
  ];

  home.sessionSearchVariables.PKG_CONFIG_PATH = [
    "${config.home.profileDirectory}/lib/pkgconfig"
    "${config.home.profileDirectory}/share/pkgconfig"
  ];

  programs.direnv = {
    enable = true;
    nix-direnv.enable = true;
  };
}
