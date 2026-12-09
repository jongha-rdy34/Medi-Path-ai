"""Read AI Hub answer JSON from a folder, one .zip, or split parts without unpacking.

AI Hub ships the validation labels as `VL.zip.part0, VL.zip.part1, ...` holding ~240k small JSON
files. Unpacking them on Windows is very slow (Defender scans every file), so this reads them in
place:

  - folder        -> every *.json below it
  - x.zip         -> every *.json member
  - x.zip.partN   -> any one part is enough: all parts next to it are found, ordered by number
                     (part10 after part9), and joined as one read-only, seekable virtual file.
                     Nothing is joined on disk or loaded into memory at once.

Members are streamed one at a time. Member names may be cp949 bytes without the UTF-8 flag
(garbled Korean folder names); only the `.json` suffix is used, so that does not matter.
A missing, damaged or misordered part raises AihubInputError naming the archive, never content.

zipfile takes any seekable binary file object:
https://docs.python.org/3/library/zipfile.html#zipfile-objects
"""

from __future__ import annotations

import bisect
import io
import os
import re
import zipfile
import zlib
from collections.abc import Iterator
from pathlib import Path

PART = re.compile(r"^(?P<stem>.+)\.part(?P<n>\d+)$", re.IGNORECASE)


class AihubInputError(Exception):
    """The input cannot be read as an AI Hub answer folder, zip or set of zip parts."""


def find_parts(part: Path) -> list[Path]:
    """All parts that belong with `part`, in numeric order; each index from 0 must exist."""
    part = Path(part)
    m = PART.match(part.name)
    if not m:
        raise AihubInputError(f"not a split part (expected name.zip.partN): {part.name}")
    stem = m["stem"]
    found: dict[int, Path] = {}
    for p in part.parent.iterdir():
        pm = PART.match(p.name)
        if pm and pm["stem"] == stem and p.is_file():
            found[int(pm["n"])] = p
    if not found:
        raise AihubInputError(f"part not found: {part}")
    missing = [i for i in range(max(found) + 1) if i not in found]
    if missing:
        names = ", ".join(f"{stem}.part{i}" for i in missing)
        raise AihubInputError(f"missing part(s) of {stem}: {names}")
    return [found[i] for i in sorted(found)]


class MultiPartFile(io.RawIOBase):
    """Read-only, seekable view of several files laid end to end."""

    def __init__(self, paths: list[Path]):
        super().__init__()
        self._paths = [Path(p) for p in paths]
        sizes = [p.stat().st_size for p in self._paths]
        self._starts = [sum(sizes[:i]) for i in range(len(sizes))]
        self._size = sum(sizes)
        self._pos = 0
        self._handles: dict[int, io.BufferedReader] = {}

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._pos, io.SEEK_END: self._size}[whence]
        if base + offset < 0:
            raise ValueError("negative seek position")
        self._pos = base + offset
        return self._pos

    def readinto(self, buffer) -> int:
        view = memoryview(buffer).cast("B")
        done = 0
        while done < len(view) and self._pos < self._size:
            i = bisect.bisect_right(self._starts, self._pos) - 1
            f = self._handles.get(i)
            if f is None:
                f = self._handles[i] = open(self._paths[i], "rb")  # noqa: SIM115 - closed in close()
            f.seek(self._pos - self._starts[i])
            n = f.readinto(view[done:])
            if not n:
                break
            done += n
            self._pos += n
        return done

    def close(self) -> None:
        for f in self._handles.values():
            f.close()
        self._handles.clear()
        super().close()


def _iter_folder(root: Path) -> Iterator[tuple[str, bytes]]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if name.lower().endswith(".json"):
                path = Path(dirpath) / name
                try:
                    data = path.read_bytes()
                except OSError:
                    data = b""  # counted as skipped by the caller
                yield str(path.relative_to(root)), data


def _iter_zip(fileobj, label: str) -> Iterator[tuple[str, bytes]]:
    try:
        with zipfile.ZipFile(fileobj) as zf:
            members = sorted(
                (
                    i
                    for i in zf.infolist()
                    if not i.is_dir() and i.filename.lower().endswith(".json")
                ),
                key=lambda i: i.filename,
            )
            for info in members:
                with zf.open(info) as f:
                    yield info.filename, f.read()
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as e:
        raise AihubInputError(
            f"{label}: damaged, incomplete or misordered zip ({type(e).__name__})"
        ) from None


def iter_json_docs(source: Path) -> Iterator[tuple[str, bytes]]:
    """(member name, raw bytes) of every .json in a folder, a .zip, or split .zip.partN files."""
    source = Path(source)
    if source.is_dir():
        yield from _iter_folder(source)
    elif source.is_file() and PART.match(source.name):
        parts = find_parts(source)
        label = f"{PART.match(source.name)['stem']} ({len(parts)} parts)"
        with MultiPartFile(parts) as raw, io.BufferedReader(raw, 1 << 20) as f:
            yield from _iter_zip(f, label)
    elif source.is_file() and source.suffix.lower() == ".zip":
        with source.open("rb") as f:
            yield from _iter_zip(f, source.name)
    else:
        raise AihubInputError(f"expected a folder, a .zip or a .zip.partN file: {source}")
