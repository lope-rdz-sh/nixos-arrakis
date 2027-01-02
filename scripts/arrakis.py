"""Validate, activate, and publish the Arrakis configuration."""

import argparse
import difflib
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path("/etc/nixos")
CURRENT = Path("/run/current-system")
PROFILE = Path("/nix/var/nix/profiles/system")
ORIGINS = {
    "https://github.com/lope-rdz-sh/nixos-arrakis.git",
    "git@github.com:lope-rdz-sh/nixos-arrakis.git",
}
SYSTEM = ".#nixosConfigurations.arrakis.config.system.build.toplevel"
FROZEN = "--no-update-lock-file"


def run(*args, cwd=None, capture=False, env=None, timeout=None, discard=False):
    if args[0] in ("git", "nix", "nix-instantiate", "nh"):
        overrides = env or {}
        # Never inherit a different repository or index from a parent process.
        env = os.environ.copy()
        for key in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_NAMESPACE",
        ):
            env.pop(key, None)
        env.update(overrides)
    result = subprocess.run(
        args,
        cwd=cwd or ROOT,
        env=env,
        check=True,
        text=True,
        timeout=timeout,
        stdout=subprocess.DEVNULL if discard else subprocess.PIPE if capture else None,
    )
    if capture:
        return result.stdout.rstrip("\n")


def git(*args, env=None, timeout=None):
    return run("git", *args, env=env, capture=True, timeout=timeout)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def lock_file(root):
    path = root / "flake.lock"
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size,
        f"Expected a nonempty regular file at {path}.",
    )
    return path


def same(left, right):
    return left.exists() and right.exists() and left.samefile(right)


def check_hardware(root):
    hardware = TARGET / "hardware-configuration.nix"
    if TARGET.is_dir():
        require(
            hardware.read_bytes() == (root / hardware.name).read_bytes(),
            f"Hardware configuration differs from {hardware}. Review both files.",
        )


def checkout():
    require(
        os.geteuid() != 0 and ROOT.stat().st_uid == os.geteuid(),
        "Run as the checkout owner.",
    )
    require(
        git("rev-parse", "--show-toplevel") == str(ROOT)
        and git("branch", "--show-current") == "main",
        "Expected the root of main.",
    )
    lock_file(ROOT)


def link():
    if TARGET.is_symlink() and same(TARGET, ROOT):
        print(f"Already linked to {ROOT}")
        return
    checkout()
    require(
        TARGET not in ROOT.parents and ROOT != TARGET,
        "Move the checkout outside /etc/nixos.",
    )
    require(
        (ROOT / "hardware-configuration.nix").is_file(),
        "Missing hardware configuration.",
    )
    check_hardware(ROOT)
    backup = None
    created = False
    if TARGET.is_symlink() or TARGET.exists():
        if not TARGET.is_symlink():
            require(TARGET.is_dir(), f"Unexpected file at {TARGET}.")
            status = subprocess.run(
                ["mountpoint", "-q", TARGET], check=False
            ).returncode
            require(status == 32, f"Cannot move {TARGET}. Check mount points.")
        backup = (
            Path(run("sudo", "mktemp", "-d", f"{TARGET}.backup.XXXXXXXX", capture=True))
            / "nixos"
        )
    try:
        if backup:
            print(f"Backing up the previous configuration at {backup}.", flush=True)
            run("sudo", "mv", "-T", "--", TARGET, backup)
        run("sudo", "ln", "-sT", "--", ROOT, TARGET)
        created = True
        require(
            same(TARGET / "flake.lock", ROOT / "flake.lock"),
            "Link verification failed.",
        )
    except (OSError, RuntimeError, subprocess.CalledProcessError, KeyboardInterrupt):
        if created and TARGET.is_symlink() and TARGET.readlink() == ROOT:
            run("sudo", "unlink", "--", TARGET)
        if backup and not TARGET.exists() and not TARGET.is_symlink():
            run("sudo", "mv", "-nT", "--", backup, TARGET)
        raise
    print(f"{TARGET} -> {ROOT}")


def nh(action, source, output=None):
    options = ["--out-link", output] if output is not None else []
    run(
        "nh",
        "os",
        action,
        source,
        "-H",
        "arrakis",
        *options,
        "--",
        FROZEN,
        cwd=source.parent,
    )


