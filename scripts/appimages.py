"""Synchronize local AppImages without running them."""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import time
from itertools import islice
from pathlib import Path

ICONS = (".DirIcon", "*.png", "*.svg", "usr/share/icons/hicolor/512x512/apps/*.png")
TYPES = {"image/png": "png", "image/svg+xml": "svg"}
MARKER = "X-Arrakis-AppImage=true"
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def member(image, offset, pattern, limit, deadline):
    # Bound both extraction time and decompressed output.
    remaining = deadline - time.monotonic()
    if remaining < 0.01:
        return None
    command = [
        "timeout",
        "--kill-after=1",
        f"{min(8, remaining):.3f}",
        "unsquashfs",
        "-processors",
        "1",
        "-o",
        str(offset),
        "-cat",
        image,
        pattern,
    ]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        data = proc.stdout.read(limit + 1)
        if len(data) > limit:
            proc.stdout.close()
            return None
        return data if proc.wait() == 0 else None


def title(metadata, fallback):
    active = False
    for line in metadata.decode(errors="replace").split("\n"):
        line = line.removesuffix("\r")
        if line.startswith("["):
            active = line == "[Desktop Entry]"
        elif active and line.startswith("Name="):
            name = line[5:]
            return name if name and not CONTROL.search(name) else fallback
    return fallback


def save(path, data):
    if (
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size == len(data)
        and path.read_bytes() == data
    ):
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        tmp = Path(work) / "new"
        tmp.write_bytes(data)
        tmp.replace(path)


def metadata(image, state, key):
    try:
        stream = image.open("rb")
    except (FileNotFoundError, PermissionError):
        return None
    with stream:
        stream.seek(8)
        magic = stream.read(3)
        if magic not in (b"AI\x01", b"AI\x02"):
            return None
        stream.seek(0)
        header = stream.read(8 << 20) if magic == b"AI\x02" else b""

    deadline = time.monotonic() + 16
    name = image.stem
    # Skip false SquashFS signatures in the runtime.
    for match in islice(re.finditer(b"hsqs", header), 16):
        offset = match.start()
        desktop = member(image, offset, "*.desktop", 128 << 10, deadline)
        if not desktop:
            continue
        name = title(desktop, name)
        for pattern in ICONS:
            data = member(image, offset, pattern, 4 << 20, deadline)
            if not data:
                continue
            try:
                mime = subprocess.check_output(
                    ["file", "-b", "--mime-type", "-"], input=data, timeout=2
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                continue
            extension = TYPES.get(mime.decode("ascii", errors="replace").strip())
            if extension:
                icon = state / f"{key}.{extension}"
                save(icon, data)
                return name, icon
        break
    return name, None


def quote_arg(path):
    # Escape both the Exec argument and the desktop entry string.
    escaped = re.sub(r'([\\"$`])', lambda m: "\\" + m[0], str(path))
    return '"' + escaped.replace("\\", "\\\\").replace("%", "%%") + '"'


def remove_icons(state, key, keep=None):
    for extension in TYPES.values():
        icon = state / f"{key}.{extension}"
        if icon != keep:
            icon.unlink(missing_ok=True)


def managed(entry):
    if entry.is_symlink() or not entry.is_file():
        return False
    try:
        with entry.open("rb") as stream:
            content = stream.read((256 << 10) + 1)
    except FileNotFoundError:
        return False
    if len(content) > 256 << 10:
        return False
    group = False
    markers = []
    for line in content.splitlines():
        if line.startswith(b"["):
            group = line == b"[Desktop Entry]"
        elif group and line.startswith(b"X-Arrakis-AppImage="):
            markers.append(line)
    return markers == [MARKER.encode()]


def sync(runner):
    source = Path.home() / ".appimage"
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data.is_absolute():
        data = Path.home() / ".local/share"
    if any(CONTROL.search(str(value)) for value in (runner, source, data)):
        raise ValueError("Invalid launcher path.")
    apps, state = data / "applications", data / "arrakis-appimages"
    for directory in (source, apps, state):
        directory.mkdir(parents=True, exist_ok=True)

    current = set()
    for image in source.iterdir():
        if image.name.startswith(".") or image.suffix.lower() != ".appimage":
            continue
        if image.is_symlink() or not image.is_file() or CONTROL.search(image.name):
            continue
        key = "arrakis-appimage-" + hashlib.sha256(os.fsencode(image.name)).hexdigest()
        entry = apps / f"{key}.desktop"
        # Preserve custom replacements, including dangling links.
        if entry.is_symlink() or (entry.exists() and not managed(entry)):
            continue
        details = metadata(image, state, key)
        if not details:
            continue
        name, icon = details
        icon_name = str(icon or "application-x-executable").replace("\\", "\\\\")
        name = name.replace("\\", "\\\\")
        content = f"""[Desktop Entry]
Type=Application
Name={name}
Icon={icon_name}
Exec={quote_arg(runner)} {quote_arg(image)} %U
Terminal=false
Categories=Utility;
{MARKER}
"""
        save(entry, os.fsencode(content))
        current.add(key)
        remove_icons(state, key, icon)

    # Remove only entries created by this service.
    for entry in apps.glob("arrakis-appimage-*.desktop"):
        key = entry.stem
        if key in current or not re.fullmatch(r"arrakis-appimage-[0-9a-f]{64}", key):
            continue
        if managed(entry):
            entry.unlink()
            remove_icons(state, key)


if __name__ == "__main__":
    sync(sys.argv[1])
