import tempfile
import unittest
from pathlib import Path
from export_monitor import ExportMonitor

class ExportMonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "exports"
        self.root.mkdir()
        self.now = 0
        self.monitor = ExportMonitor(self.root, quiet_seconds=10, clock=lambda: self.now)

    def test_jpeg_only_and_quiet_period(self):
        for name in ("photo.JPG", "photo.jpeg", "photo.CR3", "photo.jpg.part", ".hidden.jpg"):
            (self.root / name).write_bytes(b"test data")
        (self.root / "empty.jpg").touch()
        self.assertEqual(self.monitor.scan(), [])
        self.now = 10
        self.assertEqual({c.path.name for c in self.monitor.scan()}, {"photo.JPG", "photo.jpeg"})

    def test_changes_restart_quiet_period(self):
        p = self.root / "image.jpg"
        p.write_bytes(b"first")
        self.monitor.scan()
        self.now = 10
        p.write_bytes(b"new contents")
        self.assertEqual(self.monitor.scan(), [])
        self.now = 20
        self.assertEqual([c.path for c in self.monitor.scan()], [p])

    def test_symlinks_packages_and_hidden(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "outside.jpg").write_bytes(b"outside")
        (self.root / "link").symlink_to(outside, target_is_directory=True)
        (self.root / "link.jpg").symlink_to(outside / "outside.jpg")
        for name in (".hidden", "catalog.lrdata", "library.photoslibrary"):
            folder = self.root / name
            folder.mkdir()
            (folder / "inside.jpg").write_bytes(b"inside")
        self.monitor.scan()
        self.now = 10
        self.assertEqual(self.monitor.scan(), [])

    def test_disconnected_or_replaced_root_fails_closed(self):
        (self.root / "image.jpg").write_bytes(b"test data")
        self.monitor.scan()
        self.root.rename(self.root.with_name("old"))
        with self.assertRaises(OSError):
            self.monitor.scan()
        self.root.mkdir()
        with self.assertRaises(ValueError):
            self.monitor.scan()

    def test_rename_restarts_quiet_period(self):
        p = self.root / "image.jpg"
        p.write_bytes(b"test data")
        self.monitor.scan()
        self.now = 10
        new = p.with_name("renamed.jpg")
        p.rename(new)
        self.assertEqual(self.monitor.scan(), [])
        self.now = 20
        self.assertEqual([c.path for c in self.monitor.scan()], [new])

if __name__ == "__main__":
    unittest.main()
