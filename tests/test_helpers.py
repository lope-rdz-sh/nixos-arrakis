"""Check the local launcher and ignore file helpers."""

import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import appimages, gitignore


class IgnoreRules(unittest.TestCase):
    def test_spacing_and_order(self):
        raw = b"# note  \r\n*.tmp\r\n!keep.tmp\nspace\\   \n\n"
        clean = b"# note\n*.tmp\n!keep.tmp\nspace\\ \n"
        self.assertEqual(gitignore.normalize(raw), (clean, []))
        self.assertEqual(gitignore.normalize(clean), (clean, []))

    def test_invalid_rules(self):
        for raw in (b"!", b"/", b"!/", b"a\rb", b"a\\", b"a\n# note\na"):
            with self.subTest(raw=raw):
                self.assertTrue(gitignore.normalize(raw)[1])
        with self.assertRaises(ValueError):
            gitignore.normalize(b"\0")

    def test_invalid_files_stay_intact(self):
        with tempfile.TemporaryDirectory() as temp, patch("sys.stderr", io.StringIO()):
            target = Path(temp) / "rules"
            target.write_bytes(b"bad  \n!\n")
            self.assertTrue(gitignore.format_file(target))
            self.assertEqual(target.read_bytes(), b"bad  \n!\n")
            link = Path(temp) / ".gitignore"
            link.symlink_to(target)
            target.write_bytes(b"keep  ")
            self.assertTrue(gitignore.format_file(link))
            self.assertEqual(target.read_bytes(), b"keep  ")


class Launchers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, XDG_DATA_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / ".appimage"
        self.source.mkdir()
        self.apps = self.root / "applications"

    def test_managed_entries(self):
        image = self.source / "50% off.AppImage"
        image.write_bytes(bytes(8) + b"AI\x01")
        (self.source / "link.AppImage").symlink_to(image)
        (self.source / "invalid.AppImage").touch()
        appimages.sync("runner")
        (entry,) = self.apps.glob("*.desktop")
        self.assertIn('50%% off.AppImage" %U', entry.read_text())
        previous = entry.stat().st_ino
        appimages.sync("runner")
        self.assertEqual(entry.stat().st_ino, previous)
        other = self.apps / ("arrakis-appimage-" + "0" * 64 + ".desktop")
        other.write_text("[Desktop Entry]\n")
        image.unlink()
        appimages.sync("runner")
        self.assertFalse(entry.exists())
        self.assertTrue(other.exists())

    def test_user_entries_survive_refresh_and_removal(self):
        image = self.source / "local.AppImage"
        image.write_bytes(bytes(8) + b"AI\x01")
        appimages.sync("runner")
        (entry,) = self.apps.glob("*.desktop")
        entry.write_text("Custom entry")
        appimages.sync("runner")
        self.assertEqual(entry.read_text(), "Custom entry")
        entry.unlink()
        entry.symlink_to(self.root / "missing")
        appimages.sync("runner")
        image.unlink()
        appimages.sync("runner")
        self.assertTrue(entry.is_symlink())

    def test_metadata_fallback(self):
        for raw in (b"[Action]\nName=Other", b"[Desktop Entry]\nName=Bad\tTitle"):
            self.assertEqual(appimages.title(raw, "Local"), "Local")

    def test_relative_data_path(self):
        os.environ["XDG_DATA_HOME"] = "relative"
        appimages.sync("runner")
        self.assertTrue((self.root / ".local/share/applications").is_dir())

    def test_squashfs(self):
        files = self.root / "files"
        files.mkdir()
        (files / "app.desktop").write_bytes(b"[Desktop Entry]\r\nName=Sample\r\n")
        (files / ".DirIcon").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        archive = self.root / "test.squashfs"
        subprocess.run(
            ["mksquashfs", files, archive, "-processors", "1", "-noappend"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        image = self.source / "test.appimage"
        image.write_bytes(bytes(8) + b"AI\x02hsqs" + archive.read_bytes())
        appimages.sync("runner")
        (entry,) = self.apps.glob("*.desktop")
        self.assertIn("Name=Sample\n", entry.read_text())
        (icon,) = (self.root / "arrakis-appimages").glob("*.svg")
        self.assertIn(f"Icon={icon}\n", entry.read_text())
        image.unlink()
        appimages.sync("runner")
        self.assertFalse(icon.exists())

    def test_marker_scope(self):
        path = self.root / "sample"
        for content in (
            "[Desktop Action Open]\n" + appimages.MARKER,
            "[Desktop Entry]\n" + appimages.MARKER + "\nX-Arrakis-AppImage=false",
            "[Desktop Entry]\n" + appimages.MARKER + "\n" + "x" * (256 << 10),
        ):
            path.write_text(content)
            self.assertFalse(appimages.managed(path))
        path.write_text("[Desktop Entry]\r\n" + appimages.MARKER + "\r\n")
        self.assertTrue(appimages.managed(path))

    def test_launch_paths(self):
        (self.source / "a.AppImage").write_bytes(bytes(8) + b"AI\x01")
        with self.assertRaises(ValueError):
            appimages.sync("bad\nname")
        appimages.sync("/space here/100%")
        (entry,) = self.apps.glob("*.desktop")
        self.assertIn('Exec="/space here/100%%" "', entry.read_text())
        self.assertEqual(entry.read_text().count("Exec="), 1)

    def test_icon_probe_failure(self):
        image = self.source / "a.AppImage"
        image.write_bytes(bytes(8) + b"AI\x02hsqs")
        for failure in (
            subprocess.TimeoutExpired("file", 2),
            subprocess.CalledProcessError(1, "file"),
        ):
            with (
                patch.object(appimages, "member", return_value=b"data"),
                patch("subprocess.check_output", side_effect=failure),
            ):
                appimages.sync("runner")
            (entry,) = self.apps.glob("*.desktop")
            self.assertIn("Icon=application-x-executable", entry.read_text())

    def test_deadline(self):
        with patch("subprocess.Popen") as popen:
            self.assertIsNone(appimages.member(self.source, 0, "*.desktop", 12, 0))
            popen.assert_not_called()


class AtomicFormatting(unittest.TestCase):
    def test_limits_and_permissions(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("sys.stderr", io.StringIO()),
        ):
            target = Path(folder) / "ignore"
            target.write_bytes(b"x" * (gitignore.MAX_BYTES + 1))
            self.assertTrue(gitignore.format_file(target))
            target.write_bytes(b"keep  ")
            target.chmod(0o600)
            with patch.object(Path, "replace", side_effect=OSError("write failed")):
                self.assertTrue(gitignore.format_file(target))
            self.assertEqual(target.read_bytes(), b"keep  ")
            self.assertFalse(gitignore.format_file(target))
            self.assertEqual(target.read_bytes(), b"keep\n")
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_concurrent_edit(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("sys.stderr", io.StringIO()),
        ):
            target = Path(folder) / "ignore"
            target.write_bytes(b"old  ")
            normalize = gitignore.normalize

            def edit(raw):
                target.write_bytes(b"concurrent")
                return normalize(raw)

            with patch.object(gitignore, "normalize", edit):
                self.assertTrue(gitignore.format_file(target))
            self.assertEqual(target.read_bytes(), b"concurrent")
