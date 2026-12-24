"""드래그 앤 드롭 경로 파싱 / PNG 수집 단위 테스트.

실행: python test_dnd.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, str(Path(__file__).parent))

from PIL import Image
from png2jpg import collect_png_paths, parse_dropped_paths


# ---- parse_dropped_paths -------------------------------------------------- #

def test_parse_braced_paths() -> None:
    """중괄호로 묶인 다중 경로 (Windows DnD 형식)."""
    data = r"{C:\Users\test\photo 1.png} {C:\Users\test\photo 2.png}"
    out = parse_dropped_paths(data)
    assert out == [r"C:\Users\test\photo 1.png", r"C:\Users\test\photo 2.png"], out
    print("OK  parse: 중괄호 다중 경로")


def test_parse_unbraced_paths() -> None:
    """중괄호 없는 다중 경로 (공백 split)."""
    data = r"C:/a/b/c.png D:/e/f.png"
    out = parse_dropped_paths(data)
    assert out == [r"C:/a/b/c.png", r"D:/e/f.png"], out
    print("OK  parse: 중괄호 없는 다중 경로")


def test_parse_mixed() -> None:
    """중괄호+중괄호없음 혼합."""
    data = r"{C:/a/1.png} D:/b/2.png {C:/c with space/3.png}"
    out = parse_dropped_paths(data)
    expected = [r"C:/a/1.png", r"D:/b/2.png", r"C:/c with space/3.png"]
    assert sorted(out) == sorted(expected), out
    print("OK  parse: 혼합")


def test_parse_empty() -> None:
    assert parse_dropped_paths("") == []
    assert parse_dropped_paths("   ") == []
    print("OK  parse: 빈 입력")


# ---- collect_png_paths ---------------------------------------------------- #

def _make_png(path: Path, color=(255, 0, 0)) -> None:
    Image.new("RGB", (8, 8), color).save(path)


def _make_non_png(path: Path) -> None:
    path.write_bytes(b"not a png")


def test_collect_files_png(tmp: Path) -> None:
    """단일/다중 PNG 파일 경로."""
    p1 = tmp / "a.png"
    p2 = tmp / "b.png"
    _make_png(p1)
    _make_png(p2, (0, 255, 0))
    pngs, ignored = collect_png_paths([str(p1), str(p2)])
    assert len(pngs) == 2 and not ignored
    assert all(p.endswith(".png") for p in pngs)
    print("OK  collect: 다중 PNG 파일")


def test_collect_filters_non_png(tmp: Path) -> None:
    """PNG가 아닌 파일은 ignored로 분류."""
    png = tmp / "a.png"
    jpg = tmp / "b.jpg"
    txt = tmp / "c.txt"
    _make_png(png)
    _make_non_png(jpg)
    _make_non_png(txt)
    pngs, ignored = collect_png_paths([str(png), str(jpg), str(txt)])
    assert len(pngs) == 1 and pngs[0].endswith("a.png")
    assert set(ignored) == {str(jpg), str(txt)}
    print("OK  collect: PNG가 아닌 파일 무시")


def test_collect_folder_recursive(tmp: Path) -> None:
    """폴더 드롭 → 하위 폴더 PNG까지 재귀 수집."""
    root = tmp / "project"
    (root / "sub1").mkdir(parents=True)
    (root / "sub2" / "deep").mkdir(parents=True)
    _make_png(root / "a.png")
    _make_png(root / "sub1" / "b.png")
    _make_png(root / "sub2" / "c.png")
    _make_png(root / "sub2" / "deep" / "d.png")
    _make_non_png(root / "sub2" / "ignored.jpg")

    pngs, ignored = collect_png_paths([str(root)])
    names = sorted(Path(p).name for p in pngs)
    assert names == ["a.png", "b.png", "c.png", "d.png"], names
    # ignored.jpg는 폴더 내부 파일이므로 무시 리스트에는 들어가지 않고
    # 단순히 PNG가 아니라는 이유로 수집에서 제외된다.
    assert not ignored
    print("OK  collect: 폴더 재귀 수집 (4단계 깊이)")


def test_collect_mixed_files_and_folders(tmp: Path) -> None:
    """파일과 폴더 혼합 드롭."""
    f1 = tmp / "single.png"
    _make_png(f1)
    folder = tmp / "pack"
    folder.mkdir()
    _make_png(folder / "x.png")
    _make_png(folder / "y.png")

    pngs, ignored = collect_png_paths([str(f1), str(folder)])
    names = sorted(Path(p).name for p in pngs)
    assert names == ["single.png", "x.png", "y.png"], names
    assert not ignored
    print("OK  collect: 파일+폴더 혼합")


def test_collect_dedup(tmp: Path) -> None:
    """같은 경로가 두 번 들어와도 한 번만 반환 (set 사용)."""
    p = tmp / "dup.png"
    _make_png(p)
    pngs, _ = collect_png_paths([str(p), str(p), str(p)])
    assert len(pngs) == 1
    print("OK  collect: 중복 제거")


def test_collect_missing_path(tmp: Path) -> None:
    """존재하지 않는 경로는 ignored로."""
    pngs, ignored = collect_png_paths([str(tmp / "nope.png")])
    assert not pngs and len(ignored) == 1
    print("OK  collect: 없는 경로 무시")


def test_collect_with_braced_data(tmp: Path) -> None:
    """parse + collect 통합: drop event data를 받아 PNG 수집."""
    p1 = tmp / "x.png"
    p2 = tmp / "y.png"
    _make_png(p1)
    _make_png(p2)
    # 중괄호로 묶여 들어온 형식
    data = "{" + str(p1) + "} {" + str(p2) + "}"
    pngs, _ = collect_png_paths(parse_dropped_paths(data))
    assert len(pngs) == 2
    print("OK  parse+collect: end-to-end")


# ---- main ----------------------------------------------------------------- #

def main() -> None:
    # 파싱은 파일시스템 불필요
    test_parse_braced_paths()
    test_parse_unbraced_paths()
    test_parse_mixed()
    test_parse_empty()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_collect_files_png(tmp)
        test_collect_filters_non_png(tmp)
        test_collect_folder_recursive(tmp)
        test_collect_mixed_files_and_folders(tmp)
        test_collect_dedup(tmp)
        test_collect_missing_path(tmp)
        test_collect_with_braced_data(tmp)

    print("\n=== 모든 DnD 테스트 통과 ===")


if __name__ == "__main__":
    main()
