"""Test maintenance against disposable repositories and simulated services."""

import contextlib
import fcntl
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import arrakis as app


class Maintenance(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.work = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = self.work / "local"
        self.root.mkdir()
        self.lock = self.root / "flake.lock"
        self.lock.write_text("original")
        (self.root / "hardware-configuration.nix").touch()
        self.remote = self.work / "remote"
        stack.enter_context(
            patch.multiple(
                app,
                ROOT=self.root,
                TARGET=self.work / "link",
                ORIGINS={str(self.remote)},
                CURRENT=self.work / "current",
                PROFILE=self.work / "profile",
            )
        )
        stack.enter_context(
            patch.dict(
                os.environ,
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_CONFIG_NOSYSTEM="1",
                GIT_ALLOW_PROTOCOL="file",
                GIT_TERMINAL_PROMPT="0",
            )
        )
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
            os.environ.pop(key, None)
        self.rev = "a" * 40
        self.lock_rev = self.rev
        self.cache_miss = False
        self.calls = []
        self.original_run = app.run
        stack.enter_context(patch.object(app, "run", self.run_tool))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def run_tool(self, *args, **kwargs):
        if args[:2] == ("git", "ls-remote") and args[-1] == "refs/heads/verified":
            return f"{self.rev}\trefs/heads/verified"
        if args[0] == "git":
            return self.original_run(*args, **kwargs)
        self.calls.append(args)
        if args[:2] == ("nix", "build") and self.cache_miss:
            raise subprocess.CalledProcessError(1, args)
        if args[:3] == ("nix", "flake", "update"):
            (kwargs["cwd"] / "flake.lock").write_text(
                json.dumps(
                    {
                        "nodes": {
                            "root": {"inputs": {"omen-space": "omen-space"}},
                            "omen-space": {
                                "original": {"ref": "verified"},
                                "locked": {"rev": self.lock_rev},
                            },
                        }
                    }
                )
            )
        return ""

    def init_repo(self):
        app.git("init", "-q", "-b", "main")
        app.git("init", "-q", "--bare", "-b", "main", self.remote)
        app.git("config", "user.name", "Test")
        app.git("config", "user.email", "test@example.invalid")
        app.git("remote", "add", "origin", self.remote)
        app.git("add", ".")
        app.git("commit", "-qm", "initial")
        app.TARGET.symlink_to(self.root)

    @patch("shutil.which", return_value=None)
    def test_lock_policy(self, _which):
        app.check(self.root)
        self.assertIn(("nix", "flake", "lock", "."), self.calls)
        self.calls.clear()
        (self.root / ".git").mkdir()
        app.check(self.root)
        self.assertNotIn(("nix", "flake", "lock", "."), self.calls)
        self.assertTrue(any(c[:3] == ("nix", "build", "--no-link") for c in self.calls))
        self.lock.rename(self.work / "external")
        self.lock.symlink_to(self.work / "external")
        with self.assertRaises(RuntimeError):
            app.check(self.root)

    def test_publish(self):
        self.init_repo()
        (self.root / "staged file").write_text("saved")
        app.git("add", ".")
        for mode, actions in (
            ("build", ["build"]),
            ("switch", ["build", "switch"]),
            ("update", ["build", "switch"]),
        ):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as work:
                self.calls.clear()
                app.publish(mode, Path(work))
                self.assertEqual([x[2] for x in self.calls if x[0] == "nh"], actions)
                self.assertEqual(
                    app.git("rev-parse", "HEAD"),
                    app.git("--git-dir", self.remote, "rev-parse", "main"),
                )
                self.assertFalse(app.git("status", "--porcelain"))
        self.assertIn(
            (
                "nix",
                "flake",
                "update",
                "--refresh",
                "--override-input",
                "omen-space",
                f"github:lope-rdz-sh/omen-space/{self.rev}",
            ),
            self.calls,
        )
        self.assertIn(self.rev, self.lock.read_text())
        self.assertEqual(app.git("rev-list", "--count", "HEAD"), "3")

    def test_invalid_verified_ref_and_stale_lock_are_rejected(self):
        self.lock_rev = "b" * 40
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            app.update_inputs(self.root, omen_only=False)
        self.rev = "main"
        with self.assertRaisesRegex(RuntimeError, "Cannot resolve"):
            app.update_inputs(self.root, omen_only=True)

    def preflight(self):
        return (
            "nix",
            "build",
            "--no-link",
            "--no-update-lock-file",
            "--max-jobs",
            "0",
            "--option",
            "builders",
            "",
            ".#packages.x86_64-linux.omen-space",
        )

    def test_verified_updates_require_a_cache_hit(self):
        self.init_repo()
        (self.root / "staged").write_text("saved")
        app.git("add", ".")
        base = app.git("rev-parse", "HEAD")
        self.cache_miss = True
        with (
            tempfile.TemporaryDirectory() as work,
            self.assertRaisesRegex(RuntimeError, "binary cache"),
        ):
            app.publish("update", Path(work))
        self.assertIn(self.preflight(), self.calls)
        self.assertFalse(any(c[0] == "nh" for c in self.calls))
        self.assertEqual(app.git("rev-parse", "HEAD"), base)
        self.assertFalse(app.git("--git-dir", self.remote, "branch", "--list"))
        self.cache_miss = False
        self.calls.clear()
        with tempfile.TemporaryDirectory() as work:
            app.publish("update", Path(work))
        self.assertIn(self.preflight(), self.calls)
        self.assertIn(
            (
                "nix",
                "flake",
                "update",
                "--refresh",
                "--override-input",
                "omen-space",
                f"github:lope-rdz-sh/omen-space/{self.rev}",
            ),
            self.calls,
        )
        self.assertEqual(
            [x[2] for x in self.calls if x[0] == "nh"], ["build", "switch"]
        )

    def test_verified_pin_requires_a_cache_hit(self):
        self.init_repo()
        app.git("push", "origin", "main")
        base = app.git("rev-parse", "HEAD")
        self.cache_miss = True
        with self.assertRaisesRegex(RuntimeError, "binary cache"):
            app.publish("pin-omen", self.work)
        self.assertIn(self.preflight(), self.calls)
        self.assertFalse(any(c[0] == "nh" for c in self.calls))
        self.assertEqual(app.git("rev-parse", "HEAD"), base)
        self.assertEqual(app.git("--git-dir", self.remote, "rev-parse", "main"), base)

    def test_local_build_does_not_require_cache_hit(self):
        self.init_repo()
        self.cache_miss = True
        app.publish("build", self.work)
        self.assertNotIn(self.preflight(), self.calls)
        self.assertEqual([x[2] for x in self.calls if x[0] == "nh"], ["build"])

    def test_verified_pin_only_builds_and_publishes_lock(self):
        self.init_repo()
        app.git("push", "origin", "main")
        self.calls.clear()
        app.publish("pin-omen", self.work)
        self.assertIn(
            (
                "nix",
                "flake",
                "update",
                "omen-space",
                "--refresh",
                "--override-input",
                "omen-space",
                f"github:lope-rdz-sh/omen-space/{self.rev}",
            ),
            self.calls,
        )
        self.assertEqual([x[2] for x in self.calls if x[0] == "nh"], ["build"])
        self.assertEqual(app.git("diff", "--name-only", "HEAD~", "HEAD"), "flake.lock")
        self.assertEqual(
            app.git("rev-parse", "HEAD"),
            app.git("--git-dir", self.remote, "rev-parse", "main"),
        )
        self.calls.clear()
        with tempfile.TemporaryDirectory() as work:
            app.publish("pin-omen", Path(work))
        self.assertFalse(any(x[0] == "nh" for x in self.calls))
        self.assertEqual(app.git("rev-list", "--count", "HEAD"), "2")

    def test_verified_pin_skips_local_work(self):
        self.init_repo()
        app.git("push", "origin", "main")
        base = app.git("rev-parse", "HEAD")
        (self.root / "private").write_text("pending")
        app.publish("pin-omen", self.work)
        app.git("add", "private")
        app.publish("pin-omen", self.work)
        app.git("commit", "-qm", "local")
        app.publish("pin-omen", self.work)
        self.assertFalse(self.calls)
        self.assertEqual(app.git("--git-dir", self.remote, "rev-parse", "main"), base)

    def test_unchanged_system(self):
        self.init_repo()
        (self.work / "system-result").touch()
        for path in (app.CURRENT, app.PROFILE):
            path.symlink_to(self.work / "system-result")
        app.validate(
            "update", app.git("rev-parse", "HEAD"), app.git("write-tree"), self.work
        )
        builds = [c for c in self.calls if c[0] == "nh"]
        self.assertEqual(len(builds), 1)
        self.assertEqual(builds[0][2], "build")
        self.assertEqual(
            builds[0][builds[0].index("--out-link") + 1], self.work / "system-result"
        )

    def test_local_nh_build(self):
        existing = self.work / "result"
        existing.write_text("unchanged")
        with patch("shutil.which", return_value="/bin/nh"):
            app.check(self.root)
        (cmd,) = [c for c in self.calls if c[0] == "nh"]
        self.assertEqual(
            cmd[:7], ("nh", "os", "build", self.root, "-H", "arrakis", "--out-link")
        )
        self.assertEqual(cmd[-2:], ("--", "--no-update-lock-file"))
        self.assertFalse(cmd[7].parent.exists())
        self.assertEqual(existing.read_text(), "unchanged")
        self.assertFalse(any(c[:2] == ("nix", "build") for c in self.calls))

    def test_failed_nh_build_does_not_fall_back(self):
        def fail(*args, **kwargs):
            if args[0] == "nh":
                raise subprocess.CalledProcessError(1, args)
            return self.run_tool(*args, **kwargs)

        with (
            patch("shutil.which", return_value="/bin/nh"),
            patch.object(app, "run", fail),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            app.check(self.root)
        self.assertFalse(any(c[:2] == ("nix", "build") for c in self.calls))

    def test_reject_dirty_checkout_and_wrong_origin(self):
        self.init_repo()
        base, tree = app.git("rev-parse", "HEAD"), app.git("write-tree")
        for path in (self.root / "untracked", self.lock):
            path.write_text("changed")
            with self.assertRaises(RuntimeError):
                app.verify(base, tree)
            path.unlink()
        app.git("config", "remote.origin.mirror", "true")
        with self.assertRaises(RuntimeError):
            app.origin()
        app.git("config", "remote.origin.mirror", "false")
        app.git("remote", "set-url", "--push", "origin", str(self.work / "other"))
        with self.assertRaises(RuntimeError):
            app.origin()

    def test_build_lock(self):
        self.init_repo()
        with (self.root / ".git/arrakis-update.lock").open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            with (
                patch.object(app, "checkout"),
                patch.object(app.shutil, "which", return_value="nh"),
                self.assertRaisesRegex(RuntimeError, "already running"),
            ):
                app.update("build")

    def test_failed_build_preserves_checkout(self):
        self.init_repo()
        base = app.git("rev-parse", "HEAD")
        with (
            patch.object(app, "check", side_effect=RuntimeError("failed check")),
            self.assertRaisesRegex(RuntimeError, "failed check"),
        ):
            app.publish("update", self.work)
        self.assertEqual(app.git("rev-parse", "HEAD"), base)
        self.assertFalse(app.git("status", "--porcelain"))
        self.assertFalse(app.git("--git-dir", self.remote, "branch", "--list"))

    def test_hardware_mismatch(self):
        app.TARGET.mkdir()
        (app.TARGET / "hardware-configuration.nix").write_text("different")
        with self.assertRaisesRegex(RuntimeError, "Hardware configuration"):
            app.check(self.root)
        self.assertFalse(self.calls)

    def test_changed_snapshot(self):
        self.init_repo()

        def mutate(root, mode):
            (root / "unexpected").touch()

        with (
            patch.object(app, "check", mutate),
            self.assertRaisesRegex(RuntimeError, "inputs changed"),
        ):
            app.publish("update", self.work)
        self.assertEqual(self.lock.read_text(), "original")
        self.assertFalse(app.git("--git-dir", self.remote, "branch", "--list"))

    def test_link_restores_backup(self):
        self.init_repo()
        app.TARGET.unlink()
        app.TARGET.symlink_to(self.work / "gone")

        def sudo(tool, cmd, *args, **kwargs):
            self.assertEqual(tool, "sudo")
            if cmd == "ln":
                raise OSError("failed link")
            return self.original_run(cmd, *args, **kwargs)

        with (
            patch.object(app, "run", sudo),
            patch.object(app, "checkout"),
            self.assertRaises(OSError),
        ):
            app.link()
        self.assertEqual(app.TARGET.readlink(), self.work / "gone")

    def test_magnitude(self):
        for state, ids, restart in (
            ("inactive", [], False),
            ("active", ["a" * 64, "sha256:" + "a" * 64], False),
            ("active", ["a" * 64, "b" * 64], True),
        ):
            with patch.object(
                app, "run", side_effect=[None, state, *ids, None]
            ) as tool:
                app.magnitude()
                args = tool.call_args.args
                self.assertEqual(
                    args[:3] == ("sudo", "systemctl", "try-restart"), restart
                )
        with (
            patch.object(app, "run", side_effect=[None, "active", "bad"]),
            self.assertRaises(RuntimeError),
        ):
            app.magnitude()

    def test_shell_hooks(self):
        def hook(name):
            text = Path(f"home/{name}.nix").read_text()
            return (
                text.split("initExtra = ''", 1)[1]
                .split("\n  '';", 1)[0]
                .split("\n    '';", 1)[0]
            )

        shell = (
            hook("fetch").replace("''${", "${")
            + "\n"
            + hook("maintenance").replace("${maintenance}", "echo wrap")
        )
        shell += "\nnh os build; nh os switch; nh os switch --dry; nh os; nh"
        result = subprocess.run(
            ["bash", "-eu", "-c", 'function command { echo pass "$@"; }\n' + shell],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "wrap build",
                "wrap switch",
                "pass nh os switch --dry",
                "pass nh os",
                "pass nh",
            ],
        )

    def test_inherited_git_paths(self):
        self.init_repo()
        with patch.dict(
            os.environ,
            GIT_DIR=str(self.remote),
            GIT_WORK_TREE="/",
            GIT_INDEX_FILE=str(self.work / "other"),
        ):
            self.assertEqual(app.git("rev-parse", "--show-toplevel"), str(self.root))
            self.assertEqual(app.git("write-tree"), app.git("rev-parse", "HEAD^{tree}"))
        self.assertFalse((self.work / "other").exists())

    def test_private_paths(self):
        self.init_repo()
        for name in (".env", ".env.live", "local.KEY", "priv.pem"):
            with self.subTest(name=name):
                (self.root / name).touch()
                app.git("add", "-f", name)
                with self.assertRaisesRegex(RuntimeError, "private"):
                    app.publish("build", self.work)
                app.git("rm", "-f", name)
        self.assertFalse(app.git("--git-dir", self.remote, "branch", "--list"))

    def test_isolated_objects(self):
        self.init_repo()

        def unexpected(root, mode):
            (root / ".env").write_text("discard this output")

        with (
            patch.object(app, "check", unexpected),
            self.assertRaisesRegex(RuntimeError, "inputs changed"),
        ):
            app.publish("build", self.work)
        blob = app.git("hash-object", self.work / "src/.env")
        self.assertEqual(app.git("rev-list", "--all", "--count"), "1")
        self.assertFalse((self.root / ".git/objects" / blob[:2] / blob[2:]).exists())
        self.assertTrue((self.work / "objects" / blob[:2] / blob[2:]).exists())

    def test_push_timeout(self):
        self.init_repo()
        calls = []

        def timeout(*args, **kwargs):
            if args[:2] == ("git", "push"):
                calls.append(kwargs["timeout"])
                raise subprocess.TimeoutExpired("push", 300)
            return self.run_tool(*args, **kwargs)

        with (
            patch.object(app, "run", timeout),
            self.assertRaisesRegex(RuntimeError, "status unknown"),
        ):
            app.publish("build", self.work)
        self.assertEqual(calls, [300])

    def test_link_verification_rollback(self):
        self.init_repo()
        app.TARGET.unlink()
        app.TARGET.symlink_to(self.work / "previous")

        def sudo(tool, *args, **kwargs):
            self.assertEqual(tool, "sudo")
            return self.original_run(*args, **kwargs)

        with (
            patch.object(app, "run", sudo),
            patch.object(app, "checkout"),
            patch.object(app, "same", return_value=False),
            self.assertRaisesRegex(RuntimeError, "verification"),
        ):
            app.link()
        self.assertEqual(app.TARGET.readlink(), self.work / "previous")

    def test_parse_output_discarded(self):
        app.check(self.root)
        with patch("subprocess.run") as invoked:
            self.original_run("nix-instantiate", "--parse", "file.nix", discard=True)
            self.assertEqual(invoked.call_args.kwargs["stdout"], subprocess.DEVNULL)
        self.assertTrue(any(c[0] == "nix-instantiate" for c in self.calls))

    def test_magnitude_timeout(self):
        with (
            patch.object(
                app, "run", side_effect=[None, subprocess.TimeoutExpired("show", 30)]
            ) as cmd,
            self.assertRaises(subprocess.TimeoutExpired),
        ):
            app.magnitude()
        self.assertEqual(cmd.call_count, 2)
        self.assertEqual(cmd.call_args.kwargs["timeout"], 30)

    def test_snapshot_passes(self):
        self.init_repo()
        with patch.object(app, "git", wraps=app.git) as commands:
            app.validate(
                "build", app.git("rev-parse", "HEAD"), app.git("write-tree"), self.work
            )
        scans = [c for c in commands.call_args_list if c.args[:2] == ("add", "-f")]
        self.assertEqual(len(scans), 2)

    def test_non_lock_update_rejected(self):
        self.init_repo()

        def change(*args, **kwargs):
            if args[:3] == ("nix", "flake", "update"):
                (kwargs["cwd"] / "unexpected").touch()
            return self.run_tool(*args, **kwargs)

        with (
            patch.object(app, "run", change),
            self.assertRaisesRegex(RuntimeError, "outside flake.lock"),
        ):
            app.publish("update", self.work)
        self.assertEqual(self.lock.read_text(), "original")

    def test_remote_verification_timeout(self):
        self.init_repo()
        calls = []

        def delayed(*args, **kwargs):
            if args[:2] == ("git", "ls-remote"):
                self.assertEqual(kwargs["timeout"], 60)
                raise subprocess.TimeoutExpired("ls-remote", 60)
            if args[:2] == ("git", "push"):
                calls.append(args)
            return self.run_tool(*args, **kwargs)

        with (
            patch.object(app, "run", delayed),
            self.assertRaises(subprocess.TimeoutExpired),
        ):
            app.publish("build", self.work)
        self.assertEqual(len(calls), 1)
        self.assertIn("--recurse-submodules=no", calls[0])
        self.assertEqual(
            app.git("--git-dir", self.remote, "rev-parse", "main"),
            app.git("rev-parse", "HEAD"),
        )