def check(root, mode="local"):
    lock = lock_file(root)
    check_hardware(root)
    for pattern in ("*.nix", "system/*.nix", "home/*.nix"):
        for path in sorted(root.glob(pattern)):
            run("nix-instantiate", "--parse", path, cwd=root, discard=True)

    # Only standalone archives may need lock file normalization.
    if (
        mode == "local"
        and not (root / ".git").exists()
        and not same(root, TARGET)
        and os.access(root, os.W_OK)
        and os.access(lock, os.W_OK)
    ):
        before = lock.read_text().splitlines(True)
        run("nix", "flake", "lock", ".", cwd=root)
        after = lock.read_text().splitlines(True)
        if before != after:
            print("Nix updated flake.lock. Keep this copy for installation.")
            sys.stdout.writelines(
                difflib.unified_diff(before, after, "original", "flake.lock")
            )
    run("nix", "flake", "check", FROZEN, ".", cwd=root)
    if mode != "local":
        nh("build", root, root.parent / "system-result")
    elif shutil.which("nh"):
        # Keep local checks from overwriting an existing result link.
        with tempfile.TemporaryDirectory(prefix="arrakis-check-") as work:
            nh("build", root, Path(work) / "result")
    else:
        # Bootstrap systems that do not have nh yet.
        run("nix", "build", "--no-link", FROZEN, "--print-out-paths", SYSTEM, cwd=root)
    print("Build succeeded without activation.", flush=True)


def magnitude():
    image = "docker.io/magnitudedev/magnitude:latest"
    unit = "podman-magnitude.service"
    run("sudo", "podman", "pull", image)
    state = run(
        "systemctl",
        "show",
        "--property=ActiveState",
        "--value",
        unit,
        capture=True,
        timeout=30,
    )
    if state == "inactive":
        print("Magnitude is stopped. The new image is ready for the next start.")
        return
    require(state == "active", f"Unexpected service state: {state}. Check {unit}.")

    def inspect(kind, field, name):
        value = run(
            "sudo",
            "podman",
            kind,
            "inspect",
            "--format",
            field,
            name,
            capture=True,
            timeout=30,
        )
        digest = value.removeprefix("sha256:")
        require(
            re.fullmatch("[0-9a-f]{64}", digest), "Invalid image ID. Skipping restart."
        )
        return digest

    if inspect("image", "{{.Id}}", image) == inspect(
        "container", "{{.Image}}", "magnitude"
    ):
        print("Magnitude is up to date.")
    else:
        run("sudo", "systemctl", "try-restart", unit)


def origin():
    for flags in ((), ("--push",)):
        url = git("remote", "get-url", *flags, "--all", "origin")
        require(url in ORIGINS, "Check the fetch and push URLs for origin.")
    mirror = git(
        "config", "--bool", "--default", "false", "--get", "remote.origin.mirror"
    )
    require(mirror == "false", "Disable mirror mode for origin.")


def verify(base, tree):
    require(
        git("branch", "--show-current") == "main"
        and git("rev-parse", "HEAD") == base
        and git("write-tree") == tree,
        "Branch, HEAD, or index changed. Review git status -sb.",
    )
    if git("diff", "--name-only", "-z") or git(
        "ls-files", "--others", "--exclude-standard", "-z"
    ):
        run("git", "status", "-sb")
        raise RuntimeError("Stage intended changes or stash unrelated work.")


def update_inputs(src, omen_only):
    # A cached GitHub branch lookup can lag behind a successful promotion.
    remote = git(
        "ls-remote",
        "--exit-code",
        "https://github.com/lope-rdz-sh/omen-space.git",
        "refs/heads/verified",
        timeout=60,
    )
    match = re.fullmatch(r"([0-9a-f]{40})\trefs/heads/verified", remote)
    require(match is not None, "Cannot resolve the verified OMEN Space revision.")
    revision = match.group(1)
    inputs = ["omen-space"] if omen_only else []
    run(
        "nix",
        "flake",
        "update",
        *inputs,
        "--refresh",
        "--override-input",
        "omen-space",
        f"github:lope-rdz-sh/omen-space/{revision}",
        cwd=src,
    )
    nodes = json.loads(lock_file(src).read_text())["nodes"]
    omen = nodes[nodes["root"]["inputs"]["omen-space"]]
    require(
        omen["locked"]["rev"] == revision and omen["original"].get("ref") == "verified",
        "The OMEN Space lock does not match the verified revision.",
    )


def require_cached_omen(src):
    try:
        run(
            "nix",
            "build",
            "--no-link",
            FROZEN,
            "--max-jobs",
            "0",
            "--option",
            "builders",
            "",
            ".#packages.x86_64-linux.omen-space",
            cwd=src,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "The verified OMEN Space package is missing from the binary cache; "
            "refusing to build it locally."
        ) from error


