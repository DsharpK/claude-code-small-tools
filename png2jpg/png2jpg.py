"""PNG → JPG 일괄 변환기 (tkinter GUI).

알파 채널이 있는 PNG는 검은색 배경에 합성하여 JPG로 저장한다.
JPEG는 알파 채널을 지원하지 않으므로, 모든 결과 이미지는 RGB 모드다.

드래그 앤 드롭: 여러 PNG 파일 또는 폴더를 통째로 창에 떨어뜨릴 수 있다.
폴더는 하위 폴더까지 재귀적으로 수집한다.

사용법:
    python png2jpg.py
"""
from __future__ import annotations

import os
import queue
import re
import threading
from pathlib import Path
from typing import Iterable, Optional

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, UnidentifiedImageError

# tkinterdnd2: tkinter에 드래그 앤 드롭 기능을 추가한다.
# 의존성 문제(설치 안 됨 등) 시 None으로 남아 DnD는 비활성화된다.
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
    DND_AVAILABLE = True
except Exception:  # noqa: BLE001 - import 실패는 환경 의존
    DND_FILES = None  # type: ignore
    TkinterDnD = None  # type: ignore
    DND_AVAILABLE = False

APP_TITLE = "PNG → JPG 변환기"
DEFAULT_QUALITY = 95
MIN_QUALITY = 1
MAX_QUALITY = 100
LOG_LEVELS = ("INFO", "OK", "SKIP", "ERROR")
PNG_SUFFIXES = (".png",)


# --------------------------------------------------------------------------- #
# 변환 로직
# --------------------------------------------------------------------------- #

