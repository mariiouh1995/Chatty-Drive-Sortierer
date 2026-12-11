"""Read-only JPEG discovery for explicit export roots.

This module never copies, deletes, creates directories or authorizes transfers.
The caller must validate root/volume identity and destination policy separately.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import stat
import time

JPEG = frozenset({".jpg", ".jpeg"})
PACKAGES = frozenset({".app", ".photoslibrary", ".fcpbundle", ".lrcat", ".lrdata",
                      ".bundle", ".pages", ".key", ".numbers", ".rtfd"})

@dataclass(frozen=True)
class Candidate:
    path: Path
    device: int
    inode: int
    size: int
    mtime_ns: int

    @property
    def fingerprint(self):
        return (self.device, self.inode, self.size, self.mtime_ns)

class ExportMonitor:
    def __init__(self, root, quiet_seconds=30, clock=time.monotonic):
        self.root = Path(root)
        if not self.root.is_absolute() or ".." in self.root.parts:
            raise ValueError("An explicit absolute export root is required")
        if self.root == Path(self.root.anchor):
            raise ValueError("A filesystem root is not an export root")
        if quiet_seconds <= 0:
            raise ValueError("Quiet period must be positive")
        self.quiet_seconds = quiet_seconds
        self.clock = clock
        self._seen = {}
        self._root_identity = None

    def scan(self):
        """Return stable candidates, not upload permissions.

        Repeated candidates are intentional: persistent queue deduplication
        belongs to the transfer layer. Failed or incomplete scans raise and
        invalidate observations rather than masquerading as an empty folder.
        """
        try:
            return self._scan()
        except (OSError, ValueError):
            self._seen.clear()
            raise

    def _scan(self):
        root = self.root
        if any(p.is_symlink() for p in (root, *root.parents)):
            raise ValueError("Symlinked export roots are not supported")
        root_stat = root.stat()
        if not stat.S_ISDIR(root_stat.st_mode):
            raise ValueError("Export root is not a directory")
        identity = (root_stat.st_dev, root_stat.st_ino)
        if self._root_identity is None:
            self._root_identity = identity
        elif identity != self._root_identity:
            raise ValueError("Export root identity changed; revalidation required")
        now = self.clock()
        observed = {}
        ready = []

        def fail(error):
            raise error

        for current, dirs, files in os.walk(root, followlinks=False, onerror=fail):
            current = Path(current)
            for part in current.relative_to(root).parts:
                if part.startswith(".") or Path(part).suffix.lower() in PACKAGES:
                    dirs[:] = []
                    break
            else:
                dirs[:] = [d for d in dirs if not d.startswith(".")
                           and Path(d).suffix.lower() not in PACKAGES
                           and not (current / d).is_symlink()
                           and (current / d).stat().st_dev == root_stat.st_dev]
                for name in files:
                    p = current / name
                    if name.startswith(".") or p.suffix.lower() not in JPEG:
                        continue
                    s = p.lstat()
                    if not stat.S_ISREG(s.st_mode) or s.st_dev != root_stat.st_dev or s.st_size == 0:
                        continue
                    c = Candidate(p, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
                    prior = self._seen.get(p)
                    since = prior[1] if prior and prior[0] == c.fingerprint else now
                    observed[p] = (c.fingerprint, since)
                    if now - since >= self.quiet_seconds:
                        ready.append(c)
        # Revalidate the root after the walk, including unmount/remount.
        s = root.stat()
        if (s.st_dev, s.st_ino) != identity:
            raise ValueError("Export root changed during scan")
        self._seen = observed
        return sorted(ready, key=lambda c: (c.mtime_ns, str(c.path)))
