{ pkgs, lib, ... }:

{
  projectRootFile = "flake.nix";

  programs = {
    nixfmt.enable = true;
    tombi.enable = true;
    ruff-check.enable = true;
    ruff-format.enable = true;
  };

  settings.formatter = {
    # Apply safe fixes before formatting Python helpers and tests.
    ruff-check = {
      options = lib.mkAfter [ "--no-cache" ];
      priority = 0;
    };

    ruff-format = {
      options = lib.mkAfter [ "--no-cache" ];
      priority = 10;
    };

    deadnix = {
      command = lib.getExe pkgs.deadnix;
      options = [ "--fail" ];
      includes = [ "*.nix" ];
      priority = 100;
    };

    statix = {
      command = lib.getExe pkgs.statix;
      options = [ "check" ];
      includes = [ "*.nix" ];
      no-positional-arg-support = true;
      priority = 110;
    };

    tombi-lint = {
      command = lib.getExe pkgs.tombi;
      options = [
        "lint"
        "--offline"
      ];
      includes = [ "*.toml" ];
      priority = 100;
    };

    rumdl = {
      command = lib.getExe pkgs.rumdl;
      options = [
        "fmt"
        "--no-cache"
      ];
      includes = [ "*.md" ];
    };

    rumdl-check = {
      command = lib.getExe pkgs.rumdl;
      options = [
        "check"
        "--no-cache"
      ];
      includes = [ "*.md" ];
      priority = 100;
    };

    gitignore = {
      command = "${pkgs.python3}/bin/python3";
      options = [
        "-I"
        "${./scripts/gitignore.py}"
      ];
      includes = [
        ".gitignore"
        "**/.gitignore"
      ];
    };

    gitleaks = {
      command = lib.getExe pkgs.gitleaks;
      options = [
        "dir"
        "--redact"
        "--no-banner"
        "--log-level"
        "warn"
      ];
      includes = [
        "*"
        "**/*"
      ];
      no-positional-arg-support = true;
      priority = 200;
    };
  };
}
