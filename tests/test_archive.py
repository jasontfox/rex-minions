"""Archive verification rejects untrusted entries before writing any files."""

import io
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from archive import verify_and_stage


def tar_bytes(mode, entries):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode=mode) as archive:
        for name, kind, mode_bits, data in entries:
            member = tarfile.TarInfo(name)
            member.type = kind
            member.mode = mode_bits
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.archive = Path(temporary.name) / "download.tar.gz"
        self.staging = Path(temporary.name) / "stage"
        self.entries = [
            ("source", tarfile.DIRTYPE, 0o775, b""),
            ("source/bin", tarfile.DIRTYPE, 0o775, b""),
            ("source/bin/probe", tarfile.REGTYPE, 0o775, b"verified"),
        ]

    def verify(self, entries):
        self.archive.write_bytes(tar_bytes("w:gz", entries))
        with patch("archive.subprocess.check_output", side_effect=[
            "0" * 40, tar_bytes("w:", self.entries),
        ]):
            verify_and_stage("v1.0.0", self.archive, self.staging)

    def test_stage_verified_archive(self):
        self.verify([("release" + name[6:], kind, mode, data)
                     for name, kind, mode, data in self.entries])
        probe = self.staging / "bin/probe"
        self.assertEqual(probe.read_bytes(), b"verified")
        self.assertEqual(stat.S_IMODE(probe.stat().st_mode), 0o775)

    def test_reject_invalid_entries_without_writes(self):
        root, directory, probe = self.entries
        invalid_cases = {
            "absolute": [root, directory, ("/source/bin/probe", *probe[1:])],
            "traversal": [root, directory, ("source/bin/../probe", *probe[1:])],
            "empty component": [root, directory, ("source//bin/probe", *probe[1:])],
            "other root": [root, directory, ("other/bin/probe", *probe[1:])],
            "no root entry": [directory, probe],
            "duplicate": [*self.entries, probe],
            "symlink": [root, directory, (probe[0], tarfile.SYMTYPE, 0o775, b"")],
            "hard link": [root, directory, (probe[0], tarfile.LNKTYPE, 0o775, b"")],
            "fifo": [root, directory, (probe[0], tarfile.FIFOTYPE, 0o775, b"")],
            "wrong mode": [root, directory, (*probe[:2], 0o664, probe[3])],
            "wrong content": [root, directory, (*probe[:3], b"modified")],
            "omitted file": [root, directory],
            "unexpected file": [*self.entries, ("source/other", *probe[1:])],
        }
        for name, entries in invalid_cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    self.verify(entries)
                self.assertFalse(self.staging.exists())


if __name__ == "__main__":
    unittest.main()
