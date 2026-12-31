# Arrakis editing guide

- Run `git status -sb`, `git diff`, and `git diff --cached`. Preserve edits.
- Keep system modules in `system/`, user modules in `home/`, and helpers in
  `scripts/`. Leave generated hardware settings and the state version intact.
- Use concise US English. Explain only nonobvious decisions. Keep comments above
  the code, within 80 columns, and end them with a period.
- Stage new files by name. Run `nix fmt`, review the diff, and run
  `python3 -B -m unittest discover -s tests` with Bash, Git, Coreutils, file,
  and SquashFS tools on `PATH`.
- Use `python3 scripts/arrakis.py check` for local validation. The nh wrappers
  and Topgrade can publish to GitHub. See [README.md](README.md).
- Keep secrets out of Git. Use Conventional Commits for manual commits.
