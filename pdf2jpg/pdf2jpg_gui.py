"""
pdf2jpg_gui.py - PDF를 JPG로 변환하는 Tkinter GUI

기능:
  - 여러 PDF 일괄 변환
  - 개별 / 세로 이어붙이기 / 둘 다 출력 모드 선택
  - DPI, JPG 품질, 페이지 범위, 묶음 크기 옵션
  - 스레딩으로 변환 중에도 GUI 멈추지 않음
  - 진행률 표시 + 로그
  - PDF 파일 드래그앤드롭 (리스트 박스에 떨궈서 추가)
  - 출력 폴더 열기 버튼 (상시 + 변환 완료 후 messagebox)
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD

import pdf2jpg_core as core

APP_TITLE = "PDF → JPG 변환기"
APP_VERSION = "1.1.0"

# 모드 ↔ 내부 상수 매핑
MODE_LABELS = {
    "개별만 저장": core.MODE_INDIVIDUAL,
    "이어붙이기만 저장": core.MODE_COMBINED,
    "둘 다 저장 (기본)": core.MODE_BOTH,
}
MODE_VALUES = {v: k for k, v in MODE_LABELS.items()}


class App(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} v{APP_VERSION}")
        self.geometry("780x680")
        self.minsize(680, 600)

        # 상태
        self.pdf_paths: list[str] = []
        self.output_dir_var = tk.StringVar()
        self.dpi_var = tk.StringVar(value="300")
        self.quality_var = tk.StringVar(value="95")
        self.start_var = tk.StringVar()
        self.end_var = tk.StringVar()
        self.pages_per_image_var = tk.StringVar(value="3")
        self.mode_var = tk.StringVar(value="둘 다 저장 (기본)")
        self.status_var = tk.StringVar(value="대기 중")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_max = 1

        # worker → 메인 스레드 통신용 큐
        self.event_queue: queue.Queue = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.stop_flag = threading.Event()

        self._build_ui()
        self._poll_events()

    # ---------- UI 구성 ----------
    def _build_ui(self):
        pad = {"padx": 6, "pady": 4}

        # === 1) PDF 파일 선택 ===
        frm_files = ttk.LabelFrame(self, text="1. PDF 파일")
        frm_files.pack(fill="x", **pad)

        btns = ttk.Frame(frm_files)
        btns.pack(fill="x", **pad)
        ttk.Button(btns, text="PDF 추가...", command=self._add_pdfs).pack(side="left")
        ttk.Button(btns, text="제거", command=self._remove_selected).pack(side="left", padx=4)
        ttk.Button(btns, text="모두 지우기", command=self._clear_pdfs).pack(side="left")
        ttk.Label(
            btns, text="또는 아래 목록에 PDF를 드래그앤드롭", foreground="#666666"
        ).pack(side="left", padx=12)

        list_frame = ttk.Frame(frm_files)
        list_frame.pack(fill="both", expand=True, **pad)
        self.listbox = tk.Listbox(
            list_frame, height=5, selectmode=tk.EXTENDED,
            background="#fafafa", selectbackground="#3366cc",
        )
        self.listbox.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        sb.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=sb.set)

        # === 2) 출력 폴더 ===
        frm_out = ttk.LabelFrame(self, text="2. 출력 폴더")
        frm_out.pack(fill="x", **pad)
        ttk.Entry(frm_out, textvariable=self.output_dir_var).pack(
            side="left", fill="x", expand=True, padx=4, pady=4
        )
        ttk.Button(frm_out, text="찾아보기...", command=self._pick_output).pack(
            side="left", padx=4
        )
        ttk.Button(frm_out, text="📂 폴더 열기", command=self._open_output_folder).pack(
            side="left", padx=4
        )

        # === 3) 출력 모드 ===
        frm_mode = ttk.LabelFrame(self, text="3. 출력 모드")
        frm_mode.pack(fill="x", **pad)
        for label in MODE_LABELS:
            ttk.Radiobutton(
                frm_mode, text=label, variable=self.mode_var, value=label,
                command=self._toggle_bundle_entry,
            ).pack(anchor="w", padx=8)

        # === 4) 옵션 ===
        frm_opts = ttk.LabelFrame(self, text="4. 옵션")
        frm_opts.pack(fill="x", **pad)

        row1 = ttk.Frame(frm_opts)
        row1.pack(fill="x", **pad)
        ttk.Label(row1, text="DPI (50~1200):").pack(side="left")
        ttk.Entry(row1, textvariable=self.dpi_var, width=8).pack(side="left", padx=4)
        ttk.Label(row1, text="JPG 품질 (1~100):").pack(side="left", padx=(16, 0))
        ttk.Entry(row1, textvariable=self.quality_var, width=8).pack(side="left", padx=4)
        ttk.Label(row1, text="묶음 크기 (2~10):").pack(side="left", padx=(16, 0))
        self.bundle_entry = ttk.Entry(row1, textvariable=self.pages_per_image_var, width=6)
        self.bundle_entry.pack(side="left", padx=4)

        row2 = ttk.Frame(frm_opts)
        row2.pack(fill="x", **pad)
        ttk.Label(row2, text="페이지 범위 (비우면 전체):").pack(side="left")
        ttk.Label(row2, text="시작:").pack(side="left", padx=(8, 0))
        ttk.Entry(row2, textvariable=self.start_var, width=6).pack(side="left", padx=4)
        ttk.Label(row2, text="끝:").pack(side="left", padx=(8, 0))
        ttk.Entry(row2, textvariable=self.end_var, width=6).pack(side="left", padx=4)

        # === 5) 실행 ===
        frm_run = ttk.Frame(self)
        frm_run.pack(fill="x", **pad)
        self.run_btn = ttk.Button(frm_run, text="변환 시작", command=self._start_conversion)
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(
            frm_run, text="중지 (다음 파일부터 중단)", command=self._request_stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=4)
        ttk.Label(frm_run, textvariable=self.status_var, foreground="#0066cc").pack(
            side="left", padx=12
        )

        # 진행률 바
        self.progress = ttk.Progressbar(
            self, orient="horizontal", mode="determinate", maximum=100
        )
        self.progress.pack(fill="x", padx=6, pady=2)

        # === 6) 로그 ===
        frm_log = ttk.LabelFrame(self, text="로그")
        frm_log.pack(fill="both", expand=True, **pad)
        log_frame = ttk.Frame(frm_log)
        log_frame.pack(fill="both", expand=True, **pad)
        self.log_text = tk.Text(log_frame, height=10, wrap="word", state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)
        log_sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_sb.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=log_sb.set)

        # 리스트 박스를 드래그앤드롭 타겟으로 등록
        self.listbox.drop_target_register(DND_FILES)
        self.listbox.dnd_bind("<<Drop>>", self._on_drop_files)

        self._toggle_bundle_entry()  # 초기 라디오 상태 반영

    # ---------- 드래그앤드롭 데이터 파싱 ----------
    @staticmethod
    def _parse_dropped_paths(data: str) -> list[str]:
        """tkinterdnd2의 event.data 문자열을 파일 경로 리스트로 변환.

        공백/특수문자 포함 경로는 {...} 로 감싸져 옴 (예: 'C:/Program Files/a.pdf').
        중괄호 안의 줄바꿈은 공백으로 치환.
        """
        paths: list[str] = []
        i = 0
        n = len(data)
        while i < n:
            ch = data[i]
            if ch == "{":
                # 닫는 중괄호 찾기
                j = data.find("}", i + 1)
                if j == -1:
                    # 비정상: 남은 전체를 한 경로로
                    paths.append(data[i + 1:].strip())
                    break
                p = data[i + 1 : j].replace("\n", " ").replace("\r", " ").strip()
                if p:
                    paths.append(p)
                i = j + 1
            elif ch.isspace():
                i += 1
            else:
                # 공백 전까지를 한 경로로 (괄호 없는 케이스)
                j = i
                while j < n and not data[j].isspace():
                    j += 1
                p = data[i:j].strip()
                if p:
                    paths.append(p)
                i = j
        return paths

    def _on_drop_files(self, event):
        raw = event.data
        candidates = self._parse_dropped_paths(raw)
        # PDF만 필터링 + 대소문자 무시
        pdfs = [p for p in candidates if p.lower().endswith(".pdf") and os.path.isfile(p)]
        if not pdfs:
            self._log(
                f"드롭 무시: PDF 파일이 없습니다. (받은 항목 {len(candidates)}개)"
            )
            return
        added = self._add_paths(pdfs)
        self._log(f"드롭: {len(pdfs)}개 수신, {added}개 추가됨.")

    # ---------- 파일/폴더 선택 ----------
    def _add_pdfs(self):
        paths = filedialog.askopenfilenames(
            title="PDF 파일 선택",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if not paths:
            return
        self._add_paths(list(paths))

    def _add_paths(self, paths: list[str]) -> int:
        """경로 리스트를 중복 제거하며 리스트박스에 추가. 추가된 개수 반환."""
        added = 0
        for p in paths:
            if p not in self.pdf_paths:
                self.pdf_paths.append(p)
                self.listbox.insert("end", p)
                added += 1
        if added and not self.output_dir_var.get() and self.pdf_paths:
            # 출력 폴더 기본값: 첫 PDF와 같은 곳의 output/
            first_dir = os.path.dirname(self.pdf_paths[0])
            self.output_dir_var.set(os.path.join(first_dir, "output"))
        return added

    def _remove_selected(self):
        for idx in reversed(self.listbox.curselection()):
            del self.pdf_paths[idx]
            self.listbox.delete(idx)

    def _clear_pdfs(self):
        self.pdf_paths.clear()
        self.listbox.delete(0, "end")

    def _pick_output(self):
        d = filedialog.askdirectory(title="출력 폴더 선택")
        if d:
            self.output_dir_var.set(d)

    def _open_output_folder(self):
        """현재 지정된 출력 폴더를 OS 탐색기(또는 동등한 도구)로 연다."""
        path = self.output_dir_var.get().strip()
        if not path:
            messagebox.showinfo(APP_TITLE, "출력 폴더가 지정되지 않았습니다.")
            return
        # 폴더가 아직 없으면 만들어서 열기
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_TITLE, f"폴더를 만들 수 없습니다:\n{path}\n{e}")
            return
        try:
            self._reveal_in_file_manager(path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"폴더를 여는 중 오류:\n{e}")

    @staticmethod
    def _reveal_in_file_manager(path: str) -> None:
        """OS 기본 파일 관리자에서 폴더를 연다 (크로스 플랫폼)."""
        if sys.platform == "win32":
            # Windows: explorer로 폴더 열기
            subprocess.Popen(["explorer", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    def _toggle_bundle_entry(self):
        mode = MODE_LABELS.get(self.mode_var.get(), core.MODE_BOTH)
        state = "normal" if mode in (core.MODE_COMBINED, core.MODE_BOTH) else "disabled"
        self.bundle_entry.config(state=state)

    def _show_completion_dialog(self, total_jpg: int, fail_count: int,
                                failed: list[tuple[str, str]]):
        """변환 완료 다이얼로그. '폴더 열기' / '닫기' 버튼 제공."""
        win = tk.Toplevel(self)
        win.title(APP_TITLE)
        win.transient(self)
        win.resizable(False, False)
        win.grab_set()

        frm = ttk.Frame(win, padding=14)
        frm.pack(fill="both", expand=True)

        if fail_count:
            head = f"완료: {total_jpg}개 JPG 생성, 실패 {fail_count}건"
            color = "#cc6600"
        else:
            head = f"완료: {total_jpg}개 JPG 생성"
            color = "#006600"
        ttk.Label(frm, text=head, font=("", 11, "bold"), foreground=color).pack(
            anchor="w"
        )
        if failed:
            msg_lines = "\n".join(f"• {os.path.basename(p)}: {e}" for p, e in failed)
            ttk.Label(frm, text=msg_lines, justify="left", wraplength=420).pack(
                anchor="w", pady=(6, 0)
            )

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(14, 0))
        ttk.Button(
            btns, text="📂 출력 폴더 열기", command=lambda: (self._open_output_folder(), win.destroy())
        ).pack(side="right")
        ttk.Button(btns, text="닫기", command=win.destroy).pack(side="right", padx=6)

        # 다이얼로그를 부모 창 중앙에 배치
        win.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() - win.winfo_width()) // 2
        py = self.winfo_rooty() + (self.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        win.focus_set()

    # ---------- 로그 ----------
    def _log(self, msg: str):
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ---------- 검증 ----------
    def _validate_inputs(self, mode: str) -> tuple[int, int, int, tuple[int, int] | None]:
        try:
            dpi = int(self.dpi_var.get())
            if not 50 <= dpi <= 1200:
                raise ValueError
        except ValueError:
            raise ValueError("DPI는 50~1200 사이의 정수여야 합니다.")

        try:
            quality = int(self.quality_var.get())
            if not 1 <= quality <= 100:
                raise ValueError
        except ValueError:
            raise ValueError("JPG 품질은 1~100 사이의 정수여야 합니다.")

        pages_per_image = 3
        if mode in (core.MODE_COMBINED, core.MODE_BOTH):
            try:
                pages_per_image = int(self.pages_per_image_var.get())
                if not 2 <= pages_per_image <= 10:
                    raise ValueError
            except ValueError:
                raise ValueError("묶음 크기는 2~10 사이의 정수여야 합니다.")

        page_range: tuple[int, int] | None = None
        s = self.start_var.get().strip()
        e = self.end_var.get().strip()
        if s or e:
            try:
                si = int(s) if s else 1
                ei = int(e) if e else si
            except ValueError:
                raise ValueError("페이지 범위는 정수여야 합니다.")
            if si < 1 or ei < 1 or si > ei:
                raise ValueError(f"페이지 범위가 잘못되었습니다: {si} ~ {ei}")
            page_range = (si, ei)

        return dpi, quality, pages_per_image, page_range

    # ---------- 실행 ----------
    def _start_conversion(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        if not self.pdf_paths:
            messagebox.showwarning(APP_TITLE, "PDF 파일을 먼저 추가하세요.")
            return
        out_dir = self.output_dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning(APP_TITLE, "출력 폴더를 지정하세요.")
            return

        mode = MODE_LABELS.get(self.mode_var.get(), core.MODE_BOTH)
        try:
            dpi, quality, pages_per_image, page_range = self._validate_inputs(mode)
        except ValueError as ve:
            messagebox.showerror(APP_TITLE, str(ve))
            return

        self.stop_flag.clear()
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.progress_var.set(0)
        self.progress["value"] = 0
        self._log(f"=== 변환 시작: {len(self.pdf_paths)}개 파일, 모드={self.mode_var.get()} ===")

        self.worker_thread = threading.Thread(
            target=self._worker,
            args=(list(self.pdf_paths), out_dir, dpi, quality, page_range, mode, pages_per_image),
            daemon=True,
        )
        self.worker_thread.start()

    def _request_stop(self):
        if self.worker_thread and self.worker_thread.is_alive():
            self.stop_flag.set()
            self._log("중지 요청됨. 현재 파일 완료 후 중단합니다.")

    def _worker(self, paths, out_dir, dpi, quality, page_range, mode, pages_per_image):
        total_files = len(paths)
        total_jpg = 0
        failed: list[tuple[str, str]] = []

        for idx, pdf in enumerate(paths, 1):
            if self.stop_flag.is_set():
                self.event_queue.put(("log", f"[중단] {idx}번째 파일부터 처리하지 않음."))
                break

            self.event_queue.put(
                ("file_start", idx, total_files, os.path.basename(pdf))
            )

            def cb(cur, total, msg, _idx=idx, _tot=total_files):
                # 묶음/페이지 progress를 파일 progress로 합성
                self.event_queue.put(("progress", _idx, _tot, cur, total, msg))

            try:
                written = core.convert_pdf(
                    pdf, out_dir,
                    dpi=dpi, quality=quality,
                    page_range=page_range,
                    mode=mode,
                    pages_per_image=pages_per_image,
                    progress_callback=cb,
                )
                total_jpg += len(written)
                self.event_queue.put(
                    ("file_done", idx, total_files, os.path.basename(pdf), len(written))
                )
            except Exception as e:
                failed.append((pdf, str(e)))
                self.event_queue.put(
                    ("file_fail", idx, total_files, os.path.basename(pdf), str(e))
                )

        self.event_queue.put(("done", total_files, total_jpg, failed))

    # ---------- 메인 스레드 폴링 ----------
    def _poll_events(self):
        try:
            while True:
                ev = self.event_queue.get_nowait()
                self._handle_event(ev)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _handle_event(self, ev):
        kind = ev[0]
        if kind == "log":
            self._log(ev[1])
        elif kind == "file_start":
            _, idx, total, name = ev
            self.status_var.set(f"[{idx}/{total}] {name} 변환 중...")
            self._log(f"[{idx}/{total}] {name} 시작")
        elif kind == "progress":
            _, fidx, ftot, cur, tot, msg = ev
            # 파일 단위 진행률: 0~100%
            if tot > 0:
                pct = (cur / tot) * 100
                self.progress["value"] = pct
            self.status_var.set(f"[{fidx}/{ftot}] {msg}")
        elif kind == "file_done":
            _, idx, total, name, count = ev
            self._log(f"[{idx}/{total}] {name} 완료 → {count}개 JPG")
        elif kind == "file_fail":
            _, idx, total, name, err = ev
            self._log(f"[{idx}/{total}] {name} 실패: {err}")
        elif kind == "done":
            _, total_files, total_jpg, failed = ev
            self.run_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
            self.progress["value"] = 100
            fail_count = len(failed)
            if self.stop_flag.is_set():
                self.status_var.set(f"중단됨 (성공 JPG: {total_jpg}, 실패: {fail_count})")
            else:
                self.status_var.set(f"완료 (성공 JPG: {total_jpg}, 실패: {fail_count})")
            self._log(f"=== 종료: {total_files}개 파일, {total_jpg}개 JPG 생성, 실패 {fail_count}건 ===")
            self._show_completion_dialog(total_jpg, fail_count, failed)


if __name__ == "__main__":
    app = App()
    app.mainloop()