def has_alpha(img: Image.Image) -> bool:
    """이미지가 알파 채널(또는 팔레트 투명)을 가지는지 확인한다."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        return True
    return False


def convert_png_to_jpg(
    png_path: str | os.PathLike,
    jpg_path: str | os.PathLike,
    quality: int = DEFAULT_QUALITY,
) -> str:
    """PNG 한 장을 JPG로 변환한다.

    Args:
        png_path: 입력 PNG 경로.
        jpg_path: 출력 JPG 경로.
        quality: JPEG 품질 (1-100). 기본 95.

    Returns:
        변환된 JPG의 절대 경로.

    Raises:
        FileNotFoundError: 입력 파일이 없을 때.
        UnidentifiedImageError: Pillow가 이미지를 열 수 없을 때.
        OSError: 저장 실패 시.
    """
    img = Image.open(png_path)

    if has_alpha(img):
        # 알파가 있으면 검은색 RGB 배경에 합성한다.
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (0, 0, 0))
        background.paste(img, mask=img.split()[-1])
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    out_path = str(jpg_path)
    img.save(out_path, "JPEG", quality=quality, optimize=True)
    return out_path


def unique_jpg_path(target: Path) -> Path:
    """출력 경로가 이미 존재하면 '(1)', '(2)', ... 접미사를 붙인다."""
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix  # suffix=".jpg"
    parent = target.parent
    i = 1
    while True:
        candidate = parent / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


# --------------------------------------------------------------------------- #
# 드래그 앤 드롭 경로 처리
# --------------------------------------------------------------------------- #

def parse_dropped_paths(data: str) -> list[str]:
    """tkinterdnd2가 drop event로 전달하는 string을 path 리스트로 파싱한다.

    Windows에서 tkdnd는 다음 형태로 데이터를 보낸다:
      - 공백 포함 경로: ``{C:/path with space/file.png}``
      - 단순 경로: ``C:/path/file.png``
      - 여러 개: 공백으로 join
    """
    if not data:
        return []
    paths: list[str] = []
    # 1) {...} 토큰 추출
    brace_tokens = re.findall(r"\{([^}]+)\}", data)
    paths.extend(brace_tokens)
    # 2) {} 바깥의 잔여 부분은 공백으로 split
    remainder = re.sub(r"\{[^}]*\}", "", data).strip()
    if remainder:
        paths.extend(tok for tok in remainder.split() if tok.strip())
    return paths


def collect_png_paths(paths: Iterable[str]) -> tuple[list[str], list[str]]:
    """드롭된 경로들에서 PNG 파일 경로를 수집한다.

    Args:
        paths: 드롭된 파일/폴더 경로 문자열들.

    Returns:
        (png_paths, ignored_paths) — 정렬된 PNG 경로 리스트와 무시된 경로.
        - 파일이고 .png 확장자 → png_paths
        - 디렉토리 → 재귀적으로 .png 수집
        - 그 외 → ignored_paths
        - 존재하지 않는 경로 → ignored_paths
    """
    pngs: set[str] = set()
    ignored: list[str] = []

    for raw in paths:
        # 일부 환경에서 앞뒤의 공백/따옴표가 붙어 옴
        p_str = raw.strip().strip('"').strip("'")
        if not p_str:
            continue
        p = Path(p_str)
        if not p.exists():
            ignored.append(p_str)
            continue
        if p.is_file():
            if p.suffix.lower() in PNG_SUFFIXES:
                pngs.add(str(p.resolve()))
            else:
                ignored.append(p_str)
        elif p.is_dir():
            # 재귀: 하위 폴더의 .png까지 모두 수집
            for f in p.rglob("*"):
                if f.is_file() and f.suffix.lower() in PNG_SUFFIXES:
                    pngs.add(str(f.resolve()))
        else:
            ignored.append(p_str)

    return sorted(pngs), ignored


# --------------------------------------------------------------------------- #
# 변환 워커 (백그라운드 스레드)
# --------------------------------------------------------------------------- #

class ConversionWorker(threading.Thread):
    """변환을 백그라운드에서 수행하고 큐로 진행 상황을 알린다."""

    def __init__(
        self,
        files: Iterable[str],
        out_dir: str,
        quality: int,
        progress_q: "queue.Queue[tuple]",
    ) -> None:
        super().__init__(daemon=True)
        self._files = list(files)
        self._out_dir = out_dir
        self._quality = quality
        self._q = progress_q

    def run(self) -> None:
        out_dir = Path(self._out_dir)
        total = len(self._files)
        ok = skip = err = 0

        for idx, png_path in enumerate(self._files, start=1):
            png = Path(png_path)
            self._q.put(("status", f"변환 중: {png.name}"))
            self._q.put(("progress", idx - 1, total))

            try:
                if not png.is_file():
                    raise FileNotFoundError(f"파일을 찾을 수 없음: {png}")

                target = out_dir / (png.stem + ".jpg")
                target = unique_jpg_path(target)

                result = convert_png_to_jpg(png, target, self._quality)
                self._q.put(("log", "OK", f"{png.name} → {Path(result).name}"))
                ok += 1
            except (UnidentifiedImageError, FileNotFoundError, OSError, ValueError) as e:
                self._q.put(("log", "ERROR", f"{png.name}: {e}"))
                err += 1
            except Exception as e:  # noqa: BLE001 - 어떤 예외든 사용자에게 보고
                self._q.put(("log", "ERROR", f"{png.name}: {type(e).__name__}: {e}"))
                err += 1

        # 완료 통지
        self._q.put(("progress", total, total))
        self._q.put(("done", ok, err, skip))


# --------------------------------------------------------------------------- #
# GUI
# --------------------------------------------------------------------------- #

class PngToJpgApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE + ("" if DND_AVAILABLE else " (DnD 비활성화)"))
        self.root.geometry("720x640")
        self.root.minsize(640, 520)

        self._files: list[str] = []
        self._out_dir_var = tk.StringVar()
        self._quality_var = tk.IntVar(value=DEFAULT_QUALITY)
        self._same_dir_var = tk.BooleanVar(value=False)
        self._progress_q: "queue.Queue[tuple]" = queue.Queue()
        self._worker: Optional[ConversionWorker] = None
        self._busy = False

        self._build_ui()
        self._setup_dnd()
        self._poll_queue()

    # -- UI 구성 --------------------------------------------------------- #

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}

        frm = ttk.Frame(self.root)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        # ── 드롭 존 (가장 위, 크게 안내) ──
        drop_frame = tk.Frame(frm, bg="#eef3ff", highlightthickness=2,
                              highlightbackground="#6688cc")
        drop_frame.pack(fill="x", pady=(0, 8))
        drop_label_text = (
            "📂 PNG 파일 또는 폴더를 여기로 드래그 앤 드롭\n"
            "(여러 개 한꺼번에 가능 — 폴더는 하위 폴더까지 자동 수집)"
            if DND_AVAILABLE else
            "⚠ 드래그 앤 드롭 비활성화 (tkinterdnd2 미설치)\n"
            "파일 선택 버튼을 사용하세요"
        )
        self._drop_label = tk.Label(
            drop_frame,
            text=drop_label_text,
            bg="#eef3ff",
            fg="#224488",
            font=("", 11, "bold"),
            pady=18,
        )
        self._drop_label.pack(fill="x")

        # 입력 파일
        row = ttk.Frame(frm)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="입력 파일:").pack(side="left")
        self._files_entry = ttk.Entry(row)
        self._files_entry.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="파일 선택 (다중)", command=self._choose_files).pack(side="left")

        # 출력 폴더
        row = ttk.Frame(frm)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="출력 폴더:").pack(side="left")
        self._out_entry = ttk.Entry(row, textvariable=self._out_dir_var)
        self._out_entry.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="폴더 선택", command=self._choose_out_dir).pack(side="left")

        # 같은 폴더 체크박스
        ttk.Checkbutton(
            frm,
            text="입력 파일과 같은 폴더에 저장",
            variable=self._same_dir_var,
            command=self._toggle_same_dir,
        ).pack(anchor="w", **pad)

        # 품질 슬라이더
        row = ttk.Frame(frm)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="JPG 품질:").pack(side="left")
        self._quality_scale = ttk.Scale(
            row,
            from_=MIN_QUALITY,
            to=MAX_QUALITY,
            orient="horizontal",
            variable=self._quality_var,
            command=self._on_quality_change,
        )
        self._quality_scale.pack(side="left", fill="x", expand=True, padx=6)
        self._quality_label = ttk.Label(row, text=str(DEFAULT_QUALITY), width=4)
        self._quality_label.pack(side="left")

        # 시작 버튼
        self._start_btn = ttk.Button(frm, text="변환 시작", command=self._start)
        self._start_btn.pack(fill="x", pady=8)

        # 진행률 바
        row = ttk.Frame(frm)
        row.pack(fill="x", **pad)
        ttk.Label(row, text="진행률:").pack(side="left")
        self._progress = ttk.Progressbar(row, mode="determinate")
        self._progress.pack(side="left", fill="x", expand=True, padx=6)
        self._progress_label = ttk.Label(row, text="0/0", width=8)
        self._progress_label.pack(side="left")

        # 상태
        self._status_var = tk.StringVar(value="대기 중")
        ttk.Label(frm, textvariable=self._status_var, foreground="#555").pack(
            anchor="w", **pad
        )

        # 로그
        ttk.Label(frm, text="로그:").pack(anchor="w", **pad)
        log_frame = ttk.Frame(frm)
        log_frame.pack(fill="both", expand=True, **pad)
        self._log = tk.Text(log_frame, height=10, wrap="none", state="disabled")
        scroll_y = ttk.Scrollbar(log_frame, orient="vertical", command=self._log.yview)
        scroll_x = ttk.Scrollbar(log_frame, orient="horizontal", command=self._log.xview)
        self._log.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self._log.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)

        # 로그 레벨별 색상 태그
        self._log.tag_configure("INFO", foreground="#0066cc")
        self._log.tag_configure("OK", foreground="#0a7f2e")
        self._log.tag_configure("SKIP", foreground="#a07000")
        self._log.tag_configure("ERROR", foreground="#c0392b")

    # -- 드래그 앤 드롭 설정 --------------------------------------------- #

    def _setup_dnd(self) -> None:
        """루트와 드롭 존을 drop target으로 등록한다."""
        if not DND_AVAILABLE:
            return
        for w in (self.root, self._drop_label):
            w.drop_target_register(DND_FILES)  # type: ignore[arg-type]
            w.dnd_bind("<<Drop>>", self._on_drop)  # type: ignore[attr-defined]
            w.dnd_bind("<<DropEnter>>", self._on_drop_enter)  # type: ignore[attr-defined]
            w.dnd_bind("<<DropLeave>>", self._on_drop_leave)  # type: ignore[attr-defined]

    def _on_drop_enter(self, event: object) -> None:
        self._drop_label.config(bg="#dde7ff", fg="#112266")

    def _on_drop_leave(self, event: object) -> None:
        self._drop_label.config(bg="#eef3ff", fg="#224488")

    def _on_drop(self, event: object) -> str:
        data = getattr(event, "data", "") or ""
        self._on_drop_leave(event)  # 색상 복구
        raw_paths = parse_dropped_paths(str(data))
        pngs, ignored = collect_png_paths(raw_paths)
        if not pngs and not ignored:
            return ""
        if not pngs:
            messagebox.showwarning(
                APP_TITLE,
                "드롭한 항목에서 PNG를 찾지 못했습니다.\n"
                f"무시된 항목: {len(ignored)}개",
            )
            return ""
        # 중복 제거하며 기존 목록에 합치기
        before = len(self._files)
        existing = set(self._files)
        self._files.extend(p for p in pngs if p not in existing)
        added = len(self._files) - before
        self._files_entry.delete(0, "end")
        if added == 0:
            self._files_entry.insert(0, f"선택된 파일 {len(self._files)}개 (모두 이미 추가됨)")
        else:
            self._files_entry.insert(0, f"선택된 파일 {len(self._files)}개 (+{added} 추가됨)")
        msg = f"드롭: {added}개 PNG 추가"
        if ignored:
            msg += f" (무시 {len(ignored)}개)"
        if self._busy:
            self._log_message("INFO", msg + " — 변환 중엔 큐에 쌓이지 않음")
        else:
            self._log_message("INFO", msg)
        # 출력 폴더 기본값
        if not self._same_dir_var.get() and not self._out_dir_var.get() and self._files:
            self._out_dir_var.set(str(Path(self._files[0]).parent))
        return ""  # dnd가 요구하는 기본 응답

    # -- 이벤트 --------------------------------------------------------- #

    def _choose_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="PNG 파일 선택",
            filetypes=[("PNG files", "*.png"), ("All files", "*.*")],
        )
        if not paths:
            return
        self._files = list(paths)
        self._files_entry.delete(0, "end")
        self._files_entry.insert(0, f"{len(self._files)}개 파일 선택됨")
        # 출력 폴더 기본값: 첫 파일의 디렉토리
        if not self._same_dir_var.get() and not self._out_dir_var.get():
            self._out_dir_var.set(str(Path(self._files[0]).parent))

    def _choose_out_dir(self) -> None:
        d = filedialog.askdirectory(title="출력 폴더 선택")
        if d:
            self._out_dir_var.set(d)
            self._same_dir_var.set(False)

    def _toggle_same_dir(self) -> None:
        if self._same_dir_var.get() and self._files:
            self._out_dir_var.set(str(Path(self._files[0]).parent))

    def _on_quality_change(self, value: str) -> None:
        # tk.Scale 값은 문자열로 옴
        try:
            q = int(float(value))
        except ValueError:
            q = DEFAULT_QUALITY
        self._quality_label.config(text=str(q))

    def _start(self) -> None:
        if self._busy:
            messagebox.showinfo(APP_TITLE, "이미 변환이 진행 중입니다.")
            return
        if not self._files:
            messagebox.showwarning(APP_TITLE, "변환할 PNG 파일을 먼저 선택하세요.")
            return

        out_dir = self._out_dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning(APP_TITLE, "출력 폴더를 지정하세요.")
            return
        if not os.path.isdir(out_dir):
            try:
                os.makedirs(out_dir, exist_ok=True)
            except OSError as e:
                messagebox.showerror(APP_TITLE, f"출력 폴더를 만들 수 없습니다: {e}")
                return

        quality = max(MIN_QUALITY, min(MAX_QUALITY, int(self._quality_var.get())))

        # UI 상태
        self._busy = True
        self._start_btn.state(["disabled"])
        self._progress["value"] = 0
        self._progress["maximum"] = len(self._files)
        self._progress_label.config(text=f"0/{len(self._files)}")
        self._status_var.set("준비 완료")
        self._clear_log()
        self._log_message("INFO", f"변환 시작 — 파일 {len(self._files)}개, 품질 {quality}")

        # 워커 시작
        self._worker = ConversionWorker(
            self._files, out_dir, quality, self._progress_q
        )
        self._worker.start()

    # -- 큐 폴링 --------------------------------------------------------- #

    def _poll_queue(self) -> None:
        try:
            while True:
                msg = self._progress_q.get_nowait()
                self._handle_msg(msg)
        except queue.Empty:
            pass
        self.root.after(50, self._poll_queue)

    def _handle_msg(self, msg: tuple) -> None:
        kind = msg[0]
        if kind == "progress":
            current, total = msg[1], msg[2]
            self._progress["value"] = current
            self._progress_label.config(text=f"{current}/{total}")
        elif kind == "status":
            self._status_var.set(msg[1])
        elif kind == "log":
            level, text = msg[1], msg[2]
            if level in LOG_LEVELS:
                self._log_message(level, text)
        elif kind == "done":
            ok, err, skip = msg[1], msg[2], msg[3]
            self._busy = False
            self._start_btn.state(["!disabled"])
            self._status_var.set(f"완료: 성공 {ok} / 실패 {err}")
            self._log_message("INFO", f"=== 완료: {ok}개 성공, {err}개 실패 ===")
            messagebox.showinfo(
                APP_TITLE,
                f"변환 완료\n성공: {ok}개\n실패: {err}개",
            )

    # -- 로그 헬퍼 ------------------------------------------------------- #

    def _clear_log(self) -> None:
        self._log.configure(state="normal")
        self._log.delete("1.0", "end")
        self._log.configure(state="disabled")

    def _log_message(self, level: str, text: str) -> None:
        self._log.configure(state="normal")
        self._log.insert("end", f"[{level}] {text}\n", level)
        self._log.see("end")
        self._log.configure(state="disabled")


# --------------------------------------------------------------------------- #
# 진입점
# --------------------------------------------------------------------------- #

def main() -> None:
    if DND_AVAILABLE and TkinterDnD is not None:
        root = TkinterDnD.Tk()
    else:
        # tkinterdnd2가 없으면 일반 tkinter로 폴백 (DnD는 비활성화)
        root = tk.Tk()
    PngToJpgApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
