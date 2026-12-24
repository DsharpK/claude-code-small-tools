# -*- coding: utf-8 -*-
"""유튜브 다운로더 (yt-dlp + ffmpeg 기반 로컬 GUI 도구)

GUI 실행 : pythonw ytdl.py         (또는 '유튜브다운로더.bat' 더블클릭)
CLI 실행 : python ytdl.py URL [--mp3] [--quality 1080] [--out 폴더] [--playlist]
"""
import argparse
import json
import os
import queue
import shutil
import sys
import threading
from pathlib import Path

import yt_dlp
from yt_dlp.utils import DownloadCancelled

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

VIDEO_QUALITIES = ["최고화질", "2160", "1440", "1080", "720", "480", "360"]
AUDIO_QUALITIES = ["320", "256", "192", "128"]


def find_ffmpeg():
    """ffmpeg 실행 파일이 있는 폴더를 찾는다. 없으면 None."""
    exe = shutil.which("ffmpeg")
    if exe:
        return str(Path(exe).parent)
    local = APP_DIR / "ffmpeg.exe"
    if local.exists():
        return str(APP_DIR)
    return None


def build_options(mode, quality, out_dir, playlist, hook=None, logger=None):
    """yt-dlp 옵션 딕셔너리를 만든다. mode: 'video' | 'mp3'"""
    if playlist:
        template = "%(playlist_title|재생목록)s/%(playlist_index)03d - %(title)s.%(ext)s"
    else:
        template = "%(title)s.%(ext)s"

    opts = {
        "outtmpl": os.path.join(out_dir, template),
        "noplaylist": not playlist,
        "windowsfilenames": True,
        "ignoreerrors": bool(playlist),  # 재생목록은 일부 실패해도 계속 진행
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
        "noprogress": True,
        "quiet": True,
        "no_warnings": False,
    }
    ffmpeg_dir = find_ffmpeg()
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
    if hook:
        opts["progress_hooks"] = [hook]
    if logger:
        opts["logger"] = logger

    if mode == "mp3":
        opts.update({
            "format": "bestaudio/best",
            "writethumbnail": True,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                 "preferredquality": str(quality)},
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail"},
            ],
        })
    else:
        opts["format"] = "bv*+ba/b"
        opts["merge_output_format"] = "mp4"
        if str(quality).isdigit():
            # 지정 해상도 이하에서 가장 좋은 것, 그중 mp4(h264/aac) 호환 포맷 우선
            opts["format_sort"] = [f"res:{quality}", "ext:mp4:m4a"]
        opts["postprocessors"] = [{"key": "FFmpegMetadata"}]
    return opts


