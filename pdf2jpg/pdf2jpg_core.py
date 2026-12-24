"""
pdf2jpg_core.py - PDF를 페이지별 JPG로 변환하는 코어 로직 (GUI 비의존)

지원 모드:
  - "individual": 각 페이지를 별도 JPG로 저장
  - "combined":   N페이지를 세로로 이어붙여 한 장의 JPG로 저장
  - "both":       두 가지 모두 저장
"""
from __future__ import annotations

import os
import re
from typing import Callable, Iterable, Sequence

import fitz  # PyMuPDF
from PIL import Image

ProgressCB = Callable[[int, int, str], None] | None


def _safe_basename(pdf_path: str) -> str:
    """파일명에서 안전하지 않은 문자 제거 (확장자 제외)."""
    base = os.path.splitext(os.path.basename(pdf_path))[0]
    return re.sub(r"[^\w\-. ]", "_", base) or "pdf"


def render_page_to_pil(page: fitz.Page, dpi: int) -> Image.Image:
    """PyMuPDF Page를 PIL Image로 렌더 (DPI 지정)."""
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _save_jpg(img: Image.Image, out_path: str, quality: int) -> None:
    img.save(out_path, "JPEG", quality=quality, optimize=True, subsampling=2)


def _normalize_range(
    page_range: tuple[int, int] | None, total: int
) -> tuple[int, int]:
    """1-based 포함 범위로 정규화. None이면 (1, total)."""
    if page_range is None:
        return (1, total)
    start, end = page_range
    start = max(1, min(start, total))
    end = max(1, min(end, total))
    if end < start:
        start, end = end, start
    return (start, end)


def _iter_pages(
    doc: fitz.Document, start: int, end: int
) -> Iterable[tuple[int, fitz.Page]]:
    """1-based 페이지 번호와 함께 (start~end) 페이지 yield."""
    for n in range(start, end + 1):
        yield n, doc.load_page(n - 1)


def convert_individual(
    pdf_path: str,
    output_dir: str,
    dpi: int = 300,
    quality: int = 95,
    page_range: tuple[int, int] | None = None,
    progress_callback: ProgressCB = None,
) -> list[str]:
    """각 페이지를 별도 JPG로 저장. 저장된 파일 경로 리스트 반환."""
    os.makedirs(output_dir, exist_ok=True)
    base = _safe_basename(pdf_path)
    written: list[str] = []

    try:
        with fitz.open(pdf_path) as doc:
            total = doc.page_count
            if total == 0:
                raise ValueError(f"PDF에 페이지가 없습니다: {pdf_path}")
            start, end = _normalize_range(page_range, total)
            total_in_range = end - start + 1

            for i, (page_num, page) in enumerate(_iter_pages(doc, start, end), 1):
                img = render_page_to_pil(page, dpi)
                out_path = os.path.join(
                    output_dir, f"{base}_page_{page_num:03d}.jpg"
                )
                _save_jpg(img, out_path, quality)
                written.append(out_path)
                if progress_callback is not None:
                    progress_callback(
                        i,
                        total_in_range,
                        f"개별: {os.path.basename(pdf_path)} - {i}/{total_in_range}페이지",
                    )
    except fitz.FileDataError as e:
        raise RuntimeError(f"손상되었거나 읽을 수 없는 PDF입니다: {pdf_path}\n{e}") from e

    return written


