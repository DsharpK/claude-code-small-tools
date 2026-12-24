# Claude Code로 만든 작은 도구 모음

> 생활하면서 필요해서 그때그때 만든 Windows용 소형 도구와 스크립트 모음
>
> A collection of small Windows utilities and scripts, each written with Claude Code from a plain-language request.

각 폴더가 독립된 도구이고, 폴더마다 사용법을 적은 README가 있습니다.

| 폴더 | 무엇 | 형태 | 작성 시기 |
|---|---|---|---|
| [`pdf2jpg/`](pdf2jpg/) | PDF를 페이지별 JPG로, 또는 여러 페이지를 세로로 이어 붙인 JPG로 변환 | Python, Tkinter 창 + 명령줄 | 2026-06 |
| [`png2jpg/`](png2jpg/) | PNG 여러 장을 한 번에 JPG로 변환 (투명 영역은 검은 배경에 합성) | Python, Tkinter 창, 테스트 2종 | 2026-06 |
| [`misskey-media-downloader/`](misskey-media-downloader/) | Misskey 노트의 이미지·동영상을 버튼 하나로 저장 | 브라우저 유저스크립트 | 2026-06 ~ 2026-11 |
| [`yt-downloader/`](yt-downloader/) | 링크를 붙여 넣어 영상(MP4)이나 음악(MP3)으로 저장 | Python, Tkinter 창 + 명령줄 | 2026-11 |
| [`power-plan-shortcuts/`](power-plan-shortcuts/) | Windows 전원 모드를 바꾸는 바로가기 3개를 만들고, 변조 여부를 점검 | PowerShell | 2026-12 |
| [`ghidra-scripts/`](ghidra-scripts/) | Ghidra 헤드리스 분석에서 반복해 쓴 보조 스크립트 | Java / Python (Ghidra 스크립트) | 2026-11 |

## 만든 방식

여기 있는 코드는 모두 Claude Code(Anthropic의 코딩 에이전트)에 자연어로 요구사항을 설명해 작성했습니다. 무엇이 필요한지와 어떻게 동작해야 하는지는 사람이 정했고, 설계·구현·테스트·문서 작성은 Claude Code가 했습니다.

작은 도구에서도 지킨 것:

- 창 프로그램이라도 변환 로직은 창과 분리해 둔다. 그래야 명령줄에서도 쓰고 테스트도 할 수 있다 (`pdf2jpg_core.py`, `png2jpg.py`의 변환 함수, `ytdl.py`의 `download`).
- 설정과 출력은 프로그램 폴더나 사용자가 고른 폴더에만 쓴다. 절대 경로를 코드에 넣지 않는다.
- 실패한 항목이 있어도 나머지는 계속 처리하고, 끝에 성공·실패 개수를 알려 준다.
- 시스템을 건드리는 스크립트는 무엇을 대상으로 하는지 머리말에 적고, 되돌리는 방법(`-Remove`)과 점검 방법(`-Verify`)을 함께 둔다.

## 저장소에 없는 것

- 시험에 쓴 PDF와 이미지, 실행하면 생기는 설정 파일(`config.json`), 내려받은 파일
- 외부 프로그램: yt-dlp, ffmpeg, PyMuPDF, Pillow, Ghidra는 각자 설치합니다. 설치 방법은 각 폴더의 README에 있습니다.
