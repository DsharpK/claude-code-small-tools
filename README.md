# A collection of small tools made with Claude Code

[한국어 ReadMe](README.ko.md)

> A collection of small Windows utilities and scripts, each made when a need came up in daily life and written with Claude Code from a plain-language request.

Each folder is an independent tool, and each folder has a README that describes how to use it.

| Folder | What | Form | Written |
|---|---|---|---|
| [`pdf2jpg/`](pdf2jpg/) (Korean) | Converts a PDF into one JPG per page, or into a JPG with several pages joined vertically | Python, Tkinter window + command line | 2026-06 |
| [`png2jpg/`](png2jpg/) (Korean) | Converts several PNG files to JPG at once (transparent areas are composited onto a black background) | Python, Tkinter window, 2 kinds of tests | 2026-06 |
| [`misskey-media-downloader/`](misskey-media-downloader/) (Korean) | Saves the images and videos of a Misskey note with one button | Browser userscript | 2026-06 ~ 2026-11 |
| [`yt-downloader/`](yt-downloader/) (Korean) | Paste a link and save it as video (MP4) or music (MP3) | Python, Tkinter window + command line | 2026-11 |
| [`power-plan-shortcuts/`](power-plan-shortcuts/) (Korean) | Creates 3 shortcuts that switch the Windows power mode, and checks whether they have been tampered with | PowerShell | 2026-12 |
| [`ghidra-scripts/`](ghidra-scripts/) (Korean) | Helper scripts used repeatedly in Ghidra headless analysis | Java / Python (Ghidra scripts) | 2026-11 |

## How it was built

All the code here was written by explaining the requirements in natural language to Claude Code (Anthropic's coding agent). I decided what was needed and how it should behave, and Claude Code did the design, implementation, testing and documentation.

Things that were kept to even in small tools:

- Even in a window program, the conversion logic is kept separate from the window. That way it can also be used from the command line and tested (`pdf2jpg_core.py`, the conversion function in `png2jpg.py`, `download` in `ytdl.py`).
- Settings and output are written only to the program folder or to a folder the user chose. Absolute paths are not put in the code.
- Even if some items fail, the rest continue to be processed, and the numbers of successes and failures are reported at the end.
- A script that touches the system states what it targets in its header, and comes with a way to undo it (`-Remove`) and a way to check it (`-Verify`).

## Not in this repository

- The PDFs and images used for testing, the settings file that is created when a tool is run (`config.json`), downloaded files
- External programs: install yt-dlp, ffmpeg, PyMuPDF, Pillow and Ghidra yourself. Installation instructions are in the README of each folder.
