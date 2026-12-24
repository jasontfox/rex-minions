"""Verify a GitHub source tarball against Git before staging its files."""

import argparse
import io
from pathlib import Path
import subprocess
import tarfile


def manifest(archive):
    root = None
    entries = {}
    for member in archive:
        parts = tuple(member.name.split("/"))
        if any(part in {"", ".", ".."} or "\\" in part for part in parts):
            raise ValueError(f"unsafe archive path {member.name!r}")
        if root is None:
            root = parts[0]
        if parts[0] != root:
            raise ValueError("archive must have one enclosing directory")

        path = parts[1:]
        if path in entries:
            raise ValueError(f"duplicate archive path {member.name!r}")
        if member.isdir():
            content = None
        elif member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and member.sparse is None:
            with archive.extractfile(member) as source:
                content = source.read()
        else:
            raise ValueError(f"unsupported archive entry {member.name!r}")
        entries[path] = member.mode, content

    if () not in entries or entries[()][1] is not None:
        raise ValueError("archive must have one enclosing directory")
    return entries


def verify_and_stage(revision, source, destination):
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"],
        text=True,
    ).strip()
    git_archive = subprocess.check_output(
        ["git", "-c", "tar.umask=0002", "archive", "--format=tar", "--prefix=source/", commit],
    )
    with tarfile.open(fileobj=io.BytesIO(git_archive), mode="r:") as archive:
        expected = manifest(archive)
    with tarfile.open(source, mode="r:gz") as archive:
        actual = manifest(archive)

    if actual.keys() != expected.keys():
        raise ValueError("archive paths differ from Git")
    for path, entry in expected.items():
        if actual[path] != entry:
            raise ValueError(f"archive entry differs from Git: {'/'.join(path) or '.'}")

    destination.mkdir()
    for path, (mode, content) in sorted(expected.items()):
        target = destination.joinpath(*path)
        if content is None:
            if path:
                target.mkdir()
        else:
            target.write_bytes(content)
        target.chmod(mode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="local Git tag or commit")
    parser.add_argument("archive", type=Path, help="downloaded .tar.gz file")
    parser.add_argument("destination", type=Path, help="fresh directory to create")
    args = parser.parse_args()
    try:
        verify_and_stage(args.revision, args.archive, args.destination)
    except (OSError, subprocess.CalledProcessError, tarfile.TarError, ValueError) as error:
        parser.exit(1, f"{error}\n")
