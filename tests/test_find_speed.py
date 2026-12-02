"""본문 검색 속도 개선(docs/PERF-DESIGN.md P1~P4)이 안전 판단을 바꾸지 않았는지 본다."""
import os
from pathlib import Path
from unittest import mock

from ro import find, findeval, fsutil


def test_within_matches_is_relative_to():
    roots = ["/", "/a", "/a/", "/a/b", "a", "/ab"]
    paths = ["/", "/a", "/a/b", "/a/b/c", "/ab", "/abc/d", "/b"]
    for p in paths:
        for r in roots:
            assert fsutil.within(Path(p), [r]) == Path(p).is_relative_to(r), (p, r)
        assert fsutil.within(Path(p), roots) == any(Path(p).is_relative_to(r) for r in roots)


def _old_path_parts(path):
    p = Path(path)
    drive = Path(findeval.ICLOUD_DRIVE).expanduser()
    return p.relative_to(drive).parts if p == drive or p.is_relative_to(drive) else p.parts[1:]


def test_path_parts_matches_old_rule():
    drive = Path(findeval.ICLOUD_DRIVE).expanduser()
    for p in [drive, drive / "a", drive / "a" / "b.txt", drive.parent, Path(str(drive) + "x") / "a",
              Path.home() / "Library" / "x", Path("/tmp/a")]:
        assert findeval.path_parts(p) == _old_path_parts(p), p


def _old_linked(path):
    p = Path(path)
    home = Path.home()
    trusted = {home, *home.parents}
    return any(q.is_symlink() for q in (p, *p.parents) if q not in trusted)


def test_linked_same_with_and_without_folder_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    real = tmp_path / "home" / "real"
    (real / "sub").mkdir(parents=True)
    (real / "sub" / "f.txt").write_text("x")
    (tmp_path / "home" / "via").symlink_to(real)
    (real / "sub" / "link.txt").symlink_to(real / "sub" / "f.txt")
    folders = {}
    for p in [real / "sub" / "f.txt", tmp_path / "home" / "via" / "sub" / "f.txt", real / "sub" / "link.txt", real]:
        assert fsutil.linked(p) == fsutil.linked(p, folders) == _old_linked(p), p
    # 폴더 결과를 기억해도 파일 자신이 링크인지는 매번 새로 본다
    assert fsutil.linked(real / "sub" / "link.txt", folders) is True


def test_each_folder_is_checked_once_per_search(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    deep = tmp_path / "Documents" / "a" / "b" / "c"
    deep.mkdir(parents=True)
    for i in range(30):
        (deep / f"note{i}.txt").write_text(f"budget plan {i}\n")
    # 경로 안전 검사(_safe_path)에서 일어난 islink만 센다. 본문을 열기 직전의 검사(extract)는 기억 없이 매번 본다.
    calls, inside = [], []
    real_islink, real_linked = os.path.islink, fsutil.linked

    def linked(path, folders=None):
        inside.append(folders is not None)
        try:
            return real_linked(path, folders)
        finally:
            inside.pop()

    def islink(q):
        if inside and inside[-1]:
            calls.append(q)
        return real_islink(q)

    with mock.patch.object(fsutil, "linked", linked), mock.patch.object(fsutil.os.path, "islink", islink):
        out = find.search("budget plan", roots=[tmp_path / "Documents"], body=True, spotlight=False, home=tmp_path / "ro")
    assert out["results"]
    assert calls.count(str(deep)) == 1          # 예전에는 파일 수 × 검사 횟수만큼 봤다
    assert len({q for q in calls if q.endswith(".txt")}) == 30   # 파일 자신은 빠짐없이 본다


def test_folder_swapped_to_link_mid_search_cannot_escape_roots(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "Documents"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "f.txt").write_text("x")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "f.txt").write_text("secret")
    token = find._FOLDERS.set({})
    try:
        assert find._safe_path(root / "sub" / "f.txt", [root]) is not None   # 여기서 sub은 링크 아님으로 기억된다
        (root / "sub" / "f.txt").unlink()
        (root / "sub").rmdir()
        (root / "sub").symlink_to(outside)
        assert find._safe_path(root / "sub" / "f.txt", [root]) is None        # 기억이 낡아도 resolve 재검사가 막는다
    finally:
        find._FOLDERS.reset(token)
    assert find._FOLDERS.get() is None   # 검색 밖에서는 기억하지 않는다