def download(urls, mode="video", quality="1080", out_dir=".", playlist=False,
             hook=None, logger=None):
    """다운로드 실행. 실패한 항목 수(retcode)를 돌려준다."""
    os.makedirs(out_dir, exist_ok=True)
    opts = build_options(mode, quality, out_dir, playlist, hook, logger)
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.download(list(urls))


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def run_cli(argv):
    p = argparse.ArgumentParser(description="유튜브 영상/MP3 다운로더")
    p.add_argument("urls", nargs="+", help="유튜브 링크 (여러 개 가능)")
    p.add_argument("--mp3", action="store_true", help="MP3 음악 파일로 저장")
    p.add_argument("--quality", default=None,
                   help="영상: 2160/1440/1080/720/480/360/best, MP3: 320/256/192/128")
    p.add_argument("--out", default=str(Path.home() / "Downloads"), help="저장 폴더")
    p.add_argument("--playlist", action="store_true", help="재생목록 전체 받기")
    a = p.parse_args(argv)

    mode = "mp3" if a.mp3 else "video"
    quality = a.quality or ("192" if a.mp3 else "1080")

    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                pct = d.get("downloaded_bytes", 0) / total * 100
                print(f"\r  {pct:5.1f}%", end="", flush=True)
        elif d["status"] == "finished":
            print(f"\r  받기 완료: {os.path.basename(d['filename'])}")

    rc = download(a.urls, mode, quality, a.out, a.playlist, hook)
    print("완료" if rc == 0 else "일부 항목 실패")
    return rc


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------
def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    def load_config():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    cfg = load_config()
    events = queue.Queue()
    cancel_flag = threading.Event()
    state = {"worker": None}

    # 고배율 디스플레이에서 Windows가 창을 비트맵 확대해 흐려지는 것을 막는다.
    # 반드시 Tk() 생성 전에 호출해야 한다.
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 모니터별 DPI 인식
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

    root = tk.Tk()
    root.title("유튜브 다운로더")
    scale = root.winfo_fpixels("1i") / 96.0  # 100% = 1.0, 150% = 1.5
    root.tk.call("tk", "scaling", scale * 96.0 / 72.0)
    root.geometry(f"{int(680 * scale)}x{int(520 * scale)}")
    root.minsize(int(560 * scale), int(440 * scale))

    pad = {"padx": 10, "pady": 4}
    frm = ttk.Frame(root, padding=10)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    # --- 링크 입력 -----------------------------------------------------------
    ttk.Label(frm, text="링크 (여러 개는 줄바꿈)").grid(row=0, column=0, sticky="nw", **pad)
    url_box = tk.Text(frm, height=4, wrap="none", undo=True)
    url_box.grid(row=0, column=1, columnspan=2, sticky="ew", **pad)

    def paste_clip():
        try:
            text = root.clipboard_get().strip()
        except tk.TclError:
            return
        if text:
            cur = url_box.get("1.0", "end").strip()
            url_box.insert("end", ("\n" if cur else "") + text)

    ttk.Button(frm, text="붙여넣기", command=paste_clip).grid(row=0, column=3, sticky="n", **pad)

    # --- 형식 / 품질 ---------------------------------------------------------
    mode_var = tk.StringVar(value=cfg.get("mode", "video"))
    quality_var = tk.StringVar()
    playlist_var = tk.BooleanVar(value=cfg.get("playlist", False))

    ttk.Label(frm, text="형식").grid(row=1, column=0, sticky="w", **pad)
    mode_frm = ttk.Frame(frm)
    mode_frm.grid(row=1, column=1, columnspan=3, sticky="w", **pad)
    quality_label = ttk.Label(mode_frm, text="화질")
    quality_combo = ttk.Combobox(mode_frm, textvariable=quality_var, state="readonly", width=10)

    def on_mode_change():
        if mode_var.get() == "mp3":
            quality_label.config(text="음질(kbps)")
            quality_combo.config(values=AUDIO_QUALITIES)
            quality_var.set(cfg.get("audio_quality", "192"))
        else:
            quality_label.config(text="화질")
            quality_combo.config(values=VIDEO_QUALITIES)
            quality_var.set(cfg.get("video_quality", "1080"))

    def on_quality_pick(_=None):
        key = "audio_quality" if mode_var.get() == "mp3" else "video_quality"
        cfg[key] = quality_var.get()

    ttk.Radiobutton(mode_frm, text="영상 (MP4)", variable=mode_var, value="video",
                    command=on_mode_change).pack(side="left")
    ttk.Radiobutton(mode_frm, text="음악 (MP3)", variable=mode_var, value="mp3",
                    command=on_mode_change).pack(side="left", padx=(12, 24))
    quality_label.pack(side="left")
    quality_combo.pack(side="left", padx=6)
    quality_combo.bind("<<ComboboxSelected>>", on_quality_pick)
    ttk.Checkbutton(mode_frm, text="재생목록 전체", variable=playlist_var).pack(side="left", padx=18)
    on_mode_change()

    # --- 저장 폴더 -----------------------------------------------------------
    out_var = tk.StringVar(value=cfg.get("out_dir", str(Path.home() / "Downloads")))
    ttk.Label(frm, text="저장 폴더").grid(row=2, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=out_var).grid(row=2, column=1, columnspan=2, sticky="ew", **pad)

    def pick_dir():
        d = filedialog.askdirectory(initialdir=out_var.get() or str(Path.home()))
        if d:
            out_var.set(os.path.normpath(d))

    ttk.Button(frm, text="찾아보기", command=pick_dir).grid(row=2, column=3, **pad)

    # --- 버튼 / 진행률 -------------------------------------------------------
    btn_frm = ttk.Frame(frm)
    btn_frm.grid(row=3, column=0, columnspan=4, sticky="ew", **pad)
    start_btn = ttk.Button(btn_frm, text="다운로드")
    cancel_btn = ttk.Button(btn_frm, text="취소", state="disabled")
    open_btn = ttk.Button(btn_frm, text="폴더 열기")
    start_btn.pack(side="left")
    cancel_btn.pack(side="left", padx=8)
    open_btn.pack(side="right")

    progress = ttk.Progressbar(frm, maximum=100)
    progress.grid(row=4, column=0, columnspan=4, sticky="ew", **pad)
    status_var = tk.StringVar(value="대기 중")
    ttk.Label(frm, textvariable=status_var).grid(row=5, column=0, columnspan=4, sticky="w", **pad)

    log_box = tk.Text(frm, height=10, state="disabled", wrap="word")
    log_box.grid(row=6, column=0, columnspan=4, sticky="nsew", **pad)
    frm.rowconfigure(6, weight=1)

    def log(msg):
        log_box.config(state="normal")
        log_box.insert("end", msg + "\n")
        log_box.see("end")
        log_box.config(state="disabled")

    # --- 작업 스레드 ---------------------------------------------------------
    class QueueLogger:
        def debug(self, msg):
            if not msg.startswith("[debug]"):
                events.put(("log", msg))

        def info(self, msg):
            events.put(("log", msg))

        def warning(self, msg):
            events.put(("log", "경고: " + msg))

        def error(self, msg):
            events.put(("log", "오류: " + msg))

    def hook(d):
        if cancel_flag.is_set():
            raise DownloadCancelled("사용자가 취소했습니다")
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes", 0)
            pct = done / total * 100 if total else 0
            speed = d.get("speed") or 0
            eta = d.get("eta")
            name = os.path.basename(d.get("filename", ""))
            text = f"{pct:5.1f}%  {speed / 1048576:.1f} MB/s"
            if eta is not None:
                text += f"  남은 시간 {int(eta)}초"
            events.put(("progress", pct, f"{text}  |  {name}"))
        elif d["status"] == "finished":
            events.put(("progress", 100, "변환/병합 중..."))

    def worker(urls, mode, quality, out_dir, playlist):
        try:
            rc = download(urls, mode, quality, out_dir, playlist, hook, QueueLogger())
            events.put(("done", rc == 0, "완료" if rc == 0 else "일부 항목 실패 (로그 확인)"))
        except DownloadCancelled:
            events.put(("done", False, "취소됨"))
        except Exception as e:  # noqa: BLE001 - 사용자에게 그대로 보여준다
            events.put(("done", False, f"실패: {e}"))

    def start():
        urls = [u.strip() for u in url_box.get("1.0", "end").split() if u.strip()]
        if not urls:
            messagebox.showwarning("유튜브 다운로더", "링크를 입력하세요.")
            return
        out_dir = out_var.get().strip()
        if not out_dir:
            messagebox.showwarning("유튜브 다운로더", "저장 폴더를 지정하세요.")
            return
        if not find_ffmpeg():
            messagebox.showerror("유튜브 다운로더",
                                 "ffmpeg를 찾을 수 없습니다.\nMP3 변환과 고화질 병합에 필요합니다.")
            return
        mode = mode_var.get()
        quality = quality_var.get()
        on_quality_pick()
        cfg.update({"mode": mode, "out_dir": out_dir, "playlist": playlist_var.get()})
        try:
            CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

        cancel_flag.clear()
        start_btn.config(state="disabled")
        cancel_btn.config(state="normal")
        progress["value"] = 0
        status_var.set("정보를 가져오는 중...")
        log(f"▶ {len(urls)}개 링크 / {'MP3 ' + quality + 'kbps' if mode == 'mp3' else '영상 ' + quality}")
        t = threading.Thread(target=worker, daemon=True,
                             args=(urls, mode, quality, out_dir, playlist_var.get()))
        state["worker"] = t
        t.start()

    def cancel():
        cancel_flag.set()
        status_var.set("취소하는 중...")

    def open_dir():
        d = out_var.get().strip()
        if os.path.isdir(d):
            os.startfile(d)

    start_btn.config(command=start)
    cancel_btn.config(command=cancel)
    open_btn.config(command=open_dir)

    def pump():
        try:
            while True:
                ev = events.get_nowait()
                if ev[0] == "log":
                    log(ev[1])
                elif ev[0] == "progress":
                    progress["value"] = ev[1]
                    status_var.set(ev[2])
                elif ev[0] == "done":
                    start_btn.config(state="normal")
                    cancel_btn.config(state="disabled")
                    status_var.set(ev[2])
                    log("■ " + ev[2])
                    if ev[1]:
                        progress["value"] = 100
                        url_box.delete("1.0", "end")
        except queue.Empty:
            pass
        root.after(100, pump)

    pump()
    url_box.focus_set()
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(run_cli(sys.argv[1:]))
    run_gui()
