import io
import shutil
import subprocess
import zipfile

import pytest

from app import assemble
from conftest import build_zip


def _split(data: bytes, parts: int, folder, prefix="crate.zip."):
    size = len(data) // parts + 1
    paths = []
    for index in range(parts):
        path = folder / f"{prefix}{index + 1:03d}"
        path.write_bytes(data[index * size:(index + 1) * size])
        paths.append(path)
    return paths


def _extract_all(groups, dest):
    return assemble.extract(groups, dest, lambda path: True, lambda done: None, lambda: None, RuntimeError)


def test_single(tmp_path):
    path = tmp_path / "one.zip"
    path.write_bytes(build_zip())
    assert assemble.plan([path], ["one.zip"]) == {"kind": "single", "groups": [[0]]}
    stats = _extract_all([[path]], tmp_path / "out")
    assert stats["files"] == 5
    assert not (tmp_path / "out" / "__MACOSX").exists()
    assert not (tmp_path / "out" / "sample" / ".DS_Store").exists()


def test_raw_split_in_order_and_shuffled(tmp_path):
    paths = _split(build_zip(objects=3), 4, tmp_path)
    plan = assemble.plan(paths, [path.name for path in paths])
    assert plan == {"kind": "concat", "groups": [[0, 1, 2, 3]]}
    shuffled = [paths[2], paths[0], paths[3], paths[1]]
    plan = assemble.plan(shuffled, [path.name for path in shuffled])
    assert plan["kind"] == "concat" and plan["groups"] == [[1, 3, 0, 2]]
    group = [shuffled[index] for index in plan["groups"][0]]
    members = assemble.list_members([group])
    assert assemble.crate_roots(members) == [""]
    stats = _extract_all([group], tmp_path / "out")
    assert stats["files"] == 7


def test_split_missing_part_is_reported(tmp_path):
    paths = _split(build_zip(objects=3), 4, tmp_path)
    with pytest.raises(assemble.AssembleError):
        assemble.plan(paths[:3], [path.name for path in paths[:3]])


def test_multiple_standalone_archives(tmp_path):
    first = tmp_path / "a.zip"
    first.write_bytes(build_zip(objects=1))
    second = tmp_path / "b.zip"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("sample/extra/notes.txt", "extra")
    second.write_bytes(buffer.getvalue())
    assert assemble.plan([first, second], ["a.zip", "b.zip"])["kind"] == "multi"
    stats = _extract_all([[first], [second]], tmp_path / "out")
    assert (tmp_path / "out" / "sample" / "extra" / "notes.txt").read_text() == "extra"
    assert stats["files"] == 4


@pytest.mark.skipif(shutil.which("zip") is None, reason="zip tool not installed")
def test_spanned_zip(tmp_path):
    source = tmp_path / "src"
    (source / "sample").mkdir(parents=True)
    (source / "ro-crate-metadata.json").write_text("{}")
    (source / "sample" / "big.bin").write_bytes(bytes(range(256)) * 4000)
    subprocess.run(["zip", "-q", "-0", "-r", "-s", "400k", str(tmp_path / "set.zip"), "."], cwd=source, check=True)
    parts = sorted(tmp_path.glob("set.z*"))
    names = [path.name for path in parts]
    assert names[-1] == "set.zip" and len(parts) >= 3
    reordered = [parts[-1]] + parts[:-1]
    plan = assemble.plan(reordered, [path.name for path in reordered])
    assert plan["kind"] == "spanned"
    ordered = [reordered[index] for index in plan["order"]]
    joined = assemble.join_spanned(ordered, tmp_path / "work")
    stats = _extract_all([[joined]], tmp_path / "out")
    assert (tmp_path / "out" / "sample" / "big.bin").read_bytes() == bytes(range(256)) * 4000
    assert stats["files"] == 2
    with pytest.raises(assemble.AssembleError):
        assemble.plan([parts[-1]], ["set.zip"])


def test_unsafe_members_are_skipped(tmp_path):
    path = tmp_path / "evil.zip"
    path.write_bytes(build_zip(objects=1, extra={"../escape.txt": b"x", "/abs.txt": b"y"}))
    stats = _extract_all([[path]], tmp_path / "out")
    assert len(stats["unsafe"]) == 2
    assert not (tmp_path / "escape.txt").exists()


def test_nested_crate_roots():
    members = [
        {"path": "a/ro-crate-metadata.json", "dir": False},
        {"path": "a/inner/ro-crate-metadata.json", "dir": False},
        {"path": "b/ro-crate-metadata.json", "dir": False},
    ]
    assert assemble.crate_roots(members) == ["a", "b"]


def test_not_a_zip(tmp_path):
    path = tmp_path / "page.html"
    path.write_text("<html>expired</html>")
    with pytest.raises(assemble.AssembleError):
        assemble.plan([path], ["page.html"])


