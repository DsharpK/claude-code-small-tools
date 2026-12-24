# PDF → JPG 변환기

PDF를 페이지별 JPG로, 또는 여러 페이지를 세로로 이어붙인 긴 JPG로 변환하는 Windows GUI 도구입니다.

- **개별 모드**: 각 페이지를 `문서_page_001.jpg` 형식으로 저장
- **세로 이어붙이기 모드**: N페이지(2~10)를 한 장에 세로 누적 → `문서_combined_001_p001-003.jpg` 형식
- **둘 다 모드**: 위 둘을 동시에
- Tkinter GUI · DPI/품질/페이지 범위 자유 설정 · 진행률 표시 · 스레딩으로 변환 중에도 GUI 멈추지 않음
- **PDF 드래그앤드롭** — 리스트 박스에 PDF 파일을 끌어다 놓으면 추가
- **출력 폴더 열기** — 상시 버튼 + 변환 완료 다이얼로그에서 한 번에 열기
- **오프라인 PC에서 사용 가능** — 인터넷 연결 없이 동작 (배포 방법은 아래 참조)

## 사용법

### A) 개발 PC에서 직접 실행
```bash
pip install -r requirements.txt
python pdf2jpg_gui.py
```

### B) 오프라인 PC에 단일 exe로 배포
```bash
build_exe.bat
```
→ `dist\pdf2jpg.exe` 한 파일을 오프라인 PC로 복사 (Python 설치 불필요)

### C) 오프라인 PC에 wheel로 배포 (Python은 설치되어 있어야 함)
```bash
# 1. 개발 PC에서 wheel 미리 받기
pip download -r requirements.txt -d wheels\ --platform win_amd64 --python-version 312 --only-binary=:all:

# 2. pdf2jpg 폴더 + wheels\ 폴더를 USB 등으로 오프라인 PC에 복사

# 3. 오프라인 PC에서
python -m venv .venv
.venv\Scripts\activate
pip install --no-index --find-links=wheels\ -r requirements.txt
python pdf2jpg_gui.py
```

## GUI 사용 흐름
1. **PDF 추가...** — 변환할 PDF를 한 개 이상 선택 (또는 아래 목록에 PDF를 드래그앤드롭)
2. **출력 폴더** — 기본값은 첫 PDF와 같은 곳의 `output\` 폴더. **📂 폴더 열기** 버튼으로 즉시 열기
3. **출력 모드** — "개별만" / "이어붙이기만" / "둘 다" 선택
4. **옵션** — DPI(기본 300), JPG 품질(기본 95), 묶음 크기(2~10), 페이지 범위
5. **변환 시작** 클릭 → 진행률 바와 로그로 진행 상황 확인 → 완료 다이얼로그에서 **📂 출력 폴더 열기** 클릭 가능

## 파일 구성
```
pdf2jpg/
├── pdf2jpg_core.py   # 변환 로직 (CLI/배치에서도 재사용 가능)
├── pdf2jpg_gui.py    # Tkinter GUI
├── requirements.txt  # pymupdf, Pillow
├── README.md         # 이 문서
└── build_exe.bat     # PyInstaller로 exe 빌드
```

## CLI로 사용 (코어 모듈 직접)
```bash
python pdf2jpg_core.py input.pdf -o out_folder --mode both --dpi 300 --pages-per-image 3
```
옵션: `--start 2 --end 10` (페이지 범위), `--quality 90` (JPG 품질)

## 주의 / 알려진 한계
- **PyMuPDF는 AGPL-3.0 라이선스입니다.** 개인/사내 사용은 자유. 외부에 재배포하는 경우 동일 라이선스 공개 의무 또는 상용 라이선스 구매 검토 필요. Apache-2.0이 필요하면 `pypdfium2`로 교체 가능 (구조 동일, 함수 시그니처만 약간 다름).
- 매우 큰 PDF(수천 페이지)는 메모리 사용량이 큽니다. 묶음 크기를 작게 두면 한 묶음씩만 메모리에 올라옵니다.
- 한글/일본어/중국어 PDF도 정상 동작합니다.