def validate(mode, base, tree, work):
    src = work / "src"
    src.mkdir()
    # Use a private index for both export and verification.
    objects = work / "objects"
    objects.mkdir()
    original = (ROOT / git("rev-parse", "--git-path", "objects")).resolve()
    # Temporary build output must never enter the checkout's object store.
    env = {
        "GIT_INDEX_FILE": str(work / "index"),
        "GIT_WORK_TREE": str(src),
        "GIT_OBJECT_DIRECTORY": str(objects),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": json.dumps(
            str(original), ensure_ascii=False
        ),
    }
    git("read-tree", tree, env=env)
    git("checkout-index", "--all", env=env)

    def snapshot():
        git("read-tree", "--empty", env=env)
        git("add", "-f", "-A", "--", ".", env=env)
        return git("write-tree", env=env)

    require(snapshot() == tree, "The exported files differ from the index.")
    if mode in ("pin-omen", "update"):
        update_inputs(src, omen_only=mode == "pin-omen")
    lock = lock_file(src)
    expected = tree
    if mode in ("update", "pin-omen"):
        expected = snapshot()
        if mode == "pin-omen" and expected == tree:
            print("OMEN Space is already pinned to the verified build.")
            return tree, lock.read_bytes()
        require(
            not git(
                "diff",
                "--name-only",
                tree,
                expected,
                "--",
                ".",
                ":(exclude)flake.lock",
                env=env,
            ),
            "Unexpected changes outside flake.lock.",
        )
    data = lock.read_bytes()
    if mode in ("update", "pin-omen"):
        require_cached_omen(src)
    check(src, mode)
    require(snapshot() == expected, "Build inputs changed during validation.")
    verify(base, tree)
    result = work / "system-result"
    if mode == "update" and same(result, CURRENT) and same(result, PROFILE):
        print("The running system and profile match the build. Skipping activation.")
    elif mode not in ("build", "pin-omen"):
        nh("switch", src)
        require(snapshot() == expected, "Build inputs changed during activation.")
        verify(base, tree)
    return expected, data


def publish(mode, work):
    origin()
    base, tree = git("rev-parse", "HEAD"), git("write-tree")
    if mode == "pin-omen":
        # Never publish a user's staged changes or unpushed commits on a timer.
        if tree != git("rev-parse", "HEAD^{tree}") or git("status", "--porcelain"):
            print("Skipping automatic pin because the checkout has changes.")
            return
        remote = git(
            "ls-remote", "--exit-code", "origin", "refs/heads/main", timeout=60
        )
        if remote != f"{base}\trefs/heads/main":
            print("Skipping automatic pin because local and remote main differ.")
            return
    verify(base, tree)
    git("diff", "--cached", "--check")
    # Refuse private files even when explicitly staged with git add -f.
    paths = git("ls-tree", "-r", "--name-only", "-z", tree).split("\0")
    for path in paths:
        name = Path(path).name.lower()
        require(
            not (
                name == ".env"
                or name.startswith(".env.")
                or name.endswith((".key", ".pem"))
            ),
            "Remove private environment or key files from the staged tree.",
        )
    for identity in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        git("var", identity)
    expected, data = validate(mode, base, tree, work)
    verify(base, tree)
    if mode == "pin-omen" and expected == tree:
        return
    if expected != tree:
        lock = lock_file(ROOT)
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            temp = Path(folder) / "flake.lock"
            temp.write_bytes(data)
            temp.chmod(0o644)
            git("diff", "--quiet", "--", "flake.lock")
            temp.replace(lock)
        git("add", "--", "flake.lock")
    verify(base, expected)
    if git("rev-parse", "HEAD^{tree}") != expected:
        run(
            "git",
            "commit",
            "-m",
            "chore(nixos): pin verified OMEN Space build"
            if mode == "pin-omen"
            else "chore(nixos): record validated Arrakis configuration",
        )
        base = git("rev-parse", "HEAD")
    require(
        git("rev-parse", base + "^{tree}") == expected,
        "The commit differs from the build.",
    )
    verify(base, expected)
    origin()
    try:
        run(
            "git",
            "push",
            "--no-follow-tags",
            "--recurse-submodules=no",
            "origin",
            f"{base}:refs/heads/main",
            timeout=300,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"Push status unknown. Fetch origin and compare main with {base} before retrying."
        ) from error
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"Push failed. Check authentication and fetch origin before retrying {base}."
        ) from error
    remote = git("ls-remote", "--exit-code", "origin", "refs/heads/main", timeout=60)
    require(
        remote == f"{base}\trefs/heads/main",
        "Remote main changed. Review git status -sb.",
    )
    verify(base, expected)
    print(f"Verified local and remote main at {base}.")


def update(mode):
    checkout()
    require(same(ROOT, TARGET), "Run python3 scripts/arrakis.py link first.")
    require(
        shutil.which("nh"),
        "Install nh with sudo nixos-rebuild switch --flake .#arrakis.",
    )
    lock = ROOT / git("rev-parse", "--git-path", "arrakis-update.lock")
    with lock.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("An Arrakis build is already running.") from error
        with tempfile.TemporaryDirectory(prefix="arrakis-") as work:
            publish(mode, Path(work))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("check", "link", "magnitude", "build", "switch", "update", "pin-omen"),
    )
    action = parser.parse_args().action
    if action == "check":
        check(ROOT)
    elif action == "link":
        link()
    elif action == "magnitude":
        magnitude()
    else:
        update(action)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Arrakis: {error}")