def _tree(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def _in_place(groups, dest, cancelled=lambda: None, interrupted=RuntimeError):
    return assemble.extract_in_place(groups, dest, lambda path: True, lambda done: None, cancelled, interrupted)


def test_in_place_matches_standard_and_releases_the_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(assemble, "RECLAIM_STEP", 1)
    data = build_zip(objects=3)
    standard = tmp_path / "standard.zip"
    standard.write_bytes(data)
    reclaimed = tmp_path / "reclaimed.zip"
    reclaimed.write_bytes(data)
    expected = _extract_all([[standard]], tmp_path / "a")
    plan = assemble.reclaim_plan([[reclaimed]], tmp_path / "b", lambda path: True)
    stats = _in_place([[reclaimed]], tmp_path / "b")
    assert stats["files"] == expected["files"] and stats["bytes"] == expected["bytes"]
    assert _tree(tmp_path / "b") == _tree(tmp_path / "a")
    assert reclaimed.stat().st_size == 0
    largest = max(info.file_size for info in zipfile.ZipFile(standard).infolist())
    assert largest <= plan["peak"] < expected["bytes"]


def test_in_place_resumes_after_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr(assemble, "RECLAIM_STEP", 1)
    data = build_zip(objects=4)
    reference = tmp_path / "reference.zip"
    reference.write_bytes(data)
    expected = _extract_all([[reference]], tmp_path / "expected")
    archive = tmp_path / "crate.zip"
    archive.write_bytes(data)
    calls = {"count": 0}

    class Paused(Exception):
        pass

    def cancelled():
        calls["count"] += 1
        return "pause" if calls["count"] == 4 else None

    with pytest.raises(Paused):
        _in_place([[archive]], tmp_path / "out", cancelled, Paused)
    assert 0 < archive.stat().st_size < len(data)
    assert len(assemble.list_members([[archive]])) == len(zipfile.ZipFile(reference).infolist())
    plan = assemble.reclaim_plan([[archive]], tmp_path / "out", lambda path: True)
    assert 0 < plan["peak"] < expected["bytes"]
    stats = _in_place([[archive]], tmp_path / "out")
    assert _tree(tmp_path / "out") == _tree(tmp_path / "expected")
    assert stats["files"] == expected["files"] and stats["bytes"] == expected["bytes"]
    assert archive.stat().st_size == 0


def test_in_place_missing_released_file_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(assemble, "RECLAIM_STEP", 1)
    archive = tmp_path / "crate.zip"
    archive.write_bytes(build_zip(objects=2))

    class Paused(Exception):
        pass

    calls = {"count": 0}

    def cancelled():
        calls["count"] += 1
        return "pause" if calls["count"] == 4 else None

    with pytest.raises(Paused):
        _in_place([[archive]], tmp_path / "out", cancelled, Paused)
    for path in (tmp_path / "out").rglob("*.txt"):
        path.unlink()
    with pytest.raises(assemble.AssembleError):
        _in_place([[archive]], tmp_path / "out")


def test_in_place_split_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(assemble, "RECLAIM_STEP", 1)
    data = build_zip(objects=3)
    reference = tmp_path / "reference.zip"
    reference.write_bytes(data)
    _extract_all([[reference]], tmp_path / "expected")
    paths = _split(data, 3, tmp_path)
    stats = _in_place([paths], tmp_path / "out")
    assert stats["files"] == 7
    assert _tree(tmp_path / "out") == _tree(tmp_path / "expected")
    assert all(path.stat().st_size == 0 for path in paths)


def test_in_place_multiple_archives_keep_the_later_copy(tmp_path):
    first = tmp_path / "a.zip"
    second = tmp_path / "b.zip"
    with zipfile.ZipFile(first, "w") as archive:
        archive.writestr("ro-crate-metadata.json", "{}")
        archive.writestr("data/shared.txt", "old")
        archive.writestr("data/only-a.txt", "a")
    with zipfile.ZipFile(second, "w") as archive:
        archive.writestr("data/shared.txt", "new")
        archive.writestr("data/only-b.txt", "b")
    stats = _in_place([[first], [second]], tmp_path / "out")
    assert (tmp_path / "out" / "data" / "shared.txt").read_text() == "new"
    assert stats["files"] == 5 and stats["duplicates"] == 1
    assert first.stat().st_size == 0 and second.stat().st_size == 0


def test_in_place_skips_unsafe_and_unwanted_members(tmp_path):
    path = tmp_path / "evil.zip"
    path.write_bytes(build_zip(objects=1, extra={"../escape.txt": b"x", "/abs.txt": b"y"}))
    stats = assemble.extract_in_place(
        [[path]], tmp_path / "out", lambda name: name.endswith(".json"), lambda done: None, lambda: None, RuntimeError
    )
    assert len(stats["unsafe"]) == 2 and stats["files"] == 1 and stats["skipped"] == 2
    assert not (tmp_path / "escape.txt").exists()
    assert path.stat().st_size == 0
