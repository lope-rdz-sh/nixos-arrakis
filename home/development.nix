{
  config,
  lib,
  pkgs,
  ...
}:

{
  home.packages = [
    # IDEs and text editors.
    pkgs.vscode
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
    pkgs.rustup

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
    pkgs.gnumake
    pkgs.glslang
    pkgs.pkg-config
    pkgs.gh
    pkgs.distrobox

    # Nix development tools.
    pkgs.nixd
    pkgs.nixfmt
  ];

  home.sessionVariables = {
    CARGO_HOME = "${config.home.homeDirectory}/.cargo";
    RUSTUP_HOME = "${config.home.homeDirectory}/.rustup";
  };

  home.sessionSearchVariables.PKG_CONFIG_PATH = [
    "${config.home.profileDirectory}/lib/pkgconfig"
    "${config.home.profileDirectory}/share/pkgconfig"
  ];

  # Keep declarative rustup ahead of shims in ~/.cargo/bin.
  programs.bash.initExtra = ''
    case ":$PATH:" in
      *":${config.home.homeDirectory}/.cargo/bin:"*) ;;
      *) export PATH="$PATH:${config.home.homeDirectory}/.cargo/bin" ;;
    esac
  '';

  programs.direnv = {
    enable = true;
    nix-direnv.enable = true;
  };
}
