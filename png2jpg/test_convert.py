"""png2jpg 변환 로직 단위 테스트.

실행: python test_convert.py
"""
from __future__ import annotations

import os
import sys

# Windows 한국어 콘솔(cp932)에서 한글 출력을 위해 UTF-8 강제
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import tempfile
from pathlib import Path

# 스크립트 디렉토리를 path에 추가하여 png2jpg import
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

from png2jpg import (  # noqa: E402
    convert_png_to_jpg,
    has_alpha,
    unique_jpg_path,
)

RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
TRANSPARENT = (0, 0, 0, 0)
OPAQUE_RED = (255, 0, 0, 255)
# JPEG 손실 압축 허용 오차 (채널당 ±N)
JPEG_TOL = 5


def _close(a, b, tol=JPEG_TOL):
    """두 픽셀이 JPEG 손실 오차 범위内で 같은지."""
    return all(abs(int(x) - int(y)) <= tol for x, y in zip(a, b))


def make_rgba_png(path: Path) -> None:
    """RGBA PNG: 좌상단 1/2 빨간불투명, 우하단 1/2 투명.

    32x32 크기로 만들어 JPEG 8x8 DCT 블록 경계에 덜 민감하게 한다.
    """
    img = Image.new("RGBA", (32, 32), OPAQUE_RED)
    for y in range(16, 32):
        for x in range(16, 32):
            img.putpixel((x, y), TRANSPARENT)
    img.save(path)


def make_rgb_png(path: Path) -> None:
    """RGB PNG: 초록 단색."""
    img = Image.new("RGB", (32, 32), GREEN)
    img.save(path)


def make_palette_transparent_png(path: Path) -> None:
    """P 모드 PNG: 인덱스 0 = 투명, 인덱스 1 = 파랑."""
    pal_img = Image.new("P", (32, 32), 1)
    for y in range(16, 32):
        for x in range(16, 32):
            pal_img.putpixel((x, y), 0)
    palette = [0] * 768
    palette[0:3] = [0, 0, 0]
    palette[3:6] = [0, 0, 255]
    pal_img.putpalette(palette)
    pal_img.info["transparency"] = 0
    pal_img.save(path)


def make_la_png(path: Path) -> None:
    """LA 모드 PNG: 좌상단 회색조 200/불투명, 우하단 회색조 200/투명."""
    img = Image.new("LA", (32, 32), (200, 255))
    for y in range(16, 32):
        for x in range(16, 32):
            img.putpixel((x, y), (200, 0))
    img.save(path)


def test_rgba_to_jpg_black_bg(tmp: Path) -> None:
    src = tmp / "rgba.png"
    dst = tmp / "rgba.jpg"
    make_rgba_png(src)

    assert has_alpha(Image.open(src)) is True
    # quality=100은 무손실에 가까워 픽셀 비교가 안정적이다.
    out = convert_png_to_jpg(src, dst, quality=100)
    assert Path(out) == dst
    assert dst.is_file() and dst.stat().st_size > 0

    jpg = Image.open(dst)
    assert jpg.mode == "RGB", f"예상 RGB, 실제 {jpg.mode}"
    # (8,8) = 좌상단 불투명 빨간 영역의 중앙
    assert _close(jpg.getpixel((8, 8)), RED, tol=2), f"(8,8)={jpg.getpixel((8, 8))}"
    # (24,24) = 우하단 투명 영역의 중앙 → 검은 배경과 합성
    px = jpg.getpixel((24, 24))
    assert _close(px, (0, 0, 0), tol=2), f"(24,24)={px} (검은 배경 예상)"
    jpg.close()
    print("OK  RGBA → 검은 배경 합성 확인")


def test_rgb_to_jpg(tmp: Path) -> None:
    src = tmp / "rgb.png"
    dst = tmp / "rgb.jpg"
    make_rgb_png(src)

    assert has_alpha(Image.open(src)) is False
    convert_png_to_jpg(src, dst, quality=100)
    jpg = Image.open(dst)
    assert jpg.mode == "RGB"
    assert _close(jpg.getpixel((8, 8)), GREEN, tol=2), f"실제 {jpg.getpixel((8, 8))}"
    jpg.close()
    print("OK  RGB 그대로 변환 확인")


def test_palette_transparent_to_jpg(tmp: Path) -> None:
    src = tmp / "pal.png"
    dst = tmp / "pal.jpg"
    make_palette_transparent_png(src)

    img = Image.open(src)
    assert img.mode == "P"
    assert has_alpha(img) is True, "P 모드 + transparency는 알파로 인식되어야 함"
    img.close()

    convert_png_to_jpg(src, dst, quality=100)
    jpg = Image.open(dst)
    assert jpg.mode == "RGB"
    # (8,8): 인덱스 1 = 파랑
    assert _close(jpg.getpixel((8, 8)), BLUE, tol=2), f"(8,8)={jpg.getpixel((8, 8))}"
    # (24,24): 인덱스 0 = 투명 → 검은 배경
    assert _close(jpg.getpixel((24, 24)), (0, 0, 0), tol=2), f"(24,24)={jpg.getpixel((24, 24))}"
    jpg.close()
    print("OK  팔레트+투명 → 검은 배경 합성 확인")


def test_la_to_jpg(tmp: Path) -> None:
    src = tmp / "la.png"
    dst = tmp / "la.jpg"
    make_la_png(src)

    assert has_alpha(Image.open(src)) is True
    convert_png_to_jpg(src, dst, quality=100)
    jpg = Image.open(dst)
    assert jpg.mode == "RGB"
    # (8,8): 알파=255 → 회색조 200
    px = jpg.getpixel((8, 8))
    assert _close(px, (200, 200, 200), tol=2), f"(8,8)={px}"
    # (24,24): 알파=0 → 검은 배경
    assert _close(jpg.getpixel((24, 24)), (0, 0, 0), tol=2), f"(24,24)={jpg.getpixel((24, 24))}"
    jpg.close()
    print("OK  LA → 검은 배경 합성 확인")


def test_unique_jpg_path(tmp: Path) -> None:
    target = tmp / "a.jpg"
    assert unique_jpg_path(target) == target
    target.write_bytes(b"x")
    assert unique_jpg_path(target) == tmp / "a (1).jpg"
    (tmp / "a (1).jpg").write_bytes(b"y")
    assert unique_jpg_path(target) == tmp / "a (2).jpg"
    print("OK  unique_jpg_path 충돌 방지 확인")


def test_invalid_file_raises(tmp: Path) -> None:
    """잘못된 파일은 UnidentifiedImageError."""
    bad = tmp / "bad.png"
    bad.write_bytes(b"not an image")
    try:
        convert_png_to_jpg(bad, tmp / "out.jpg")
    except Exception as e:
        print(f"OK  잘못된 파일 → 예외 발생 ({type(e).__name__})")
        return
    raise AssertionError("예외가 발생해야 함")


def test_missing_file_raises(tmp: Path) -> None:
    try:
        convert_png_to_jpg(tmp / "nope.png", tmp / "out.jpg")
    except FileNotFoundError:
        print("OK  없는 파일 → FileNotFoundError")
        return
    raise AssertionError("FileNotFoundError가 발생해야 함")


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_rgba_to_jpg_black_bg(tmp)
        test_rgb_to_jpg(tmp)
        test_palette_transparent_to_jpg(tmp)
        test_la_to_jpg(tmp)
        test_unique_jpg_path(tmp)
        test_invalid_file_raises(tmp)
        test_missing_file_raises(tmp)
    print("\n=== 모든 변환 테스트 통과 ===")


if __name__ == "__main__":
    main()