def convert_combined_vertical(
    pdf_path: str,
    output_dir: str,
    dpi: int = 300,
    quality: int = 95,
    page_range: tuple[int, int] | None = None,
    pages_per_image: int = 3,
    progress_callback: ProgressCB = None,
) -> list[str]:
    """N페이지씩 묶어 세로로 이어붙인 JPG 저장. 폭은 묶음 내 최대 페이지 폭.

    예: 5p PDF, pages_per_image=2 -> [p1-2, p3-4, p5] (3개 파일)
    """
    if pages_per_image < 2:
        raise ValueError(f"pages_per_image는 2 이상이어야 합니다: {pages_per_image}")

    os.makedirs(output_dir, exist_ok=True)
    base = _safe_basename(pdf_path)
    written: list[str] = []

    try:
        with fitz.open(pdf_path) as doc:
            total = doc.page_count
            if total == 0:
                raise ValueError(f"PDF에 페이지가 없습니다: {pdf_path}")
            start, end = _normalize_range(page_range, total)
            page_nums = list(range(start, end + 1))
            num_bundles = (len(page_nums) + pages_per_image - 1) // pages_per_image

            for bundle_idx in range(num_bundles):
                chunk = page_nums[
                    bundle_idx * pages_per_image : (bundle_idx + 1) * pages_per_image
                ]
                imgs: list[Image.Image] = []
                for page_num in chunk:
                    page = doc.load_page(page_num - 1)
                    imgs.append(render_page_to_pil(page, dpi))

                max_w = max(img.width for img in imgs)
                total_h = sum(img.height for img in imgs)
                canvas = Image.new("RGB", (max_w, total_h), (255, 255, 255))
                y = 0
                for img in imgs:
                    x = (max_w - img.width) // 2
                    canvas.paste(img, (x, y))
                    y += img.height

                first = chunk[0]
                last = chunk[-1]
                suffix = (
                    f"{first:03d}-{last:03d}" if first != last else f"{first:03d}"
                )
                out_path = os.path.join(
                    output_dir, f"{base}_combined_{bundle_idx + 1:03d}_p{suffix}.jpg"
                )
                _save_jpg(canvas, out_path, quality)
                written.append(out_path)
                if progress_callback is not None:
                    progress_callback(
                        bundle_idx + 1,
                        num_bundles,
                        f"이어붙이기: {os.path.basename(pdf_path)} - "
                        f"묶음 {bundle_idx + 1}/{num_bundles} (p{first}-p{last})",
                    )
    except fitz.FileDataError as e:
        raise RuntimeError(f"손상되었거나 읽을 수 없는 PDF입니다: {pdf_path}\n{e}") from e

    return written


# 모드 상수
MODE_INDIVIDUAL = "individual"
MODE_COMBINED = "combined"
MODE_BOTH = "both"
VALID_MODES: Sequence[str] = (MODE_INDIVIDUAL, MODE_COMBINED, MODE_BOTH)


def convert_pdf(
    pdf_path: str,
    output_dir: str,
    dpi: int = 300,
    quality: int = 95,
    page_range: tuple[int, int] | None = None,
    mode: str = MODE_BOTH,
    pages_per_image: int = 3,
    progress_callback: ProgressCB = None,
) -> list[str]:
    """상위 오케스트레이터. mode에 따라 개별/이어붙이기/둘 다 수행."""
    if mode not in VALID_MODES:
        raise ValueError(
            f"잘못된 mode: {mode!r}. 가능한 값: {', '.join(VALID_MODES)}"
        )

    written: list[str] = []
    if mode in (MODE_INDIVIDUAL, MODE_BOTH):
        written += convert_individual(
            pdf_path, output_dir, dpi, quality, page_range, progress_callback
        )
    if mode in (MODE_COMBINED, MODE_BOTH):
        written += convert_combined_vertical(
            pdf_path,
            output_dir,
            dpi,
            quality,
            page_range,
            pages_per_image,
            progress_callback,
        )
    return written


# --- 모듈 단독 CLI (디버그용) ---
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="PDF → JPG 변환 (CLI 디버그)")
    p.add_argument("pdf", help="입력 PDF 경로")
    p.add_argument("-o", "--output", default="out", help="출력 폴더")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--quality", type=int, default=95)
    p.add_argument("--start", type=int, default=None)
    p.add_argument("--end", type=int, default=None)
    p.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_BOTH,
    )
    p.add_argument("--pages-per-image", type=int, default=3)
    args = p.parse_args()

    rng = (args.start, args.end) if (args.start or args.end) else None

    def cb(cur, total, msg):
        print(f"[{cur}/{total}] {msg}", flush=True)

    results = convert_pdf(
        args.pdf,
        args.output,
        dpi=args.dpi,
        quality=args.quality,
        page_range=rng,
        mode=args.mode,
        pages_per_image=args.pages_per_image,
        progress_callback=cb,
    )
    print(f"\n완료: {len(results)}개 파일 생성 → {args.output}")
