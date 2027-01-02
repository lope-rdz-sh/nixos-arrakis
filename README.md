# Arrakis

Personal NixOS 26.11 configuration for an HP OMEN 16 with KDE Plasma 6, Wayland,
and Home Manager. The flake targets `nixosConfigurations.arrakis`.

## Daily use

| Command | Action | Push to GitHub |
| --- | --- | --- |
| `nix fmt` | Format and lint | No |
| `python3 scripts/arrakis.py check` | Validate and build locally | No |
| `nh os build` | Validate and build | Yes |
| `nh os switch` | Build and activate | Yes |
| `topgrade` | Update the system and applications | Yes, for NixOS |

**The repository is public.** Review staged files and pending commits before
publishing. The Arrakis Bash function intercepts only the two exact nh commands
above. Run `type -a nh` to confirm it loads before the binary.

## Setup

Review disk UUIDs, boot settings, and drivers before using another machine. Keep
signing keys, LUKS headers, and recovery passphrases backed up separately.

1. As `lope`, compare the local `main` checkout with `/etc/nixos`.
2. Run `python3 scripts/arrakis.py link` and record the backup path.
3. Run `python3 scripts/arrakis.py check`, then activate the first generation
   with `command nh os switch . -H arrakis -- --no-update-lock-file`. If nh is
   unavailable, use `sudo nixos-rebuild switch --flake .#arrakis`.
4. Open a new Bash session. For HTTPS, run `gh auth setup-git`.

## Starting a new repository

Extract the archive into an empty directory. Keep the previous checkout until
the new system boots. From the directory containing `flake.nix`, run each
command only if the previous one succeeds.

```bash
git init -b main
git add .
nix fmt
git add -u
git diff --cached --check
git diff --cached --stat
python3 scripts/arrakis.py check
git commit -m "feat: initialize Arrakis NixOS configuration"
```

Review the staged files before committing. Once the remote name is available,
publish the single commit with the following command.

```bash
gh repo create lope-rdz-sh/nixos-arrakis --public --source=. --remote=origin --push
```

Keep the checkout at `~/Proyectos/nixos-config/nixos-arrakis`. Follow the setup
steps above to verify the link and activate the configuration. Open a new
terminal before running nh or Topgrade.

## Applications

- Place AppImages in `~/.appimage`. A user service reads their metadata without
  running them. Remove the image to delete its managed menu entry.
- Steam and RecompLauncher use the stable toolchain's library paths from
  `system/gaming.nix`. Restart both launchers after switching.

## Checks

Run `nix fmt` before `python3 scripts/arrakis.py check`. The check runs the
flake tests and uses `nh os build` when available. It preserves the lock file in
a checkout and can refresh it in a standalone copy.

## Cleanup

The persistent `nh-clean.timer` runs `nh clean all --keep 3 --optimise` weekly.
It keeps the three newest generations of each profile and protects the selected
generation even if it is older. Cleanup includes user profiles, build result
links, and direnv roots. After garbage collection, nh optimizes the store. Nix
also deduplicates new files as they enter the store.

Preview the cleanup without deleting anything.

```bash
sudo nh clean all --keep 3 --optimise --dry
```

To run the scheduled job now, use `sudo systemctl start nh-clean.service`.

## Updates

Stage intended changes by name. Unstaged edits and untracked files block
publication. The updater builds the staged tree, commits changes after success,
pushes to `origin/main`, and verifies the remote commit ID.

- `python3 scripts/arrakis.py update` updates the flake inputs. It skips
  activation when the build matches both the running system and the system
  profile.
- Topgrade also checks Magnitude. It restarts the running container only when
  the image changes. The service uses `127.0.0.1:10100` and the `magnitude`
  volume.

Run `python3 scripts/arrakis.py magnitude` to update only Magnitude. The `build`
and `switch` subcommands follow the same publication rules as the corresponding
Bash shortcuts.

## Recovery

If a push fails, run `git fetch origin` and inspect
`git log --oneline --left-right HEAD...origin/main`. Resolve any divergence
before retrying with `nh os build`.

If boot fails, select an earlier generation in systemd-boot. Rolling back does
not restore personal files or container data.

See [AGENTS.md](AGENTS.md) for editing conventions.

## Verified OMEN Space builds

The OMEN Space input follows the personal fork's `verified` branch. It advances
only after workspace CI and the Nix workflow succeed on the same main commit.
The helper resolves that branch directly through Git and requires `flake.lock`
to match the exact commit before building, avoiding stale Nix branch lookups.
Topgrade and the timer also require the verified package to be available from
the binary cache instead of silently compiling it locally. Topgrade refreshes
the input directly even if the hourly timer is disabled. Run `topgrade` for
normal maintenance or use the following command to update only the NixOS
configuration, including all its flake inputs.

```bash
topgrade --only custom_commands --custom-commands NixOS
```

The NixOS command validates, builds and activates the system before publishing
the lock update. The timer only prepares the next generation. A reboot alone
does not activate a generation built by the timer.

Home Manager installs and enables the per-user timer. No manual `systemctl link`
is required. While the user manager runs, the timer checks hourly. It skips
dirty checkouts and local commits that differ from GitHub main. A new pin
triggers validation and a system build before the helper commits and pushes the
lock file. It never activates the result. Run `nh os switch` or `topgrade` when
ready to apply it.

Use `python3 scripts/arrakis.py pin-omen` to check now. Inspect the schedule and
log with `systemctl --user list-timers arrakis-omen-pin.timer` and
`journalctl --user -u arrakis-omen-pin.service`. Disable automatic updates with
`systemctl --user disable --now arrakis-omen-pin.timer`.
