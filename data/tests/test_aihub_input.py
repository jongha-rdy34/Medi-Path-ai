"""AI Hub input: a folder, one .zip, or split parts (VL.zip.part0, part1, ...) read without
joining the parts on disk or unpacking. Synthetic data only."""

import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from _input import AihubInputError, MultiPartFile, find_parts, iter_json_docs
from build_dept_table import build_tables

SECRET = "본문원문표시금지"


def answer(kor, departments, intention="증상"):
    return {
        "disease_category": "x",
        "disease_name": {"kor": kor, "eng": kor.upper()},
        "department": departments,
        "intention": intention,
        "answer": {"intro": "소개", "body": SECRET, "conclusion": "결론"},
    }


DOCS = [
    ("VL/2.답변/소화기계/a0.json", answer("위식도역류질환", ["소화기내과"])),
    ("VL/2.답변/소화기계/a1.json", answer("위식도역류질환", ["가정의학과"], "치료")),
    ("VL/2.답변/신경계/a2.json", answer("편두통", ["신경과"])),
    ("VL/2.답변/피부/a3.json", answer("여드름", ["피부과"])),
]


def write_cp949_zip(path: Path, docs, monkeypatch) -> None:
    """Korean names stored as cp949 bytes without the UTF-8 flag, as AI Hub archives can be."""
    monkeypatch.setattr(
        zipfile.ZipInfo,
        "_encodeFilenameFlags",
        lambda self: (self.filename.encode("cp437"), self.flag_bits & ~0x800),
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, doc in docs:
            info = zipfile.ZipInfo(name.encode("cp949").decode("cp437"))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, json.dumps(doc, ensure_ascii=False).encode("utf-8"))
        zf.writestr("VL/readme.txt", "not json")
    monkeypatch.undo()


def split(path: Path, n: int, stem: str = "VL.zip") -> list[Path]:
    data = path.read_bytes()
    size = -(-len(data) // n)
    parts = []
    for i in range(n):
        p = path.parent / "parts" / f"{stem}.part{i}"
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(data[i * size : (i + 1) * size])
        parts.append(p)
    return parts


@pytest.fixture
def sources(tmp_path, monkeypatch):
    folder = tmp_path / "folder"
    for name, doc in DOCS:
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    whole = tmp_path / "VL.zip"
    write_cp949_zip(whole, DOCS, monkeypatch)
    parts = split(whole, 4)
    return folder, whole, parts


def test_folder_zip_and_split_parts_give_the_same_tables(sources):
    folder, whole, parts = sources

    results = [build_tables(src) for src in (folder, whole, parts[0])]

    assert results[0] == results[1] == results[2]
    assert results[0][2] == {"files": 4, "answers": 4, "skipped": 0}


def test_any_part_finds_all_parts_in_numeric_order(tmp_path, monkeypatch):
    whole = tmp_path / "VL.zip"
    write_cp949_zip(whole, DOCS, monkeypatch)
    parts = split(whole, 12)  # part10, part11 must follow part9, not part1

    assert find_parts(parts[5]) == parts
    assert MultiPartFile(parts).read() == whole.read_bytes()
    assert len(list(iter_json_docs(parts[11]))) == 4


def test_multipart_file_is_seekable_and_reads_across_boundaries(tmp_path):
    blobs = [b"abc", b"defg", b"h"]
    paths = []
    for i, b in enumerate(blobs):
        p = tmp_path / f"x.zip.part{i}"
        p.write_bytes(b)
        paths.append(p)
    f = MultiPartFile(paths)

    assert f.seek(2) == 2 and f.read(4) == b"cdef"
    assert f.seek(-2, io.SEEK_END) == 6 and f.read() == b"gh"
    assert f.tell() == 8 and f.read(3) == b""


def test_missing_part_is_a_clear_error(sources):
    _, _, parts = sources
    parts[2].unlink()

    with pytest.raises(AihubInputError, match="part2"):
        find_parts(parts[0])


def test_damaged_or_misordered_parts_are_a_clear_error(sources):
    _, _, parts = sources
    a, b = parts[1].read_bytes(), parts[2].read_bytes()
    parts[1].write_bytes(b)
    parts[2].write_bytes(a)  # contents swapped: the joined stream is no longer the zip

    with pytest.raises(AihubInputError, match="VL.zip"):
        list(iter_json_docs(parts[0]))


def test_truncated_last_part_is_a_clear_error(sources):
    _, _, parts = sources
    parts[-1].write_bytes(parts[-1].read_bytes()[:-30])

    with pytest.raises(AihubInputError):
        list(iter_json_docs(parts[0]))


def test_unknown_input_is_a_clear_error(tmp_path):
    with pytest.raises(AihubInputError):
        list(iter_json_docs(tmp_path / "nope"))


def test_cli_accepts_first_part_and_never_prints_answer_text(sources, tmp_path):
    _, _, parts = sources
    script = Path(__file__).resolve().parents[1] / "aihub" / "build_dept_table.py"
    out = tmp_path / "out"

    res = subprocess.run(
        [sys.executable, str(script), str(parts[0]), "--out", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )

    assert "answers=4" in res.stdout
    assert SECRET not in res.stdout + res.stderr
    assert all(SECRET not in p.read_text(encoding="utf-8") for p in out.iterdir())
